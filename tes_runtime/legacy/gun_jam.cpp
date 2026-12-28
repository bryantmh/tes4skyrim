#include "gun_jam.h"

#include <mutex>
#include <random>
#include <unordered_set>

#include "fire.h"
#include "guns.h"
#include "log.h"
#include "peers.h"

namespace tesruntime {

namespace {

// gun_graph_falloutnv.py's variables and its RELOAD_STATE and JAM_STATE.
constexpr const char* kJamVar = "iGunJam";
constexpr const char* kEntryVar = "iGunEntry";
constexpr const char* kReloadSpeedVar = "fGunReloadSpeed";
constexpr int kReloadState = 2;
constexpr int kJamState = 4;

// Actor::SetReloadSpeed (@fnv 0x008c17c0): 1 + (Agility - fAgilityReloadBase) x fAgilityReloadModifier,
// the settings' defaults, which neither master overrides.
constexpr float kAgilityBase = 5.0f;
constexpr float kAgilityModifier = 0.1f;
constexpr int kAgility = 3;             // TES3's index
constexpr float kSpecialScale = 10.0f;  // an attribute is ten times Fallout's SPECIAL

// The Rapid Reload perk (perk_stars.py's text gives the same number).
constexpr float kRapidReload = 1.25f;

std::unordered_set<void*> g_jams;
std::mutex g_lock;

bool Rolls(void* actor, void* weapon, bool afterReload) {
    const auto chanceOf = PeerCalls().jamChance;
    const float chance = chanceOf ? chanceOf(actor, weapon, afterReload) : 0.0f;
    if (chance <= 0.0f) return false;
    static thread_local std::minstd_rand rng(std::random_device{}());
    return std::uniform_real_distribution<float>(0.0f, 1.0f)(rng) < chance;
}

float ReloadSpeed(void* actor) {
    if (!IsPlayerActor(actor)) return 1.0f;
    const float perk = PerkHeld("rapidreload") ? kRapidReload : 1.0f;
    float attribute = 0.0f;
    const auto read = PeerCalls().playerAttribute;
    if (!read || !read(kAgility, &attribute)) return perk;
    return perk * (1.0f + (attribute / kSpecialScale - kAgilityBase) * kAgilityModifier);
}

}  // namespace

void PrepareReload(void* actor, void* weapon, bool canJam) {
    const bool jams = canJam && Rolls(actor, weapon, true);
    {
        std::lock_guard<std::mutex> lock(g_lock);
        jams ? (void)g_jams.insert(actor) : (void)g_jams.erase(actor);
    }
    SetActorGraphInt(actor, kJamVar, jams ? 1 : 0);
    SetActorGraphFloat(actor, kReloadSpeedVar, ReloadSpeed(actor));
}

bool JamFollows(void* actor) {
    std::lock_guard<std::mutex> lock(g_lock);
    return g_jams.count(actor) > 0;
}

bool JamsOnPull(void* actor, void* weapon) {
    if (!Rolls(actor, weapon, false)) return false;
    SetActorGraphInt(actor, kEntryVar, kJamState);
    Log("jam: %p's gun jams on the pull", actor);
    return true;
}

void EndJam(void* actor) {
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_jams.erase(actor);
    }
    SetActorGraphInt(actor, kJamVar, 0);
    SetActorGraphInt(actor, kEntryVar, kReloadState);
    Log("jam: %p's gun is cleared", actor);
}

}  // namespace tesruntime
