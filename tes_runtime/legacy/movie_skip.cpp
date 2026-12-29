#include "movie_skip.h"

#include <windows.h>

#include <xinput.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <string>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "key_names.h"
#include "log.h"
#include "skip_prompt.h"

namespace tesruntime {

namespace {

// How long the key is held to skip, how long the prompt stays once every key is let go, and how fast it comes and goes.
constexpr float kHoldSeconds = 1.0f, kShownSeconds = 2.0f, kFadeSeconds = 0.25f;
// A slow frame counts as at most this much holding.
constexpr float kLongestStep = 0.1f;
// The loop turns every millisecond; the keys are read this often.
constexpr float kReadSeconds = 0.015f;
constexpr const char* kControl = "Activate";

// BGSMoviePlayer's "play on?" virtual, asked each turn of the loop: (this, whether the movie may be ended).
constexpr std::size_t kPlayOnSlot = 13;
constexpr std::size_t kPlayBinkLength = 0x80, kTurnLength = 0x300;
// A controller's triggers as the control map numbers them; every other button is its XInput bit.
constexpr std::uint32_t kLeftTrigger = 0x9, kRightTrigger = 0xa;

using PlayFn = bool (*)(void* player, const char* file, bool interruptible, bool, bool, bool, bool, bool, bool, bool);
using PlayOnFn = bool (*)(void* player, bool interruptible);
using DrawFn = void (*)(void* textures);
using XInputGetStateFn = DWORD(WINAPI*)(DWORD, XINPUT_STATE*);

PlayFn g_play = nullptr;
PlayOnFn g_playOn = nullptr;
DrawFn g_draw = nullptr;

// The movie a script is playing: only its own thread touches this.
struct Playing {
    bool skippable = false;
    // Every key was up once since it began: one still down from the menu before it neither shows the prompt nor skips.
    bool released = false;
    std::uint32_t device = kKeyboard;
    std::string key;
    long long turned = 0;
    float sinceRead = 0, held = 0, left = 0, shown = 0;
};
Playing g_playing;

// ------------------------------------------------------------- the keys

bool PadState(XINPUT_GAMEPAD* pad) {
    static const HMODULE library = LoadLibraryA("xinput1_4.dll");
    static const auto get =
        library ? reinterpret_cast<XInputGetStateFn>(GetProcAddress(library, "XInputGetState")) : nullptr;
    XINPUT_STATE state{};
    if (!get || get(0, &state) != ERROR_SUCCESS) return false;
    *pad = state.Gamepad;
    return true;
}

bool PadHolds(const XINPUT_GAMEPAD& pad, std::uint32_t button) {
    if (button == kLeftTrigger) return pad.bLeftTrigger > XINPUT_GAMEPAD_TRIGGER_THRESHOLD;
    if (button == kRightTrigger) return pad.bRightTrigger > XINPUT_GAMEPAD_TRIGGER_THRESHOLD;
    return button != kUnbound && (pad.wButtons & button) != 0;
}

// VR's hand controllers, asked of OpenVR as the game asks (SkyrimVR 0xc5f480: slot 34, a 0x40-byte state).
constexpr const char* kVrInterface = "IVRSystem_019";
constexpr std::size_t kControllerStateSlot = 34;
constexpr std::uint32_t kTrackedDevices = 16;
// The trigger of either hand: every controller has one as the same button, while Activate is another button on each
// kind (controlmapvr.txt), and shared with teleporting on the Vive's.
constexpr std::uint64_t kHandTrigger = 1ull << 33;
constexpr const char* kHandKey = "Trigger";

struct HandState {
    std::uint32_t packet;
    alignas(8) std::uint64_t pressed;
    std::uint64_t touched;
    float axes[10];
};
static_assert(sizeof(HandState) == 0x40);

using VrInterfaceFn = void* (*)(const char* version, int* error);
using HandStateFn = bool (*)(void* system, std::uint32_t device, HandState* state, std::uint32_t size);

// Every button held on any hand controller, one bit for each OpenVR button.
std::uint64_t HandButtons() {
    static const HMODULE library = GetModuleHandleA("openvr_api.dll");
    static const auto get =
        library ? reinterpret_cast<VrInterfaceFn>(GetProcAddress(library, "VR_GetGenericInterface")) : nullptr;
    int error = 0;
    void* system = get ? get(kVrInterface, &error) : nullptr;
    std::uint64_t buttons = 0;
    for (std::uint32_t device = 0; system && device < kTrackedDevices; ++device) {
        HandState state{};
        if (VCall<HandStateFn>(system, kControllerStateSlot)(system, device, &state, sizeof state)) buttons |= state.pressed;
    }
    return buttons;
}

// The Windows key of the skip control on the keyboard, else on the mouse; 0 when it is on neither, or on the wheel.
int WindowsKey() {
    constexpr int kButtons[] = {VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2};
    const std::uint32_t scan = BoundKey(kKeyboard, kControl);
    if (scan != kUnbound) {
        return static_cast<int>(MapVirtualKeyW((scan & 0x7f) | (scan & 0x80 ? 0xe000 : 0), MAPVK_VSC_TO_VK_EX));
    }
    const std::uint32_t button = BoundKey(kMouse, kControl);
    return button < std::size(kButtons) ? kButtons[button] : 0;
}

bool AnyWindowsKey() {
    for (int vk = VK_LBUTTON; vk < VK_OEM_CLEAR; ++vk) {
        if (GameKeyDown(vk)) return true;
    }
    return false;
}

// VR: the hand controllers, or the keyboard beside them.
bool ReadHands(bool* any) {
    const std::uint64_t held = HandButtons();
    const int vk = WindowsKey();
    *any = held != 0 || AnyWindowsKey();
    g_playing.key = kHandKey;
    return (held & kHandTrigger) != 0 || (vk && GameKeyDown(vk));
}

// Reads every key: which device is in use, whether anything is pressed, and whether the skip key is.
bool ReadKeys(bool* any) {
    if (IsVr()) return ReadHands(any);
    XINPUT_GAMEPAD pad{};
    const bool onPad = PadState(&pad) && (pad.wButtons || PadHolds(pad, kLeftTrigger) || PadHolds(pad, kRightTrigger));
    const bool onKeys = AnyWindowsKey();
    *any = onPad || onKeys;
    const std::uint32_t device = onPad ? kGamepad : onKeys ? kKeyboard : g_playing.device;
    if (device != g_playing.device || g_playing.key.empty()) {
        g_playing.device = device;
        g_playing.key = KeyFor(device, kControl).name;
    }
    if (onPad && PadHolds(pad, BoundKey(kGamepad, kControl))) return true;
    const int vk = WindowsKey();
    return vk && GameKeyDown(vk);
}

// ------------------------------------------------------------- the movie

// One turn's worth of holding and showing; true once the key was held long enough.
bool Skipped() {
    Playing& now = g_playing;
    const float step = SecondsSince(&now.turned, kLongestStep);
    now.sinceRead += step;
    now.shown = std::clamp(now.shown + (now.left > 0 ? step : -step) / kFadeSeconds, 0.0f, 1.0f);
    if (now.sinceRead < kReadSeconds) return false;
    bool any = false;
    const bool down = ReadKeys(&any);
    now.released = now.released || !any;
    any = any && now.released;
    const bool holds = down && any;
    now.held = holds ? now.held + now.sinceRead : 0;
    now.left = any ? kShownSeconds : now.left - now.sinceRead;
    now.sinceRead = 0;
    return now.held >= kHoldSeconds;
}

bool PlayOn(void* player, bool interruptible) {
    if (g_playing.skippable && Skipped()) {
        Log("movie: skipped");
        return false;
    }
    return g_playOn(player, interruptible);
}

void Draw(void* textures) {
    g_draw(textures);
    if (!g_playing.skippable || g_playing.shown <= 0) return;
    DrawSkipPrompt(g_playing.key, g_playing.shown, std::min(g_playing.held / kHoldSeconds, 1.0f));
}

bool Play(void* player, const char* file, bool interruptible, bool a, bool b, bool c, bool d, bool e, bool f, bool g) {
    g_playing = {};
    g_playing.skippable = interruptible;
    Log("movie: '%s'%s", file, interruptible ? ", hold to skip" : "");
    const bool played = g_play(player, file, interruptible, a, b, c, d, e, f, g);
    g_playing = {};
    ForgetSkipPrompt();
    return played;
}

}  // namespace

bool InstallMovieSkip() {
    const std::uintptr_t bink = Resolve("Game.PlayBink", mw::ids::kGamePlayBink, nullptr);
    const std::uintptr_t play = Resolve("movie play", mw::ids::kMoviePlay, nullptr);
    const std::uintptr_t turn = Resolve("movie turn", mw::ids::kMovieTurn, nullptr);
    const std::uintptr_t draw = Resolve("movie draw", mw::ids::kMovieDraw, nullptr);
    void** player = reinterpret_cast<void**>(VtableNamed(".?AVBGSMoviePlayer@@"));
    if (!bink || !play || !turn || !draw || !player || !InstallSkipPrompt()) return false;
    const std::uintptr_t playCall = FindCallTo(bink, kPlayBinkLength, play);
    const std::uintptr_t drawCall = FindCallTo(turn, kTurnLength, draw);
    if (!playCall || !drawCall) return false;
    g_play = reinterpret_cast<PlayFn>(play);
    g_draw = reinterpret_cast<DrawFn>(draw);
    g_playOn = reinterpret_cast<PlayOnFn>(player[kPlayOnSlot]);
    return PatchCall(drawCall, reinterpret_cast<void*>(&Draw), "movie draw") &&
           PatchVtableSlot(player, kPlayOnSlot, reinterpret_cast<void*>(&PlayOn), "BGSMoviePlayer play on") &&
           PatchCall(playCall, reinterpret_cast<void*>(&Play), "Game.PlayBink's play");
}

}  // namespace tesruntime
