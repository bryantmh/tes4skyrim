// The custom skills in the engine (custom_skills.h):
//
//   - the game the player is in, from TESGameSelect's current-game global;
//   - each Fallout skill's stat faction rank on the player, held at its level,
//     and a script's write to it taken as a change of the skill;
//   - a hit with a weapon that trains a custom skill: its damage reads that
//     skill where it read the weapon's Skyrim skill (any actor; an NPC's is
//     its stat faction rank), and its experience goes to it (game_calls_attributes);
//   - a hit on the player that lands on an uncovered slot gives Unarmored the
//     armor experience the engine gives a covered one;
//   - Unarmored's armor rating, Morrowind's, held on DamageResist.
// See: docs/commentary/tes_runtime_custom_skills.md#engine-facts-161170

#include "game_calls_internal.h"

#include <windows.h>
#include <intrin.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>

#include "actor_stats.h"
#include "addresses.h"
#include "attribute_buffs.h"
#include "condition.h"
#include "custom_skills.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "perk_calls.h"
#include "perk_powers.h"
#include "script_tables.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

constexpr CustomSkill kFalloutSkills[] = {CustomSkill::Guns, CustomSkill::EnergyWeapons, CustomSkill::Explosives,
                                          CustomSkill::Science, CustomSkill::Medicine};

// Points per rank of Daddy's Boy in Science and Medicine and of Gun Nut in Guns and Smithing, and Cyborg's in Energy
// Weapons. Comprehension: a skill book's second point. perk_stars.py's texts give the same numbers.
constexpr float kDaddysBoy = 5.0f, kGunNut = 5.0f, kCyborgEnergy = 10.0f;
constexpr const char* kSmithingValue = "Smithing";
// No skill passes this.

// What Unarmored's armor rating is held under, in the co-save.
constexpr const char* kHoldOwner = "customskill|hold";
constexpr const char* kArmorValue = "DamageResist";
// The skill books already read, by runtime FormID, in the co-save.
constexpr const char* kBooksOwner = "customskill|books";

// OpenMW's Npc::getArmorRating weights folded onto Skyrim's armor slots: the
// body is the cuirass (0.3), both pauldrons and the greaves (0.1 each); the
// helmet, both gauntlets, the boots and the shield are the rest.
struct Cover {
    std::uint32_t slots;
    float weight;
};
constexpr Cover kCovers[] = {
    {0x00000004, 0.6f},  // 32 body
    {0x00000003, 0.1f},  // 30 head, 31 hair
    {0x00000008, 0.1f},  // 33 hands
    {0x00000080, 0.1f},  // 37 feet
    {0x00000200, 0.1f},  // 39 shield
};

using ShowHudFn = void (*)(std::uint32_t type, const char* text, void* quest, void* word);
using WeaponDamageFn = float (*)(void* owner, void* weapon, void* ammo, float x3, float f5, bool b6);
using SkillValueFn = float (*)(void* owner, std::uint32_t av);
using EntryFn = void* (*)(void* biped);
using RandomFn = std::uint32_t (*)(void* generator, std::uint32_t range);
using SourceFn = void* (*)();
using ArmorSkillFn = std::int32_t (*)(void* armor);
using ArmorRollFn = std::int32_t (*)(void* actor);
using FormQueryFn = bool (*)(void* vm, std::uint32_t stack, void* ref, void* form);

ShowHudFn g_showHud = nullptr;
WeaponDamageFn g_weaponDamage = nullptr;
SkillValueFn g_skillValue = nullptr;
EntryFn g_skipEntry = nullptr;
EntryFn g_bodyEntry = nullptr;
RandomFn g_random = nullptr;
SourceFn g_randomSource = nullptr;
ArmorSkillFn g_armorSkill = nullptr;
ArmorRollFn g_armorRoll = nullptr;
FormQueryFn g_isEquipped = nullptr;
std::size_t g_pointsDisp = 0;

// The weapon GetWeaponDamage is computing for, on this thread.
thread_local void* t_weapon = nullptr;
// The armor roll this hit's experience already made, handed to the engine's own roll.
thread_local bool t_rollPending = false;
thread_local std::uint32_t t_roll = 0;

// Each form that moves a custom skill by runtime FormID, resolved once: the
// weapons that train one, the books that teach one, and the MGEFs that raise
// (sign 1) or lower (sign -1) one while active; an exploding weapon's blast damage.
struct SkillForm {
    CustomSkill skill;
    void* form;
    float sign;
    float blast;
};
std::map<std::uint32_t, SkillForm> g_weapons, g_books, g_effects;
// The items that heal as a Stimpak does, and the Health each restores.
std::map<std::uint32_t, SkillForm> g_heals;
// The other medicine for limbs: a Doctor's Bag, Hydra.
std::map<std::uint32_t, SkillForm> g_limbItems;
// RadAway and Rad-X, and the effect every withdrawal of a game's drugs carries.
std::map<std::uint32_t, SkillForm> g_radItems, g_withdrawals;

// When each explosive weapon's blast last paid Explosives: a blast's hits on
// every actor in range are one use.
std::map<std::uint32_t, std::uint64_t> g_blasts;
constexpr std::uint64_t kOneBlastMs = 250;
bool g_itemsResolved = false;

// Which map a row of `kind` lands in, and its sign.
std::map<std::uint32_t, SkillForm>* ItemMap(const std::string& kind, float* sign) {
    *sign = kind == "damage" ? -1.0f : 1.0f;
    if (kind == "weapon") return &g_weapons;
    if (kind == "book") return &g_books;
    if (kind == "heal") return &g_heals;
    if (kind == "limb") return &g_limbItems;
    if (kind == "radiation") return &g_radItems;
    if (kind == "withdrawal") return &g_withdrawals;
    return &g_effects;
}

void ResolveItems() {
    if (g_itemsResolved) return;
    g_itemsResolved = true;
    for (const SkillItem& row : SkillItems()) {
        CustomSkill skill;
        float sign = 1.0f;
        void* form = Form(&row.form);
        if (form && CustomSkillByKey(row.skill, &skill)) {
            (*ItemMap(row.kind, &sign))[FormIdOf(form)] = {skill, form, sign, row.blast};
        }
    }
    Log("skills: %zu weapon(s), %zu book(s), %zu effect(s) move a custom skill", g_weapons.size(),
        g_books.size(), g_effects.size());
}

// The player's active skill effects, summed per skill, as each skill's bonus.
void HoldSkillEffects(void* player) {
    ResolveItems();
    float bonus[kCustomSkillCount] = {};
    if (!g_effects.empty()) {
        ForEachActiveMagic(player, [&bonus](std::uint32_t base, float magnitude) {
            const auto found = g_effects.find(base);
            if (found != g_effects.end()) bonus[static_cast<int>(found->second.skill)] += found->second.sign * magnitude;
        });
    }
    const float raised = kDaddysBoy * static_cast<float>(PerkRanksHeld("daddysboy"));
    bonus[static_cast<int>(CustomSkill::Science)] += raised;
    bonus[static_cast<int>(CustomSkill::Medicine)] += raised;
    const float guns = kGunNut * static_cast<float>(PerkRanksHeld("gunnut"));
    bonus[static_cast<int>(CustomSkill::Guns)] += guns;
    HoldPlayerModifier(kHoldOwner, kSmithingValue, guns);
    if (PerkRanksHeld("cyborg")) bonus[static_cast<int>(CustomSkill::EnergyWeapons)] += kCyborgEnergy;
    for (int i = 0; i < kCustomSkillCount; ++i) SetCustomSkillBonus(static_cast<CustomSkill>(i), bonus[i]);
}

// The actor whose ActorValueOwner `owner` is.
void* ActorOf(void* owner) {
    return owner ? static_cast<char*>(owner) - ActorField(ids::kOffActorValueOwner) : nullptr;
}

// `actor`'s level in `skill`: the player's own, an NPC's stat faction rank;
// false when it has none or the skill is not this game's.
bool ActorSkillLevel(void* actor, CustomSkill skill, float* out) {
    if (!actor || !CustomSkillActive(skill)) return false;
    if (actor == PlayerRef()) {
        *out = CustomSkillValue(skill);
        return true;
    }
    void* faction = Form(SkillFaction(CustomSkillKey(skill)));
    const int rank = faction ? FactionRank(actor, faction) : -2;
    if (rank < 0) return false;
    *out = static_cast<float>(rank);
    return true;
}

float WeaponDamageHook(void* owner, void* weapon, void* ammo, float x3, float f5, bool b6) {
    void* outer = t_weapon;
    t_weapon = weapon;
    const float launcher = condition::TakeLauncherFactor();
    const float damage = g_weaponDamage(owner, weapon, ammo, x3, f5, b6) * launcher;
    t_weapon = outer;
    return damage;
}

float SkillValueHook(void* owner, std::uint32_t av) {
    CustomSkill skill;
    float level = 0.0f;
    if (t_weapon && WeaponTrainsSkill(t_weapon, av, &skill) &&
        ActorSkillLevel(ActorOf(owner), skill, &level)) {
        return level;
    }
    return g_skillValue(owner, av);
}

// The engine's armor tally for the player's biped, as the hit counts it.
struct Tally {
    int light = 0;
    int total = 0;
};

Tally CountArmor(void* biped) {
    Tally tally;
    const char* skip = static_cast<const char*>(g_skipEntry(biped));
    const char* body = static_cast<const char*>(g_bodyEntry(biped));
    const char* entry = static_cast<const char*>(biped) + ids::kOffBipedFirst;
    for (int i = 0; i < ids::kBipedEntries; ++i, entry += ids::kBipedStride) {
        void* item = entry == skip ? nullptr : *reinterpret_cast<void* const*>(entry);
        if (!item || At<std::uint8_t>(item, ids::kOffFormType) != ids::kFormTypeArmor ||
            At<std::uint32_t>(item, ids::kOffArmorWeight) == ids::kArmorClothing ||
            At<std::uint32_t>(item, ids::kOffArmorRating) == 0) {
            continue;
        }
        const int weight = entry == body ? 2 : 1;
        const int skill = g_armorSkill(item);
        if (skill == ids::kAvLightArmor) tally.light += weight;
        if (skill == ids::kAvLightArmor || skill == ids::kAvHeavyArmor) tally.total += weight;
    }
    return tally;
}

// Replaces the hit's first look at the player's biped: the armor roll is made
// here, Unarmored is paid when it lands on an uncovered slot, and the engine's
// own roll is handed the same number.
void* SkipEntryHook(void* biped) {
    if (CustomSkillActive(CustomSkill::Unarmored)) {
        const Tally tally = CountArmor(biped);
        bool uncovered = tally.total == 0;
        if (!uncovered) {
            t_roll = g_random(g_randomSource(), 0xFFFFFFFFu);
            t_rollPending = true;
            uncovered = static_cast<int>(t_roll % ids::kArmorRollSides) >= tally.total;
        }
        const char* frame = static_cast<const char*>(_AddressOfReturnAddress()) + sizeof(void*);
        if (uncovered) PaySkillUse(CustomSkill::Unarmored, *reinterpret_cast<const float*>(frame + g_pointsDisp));
    }
    return g_skipEntry(biped);
}

std::uint32_t RandomHook(void* generator, std::uint32_t range) {
    if (!t_rollPending) return g_random(generator, range);
    t_rollPending = false;
    return t_roll;
}

// The disp32 of the first `movss xmm2, [rsp+disp32]` in [from, from + 0x60).
std::size_t PointsDisp(std::uintptr_t from) {
    constexpr std::uint8_t kMovss[] = {0xF3, 0x0F, 0x10, 0x94, 0x24};
    const auto* p = reinterpret_cast<const std::uint8_t*>(from);
    for (std::size_t i = 0; i < 0x60; ++i) {
        if (std::memcmp(p + i, kMovss, sizeof(kMovss)) != 0) continue;
        std::uint32_t disp = 0;
        std::memcpy(&disp, p + i + sizeof(kMovss), sizeof(disp));
        return disp;
    }
    return 0;
}

bool InstallDamage() {
    const std::uintptr_t damage = Resolve("GetWeaponDamage", ids::kWeaponDamage, nullptr);
    const std::uintptr_t value = Resolve("weapon skill value", ids::kWeaponSkillValue, nullptr);
    if (!damage || !value) return false;
    std::uintptr_t sites[4] = {};
    const int found = FindCallsTo(damage, ids::kWeaponDamageScan, value, sites, 4);
    int patched = 0;
    for (int i = 0; i < found && i < 4; ++i) {
        patched += PatchCall(sites[i], reinterpret_cast<void*>(&SkillValueHook), "weapon skill value");
    }
    if (!patched) return false;
    g_skillValue = reinterpret_cast<SkillValueFn>(value);
    g_weaponDamage = reinterpret_cast<WeaponDamageFn>(damage);
    return PatchAllCalls(damage, reinterpret_cast<void*>(&WeaponDamageHook), "GetWeaponDamage") > 0;
}

// SE and VR's armor roll: the engine's own roll answers Light, Heavy, or -1 when the hit lands on an uncovered
// slot, which pays Unarmored the points the hit's experience hands AdvanceSkill.
std::int32_t ArmorRollHook(void* actor) {
    const std::int32_t skill = g_armorRoll(actor);
    if (skill < 0 && CustomSkillActive(CustomSkill::Unarmored)) {
        const char* frame = static_cast<const char*>(_AddressOfReturnAddress()) + sizeof(void*);
        PaySkillUse(CustomSkill::Unarmored, *reinterpret_cast<const float*>(frame + g_pointsDisp));
    }
    return skill;
}

// SE and VR roll in a helper the hit's experience calls at a fixed offset; the call is checked to land on a
// function that rolls before it is repointed.
bool InstallUnarmoredPreAe(std::uintptr_t fn) {
    const std::uintptr_t random = Resolve("random int", ids::kRandomInt, nullptr);
    const std::uintptr_t site = fn + ids::kHitArmorRollCallPreAe;
    const std::uintptr_t roll = fn ? CallTargetAt(site) : 0;
    if (!roll || !random || !FindCallTo(roll, ids::kArmorRollScanPreAe, random)) return false;
    g_pointsDisp = PointsDisp(site);
    if (!g_pointsDisp) return false;
    g_armorRoll = reinterpret_cast<ArmorRollFn>(roll);
    return PatchCall(site, reinterpret_cast<void*>(&ArmorRollHook), "armor roll");
}

bool InstallUnarmored() {
    const std::uintptr_t fn = Resolve("hit armor experience", ids::kHitArmorXp, nullptr);
    if (IsPreAe()) return InstallUnarmoredPreAe(fn);
    const std::uintptr_t skip = Resolve("biped skip entry", ids::kBipedSkipEntry, nullptr);
    const std::uintptr_t random = Resolve("random int", ids::kRandomInt, nullptr);
    g_bodyEntry = reinterpret_cast<EntryFn>(Resolve("biped body entry", ids::kBipedBodyEntry, nullptr));
    g_randomSource = reinterpret_cast<SourceFn>(Resolve("random source", ids::kRandomSource, nullptr));
    g_armorSkill = reinterpret_cast<ArmorSkillFn>(Resolve("armor skill", ids::kArmorSkill, nullptr));
    const std::uintptr_t roll = fn && random ? FindCallTo(fn, ids::kHitArmorScan, random) : 0;
    std::uintptr_t looks[8] = {};
    const int found = roll && skip ? FindCallsTo(fn, roll - fn, skip, looks, 8) : 0;
    g_pointsDisp = roll ? PointsDisp(roll) : 0;
    if (!found || found > 8 || !g_pointsDisp || !g_bodyEntry || !g_randomSource || !g_armorSkill) return false;
    g_skipEntry = reinterpret_cast<EntryFn>(skip);
    g_random = reinterpret_cast<RandomFn>(random);
    return PatchCall(roll, reinterpret_cast<void*>(&RandomHook), "armor roll") &&
           PatchCall(looks[found - 1], reinterpret_cast<void*>(&SkipEntryHook), "armor tally");
}

// Holds the player's rank in each active Fallout skill's faction at its
// level; a rank a script moved is taken as the new level first.
void SyncSkillFactions(void* player) {
    for (CustomSkill skill : kFalloutSkills) {
        if (!CustomSkillActive(skill)) continue;
        StartCustomSkill(skill);
        void* faction = Form(SkillFaction(CustomSkillKey(skill)));
        if (!faction) continue;
        const std::string key = std::string(CustomSkillKey(skill)) + ".rank";
        const int rank = FactionRank(player, faction);
        const bool known = State().HasVar("customskill|player", key);
        const int written = static_cast<int>(State().Var("customskill|player", key));
        if (rank >= 0 && known && rank != written) SetCustomSkillLevel(skill, static_cast<float>(rank) - CustomSkillBonus(skill));
        const int level = static_cast<int>(CustomSkillValue(skill));
        if (rank != level) SetFactionRank(player, faction, level);
        State().SetVar("customskill|player", key, static_cast<float>(level));
    }
}

// The biped slots the player's light and heavy pieces cover.
std::uint32_t CoveredSlots(void* player) {
    std::uint32_t covered = 0;
    ForEachCarried(player, [&](void* form) {
        if (At<std::uint8_t>(form, ids::kOffFormType) != ids::kFormTypeArmor ||
            At<std::uint32_t>(form, ids::kOffArmorWeight) == ids::kArmorClothing ||
            !g_isEquipped || !g_isEquipped(PapyrusVm(), 0, player, form)) {
            return;
        }
        covered |= At<std::uint32_t>(form, ids::kOffArmorSlots);
    });
    return covered;
}

// The share of OpenMW's armor weights that `covered` leaves bare.
float UncoveredShare(std::uint32_t covered) {
    float share = 0.0f;
    for (const Cover& cover : kCovers) {
        if (!(covered & cover.slots)) share += cover.weight;
    }
    return share;
}

// OpenMW's unarmored rating per uncovered slot, (fUnarmoredBase1 * skill) *
// (fUnarmoredBase2 * skill), over the uncovered share; a Morrowind armor
// point converts as one Skyrim armor point (tes4_export morrowind ARMO). The
// Unarmored tree's rating perks multiply it.
void HoldUnarmoredArmor(void* player) {
    float target = 0.0f;
    if (CustomSkillActive(CustomSkill::Unarmored) && SheetEnabled()) {
        StartCustomSkill(CustomSkill::Unarmored);
        const float skill = CustomSkillLevel(CustomSkill::Unarmored);
        const float rating = GmstNumber("fUnarmoredBase1", 0.0f) * skill *
                             GmstNumber("fUnarmoredBase2", 0.0f) * skill;
        const std::uint32_t covered = CoveredSlots(player);
        target = rating * UncoveredShare(covered) * UnarmoredPerkScale(covered);
    }
    static float logged = -1.0f;
    if (target != logged) {
        logged = target;
        Log("skills: unarmored armor %.1f (skill %.0f)", target, CustomSkillLevel(CustomSkill::Unarmored));
    }
    HoldPlayerModifier(kHoldOwner, kArmorValue, target);
}

}  // namespace

bool ActorCustomSkill(void* actor, const std::string& key, float* out) {
    CustomSkill skill;
    return CustomSkillByKey(key, &skill) && ActorSkillLevel(actor, skill, out);
}

bool WeaponTrainsSkill(void* weapon, std::uint32_t av, CustomSkill* out) {
    if (!weapon || At<std::uint8_t>(weapon, ids::kOffFormType) != ids::kFormTypeWeapon ||
        At<std::int32_t>(weapon, ids::kOffWeaponSkill) != static_cast<std::int32_t>(av)) {
        return false;
    }
    ResolveItems();
    const auto found = g_weapons.find(FormIdOf(weapon));
    if (found == g_weapons.end()) return false;
    *out = found->second.skill;
    return true;
}

bool IsFalloutForm(std::uint32_t form) {
    return std::any_of(g_weapons.begin(), g_weapons.end(), [form](const auto& weapon) {
        return weapon.first >> 24 == form >> 24;
    });
}

void PaySkillUse(CustomSkill skill, float points) {
    RunOnGameThread([skill, points]() { UseCustomSkill(skill, points); });
}

int WeaponProjectiles(void* weapon) {
    void* ranged = weapon ? At<void*>(weapon, ids::kOffWeaponRanged) : nullptr;
    return ranged ? std::max<int>(1, At<std::uint8_t>(ranged, ids::kOffRangedProjectiles)) : 1;
}

void NoteSkillHit(std::uint32_t target, std::uint32_t source, bool byPlayer) {
    void* victim = byPlayer && source && target != ids::kPlayerRefFormId ? RefByRuntimeId(target) : nullptr;
    if (!victim || !IsActorRef(victim)) return;
    ResolveItems();
    const auto found = g_weapons.find(source);
    if (found == g_weapons.end() || found->second.skill != CustomSkill::Explosives) return;
    const std::uint64_t now = GetTickCount64();
    std::uint64_t& last = g_blasts[source];
    if (now - last < kOneBlastMs) return;
    last = now;
    // No blast takes more than its victim has, so a quest's huge bomb pays for the victim, not for its size.
    UseCustomSkill(CustomSkill::Explosives, std::min(found->second.blast, RefBaseValue(victim, "Health")));
}

void ReadSkillBook(void* book) {
    if (!book) return;
    ResolveItems();
    const auto found = g_books.find(FormIdOf(book));
    if (found == g_books.end() || !CustomSkillActive(found->second.skill)) return;
    char key[16];
    std::snprintf(key, sizeof(key), "%08X", FormIdOf(book));
    if (State().HasVar(kBooksOwner, key)) return;
    State().SetVar(kBooksOwner, key, 1.0f);
    TrainCustomSkill(found->second.skill, PerkRanksHeld("comprehension") ? 2 : 1);
}

void NoteUsedItem(std::uint32_t item) {
    ResolveItems();
    const auto found = g_heals.find(item);
    if (found != g_heals.end()) PaySkillUse(found->second.skill, found->second.blast);
}

bool IsStimpak(std::uint32_t item) {
    ResolveItems();
    return g_heals.count(item) != 0;
}

std::vector<LimbMedicine> LimbMedicines() {
    ResolveItems();
    std::vector<LimbMedicine> out;
    for (const auto& heal : g_heals) out.push_back({heal.second.form, heal.second.blast, true});
    for (const auto& item : g_limbItems) out.push_back({item.second.form, item.second.blast, false});
    return out;
}

std::vector<void*> RadiationMedicines() {
    ResolveItems();
    std::vector<void*> out;
    for (const auto& item : g_radItems) out.push_back(item.second.form);
    return out;
}

std::vector<void*> Withdrawals() {
    ResolveItems();
    std::vector<void*> out;
    for (const auto& spell : g_withdrawals) out.push_back(spell.second.form);
    return out;
}

void ShowSkillIncreased(const std::string& text) {
    if (g_showHud) g_showHud(IsVr() ? ids::kVrHudSkillIncreased : ids::kHudSkillIncreased, text.c_str(), nullptr, nullptr);
}

void TickCustomSkills() {
    RunOnGameThread([]() {
        void* player = PlayerRef();
        if (!player) return;
        for (CustomSkill skill : kFalloutSkills) {
            if (CustomSkillActive(skill)) StartCustomSkill(skill);
        }
        HoldSkillEffects(player);
        SyncSkillFactions(player);
        HoldUnarmoredArmor(player);
    });
}

void InstallSkillCalls() {
    g_showHud = Native<ShowHudFn>("ShowHUDMessage", ids::kShowHudMessage);
    g_isEquipped = Native<FormQueryFn>("Actor.IsEquipped", ids::kActorIsEquipped);
    const bool damage = InstallDamage();
    const bool unarmored = InstallUnarmored();
    Log("skills: notice %s, weapon damage %s, unarmored experience %s",
        g_showHud ? "ok" : "MISSING", damage ? "hooked" : "NOT hooked",
        unarmored ? "hooked" : "NOT hooked");
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
