// TESFalloutDriver -- drives Fallout 3 / New Vegas in a headless test instance.
//
// Built as dinput8.dll and placed beside the instance's exe, which imports that
// name: Windows loads it before the exe's first instruction, with nothing
// injected and no exe byte changed on disk. It repoints slots of the exe's
// import table so the game
//   - reads and writes the sandbox's Documents and LocalAppData,
//   - believes its window is in front (it idles otherwise),
//   - never stops at a message box nobody can see, nor at a second instance,
//   - reads the synthetic keyboard and mouse (input.cpp), never a real device.
// Without TES_FALLOUT_PIPE in the environment it only forwards to the real
// dinput8.dll. Never shipped. See docs/commentary/headless_fallout.md#driver
#include "driver.h"

#include <mmdeviceapi.h>
#include <audiopolicy.h>
#include <shlobj.h>
#include <xinput.h>

#include <cstdarg>
#include <cstdio>
#include <cstring>

#include "../sandbox/session_volume.h"

namespace driver {

DWORD g_mainThread = 0;
unsigned g_frame = 0;
HWND g_window = nullptr;

namespace {

FILE* g_log = nullptr;
char g_documents[MAX_PATH] = {};
char g_localAppData[MAX_PATH] = {};

using FolderPathA = HRESULT(WINAPI*)(HWND, int, HANDLE, DWORD, LPSTR);
using PeekA = BOOL(WINAPI*)(LPMSG, HWND, UINT, UINT, UINT);
using ProcAddress = FARPROC(WINAPI*)(HMODULE, LPCSTR);
using WindowFunc = HWND(WINAPI*)();
using MutexA = HANDLE(WINAPI*)(LPSECURITY_ATTRIBUTES, BOOL, LPCSTR);

FolderPathA g_folderPath = nullptr;
PeekA g_peek = nullptr;
ProcAddress g_procAddress = nullptr;
WindowFunc g_foreground = nullptr;
WindowFunc g_active = nullptr;
MutexA g_mutex = nullptr;

HRESULT WINAPI HookFolderPath(HWND hwnd, int csidl, HANDLE token, DWORD flags, LPSTR out) {
    const int folder = csidl & ~CSIDL_FLAG_MASK;
    const char* path = folder == CSIDL_PERSONAL ? g_documents : folder == CSIDL_LOCAL_APPDATA ? g_localAppData : "";
    if (!path[0]) return g_folderPath(hwnd, csidl, token, flags, out);
    strcpy_s(out, MAX_PATH, path);
    Log("SHGetFolderPathA(0x%x) -> %s", csidl, path);
    return S_OK;
}

// New Vegas asks for the foreground window, Fallout 3 for the active one.
HWND WINAPI HookForeground() { return g_window ? g_window : g_foreground(); }
HWND WINAPI HookActive() { return g_window ? g_window : g_active(); }

// One turn of the game's main loop: its message pump ran dry.
BOOL WINAPI HookPeek(LPMSG msg, HWND hwnd, UINT lo, UINT hi, UINT remove) {
    const BOOL got = g_peek(msg, hwnd, lo, hi, remove);
    if (!got && GetCurrentThreadId() == g_mainThread && g_window) {
        static bool installed = false;
        if (!installed) {
            installed = true;
            EngineInstall();
        }
        ++g_frame;
        SessionTick();
    }
    return got;
}

FARPROC WINAPI HookProcAddress(HMODULE module, LPCSTR name) {
    const FARPROC real = g_procAddress(module, name);
    if (real && HIWORD(name) && std::strcmp(name, "Direct3DCreate9") == 0) {
        return reinterpret_cast<FARPROC>(HookDirect3DCreate9(reinterpret_cast<void*>(real)));
    }
    return real;
}

int WINAPI HookMessageBox(HWND, LPCSTR text, LPCSTR caption, UINT) {
    Log("MESSAGE BOX [%s] %s", caption ? caption : "", text ? text : "");
    return IDOK;
}

// A game that mistrusts its graphics settings starts its launcher, which would open on the player's desktop.
HINSTANCE WINAPI HookShellExecute(HWND, LPCSTR, LPCSTR file, LPCSTR, LPCSTR, INT) {
    Log("BLOCKED ShellExecute %s", file ? file : "");
    return nullptr;
}

// The game's single-instance check: a name of its own, so the player's game and other instances do not matter.
HANDLE WINAPI HookMutex(LPSECURITY_ATTRIBUTES security, BOOL owner, LPCSTR name) {
    char own[MAX_PATH];
    if (name) sprintf_s(own, "%s %lu", name, GetCurrentProcessId());
    return g_mutex(security, owner, name ? own : nullptr);
}

void LogStack(const char* what, const CONTEXT* at) {
    void* frames[24];
    const USHORT n = RtlCaptureStackBackTrace(0, 24, frames, nullptr);
    Log("%s at %p, module base %p", what, at ? reinterpret_cast<void*>(at->Eip) : nullptr, GetModuleHandleA(nullptr));
    for (USHORT i = 0; i < n; ++i) Log("  %p", frames[i]);
}

// Fatal faults only: the game and the Steam stub raise and handle other exceptions.
LONG CALLBACK OnException(EXCEPTION_POINTERS* e) {
    static int logged = 0;
    const DWORD code = e->ExceptionRecord->ExceptionCode;
    if ((code == EXCEPTION_ACCESS_VIOLATION || code == EXCEPTION_ILLEGAL_INSTRUCTION) && logged++ < 4) {
        char what[64];
        sprintf_s(what, "EXCEPTION 0x%08lX", code);
        LogStack(what, e->ContextRecord);
    }
    return EXCEPTION_CONTINUE_SEARCH;
}

using Exit = void(WINAPI*)(UINT);
Exit g_exit = nullptr;
void WINAPI HookExit(UINT code) {
    LogStack("ExitProcess", nullptr);
    g_exit(code);
}

HWND WINAPI HookFindWindow(LPCSTR, LPCSTR) { return nullptr; }
DWORD WINAPI HookGamepad(DWORD, XINPUT_STATE*) { return ERROR_DEVICE_NOT_CONNECTED; }
BOOL WINAPI HookClipCursor(const RECT*) { return TRUE; }

struct Redirect {
    const char* dll;
    const char* name;  // or MAKEINTRESOURCE(ordinal)
    void* hook;
    void** real;
};

bool SameImport(const IMAGE_THUNK_DATA& thunk, std::uintptr_t base, const char* name) {
    if (IMAGE_SNAP_BY_ORDINAL(thunk.u1.Ordinal)) {
        return !HIWORD(name) && IMAGE_ORDINAL(thunk.u1.Ordinal) == LOWORD(name);
    }
    return HIWORD(name) &&
           std::strcmp(reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + thunk.u1.AddressOfData)->Name, name) == 0;
}

// Repoints the exe's import slot for `r`; false when it imports no such function.
bool PatchImport(const Redirect& r) {
    const auto base = reinterpret_cast<std::uintptr_t>(GetModuleHandleA(nullptr));
    const auto* nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + reinterpret_cast<IMAGE_DOS_HEADER*>(base)->e_lfanew);
    const DWORD imports = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    for (auto* d = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + imports); d->Name; ++d) {
        if (_stricmp(reinterpret_cast<char*>(base + d->Name), r.dll) != 0) continue;
        auto* names = reinterpret_cast<IMAGE_THUNK_DATA*>(base + d->OriginalFirstThunk);
        auto* slots = reinterpret_cast<IMAGE_THUNK_DATA*>(base + d->FirstThunk);
        for (; names->u1.AddressOfData; ++names, ++slots) {
            if (!SameImport(*names, base, r.name)) continue;
            DWORD old = 0;
            if (!VirtualProtect(&slots->u1.Function, sizeof(void*), PAGE_READWRITE, &old)) return false;
            if (r.real) *r.real = reinterpret_cast<void*>(slots->u1.Function);
            slots->u1.Function = reinterpret_cast<DWORD>(r.hook);
            VirtualProtect(&slots->u1.Function, sizeof(void*), old, &old);
            return true;
        }
    }
    return false;
}

void PatchImports() {
    const Redirect redirects[] = {
        {"shell32.dll", "SHGetFolderPathA", &HookFolderPath, reinterpret_cast<void**>(&g_folderPath)},
        {"kernel32.dll", "GetProcAddress", &HookProcAddress, reinterpret_cast<void**>(&g_procAddress)},
        {"kernel32.dll", "CreateMutexA", &HookMutex, reinterpret_cast<void**>(&g_mutex)},
        {"kernel32.dll", "ExitProcess", &HookExit, reinterpret_cast<void**>(&g_exit)},
        {"user32.dll", "GetForegroundWindow", &HookForeground, reinterpret_cast<void**>(&g_foreground)},
        {"user32.dll", "GetActiveWindow", &HookActive, reinterpret_cast<void**>(&g_active)},
        {"shell32.dll", "ShellExecuteA", &HookShellExecute, nullptr},
        {"user32.dll", "PeekMessageA", &HookPeek, reinterpret_cast<void**>(&g_peek)},
        {"user32.dll", "MessageBoxA", &HookMessageBox, nullptr},
        {"user32.dll", "FindWindowA", &HookFindWindow, nullptr},
        {"user32.dll", "ClipCursor", &HookClipCursor, nullptr},
        {"xinput1_3.dll", MAKEINTRESOURCEA(2), &HookGamepad, nullptr},
    };
    for (const Redirect& r : redirects) {
        const bool done = PatchImport(r);
        Log("import %s!%s: %s", r.dll, HIWORD(r.name) ? r.name : "#2", done ? "repointed" : "not imported");
    }
}

bool Env(const char* name, char* out) {
    const DWORD n = GetEnvironmentVariableA(name, out, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) out[0] = 0;
    return out[0] != 0;
}

void Start() {
    g_mainThread = GetCurrentThreadId();
    Env("TES_SANDBOX_LOCALAPPDATA", g_localAppData);
    if (Env("TES_SANDBOX_DOCUMENTS", g_documents)) {
        g_log = _fsopen((std::string(g_documents) + "\\TESFalloutDriver.log").c_str(), "w", _SH_DENYWR);
    }
    Log("pid %lu, %s", GetCurrentProcessId(), EngineName());
    AddVectoredExceptionHandler(1, OnException);
    PatchImports();
    session_volume::StartFromEnvironment(&Log);
    SessionStart();
}

}  // namespace

void Log(const char* fmt, ...) {
    if (!g_log) return;
    va_list args;
    va_start(args, fmt);
    std::vfprintf(g_log, fmt, args);
    va_end(args);
    std::fputc('\n', g_log);
    std::fflush(g_log);
}

}  // namespace driver

BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID) {
    char pipe[MAX_PATH];
    if (reason == DLL_PROCESS_ATTACH && GetEnvironmentVariableA("TES_FALLOUT_PIPE", pipe, MAX_PATH)) driver::Start();
    if (reason == DLL_PROCESS_DETACH) driver::Log("process ends");
    return TRUE;
}
