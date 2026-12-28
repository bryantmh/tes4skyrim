#include "custom_skills.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <string>

#include "actor_stats.h"
#include "dialogue_state.h"
#include "leveling.h"
#include "log.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

constexpr int kTes3Unarmored = 17;

// One skill. The four numbers are its Skyrim model's AVSK (Skyrim.esm AVIF):
// use multiplier, use offset, improve multiplier, improve offset.
struct Def {
    const char* key;
    const char* name;
    int tes3;
    float useMult, useOffset, improveMult, improveOffset;
};

// Guns and Explosives: AVMarksman's rate for the bow's share of a bow's hit, since a gun's damage is all its own.
// Science: AVLockpicking three times over, for the few terminals there are. Unarmored: AVLightArmor.
// Medicine: AVRestoration three times over per point healed, as a Stimpak heals a few times a fight.
// See: docs/commentary/tes_runtime_custom_skills.md#pace
constexpr float kDamageUse = 9.3f * 0.45f;
constexpr float kHackUse = 3.0f;
constexpr float kHealUse = 2.4f * 3.0f;
constexpr Def kDefs[kCustomSkillCount] = {
    {"guns", "Guns", -1, kDamageUse, 0.0f, 2.0f, 0.0f},
    {"explosives", "Explosives", -1, kDamageUse, 0.0f, 2.0f, 0.0f},
    {"science", "Science", -1, 45.0f * kHackUse, 10.0f * kHackUse, 0.25f, 300.0f},
    {"unarmored", "Unarmored", kTes3Unarmored, 4.0f, 0.0f, 2.0f, 0.0f},
    {"energyweapons", "Energy Weapons", -1, kDamageUse, 0.0f, 2.0f, 0.0f},
    {"medicine", "Medicine", -1, kHealUse, 0.0f, 2.0f, 0.0f},
};

// Skyrim's base skill, where a new character's skills start.
constexpr float kStartLevel = 15.0f;
constexpr float kMaxLevel = 100.0f;

// Skyrim.esm's fSkillUseCurve, for when the game cannot be asked (the headless tests).
constexpr float kSkillUseCurve = 1.95f;

constexpr const char* kOwner = "customskill|player";
constexpr const char* kPlayer = "player";

// What the player's active fortify and damage effects add to each skill, set by the tick.
float g_bonus[kCustomSkillCount] = {};

const Def& D(CustomSkill skill) { return kDefs[static_cast<int>(skill)]; }

std::string LevelKey(const Def& def) { return def.key; }
std::string XpKey(const Def& def) { return std::string(def.key) + ".xp"; }
std::string LegendaryKey(const Def& def) { return std::string(def.key) + ".legendary"; }

// The experience the next point takes at `level`: Skyrim's
// improveMult * level^fSkillUseCurve + improveOffset (PlayerSkills::AdvanceSkill).
float Threshold(const Def& def, float level) {
    const float curve = Hooks().gameFloat ? Hooks().gameFloat("fSkillUseCurve", kSkillUseCurve)
                                          : kSkillUseCurve;
    return def.improveMult * std::pow(level, curve) + def.improveOffset;
}

bool Defined(const Def& def) {
    return def.tes3 >= 0 ? FindSkill(def.tes3) != nullptr : SkillFaction(def.key) != nullptr;
}

// Unarmored's stored level is the stat store's skill; a fresh character starts it at 15.
float StoredLevel(const Def& def) {
    if (!State().HasVar(kOwner, LevelKey(def))) return kStartLevel;
    return def.tes3 >= 0 ? ActorSkill(kPlayer, def.tes3) : State().Var(kOwner, LevelKey(def));
}

void StoreLevel(const Def& def, float level) {
    State().SetVar(kOwner, LevelKey(def), level);
    if (def.tes3 >= 0) SetActorSkill(kPlayer, def.tes3, level);
}

// The level a skill of its own takes over from the one that stood in for it; 0 for any other.
float InheritedLevel(CustomSkill skill) {
    const Def& guns = D(CustomSkill::Guns);
    if (skill == CustomSkill::EnergyWeapons) return State().HasVar(kOwner, LevelKey(guns)) ? StoredLevel(guns) : 0.0f;
    if (skill == CustomSkill::Medicine && Hooks().actorValue) return Hooks().actorValue(kPlayer, "Restoration");
    return 0.0f;
}

}  // namespace

bool CustomSkillActive(CustomSkill skill) { return Defined(D(skill)); }

bool AnyCustomSkillDefined() {
    return std::any_of(std::begin(kDefs), std::end(kDefs), [](const Def& def) { return Defined(def); });
}

const char* CustomSkillKey(CustomSkill skill) { return D(skill).key; }

std::string CustomSkillName(CustomSkill skill) {
    const Def& def = D(skill);
    if (def.tes3 >= 0) return GmstText("sSkillUnarmored", def.name);
    const std::string own = SkillText(std::string("name.") + def.key);
    return own.empty() ? def.name : own;
}

int CustomSkillAttribute(CustomSkill skill) {
    if (const SkillDef* row = D(skill).tes3 >= 0 ? FindSkill(D(skill).tes3) : nullptr) return row->attribute;
    const std::string governing = SkillText(std::string("govern.") + D(skill).key);
    return governing.empty() ? -1 : std::atoi(governing.c_str());
}

bool CustomSkillByKey(const std::string& key, CustomSkill* out) {
    for (int i = 0; i < kCustomSkillCount; ++i) {
        if (key != kDefs[i].key) continue;
        *out = static_cast<CustomSkill>(i);
        return true;
    }
    return false;
}

float CustomSkillLevel(CustomSkill skill) { return StoredLevel(D(skill)); }

void StartCustomSkill(CustomSkill skill) {
    const Def& def = D(skill);
    if (State().HasVar(kOwner, LevelKey(def))) return;
    const float level = std::clamp(std::floor(InheritedLevel(skill)), kStartLevel, kMaxLevel);
    StoreLevel(def, level);
    Log("skills: %s starts at %.0f", def.key, level);
}

void SetCustomSkillLevel(CustomSkill skill, float level) {
    const Def& def = D(skill);
    StoreLevel(def, std::clamp(std::floor(level), 0.0f, kMaxLevel));
    Log("skills: %s set to %.0f", def.key, StoredLevel(def));
}

int CustomSkillLegendary(CustomSkill skill) { return static_cast<int>(State().Var(kOwner, LegendaryKey(D(skill)))); }

void MakeCustomSkillLegendary(CustomSkill skill, float level) {
    const Def& def = D(skill);
    SetCustomSkillLevel(skill, level);
    State().SetVar(kOwner, XpKey(def), 0.0f);
    State().SetVar(kOwner, LegendaryKey(def), static_cast<float>(CustomSkillLegendary(skill) + 1));
    Log("skills: %s made legendary (%d)", def.key, CustomSkillLegendary(skill));
}

// One point gained at `level`: Skyrim's notice and Morrowind's level progress, through a
// TES3 skill's SKIL row or a custom skill's `govern.` row.
static void Gained(CustomSkill skill, float level) {
    if (Hooks().customSkillIncreased) Hooks().customSkillIncreased(CustomSkillName(skill),
                                                                   static_cast<int>(level));
    if (D(skill).tes3 >= 0) {
        CreditSkillIncrease(D(skill).tes3, 1);
        return;
    }
    const int attribute = CustomSkillAttribute(skill);
    if (attribute >= 0) CreditAttributeIncrease(attribute, 1);
}

int UseCustomSkill(CustomSkill skill, float points) {
    const Def& def = D(skill);
    float level = std::floor(StoredLevel(def));
    if (!CustomSkillActive(skill) || level >= kMaxLevel || points <= 0.0f) return 0;
    const float paid = def.useMult * points + def.useOffset;
    float xp = State().Var(kOwner, XpKey(def)) + paid;
    Log("skills: %s +%.0f (%.0f of %.0f at %.0f)", def.key, paid, xp, Threshold(def, level), level);
    int gained = 0;
    while (level < kMaxLevel && xp >= Threshold(def, level)) {
        xp -= Threshold(def, level);
        level += 1.0f;
        ++gained;
        Gained(skill, level);
    }
    State().SetVar(kOwner, XpKey(def), level >= kMaxLevel ? 0.0f : xp);
    if (gained || !State().HasVar(kOwner, LevelKey(def))) StoreLevel(def, level);
    if (gained) Log("skills: %s rose to %.0f", def.key, level);
    return gained;
}

int TrainCustomSkill(CustomSkill skill, int points) {
    const Def& def = D(skill);
    float level = std::floor(StoredLevel(def));
    if (!CustomSkillActive(skill)) return 0;
    int gained = 0;
    for (; gained < points && level < kMaxLevel; ++gained) {
        level += 1.0f;
        Gained(skill, level);
    }
    StoreLevel(def, level);
    Log("skills: %s trained to %.0f", def.key, level);
    return gained;
}

void SetCustomSkillBonus(CustomSkill skill, float bonus) {
    float& held = g_bonus[static_cast<int>(skill)];
    if (bonus != held) Log("skills: %s bonus %.0f", D(skill).key, bonus);
    held = bonus;
}

float CustomSkillBonus(CustomSkill skill) { return g_bonus[static_cast<int>(skill)]; }

float CustomSkillValue(CustomSkill skill) {
    return std::clamp(std::floor(StoredLevel(D(skill))) + CustomSkillBonus(skill), 0.0f, kMaxLevel);
}

float CustomSkillProgress(CustomSkill skill) {
    const Def& def = D(skill);
    const float level = std::floor(StoredLevel(def));
    if (level >= kMaxLevel) return 1.0f;
    return std::clamp(State().Var(kOwner, XpKey(def)) / Threshold(def, level), 0.0f, 1.0f);
}

void ResetCustomSkillsForTest() {
    std::fill(std::begin(g_bonus), std::end(g_bonus), 0.0f);
}

}  // namespace tesruntime::mw
