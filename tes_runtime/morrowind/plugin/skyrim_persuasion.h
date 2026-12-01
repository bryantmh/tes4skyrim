// Morrowind's persuasion for a converted game's actor that keeps Skyrim's own
// dialogue: the converted "Persuasion" topic sends TES4Persuade from the
// speaker, and the list modal opens over Skyrim's Dialogue Menu.
// See: docs/commentary/morrowind_runtime.md#persuasion-in-skyrims-dialogue

#pragma once

struct SKSEMessagingInterface;

namespace tesruntime::mw {

// Listens for TES4Persuade. False when the event source could not be reached.
bool InstallSkyrimPersuasion(SKSEMessagingInterface* messaging);

// Skyrim's conversation is over: the persuasion's lasting part becomes the
// speaker's disposition, as Morrowind's goodbye folds it in.
void EndSkyrimPersuasion();

}  // namespace tesruntime::mw
