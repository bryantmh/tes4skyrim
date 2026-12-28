// Which weapons wear, by whose rules, and what repairs them: read from each
// plugin's <plugin>.condition.json, Morrowind's numbers from its GMST table.
// Skyrim's own weapons follow Oblivion's rules when the player asks for it.
// See: docs/commentary/tes_runtime_condition.md#source-rules

#include <cmath>
#include <list>
#include <map>
#include <mutex>
#include <unordered_map>

#include "condition_internal.h"
#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "script_tables.h"
#include "settings.h"

namespace tesruntime::condition {

namespace {

namespace ids = mw::ids;

// Nor any armor health: 57 points per point of rating, the median of Oblivion's 972 pieces.
constexpr float kSkyrimHealthPerRating = 57.0f;

// Skyrim authors no weapon health: 20 points per point of base damage, the
// median of Oblivion's 1,156 weapons, so a weapon lasts about 330 hits.
constexpr float kSkyrimHealthPerDamage = 20.0f;
constexpr float kOblivionWear = 0.06f;

// Fallout 3 and New Vegas both write fDamageToArmorPercentage so.
constexpr float kFalloutArmorWear = 0.35f;

// ARMO keeps its rating in hundredths.
constexpr float kRatingScale = 100.0f;

// Skyrim's Blacksmith's Hammer, which mends once Skyrim's own weapons wear, and the global that lists its smiths'
// repair topic then (tools/release/smith_repairs.py).
constexpr const char* kSkyrimHammer = "Skyrim.esm:05CAE1";
constexpr const char* kSmithGlobal = "LegacyRuntime.esp:00080B";

constexpr std::uint16_t kBoundWeapon = 0x2000;
constexpr std::uint8_t kTypeUnarmed = 0, kTypeStaff = 8, kTypeCrossbow = 9;

struct Sidecar {
    std::string rules;
    std::map<std::string, float> settings;
    std::vector<std::pair<std::string, Json>> weapons, armor, tools, ammo;
    std::map<std::string, std::vector<std::string>> lists;
    std::string repairGlobal, conditionGlobal;
};

std::list<Sidecar> g_sidecars;
std::list<Rules> g_rules;
std::unordered_map<std::uint32_t, Kind> g_kinds;       // converted weapons
std::unordered_map<std::uint32_t, Kind> g_skyrim;      // every other weapon, made when first asked for
std::unordered_map<std::uint32_t, Tool> g_tools;
std::unordered_map<std::uint32_t, Ammo> g_ammo;
std::vector<void*> g_toolForms;
std::vector<void*> g_repairGlobals, g_conditionGlobals, g_smithGlobals;
void* g_skyrimHammer = nullptr;
const Tool g_skyrimHammerTool{};
Rules g_skyrimRules;
std::mutex g_skyrimLock;  // g_skyrim: the damage hooks ask from any thread
bool g_enabled = false, g_skyrimOn = false;

std::uint32_t IdOf(void* form) { return form ? At<std::uint32_t>(form, kFormID) : 0; }

void ReadSidecar(const std::string& name, const Json& doc) {
    Sidecar side;
    side.rules = doc["rules"].asString();
    for (const auto& kv : doc["settings"].fields()) side.settings[kv.first] = static_cast<float>(kv.second.asNumber());
    for (const auto& kv : doc["weapons"].fields()) side.weapons.emplace_back(kv.first, kv.second);
    for (const auto& kv : doc["armor"].fields()) side.armor.emplace_back(kv.first, kv.second);
    for (const auto& kv : doc["ammo"].fields()) side.ammo.emplace_back(kv.first, kv.second);
    for (const auto& kv : doc["tools"].fields()) side.tools.emplace_back(kv.first, kv.second);
    for (const auto& kv : doc["repair_lists"].fields()) {
        for (const Json& member : kv.second.items()) side.lists[kv.first].push_back(member.asString());
    }
    side.repairGlobal = doc["repair_global"].asString();
    side.conditionGlobal = doc["condition_global"].asString();
    Log("condition: %s: %zu weapons, %zu pieces of armor, %zu tools, %s rules", name.c_str(), side.weapons.size(),
        side.armor.size(), side.tools.size(), side.rules.c_str());
    g_sidecars.push_back(std::move(side));
}

Rules MorrowindRules() {
    Rules rules;
    rules.game = Game::kMorrowind;
    rules.damageBase = 0.0f;
    rules.damageMult = 1.0f;
    rules.armorWear = 1.0f;
    rules.repairAmount = mw::GmstNumber("fRepairAmountMult", 3.0f);
    rules.sellerMult = mw::GmstNumber("fRepairMult", 1.0f);
    return rules;
}

void Set(const Sidecar& side, const char* name, float* out) {
    const auto found = side.settings.find(name);
    if (found != side.settings.end()) *out = found->second;
}

Rules OblivionRules(const Sidecar& side) {
    Rules rules;
    Set(side, "fDamageWeaponConditionBase", &rules.damageBase);
    Set(side, "fDamageWeaponConditionMult", &rules.damageMult);
    Set(side, "fRepairArmorerMult", &rules.hammerSkill);
    Set(side, "fRepairArmorerBase", &rules.hammerBase);
    Set(side, "fRepairStrengthMult", &rules.hammerStrength);
    Set(side, "fRepairSkillBreakBase", &rules.breakBase);
    Set(side, "fRepairSkillBreakMult", &rules.breakSkill);
    Set(side, "fRepairCostMult", &rules.sellerMult);
    Set(side, "fDamageToArmorPercentage", &rules.armorWear);
    return rules;
}

// fItemConditionValueMult is for a condition in tenths; the rule takes a fraction.
Rules FalloutRules(const Sidecar& side) {
    Rules rules;
    rules.game = Game::kFallout;
    rules.armorWear = kFalloutArmorWear;
    Set(side, "fDamageToArmorPercentage", &rules.armorWear);
    Set(side, "fMinDamMultiplier", &rules.leastDamage);
    Set(side, "fDamageGunWeapCondBase", &rules.gunBase);
    Set(side, "fDamageGunWeapCondMult", &rules.gunMult);
    Set(side, "fDamageMeleeWeapCondBase", &rules.damageBase);
    Set(side, "fDamageMeleeWeapCondMult", &rules.damageMult);
    Set(side, "fItemConditionValueBase", &rules.valueBase);
    Set(side, "fItemConditionValueExp", &rules.valueExp);
    float tenths = 0.0316f;
    Set(side, "fItemConditionValueMult", &tenths);
    rules.valueMult = tenths * std::pow(10.0f, rules.valueExp);
    Set(side, "fRepairMin", &rules.spareMin);
    Set(side, "fRepairMax", &rules.spareMax);
    Set(side, "fRepairSkillBase", &rules.capBase);
    Set(side, "fRepairSkillMax", &rules.capMax);
    Set(side, "fItemRepairCostMult", &rules.sellerMult);
    for (int i = 0; i < 10; ++i) {
        const std::string step = std::to_string(i + 1);
        Set(side, ("fWeaponConditionReloadJam" + step).c_str(), &rules.reloadJam[i]);
        Set(side, ("fWeaponConditionJam" + step).c_str(), &rules.jam[i]);
        Set(side, ("fWeaponConditionRateOfFire" + step).c_str(), &rules.rateOfFire[i]);
    }
    return rules;
}

Rules RulesOf(const Sidecar& side) {
    if (side.rules == "morrowind") return MorrowindRules();
    return side.rules == "oblivion" ? OblivionRules(side) : FalloutRules(side);
}

// Each game's wear of a blow, for the weapons whose sidecar row names none.
float WearOf(const Sidecar& side) {
    if (side.rules == "morrowind") return mw::GmstNumber("fWeaponDamageMult", 0.1f);
    float wear = 0.0f;
    Set(side, "fDamageToWeaponPercentage", &wear);
    return wear;
}

Kind ReadKind(const Sidecar& side, const Json& row, const Rules* rules, float wear) {
    Kind kind;
    kind.rules = rules;
    kind.weapon.health = static_cast<float>(row["health"].asNumber());
    kind.weapon.use = static_cast<float>(row["use"].asNumber());
    kind.weapon.hit = static_cast<float>(row["hit"].asNumber(wear));
    kind.weapon.flat = static_cast<float>(row["flat"].asNumber());
    kind.weapon.means = row["means"].asInt(kHammer);
    kind.weapon.gun = row["gun"].asBool();
    kind.crossbow = row["crossbow"].asBool();
    kind.clip = row["clip"].asInt();
    kind.threshold = static_cast<float>(row["threshold"].asNumber());
    const auto list = side.lists.find(row["repair_list"].asString());
    if (list == side.lists.end()) return kind;
    for (const std::string& ref : list->second) {
        if (void* form = FormFromRef(ref)) kind.spares.push_back(IdOf(form));
    }
    return kind;
}

Change ReadChange(const Json& pair) {
    Change change;
    if (pair.items().size() != 2) return change;
    change.multiply = static_cast<float>(pair.items()[0].asNumber());
    change.add = static_cast<float>(pair.items()[1].asNumber());
    return change;
}

void ResolveAmmo(const Sidecar& side) {
    for (const auto& row : side.ammo) {
        void* form = FormFromRef(row.first);
        if (!form) continue;
        Ammo& ammo = g_ammo[IdOf(form)];
        ammo = {ReadChange(row.second["damage"]), ReadChange(row.second["threshold"]), ReadChange(row.second["spread"]),
                ReadChange(row.second["wear"]), ReadChange(row.second["fatigue"])};
        const auto& left = row.second["case"].items();
        if (left.size() != 2) continue;
        ammo.spent = IdOf(FormFromRef(left[0].asString()));
        ammo.spentChance = static_cast<float>(left[1].asNumber());
    }
}

void ResolveSidecar(const Sidecar& side) {
    ResolveAmmo(side);
    g_rules.push_back(RulesOf(side));
    const float wear = WearOf(side);
    for (const auto* rows : {&side.weapons, &side.armor}) {
        for (const auto& row : *rows) {
            void* form = FormFromRef(row.first);
            if (!form) continue;
            Kind& kind = g_kinds[IdOf(form)] = ReadKind(side, row.second, &g_rules.back(), wear);
            kind.armor = rows == &side.armor;
        }
    }
    for (const auto& row : side.tools) {
        void* form = FormFromRef(row.first);
        if (!form) continue;
        Tool tool;
        tool.means = row.second["means"].asInt(kHammer);
        tool.quality = static_cast<float>(row.second["quality"].asNumber(1.0));
        tool.uses = row.second["uses"].asInt();
        g_tools[IdOf(form)] = tool;
        g_toolForms.push_back(form);
    }
    if (void* global = FormFromRef(side.repairGlobal)) g_repairGlobals.push_back(global);
    if (void* global = FormFromRef(side.conditionGlobal)) g_conditionGlobals.push_back(global);
}

// Skyrim's own weapon or armor, or one of a mod's that no sidecar names: Oblivion's
// rules on a health made from its damage. Null for what never wears.
const Kind* SkyrimKind(void* form) {
    std::lock_guard<std::mutex> lock(g_skyrimLock);
    const auto made = g_skyrim.find(IdOf(form));
    if (made != g_skyrim.end()) return made->second.weapon.health > 0.0f ? &made->second : nullptr;
    if (At<std::uint8_t>(form, kFormType) == ids::kFormTypeArmor) {
        Kind& piece = g_skyrim[IdOf(form)];
        piece.rules = &g_skyrimRules;
        piece.armor = true;
        piece.weapon.health = kSkyrimHealthPerRating * At<std::uint16_t>(form, ids::kOffArmorRating) / kRatingScale;
        return piece.weapon.health > 0.0f ? &piece : nullptr;
    }
    Kind kind;
    kind.rules = &g_skyrimRules;
    const std::uint8_t type = At<std::uint8_t>(form, ids::kOffWeaponType);
    const bool wears = type != kTypeUnarmed && type != kTypeStaff;
    if (wears) kind.weapon.health = kSkyrimHealthPerDamage * At<std::uint16_t>(form, ids::kOffWeaponDamage);
    kind.weapon.hit = kOblivionWear;
    kind.crossbow = type == kTypeCrossbow;
    kind.weapon.means = kind.crossbow ? kHammer | kSpare : kHammer;
    const Kind& kept = g_skyrim[IdOf(form)] = kind;
    return kept.weapon.health > 0.0f ? &kept : nullptr;
}

void SetGlobals(const std::vector<void*>& globals, float value) {
    for (void* global : globals) At<float>(global, ids::kOffGlobalValue) = value;
}

void ResolveSkyrimForms() {
    g_skyrimHammer = FormFromRef(kSkyrimHammer);
    if (g_skyrimHammer) g_toolForms.push_back(g_skyrimHammer);
    if (void* global = FormFromRef(kSmithGlobal)) g_smithGlobals.push_back(global);
    Log("condition: Skyrim's hammer %s, its smiths' topic %s", g_skyrimHammer ? "found" : "NOT found",
        g_smithGlobals.empty() ? "NOT found" : "found");
}

}  // namespace

void ReadSidecars() { ForEachSidecar("condition.json", ReadSidecar); }

bool ResolveRules() {
    for (const Sidecar& side : g_sidecars) ResolveSidecar(side);
    g_sidecars.clear();
    ResolveSkyrimForms();
    WatchSetting(kConditionSkyrim, [](int on) {
        g_skyrimOn = on != 0;
        PublishSellers();
        Log("condition: Skyrim's own weapons and armor %s", g_skyrimOn ? "wear" : "do not wear");
    });
    WatchSetting(kConditionEnabled, [](int on) {
        g_enabled = on != 0;
        PublishSellers();
        Log("condition: wear %s", g_enabled ? "on" : "off");
    });
    Log("condition: %zu weapons and pieces of armor, %zu tools, %zu kinds of ammunition resolved", g_kinds.size(),
        g_tools.size(), g_ammo.size());
    return true;
}

void PublishSellers() {
    SetGlobals(g_repairGlobals, g_enabled ? 1.0f : 0.0f);
    SetGlobals(g_smithGlobals, g_enabled && g_skyrimOn ? 1.0f : 0.0f);
}

void PublishHeldCondition(float condition) { SetGlobals(g_conditionGlobals, condition * 100.0f); }

bool Enabled() { return g_enabled; }

const Ammo& AmmoOf(void* round) {
    static const Ammo plain;
    const auto found = g_ammo.find(IdOf(round));
    return found == g_ammo.end() ? plain : found->second;
}

const Kind* KindOf(void* form) {
    if (!g_enabled || !form) return nullptr;
    const std::uint8_t type = At<std::uint8_t>(form, kFormType);
    const bool weapon = type == kFormTypeWeapon && !(At<std::uint16_t>(form, ids::kOffWeaponFlags2) & kBoundWeapon);
    if (!weapon && type != ids::kFormTypeArmor) return nullptr;
    const auto found = g_kinds.find(IdOf(form));
    if (found != g_kinds.end()) return found->second.weapon.health > 0.0f ? &found->second : nullptr;
    return g_skyrimOn ? SkyrimKind(form) : nullptr;
}

const Tool* ToolOf(void* form) {
    if (form && form == g_skyrimHammer) return g_enabled && g_skyrimOn ? &g_skyrimHammerTool : nullptr;
    const auto found = g_tools.find(IdOf(form));
    return g_enabled && found != g_tools.end() ? &found->second : nullptr;
}

const std::vector<void*>& Tools() { return g_toolForms; }

}  // namespace tesruntime::condition
