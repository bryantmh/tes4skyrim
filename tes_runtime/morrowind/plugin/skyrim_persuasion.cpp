#include "skyrim_persuasion.h"

#include <windows.h>

#include <cstdint>
#include <string>

#include "activation.h"
#include "addresses.h"
#include "conversation_persuasion.h"
#include "dialogue_state.h"
#include "game_calls.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "persuasion.h"
#include "scope.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

using gamecalls::DispositionForm;
using gamecalls::FactionRank;
using gamecalls::Notify;
using gamecalls::RefByRuntimeId;
using gamecalls::SetFactionRank;

// What TES4Polyfill.Persuade sends from the speaker of the converted "Persuasion" topic.
constexpr const char* kPersuadeEvent = "TES4Persuade";

// The actor being persuaded: its sidecar id, that sidecar's layer, its reference by runtime FormID.
std::string g_id;
int g_layer = kEveryLayer;
std::uint32_t g_ref = 0;

// The disposition the conditions read is the actor's rank in the disposition faction.
void WriteRank() {
    void* ref = RefByRuntimeId(g_ref);
    void* faction = DispositionForm("disposition");
    if (ref && faction) SetFactionRank(ref, faction, State().Disposition(g_id));
}

// A chosen row: Morrowind's persuasion on the speaker, its title as Skyrim's notice, the moved rank.
void OnChosen(Persuasion type) {
    const LayerScope scope(g_layer);
    const PersuasionOutcome outcome = Persuade(type);
    if (!outcome.ok) return;
    Notify(GmstText(outcome.titleGmst.c_str(), outcome.topic.c_str()));
    WriteRank();
}

// The speaker's conversation begins from its rank, then the persuasions open over Skyrim's menu.
void Open(std::uint32_t refId) {
    void* ref = RefByRuntimeId(refId);
    void* base = ref ? At<void*>(ref, ids::kOffRefBase) : nullptr;
    std::string id;
    int layer = kEveryLayer;
    if (!base || !PersuadedSpeaker(FormIdOf(base), &id, &layer)) {
        Log("persuasion: %08X is no persuaded actor", refId);
        return;
    }
    const LayerScope scope(layer);
    if (id != g_id || refId != g_ref) {
        EndSkyrimPersuasion();
        g_id = id;
        g_layer = layer;
        g_ref = refId;
        State().SetDisposition(id, FactionRank(ref, DispositionForm("disposition")));
        State().BeginConversation(id);
    }
    SetSpeakerRef(id.c_str(), ref);
    OpenPersuasionModal(OnChosen);
}

class PersuadeSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender || _stricmp(event->eventName, kPersuadeEvent) != 0) {
            return 0;
        }
        const std::uint32_t refId = FormIdOf(event->sender);
        PostToMainThread([refId]() { Open(refId); });
        return 0;
    }
};

PersuadeSink g_sink;

}  // namespace

bool InstallSkyrimPersuasion(SKSEMessagingInterface* messaging) {
    return AddModEventSink(messaging, &g_sink, "persuasion");
}

void EndSkyrimPersuasion() {
    if (g_id.empty()) return;
    const LayerScope scope(g_layer);
    State().EndConversation();
    WriteRank();
    g_id.clear();
    g_ref = 0;
}

}  // namespace tesruntime::mw
