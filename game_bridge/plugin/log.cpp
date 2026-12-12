#include "log.h"

#include <windows.h>

#include <share.h>

#include <cstdarg>
#include <cstdio>
#include <mutex>
#include <string>

#include "paths.h"

namespace bridge {

namespace {
FILE*      g_file = nullptr;
std::mutex g_mutex;
}  // namespace

void OpenLog() {
    std::lock_guard<std::mutex> lk(g_mutex);
    if (g_file) return;

    std::wstring path = tesruntime::LogDir();
    path += L"TESGameBridge.log";

    // _SH_DENYNO, not _wfopen_s. _wfopen_s takes the file EXCLUSIVELY, so the
    // log could not be read while the game was running -- precisely when it is
    // needed, since it is the only record of why a capability failed to
    // resolve. (2026-08-14: diagnosing an unresolved Address Library meant
    // asking the user to quit the game first.) _wfsopen keeps the same
    // fflush-per-line behaviour but lets other processes read concurrently.
    g_file = _wfsopen(path.c_str(), L"w", _SH_DENYNO);
    if (g_file) {
        SYSTEMTIME st;
        GetLocalTime(&st);
        std::fprintf(g_file, "[%02d:%02d:%02d] TESGameBridge log opened\n",
                     st.wHour, st.wMinute, st.wSecond);
        std::fflush(g_file);
    }
}

namespace {

void LogV(const char* fmt, va_list args) {
    std::lock_guard<std::mutex> lk(g_mutex);
    if (!g_file) return;

    SYSTEMTIME st;
    GetLocalTime(&st);
    std::fprintf(g_file, "[%02d:%02d:%02d] ", st.wHour, st.wMinute, st.wSecond);
    std::vfprintf(g_file, fmt, args);
    std::fputc('\n', g_file);
    std::fflush(g_file);  // flush every line: a crash must not lose the tail
}

}  // namespace

void Log(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    LogV(fmt, args);
    va_end(args);
}

void CloseLog() {
    std::lock_guard<std::mutex> lk(g_mutex);
    if (g_file) {
        std::fclose(g_file);
        g_file = nullptr;
    }
}

}  // namespace bridge

// The shared tes_runtime sources the bridge links (hook.cpp) log through
// tesruntime::Log; their lines go to the bridge log.
namespace tesruntime {

void Log(const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    bridge::LogV(fmt, args);
    va_end(args);
}

}  // namespace tesruntime
