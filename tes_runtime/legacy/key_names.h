// The player's keys as the control map binds them, and what a prompt calls them: the key's name in the player's
// language, a mouse or controller button's, and Skyrim's icon for it.

#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace tesruntime {

// The input devices, as an event (+8) and the control map number them; VR's hand controllers come after.
constexpr std::uint32_t kKeyboard = 0;
constexpr std::uint32_t kMouse = 1;
constexpr std::uint32_t kGamepad = 2;

constexpr std::uint32_t kUnbound = 0xff;

// A key code and what it is called.
struct Named {
    std::uint32_t key;
    const char* name;
};

template <std::size_t N>
std::string NameIn(const Named (&names)[N], std::uint32_t key, const char* fallback) {
    for (const Named& named : names) {
        if (named.key == key) return named.name;
    }
    return fallback;
}

// What the player presses: its name, and its icon by its place in kIcons (-1: Skyrim has none).
struct Key {
    std::string name;
    int icon = -1;
    bool operator==(const Key&) const = default;
};

// The key bound to `control` in the gameplay context on `device`; kUnbound when none is.
std::uint32_t BoundKey(std::uint32_t device, const char* control);

// What the player presses for `control` on `device`; the control's own name when it is bound to nothing we can name.
Key KeyFor(std::uint32_t device, const char* control);

}  // namespace tesruntime
