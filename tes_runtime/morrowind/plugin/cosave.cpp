#include "cosave.h"

#include <string>

#include "dialogue_state.h"
#include "game_calls.h"
#include "log.h"
#include "object_script.h"
#include "object_tick.h"

namespace tesruntime::mw {

namespace {

// 'MWST', and the version of the record's framing -- the state's own text
// carries its own format line inside.
constexpr UInt32 kRecordState = 'MWST';
constexpr UInt32 kRecordVersion = 1;

// Mark's cell or worldspace is saved as a runtime FormID, so it follows its
// plugin to wherever the load order put it now, or is forgotten with it.
void ResolveMark(SKSESerializationInterface* intfc) {
    DialogueState::MarkedPlace& mark = State().mark;
    UInt32 now = 0;
    if (!mark.place || intfc->ResolveFormId(mark.place, &now)) {
        mark.place = now;
        return;
    }
    Log("cosave: the marked place %08X is gone -- Recall has nowhere to go",
        mark.place);
    mark.place = 0;
}

}  // namespace

// A new game or a load about to happen: nothing from the last game survives.
//
// 🛑 The INSTANCES go too, not just the state. They hold per-life flags -- the
// latched `OnDeath`, whether the reference has been seen loaded -- and a
// binding to a FormID from the session being torn down. Keeping them meant a
// creature killed in one save could never raise `OnDeath` again in another,
// which softlocked any quest that turns on killing it.
// See: docs/commentary/morrowind_runtime.md#a-load-resets-the-instances
void RevertState() {
    State().Reset();
    ClearInstances();
    ResetTickState();
    gamecalls::ResetOwnerGates();
    State().StartStartupScripts();
    Log("cosave: state reverted");
}

void SaveState(SKSESerializationInterface* intfc) {
    const std::string text = State().Serialize();
    const bool ok = intfc->OpenRecord(kRecordState, kRecordVersion) &&
                    intfc->WriteRecordData(text.data(), static_cast<UInt32>(text.size()));
    Log("cosave: saved %zu byte(s) of state -- %s", text.size(), ok ? "ok" : "WRITE FAILED");
}

bool LoadStateRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                     const std::string& body) {
    if (type != kRecordState || version > kRecordVersion) return false;
    const std::size_t taken = State().Deserialize(body);
    ResolveMark(intfc);
    Log("cosave: loaded %zu byte(s), %zu record(s) of state", body.size(), taken);
    return true;
}

void FinishStateLoad(bool found) {
    if (!found) {
        State().Reset();
        Log("cosave: this save carries no Morrowind state -- starting clean");
    }
    State().StartStartupScripts();
}

}  // namespace tesruntime::mw
