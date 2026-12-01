// TESFalloutDriver: the parts share this header. See docs/commentary/headless_fallout.md#driver
#pragma once

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <cstdint>
#include <string>

namespace driver {

void Log(const char* fmt, ...);

// The main thread's id (the thread DllMain runs on) and how many times its loop has come round.
extern DWORD g_mainThread;
extern unsigned g_frame;

// The game's window once its Direct3D device exists, else null.
extern HWND g_window;

// engine.cpp: what the game itself does.
const char* EngineName();
void EngineInstall();  // main thread, once the exe's code is in memory
std::string EngineConsole(const std::string& line);

// input.cpp: the synthetic keyboard and mouse.
void InputKey(unsigned scancode, bool down);
void InputButton(unsigned button, bool down);
void InputLook(long dx, long dy, long wheel);
void InputReset();

// video.cpp
void* HookDirect3DCreate9(void* real);
void VideoQueueShot(const std::string& path);
bool VideoShotsPending();
void VideoDropShots();
extern unsigned g_presents, g_otherPresents;  // frames the main thread and other threads presented

// session.cpp: requests from the pipe, run on the main thread.
void SessionStart();
void SessionTick();

}  // namespace driver
