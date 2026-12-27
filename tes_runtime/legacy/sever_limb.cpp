#include "sever_limb.h"

#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "log.h"
#include "sever.h"

namespace tesruntime {

namespace {

// ------------------------------------------------------------ engine layout ----

// NiAVObject transforms: local rotate/translate/scale at +0x48/+0x6c/+0x78, world at +0x7c/+0xa0/+0xac.
constexpr std::size_t kLocalRotate = 0x48;
constexpr std::size_t kLocalTranslate = 0x6c;
constexpr std::size_t kLocalScale = 0x78;
constexpr std::size_t kWorldRotate = 0x7c;
constexpr std::size_t kWorldTransform = kWorldRotate;
constexpr std::size_t kName = 0x10;               // NiObjectNET: BSFixedString, its text pointer first
constexpr std::size_t kCollisionObject = 0x40;    // NiAVObject
constexpr std::size_t kParentCell = 0x60;         // TESObjectREFR
// NiSkinInstance: skin data, bones array, and each bone's world transform pointer; the bone count in the data.
constexpr std::size_t kSkinData = 0x10;
constexpr std::size_t kSkinBones = 0x28;
constexpr std::size_t kSkinBoneWorlds = 0x30;
constexpr std::size_t kSkinDataBoneCount = 0x58;
constexpr std::size_t kSkinRootParent = 0x20;   // the node the skin's bones are found under
constexpr std::size_t kSkinInstance = 0x130;      // BSGeometry
constexpr std::size_t kSkinInstanceVr = 0x170;
constexpr std::size_t kNodeSize = 0x128;          // sizeof(NiNode)
constexpr std::size_t kNodeSizeVr = 0x150;
// BSFlattenedBoneTree, a NiNode: its bone count and entries follow the node; an entry holds the local and world
// transforms, the parent's index, the bone's node (null once folded in) and its name.
constexpr std::size_t kTreeEntries = 0x08;
constexpr std::size_t kTreeEntrySize = 0x80;
constexpr std::size_t kEntryWorld = 0x34;
constexpr std::size_t kEntryParent = 0x68;
constexpr std::size_t kEntryNode = 0x70;
constexpr std::size_t kEntryName = 0x78;
constexpr std::size_t kVtGetRtti = 2;
// NiNode::AttachChild(child, firstAvailable) and bhkWorld::AddObject(object, a, b, c, d), as id 37640 calls them
// (SE 0x5f25f0, VR 0x5fad30): VR's NiNode vtable has AttachChild one slot later.
constexpr std::size_t kVtAttachChild = 0x1a8 / 8;
constexpr std::size_t kVtAttachChildVr = 0x1b0 / 8;
// NiNode::DetachChild(child): slot 0x38 on SE 1.5.97 (0xc57d20), 1.6.1170 (0xd1d310) and 1.7.104 (0xee1d10),
// one later on VR (0xc9cf90).
constexpr std::size_t kVtDetachChild = 0x1c0 / 8;
constexpr std::size_t kVtDetachChildVr = 0x1c8 / 8;
constexpr std::size_t kVtWorldAdd = 0x1a8 / 8;

// BSModelDB::Demand's arguments as the actor's own model preloads pass them (1.6.1170 0x5cf90d, 0x5d171d),
// and where the database entry it returns holds the model's root.
constexpr std::uint32_t kDemandArgs[3] = {0, 3, 0x01010001};
constexpr std::size_t kModelEntryNode = 0x28;

// fCombatDismemberedLimbVelocity as FalloutNV.exe initializes it (0x1017b78; no FNV or FO3 ESM sets it),
// in game units per second: TESHavokUtilities::AddVelocity converts it to havok units (NI2HK).
constexpr float kLimbVelocity = 10.0f;

// ---------------------------------------------------------------- engine ----

using CloneFn = void* (*)(void* object);
using FillBonesFn = void (*)(void* actor, void* limb, bool recursing);
using SkinnedToLimbFn = bool (*)(void* actor, void* geometry, void* limb);
using SingletonFn = void* (*)();
using AllocateFn = void* (*)(void* heap, std::size_t size, std::uint32_t align, bool aligned);
using NodeCtorFn = void* (*)(void* memory, std::uint16_t capacity);
using AttachChildFn = void (*)(void* node, void* child, bool firstAvailable);
using SetNameFn = void (*)(void* object, void* fixedString);
using UpdateFn = void (*)(void* object, void* updateData);
using CellWorldFn = void* (*)(void* cell);
using WorldAddFn = void (*)(void* world, void* object, bool a, bool b, bool c, bool d);
using VelocityFn = void (*)(void* object, const float* velocity, bool set);
using CollisionOfFn = void* (*)(void* object);
using RigidBodyFn = void* (*)(void* collision);
using BodyResetFn = void (*)(void* rigidBody);
using SetEnabledFn = void (*)(void* object, bool enabled);
using SetupFn = void (*)(void* object, std::uint32_t value, bool recurse);
using MotionFn = void (*)(void* object, std::uint32_t motion, bool a, bool b, bool c);
using RemoveFn = void (*)(void* object, bool recurse, bool force);
using DemandFn = std::uint32_t (*)(const char* path, void** entry, const std::uint32_t* args);

struct LimbEngine {
    CloneFn clone = nullptr;
    FillBonesFn fillBones = nullptr;
    SkinnedToLimbFn skinnedToLimb = nullptr;
    SingletonFn heap = nullptr;
    AllocateFn allocate = nullptr;
    NodeCtorFn nodeCtor = nullptr;
    SetNameFn setName = nullptr;
    UpdateFn update = nullptr;
    CellWorldFn cellWorld = nullptr;
    VelocityFn setVelocity = nullptr;
    CollisionOfFn collisionOf = nullptr;
    RigidBodyFn rigidBody = nullptr;
    BodyResetFn bodyReset = nullptr;
    SetEnabledFn setEnabled = nullptr;
    SetupFn setup = nullptr;
    MotionFn motion = nullptr;
    RemoveFn remove = nullptr;
    DemandFn demand = nullptr;
};

LimbEngine g_limb;
bool g_ready = false;

// Each borrowed cap body loaded so far, by sidecar path: its root, or null when it failed to load.
// The database entry is never released, so the root stays alive for the session.
std::unordered_map<std::string, void*> g_models;

// --------------------------------------------------------------- 3D math ----

// A NiTransform: p' = scale * rotate * p + translate, rotate row-major.
struct Transform {
    float rotate[3][3];
    float translate[3];
    float scale;
};

Transform WorldOf(void* object) {
    Transform t;
    std::memcpy(&t, &At<float>(object, kWorldTransform), sizeof(t));
    return t;
}

// `parent`^-1 * `world`: the local transform that puts a child of `parent` at `world`.
Transform LocalUnder(const Transform& parent, const Transform& world) {
    Transform local;
    const float inv = parent.scale != 0.0f ? 1.0f / parent.scale : 0.0f;
    float d[3];
    for (int i = 0; i < 3; ++i) d[i] = world.translate[i] - parent.translate[i];
    for (int i = 0; i < 3; ++i) {
        local.translate[i] = 0.0f;
        for (int k = 0; k < 3; ++k) local.translate[i] += parent.rotate[k][i] * d[k] * inv;
        for (int j = 0; j < 3; ++j) {
            local.rotate[i][j] = 0.0f;
            for (int k = 0; k < 3; ++k) local.rotate[i][j] += parent.rotate[k][i] * world.rotate[k][j];
        }
    }
    local.scale = world.scale * inv;
    return local;
}

void SetLocal(void* object, const Transform& t) {
    std::memcpy(&At<float>(object, kLocalRotate), t.rotate, sizeof(t.rotate));
    std::memcpy(&At<float>(object, kLocalTranslate), t.translate, sizeof(t.translate));
    At<float>(object, kLocalScale) = t.scale;
}

// ----------------------------------------------------------- scene graph ----

// A new, empty NiNode from the engine's heap (NiNode::Create), or null.
void* NewNode() {
    void* memory = g_limb.allocate(g_limb.heap(), IsVr() ? kNodeSizeVr : kNodeSize, 0, false);
    return memory ? g_limb.nodeCtor(memory, 0) : nullptr;
}

void Attach(void* node, void* child) {
    VCall<AttachChildFn>(node, IsVr() ? kVtAttachChildVr : kVtAttachChild)(node, child, true);
}

const char* NameOf(void* object) {
    const char* name = At<const char*>(object, kName);
    return name ? name : "";
}

// The skeleton's flattened bone tree at or under `node`, or null.
void* FlattenedTree(void* node, int depth = 3) {
    if (IsKind(node, "BSFlattenedBoneTree")) return node;
    void* found = nullptr;
    if (depth > 0) ForEachChild(node, [&](void* child) { if (!found) found = FlattenedTree(child, depth - 1); });
    return found;
}

// BipedAnim::AttachToSkeleton for the piece: each of `bones`, the bones of the shape `geometry` was cloned from (a clone
// loses the folded ones), goes to the same-named node of `limb`; a bone the limb does not have gets a node of its name
// where it is now, under its nearest bone the limb has.
void Rebind(void* geometry, const std::vector<SkinBone>& bones, void* limb, const Transform& limbWorld) {
    void* skin = SkinOf(geometry);
    for (std::size_t i = 0; i < bones.size(); ++i) {
        const SkinBone& from = bones[i];
        if (!from.world) continue;
        void* bone = FindNode(limb, from.name);
        if (!bone && (bone = NewNode()) != nullptr) {
            void* parent = !from.node && from.nearest ? FindNode(limb, NameOf(from.nearest)) : nullptr;
            FixedString name(from.name);
            g_limb.setName(bone, &name.ptr);
            SetLocal(bone, LocalUnder(parent ? WorldOf(from.nearest) : limbWorld, *static_cast<const Transform*>(from.world)));
            Attach(parent ? parent : limb, bone);
        }
        if (!bone) continue;
        At<void**>(skin, kSkinBones)[i] = bone;
        At<void**>(skin, kSkinBoneWorlds)[i] = &At<float>(bone, kWorldTransform);
    }
}

// Every skinned shape under `node` that binds to the limb FillBoneArray listed; dropped limbs skipped.
void CollectSkins(void* actor, void* node, void* limb, std::vector<void*>* shapes) {
    ForEachChild(node, [&](void* child) {
        if (SkinOf(child) && g_limb.skinnedToLimb(actor, child, limb)) shapes->push_back(child);
        else if (!IsDroppedLimb(child)) CollectSkins(actor, child, limb, shapes);
    });
}

// The actor's skinned shapes that bind to the limb (Actor::HideDismemberedLimb walks the 3D root's
// children; Skyrim parents each worn model's shapes one node further down): each cloned, cut to the limb's
// triangles or its cap, re-bound to the piece, and parented under `container` as the engine parents its
// own (the replacement's parent): a skinned shape draws relative to its skin's root, the actor's.
int CloneSkins(void* actor, void* root, const LimbCut& limb, const std::vector<LimbCut>& gone, void* piece, void* container) {
    g_limb.fillBones(actor, limb.node, false);
    std::vector<void*> shapes;
    CollectSkins(actor, root, limb.node, &shapes);
    int kept = 0;
    for (void* shape : shapes) {
        void* copy = g_limb.clone(shape);
        if (!copy) continue;
        if (IsCapShape(copy) ? !ShowLimbCap(copy, limb.type) : !KeepLimb(root, shape, copy, limb, gone)) {
            HoldObject(copy);
            ReleaseObject(copy);
            continue;
        }
        Rebind(copy, BonesOf(SkinOf(shape)), piece, WorldOf(limb.node));
        Attach(container, copy);
        ++kept;
    }
    return kept;
}

// The piece's havok, the sequence the engine's own dismember (id 37640) runs on its cloned
// limb: collision enabled, its bodies set up, at rest, added to the cell's world.
void AddToWorld(void* actor, void* piece) {
    if (void* collision = g_limb.collisionOf(piece)) {
        if (void* body = g_limb.rigidBody(collision)) g_limb.bodyReset(body);
    }
    g_limb.setEnabled(piece, true);
    constexpr std::uint32_t kSetupValue = 0x20;   // as id 37640 passes it
    constexpr std::uint32_t kMotionDynamic = 1;
    g_limb.setup(piece, kSetupValue, true);
    g_limb.motion(piece, kMotionDynamic, true, true, true);
    const float rest[3] = {0.0f, 0.0f, 0.0f};
    g_limb.setVelocity(piece, rest, true);
    void* cell = At<void*>(actor, kParentCell);
    void* world = cell ? g_limb.cellWorld(cell) : nullptr;
    if (world) VCall<WorldAddFn>(world, kVtWorldAdd)(world, piece, true, false, false, true);
}

// Actor::DismemberLimb's push: away from the body's center at fCombatDismemberedLimbVelocity.
void Push(void* piece, const float* bodyCenter) {
    const float* at = &At<float>(piece, kWorldTranslate);
    float dir[3] = {at[0] - bodyCenter[0], at[1] - bodyCenter[1], at[2] - bodyCenter[2]};
    const float len = std::sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    if (len < 0.001f) return;
    for (float& d : dir) d = d / len * kLimbVelocity;
    g_limb.setVelocity(piece, dir, true);
}

// ------------------------------------------------------------- borrowed caps ----

void CollectCapShapes(void* node, std::vector<void*>* shapes) {
    ForEachChild(node, [&](void* child) {
        if (SkinOf(child)) {
            if (IsCapShape(child)) shapes->push_back(child);
        } else {
            CollectCapShapes(child, shapes);
        }
    });
}

// Whether every bone `shape`'s skin binds to has a same-named node under `root`.
bool BindsUnder(void* shape, void* root) {
    const std::vector<SkinBone> bones = BonesOf(SkinOf(shape));
    for (const SkinBone& bone : bones) {
        if (!bone.node || !FindNode(root, bone.name)) return false;
    }
    return !bones.empty();
}

template <class Fn>
bool Need(Fn* slot, const char* name, std::uint64_t id) {
    *slot = reinterpret_cast<Fn>(Resolve(name, id, nullptr));
    return *slot != nullptr;
}

}  // namespace

bool IsKind(void* object, const char* name) {
    struct Rtti { const char* name; };
    const Rtti* rtti = VCall<const Rtti* (*)(void*)>(object, kVtGetRtti)(object);
    return rtti && std::strcmp(rtti->name, name) == 0;
}

void* SkinOf(void* object) {
    using AsGeometryFn = void* (*)(void*);
    if (!VCall<AsGeometryFn>(object, kVtAsGeometry)(object)) return nullptr;
    return At<void*>(object, IsVr() ? kSkinInstanceVr : kSkinInstance);
}

std::vector<SkinBone> BonesOf(void* skin) {
    std::vector<SkinBone> out;
    void* data = skin ? At<void*>(skin, kSkinData) : nullptr;
    void** nodes = data ? At<void**>(skin, kSkinBones) : nullptr;
    void** worlds = data ? At<void**>(skin, kSkinBoneWorlds) : nullptr;
    if (!nodes || !worlds) return out;
    out.resize(At<std::uint32_t>(data, kSkinDataBoneCount));
    void* root = At<void*>(skin, kSkinRootParent);
    void* tree = root ? FlattenedTree(root) : nullptr;
    const std::size_t at = IsVr() ? kNodeSizeVr : kNodeSize;
    char* entries = tree ? At<char*>(tree, at + kTreeEntries) : nullptr;
    char* end = entries ? entries + At<std::uint32_t>(tree, at) * kTreeEntrySize : nullptr;
    for (std::size_t i = 0; i < out.size(); ++i) {
        SkinBone& bone = out[i];
        bone.world = worlds[i];
        if (nodes[i]) {
            bone.node = bone.nearest = nodes[i];
            bone.name = NameOf(nodes[i]);
            continue;
        }
        char* entry = static_cast<char*>(worlds[i]) - kEntryWorld;
        if (!entries || !worlds[i] || entry < entries || entry >= end) continue;
        if (const char* name = At<const char*>(entry, kEntryName)) bone.name = name;
        for (std::int16_t up; !bone.nearest; entry = entries + up * kTreeEntrySize) {
            bone.nearest = At<void*>(entry, kEntryNode);
            up = At<std::int16_t>(entry, kEntryParent);
            if (up < 0) break;
        }
    }
    return out;
}

// The bodies are not also disabled, as DismemberLimb does it: a load puts every joint of the ragdoll back, and one to
// a body kept out of the world is a crash. See docs/commentary/asset_convert_falloutnv.md#a-cut-body-loads-again
void RemoveLimbBodies(void* limb) {
    if (!At<void*>(limb, kCollisionObject)) return;
    ForEachChild(limb, [](void* child) { g_limb.remove(child, true, true); });
}

bool ResolveNodeUpdate() {
    return Need(&g_limb.update, "NiAVObject::Update", ids::kNiUpdate);
}

void UpdateNode(void* node) {
    std::uint32_t updateData[2] = {0, 0};  // NiUpdateData: time 0.0, flags 0
    g_limb.update(node, updateData);
}

bool ResolveModelLoad() { return Need(&g_limb.demand, "BSModelDB::Demand", ids::kModelDemand); }

void* LoadedModel(const std::string& path) {
    auto it = g_models.find(path);
    if (it != g_models.end()) return it->second;
    void* entry = nullptr;
    const bool loaded = g_limb.demand && g_limb.demand(path.c_str(), &entry, kDemandArgs) == 0 && entry;
    void* model = loaded ? At<void*>(entry, kModelEntryNode) : nullptr;
    g_models[path] = model;
    Log("model: %s %s", path.c_str(), model ? "loaded" : "did not load");
    return model;
}

bool ResolveNodeClone() { return Need(&g_limb.clone, "NiObject::Clone", ids::kNiObjectClone); }
void* CloneNode(void* object) { return g_limb.clone(object); }
void AttachNode(void* node, void* child) { Attach(node, child); }

void DetachNode(void* node, void* child) {
    VCall<void (*)(void*, void*)>(node, IsVr() ? kVtDetachChildVr : kVtDetachChild)(node, child);
}

bool ResolveLimbDrop() {
    LimbEngine& e = g_limb;
    g_ready = ResolveNodeClone()
        & Need(&e.fillBones, "Actor::FillBoneArray", ids::kFillLimbBones)
        & Need(&e.skinnedToLimb, "Actor::IsSkinnedToLimb", ids::kSkinnedToLimb)
        & Need(&e.heap, "MemoryManager::GetSingleton", ids::kMemoryManager)
        & Need(&e.allocate, "MemoryManager::Allocate", ids::kMemoryAllocate)
        & Need(&e.nodeCtor, "NiNode::NiNode", ids::kNiNodeCtor)
        & Need(&e.setName, "NiObjectNET::SetName", ids::kNiSetName)
        & ResolveNodeUpdate()
        & Need(&e.cellWorld, "TESObjectCELL::GetbhkWorld", ids::kCellHavokWorld)
        & Need(&e.setVelocity, "NiAVObject::SetLinearVelocity", ids::kNodeSetLinearVelocity)
        & Need(&e.collisionOf, "collision object of", ids::kCollisionObjectOf)
        & Need(&e.rigidBody, "rigid body of", ids::kRigidBodyOf)
        & Need(&e.bodyReset, "rigid body reset", ids::kRigidBodyReset)
        & Need(&e.setEnabled, "collision enable", ids::kCollisionEnable)
        & Need(&e.setup, "limb havok setup", ids::kLimbHavokSetup)
        & Need(&e.motion, "NiAVObject::SetMotionType", ids::kNodeSetMotionType)
        & Need(&e.remove, "bhkWorld remove objects", ids::kHavokRemove);
    if (!g_ready) Log("sever: a limb-drop address is unresolved; severed limbs vanish instead of dropping");
    if (!ResolveModelLoad()) Log("sever: no model loader; capless bodies get no caps");
    return g_ready;
}

int AttachGoreCaps(void* root, const std::string& model) {
    if (!g_ready || !g_limb.demand || !root || model.empty() || FindNode(root, kGoreCapsNode)) return 0;
    void* source = LoadedModel(model);
    std::vector<void*> shapes;
    if (source) CollectCapShapes(source, &shapes);
    void* container = shapes.empty() ? nullptr : NewNode();
    if (!container) return 0;
    FixedString name(kGoreCapsNode);
    g_limb.setName(container, &name.ptr);
    int attached = 0;
    for (void* shape : shapes) {
        void* copy = BindsUnder(shape, root) ? g_limb.clone(shape) : nullptr;
        if (!copy) continue;
        Rebind(copy, BonesOf(SkinOf(shape)), root, WorldOf(root));
        At<void*>(SkinOf(copy), kSkinRootParent) = root;
        Attach(container, copy);
        ++attached;
    }
    Attach(root, container);
    UpdateNode(container);
    Log("sever: borrowed %d of %zu cap shape(s) from %s", attached, shapes.size(), model.c_str());
    return attached;
}

void* DropLimb(void* actor, void* root, const LimbCut& limb, const std::vector<LimbCut>& gone, const float* bodyCenter) {
    if (!g_ready || !actor || !root || !limb.node) return nullptr;
    void* container = NewNode();
    void* piece = container ? g_limb.clone(limb.node) : nullptr;
    if (!piece) return nullptr;
    FixedString name(kDroppedLimbNode);
    g_limb.setName(container, &name.ptr);
    Attach(root, container);
    UpdateNode(container);
    SetLocal(piece, LocalUnder(WorldOf(container), WorldOf(limb.node)));
    if (void* weapon = FindNode(piece, "WEAPON")) SetNodeHidden(weapon, true);
    const int skins = CloneSkins(actor, root, limb, gone, piece, container);
    RemoveLimbBodies(limb.node);
    Attach(container, piece);
    UpdateNode(container);
    AddToWorld(actor, piece);
    Push(piece, bodyCenter);
    Log("sever: %s dropped as a piece with %d skinned shape(s)", NameOf(limb.node), skins);
    return piece;
}

bool IsDroppedLimb(void* node) {
    return std::strcmp(NameOf(node), kDroppedLimbNode) == 0;
}

}  // namespace tesruntime
