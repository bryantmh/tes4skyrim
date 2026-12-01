// Where Morrowind state reaches into Skyrim: a journal index becomes a quest
// stage, and AddItem / RemoveItem / GetItemCount act on real inventories.
//
// Every call is a Papyrus native invoked the way the VM invokes it, resolved
// by Address Library id. Installed into DialogueState's GameHooks, so the
// script opcodes stay free of engine types and the headless tests run without
// any of this.
// See: docs/commentary/morrowind_runtime.md#game-calls

#pragma once

#include <string>

namespace tesruntime::mw {

// Resolves the natives and fills GameHooks. A native that does not resolve
// leaves its hook null, which the opcodes treat as "log only".
void InstallGameCalls();

// The placed reference the player is talking to, so a command with no
// explicit target can act on the speaker. Null clears it.
void SetSpeakerRef(const char* actorId, void* ref);

// Forgets which owner each ownership-gated reference was given, so the first
// tick after a load sets each one again from its global.
// See: docs/commentary/morrowind_runtime.md#ownership-globals
namespace gamecalls {
void ResetOwnerGates();

// `actor`'s level in custom skill `key` (custom_skills.h): the player's own, an
// NPC's stat faction rank; false when it has none or the skill is not this game's.
bool ActorCustomSkill(void* actor, const std::string& key, float* out);
}  // namespace gamecalls

}  // namespace tesruntime::mw
