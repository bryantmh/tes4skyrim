// FO3/FNV's Actor::DismemberLimb sever branch on Skyrim's scene graph: the actor's own limb (its bones
// and every skinned shape on them, clothing included) cloned as a loose physics piece where it was.
// See: docs/commentary/asset_convert_falloutnv.md#what-a-cut-leaves-behind

#pragma once

#include <string>

namespace tesruntime {

// Recomputes the world transforms under a scene node whose local transform
// was written; ResolveNodeUpdate first. Main thread.
bool ResolveNodeUpdate();
void UpdateNode(void* node);

// Copies a scene object, and hangs a child under a node or takes it off (which frees a copy nothing
// else holds); ResolveNodeClone first. Main thread.
bool ResolveNodeClone();
void* CloneNode(void* object);
void AttachNode(void* node, void* child);
void DetachNode(void* node, void* child);

// The scene of the NIF `path` (under the Data folder), loaded once and kept; null when it does not load. Copy it,
// never attach it; ResolveModelLoad first. Main thread.
bool ResolveModelLoad();
void* LoadedModel(const std::string& path);

// Resolves the engine calls the drop makes; false when one is missing (no limb is then dropped).
bool ResolveLimbDrop();

// The node a dropped limb hangs under, a child of the actor's 3D root (FNV names its own
// "DismemberedLimb<n>"; the engine's re-apply parses that name, so ours differs).
constexpr const char* kDroppedLimbNode = "DroppedLimb";

// Clones `limbNode` (a bone of `actor`'s 3D `root`, FO3 part `type`) and the actor's skinned shapes
// that bind to it, re-bound to the cloned bones and showing the limb's cap, leaves the piece in place under a kDroppedLimbNode node of `root` and
// starts it moving away from `bodyCenter` at fCombatDismemberedLimbVelocity. Call before the body's
// limb is cut. Main thread.
bool DropLimb(void* actor, void* root, void* limbNode, int type, const float* bodyCenter);

// Whether `node` is the node a dropped limb hangs under (walks of the body skip it).
bool IsDroppedLimb(void* node);

// The node borrowed gore caps hang under, a child of the actor's 3D root.
constexpr const char* kGoreCapsNode = "GoreCaps";

// For a body whose meshes carry no caps: clones the cap shapes (every partition 100 or over) of the
// cap body `model` (a path under meshes\, loaded once), binds them to the same-named bones under the
// actor's 3D `root` and parents them under a kGoreCapsNode node there, hidden until a cut reveals
// one; the number attached, 0 when `root` already has them. Main thread.
// See: docs/commentary/asset_convert_falloutnv.md#borrowed-gore-caps
int AttachGoreCaps(void* root, const std::string& model);

}  // namespace tesruntime
