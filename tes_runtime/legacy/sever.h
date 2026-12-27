// FO3/FNV limb severing, for any actor a Fallout weapon kills.
//
// Skyrim's own gore path is keyed on its six body part types, so an FNV
// limb (13 types, partitions numbered 0-14 with 100+type / 200+type caps)
// cannot be dismembered by the engine. This module does it on the engine's
// own contract, every fact measured in SkyrimSE.exe (see
// docs/commentary/asset_convert_falloutnv.md#dismemberment):
//
//   * every melee and projectile hit is applied by one routine (id 38586,
//     Actor* + HitData*); a hit that takes health from above zero to zero
//     or below is fatal. The HitData's impact point sits at +0x00 (game
//     units, zero for melee), the hit direction at +0x0c, the aggressor
//     handle at +0x18, the weapon at +0x30 (checked to be a WEAP)
//   * only a weapon the sidecar lists dismembers, as its authored On Hit
//     says (FNV CombatFormulas::CheckDismemberOrExplode): 3 never, 2 takes
//     the part without a loose limb, 0 and 1 sever and drop the limb
//   * the target's body part data comes from id 37181, its FormID at +0x14
//   * an actor's 3D root is virtual slot 0x70; NiAVObject::GetObjectByName
//     is slot 0x2a; a node's world translation is at +0xa0, local scale +0x78
//   * the caps are partitions 100 + type and 200 + type of a BSDismemberSkinInstance: the engine's
//     partition-visibility routine (id 37641) walks NiNode children (+0x118, count +0x122), casts each
//     geometry's skin instance (+0x130) through the RTTI cast (id 15619, RTTI id 410521) and writes the
//     visibility BYTE of each 4-byte partition entry {u8 visible, u8, u16 bodyPart} at skin+0x90
//     (count +0x88, summary byte +0x98). The limb's own triangles come off in sever_mesh.h
//   * the engine re-applies its own dismemberment when an actor's 3D loads
//     (id 37644, two callers); ours rides the same call
//   * the severed limb is a movable static the import minted from the part's
//     LimbReplacementModel, dropped with the PlaceAtMe / SetPosition /
//     ApplyHavokImpulse natives (ids 56203, 56234, 56147)
//
// The authored limb and weapon data is read from the <plugin>.bodyparts.json
// sidecars the converter writes; severed parts persist in the SKSE co-save.

#pragma once

#include <cstdint>
#include <string>

#include "skse_abi.h"

namespace tesruntime {

// Resolves every address, loads the sidecars and patches the hit and 3D-load
// call sites. False (with the reason logged) leaves the game untouched.
bool InstallSevering();

// After DataLoaded: resolves every sidecar record, limb and weapon to its form.
void ResolveSeverForms();

// Co-save hooks for the severed-part table (record 'SEVR'), in Part's shape.
void SeverSave(SKSESerializationInterface* intfc);
bool SeverLoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                     const std::string& body);
void SeverRevert();

// After a game load: re-applies severed parts to actors whose 3D is loaded.
void SeverReapplyAll();

// BGSBodyPart::ShowLimb on a dropped limb's copy of a shape: of its partitions numbered 100 and up
// (caps, adjoining torso sections) only the limb cap (100 + FO3 part type) drawn, and the shape
// shown when it holds that cap. Whether it does.
bool ShowLimbCap(void* shape, int type);

// Whether `shape` is a gore cap: dismember-skinned, every partition a cap (100 or 200 + FO3 part type).
bool IsCapShape(void* shape);

// Whether `shape` is hair or a hood of its own: every partition one of Skyrim's hair slots, worn or as a head part.
bool IsHair(void* shape);

// The index of `shape`'s partition that is the stump cap of part `type` (200 + type), or -1.
int CapPartition(void* shape, int type);

// The node named `name` under `root` (NiAVObject::GetObjectByName), or null.
void* FindNode(void* root, const std::string& name);

}  // namespace tesruntime
