#include "repair.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <random>
#include <utility>

#include "actor_stats.h"
#include "custom_skills.h"
#include "dialogue_state.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "gun_mods.h"
#include "ids.h"
#include "log.h"
#include "peers.h"
#include "persuasion.h"
#include "script_tables.h"

namespace tesruntime::repair {

using namespace condition;

namespace {

namespace ids = mw::ids;
using mw::GmstText;
using mw::gamecalls::Notify;
using mw::gamecalls::PlayerRef;

constexpr const char* kPlayer = "player";
constexpr std::uint32_t kSaveRecord = 'RPTL';
constexpr std::uint32_t kSaveVersion = 1;

// TES3 indexes: the Armorer skill, Strength and Luck.
constexpr int kArmorer = 1, kStrength = 0, kLuck = 7;

// Oblivion's Journeyman, who may repair enchanted items.
constexpr float kEnchantedSkill = 50.0f;

// Gold001.
constexpr std::uint32_t kGold = 0xF;

// Uses left in the opened hammer of each tool form.
std::map<std::uint32_t, int> g_usesLeft;

int Roll() {
    static std::mt19937 engine{std::random_device{}()};
    return std::uniform_int_distribution<int>(0, 99)(engine);
}

std::string Percent(float share) {
    char text[16];
    std::snprintf(text, sizeof(text), "%.0f%%", share * 100.0f);
    return text;
}

// `text` with its first %s replaced by `value`.
std::string Fill(std::string text, const std::string& value) {
    const std::size_t at = text.find("%s");
    return at == std::string::npos ? text : text.replace(at, 2, value);
}

std::string FormName(void* form) {
    Carried item;
    item.form = form;
    return ItemName(item);
}

bool Enchanted(const Carried& item) {
    return At<void*>(item.form, item.kind->armor ? ids::kOffArmorEnchantment : ids::kOffWeaponEnchantment) != nullptr;
}

int UsesLeft(void* form, const Tool& tool) {
    const auto found = g_usesLeft.find(mw::FormIdOf(form));
    return found != g_usesLeft.end() ? found->second : tool.uses;
}

// The best tool carried whose kind is in `means`, or null.
void* BestTool(int means) {
    void* best = nullptr;
    for (void* form : Tools()) {
        const Tool* tool = ToolOf(form);
        if (!tool || !(tool->means & means) || CountOf(PlayerRef(), form) <= 0) continue;
        if (!best || tool->quality > ToolOf(best)->quality) best = form;
    }
    return best;
}

bool Mends(const Carried& item, const Carried& spare) {
    if (spare.worn || (spare.form == item.form && spare.list == item.list)) return false;
    if (spare.form == item.form || (item.kind->crossbow && spare.kind->crossbow)) return true;
    const auto& spares = item.kind->spares;
    return std::find(spares.begin(), spares.end(), mw::FormIdOf(spare.form)) != spares.end();
}

// The cheapest carried weapon that mends `item`, a gun with mods only when nothing else does; null form for none.
Carried CheapestSpare(const std::vector<Carried>& carried, const Carried& item) {
    Carried best;
    std::pair<bool, float> worth;
    for (const Carried& spare : carried) {
        if (!Mends(item, spare)) continue;
        const std::pair value{IsModded(spare.form), static_cast<float>(ItemValue(spare)) + spare.condition};
        if (best.form && value >= worth) continue;
        best = spare;
        worth = value;
    }
    return best;
}

Row BaseRow(const Carried& item) {
    Row row;
    row.item = item;
    row.name = ItemName(item);
    return row;
}

// What `means` calls for, named when none of it is carried.
std::string Missing(int means) {
    if (means & kHammer) return "Needs hammer";
    return means & (kMetal | kElectronics) ? "Needs parts" : "Needs spare";
}

// The player's own rows for `item`: one for each way to mend it that is at hand.
void AddOwnRows(const std::vector<Carried>& carried, const Carried& item, std::vector<Row>* rows) {
    const std::size_t before = rows->size();
    const int means = item.kind->weapon.means;
    if (item.kind->rules->game == Game::kOblivion && Enchanted(item) && PlayerSkill(*item.kind) < kEnchantedSkill) {
        Row row = BaseRow(item);
        row.means = "Needs skill 50";
        rows->push_back(row);
        return;
    }
    for (const int kind : {kHammer, kMetal, kElectronics}) {
        void* tool = means & kind ? BestTool(kind) : nullptr;
        if (!tool) continue;
        Row row = BaseRow(item);
        row.tool = tool;
        row.means = FormName(tool);
        row.ready = true;
        rows->push_back(row);
    }
    if (means & kSpare) {
        Row row = BaseRow(item);
        row.spare = CheapestSpare(carried, item);
        row.means = "Spare";
        row.ready = row.spare.form != nullptr;
        if (row.ready) rows->push_back(row);
    }
    if (rows->size() > before) return;
    Row row = BaseRow(item);
    row.means = Missing(means);
    rows->push_back(row);
}

void AddSellerRow(const Session& session, const Carried& item, std::vector<Row>* rows) {
    Row row = BaseRow(item);
    row.price = SellerPrice(*item.kind->rules, static_cast<float>(ItemValue(item)), item.kind->weapon.health,
                            item.condition, session.skill);
    if (!row.price) return;
    row.means = std::to_string(row.price) + " " + GmstText("sgp", "gp");
    row.ready = row.price <= mw::PlayerGold();
    rows->push_back(row);
}

// Skill experience for a repair, as Skyrim pays for tempering: by the value it put back.
void PayExperience(const Carried& item, float gained) {
    const auto setting = mw::Hooks().gameFloat;
    const float value = static_cast<float>(ItemValue(item)) * gained;
    if (!setting || value <= 0.0f) return;
    const float points = (setting("fTemperingSkillUseItemValConst", 0.0f) +
                          setting("fTemperingSkillUseItemValMult", 0.0f) *
                              std::pow(value, setting("fTemperingSkillUseItemValExp", 1.0f)));
    mw::CustomSkill repair;
    if (item.kind->rules->game == Game::kFallout && mw::CustomSkillByKey("repair", &repair)) {
        mw::UseCustomSkill(repair, points);
    } else if (mw::Hooks().advanceSkill) {
        mw::Hooks().advanceSkill("Smithing", points);
    }
}

// Mends `row`'s weapon to `after` and pays for it in experience.
void Mend(const Row& row, float after) {
    const float gained = std::min(1.0f, after) - row.item.condition;
    SetCondition(PlayerRef(), row.item, after);
    PayExperience(row.item, gained);
    Log("repair: %s from %.3f to %.3f", row.name.c_str(), row.item.condition, std::min(1.0f, after));
}

// One use of the hammer: Morrowind's wears out after its uses, Oblivion's may break.
void SpendHammer(const Row& row, const Tool& tool, float skill) {
    const std::uint32_t id = mw::FormIdOf(row.tool);
    if (tool.uses > 0) {
        const int left = UsesLeft(row.tool, tool) - 1;
        g_usesLeft[id] = left;
        if (left > 0) return;
        g_usesLeft.erase(id);
    } else if (static_cast<float>(Roll()) >= HammerBreakChance(*row.item.kind->rules, skill)) {
        return;
    }
    const std::string name = FormName(row.tool);
    Remove(PlayerRef(), row.tool, nullptr);
    Log("repair: %s is used up", name.c_str());
    Notify(Fill(GmstText("sNotifyMessage51", "Your %s has been used up."), name));
}

void UseHammer(const Row& row, const Tool& tool) {
    Repairer who;
    who.skill = PlayerSkill(*row.item.kind);
    who.strength = mw::ActorAttribute(kPlayer, kStrength);
    who.luck = mw::ActorAttribute(kPlayer, kLuck);
    const auto share = mw::Hooks().statPercent;
    who.stamina = share ? share(kPlayer, "Stamina") : 1.0f;
    const float points = HammerPoints(*row.item.kind->rules, who, tool.quality, Roll());
    if (points > 0.0f) {
        Mend(row, row.item.condition + points / row.item.kind->weapon.health);
    } else {
        Log("repair: the try on %s failed", row.name.c_str());
        Notify(GmstText("sRepairFailed", "Repair failed."));
    }
    SpendHammer(row, tool, who.skill);
}

void DoOwn(const Row& row) {
    const float skill = PlayerSkill(*row.item.kind);
    const Tool* tool = row.tool ? ToolOf(row.tool) : nullptr;
    if (tool && tool->means == kHammer) {
        UseHammer(row, *tool);
        return;
    }
    const float spare = tool ? 0.0f : row.spare.condition;
    Mend(row, SpareResult(*row.item.kind->rules, row.item.condition, spare, skill));
    Remove(PlayerRef(), tool ? row.tool : row.spare.form, tool ? nullptr : row.spare.list);
}

void DoSeller(const Session& session, const Row& row) {
    void* gold = g_api.lookupForm ? g_api.lookupForm(kGold) : nullptr;
    if (!gold || row.price > mw::PlayerGold()) return;
    Remove(PlayerRef(), gold, nullptr, row.price, mw::gamecalls::RefByRuntimeId(session.seller));
    SetCondition(PlayerRef(), row.item, SellerCap(*row.item.kind->rules, session.skill));
    Log("repair: %s bought for %d", row.name.c_str(), row.price);
}

}  // namespace

float PlayerSkill(const Kind& kind) {
    const auto level = PeerCalls().customSkillLevel;
    float skill = 0.0f;
    if (kind.rules->game == Game::kFallout && level && level(PlayerRef(), "repair", &skill)) return skill;
    return mw::ActorSkill(kPlayer, kArmorer);
}

float SellerSkill(void* seller) {
    const auto level = PeerCalls().customSkillLevel;
    float skill = 0.0f;
    return seller && level && level(seller, "repair", &skill) ? skill : 100.0f;
}

std::vector<Row> Rows(const Session& session) {
    std::vector<Row> rows;
    std::vector<Carried> carried = CarriedItems(PlayerRef());
    std::stable_sort(carried.begin(), carried.end(),
                     [](const Carried& a, const Carried& b) { return a.condition < b.condition; });
    for (const Carried& item : carried) {
        if (item.condition >= 1.0f || !item.list) continue;
        if (session.seller) {
            AddSellerRow(session, item, &rows);
        } else {
            AddOwnRows(carried, item, &rows);
        }
    }
    return rows;
}

void Do(const Session& session, const Row& row) {
    if (!row.ready) return;
    if (session.seller) {
        DoSeller(session, row);
    } else {
        DoOwn(row);
    }
}

std::string Footer(const Session& session, const Row* row) {
    if (session.seller) return GmstText("sGold", "Gold") + ": " + std::to_string(mw::PlayerGold());
    if (!row || !row->ready) return "";
    if (row->spare.form) return ItemName(row->spare) + " (" + Percent(row->spare.condition) + ")";
    const Tool* tool = row->tool ? ToolOf(row->tool) : nullptr;
    if (!tool) return "";
    if (tool->uses > 0) {
        char quality[16];
        std::snprintf(quality, sizeof(quality), "%.2f", tool->quality);
        return GmstText("sUses", "Uses") + ": " + std::to_string(UsesLeft(row->tool, *tool)) + "   " +
               GmstText("sQuality", "Quality") + ": " + quality;
    }
    return FormName(row->tool) + ": " + std::to_string(CountOf(PlayerRef(), row->tool));
}

void Save(SKSESerializationInterface* intfc) {
    if (g_usesLeft.empty() || !intfc->OpenRecord(kSaveRecord, kSaveVersion)) return;
    for (const auto& kv : g_usesLeft) {
        const std::uint32_t row[2] = {kv.first, static_cast<std::uint32_t>(kv.second)};
        intfc->WriteRecordData(row, sizeof(row));
    }
}

bool LoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                const std::string& body) {
    if (type != kSaveRecord) return false;
    std::uint32_t row[2];
    for (std::size_t at = 0; version == kSaveVersion && at + sizeof(row) <= body.size(); at += sizeof(row)) {
        std::memcpy(row, body.data() + at, sizeof(row));
        std::uint32_t form = 0;
        if (intfc->ResolveFormId(row[0], &form)) g_usesLeft[form] = static_cast<int>(row[1]);
    }
    return true;
}

void Revert() { g_usesLeft.clear(); }

}  // namespace tesruntime::repair
