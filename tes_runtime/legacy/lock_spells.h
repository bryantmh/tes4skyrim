// Open and Lock spells take hold of doors and containers. Skyrim's own check of
// whether an Open or Lock effect may land asks if the constants "door" and
// "container" are reference types, never the target's own type, so it refuses
// every target and no such spell can work.
// See: docs/commentary/tes5_import_magic.md#open-and-lock

#pragma once

namespace tesruntime {

// Puts a working check in the engine's per-archetype table. False, with
// nothing changed, when an address is unresolved or a row holds another check.
bool InstallLockSpells();

}  // namespace tesruntime
