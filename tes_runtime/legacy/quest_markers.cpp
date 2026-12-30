// The quest marker setting: each game that had no markers of its own ships a
// TES4QuestMarkers global (its `<plugin>.questmarkers.json` names it) that
// every marker on its objectives is gated on. This writes the setting into
// each of them: once the data is loaded, again after a save or a new game puts
// the globals back, and whenever the MCM changes it. After a load it also fills
// the marker aliases of journal quests that were running before they had any.
// See: docs/commentary/tes_runtime_quest_markers.md

#include <cstring>
#include <set>
#include <string>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "journal_objectives.h"
#include "json.h"
#include "log.h"
#include "main_thread.h"
#include "part.h"
#include "ref_handle.h"
#include "settings.h"

namespace tesruntime {

namespace {

// TESGlobal's form type (SKSE GameForms.h kFormType_Global).
constexpr std::uint8_t kGlobalType = 0x09;

// TESQuest's aliases (array, count), as Quest.GetAlias reads them on every build.
constexpr std::size_t kQuestAliases = 0x58;
constexpr std::size_t kQuestAliasCount = 0x68;
// BGSBaseAlias's name and fill type; a forced BGSRefAlias then keeps its record's reference as a handle.
constexpr std::size_t kAliasName = 0x8;
constexpr std::size_t kAliasFillType = 0x20;
constexpr std::size_t kAliasForcedRef = 0x28;
constexpr std::uint16_t kFillForced = 1;
// What the importer's marker_alias (quest_markers.py) opens every marker alias's name with.
constexpr char kMarkerPrefix[] = "Marker_";

using IsRunningFn = bool (*)(void* vm, std::uint32_t stack, void* quest);
using AliasRefFn = void* (*)(void* vm, std::uint32_t stack, void* alias);
using ForceRefToFn = void (*)(void* vm, std::uint32_t stack, void* alias, void* ref);
using RefreshTargetsFn = void (*)(void* player, void* ref);

IsRunningFn g_isRunning = nullptr;
AliasRefFn g_aliasReference = nullptr;
ForceRefToFn g_forceRefTo = nullptr;
RefreshTargetsFn g_refreshTargets = nullptr;

std::vector<void*> g_globals;

void ReadSidecar(const std::string& name, const Json& doc) {
    void* form = FormFromRef(doc["global"].asString());
    if (!form || At<std::uint8_t>(form, kFormType) != kGlobalType) {
        Log("quest markers: %s names no loaded global", name.c_str());
        return;
    }
    g_globals.push_back(form);
}

void Show(int value) {
    for (void* global : g_globals) At<float>(global, mw::ids::kOffGlobalValue) = value ? 1.0f : 0.0f;
    if (!g_globals.empty()) Log("quest markers: %s in %zu game(s)", value ? "on" : "off", g_globals.size());
}

bool IsMarkerAlias(void* alias) {
    const char* name = alias ? At<const char*>(alias, kAliasName) : nullptr;
    return name && std::strncmp(name, kMarkerPrefix, sizeof(kMarkerPrefix) - 1) == 0 &&
           At<std::uint16_t>(alias, kAliasFillType) == kFillForced;
}

// Gives a marker alias the reference its record names; whether it held another, or none. The compass looked for the
// target as the save loaded, and looks again only when told to.
bool FillMarker(void* alias) {
    void* ref = RefFromHandle(At<std::uint32_t>(alias, kAliasForcedRef));
    if (!ref) return false;
    const bool fill = g_aliasReference(g_api.vm, 0, alias) != ref;
    if (fill) {
        g_forceRefTo(g_api.vm, 0, alias, ref);
        g_refreshTargets(mw::gamecalls::PlayerRef(), ref);
    }
    ReleaseRef(ref);
    return fill;
}

// The engine fills aliases only as a quest starts, so one the save already had running holds none of the markers
// its plugin gained since. Every running quest the player has an objective of gets them. Main thread.
// See: docs/commentary/tes_runtime_quest_markers.md#running-quests
void FillRunningQuests() {
    std::set<void*> quests;
    for (const ShownObjective& shown : ShownObjectives()) quests.insert(const_cast<void*>(shown.quest));
    int filled = 0, changed = 0;
    for (void* quest : quests) {
        if (!g_isRunning(g_api.vm, 0, quest)) continue;
        void* const* aliases = At<void* const*>(quest, kQuestAliases);
        const std::uint32_t count = aliases ? At<std::uint32_t>(quest, kQuestAliasCount) : 0;
        int here = 0;
        for (std::uint32_t i = 0; i < count; ++i) {
            if (IsMarkerAlias(aliases[i]) && FillMarker(aliases[i])) ++here;
        }
        filled += here;
        changed += here > 0;
    }
    if (filled) Log("quest markers: filled %d marker(s) of %d quest(s) already running", filled, changed);
}

bool g_engine = false;

void Load(const PartStart& start) {
    g_engine = start.engine;
    g_isRunning = reinterpret_cast<IsRunningFn>(Resolve("Quest.IsRunning", mw::ids::kQuestIsRunning, nullptr));
    g_aliasReference = reinterpret_cast<AliasRefFn>(
        Resolve("ReferenceAlias.GetReference", mw::ids::kAliasGetReference, nullptr));
    g_forceRefTo = reinterpret_cast<ForceRefToFn>(
        Resolve("ReferenceAlias.ForceRefTo", mw::ids::kAliasForceRefTo, nullptr));
    g_refreshTargets = reinterpret_cast<RefreshTargetsFn>(
        Resolve("quest target refresh", mw::ids::kPlayerRefreshQuestTargets, nullptr));
}

bool CanFill() { return g_isRunning && g_aliasReference && g_forceRefTo && g_refreshTargets && mw::gamecalls::PlayerRef(); }

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (!g_engine) return;
    if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) {
        ForEachSidecar("questmarkers.json", ReadSidecar);
        WatchSetting(kQuestMarkers, Show);
    } else if (msg->type == SKSEMessagingInterface::kMessage_PostLoadGame ||
               msg->type == SKSEMessagingInterface::kMessage_NewGame) {
        Show(SettingValue(kQuestMarkers));
        const bool loaded = msg->type == SKSEMessagingInterface::kMessage_PostLoadGame;
        if (loaded && !g_globals.empty() && CanFill()) {
            mw::PostToMainThread(FillRunningQuests);
        }
    }
}

}  // namespace

const Part& QuestMarkersPart() {
    static const Part part = {"Quest markers", nullptr, Load, OnMessage};
    return part;
}

}  // namespace tesruntime
