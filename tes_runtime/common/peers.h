// What one part of LegacyRuntime offers another without including its
// headers: each part fills in its own entries when it installs, and a caller
// finds null while that part is off. The parts' headers cannot be mixed in one
// translation unit (each has its own ids.h), which is why this is a table.
// See: tes_runtime/README.md#for-developers

#pragma once

#include <cstdint>

namespace tesruntime {

struct Peers {
    // The Morrowind part's: the frame clock every converted game's test runs
    // are stamped with (ms), its pace governor, its `defend`, `punch` (the
    // target's runtime FormID in hex), `follow` and placement calls (a
    // reference is a runtime FormID, 0 for the player).
    std::uint32_t (*gameMs)() = nullptr;
    bool (*setPace)(float speed) = nullptr;
    bool (*killPlayerAttackers)(std::uint32_t ally) = nullptr;
    bool (*punch)(const char* target) = nullptr;
    // `strike`: the same attack with the weapon in hand.
    bool (*strike)(const char* target) = nullptr;
    // The TES part's `press`: controls held down, or let go.
    bool (*press)(const char* controls, bool down) = nullptr;
    float (*position)(std::uint32_t ref, int axis) = nullptr;
    float (*distance)(std::uint32_t from, std::uint32_t to) = nullptr;
    void (*placeHere)(std::uint32_t ref, float x, float y, float z, float zRot) = nullptr;
    // The test runner's `pick` on a menu of a part's own: the class and
    // birthsign menus (Morrowind part), the terminal screen (Fallout part).
    bool (*pickMenu)(const char* name) = nullptr;
    bool (*pickTerminal)(const char* text) = nullptr;
    // Custom skills (custom_skills.h): a use paid with the engine game
    // setting `setting`'s value, and an actor's level into `out`.
    bool (*customSkillUse)(const char* skill, const char* setting) = nullptr;
    bool (*customSkillLevel)(void* actor, const char* skill, float* out) = nullptr;
    // Fallout's karma notice with its icon (legacy/karma_notice.h): shown,
    // false when it cannot be; and closed once its time is up.
    bool (*karmaNotice)(int kind, const char* text) = nullptr;
    void (*karmaNoticeTick)() = nullptr;
    // The Fallout part's limb severing (legacy/sever.h), told by the shared
    // death sink (legacy/game_calls_query.cpp) the moment an actor begins dying.
    void (*actorDying)(void* actor) = nullptr;
};

Peers& PeerCalls();

}  // namespace tesruntime
