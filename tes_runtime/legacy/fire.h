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

// What a gun's sidecar entry says of its shot and its sights.
struct GunTraits {
    std::string drySound;      // its no-ammo sound descriptor's EditorID, "" = silent
    float sightFov = 0.0f;     // iron-sight FOV in degrees
    float sightUsage = 0.0f;   // how far an NPC must be from its target to aim, before the game setting
    float rangeMin = 0.0f;     // the distances an NPC fights at with it, 0 = the engine's own
    float rangeMax = 0.0f;
    float fireDelayMin = 0.0f; // seconds an NPC waits after a single shot, between these two
    float fireDelayMax = 0.0f;
    int clipSize = 0;
    int ammoUse = 1;           // rounds a shot spends
    bool automatic = false;
    bool thrown = false;       // a grenade, mine, knife or dart: it fires its one hidden round and spends itself
    bool hopper = false;       // it throws junk its script loads from a hopper
    bool flight = false;       // that round flies as a Havok body (a lobber, which Skyrim never moves)
    float fuse = 0.0f;         // a thrown round's fuse in seconds, 0 = none
    bool noReloadJam = false;
    std::string casing;        // the shell casing model it throws, "" = none
    bool aimsThird = true;     // its third-person iron-sight clips play while aiming
    bool aimsFirst = true;     // its first-person ones do
};

// After DataLoaded: the ammo forms a resolved gun may fire (empty = any) and
// the projectile it fires whatever the ammo names (null: the ammo's).
void RegisterGunAmmo(void* weapon, std::vector<void*> ammo, void* projectile, const GunTraits& traits);

// The ammo an actor has equipped, or null.
void* CurrentAmmo(void* actor);

// The traits of the gun `actor` holds; null without one.
const GunTraits* HeldGun(void* actor);

// The traits of a gun by its weapon form; null for any other form.
const GunTraits* TraitsOf(void* weapon);

// What the actor holds in one hand: a weapon, spell, shield or light, or null.
void* HeldForm(void* actor, bool left);

// Equips a form where its slot says, or takes it off, both silently.
void EquipForm(void* actor, void* form);
void UnequipForm(void* actor, void* form);

// Whether `actor` is the player.
bool IsPlayerActor(void* actor);

// Whether a form is a round some converted gun fires.
bool IsGunRound(void* form);

// The rounds the gun in one of the actor's hands takes (null: no gun there), and how many of one the actor carries.
const std::vector<void*>* HeldRounds(void* actor, bool left);
int CarriedRounds(void* actor, void* round);

// The player, or null before a game is loaded.
void* Player();

// Shows or culls every model attached under `node` (null: nothing).
void ShowChildren(void* node, bool show);

// The gun the player holds; null without one.
void* PlayerGun();

// The projectile of the gun the player holds; null without one, or when its ammo names it.
void* PlayerGunProjectile();

// The Sight FOV of the gun the player holds; 0 without a gun.
float PlayerGunSightFov();

}  // namespace tesruntime
