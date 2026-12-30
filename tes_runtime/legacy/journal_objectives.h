// Journal stage text: a clicked quest objective shows the journal text the
// quest had when that objective first appeared.
//
// The runtime watches the player's objective array and records each new
// objective against its quest's current (stage, log entry) pair. Each tick it
// also gives every open journal movie `_root.TESRT_Runtime`, whose
// `GetObjectiveLog(formID, instance, row)` returns the text -- built by the
// engine's own description function, alias names filled in -- and loads
// Interface/TESRuntime/journal.swf into it, the script that makes the
// objectives clickable (asset_convert/ui/journal_script.py). The setting
// [Journal] StageText switches it.
// See: docs/commentary/tes_runtime_journal.md#journal-stage-text

#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "../tes/journal_log.h"
#include "skse_abi.h"

namespace tesruntime {

// Resolves the engine functions. Needs the Address Library loaded. False
// (with the reason logged) when a required one is missing.
bool InstallJournal();

// After DataLoaded: starts the poll on the game's main thread.
void StartJournalTick();

// Every objective the player has been shown, finished ones included. Main thread.
std::vector<ShownObjective> ShownObjectives();

// The recorded objectives in the co-save: written, taken back from a record
// (false for a record of another type, or a version this build does not
// know), and forgotten. A revert also forgets which objectives have been
// seen, so the first poll after a load takes the loaded save's objectives as
// already known instead of new.
void JournalSave(SKSESerializationInterface* intfc);
bool JournalLoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                       const std::string& body);
void JournalRevert();

}  // namespace tesruntime
