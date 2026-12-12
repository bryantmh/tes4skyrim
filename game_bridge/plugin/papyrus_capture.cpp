// Papyrus VM output capture.
//
// Hooks SkyrimScript::Logger::Log, the sink every Papyrus message passes
// through on its way to Papyrus.0.log -- Debug.Trace, Debug.Notification, VM
// errors ("cannot be bound", stack overflows, "has no property"), and anything
// an injected script prints.
//
// WHY THIS AND NOT JUST TAILING THE LOG FILE
// ------------------------------------------
// Tailing the file works and is kept (tools/papyrus_tail.py), but it cannot
// answer "what did MY injected script just print?" without racing the game's
// buffered writes and guessing which lines belong to you. Hooking the sink
// gives an exact, ordered, per-request slice: arm a capture, run the script,
// read back precisely the lines the VM emitted in between.
//
// The two are complementary and both are exposed:
//   file tail -> history, and anything emitted while nothing was armed
//   VM hook   -> exactly what happened during one injection
//
// FINDING THE TARGET (RTTI, the same route as console_capture.cpp):
//   TypeDescriptor ".?AVLogger@SkyrimScript@@"  (rva 0x1f12078 on 1.6.659)
//     -> CompleteObjectLocator -> vtable        (rva 0x17b5b70, id 216736)
//     -> vtable[1] = Log                        (rva 0x945290, id 53551)
//
// Signature: Log(this, const char* message), message in rdx on every build,
// written to the file VERBATIM (it is not a printf template; see LogDetour).
// Nothing calls Log directly, so swapping vtable slot 1 sees every message
// and relocates no prologue (SE and VR's differ from AE's).

#include <windows.h>

#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>

#include "addresses.h"
#include "game.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace bridge {

namespace {

// Log(this, const char* text): the message arrives ALREADY FORMATTED.
//
// It is NOT printf-style.  An earlier version of this hook assumed varargs,
// vsnprintf'd the "template" and called through with ("%s", text) -- and
// because Log writes its second argument verbatim, every Papyrus line the
// game wrote to Papyrus.0.log while the bridge was loaded became the literal
// string "%s" (measured 2026-08-16: 27,839 of 27,880 lines in a session
// log).  The whole diagnostic channel was destroyed for the user while the
// bridge's own ring showed the right text.  Record and pass through the
// pointer untouched.
using LogFn = void (*)(void* self, const char* text);

LogFn g_original = nullptr;
bool  g_installed = false;
volatile long g_hits = 0;

std::mutex              g_mutex;
bool                    g_armed = false;
std::deque<std::string> g_lines;      // captured while armed
std::deque<std::string> g_recent;     // always-on ring, for after-the-fact reads

// Bounded so a runaway script cannot grow these without limit. The VM can emit
// thousands of lines a second; an unbounded buffer would be a memory leak that
// only shows up during exactly the long debugging session this tool is for.
constexpr std::size_t kMaxArmed  = 4000;
constexpr std::size_t kMaxRecent = 2000;

void Record(const char* text) {
    if (!text || !*text) return;
    std::lock_guard<std::mutex> lk(g_mutex);

    g_recent.emplace_back(text);
    if (g_recent.size() > kMaxRecent) g_recent.pop_front();

    if (g_armed && g_lines.size() < kMaxArmed) g_lines.emplace_back(text);
}

void __cdecl LogDetour(void* self, const char* text) {
    InterlockedIncrement(&g_hits);
    if (text && *text) Record(text);
    // Always call through, with the ORIGINAL pointer: the game's own log file
    // must stay complete and exact, both so papyrus_tail.py keeps working and
    // so nothing is hidden from the user.
    if (g_original) g_original(self, text);
}

}  // namespace

bool InstallPapyrusCapture(std::uintptr_t loggerVtable) {
    if (g_installed) return true;
    if (!loggerVtable) {
        Log("papyrus: no Logger vtable; VM output capture disabled");
        return false;
    }
    void* orig = tesruntime::PatchVtableSlot(reinterpret_cast<void**>(loggerVtable), ids::kPapyrusLogSlot,
                                             reinterpret_cast<void*>(&LogDetour), "Papyrus Logger::Log");
    if (!orig) return false;
    g_original = reinterpret_cast<LogFn>(orig);
    g_installed = true;
    return true;
}

bool PapyrusCaptureInstalled() { return g_installed; }
long PapyrusCaptureHits() { return g_hits; }

void PapyrusCaptureArm() {
    std::lock_guard<std::mutex> lk(g_mutex);
    g_lines.clear();
    g_armed = true;
}

std::vector<std::string> PapyrusCaptureTake() {
    std::lock_guard<std::mutex> lk(g_mutex);
    std::vector<std::string> out(g_lines.begin(), g_lines.end());
    g_lines.clear();
    g_armed = false;
    return out;
}

std::vector<std::string> PapyrusCaptureRecent(std::size_t limit) {
    std::lock_guard<std::mutex> lk(g_mutex);
    std::vector<std::string> out;
    const std::size_t n = (limit && limit < g_recent.size()) ? limit : g_recent.size();
    out.reserve(n);
    for (auto it = g_recent.end() - static_cast<std::ptrdiff_t>(n); it != g_recent.end(); ++it)
        out.push_back(*it);
    return out;
}

}  // namespace bridge
