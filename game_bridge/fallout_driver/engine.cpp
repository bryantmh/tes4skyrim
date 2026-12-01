// The engine calls the driver makes. See docs/commentary/headless_fallout.md#engine-addresses
#include "driver.h"

#include <cstdarg>
#include <cstdio>
#include <cstring>

namespace driver {
namespace {

// Virtual addresses at the exe's preferred base, 0x400000.
struct Engine {
    const char* name;
    DWORD timestamp;  // the exe's link time, which names the build
    std::uintptr_t consoleInstance, scriptInit, scriptTemporary, scriptSetText, scriptRun, scriptDestroy;
    std::uintptr_t interfacePrint, consolePrint;
};

constexpr Engine kEngines[] = {
    {"FalloutNV 1.4.0.525", 0x4E0D50ED, 0x71B160, 0x5AA0F0, 0x484490, 0x5ABE50, 0x5AC400, 0x5AA1A0, 0x703C00,
     0x71D0A0},
    {"Fallout3 1.7.0.4", 0x60A80E56, 0x90E260, 0x784D30, 0x712E80, 0x7888F0, 0x785820, 0x784DF0, 0x8FCC20,
     0x90E4A0},
};

constexpr int kSystemWindowCompiler = 1;

const Engine* g_engine = nullptr;
bool g_ready = false;
std::string* g_output = nullptr;

const Engine* Find() {
    if (g_engine) return g_engine;
    const auto base = reinterpret_cast<std::uintptr_t>(GetModuleHandleA(nullptr));
    const auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + reinterpret_cast<IMAGE_DOS_HEADER*>(base)->e_lfanew);
    for (const Engine& e : kEngines) {
        if (e.timestamp == nt->FileHeader.TimeDateStamp) g_engine = &e;
    }
    return g_engine;
}

std::uintptr_t At(std::uintptr_t va) { return va - 0x400000 + reinterpret_cast<std::uintptr_t>(GetModuleHandleA(nullptr)); }

void Collect(const char* fmt, va_list args) {
    if (!g_output) return;
    char line[2048];
    vsnprintf(line, sizeof line, fmt, args);
    g_output->append(line);
    g_output->push_back('\n');
}

// Stand in for the game's two print routines, which draw a console nobody sees.
void __cdecl PrintLine(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    Collect(fmt, args);
    va_end(args);
}
void __fastcall Print(void*, void*, const char* fmt, va_list args) { Collect(fmt, args); }

// Replaces the function at `va` (which must open `push ebp; mov ebp, esp`) with a jump to `to`.
bool Replace(std::uintptr_t va, void* to) {
    auto* code = reinterpret_cast<unsigned char*>(At(va));
    if (std::memcmp(code, "\x55\x8B\xEC", 3) != 0) {
        Log("0x%X opens %02X %02X %02X, not a frame: console off", va, code[0], code[1], code[2]);
        return false;
    }
    DWORD old = 0;
    if (!VirtualProtect(code, 5, PAGE_EXECUTE_READWRITE, &old)) return false;
    const long rel = reinterpret_cast<unsigned char*>(to) - (code + 5);
    code[0] = 0xE9;
    std::memcpy(code + 1, &rel, 4);
    VirtualProtect(code, 5, old, &old);
    FlushInstructionCache(GetCurrentProcess(), code, 5);
    return true;
}

}  // namespace

const char* EngineName() { return Find() ? Find()->name : "unknown exe: console off"; }

void EngineInstall() {
    if (!Find()) return;
    g_ready = Replace(g_engine->interfacePrint, &PrintLine) && Replace(g_engine->consolePrint, &Print);
    Log("console: %s", g_ready ? "ready" : "off");
}

std::string EngineConsole(const std::string& line) {
    if (!g_ready) return "console off (see TESFalloutDriver.log)\n";
    using Instance = void**(__cdecl*)(bool);
    using Member = void(__thiscall*)(void*);
    using SetText = void(__thiscall*)(void*, const char*);
    using Run = void(__thiscall*)(void*, void* compiler, int kind, void* reference);
    alignas(8) unsigned char script[0x100] = {};
    std::string out;
    void** console = reinterpret_cast<Instance>(At(g_engine->consoleInstance))(true);
    g_output = &out;
    reinterpret_cast<Member>(At(g_engine->scriptInit))(script);
    reinterpret_cast<Member>(At(g_engine->scriptTemporary))(script);
    reinterpret_cast<SetText>(At(g_engine->scriptSetText))(script, line.c_str());
    reinterpret_cast<Run>(At(g_engine->scriptRun))(script, *console, kSystemWindowCompiler, nullptr);
    reinterpret_cast<Member>(At(g_engine->scriptDestroy))(script);
    g_output = nullptr;
    return out;
}

}  // namespace driver
