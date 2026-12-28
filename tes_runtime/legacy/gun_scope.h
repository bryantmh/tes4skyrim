// The scope of a scoped FO3/FNV gun (WEAP Flags1 Has Scope, with a Scope
// Model): while the player's iron sights are fully up, an overlay menu shows
// the picture the importer drew from that model, and the first-person 3D is
// hidden, as New Vegas does. The host movie loads the picture the sidecar names.
// See: docs/commentary/tes_runtime_guns.md#scope-overlay

#pragma once

#include <string>

namespace tesruntime {

// After DataLoaded: the scope picture movie of a resolved gun, a path under Interface/.
void RegisterGunScope(void* weapon, const std::string& movie);

// Registers the overlay menu (after DataLoaded). True when no gun has a scope.
bool InstallGunScope();

// Whether `weapon` has a scope to look through.
bool HasGunScope(void* weapon);

// Shows `weapon`'s scope for `player`, or takes it down when `weapon` is null
// or has none. Main thread.
void GunScopeShow(void* player, void* weapon);

}  // namespace tesruntime
