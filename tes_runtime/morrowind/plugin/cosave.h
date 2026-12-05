// The co-save: DialogueState, written into the SKSE co-save beside every
// Skyrim save and read back with it.
//
// It is the AUTHORITY for everything Morrowind holds that Skyrim cannot:
// journal indices, disposition, script variables, the player's factions. One
// versioned record holds the state's own text form; a record of a type or
// version this build does not know is skipped, never fatal.
// See: docs/commentary/morrowind_runtime.md#co-save

#pragma once

#include <cstdint>
#include <string>

#include "skse_abi.h"

namespace tesruntime::mw {

// Writes the state's record.
void SaveState(SKSESerializationInterface* intfc);

// Takes the state's record; false for a record of another type, or of a
// version this build does not know.
bool LoadStateRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                     const std::string& body);

// After a load's every record: a save that carried no state starts clean;
// either way the startup scripts start.
void FinishStateLoad(bool found);

// Clears every per-game state and starts the startup scripts again. SKSE's
// revert callback does NOT fire for a new game chosen from the main menu, so
// kMessage_NewGame calls this too.
void RevertState();

}  // namespace tesruntime::mw
