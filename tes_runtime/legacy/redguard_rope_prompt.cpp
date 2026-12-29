#include "redguard_rope_prompt.h"

#include <windows.h>

#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

#include "addresses.h"
#include "custom_menu.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "key_names.h"
#include "log.h"
#include "main_thread.h"
#include "main_tick.h"
#include "settings.h"

namespace tesruntime::redguard {

namespace {

constexpr const char* kMovie = "redguard_rope_prompt";
constexpr int kTickMs = 100;
// How long the last physics step's word holds: none is sent while he swims or the game is paused.
constexpr ULONGLONG kLapseMs = 500;
constexpr const char* kHiddenBy[] = {"Loading Menu", mw::ids::kVanillaDialogueMenu};

// gen_rope_prompt_swf.py's layout, in stage pixels: hints, the key cap's text inset and end pieces, the gaps.
constexpr int kHints = 4;
constexpr double kStageMiddle = 640;
constexpr double kCapPad = 9;
constexpr double kCapEnd = 6;
constexpr double kCapLeast = 26;
constexpr double kLabelGap = 8;
constexpr double kHintGap = 28;
constexpr double kIconHeight = 30;
constexpr double kIconGap = 2;
constexpr double kIconRise = 2;
constexpr int kIconsAHint = 2;

// PlayerInputHandler::CanProcess(this, InputEvent*), slot 1 on every build: PlayerControls' event loop asks each
// handler about each event (1.6.1170 0x79ab8a, 1.7.104 0x7b01d2, 1.5.97 0x706cb6, VR 0x72dd16). An event's type is at
// +0xC (0 a button, 3 a thumbstick, whose x and y are at +0x28).
constexpr std::size_t kCanProcessSlot = 1;
constexpr std::uint32_t kTypeThumbstick = 3;
constexpr std::size_t kOffStick = 0x28;
// A stick pushed less than this is one left to rest.
constexpr float kStickUsed = 0.3f;

// The keys of a hint and what they do.
struct Hint {
    std::vector<Key> keys;
    std::string label;
    bool operator==(const Hint&) const = default;
};

using CanProcessFn = bool (*)(void* handler, void* event);
CanProcessFn g_canProcess = nullptr;

std::atomic<std::uint32_t> g_device{kKeyboard};
std::atomic<RopePrompt> g_prompt{RopePrompt::kNone};
std::atomic<ULONGLONG> g_toldAt{0};
std::atomic<bool> g_enabled{true};
std::vector<Hint> g_hints;  // UI time only
bool g_shown = false;       // UI time only

CustomMenu& Menu() {
    static CustomMenu menu("RedguardRopePrompt", kMovie, true);
    return menu;
}

std::vector<Hint> HintsFor(RopePrompt prompt, std::uint32_t device) {
    const Key activate = KeyFor(device, "Activate");
    if (prompt == RopePrompt::kNear) return {{{activate}, "Grab rope"}};
    std::vector<Hint> hints;
    if (device >= kGamepad) {
        const Key stick = KeyFor(device, "Move");
        hints = {{{stick}, "Left and right in turn to swing"}, {{stick}, "Up and down to climb"}};
    } else {
        hints = {{{KeyFor(device, "Strafe Left"), KeyFor(device, "Strafe Right")}, "Alternate to swing"},
                 {{KeyFor(device, "Forward"), KeyFor(device, "Back")}, "Climb"}};
    }
    hints.push_back({{KeyFor(device, "Jump")}, "Leap off"});
    hints.push_back({{activate}, "Let go"});
    return hints;
}

std::string Path(int hint, const char* rest) { return "_root.Hints.Hint" + std::to_string(hint) + rest; }

void Put(int hint, const char* rest, double value) { Menu().SetNumber(Path(hint, rest).c_str(), value); }

// The width of a field's text as the movie draws it, on whole pixels.
double TextWidth(int hint, const char* rest) {
    double width = 0;
    Menu().GetNumber(Path(hint, rest).c_str(), &width);
    return std::ceil(width);
}

// Shows icon `key` (-1: none) in place `n` of a hint, `x` along; its width, 0 without one.
double LayIcon(int hint, int n, int key, double x) {
    const std::string icon = ".Icon" + std::to_string(n);
    const double frame = key + 2;
    Menu().InvokeNumber(Path(hint, (icon + ".gotoAndStop").c_str()).c_str(), &frame, 1, nullptr);
    Put(hint, (icon + "._visible").c_str(), key >= 0 ? 1 : 0);
    if (key < 0) return 0;
    for (const char* scale : {"._xscale", "._yscale"}) Put(hint, (icon + scale).c_str(), 100);
    double width = 0, height = 0;
    Menu().GetNumber(Path(hint, (icon + "._width").c_str()).c_str(), &width);
    Menu().GetNumber(Path(hint, (icon + "._height").c_str()).c_str(), &height);
    if (width <= 0 || height <= 0) return 0;
    const double scale = kIconHeight / height;
    for (const char* axis : {"._xscale", "._yscale"}) Put(hint, (icon + axis).c_str(), 100 * scale);
    Put(hint, (icon + "._x").c_str(), x);
    Put(hint, (icon + "._y").c_str(), -kIconRise);
    return std::ceil(width * scale);
}

// Lays a hint's keys as Skyrim's icons; their width, 0 when one has none (a movie replaced by a mod may lack them too).
double LayIcons(int hint, const std::vector<Key>& keys) {
    double x = 0;
    bool all = true;
    for (int n = 0; n < kIconsAHint; ++n) {
        const bool used = n < static_cast<int>(keys.size());
        const double width = LayIcon(hint, n, used ? keys[n].icon : -1, x);
        all = all && (!used || width > 0);
        if (used) x += width + kIconGap;
    }
    if (all) return x - kIconGap;
    for (int n = 0; n < kIconsAHint; ++n) LayIcon(hint, n, -1, 0);
    return 0;
}

// Lays a hint's keys as one drawn cap with their names, or hides it; its width.
double LayCap(int hint, const std::vector<Key>& keys, bool shown) {
    for (const char* piece : {".CapLeft._visible", ".CapMiddle._visible", ".CapRight._visible", ".Key._visible"}) {
        Put(hint, piece, shown ? 1 : 0);
    }
    if (!shown) return 0;
    std::string names;
    for (const Key& key : keys) names += (names.empty() ? "" : " / ") + key.name;
    Menu().SetText(Path(hint, ".Key.text").c_str(), names.c_str());
    const double text = TextWidth(hint, ".Key.textWidth");
    const double cap = std::fmax(kCapLeast, text + 2 * kCapPad);
    Put(hint, ".CapMiddle._width", cap - kCapEnd);
    Put(hint, ".CapRight._x", cap - kCapEnd);
    Put(hint, ".Key._x", std::floor((cap - text) / 2));
    return cap;
}

// Writes the hints and sets them side by side, the row centered.
void Lay() {
    double x = 0;
    for (int i = 0; i < kHints; ++i) {
        const bool used = i < static_cast<int>(g_hints.size());
        Put(i, "._visible", used ? 1 : 0);
        if (!used) continue;
        Menu().SetText(Path(i, ".Label.text").c_str(), g_hints[i].label.c_str());
        const double icons = LayIcons(i, g_hints[i].keys);
        const double keys = icons + LayCap(i, g_hints[i].keys, icons <= 0);
        Put(i, ".Label._x", keys + kLabelGap);
        Put(i, "._x", x);
        x += keys + kLabelGap + TextWidth(i, ".Label.textWidth") + kHintGap;
    }
    Menu().SetNumber("_root.Hints._x", std::floor(kStageMiddle - (x - kHintGap) / 2));
}

// What to show now: nothing while it is switched off, untold, or a menu holds the screen.
RopePrompt Wanted() {
    if (!g_enabled || GetTickCount64() - g_toldAt > kLapseMs || PausingMenuCount() > 0) return RopePrompt::kNone;
    for (const char* menu : kHiddenBy) {
        if (EngineMenuOpen(menu)) return RopePrompt::kNone;
    }
    return g_prompt;
}

void Tick() {
    const RopePrompt prompt = Wanted();
    if (prompt == RopePrompt::kNone) {
        if (g_shown) Menu().Close();
        g_shown = false;
        return;
    }
    if (!Menu().Install()) return;
    std::vector<Hint> hints = HintsFor(prompt, g_device);
    const bool changed = hints != g_hints;
    g_hints = std::move(hints);
    if (!g_shown) {
        g_shown = true;
        Menu().Open();
    } else if (changed && Menu().IsOpen()) {
        Lay();
    }
}

// The device of a key pressed or a stick pushed.
void NoteDevice(void* event) {
    const std::uint32_t type = At<std::uint32_t>(event, mw::ids::kOffInputType);
    bool used = false;
    if (type == mw::ids::kInputButton) {
        used = At<float>(event, ButtonValueOffset()) != 0.0f;
    } else if (type == kTypeThumbstick) {
        used = std::hypot(At<float>(event, kOffStick), At<float>(event, kOffStick + sizeof(float))) > kStickUsed;
    }
    if (used) g_device = At<std::uint32_t>(event, mw::ids::kOffInputDevice);
}

bool CanProcess(void* handler, void* event) {
    if (event) NoteDevice(event);
    return g_canProcess(handler, event);
}

}  // namespace

// JumpHandler::ProcessButton reads it there on 1.6.1170, 1.7.104 and 1.5.97 (+0x28) and on VR (0x730fba, +0x30).
std::size_t ButtonValueOffset() { return IsVr() ? 0x30 : 0x28; }

bool InstallRopePrompt(void** vtable) {
    WatchSetting(kRopeHints, [](int value) { g_enabled = value != 0; });
    MenuInput input;
    input.opened = Lay;
    Menu().SetInput(input);
    g_canProcess = reinterpret_cast<CanProcessFn>(vtable[kCanProcessSlot]);
    return PatchVtableSlot(vtable, kCanProcessSlot, reinterpret_cast<void*>(&CanProcess), "JumpHandler::CanProcess") !=
           nullptr;
}

void TellRopePrompt(RopePrompt prompt) {
    g_prompt = prompt;
    g_toldAt = GetTickCount64();
    if (prompt == RopePrompt::kNone) return;
    // Started by the first rope in reach, so a game without ropes never runs it.
    [[maybe_unused]] static const bool ticking = StartTick(mw::PostToUiThread, kTickMs, Tick);
}

}  // namespace tesruntime::redguard
