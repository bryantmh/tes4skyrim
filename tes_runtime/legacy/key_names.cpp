#include "key_names.h"

#include <windows.h>

#include <cstddef>
#include <iterator>

#include "custom_menu.h"
#include "engine.h"

namespace tesruntime {

namespace {

// The ControlMap's gameplay context (+0x60, the first of its contexts) holds one array of mappings for each device:
// {name, key at +8}, 0x18 bytes each, the array's count at +0x10. The loop that looks a control up reads the same on
// 1.6.1170 (0xcd599e), 1.7.104 (0xcefdee), 1.5.97 (0xc11fbc) and VR (0xc4e95c).
constexpr std::size_t kOffGameplayContext = 0x60;
constexpr std::size_t kMappingArraySize = 0x18;
constexpr std::size_t kOffMappingCount = 0x10;
constexpr std::size_t kMappingSize = 0x18;
constexpr std::size_t kOffMappingKey = 8;
constexpr std::uint32_t kKeyBits = 0xffff;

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

}  // namespace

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

}  // namespace tesruntime
