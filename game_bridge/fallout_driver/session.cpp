// Requests from the test tool, over the pipe named by TES_FALLOUT_PIPE. Both ways a message is a 4-byte
// little-endian length and that many bytes of text. A request is a script: one command per line, each
// optionally `@N ` first to run N frames after the request starts, so a key press, a shot and a memory
// sample can be placed on exact frames. The reply is the commands' output, sent when the last line has run
// and every shot is on disk. One request runs at a time, on the main thread, between frames.
//
//   console <line>            the game's console; its output
//   key <scancode> <0|1>      keyboard key up/down (DirectInput scancode, decimal)
//   button <n> <0|1>          mouse button
//   look <dx> <dy> [wheel]    relative mouse motion
//   shot <path>               this frame, as a .bmp
//   read <hex addr> <len>     memory, as hex ("-" when unreadable)
//   watch <name> <hex addr> <hex off,...|-> <len>
//                             every frame from here on: "watch <frame> <ms> <name> <hex>"; the pointer at
//                             addr is followed through the offsets, the last of which is not dereferenced
//   status                    pid, frame count, frames presented by the main and other threads, module base
// See docs/commentary/headless_fallout.md#requests
#include "driver.h"

#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <sstream>
#include <vector>

namespace driver {
namespace {

struct Line {
    unsigned at;
    std::string text;
    bool done = false;
};
struct Watch {
    std::string name;
    std::uintptr_t base;
    std::vector<std::uintptr_t> offsets;
    size_t length;
};
struct Request {
    std::vector<Line> lines;
    std::vector<Watch> watches;
    std::string output;
    unsigned start = 0, last = 0;
    bool started = false, finished = false;
};

std::mutex g_lock;
std::condition_variable g_done;
Request* g_request = nullptr;

bool SafeRead(std::uintptr_t at, void* out, size_t n) {
    __try {
        std::memcpy(out, reinterpret_cast<const void*>(at), n);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

std::string Hex(std::uintptr_t at, size_t length) {
    std::vector<unsigned char> bytes(length);
    if (!SafeRead(at, bytes.data(), length)) return "-";
    std::string out;
    char two[4];
    for (const unsigned char b : bytes) {
        sprintf_s(two, "%02x", b);
        out += two;
    }
    return out;
}

std::string Sample(const Watch& w) {
    std::uintptr_t at = w.base;
    for (const std::uintptr_t offset : w.offsets) {
        if (!SafeRead(at, &at, sizeof at)) return "-";
        at += offset;
    }
    return Hex(at, w.length);
}

double Milliseconds() {
    LARGE_INTEGER now, rate;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&rate);
    return 1000.0 * now.QuadPart / rate.QuadPart;
}

Watch ParseWatch(std::istringstream& in) {
    Watch w;
    std::string offsets;
    in >> w.name >> std::hex >> w.base >> offsets >> std::dec >> w.length;
    std::istringstream parts(offsets == "-" ? "" : offsets);
    for (std::string part; std::getline(parts, part, ',');) w.offsets.push_back(std::stoul(part, nullptr, 16));
    return w;
}

void Run(Request& r, const std::string& text) {
    std::istringstream in(text);
    std::string verb;
    in >> verb;
    unsigned a = 0, b = 0;
    if (verb == "console") {
        r.output += EngineConsole(text.substr(text.find(' ') + 1));
    } else if (verb == "key") {
        in >> a >> b;
        InputKey(a, b != 0);
    } else if (verb == "button") {
        in >> a >> b;
        InputButton(a, b != 0);
    } else if (verb == "look") {
        long dx = 0, dy = 0, wheel = 0;
        in >> dx >> dy >> wheel;
        InputLook(dx, dy, wheel);
    } else if (verb == "shot") {
        VideoQueueShot(text.substr(text.find(' ') + 1));
    } else if (verb == "read") {
        std::uintptr_t at = 0;
        in >> std::hex >> at >> std::dec >> a;
        r.output += Hex(at, a) + "\n";
    } else if (verb == "watch") {
        r.watches.push_back(ParseWatch(in));
    } else if (verb == "status") {
        char line[128];
        sprintf_s(line, "pid %lu frame %u presents %u other-thread %u base %p\n", GetCurrentProcessId(), g_frame,
                  g_presents, g_otherPresents, GetModuleHandleA(nullptr));
        r.output += line;
    } else if (!verb.empty()) {
        r.output += "unknown command: " + text + "\n";
    }
}

Request Parse(const std::string& text) {
    Request r;
    std::istringstream in(text);
    for (std::string line; std::getline(in, line);) {
        unsigned at = 0;
        if (line[0] == '@') {
            size_t used = 0;
            at = std::stoul(line.substr(1), &used);
            line = line.substr(used + 2 < line.size() ? used + 2 : line.size());
        }
        r.last = at > r.last ? at : r.last;
        r.lines.push_back({at, line});
    }
    return r;
}

bool ReadAll(HANDLE pipe, void* out, DWORD n) {
    for (DWORD done = 0, got = 0; done < n; done += got) {
        if (!ReadFile(pipe, static_cast<char*>(out) + done, n - done, &got, nullptr) || !got) return false;
    }
    return true;
}

void Serve(HANDLE pipe) {
    DWORD length = 0, wrote = 0;
    while (ReadAll(pipe, &length, 4) && length < (1u << 20)) {
        std::string text(length, 0);
        if (!ReadAll(pipe, &text[0], length)) return;
        Request r;
        try {
            r = Parse(text);
        } catch (const std::exception&) {
            r.output = "malformed request\n";
        }
        {
            std::unique_lock<std::mutex> hold(g_lock);
            g_request = &r;
            // A client that gave up (a hung game, a frame never presented) frees the pipe for the next one.
            while (!g_done.wait_for(hold, std::chrono::milliseconds(200), [&r] { return r.finished; })) {
                if (PeekNamedPipe(pipe, nullptr, 0, nullptr, nullptr, nullptr)) continue;
                g_request = nullptr;
                VideoDropShots();
                InputReset();
                return;
            }
            g_request = nullptr;
        }
        const DWORD n = static_cast<DWORD>(r.output.size());
        if (!WriteFile(pipe, &n, 4, &wrote, nullptr) || !WriteFile(pipe, r.output.data(), n, &wrote, nullptr)) return;
    }
}

DWORD WINAPI PipeThread(LPVOID) {
    char name[MAX_PATH];
    GetEnvironmentVariableA("TES_FALLOUT_PIPE", name, MAX_PATH);
    for (;;) {
        HANDLE pipe = CreateNamedPipeA(name, PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT, 1,
                                       1 << 16, 1 << 16, 0, nullptr);
        if (pipe == INVALID_HANDLE_VALUE) {
            Log("pipe %s: error %lu", name, GetLastError());
            return 1;
        }
        if (ConnectNamedPipe(pipe, nullptr) || GetLastError() == ERROR_PIPE_CONNECTED) Serve(pipe);
        FlushFileBuffers(pipe);
        DisconnectNamedPipe(pipe);
        CloseHandle(pipe);
    }
}

}  // namespace

void SessionStart() { CloseHandle(CreateThread(nullptr, 0, PipeThread, nullptr, 0, nullptr)); }

void SessionTick() {
    std::lock_guard<std::mutex> hold(g_lock);
    Request* r = g_request;
    if (!r || r->finished) return;
    if (!r->started) {
        r->started = true;
        r->start = g_frame;
    }
    const unsigned now = g_frame - r->start;
    for (Line& line : r->lines) {
        if (line.done || line.at > now) continue;
        line.done = true;
        Run(*r, line.text);
    }
    char head[96];
    const double ms = r->watches.empty() ? 0.0 : Milliseconds();
    for (const Watch& w : r->watches) {
        sprintf_s(head, "watch %u %.3f ", now, ms);
        r->output += head + w.name + " " + Sample(w) + "\n";
    }
    if (now >= r->last && !VideoShotsPending()) {
        r->finished = true;
        g_done.notify_all();
    }
}

}  // namespace driver
