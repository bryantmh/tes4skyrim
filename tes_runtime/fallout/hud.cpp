#include "hud.h"

#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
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
bool   g_gun = false;
int    g_rounds = 0, g_carried = 0;
std::string g_text;

// New Vegas's "loaded/reserve": the reserve is the inventory less what is loaded.
const char* MagazineText() {
    const int loaded = g_rounds < g_carried ? g_rounds : g_carried;
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%d/%d", loaded, g_carried - loaded);
    g_text = buf;
    return g_text.c_str();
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

// The counter shows the magazine and stays up.
void WriteMagazine(void* movie) {
    if (!g_probed) ProbeMovie(movie);
    alignas(8) char value[kValueSize] = {};
    g_setString(value, MagazineText());
    VCall<SetVariableFn>(movie, kVtSetVariable)(movie, kCountText, value, 0);
    CallCounter(movie, kCounterPlay, kCounterShownFrame);
    CallCounter(movie, kCounterStop, kCounterShownFrame);
}

bool InvokeHook(void* movie, void* a, void* result, const char* name, void* args,
                std::uint32_t count, bool displayObj) {
    const bool counter = name == g_showArrowCount && args && count == kArgCount;
    const bool r = g_origInvoke(movie, a, result, name, args, count, displayObj);
    void* view = MovieView(movie);
    if (counter && view) g_view = view;
    if (counter && g_gun && view) WriteMagazine(view);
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

void HudSetMagazine(bool gun, int rounds, int carried) {
    const bool same = gun == g_gun && rounds == g_rounds && carried == g_carried;
    const bool dropped = g_gun && !gun;
    g_gun = gun;
    g_rounds = rounds;
    g_carried = carried;
    if (!g_view || same) return;
    if (gun) PostToUiTask([]() { if (g_gun && g_view) WriteMagazine(g_view); });
    if (dropped) PostToUiTask([]() { if (!g_gun && g_view) CallCounter(g_view, kCounterFade, 0.0); });
}

}  // namespace tesruntime
