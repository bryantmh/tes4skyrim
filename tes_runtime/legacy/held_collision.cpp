#include "held_collision.h"

#include <cstddef>
#include <cstdint>

#include "engine.h"

namespace tesruntime {

namespace {

// NiAVObject::collisionObject, bhkNiCollisionObject::body, bhkWorldObject's
// hkpWorldObject, and hkpRigidBody's collision filter info (collidable +0x20,
// broad-phase handle +0x24, filter +0x2c), read live off a held flamer.
constexpr std::size_t kNodeCollision = 0x40;
constexpr std::size_t kCollisionBody = 0x20;
constexpr std::size_t kWorldObjectHavok = 0x10;
constexpr std::size_t kHavokFilterInfo = 0x4c;
constexpr int kMaxDepth = 8;

using AsNodeFn = void* (*)(void*);

std::uint32_t* FilterInfo(void* object) {
    void* co = object ? At<void*>(object, kNodeCollision) : nullptr;
    void* body = co ? At<void*>(co, kCollisionBody) : nullptr;
    void* havok = body ? At<void*>(body, kWorldObjectHavok) : nullptr;
    return havok ? &At<std::uint32_t>(havok, kHavokFilterInfo) : nullptr;
}

// Calls `visit` on each child of `object` when it is a node.
template <class Visit>
void ForEachChild(void* object, Visit visit) {
    void* node = object ? VCall<AsNodeFn>(object, kVtAsNode)(object) : nullptr;
    void** children = node ? At<void**>(node, kNodeChildren) : nullptr;
    const std::uint16_t count = node ? At<std::uint16_t>(node, kNodeChildCount) : 0;
    for (std::uint16_t i = 0; children && i < count; ++i) {
        if (children[i]) visit(children[i]);
    }
}

void Stamp(void* object, std::uint32_t filter, int depth) {
    if (depth > kMaxDepth) return;
    if (std::uint32_t* own = FilterInfo(object)) *own = filter;
    ForEachChild(object, [&](void* child) { Stamp(child, filter, depth + 1); });
}

}  // namespace

void MatchHeldBodies(void* weaponBone) {
    ForEachChild(weaponBone, [](void* model) {
        const std::uint32_t* root = FilterInfo(model);
        if (!root) return;
        const std::uint32_t filter = *root;
        ForEachChild(model, [&](void* child) { Stamp(child, filter, 1); });
    });
}

}  // namespace tesruntime
