#include "hud.h"

#include <windows.h>

#include <cstdint>
#include <mutex>
#include <string>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

// GFxValue: type at +8 (2 bool, 3 number, 4 string, 6 object, 8 display
// object), 0x18 bytes.
constexpr std::size_t kValueSize = 0x18;
constexpr std::size_t kValueType = 8;
constexpr std::size_t kScanBytes = 0x2000;        // HUDMenu::ProcessMessage is under this
constexpr int kArgCount = 3;
// GFxMovieView vtable (skse64 ScaleformMovie.h).
constexpr std::size_t kVtSetVariable = 0x10;
constexpr std::size_t kVtGetVariable = 0x11;
constexpr std::size_t kVtInvokePath = 0x17;
constexpr std::uint32_t kTypeNumber = 3;
constexpr std::size_t kValueData = 0x10;
// The counter clip fades in to this frame, holds, then plays itself back out (a
// frame script's PlayReverse); held here, it stays up as New Vegas's does while a
// gun is equipped, and plays out when the gun leaves the hand. PlayForward first
// drops a running PlayReverse's per-frame rewind.
constexpr const char* kCounterPlay = "_root.HUDMovieBaseInstance.ArrowInfoInstance.PlayForward";
constexpr const char* kCounterStop = "_root.HUDMovieBaseInstance.ArrowInfoInstance.gotoAndStop";
constexpr const char* kCounterFade = "_root.HUDMovieBaseInstance.ArrowInfoInstance.PlayReverse";
constexpr double kCounterShownFrame = 15.0;
// The left gun's counter: a copy of the engine's, inside the same clip, so it shows, hides
// and fades with it. It is mirrored about the HUD's bottom corners, its digits turned back.
// See: docs/commentary/tes_runtime_guns.md#hud-pair
#define COUNTER_CLIP "_root.HUDMovieBaseInstance.ArrowInfoInstance"
constexpr const char* kCopyCounter = COUNTER_CLIP ".ArrowCountInstance.duplicateMovieClip";
constexpr const char* kRightX = COUNTER_CLIP ".ArrowCountInstance._x";
constexpr const char* kRightCorner = COUNTER_CLIP "._x";
constexpr const char* kLeftCorner = "_root.HUDMovieBaseInstance.BottomLeftLockInstance._x";
constexpr const char* kLeftName = "ArrowCountLeft";
constexpr double kLeftDepth = 100.0;
constexpr const char* kLeftX = COUNTER_CLIP ".ArrowCountLeft._x";
constexpr const char* kLeftScale = COUNTER_CLIP ".ArrowCountLeft._xscale";
constexpr const char* kLeftAlpha = COUNTER_CLIP ".ArrowCountLeft._alpha";
constexpr const char* kLeftRemove = COUNTER_CLIP ".ArrowCountLeft.removeMovieClip";
constexpr const char* kLeftText = COUNTER_CLIP ".ArrowCountLeft.ArrowNumInstance.htmlText";
constexpr const char* kLeftTextX = COUNTER_CLIP ".ArrowCountLeft.ArrowNumInstance._x";
constexpr const char* kLeftTextWidth = COUNTER_CLIP ".ArrowCountLeft.ArrowNumInstance._width";
constexpr const char* kLeftTextScale = COUNTER_CLIP ".ArrowCountLeft.ArrowNumInstance._xscale";
constexpr const char* kLeftTextHtml = COUNTER_CLIP ".ArrowCountLeft.ArrowNumInstance.html";
#undef COUNTER_CLIP
// The text field the vanilla HUD's ShowArrowCount writes "name (count)" into,
// and its parents, probed once so the log shows which exist.
// See: docs/commentary/tes_runtime_guns.md#hud
constexpr const char* kCountText =
    "_root.HUDMovieBaseInstance.ArrowInfoInstance.ArrowCountInstance.ArrowNumInstance.text";
constexpr const char* kProbes[] = {
    "_root.HUDMovieBaseInstance",
    "_root.HUDMovieBaseInstance.ArrowInfoInstance",
    "_root.HUDMovieBaseInstance.ArrowInfoInstance.ArrowCountInstance",
    "_root.HUDMovieBaseInstance.ArrowInfoInstance.ArrowCountInstance.ArrowNumInstance",
    kCountText};

using InvokeFn = bool (*)(void* movie, void* a, void* result, const char* name,
                          void* args, std::uint32_t count, bool displayObj);
using SetStringFn = void (*)(void* value, const char* text);
using SetVariableFn = void (*)(void* movie, const char* name, void* value, std::uint32_t flags);
using GetVariableFn = bool (*)(void* movie, void* value, const char* name);
using InvokePathFn = bool (*)(void* movie, const char* name, void* result, void* args, std::uint32_t count);

InvokeFn    g_origInvoke = nullptr;
SetStringFn g_setString = nullptr;
const char* g_showArrowCount = nullptr;
bool        g_probed = false;
void*       g_view = nullptr;

// What the player holds, written into the engine's next counter message.
struct Shown {
    std::string right, left;
};
Shown      g_shown;
std::mutex g_shownLock;

Shown NowShown() {
    std::lock_guard<std::mutex> lock(g_shownLock);
    return g_shown;
}

// The GFxMovieView behind the engine's Invoke wrapper: its first argument
// is the root GFxValue's ObjectInterface, whose first field is the movie.
void* MovieView(void* objectInterface) {
    return objectInterface ? At<void*>(objectInterface, 0) : nullptr;
}

// Once: which of the counter's paths the loaded HUD movie has.
void ProbeMovie(void* movie) {
    g_probed = true;
    for (const char* path : kProbes) {
        alignas(8) char value[kValueSize] = {};
        const bool found = VCall<GetVariableFn>(movie, kVtGetVariable)(movie, value, path);
        Log("hud: %s -> %s (type %u)", path, found ? "found" : "missing",
            *reinterpret_cast<std::uint32_t*>(value + kValueType));
    }
}

// Calls the counter clip's `method` with no argument, or with the number `frame`.
void CallCounter(void* movie, const char* method, double frame) {
    alignas(8) char arg[kValueSize] = {};
    alignas(8) char result[kValueSize] = {};
    *reinterpret_cast<std::uint32_t*>(arg + kValueType) = kTypeNumber;
    *reinterpret_cast<double*>(arg + kValueData) = frame;
    VCall<InvokePathFn>(movie, kVtInvokePath)(movie, method, result, arg, frame > 0.0 ? 1 : 0);
}

void SetNumber(char* value, double number) {
    *reinterpret_cast<std::uint32_t*>(value + kValueType) = kTypeNumber;
    *reinterpret_cast<double*>(value + kValueData) = number;
}

void WriteNumber(void* movie, const char* path, double number) {
    alignas(8) char value[kValueSize] = {};
    SetNumber(value, number);
    VCall<SetVariableFn>(movie, kVtSetVariable)(movie, path, value, 0);
}

void WriteText(void* movie, const char* path, const char* text) {
    alignas(8) char value[kValueSize] = {};
    g_setString(value, text);
    VCall<SetVariableFn>(movie, kVtSetVariable)(movie, path, value, 0);
}

// False when the movie has no number at `path`.
bool ReadNumber(void* movie, const char* path, double* number) {
    alignas(8) char value[kValueSize] = {};
    if (!VCall<GetVariableFn>(movie, kVtGetVariable)(movie, value, path)) return false;
    if (*reinterpret_cast<std::uint32_t*>(value + kValueType) != kTypeNumber) return false;
    *number = *reinterpret_cast<double*>(value + kValueData);
    return true;
}

// Makes the left counter; false in a HUD movie without the clips it is copied from or placed by.
bool MakeLeftCounter(void* movie) {
    double x = 0.0, right = 0.0, left = 0.0, textX = 0.0, textWidth = 0.0;
    if (!ReadNumber(movie, kRightX, &x) || !ReadNumber(movie, kRightCorner, &right) ||
        !ReadNumber(movie, kLeftCorner, &left)) return false;
    alignas(8) char args[2 * kValueSize] = {};
    alignas(8) char result[kValueSize] = {};
    g_setString(args, kLeftName);
    SetNumber(args + kValueSize, kLeftDepth);
    VCall<InvokePathFn>(movie, kVtInvokePath)(movie, kCopyCounter, result, args, 2);
    if (!ReadNumber(movie, kLeftTextX, &textX) || !ReadNumber(movie, kLeftTextWidth, &textWidth)) return false;
    WriteNumber(movie, kLeftX, left - right - x);
    WriteNumber(movie, kLeftScale, -100.0);
    WriteNumber(movie, kLeftAlpha, 100.0);
    WriteNumber(movie, kLeftTextX, textX + textWidth);
    WriteNumber(movie, kLeftTextScale, -100.0);
    WriteNumber(movie, kLeftTextHtml, 1.0);
    Log("hud: left counter at %.1f (right one %.1f; corners %.1f, %.1f)", left - right - x, x, left, right);
    return true;
}

// The left gun's counter, made at a pair's first write and removed with the pair. False when it cannot be shown.
bool WriteLeft(void* movie, const std::string& text) {
    double x = 0.0;
    const bool made = ReadNumber(movie, kLeftX, &x);
    if (text.empty()) {
        if (made) CallCounter(movie, kLeftRemove, 0.0);
        return true;
    }
    if (!made && !MakeLeftCounter(movie)) return false;
    WriteText(movie, kLeftText, ("<p align='left'>" + text + "</p>").c_str());
    return true;
}

// The counters show the magazines and stay up; a HUD movie with no place for the left one shows both in one.
void WriteMagazine(void* movie) {
    if (!g_probed) ProbeMovie(movie);
    const Shown shown = NowShown();
    const bool apart = WriteLeft(movie, shown.left);
    if (shown.right.empty()) return CallCounter(movie, kCounterFade, 0.0);
    WriteText(movie, kCountText, (apart ? shown.right : shown.left + "  " + shown.right).c_str());
    CallCounter(movie, kCounterPlay, kCounterShownFrame);
    CallCounter(movie, kCounterStop, kCounterShownFrame);
}

bool InvokeHook(void* movie, void* a, void* result, const char* name, void* args,
                std::uint32_t count, bool displayObj) {
    const bool counter = name == g_showArrowCount && args && count == kArgCount;
    const bool r = g_origInvoke(movie, a, result, name, args, count, displayObj);
    void* view = MovieView(movie);
    if (counter && view) g_view = view;
    if (counter && view && !NowShown().right.empty()) WriteMagazine(view);
    return r;
}

// The one `call Invoke` that follows `lea r9, [ShowArrowCount]` in
// HUDMenu::ProcessMessage.
std::uintptr_t ShowArrowCountCall(std::uintptr_t fn, std::uintptr_t invoke) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(fn);
    for (std::size_t i = 0; i + 7 < kScanBytes; ++i) {
        if (p[i] != 0x4C || p[i + 1] != 0x8D || p[i + 2] != 0x0D) continue;
        const std::int32_t rel = *reinterpret_cast<const std::int32_t*>(p + i + 3);
        if (fn + i + 7 + rel != reinterpret_cast<std::uintptr_t>(g_showArrowCount)) continue;
        return FindCallTo(fn + i, 0x40, invoke);
    }
    return 0;
}

}  // namespace

bool InstallHud() {
    const std::uintptr_t invoke = Resolve("GFxMovieView::Invoke", ids::kGfxInvoke, nullptr);
    const std::uintptr_t setString = Resolve("GFxValue::SetString", ids::kGfxSetString, nullptr);
    const std::uintptr_t name = Resolve("ShowArrowCount", ids::kShowArrowCountName, nullptr);
    const std::uintptr_t handler = Resolve("HUDMenu::ProcessMessage", ids::kHudProcessMessage, nullptr);
    if (!invoke || !setString || !name || !handler) return false;
    g_origInvoke = reinterpret_cast<InvokeFn>(invoke);
    g_setString = reinterpret_cast<SetStringFn>(setString);
    g_showArrowCount = reinterpret_cast<const char*>(name);
    const std::uintptr_t site = ShowArrowCountCall(handler, invoke);
    if (!site) {
        Log("hud: no ShowArrowCount call in HUDMenu::ProcessMessage");
        return false;
    }
    return PatchCall(site, reinterpret_cast<void*>(&InvokeHook), "ShowArrowCount");
}

void HudSetMagazines(const std::string& right, const std::string& left) {
    {
        std::lock_guard<std::mutex> lock(g_shownLock);
        if (right == g_shown.right && left == g_shown.left) return;
        g_shown = {right, left};
    }
    if (g_view) PostToUiTask([]() { WriteMagazine(g_view); });
}

}  // namespace tesruntime
