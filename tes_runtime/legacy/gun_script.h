// What a Fallout gun's own script needs of the engine: the OnFire block's event, and the script commands Skyrim
// has no native for (DetonatePlacedExplosives, PlaceAtReticle, SwapTexture), each sent as a mod event.
// See: docs/commentary/tes_runtime_guns.md#on-fire

#pragma once

struct SKSEMessagingInterface;

namespace tesruntime {

// Resolves the reticle's engine calls and listens for the commands.
void InstallGunScripts(SKSEMessagingInterface* messaging);

// Raises OnTES4Fire on the script of the gun in one hand of `actor`; nothing when it has none.
void RaiseOnFire(void* actor, bool left);

// Raises OnTES4Reload on the script of the gun in the right hand of `actor`: a gun with a hopper opens it.
void RaiseOnReload(void* actor);

}  // namespace tesruntime
