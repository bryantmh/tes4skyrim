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

// The input devices, as an event (+8) and the control map number them; VR's hand controllers come after.
constexpr std::uint32_t kKeyboard = 0;
constexpr std::uint32_t kMouse = 1;
constexpr std::uint32_t kGamepad = 2;

// The ControlMap's gameplay context (+0x60, the first of its contexts) holds one array of mappings for each device:
// {name, key at +8}, 0x18 bytes each, the array's count at +0x10. The loop that looks a control up reads the same on
// 1.6.1170 (0xcd599e), 1.7.104 (0xcefdee), 1.5.97 (0xc11fbc) and VR (0xc4e95c).
constexpr std::size_t kOffGameplayContext = 0x60;
constexpr std::size_t kMappingArraySize = 0x18;
constexpr std::size_t kOffMappingCount = 0x10;
constexpr std::size_t kMappingSize = 0x18;
constexpr std::size_t kOffMappingKey = 8;
constexpr std::uint32_t kKeyBits = 0xffff;
constexpr std::uint32_t kUnbound = 0xff;

struct Named {
    std::uint32_t key;
    const char* name;
};
constexpr Named kMouseNames[] = {{0, "Left Mouse"}, {1, "Right Mouse"}, {2, "Middle Mouse"}, {3, "Mouse 4"},
                                 {4, "Mouse 5"},    {5, "Mouse 6"},     {6, "Mouse 7"},      {7, "Mouse 8"},
                                 {8, "Wheel Up"},   {9, "Wheel Down"}};
constexpr Named kPadNames[] = {{0x1000, "A"}, {0x2000, "B"}, {0x4000, "X"}, {0x8000, "Y"},
                               {0x0100, "LB"}, {0x0200, "RB"}, {0x9, "LT"}, {0xa, "RT"},
                               {0xb, "Left Stick"}, {0xc, "Right Stick"}, {0x40, "L3"}, {0x80, "R3"},
                               {0x10, "Start"}, {0x20, "Back"}, {0x1, "D-pad Up"}, {0x2, "D-pad Down"},
                               {0x4, "D-pad Left"}, {0x8, "D-pad Right"}};

// gen_rope_prompt_swf.py's ICONS, in its order: Skyrim's own names for its key icons.
constexpr const char* kIcons[] = {
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X",
    "Y", "Z", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "Esc", "Hyphen", "Equal", "Backspace", "Tab", "Bracketleft",
    "Bracketright", "Enter", "L-Ctrl", "Semicolon", "Quotesingle", "Tilde", "L-Shift", "Backslash", "Comma", "Period",
    "Slash", "R-Shift", "NumPadMult", "L-Alt", "Space", "CapsLock", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9",
    "F10", "F11", "F12", "ScrollLock", "NumPad9", "NumPadMinus", "NumPadPlus", "NumPad0", "NumPadDec", "R-Ctrl",
    "NumPadDivide", "R-Alt", "Pause", "Home", "Up", "PgUp", "Left", "Right", "End", "Down", "PgDn", "Insert", "Delete",
    "Mouse1", "Mouse2", "Mouse3", "Mouse4", "Mouse5", "Mouse6", "Mouse7", "Mouse8", "Wheel", "360_A", "360_B", "360_X",
    "360_Y", "360_LB", "360_RB", "360_LT", "360_RT", "360_LS", "360_RS", "360_L3", "360_R3", "360_Start", "360_Back"};
// The keyboard's by DirectInput scan code; a letter or digit is looked up by its name in the player's own layout first.
constexpr Named kKeyIcons[] = {
    {1, "Esc"}, {2, "1"}, {3, "2"}, {4, "3"}, {5, "4"}, {6, "5"}, {7, "6"}, {8, "7"}, {9, "8"}, {10, "9"}, {11, "0"},
    {12, "Hyphen"}, {13, "Equal"}, {14, "Backspace"}, {15, "Tab"}, {26, "Bracketleft"}, {27, "Bracketright"}, {28, "Enter"},
    {29, "L-Ctrl"}, {39, "Semicolon"}, {40, "Quotesingle"}, {41, "Tilde"}, {42, "L-Shift"}, {43, "Backslash"}, {51, "Comma"},
    {52, "Period"}, {53, "Slash"}, {54, "R-Shift"}, {55, "NumPadMult"}, {56, "L-Alt"}, {57, "Space"}, {58, "CapsLock"},
    {59, "F1"}, {60, "F2"}, {61, "F3"}, {62, "F4"}, {63, "F5"}, {64, "F6"}, {65, "F7"}, {66, "F8"}, {67, "F9"}, {68, "F10"},
    {70, "ScrollLock"}, {73, "NumPad9"}, {74, "NumPadMinus"}, {78, "NumPadPlus"}, {82, "NumPad0"}, {83, "NumPadDec"},
    {87, "F11"}, {88, "F12"}, {0x9d, "R-Ctrl"}, {0xb5, "NumPadDivide"}, {0xb8, "R-Alt"}, {0xc5, "Pause"}, {0xc7, "Home"},
    {0xc8, "Up"}, {0xc9, "PgUp"}, {0xcb, "Left"}, {0xcd, "Right"}, {0xcf, "End"}, {0xd0, "Down"}, {0xd1, "PgDn"},
    {0xd2, "Insert"}, {0xd3, "Delete"}};
constexpr Named kMouseIcons[] = {{0, "Mouse1"}, {1, "Mouse2"}, {2, "Mouse3"}, {3, "Mouse4"}, {4, "Mouse5"},
                                 {5, "Mouse6"}, {6, "Mouse7"}, {7, "Mouse8"}, {8, "Wheel"},  {9, "Wheel"}};
constexpr Named kPadIcons[] = {{0x1000, "360_A"}, {0x2000, "360_B"}, {0x4000, "360_X"}, {0x8000, "360_Y"},
                               {0x0100, "360_LB"}, {0x0200, "360_RB"}, {0x9, "360_LT"}, {0xa, "360_RT"},
                               {0xb, "360_LS"}, {0xc, "360_RS"}, {0x40, "360_L3"}, {0x80, "360_R3"},
                               {0x10, "360_Start"}, {0x20, "360_Back"}};

// What the player presses: its name, and its icon by its place in kIcons (-1: Skyrim has none).
struct Key {
    std::string name;
    int icon = -1;
    bool operator==(const Key&) const = default;
};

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

template <std::size_t N>
std::string NameIn(const Named (&names)[N], std::uint32_t key, const char* fallback) {
    for (const Named& named : names) {
        if (named.key == key) return named.name;
    }
    return fallback;
}

// The key bound to `control` on `device`; kUnbound when none is.
std::uint32_t BoundKey(std::uint32_t device, const char* control) {
    void** slot = ControlMapSlot();
    void* context = slot && *slot ? At<void*>(*slot, kOffGameplayContext) : nullptr;
    if (!context) return kUnbound;
    const std::size_t array = device * kMappingArraySize;
    char* mapping = At<char*>(context, array);
    const std::uint32_t count = At<std::uint32_t>(context, array + kOffMappingCount);
    for (std::uint32_t i = 0; mapping && i < count; ++i, mapping += kMappingSize) {
        const char* name = At<const char*>(mapping, 0);
        if (name && _stricmp(name, control) == 0) return At<std::uint32_t>(mapping, kOffMappingKey) & kKeyBits;
    }
    return kUnbound;
}

// A keyboard key by the name Windows gives it in the player's language; `fallback` when it has none.
std::string KeyboardName(std::uint32_t scan, const char* fallback) {
    wchar_t wide[32] = {};
    char name[96] = {};
    const LONG code = static_cast<LONG>((scan & 0x7f) << 16 | (scan & 0x80) << 17);
    if (!GetKeyNameTextW(code, wide, static_cast<int>(std::size(wide)))) return fallback;
    WideCharToMultiByte(CP_UTF8, 0, wide, -1, name, sizeof name, nullptr, nullptr);
    return name[0] ? name : fallback;
}

int IconNamed(const std::string& name) {
    for (std::size_t i = 0; i < std::size(kIcons); ++i) {
        if (name == kIcons[i]) return static_cast<int>(i);
    }
    return -1;
}

// What the player presses for `control` on `device`; the control's own name when it is bound to nothing we can name.
Key KeyFor(std::uint32_t device, const char* control) {
    if (device > kGamepad) return {control};
    if (device == kGamepad) {
        const std::uint32_t button = BoundKey(kGamepad, control);
        return {NameIn(kPadNames, button, control), IconNamed(NameIn(kPadIcons, button, ""))};
    }
    const std::uint32_t key = BoundKey(kKeyboard, control);
    if (key == kUnbound) {
        const std::uint32_t button = BoundKey(kMouse, control);
        return {NameIn(kMouseNames, button, control), IconNamed(NameIn(kMouseIcons, button, ""))};
    }
    const std::string name = KeyboardName(key, control);
    const int icon = name.size() == 1 ? IconNamed(name) : -1;
    return {name, icon >= 0 ? icon : IconNamed(NameIn(kKeyIcons, key, ""))};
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
