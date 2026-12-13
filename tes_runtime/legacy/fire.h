// Gun fire: the shot is the DLL's, not the crossbow attack state machine's.
//
// A gun clip carries one `arrowRelease` trigger per round. Every trigger an
// actor's graph raises passes through Actor::ProcessEvent, whose vtable slot
// is replaced here; on arrowRelease from a gun holder the gun is fired through the
// engine's own TESObjectWEAP::Fire, the routine the vanilla arrow release
// ends in, minus the attack-state gate that capped the rate at one engine
// attack cycle per shot. The gun's ammo list gates it: the wrong round is
// swapped for one the actor carries; with none the click is answered by
// the gun's own no-ammo sound and no attack. The attack button itself is
// taken from the engine's action dispatcher and becomes the graph's own
// fire events. The reload and zoom keys (LegacyRuntime.ini, [Guns]
// ReloadKey / ZoomKey, virtual-key codes, default mouse button 4 and
// right mouse; settings.h) send a graph event / drive the iron sights (zoom.h).
// (docs/commentary/tes_runtime_guns.md)

#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace tesruntime {

// Installs the event-sink hook and the key poller. False when an address
// is unresolved.
bool InstallFire();

// After DataLoaded: the ammo forms a resolved gun may fire (empty = any),
// the projectile it fires whatever the ammo names (null: the ammo's), the EditorID of its no-ammo sound descriptor ('' = silent), its
// iron-sight FOV in degrees, its magazine size, whether it is automatic,
// whether it is thrown (a grenade, mine, knife or dart: it fires its one hidden
// round and spends itself), whether that round flies as a Havok body (a lobber,
// which Skyrim never moves) and a thrown round's fuse in seconds (0: none).
void RegisterGunAmmo(void* weapon, std::vector<void*> ammo, void* projectile, const std::string& drySound,
                     float sightFov, int clipSize, bool automatic, bool thrown, bool flight, float fuse);

// Shows or culls every model attached under `node` (null: nothing).
void ShowChildren(void* node, bool show);

// The gun the player holds; null without one.
void* PlayerGun();

// The Sight FOV of the gun the player holds; 0 without a gun.
float PlayerGunSightFov();

}  // namespace tesruntime
