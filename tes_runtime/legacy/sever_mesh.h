// Takes a limb's triangles off a skinned shape, as FO3/FNV hide a limb's body sections: the bones stay as they are
// and one actor's shape gets a skin partition of its own that no longer draws the limb.
//
// Which triangles are the limb's, best source first:
//   * the FO3 section each triangle was authored in, which the converter writes on every Fallout shape (kSectionsName);
//   * the plane of the stump cap's open rim, in the space of the bone the cap hangs on: every other game's mesh, whose
//     triangles across the plane are drawn in to it, so the cut is a straight edge that the cap fills;
//   * the weights, for a shape that shares no bone with the cap or whose points the CPU does not keep.
// See: docs/commentary/asset_convert_falloutnv.md#cutting-the-mesh

#pragma once

#include <vector>

namespace tesruntime {

// The extra data the converter puts on a Fallout shape: a run of (FO3 section << 16 | triangles) per 32-bit integer,
// in the order the skin partitions list them.
constexpr const char* kSectionsName = "TESSections";

// A limb that is off: its FO3 part type, the types of the parts beyond it, and its bone.
struct LimbCut {
    int type = 0;
    std::vector<int> beyond;
    void* node = nullptr;
};

// Whether `node` is `top` or below it.
bool IsUnder(void* node, void* top);

// Whether `shape` is a part of the head (face, hair, beard, brows, eyes), not something worn.
bool IsHeadPart(void* shape);

// Where part `type`'s stump cap sits on the body now and which way the limb left it, in the world; false without a cap.
bool WoundOf(void* root, int type, float* position, float* outward);

// Every skinned shape under `root` but the gore caps and dropped limbs without the triangles of `cuts`; the shapes
// changed, 0 when all already were. Main thread.
int CutBody(void* root, const std::vector<LimbCut>& cuts);

// Stretches the borrowed gore caps under `caps` to the outline of the body under `root`, as FO3's own caps hug theirs;
// the caps fitted. A dropped limb's cap is a clone, so fit before the limb drops. Main thread.
int FitCaps(void* root, void* caps);

// `copy`, a clone of the body's `shape` not yet bound to the piece's bones, with only the triangles of `limb` that no
// cut of `gone` took before; false when none are left. Main thread.
bool KeepLimb(void* root, void* shape, void* copy, const LimbCut& limb, const std::vector<LimbCut>& gone);

}  // namespace tesruntime
