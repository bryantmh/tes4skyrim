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
    // The actor's combat target, or null.
    void* (*combatTarget)(void* actor) = nullptr;
    // A menu that stops the world is open.
    bool (*gamePaused)() = nullptr;
    bool (*killPlayerAttackers)(std::uint32_t ally) = nullptr;
    bool (*punch)(const char* target) = nullptr;
    // `strike`: the same attack with the weapon in hand.
    bool (*strike)(const char* target) = nullptr;
    // The TES part's `press`: controls held down, or let go.
    bool (*press)(const char* controls, bool down) = nullptr;
    float (*position)(std::uint32_t ref, int axis) = nullptr;
    float (*distance)(std::uint32_t from, std::uint32_t to) = nullptr;
    void (*placeHere)(std::uint32_t ref, float x, float y, float z, float zRot) = nullptr;
    // The actor picks its package again.
    void (*reevaluate)(void* actor) = nullptr;
    // Carries the player past a follower standing on the way to (x, y); false when none does.
    bool (*pastFollower)() = nullptr;
    // The test runner's `pick` on a menu of a part's own: the class and
    // birthsign menus (Morrowind part), the terminal screen (Fallout part).
    bool (*pickMenu)(const char* name) = nullptr;
    bool (*pickTerminal)(const char* text) = nullptr;
    // Custom skills (custom_skills.h): a use paid with the engine game
    // setting `setting`'s value, and an actor's level into `out`.
    bool (*customSkillUse)(const char* skill, const char* setting) = nullptr;
    bool (*customSkillLevel)(void* actor, const char* skill, float* out) = nullptr;
    // Whether a form is a converted Fallout plugin's: one that ships guns.
    bool (*falloutForm)(std::uint32_t form) = nullptr;
    // How many ranks of a More Perks star (its lowercase key) the player holds.
    int (*perkHeld)(const char* star) = nullptr;
    // The points a perk adds to an actor's skill with `weapon` (legacy/perk_powers.h).
    // Fallout's karma notice with its icon (legacy/karma_notice.h): shown,
    // false when it cannot be; and closed once its time is up.
    bool (*karmaNotice)(int kind, const char* text) = nullptr;
    void (*karmaNoticeTick)() = nullptr;
    // The Fallout part's limb severing (legacy/sever.h), told by the shared
    // death sink (legacy/game_calls_query.cpp) the moment an actor begins dying.
    void (*actorDying)(void* actor) = nullptr;
    // Weapon condition (legacy/condition.h): told of each shot a gun fires, and the 0-1 condition of the
    // `weapon` an actor holds.
    void (*gunShot)(void* actor, void* weapon, bool left) = nullptr;
    float (*heldCondition)(void* actor, void* weapon) = nullptr;
    // The chance, 0-1, that the gun jams now: as its reload ends, or on a trigger pull.
    float (*jamChance)(void* actor, void* weapon, bool afterReload) = nullptr;
    // The player's attribute by its TES3 index (0 Strength .. 7 Luck), 0-100, Fallout's SPECIAL a tenth of it; false
    // while the character sheet is off, when no attribute is real.
    bool (*playerAttribute)(int index, float* out) = nullptr;
    // The test runner's `steer`: the player goes to a point at the controls; there yet, making no headway, let go.
    void (*steer)(float x, float y, float z, bool walking) = nullptr;
    void (*steerThen)(float x, float y, float z) = nullptr;
    bool (*steerDone)() = nullptr;
    bool (*steerStuck)() = nullptr;
    void (*steerStop)() = nullptr;
};

Peers& PeerCalls();

// How many ranks of a More Perks star the player holds; 0 while that part is off.
inline int PerkHeld(const char* star) {
    const auto held = PeerCalls().perkHeld;
    return held ? held(star) : 0;
}

}  // namespace tesruntime
