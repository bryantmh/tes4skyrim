#include "perk_menu.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <deque>
#include <fstream>
#include <iterator>
#include <map>
#include <sstream>
#include <vector>

#include "activation.h"
#include "addresses.h"
#include "custom_menu.h"
#include "custom_skills.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "perk_calls.h"
#include "perk_ring.h"
#include "perk_tiles.h"
#include "perk_trees.h"
#include "script_tables.h"
#include "sever.h"
#include "ui_message.h"

namespace tesruntime::mw {

namespace {

constexpr const char* kMenuFiles = "Data\\SKSE\\Plugins\\LegacyPerks\\";

// The actor values whose places in the engine's table the trees borrow, from the first: MarksmanSkillAdvance and
// the six after it, which nothing asks for while the menu holds the game.
constexpr int kFirstValue = 116;
constexpr std::size_t kMostTrees = 7;
constexpr int kSkyrimSkills = 18;

// StatsMenu: its skills (a BSTArray of actor values), how many trees its loops go through, the one turned to, and
// how far it has built itself (0x18 when done). The flat menu's places are the same on 1.5.97, 1.6 and 1.7.
struct Layout {
    std::size_t skills, skillCount, treeCount, turnedTo, buildStep;
};
constexpr Layout kFlat{0x50, 0x60, 0x310, 0x1c0, 0x1d0}, kVr{0x78, 0x88, 0x2c8, 0x248, 0x258};
constexpr std::uint32_t kFirstTreeStep = 6, kBuilt = 0x18;

constexpr std::size_t kSkillPanels = 0x100;   // VR's panels under the trees

// How the flat menu opens: its models load, the camera flies in (a sequence: the time it ends and the time it is at),
// then glides to the tree in front (when it began, in milliseconds, and whether it still does), and the menu is in
// its ring. Its movie fades in from there.
constexpr std::size_t kMovie = 0x10, kLoaded = 0x323, kWayIn = 0x290, kSequenceEnd = 0x4c, kSequenceAt = 0x58;
constexpr std::size_t kGlideFrom = 0x278, kGlides = 0x31c, kState = 0x1b8;
constexpr float kLongAgo = 10000.0f, kMovieFadeSeconds = 1.0f;
constexpr int kMostSteps = 40;

// UIMessage: its type; the first a menu gets is Show.
constexpr std::size_t kMessageType = 0x08;
constexpr std::uint32_t kUpdate = 0, kShow = 1;
constexpr std::size_t kProcessMessageSlot = 4;
constexpr const char* kStatsMenuClass = ".?AVStatsMenu@@";
constexpr const char* kStatsMenuEvents = "StatsMenu::ProcessMessage";

// The movie's list of the skills.
constexpr const char* kSkillStats = "StatsMenu.SkillStatsA.";
constexpr std::size_t kStatsPerSkill = 5, kLegendaryStat = 4;

// A perk's card and its text, and where the movie places them. The rule and the requirements under the text move down by
// the room, so a second line of text does not stand on the rule.
constexpr const char* kCard = "_root.StatsMenuBaseInstance.DescriptionCardInstance._y";
constexpr const char* kCardText = "_root.StatsMenuBaseInstance.DescriptionCardInstance.CardDescriptionTextInstance._y";
constexpr const char* kCardNeeds = "_root.StatsMenuBaseInstance.DescriptionCardInstance.SkillRequirementText._y";
constexpr double kCardY = 53.4, kCardTextY = 95.85, kCardRoom = 10.0;

// ActorValueInfo, and the table of them: a pointer for each value after the table's first field.
constexpr std::size_t kInfoSize = 0x128, kInfoName = 0x28, kInfoTree = 0x118, kInfoWidth = 0x120, kTable = 8;

// ActorValueOwner's virtuals: the value, and the base value, which also says who may make a skill legendary.
constexpr std::size_t kGetValueSlot = 1, kGetBaseSlot = 3, kSetBaseSlot = 4;
// The most the player's own level reads as in a base value: it is no skill, so it never starts over.
constexpr float kNeverLegendary = 99.0f;
// What a tree's id has before its skill's key.
constexpr const char* kTreeIds = "legacy";

// BGSPerk's conditions, a list of nodes: the next, the number compared with, the function, its first parameter.
constexpr std::size_t kPerkConditions = 0x58, kNodeSize = 0x40, kNodeNumber = 0x08, kNodeFunction = 0x18, kNodeParameter = 0x20;
constexpr std::uint16_t kGetGlobalValue = 74, kGetBaseActorValue = 277;

// The lengths of the menu's two functions, and where the second asks for a skill's description: a player's own Custom
// Skills Framework has already put its answer there, so that call no longer goes to the engine's.
struct Reach {
    std::size_t skills, card, describe;
};
constexpr Reach kReach{0x92e, 0x19ea, 0x154d}, kReachSe{0x8bc, 0x1922, 0x148f}, kReachVr{0xafd, 0x1922, 0};

using ProcessMessageFn = std::uint32_t (*)(void* menu, void* message);
using InitSkillsFn = void (*)(void* menu);
using GetValueFn = float (*)(void* owner, int value);
using SkillProgressFn = void (*)(void* skills, int value, float* level, float* points, float* needed, int* legendary);
using RequirementsFn = void (*)(void* perk, char* out, int size, const char* before, const char* after);
using DescribeFn = void* (*)(void* out, int value);
using SetBaseFn = void (*)(void* owner, int value, float base);
using CountLegendaryFn = void (*)(void* skills, int value);
using FormatFn = void (*)(void* string, const char* format, ...);

// BGSSkillPerkTreeNode.
template <class T>
struct EngineArray {
    T* data = nullptr;
    std::uint32_t capacity = 0, pad = 0, size = 0, pad2 = 0;
};
struct Node {
    void* vtable = nullptr;
    std::uint32_t index = 0, pad = 0;
    EngineArray<Node*> children, parents;
    void* perk = nullptr;
    std::uint32_t shown = 1, gridX = 0, gridY = 0, pad2 = 0;
    void* skill = nullptr;
    float x = 0, y = 0;
};
static_assert(sizeof(Node) == 0x68, "the engine reads these");

struct Tree {
    alignas(8) char info[kInfoSize] = {};
    std::deque<Node> nodes;
    std::deque<std::vector<Node*>> links;
    std::string capitals, description;
    void* level = nullptr;
    void* progress = nullptr;
    bool isSkill = false;   // Wastelander goes by the player's own level
    CustomSkill skill = CustomSkill::Guns;
    std::vector<std::string> stars;
};

struct Menu {
    std::deque<Tree> trees;
    std::string sky;
};

ProcessMessageFn g_processMessage = nullptr;
InitSkillsFn g_initSkills = nullptr;
GetValueFn g_getValue = nullptr, g_getBase = nullptr;
SetBaseFn g_setBase = nullptr;
CountLegendaryFn g_countLegendary = nullptr;
SkillProgressFn g_skillProgress = nullptr;
RequirementsFn g_requirements = nullptr;
DescribeFn g_describe = nullptr;
FormatFn g_format = nullptr;
void** g_values = nullptr;
bool g_ready = false;

std::map<std::string, Menu> g_menus;
const Menu* g_lent = nullptr;   // what the menu now open shows; null for Skyrim's skills
const Menu* g_next = nullptr;   // what the next one will
bool g_shown = false;           // whether that one has opened
bool g_hurry = false;           // whether it builds itself at once
std::uint32_t g_ownTree = 0, g_skyrimTree = 0;
bool g_oursLast = false;        // whether the engine's one last tree is ours
void* g_ownInfos[kMostTrees] = {};

// ------------------------------------------------------------- one tree

float GlobalValue(void* global) { return global ? At<float>(global, ids::kOffGlobalValue) : 0.0f; }

void SetGlobal(void* global, float value) {
    if (global) At<float>(global, ids::kOffGlobalValue) = value;
}

std::string Lowered(std::string text) {
    for (char& c : text) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
}

void** InfoPlace(int value) { return &At<void*>(*g_values, kTable + sizeof(void*) * static_cast<std::size_t>(value)); }

void* FormOf(const Json& field) {
    const FormRef form = ParseFormRefField(field.asString());
    return gamecalls::Form(&form);
}

// Points an engine array at `links`, which the tree keeps.
void Hand(Tree& tree, EngineArray<Node*>& array, std::vector<Node*> links) {
    if (links.empty()) return;
    tree.links.push_back(std::move(links));
    array.data = tree.links.back().data();
    array.size = array.capacity = static_cast<std::uint32_t>(tree.links.back().size());
}

// Where a star stands: a cell of the menu's grid and the rest inside the cell.
void Place(Node& node, float x, float y, int width) {
    const float across = x + static_cast<float>(width) * 0.5f;
    const float lift = 0.12f * static_cast<float>((width + 1) / 2 + 1);
    const int gridX = std::max(static_cast<int>(across + 0.58f), 0);
    const int gridY = std::min(std::max(static_cast<int>(y - lift), 0), 4);
    node.gridX = static_cast<std::uint32_t>(gridX);
    node.gridY = static_cast<std::uint32_t>(gridY);
    node.x = across - static_cast<float>(gridX);
    node.y = y - static_cast<float>(gridY);
}

int WidthOf(const Json& stars) {
    int width = 1;
    for (const Json& star : stars.items()) width = std::max(width, static_cast<int>(std::ceil(star["x"].asNumber() * 2)));
    return width;
}

// Tree `number`'s stars but those that only unlock a DLC's recipes while no loaded game has them; their pictures go too.
std::vector<Json> StarsToShow(const std::string& menu, int number, const Json& all) {
    std::vector<Json> shown = all.items();
    for (std::size_t i = shown.size(); i-- > 0;) {
        if (!shown[i]["recipes"].asBool() || GameHasStar(Lowered(shown[i]["id"].asString()))) continue;
        shown.erase(shown.begin() + static_cast<std::ptrdiff_t>(i));
        DropPerkCell(menu, number, i);
    }
    return shown;
}

// The stars and their links; the root, node 0, opens every star that no other does.
void ReadStars(Tree& tree, const std::vector<Json>& stars, int width, void* nodeVtable) {
    std::map<std::string, Node*> byName;
    tree.nodes.resize(stars.size() + 1);
    for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
        Node& node = tree.nodes[i];
        node.vtable = nodeVtable;
        node.index = static_cast<std::uint32_t>(i);
        node.skill = tree.info;
        if (i == 0) continue;
        const Json& star = stars[i - 1];
        tree.stars.push_back(Lowered(star["id"].asString()));
        node.perk = FormOf(star["perk"]);
        Place(node, static_cast<float>(star["x"].asNumber()), static_cast<float>(star["y"].asNumber()), width);
        byName[star["id"].asString()] = &node;
    }
    std::map<Node*, std::vector<Node*>> children, parents;
    const auto link = [&](Node* from, Node* to) {
        children[from].push_back(to);
        parents[to].push_back(from);
    };
    for (std::size_t i = 1; i < tree.nodes.size(); ++i) {
        for (const Json& name : stars[i - 1]["links"].items()) {
            if (Node* to = byName[name.asString()]) link(&tree.nodes[i], to);
        }
    }
    for (std::size_t i = 1; i < tree.nodes.size(); ++i) {
        if (!parents.count(&tree.nodes[i])) link(&tree.nodes[0], &tree.nodes[i]);
    }
    for (Node& node : tree.nodes) {
        Hand(tree, node.children, children[&node]);
        Hand(tree, node.parents, parents[&node]);
    }
    At<void*>(tree.info, kInfoTree) = &tree.nodes[0];
    At<int>(tree.info, kInfoWidth) = width;
}

// Reads a menu's file; its trees' records start as copies of the skill whose tree gives the nodes their class.
bool ReadMenu(const std::string& name, Menu* menu) {
    std::ifstream file(kMenuFiles + name + ".json", std::ios::binary);
    std::stringstream text;
    text << file.rdbuf();
    const Json doc = Json::Parse(text.str());
    void* like = *InfoPlace(kSkyrimSkills);
    void* root = like ? At<void*>(like, kInfoTree) : nullptr;
    const std::vector<Json>& skills = doc["skills"].items();
    if (!root || skills.empty() || skills.size() > kMostTrees) return false;
    menu->sky = doc["skydome"]["model"].asString();
    for (const Json& skill : skills) {
        Tree& tree = menu->trees.emplace_back();
        std::memcpy(tree.info, like, kInfoSize);
        void* title = nullptr;
        if (!FixedString(&title, skill["name"].asString().c_str())) return false;
        At<void*>(tree.info, kInfoName) = title;
        for (const char c : skill["name"].asString()) {
            tree.capitals += static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        }
        tree.description = skill["description"].asString();
        tree.level = FormOf(skill["level"]);
        tree.progress = FormOf(skill["ratio"]);
        tree.isSkill = CustomSkillByKey(Lowered(skill["id"].asString()).substr(std::strlen(kTreeIds)), &tree.skill);
        const int number = static_cast<int>(menu->trees.size()) - 1;
        ReadStars(tree, StarsToShow(name, number, skill["nodes"]), WidthOf(skill["nodes"]), At<void*>(root, 0));
    }
    return true;
}

// The lent tree standing in for an actor value, or null.
const Tree* TreeFor(int value) {
    const std::size_t index = static_cast<std::size_t>(value - kFirstValue);
    return g_lent && value >= kFirstValue && index < g_lent->trees.size() ? &g_lent->trees[index] : nullptr;
}

// ------------------------------------------------------------- what the menu asks

float GetValue(void* owner, int value) {
    const Tree* tree = TreeFor(value);
    return tree ? GlobalValue(tree->level) : g_getValue(owner, value);
}

float GetBase(void* owner, int value) {
    const Tree* tree = TreeFor(value);
    if (!tree) return g_getBase(owner, value);
    const float level = GlobalValue(tree->level);
    return tree->isSkill ? level : std::min(level, kNeverLegendary);
}

// The engine sets a lent skill's base only to start it over. It then takes the tree's perks and gives their points
// back; the games' own perks that came with them go here, while it is still known which are held.
void SetBase(void* owner, int value, float base) {
    const Tree* tree = TreeFor(value);
    if (!tree) return g_setBase(owner, value, base);
    if (!tree->isSkill) return;
    TakeGamePerks(tree->stars);
    MakeCustomSkillLegendary(tree->skill, base);
    SetGlobal(tree->level, CustomSkillLevel(tree->skill));
    SetGlobal(tree->progress, CustomSkillProgress(tree->skill));
}

// The engine counts in a table that ends at Skyrim's skills; a lent skill keeps its own count.
void CountLegendary(void* skills, int value) {
    if (!TreeFor(value)) g_countLegendary(skills, value);
}

int TimesLegendary(const Tree& tree) { return tree.isSkill ? CustomSkillLegendary(tree.skill) : 0; }

void SkillProgress(void* skills, int value, float* level, float* points, float* needed, int* legendary) {
    const Tree* tree = TreeFor(value);
    if (!tree) return g_skillProgress(skills, value, level, points, needed, legendary);
    *level = GlobalValue(tree->level);
    *points = GlobalValue(tree->progress);
    *needed = 1.0f;
    if (legendary) *legendary = TimesLegendary(*tree);
}

void* Describe(void* out, int value) {
    const Tree* tree = TreeFor(value);
    if (!tree) return g_describe(out, value);
    std::memset(out, 0, 2 * sizeof(void*));
    g_format(out, "%s", tree->description.c_str());
    return out;
}

// The engine tells the movie each skill's level; a player's own Custom Skills Framework does it in its place, and does
// not know ours: five values a skill: its level, its name in capitals, its progress in percent, the color of its name,
// and how often it was made legendary.
void InitSkills(void* menu) {
    g_initSkills(menu);
    void* view = At<void*>(menu, kMovie);
    if (!g_lent || IsVr() || !view || !SkillsFrameworkLoaded()) return;
    for (std::size_t i = 0; i < g_lent->trees.size(); ++i) {
        const Tree& tree = g_lent->trees[i];
        const auto place = [&](std::size_t at) { return kSkillStats + std::to_string(kStatsPerSkill * i + at); };
        MovieSetNumber(view, place(0).c_str(), GlobalValue(tree.level));
        MovieSetText(view, place(1).c_str(), tree.capitals.c_str());
        MovieSetNumber(view, place(2).c_str(), 100.0 * GlobalValue(tree.progress));
        MovieSetNumber(view, place(kLegendaryStat).c_str(), TimesLegendary(tree));
    }
    MovieInvokeMethod(view, "_root.StatsMenuBaseInstance", "UpdateSkillList", nullptr, 0);
}

// The engine names the skills a perk asks for by its GetBaseActorValue conditions; ours ask for the level globals.
void Requirements(void* perk, char* out, int size, const char* before, const char* after) {
    std::deque<std::vector<char>> asked;
    for (void* node = g_lent ? At<void*>(perk, kPerkConditions) : nullptr; node; node = At<void*>(node, 0)) {
        if (At<std::uint16_t>(node, kNodeFunction) != kGetGlobalValue || At<float>(node, kNodeNumber) <= 0) continue;
        for (std::size_t i = 0; i < g_lent->trees.size(); ++i) {
            if (At<void*>(node, kNodeParameter) != g_lent->trees[i].level) continue;
            std::vector<char> copy(static_cast<char*>(node), static_cast<char*>(node) + kNodeSize);
            At<std::uint16_t>(copy.data(), kNodeFunction) = kGetBaseActorValue;
            At<std::uint64_t>(copy.data(), kNodeParameter) = kFirstValue + i;
            At<void*>(copy.data(), 0) = nullptr;
            if (!asked.empty()) At<void*>(asked.back().data(), 0) = copy.data();
            asked.push_back(std::move(copy));
        }
    }
    if (asked.empty()) return g_requirements(perk, out, size, before, after);
    alignas(8) char standIn[kPerkConditions + sizeof(void*)] = {};
    At<void*>(standIn, kPerkConditions) = asked.front().data();
    g_requirements(standIn, out, size, before, after);
}

const Layout& Fields() { return IsVr() ? kVr : kFlat; }

void Lend(const Menu* menu) {
    for (std::size_t i = 0; g_lent && i < g_lent->trees.size(); ++i) {
        *InfoPlace(kFirstValue + static_cast<int>(i)) = g_ownInfos[i];
    }
    g_lent = menu;
    for (std::size_t i = 0; menu && i < menu->trees.size(); ++i) {
        void** place = InfoPlace(kFirstValue + static_cast<int>(i));
        g_ownInfos[i] = *place;
        *place = const_cast<char*>(menu->trees[i].info);
    }
    if (!IsVr()) SetPerkRing(menu ? static_cast<int>(menu->trees.size()) : 0);
}

// Before a menu first looks at its skills, they become the lent trees'. The engine keeps one last tree, whichever
// menu closed, so each of the two gets its own back.
void TakeOver(void* menu) {
    auto& turnedTo = At<std::uint32_t>(menu, Fields().turnedTo);
    if (!g_oursLast) g_skyrimTree = turnedTo;
    Lend(g_next);
    ForgetPerkMenu();
    g_shown = true;
    g_oursLast = g_lent != nullptr;
    if (!g_lent) {
        turnedTo = g_skyrimTree;
        return;
    }
    auto* values = At<std::uint32_t*>(menu, Fields().skills);
    const auto count = static_cast<std::uint32_t>(g_lent->trees.size());
    for (std::uint32_t i = 0; i < count; ++i) values[i] = kFirstValue + i;
    At<std::uint32_t>(menu, Fields().skillCount) = count;
    At<std::uint32_t>(menu, Fields().treeCount) = count;
    turnedTo = g_ownTree < count ? g_ownTree : 0;
}

// Each message builds one tree. After the last the menu would go on to Skyrim's eighteenth.
void EndBuilding(void* menu) {
    auto& step = At<std::uint32_t>(menu, Fields().buildStep);
    if (g_lent && step >= kFirstTreeStep + g_lent->trees.size()) step = std::max(step, kBuilt);
}

// Whether the flat menu stands as it will stay.
bool Settled(void* menu) {
    return At<std::uint32_t>(menu, kFlat.buildStep) >= kBuilt && At<int>(menu, kState) == 0 && !At<bool>(menu, kGlides);
}

// The flat menu builds a tree a frame, flies in and fades in; one that takes another's place does it all in the one
// frame that has its models.
std::uint32_t BuildAtOnce(void* menu, void* message) {
    std::uint32_t result = g_processMessage(menu, message);
    for (int i = 0; At<bool>(menu, kLoaded) && !Settled(menu) && i < kMostSteps; ++i) {
        if (void* wayIn = At<void*>(menu, kWayIn)) At<float>(wayIn, kSequenceAt) = At<float>(wayIn, kSequenceEnd);
        if (At<bool>(menu, kGlides)) At<float>(menu, kGlideFrom) -= kLongAgo;
        EndBuilding(menu);
        result = g_processMessage(menu, message);
    }
    if (!Settled(menu)) return result;
    g_hurry = false;
    if (void* view = At<void*>(menu, kMovie)) MovieAdvance(view, kMovieFadeSeconds);
    return result;
}

// Only a perk's card has requirements; the ring's has the skill's description alone.
void MakeRoomOnCard(void* menu) {
    void* view = At<void*>(menu, kMovie);
    double needs = 0;
    if (IsVr() || !view || !MovieGetNumber(view, kCardNeeds, &needs)) return;
    MovieSetNumber(view, kCard, kCardY + kCardRoom);
    MovieSetNumber(view, kCardText, kCardTextY - kCardRoom);
}

std::uint32_t ProcessMessage(void* menu, void* message) {
    const std::uint32_t type = message ? At<std::uint32_t>(message, kMessageType) : kUpdate;
    if (type == kShow) TakeOver(menu);
    EndBuilding(menu);
    if (type == kUpdate && g_hurry && g_shown) return BuildAtOnce(menu, message);
    const std::uint32_t result = g_processMessage(menu, message);
    if (g_lent && type == kUpdate) {
        g_ownTree = At<std::uint32_t>(menu, Fields().turnedTo);
        MakeRoomOnCard(menu);
    }
    return result;
}

// ------------------------------------------------------------- the patches

template <class Fn>
Fn Engine(const char* what, std::uint64_t id) {
    return reinterpret_cast<Fn>(Resolve(what, id, nullptr));
}

// Points the one call from `fn` to `target` at `replacement`.
bool PatchCallIn(std::uintptr_t fn, std::size_t reach, void* target, void* replacement, const char* what) {
    const std::uintptr_t call = FindCallTo(fn, reach, reinterpret_cast<std::uintptr_t>(target));
    if (!call) Log("perks: no single call for %s", what);
    return call && PatchCall(call, replacement, what);
}

// The description's call, whoever answers it now; that one goes on answering for the skills that are not ours.
bool PatchDescription(std::uintptr_t card, const Reach& reach) {
    std::uintptr_t call = FindCallTo(card, reach.card, reinterpret_cast<std::uintptr_t>(g_describe));
    if (!call && reach.describe) call = card + reach.describe;
    const std::uintptr_t answers = call ? CallTargetAt(call) : 0;
    if (!answers) {
        Log("perks: no call for the card's description");
        return false;
    }
    g_describe = reinterpret_cast<DescribeFn>(answers);
    return PatchCall(call, reinterpret_cast<void*>(&Describe), "the card's description");
}

bool ResolveMenu() {
    g_skillProgress = Engine<SkillProgressFn>("PlayerSkills::GetProgress", ids::kSkillProgress);
    g_requirements = Engine<RequirementsFn>("BGSPerk requirements text", ids::kPerkRequirements);
    g_describe = Engine<DescribeFn>("ActorValue description", ids::kActorValueDescription);
    g_countLegendary = Engine<CountLegendaryFn>("PlayerSkills legendary count", ids::kCountLegendary);
    g_format = Engine<FormatFn>("BSString::Format", ids::kStringFormat);
    g_values = Engine<void**>("ActorValue table", ids::kActorValueTable);
    return g_skillProgress && g_requirements && g_describe && g_countLegendary && g_format && g_values;
}

bool PatchMenu() {
    const std::uintptr_t skills = Resolve("StatsMenu::InitSkills", ids::kPerksInitSkills, nullptr);
    const std::uintptr_t card = Resolve("StatsMenu description card", ids::kPerksDescriptionCard, nullptr);
    void** vtable = reinterpret_cast<void**>(VtableNamed(kStatsMenuClass));
    if (!skills || !card || !vtable) {
        Log("perks: the perks menu's class %s", vtable ? "found" : "NOT found");
        return false;
    }
    g_processMessage = reinterpret_cast<ProcessMessageFn>(vtable[kProcessMessageSlot]);
    g_initSkills = reinterpret_cast<InitSkillsFn>(skills);
    const auto progress = reinterpret_cast<void*>(g_skillProgress);
    const Reach& reach = IsVr() ? kReachVr : IsPreAe() ? kReachSe : kReach;
    return PatchCallIn(skills, reach.skills, progress, reinterpret_cast<void*>(&SkillProgress), "the ring's progress") &&
           PatchCallIn(card, reach.card, progress, reinterpret_cast<void*>(&SkillProgress), "the card's progress") &&
           PatchCallIn(card, reach.card, reinterpret_cast<void*>(g_requirements), reinterpret_cast<void*>(&Requirements),
                       "the card's requirements") &&
           PatchDescription(card, reach) &&
           PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_countLegendary), reinterpret_cast<void*>(&CountLegendary),
                         "legendary skills") > 0 &&
           PatchAllCalls(skills, reinterpret_cast<void*>(&InitSkills), "the ring's skills") > 0 &&
           PatchVtableSlot(vtable, kProcessMessageSlot, reinterpret_cast<void*>(&ProcessMessage), kStatsMenuEvents);
}

// The player's own answers for the borrowed values; patched once there is a player.
bool PatchPlayer() {
    if (g_getBase) return true;
    void* player = gamecalls::PlayerRef();
    if (!player) return false;
    void** owner = At<void**>(player, ActorField(kActorValueOwner));
    g_getValue = reinterpret_cast<GetValueFn>(owner[kGetValueSlot]);
    g_getBase = reinterpret_cast<GetValueFn>(owner[kGetBaseSlot]);
    g_setBase = reinterpret_cast<SetBaseFn>(owner[kSetBaseSlot]);
    return PatchVtableSlot(owner, kGetValueSlot, reinterpret_cast<void*>(&GetValue), "the player's actor values") &&
           PatchVtableSlot(owner, kGetBaseSlot, reinterpret_cast<void*>(&GetBase), "the player's base actor values") &&
           PatchVtableSlot(owner, kSetBaseSlot, reinterpret_cast<void*>(&SetBase), "setting the player's base values");
}

// The panels of the skills the menu does not have now.
void HideSparePanels(void* menu) {
    void* panels = At<void*>(menu, kSkillPanels);
    for (int i = static_cast<int>(g_lent->trees.size()); panels && i < kSkyrimSkills; ++i) {
        if (void* panel = FindNode(panels, "skillPanel" + std::to_string(i))) SetNodeHidden(panel, true);
    }
}

}  // namespace

bool InstallPerkMenu() {
    g_ready = ResolveMenu() && PatchMenu() && (IsVr() || InstallPerkRing());
    Log("perks: the perks menu %s", g_ready ? "can show More Perks" : "MISSING a piece; no More Perks");
    return g_ready;
}

bool PerkMenuReady() { return g_ready; }

bool LendPerkTrees(const std::string& name) {
    if (!g_ready || !PatchPlayer()) return false;
    const auto [found, isNew] = g_menus.try_emplace(name);
    Menu& menu = found->second;
    if (isNew && !ReadMenu(name, &menu)) menu.trees.clear();
    if (menu.trees.empty()) {
        Log("perks: %s%s.json not read", kMenuFiles, name.c_str());
        return false;
    }
    g_shown = false;
    g_next = &menu;
    UsePerkSky(menu.sky);
    return true;
}

void ReturnPerkTrees() {
    g_shown = false;
    g_next = nullptr;
    UsePerkSky("");
    if (!EngineMenuOpen(ids::kPerksMenu)) Lend(nullptr);
}

void ReplacePerksMenu() {
    g_hurry = true;
    PostMenuMessage(ids::kPerksMenu, kMessageForceHide);
    OpenMenuNamed(ids::kPerksMenu);
}

bool PerksMenuBuilt() {
    void* view = nullptr;
    void* menu = g_shown ? EngineMenuObject(ids::kPerksMenu, &view) : nullptr;
    if (!menu || At<std::uint32_t>(menu, Fields().buildStep) < kBuilt || g_hurry) return false;
    if (g_lent && IsVr()) HideSparePanels(menu);
    return true;
}

}  // namespace tesruntime::mw
