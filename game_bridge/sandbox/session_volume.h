// The audio session of a headless game, held by TES_SANDBOX_MUTE: 1 muted, 2 unmuted at about -40 dB for a
// recording, 0 unmuted (Windows remembers a session's mute per exe path). Shared by TESSandbox (Skyrim) and
// TESFalloutDriver. See docs/commentary/headless_testing.md#sandbox-mute
#pragma once

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <audiopolicy.h>
#include <mmdeviceapi.h>

#include <initializer_list>

namespace session_volume {

using LogFunc = void (*)(const char* fmt, ...);

inline LogFunc g_log = nullptr;

// IAudioSessionControl's RegisterAudioSessionNotification and its Unregister, as slots of its virtual table.
constexpr int kRegisterSlot = 10, kUnregisterSlot = 11;

// Stands in for both: the caller is told yes and never called back.
inline HRESULT STDMETHODCALLTYPE NoCallback(IAudioSessionControl*, IAudioSessionEvents*) {
    g_log("audio session: a callback is kept off");
    return S_OK;
}

// Keeps session events from everyone in this process. XAudio 2.7 deadlocks with its own mixing thread when its
// callback hears that the session was disconnected (an output device came or went), and the game's audio with it.
// See docs/commentary/headless_testing.md#a-lost-audio-device
inline void DropSessionCallbacks(IAudioSessionManager* sessions) {
    static bool done = false;
    IAudioSessionControl* control = nullptr;
    if (done || FAILED(sessions->GetAudioSessionControl(nullptr, FALSE, &control))) return;
    void** slots = *reinterpret_cast<void***>(control);
    DWORD old = 0;
    if (VirtualProtect(slots + kRegisterSlot, 2 * sizeof(void*), PAGE_READWRITE, &old)) {
        slots[kRegisterSlot] = slots[kUnregisterSlot] = reinterpret_cast<void*>(&NoCallback);
        VirtualProtect(slots + kRegisterSlot, 2 * sizeof(void*), old, &old);
        done = true;
        g_log("audio session: callbacks are kept off from now on");
    }
    control->Release();
}

// Sets this process's audio session on the default output device: muted or
// not, at `level` (0..1); the HRESULT.
inline HRESULT MuteSession(BOOL mute, float level = 1.0f) {
    IMMDeviceEnumerator* devices = nullptr;
    IMMDevice* device = nullptr;
    IAudioSessionManager* sessions = nullptr;
    ISimpleAudioVolume* volume = nullptr;
    HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                                  IID_PPV_ARGS(&devices));
    if (SUCCEEDED(hr)) hr = devices->GetDefaultAudioEndpoint(eRender, eConsole, &device);
    if (SUCCEEDED(hr)) hr = device->Activate(__uuidof(IAudioSessionManager), CLSCTX_ALL, nullptr,
                                             reinterpret_cast<void**>(&sessions));
    if (SUCCEEDED(hr)) DropSessionCallbacks(sessions);
    if (SUCCEEDED(hr)) hr = sessions->GetSimpleAudioVolume(nullptr, FALSE, &volume);
    if (SUCCEEDED(hr)) hr = volume->SetMute(mute, nullptr);
    if (SUCCEEDED(hr)) hr = volume->SetMasterVolume(level, nullptr);
    for (IUnknown* p : {static_cast<IUnknown*>(volume), static_cast<IUnknown*>(sessions),
                        static_cast<IUnknown*>(device), static_cast<IUnknown*>(devices)}) {
        if (p) p->Release();
    }
    return hr;
}

// Keeps the game silent at the OS level whatever its own settings say: the
// session is re-muted every 2 s, which also covers a late-opened stream or a
// change of default output device. COM is not allowed in DllMain, hence the thread.
inline DWORD WINAPI MuteThread(LPVOID) {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    HRESULT last = S_FALSE;
    for (;;) {
        const HRESULT hr = MuteSession(TRUE);
        if (hr != last) g_log("audio session mute: hr=0x%08lX", static_cast<unsigned long>(hr));
        last = hr;
        Sleep(2000);
    }
}

// The session's level for a recorded run (TES_SANDBOX_MUTE=2): about -40 dB, so
// next to nothing reaches the speakers; the recording raises it back (obs_record).
constexpr float kQuietLevel = 0.01f;

// Holds the session unmuted at kQuietLevel, every 2 s as MuteThread does.
inline DWORD WINAPI QuietThread(LPVOID) {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    HRESULT last = S_FALSE;
    for (;;) {
        const HRESULT hr = MuteSession(FALSE, kQuietLevel);
        if (hr != last) g_log("audio session quiet: hr=0x%08lX", static_cast<unsigned long>(hr));
        last = hr;
        Sleep(2000);
    }
}

// Clears the mute Windows remembers for this exe's session, for the first minute
// only (the game opens its audio streams a few seconds in; after that the player's
// own mixer choice stands).
inline DWORD WINAPI UnmuteThread(LPVOID) {
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    HRESULT last = S_FALSE;
    for (int tries = 0; tries < 30; ++tries) {
        const HRESULT hr = MuteSession(FALSE);
        if (hr != last) g_log("audio session unmute: hr=0x%08lX", static_cast<unsigned long>(hr));
        last = hr;
        Sleep(2000);
    }
    return 0;
}

// Starts the thread TES_SANDBOX_MUTE asks for; none when it is unset.
inline void StartFromEnvironment(LogFunc log) {
    g_log = log;
    wchar_t mute[8] = {};
    const LPTHREAD_START_ROUTINE threads[] = {UnmuteThread, MuteThread, QuietThread};
    if (GetEnvironmentVariableW(L"TES_SANDBOX_MUTE", mute, 8) && mute[0] >= L'0' && mute[0] <= L'2') {
        CloseHandle(CreateThread(nullptr, 0, threads[mute[0] - L'0'], nullptr, 0, nullptr));
    }
}

}  // namespace session_volume
