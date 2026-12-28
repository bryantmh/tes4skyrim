#include "spellmaking.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <list>
#include <map>
#include <set>
#include <tuple>

#include "condition.h"
#include "enchanting.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "old_cosave.h"
#include "part.h"
#include "persuasion.h"
#include "script_tables.h"
#include "spellmaking_forms.h"

namespace tesruntime::spellmaking {

namespace {

namespace ids = mw::ids;
using mw::FormIdOf;
using mw::GmstText;
using mw::gamecalls::Native;
using mw::gamecalls::PlayerRef;

constexpr const char* kPluginName = "LegacyRuntime.esp";
constexpr std::uint32_t kSaveRecord = 'SPMK', kSaveVersion = 1;

// Gold001.
constexpr std::uint32_t kGold = 0xF;

using SpellQueryFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell);
using AddSpellFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell, bool verbose);
using CastFn = void (*)(void* vm, std::uint32_t stack, void* spell, void* source, void* target);

SpellQueryFn g_hasSpell = nullptr, g_removeSpell = nullptr;
AddSpellFn g_addSpell = nullptr;
CastFn g_cast = nullptr;
SKSEMessagingInterface* g_messaging = nullptr;

// A converted effect from a sidecar; `open` when its game lets a player make spells with it.
struct Family {
    Row row;
    bool open = false;
};
std::list<Json> g_sidecars;
std::map<std::uint32_t, Family> g_families;  // by the family keyword's FormID

// A made spell by plugin names, so any load order can read it.
struct SavedPart {
    std::string effect;
    Numbers numbers;
};
struct Recipe {
    std::string name;
    float cost = 0.0f;
    std::vector<SavedPart> parts;
};
std::map<int, Recipe> g_recipes;

// Each blank spell and the effect items its record came with.
struct Slot {
    void* spell = nullptr;
    std::array<EffectItem*, kMaxParts> items{};
};
std::array<Slot, 2 * kSlots> g_slots;
bool g_ready = false;
bool g_loading = false;

std::string Lowered(std::string text) {
    std::transform(text.begin(), text.end(), text.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return text;
}

// A plugin's name as the list shows it: no extension, spaces for underscores.
std::string PluginTitle(std::string file) {
    file = file.substr(0, file.rfind('.'));
    std::replace(file.begin(), file.end(), '_', ' ');
    return file;
}

Family* FamilyOf(void* effect) {
    void** keywords = At<void**>(effect, kMgefKeywords);
    const std::uint32_t count = keywords ? At<std::uint32_t>(effect, kMgefKeywordCount) : 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto found = keywords[i] ? g_families.find(FormIdOf(keywords[i])) : g_families.end();
        if (found != g_families.end()) return &found->second;
    }
    return nullptr;
}

// --------------------------------------------------- Skyrim's own effects ----

// What makes copies of one of Skyrim's effects one row: the plugin, the name and what it does.
using GroupKey = std::tuple<std::string, std::string, int, int, int, int, void*, bool>;

GroupKey GroupOf(void* effect) {
    return {FileOf(effect), TextAt(effect, kMgefName), Data<int>(effect, kMgefArchetype),
            Data<int>(effect, kMgefValue), Data<int>(effect, kMgefSecondValue), Data<int>(effect, kMgefResist),
            Data<void*>(effect, kMgefItem), (FlagsOf(effect) & kDetrimental) != 0};
}

bool Usable(void* effect) {
    return !(FlagsOf(effect) & kHiddenInUi) && Data<int>(effect, kMgefCast) != kConstant &&
           Data<int>(effect, kMgefDelivery) != kContact && !TextAt(effect, kMgefName).empty();
}

// What the spells of the load order give each effect: a duration, an area.
struct Authored {
    std::set<void*> timed, spread;
};

// Adds `effect` as a way to cast its row unless that casting type and delivery are there; one with an area
// burst joins the plain one's. It takes a duration only when a spell gives it one, and so an area on the
// caster's side: there it means everyone around but not the caster.
// See: docs/commentary/tes_runtime_spellmaking.md#duration
void AddRange(Row* row, void* effect, const Authored& authored) {
    const int cast = Data<int>(effect, kMgefCast), delivery = Data<int>(effect, kMgefDelivery);
    const std::uint32_t flags = FlagsOf(effect);
    const bool burst = Data<void*>(effect, kMgefExplosion) != nullptr;
    std::vector<Range>& ranges = row->stats[0].ranges;
    auto same = std::find_if(ranges.begin(), ranges.end(),
                             [&](const Range& r) { return r.cast == cast && r.delivery == delivery; });
    if (same == ranges.end()) {
        ranges.push_back({cast, delivery, nullptr, nullptr,
                          {Rules::kSkyrim, Data<float>(effect, kMgefBaseCost), !(flags & kNoMagnitude),
                           false, !(flags & kNoArea) && delivery != kSelf}});
        same = ranges.end() - 1;
    }
    if (authored.timed.count(effect) && !(flags & kNoDuration) && cast != kConcentration) same->pricing.duration = true;
    if (authored.spread.count(effect)) same->pricing.area = true;
    void*& place = burst ? same->burst : same->effect;
    if (!place) place = effect;
    if (burst) same->pricing.area = true;
}

// The rows of the `known` effects, each with every range the game has for it.
std::vector<Row> SkyrimRows(const std::set<void*>& known, const Authored& authored) {
    std::map<GroupKey, Row> groups;
    for (void* effect : known) {
        Row& row = groups[GroupOf(effect)];
        if (row.stats.empty()) {
            row.name = TextAt(effect, kMgefName);
            row.source = PluginTitle(FileOf(effect));
            row.stats.resize(1);
        }
        AddRange(&row, effect, authored);
    }
    for (void* effect : FormsOfType(kTypeMgef)) {
        if (!Usable(effect) || Data<int>(effect, kMgefDelivery) == kTargetLocation || FamilyOf(effect)) continue;
        const auto found = groups.find(GroupOf(effect));
        if (found != groups.end()) AddRange(&found->second, effect, authored);
    }
    std::vector<Row> rows;
    for (auto& kv : groups) {
        for (Range& range : kv.second.stats[0].ranges) {
            if (!range.effect) range.effect = range.burst;
        }
        rows.push_back(std::move(kv.second));
    }
    return rows;
}

// ------------------------------------------------------------- the list ----

// Whether two rows are one effect: every copy acts, looks and costs the same. A script is not in the record's
// DATA, so scripted effects match only when they are the same source effect.
bool SameEffect(const Row& a, const Row& b) {
    if (a.stats.size() != b.stats.size()) return false;
    for (std::size_t s = 0; s < a.stats.size(); ++s) {
        const auto &left = a.stats[s].ranges, &right = b.stats[s].ranges;
        if (left.size() != right.size()) return false;
        for (std::size_t r = 0; r < left.size(); ++r) {
            if (left[r].pricing.rules != right[r].pricing.rules || !Alike(left[r].effect, right[r].effect)) return false;
            const bool scripted = Data<int>(left[r].effect, kMgefArchetype) == kArchetypeScript;
            if (scripted && (a.key.empty() || a.key != b.key)) return false;
        }
    }
    return true;
}

// Names each row, with its plugin where two rows share a name, and sorts them.
void Label(std::vector<Row>* rows) {
    std::map<std::string, int> names;
    for (const Row& row : *rows) ++names[Lowered(row.name)];
    for (Row& row : *rows) {
        row.label = names[Lowered(row.name)] > 1 ? row.name + " (" + row.source + ")" : row.name;
    }
    std::sort(rows->begin(), rows->end(),
              [](const Row& a, const Row& b) { return Lowered(a.label) < Lowered(b.label); });
}

bool IsSlot(void* spell) {
    return std::any_of(g_slots.begin(), g_slots.end(), [spell](const Slot& slot) { return slot.spell == spell; });
}

// Sorts what `spell` teaches into converted effects and Skyrim's own.
void Learn(void* spell, bool power, std::set<const Family*>* converted, std::set<void*>* own) {
    EffectItem** items = At<EffectItem**>(spell, kSpellEffects);
    const std::uint32_t count = items ? At<std::uint32_t>(spell, kSpellEffectCount) : 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        void* effect = items[i] ? items[i]->effect : nullptr;
        if (!effect) continue;
        if (const Family* family = FamilyOf(effect)) {
            if (family->open) converted->insert(family);
        } else if (!power && Usable(effect) && !NeedsPerk(*items[i])) {
            own->insert(effect);
        }
    }
}

Authored AuthoredNumbers(const std::vector<void*>& spells) {
    Authored authored;
    for (void* spell : spells) {
        EffectItem** items = At<EffectItem**>(spell, kSpellEffects);
        const std::uint32_t count = items && !IsSlot(spell) ? At<std::uint32_t>(spell, kSpellEffectCount) : 0;
        for (std::uint32_t i = 0; i < count; ++i) {
            if (items[i] && items[i]->duration) authored.timed.insert(items[i]->effect);
            if (items[i] && items[i]->area) authored.spread.insert(items[i]->effect);
        }
    }
    return authored;
}

// What an effect on an actor value does, from its DATA; empty for any other effect.
std::string ValueText(void* effect) {
    const auto name = [effect](std::size_t at) -> std::string {
        switch (Data<int>(effect, at)) {
            case 24: return "Health";
            case 25: return "Magicka";
            case 26: return "Stamina";
            default: return "";
        }
    };
    const int archetype = Data<int>(effect, kMgefArchetype);
    const std::string first = name(kMgefValue);
    if ((archetype != kArchetypeValue && archetype != kArchetypeDualValue) || first.empty()) return "";
    const std::string second = archetype == kArchetypeDualValue ? name(kMgefSecondValue) : "";
    const std::uint32_t flags = FlagsOf(effect);
    const bool down = (flags & kDetrimental) != 0;
    const std::string values = second.empty() ? first : first + " and " + second;
    if (flags & kRecover) return (down ? "Lowers " : "Raises ") + values + " while it lasts.";
    return (down ? "Damages " : "Restores ") + values + ((flags & kNoDuration) ? "." : " every second.");
}

// Skyrim's own text of an effect, with the numbers of the spell in it.
std::string WithNumbers(std::string text, const Numbers& numbers) {
    const std::pair<const char*, int> tags[] = {
        {"<mag>", static_cast<int>(numbers.magnitude)}, {"<dur>", numbers.duration}, {"<area>", numbers.area}};
    for (const auto& tag : tags) {
        for (std::size_t at; (at = Lowered(text).find(tag.first)) != std::string::npos;) {
            text.replace(at, std::char_traits<char>::length(tag.first), std::to_string(tag.second));
        }
    }
    text.erase(std::remove_if(text.begin(), text.end(), [](char c) { return c == '<' || c == '>'; }), text.end());
    return text;
}

// ------------------------------------------------------- the blank spells ----

void Blank(const Slot& slot) {
    if (!slot.spell) return;
    *slot.items[0] = {0.0f, 0, 0, 0, slot.items[0]->effect, 0.0f, 0, nullptr};
    At<std::uint32_t>(slot.spell, kSpellEffectCount) = 1;
    At<std::uint32_t>(slot.spell, kSpellCost) = 0;
    SetName(slot.spell, "Custom Spell");
}

using Effect = std::pair<void*, Numbers>;

// How a spell of `effects` leaves the hand: aimed when any is.
int DeliveryOf(const std::vector<Effect>& effects) {
    int delivery = kSelf;
    for (const Effect& effect : effects) {
        const int own = Data<int>(effect.first, kMgefDelivery);
        delivery = own == kAimed || delivery == kAimed ? static_cast<int>(kAimed) : std::max(delivery, own);
    }
    return delivery;
}

// Writes a spell of `effects` into `slot`. The main effect gives the spell its missile, so it is the dearest one
// that leaves the hand as the spell does.
void Fill(const Slot& slot, const Recipe& recipe, const std::vector<Effect>& effects) {
    const int delivery = DeliveryOf(effects);
    int hostile = 0;
    float dearest = -1.0f;
    void* main = effects[0].first;
    for (std::size_t i = 0; i < effects.size(); ++i) {
        void* effect = effects[i].first;
        const Numbers& n = effects[i].second;
        const float cost = Data<float>(effect, kMgefBaseCost) * std::max(1.0f, n.magnitude) *
                           static_cast<float>(std::max(1, n.duration));
        *slot.items[i] = {n.magnitude, static_cast<std::uint32_t>(n.area), static_cast<std::uint32_t>(n.duration),
                          0, effect, cost, 0, nullptr};
        hostile += (FlagsOf(effect) & kHostile) != 0;
        if (cost > dearest && Data<int>(effect, kMgefDelivery) == delivery) {
            dearest = cost;
            main = effect;
        }
    }
    At<std::uint32_t>(slot.spell, kSpellEffectCount) = static_cast<std::uint32_t>(effects.size());
    At<int>(slot.spell, kSpellHostile) = hostile;
    At<void*>(slot.spell, kSpellMainEffect) = main;
    At<void*>(slot.spell, kSpellMenuObject) = Data<void*>(main, kMgefMenuObject);
    At<std::uint32_t>(slot.spell, kSpellCost) = static_cast<std::uint32_t>(recipe.cost);
    At<int>(slot.spell, kSpellCast) = Data<int>(main, kMgefCast);
    At<int>(slot.spell, kSpellDelivery) = delivery;
    SetName(slot.spell, recipe.name);
}

const Slot& SlotAt(int index) { return g_slots[static_cast<std::size_t>(index)]; }

// Whether a spell is written there: a blank one's effect costs nothing.
bool Written(const Slot& slot) { return slot.items[0]->cost > 0.0f; }

// The blank spell that casts the Self effects of the spell in slot `index`.
const Slot& SelfSlot(int index) { return SlotAt(index + kSlots); }

// Writes `recipe` into slot `index`; false, leaving it blank, when an effect's plugin is not loaded. Self effects
// of a spell cast on others go into the slot's second spell: the engine gives a spell's every effect to its target.
// See: docs/commentary/tes_runtime_spellmaking.md#mixed-ranges
bool Write(int index, const Recipe& recipe) {
    if (!SlotAt(index).spell || recipe.parts.empty() || recipe.parts.size() > kMaxParts) return false;
    std::vector<Effect> own, others;
    for (const SavedPart& part : recipe.parts) {
        void* effect = FormFromRef(part.effect);
        if (!effect) return false;
        (Data<int>(effect, kMgefDelivery) == kSelf ? own : others).push_back({effect, part.numbers});
    }
    Fill(SlotAt(index), recipe, others.empty() ? own : others);
    if (!others.empty() && !own.empty()) Fill(SelfSlot(index), recipe, own);
    return true;
}

void BlankMade(int index) {
    Blank(SlotAt(index));
    Blank(SelfSlot(index));
}

void BlankAll() {
    for (const auto& kv : g_recipes) BlankMade(kv.first);
    g_recipes.clear();
}

bool FindSlots() {
    for (int i = 0; i < 2 * kSlots; ++i) {
        Slot& slot = g_slots[static_cast<std::size_t>(i)];
        slot.spell = FormFromFile(kFirstSlot + static_cast<std::uint32_t>(i), kPluginName);
        if (!slot.spell || At<std::uint32_t>(slot.spell, kSpellEffectCount) < kMaxParts) return false;
        EffectItem** items = At<EffectItem**>(slot.spell, kSpellEffects);
        std::copy(items, items + kMaxParts, slot.items.begin());
        Blank(slot);
    }
    return true;
}

int FreeSlot() {
    for (int i = 0; i < kSlots; ++i) {
        if (!g_recipes.count(i)) return i;
    }
    return -1;
}

// ------------------------------------------------------------- saving ----

std::string Packed() {
    Json all = Json::Array();
    for (const auto& kv : g_recipes) {
        Json spell = Json::Object(), parts = Json::Array();
        for (const SavedPart& part : kv.second.parts) {
            Json row = Json::Object();
            row.set("effect", part.effect);
            row.set("magnitude", static_cast<double>(part.numbers.magnitude));
            row.set("duration", part.numbers.duration);
            row.set("area", part.numbers.area);
            parts.push(row);
        }
        spell.set("slot", kv.first);
        spell.set("name", kv.second.name);
        spell.set("cost", static_cast<double>(kv.second.cost));
        spell.set("parts", parts);
        all.push(spell);
    }
    return all.dump();
}

void Restore(const std::string& body) {
    BlankAll();
    int written = 0;
    const Json all = Json::Parse(body);
    for (const Json& spell : all.items()) {
        const int slot = spell["slot"].asInt(-1);
        if (slot < 0 || slot >= kSlots) continue;
        Recipe recipe{spell["name"].asString(), static_cast<float>(spell["cost"].asNumber()), {}};
        for (const Json& part : spell["parts"].items()) {
            recipe.parts.push_back({part["effect"].asString(),
                                    {static_cast<float>(part["magnitude"].asNumber()), part["duration"].asInt(),
                                     part["area"].asInt()}});
        }
        written += Write(slot, recipe);
        g_recipes[slot] = std::move(recipe);
    }
    Log("spellmaking: %zu made spell(s) in the save, %d written", g_recipes.size(), written);
}

// ------------------------------------------------------------ sidecars ----

Range SidecarRange(const std::string& name, const Json& forms, const Pricing& pricing) {
    Range range;
    range.delivery = name == "Self" ? kSelf : name == "Touch" ? kTargetActor : kAimed;
    range.effect = FormFromRef(forms.at(0).asString());
    range.burst = forms.size() > 1 ? FormFromRef(forms.at(1).asString()) : nullptr;
    range.pricing = pricing;
    // Oblivion and Morrowind give a spell cast on oneself no area.
    if (range.delivery == kSelf) range.pricing.area = false;
    return range;
}

void AddFamily(const std::string& plugin, Rules rules, const std::string& keyword, const Json& effect) {
    void* form = FormFromRef(keyword);
    if (!form) return;
    Family& family = g_families[FormIdOf(form)];
    family.row = {effect["name"].asString(), PluginTitle(plugin), "", effect["key"].asString(), {}};
    const Pricing pricing{rules, static_cast<float>(effect["base_cost"].asNumber()), effect["magnitude"].asBool(),
                          effect["duration"].asBool(), effect["area"].asBool()};
    for (const Json& entry : effect["stats"].items()) {
        Stat stat{entry["name"].asString(), {}};
        for (const char* name : {"Self", "Touch", "Target"}) {
            if (!entry["ranges"].has(name)) continue;
            Range range = SidecarRange(name, entry["ranges"][name], pricing);
            range.amount = static_cast<float>(effect["amount"].asNumber());
            if (range.effect) stat.ranges.push_back(range);
        }
        if (!stat.ranges.empty()) family.row.stats.push_back(std::move(stat));
    }
    family.open = !family.row.stats.empty();
}

void ResolveSidecars() {
    for (const Json& doc : g_sidecars) {
        const Rules rules = doc["rules"].asString() == "morrowind" ? Rules::kMorrowind : Rules::kOblivion;
        for (const auto& effect : doc["effects"].fields()) {
            AddFamily(doc["source"].asString(), rules, effect.first, effect.second);
        }
        for (const Json& closed : doc["closed"].items()) {
            if (void* form = FormFromRef(closed.asString())) g_families[FormIdOf(form)].open = false;
        }
    }
    Log("spellmaking: %zu sidecar(s), %zu converted effect(s)", g_sidecars.size(), g_families.size());
    g_sidecars.clear();
}

std::string SchoolName(void* effect) {
    switch (Data<int>(effect, kMgefSkill)) {
        case 18: return "Alteration";
        case 19: return "Conjuration";
        case 20: return "Destruction";
        case 21: return "Illusion";
        case 22: return "Restoration";
        default: return "";
    }
}

// ------------------------------------------------------- mixed ranges ----

// Casts the Self effects of a made spell on the player as the spell leaves the hand.
class FireSink {
public:
    virtual ~FireSink() = default;
    virtual int ReceiveEvent(const ActionEvent* event, void*) {
        if (!event || event->type != kSpellFire || !event->source || event->actor != PlayerRef()) return 0;
        for (const auto& kv : g_recipes) {
            void* self = SelfSlot(kv.first).spell;
            if (SlotAt(kv.first).spell != event->source || !Written(SelfSlot(kv.first))) continue;
            mw::PostToMainThread([self] { g_cast(g_api.vm, 0, self, PlayerRef(), PlayerRef()); });
        }
        return 0;
    }
};

FireSink g_fireSink;

// ----------------------------------------------------------------- life ----

void Load(const PartStart& start) {
    g_messaging = start.messaging;
    ForEachSidecar("spellmaking.json", [](const std::string&, const Json& doc) { g_sidecars.push_back(doc); });
}

void Install() {
    g_hasSpell = Native<SpellQueryFn>("Actor.HasSpell", ids::kActorHasSpell);
    g_removeSpell = Native<SpellQueryFn>("Actor.RemoveSpell", ids::kActorRemoveSpell);
    g_addSpell = Native<AddSpellFn>("Actor.AddSpell", ids::kActorAddSpell);
    g_cast = Native<CastFn>("Spell.Cast", ids::kSpellCast);
    ResolveSidecars();
    g_ready = g_hasSpell && g_removeSpell && g_addSpell && g_cast && g_api.fixedStringCtor && g_api.fixedStringDtor &&
              FindSlots();
    Log("spellmaking: %s", g_ready ? "ready" : "OFF (an address or LegacyRuntime.esp is missing)");
    if (!g_ready) return;
    InstallMenu(g_messaging);
    enchanting::Install(g_messaging);
    AddSkseEventSink(g_messaging, SKSEMessagingInterface::kDispatcher_ActionEvent, &g_fireSink, "spellmaking");
}

// The engine restores active effects before SKSE hands the co-save out, so the spells are read from its file.
// See: docs/commentary/tes_runtime_spellmaking.md#saving
void BeforeLoad(const std::string& save) {
    g_loading = true;
    BlankAll();
    for (const CoSaveRecord& record : ReadOldCoSave(save, kRuntimeCoSaveId)) {
        if (record.type == kSaveRecord && record.version == kSaveVersion) Restore(record.body);
    }
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) Install();
    if (!g_ready) return;
    if (msg->type == SKSEMessagingInterface::kMessage_NewGame) BlankAll();
    if (msg->type == SKSEMessagingInterface::kMessage_PostLoadGame) g_loading = false;
    if (msg->type == SKSEMessagingInterface::kMessage_PreLoadGame && msg->data) {
        BeforeLoad(std::string(static_cast<const char*>(msg->data), msg->dataLen).c_str());
    }
}

void Save(SKSESerializationInterface* intfc) {
    if (g_recipes.empty() || !intfc->OpenRecord(kSaveRecord, kSaveVersion)) return;
    const std::string body = Packed();
    intfc->WriteRecordData(body.data(), static_cast<UInt32>(body.size()));
}

bool LoadRecord(SKSESerializationInterface*, std::uint32_t type, std::uint32_t version, const std::string& body) {
    if (type != kSaveRecord) return false;
    if (g_ready && version == kSaveVersion && body != Packed()) Restore(body);
    return true;
}

void Revert() {
    enchanting::Revert();
    if (g_ready && !g_loading) BlankAll();
}

}  // namespace

float Part::Cost() const {
    const Range& range = Chosen();
    return EffectCost(range.pricing, numbers, range.delivery == kAimed);
}

std::string Part::About() const {
    const Range& range = Chosen();
    // Oblivion's texts are the Construction Set's notes, which that game never shows.
    const std::string text = range.pricing.rules == Rules::kOblivion ? "" : TextAt(range.effect, kMgefText);
    return text.empty() ? ValueText(range.effect) : WithNumbers(text, numbers);
}

std::string Part::Name() const {
    const std::string& stat = ChosenStat().name;
    if (stat.empty()) return row.label;
    const std::size_t space = row.name.rfind(' ');
    const std::string last = space == std::string::npos ? "" : row.name.substr(space + 1);
    return last == "Attribute" || last == "Skill" ? row.name.substr(0, space + 1) + stat : row.name + ": " + stat;
}

std::vector<Row> KnownEffects() {
    std::set<void*> own;
    std::set<const Family*> converted;
    void* player = PlayerRef();
    const std::vector<void*> spells = g_ready && player ? FormsOfType(kTypeSpell) : std::vector<void*>();
    for (void* spell : spells) {
        const int type = At<int>(spell, kSpellType);
        const bool power = type == kTypePower || type == kTypeLesserPower;
        if (type != kTypeOrdinary && !power) continue;
        if (!IsSlot(spell) && g_hasSpell(g_api.vm, 0, player, spell)) Learn(spell, power, &converted, &own);
    }
    std::vector<Row> rows = SkyrimRows(own, AuthoredNumbers(spells));
    for (const auto& kv : g_families) {
        const Row& row = kv.second.row;
        if (!converted.count(&kv.second)) continue;
        if (std::none_of(rows.begin(), rows.end(), [&row](const Row& other) { return SameEffect(row, other); })) {
            rows.push_back(row);
        }
    }
    Label(&rows);
    return rows;
}

const Pricing* PricingOf(void* effect) {
    const Family* family = effect ? FamilyOf(effect) : nullptr;
    return family && !family->row.stats.empty() ? &family->row.stats[0].ranges[0].pricing : nullptr;
}

Quote PriceOf(const std::vector<Part>& parts, const Seller& seller) {
    Quote quote;
    float dearest = -1.0f;
    for (const Part& part : parts) {
        const float cost = part.Cost();
        quote.cost += cost;
        if (cost <= dearest) continue;
        dearest = cost;
        quote.school = SchoolName(part.Chosen().effect);
    }
    if (parts.empty()) return quote;
    quote.skill = SkillNeeded(quote.cost);
    quote.gold = GoldPrice(quote.cost);
    if (!seller.id.empty()) quote.gold = mw::BarterOffer(seller.id, quote.gold, true);
    return quote;
}

namespace {

// Why the spell cannot be made, or empty.
std::string Refusal(const std::string& name, const std::vector<Part>& parts, const Quote& quote) {
    if (name.empty()) return GmstText("sNotifyMessage10", "You must enter a name for the spell.");
    if (parts.empty()) return GmstText("sNotifyMessage30", "The spell needs at least one effect.");
    const auto value = mw::Hooks().actorValue;
    if (!quote.school.empty() && value && value("player", quote.school.c_str()) < static_cast<float>(quote.skill)) {
        return "This spell needs " + quote.school + " " + std::to_string(quote.skill) + ".";
    }
    if (quote.gold > mw::PlayerGold()) return GmstText("sNotifyMessage18", "You do not have enough gold.");
    return FreeSlot() < 0 ? "You have made too many spells. Delete one first." : "";
}

// One effect as it is saved, without the numbers it does not take.
SavedPart SavedFrom(const Part& part) {
    const Range& range = part.Chosen();
    Numbers numbers = part.numbers;
    if (!range.pricing.magnitude) numbers.magnitude = range.amount;
    if (!range.pricing.duration) numbers.duration = 0;
    if (!range.pricing.area) numbers.area = 0;
    return {RefOf(numbers.area > 0 && range.burst ? range.burst : range.effect), numbers};
}

}  // namespace

std::string Make(const std::string& name, const std::vector<Part>& parts, const Seller& seller) {
    const Quote quote = PriceOf(parts, seller);
    const std::string refusal = Refusal(name, parts, quote);
    if (!refusal.empty()) return refusal;
    const int slot = FreeSlot();
    Recipe recipe{name, quote.cost, {}};
    for (const Part& part : parts) recipe.parts.push_back(SavedFrom(part));
    if (!Write(slot, recipe)) return "The spell could not be made.";
    if (void* gold = g_api.lookupForm(kGold)) {
        condition::Remove(PlayerRef(), gold, nullptr, quote.gold,
                          seller.ref ? mw::gamecalls::RefByRuntimeId(seller.ref) : nullptr);
    }
    Log("spellmaking: '%s' made in slot %d: %zu effect(s), %.1f magicka, %d gold", name.c_str(), slot, parts.size(),
        quote.cost, quote.gold);
    for (const SavedPart& part : recipe.parts) {
        Log("spellmaking:   %s magnitude %.0f duration %d area %d", part.effect.c_str(), part.numbers.magnitude,
            part.numbers.duration, part.numbers.area);
    }
    g_recipes[slot] = std::move(recipe);
    g_addSpell(g_api.vm, 0, PlayerRef(), SlotAt(slot).spell, false);
    return "";
}

std::vector<Made> MadeSpells() {
    std::vector<Made> made;
    for (const auto& kv : g_recipes) made.push_back({kv.first, kv.second.name});
    return made;
}

void Forget(int slot) {
    if (!g_recipes.count(slot)) return;
    g_removeSpell(g_api.vm, 0, PlayerRef(), SlotAt(slot).spell);
    BlankMade(slot);
    g_recipes.erase(slot);
    Log("spellmaking: slot %d is blank again", slot);
}

const tesruntime::Part& PartHooks() {
    static const tesruntime::Part part = {"Spellmaking", nullptr, Load, OnMessage, nullptr, Save, LoadRecord,
                                          nullptr, Revert};
    return part;
}

}  // namespace tesruntime::spellmaking

namespace tesruntime {

const Part& SpellmakingPart() { return spellmaking::PartHooks(); }

}  // namespace tesruntime
