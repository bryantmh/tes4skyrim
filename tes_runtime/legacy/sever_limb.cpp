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
using DisableFn = void (*)(void* object, bool disabled, bool recurse, bool force);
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
    VelocityFn addVelocity = nullptr;
    CollisionOfFn collisionOf = nullptr;
    RigidBodyFn rigidBody = nullptr;
    BodyResetFn bodyReset = nullptr;
    SetEnabledFn setEnabled = nullptr;
    SetupFn setup = nullptr;
    MotionFn motion = nullptr;
    RemoveFn remove = nullptr;
    DisableFn disable = nullptr;
    DemandFn demand = nullptr;
};

LimbEngine g_limb;
bool g_ready = false;

// Each borrowed cap body loaded so far, by sidecar path: its root, or null when it failed to load.
// The database entry is never released, so the root stays alive for the session.
std::unordered_map<std::string, void*> g_capModels;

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

void* SkinOf(void* object) {
    using AsGeometryFn = void* (*)(void*);
    if (!VCall<AsGeometryFn>(object, kVtAsGeometry)(object)) return nullptr;
    return At<void*>(object, IsVr() ? kSkinInstanceVr : kSkinInstance);
}

// BipedAnim::AttachToSkeleton for the piece: each bone of `geometry`'s skin goes to the
// same-named node of `limb`; a bone outside the limb goes to `fold`, a node of scale 0 at
// the limb's joint, so what the body keeps folds away on the piece.
void Rebind(void* geometry, void* limb, void* fold) {
    void* skin = SkinOf(geometry);
    void* data = skin ? At<void*>(skin, kSkinData) : nullptr;
    if (!data) return;
    void** bones = At<void**>(skin, kSkinBones);
    void** worlds = At<void**>(skin, kSkinBoneWorlds);
    const std::uint32_t count = At<std::uint32_t>(data, kSkinDataBoneCount);
    for (std::uint32_t i = 0; bones && worlds && i < count; ++i) {
        void* bone = bones[i] ? FindNode(limb, NameOf(bones[i])) : nullptr;
        if (!bone) bone = fold;
        bones[i] = bone;
        worlds[i] = &At<float>(bone, kWorldTransform);
    }
}

// Every skinned shape under `node` that binds to the limb FillBoneArray listed; dropped limbs skipped.
void CollectSkins(void* actor, void* node, void* limb, std::vector<void*>* shapes) {
    ForEachChild(node, [&](void* child) {
        if (SkinOf(child) && g_limb.skinnedToLimb(actor, child, limb)) shapes->push_back(child);
        else if (!IsDroppedLimb(child)) CollectSkins(actor, child, limb, shapes);
    });
}

// The actor's skinned shapes that bind to `limb` (Actor::HideDismemberedLimb walks the 3D root's
// children; Skyrim parents each worn model's shapes one node further down): each cloned, re-bound
// to the piece, showing the limb's cap, and parented under `container` as the engine parents its
// own (the replacement's parent): a skinned shape draws relative to its skin's root, the actor's.
int CloneSkins(void* actor, void* root, void* limb, int type, void* piece, void* fold, void* container) {
    g_limb.fillBones(actor, limb, false);
    std::vector<void*> shapes;
    CollectSkins(actor, root, limb, &shapes);
    for (void* shape : shapes) {
        void* copy = g_limb.clone(shape);
        if (!copy) continue;
        Rebind(copy, piece, fold);
        ShowLimbCap(copy, type);
        Attach(container, copy);
    }
    return static_cast<int>(shapes.size());
}

// Takes the body's own limb bodies out of the havok world, as Actor::DismemberLimb does
// before the piece takes their place.
void RemoveLimbBodies(void* limb) {
    if (!At<void*>(limb, kCollisionObject)) return;
    ForEachChild(limb, [](void* child) {
        g_limb.remove(child, true, true);
        g_limb.disable(child, true, true, true);
    });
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
    g_limb.addVelocity(piece, dir, false);
}

// ------------------------------------------------------------- borrowed caps ----

// The cap body `path` (under meshes\), loaded through the model database once.
void* CapModel(const std::string& path) {
    auto it = g_capModels.find(path);
    if (it != g_capModels.end()) return it->second;
    void* entry = nullptr;
    const bool loaded = g_limb.demand(path.c_str(), &entry, kDemandArgs) == 0 && entry;
    void* model = loaded ? At<void*>(entry, kModelEntryNode) : nullptr;
    g_capModels[path] = model;
    Log("sever: cap body %s %s", path.c_str(), model ? "loaded" : "did not load");
    return model;
}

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
    void* skin = SkinOf(shape);
    void* data = skin ? At<void*>(skin, kSkinData) : nullptr;
    void** bones = data ? At<void**>(skin, kSkinBones) : nullptr;
    const std::uint32_t count = bones ? At<std::uint32_t>(data, kSkinDataBoneCount) : 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        if (!bones[i] || !FindNode(root, NameOf(bones[i]))) return false;
    }
    return bones != nullptr;
}

template <class Fn>
bool Need(Fn* slot, const char* name, std::uint64_t id) {
    *slot = reinterpret_cast<Fn>(Resolve(name, id, nullptr));
    return *slot != nullptr;
}

}  // namespace

bool ResolveNodeUpdate() {
    return Need(&g_limb.update, "NiAVObject::Update", ids::kNiUpdate);
}

void UpdateNode(void* node) {
    std::uint32_t updateData[2] = {0, 0};  // NiUpdateData: time 0.0, flags 0
    g_limb.update(node, updateData);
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
        & Need(&e.addVelocity, "TESHavokUtilities::AddVelocity", ids::kHavokAddVelocity)
        & Need(&e.collisionOf, "collision object of", ids::kCollisionObjectOf)
        & Need(&e.rigidBody, "rigid body of", ids::kRigidBodyOf)
        & Need(&e.bodyReset, "rigid body reset", ids::kRigidBodyReset)
        & Need(&e.setEnabled, "collision enable", ids::kCollisionEnable)
        & Need(&e.setup, "limb havok setup", ids::kLimbHavokSetup)
        & Need(&e.motion, "NiAVObject::SetMotionType", ids::kNodeSetMotionType)
        & Need(&e.remove, "bhkWorld remove objects", ids::kHavokRemove)
        & Need(&e.disable, "bhkWorld set disabled", ids::kHavokDisable);
    if (!g_ready) Log("sever: a limb-drop address is unresolved; severed limbs vanish instead of dropping");
    if (!Need(&e.demand, "BSModelDB::Demand", ids::kModelDemand)) Log("sever: no model loader; capless bodies get no caps");
    return g_ready;
}

int AttachGoreCaps(void* root, const std::string& model) {
    if (!g_ready || !g_limb.demand || !root || model.empty() || FindNode(root, kGoreCapsNode)) return 0;
    void* source = CapModel(model);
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
        Rebind(copy, root, root);
        At<void*>(SkinOf(copy), kSkinRootParent) = root;
        Attach(container, copy);
        ++attached;
    }
    Attach(root, container);
    UpdateNode(container);
    Log("sever: borrowed %d of %zu cap shape(s) from %s", attached, shapes.size(), model.c_str());
    return attached;
}

bool DropLimb(void* actor, void* root, void* limbNode, int type, const float* bodyCenter) {
    if (!g_ready || !actor || !root || !limbNode) return false;
    void* container = NewNode();
    void* piece = container ? g_limb.clone(limbNode) : nullptr;
    void* fold = piece ? NewNode() : nullptr;
    if (!fold) return false;
    FixedString name(kDroppedLimbNode);
    g_limb.setName(container, &name.ptr);
    Attach(root, container);
    UpdateNode(container);
    SetLocal(piece, LocalUnder(WorldOf(container), WorldOf(limbNode)));
    At<float>(fold, kLocalScale) = 0.0f;
    Attach(piece, fold);
    if (void* weapon = FindNode(piece, "WEAPON")) SetNodeHidden(weapon, true);
    const int skins = CloneSkins(actor, root, limbNode, type, piece, fold, container);
    RemoveLimbBodies(limbNode);
    Attach(container, piece);
    UpdateNode(container);
    AddToWorld(actor, piece);
    Push(piece, bodyCenter);
    SetNodeHidden(limbNode, true);
    Log("sever: %s dropped as a piece with %d skinned shape(s)", NameOf(limbNode), skins);
    return true;
}

bool IsDroppedLimb(void* node) {
    return std::strcmp(NameOf(node), kDroppedLimbNode) == 0;
}

}  // namespace tesruntime
