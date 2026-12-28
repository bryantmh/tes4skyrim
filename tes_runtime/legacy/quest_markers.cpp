// The quest marker setting: each game that had no markers of its own ships a
// TES4QuestMarkers global (its `<plugin>.questmarkers.json` names it) that
// every marker on its objectives is gated on. This writes the setting into
// each of them: once the data is loaded, again after a save or a new game puts
// the globals back, and whenever the MCM changes it.
// See: docs/commentary/tes_runtime_quest_markers.md

#include <string>
#include <vector>

#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "part.h"
#include "settings.h"

namespace tesruntime {

namespace {

// TESGlobal's form type (SKSE GameForms.h kFormType_Global).
constexpr std::uint8_t kGlobalType = 0x09;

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

bool g_engine = false;

void Load(const PartStart& start) { g_engine = start.engine; }

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (!g_engine) return;
    if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) {
        ForEachSidecar("questmarkers.json", ReadSidecar);
        WatchSetting(kQuestMarkers, Show);
    } else if (msg->type == SKSEMessagingInterface::kMessage_PostLoadGame ||
               msg->type == SKSEMessagingInterface::kMessage_NewGame) {
        Show(SettingValue(kQuestMarkers));
    }
}

}  // namespace

const Part& QuestMarkersPart() {
    static const Part part = {"Quest markers", nullptr, Load, OnMessage};
    return part;
}

}  // namespace tesruntime
