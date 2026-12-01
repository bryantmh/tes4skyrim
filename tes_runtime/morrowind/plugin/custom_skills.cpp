#include "custom_skills.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "actor_stats.h"
#include "dialogue_state.h"
#include "leveling.h"
#include "log.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

// TESGameSelect's GAME_* ids (TESGameSelectQuest.psc).
constexpr unsigned kMorrowind = 1u << 2, kMorroblivion = 1u << 3, kArktwend = 1u << 5;
constexpr unsigned kFalloutNV = 1u << 6, kFallout3 = 1u << 7;
constexpr unsigned kFallout = kFalloutNV | kFallout3;
constexpr unsigned kMorrowindFormat = kMorrowind | kMorroblivion | kArktwend;

constexpr int kCombat = 0, kMagic = 1, kStealth = 2;
constexpr int kTes3Unarmored = 17;

// One skill. The four numbers are its Skyrim model's AVSK (Skyrim.esm AVIF):
// use multiplier, use offset, improve multiplier, improve offset.
struct Def {
    const char* key;
    const char* name;
    unsigned games;
    int group;
    int tes3;
    float useMult, useOffset, improveMult, improveOffset;
};

// Guns: AVMarksman. Explosives: AVDestruction (one use per blast). Science: AVLockpicking. Unarmored: AVLightArmor.
// See: docs/commentary/tes_runtime_custom_skills.md#which-skill-which-game-which-numbers
constexpr Def kDefs[kCustomSkillCount] = {
    {"guns", "Guns", kFallout, kCombat, -1, 9.3f, 0.0f, 2.0f, 0.0f},
    {"explosives", "Explosives", kFallout, kCombat, -1, 1.35f, 0.0f, 2.0f, 0.0f},
    {"science", "Science", kFallout, kMagic, -1, 45.0f, 10.0f, 0.25f, 300.0f},
    {"unarmored", "Unarmored", kMorrowindFormat, kStealth, kTes3Unarmored, 4.0f, 0.0f, 2.0f, 0.0f},
};

// Skyrim's base skill, where a new character's skills start.
constexpr float kStartLevel = 15.0f;
constexpr float kMaxLevel = 100.0f;

// Skyrim.esm's fSkillUseCurve, for when the game cannot be asked (the headless tests).
constexpr float kSkillUseCurve = 1.95f;

constexpr const char* kOwner = "customskill|player";
constexpr const char* kPlayer = "player";

int g_game = -1;

// What the player's active fortify and damage effects add to each skill, set by the tick.
float g_bonus[kCustomSkillCount] = {};

const Def& D(CustomSkill skill) { return kDefs[static_cast<int>(skill)]; }

std::string LevelKey(const Def& def) { return def.key; }
std::string XpKey(const Def& def) { return std::string(def.key) + ".xp"; }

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

}  // namespace

void SetCurrentGame(int game) {
    if (game != g_game) Log("skills: current game %d", game);
    g_game = game;
}

bool CustomSkillActive(CustomSkill skill) {
    const Def& def = D(skill);
    const bool inGame = g_game < 0 || (g_game < 32 && (def.games >> g_game) & 1u);
    return inGame && Defined(def);
}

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

std::string CustomSkillDescription(CustomSkill skill) {
    const Def& def = D(skill);
    if (def.tes3 >= 0) {
        const SkillDef* row = FindSkill(def.tes3);
        return row ? row->description : std::string();
    }
    return SkillText(std::string("desc.") + def.key);
}

int CustomSkillGroup(CustomSkill skill) { return D(skill).group; }

int CustomSkillTes3(CustomSkill skill) { return D(skill).tes3; }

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
    StoreLevel(def, kStartLevel);
    Log("skills: %s starts at %.0f", def.key, kStartLevel);
}

void SetCustomSkillLevel(CustomSkill skill, float level) {
    const Def& def = D(skill);
    StoreLevel(def, std::clamp(std::floor(level), 0.0f, kMaxLevel));
    Log("skills: %s set to %.0f", def.key, StoredLevel(def));
}

// One point gained at `level`: Skyrim's notice and, for a TES3 skill, Morrowind's level progress.
static void Gained(CustomSkill skill, float level) {
    if (Hooks().customSkillIncreased) Hooks().customSkillIncreased(CustomSkillName(skill),
                                                                   static_cast<int>(level));
    if (D(skill).tes3 >= 0) CreditSkillIncrease(D(skill).tes3, 1);
}

int UseCustomSkill(CustomSkill skill, float points) {
    const Def& def = D(skill);
    float level = std::floor(StoredLevel(def));
    if (!CustomSkillActive(skill) || level >= kMaxLevel || points <= 0.0f) return 0;
    float xp = State().Var(kOwner, XpKey(def)) + def.useMult * points + def.useOffset;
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
    g_game = -1;
    std::fill(std::begin(g_bonus), std::end(g_bonus), 0.0f);
}

}  // namespace tesruntime::mw
