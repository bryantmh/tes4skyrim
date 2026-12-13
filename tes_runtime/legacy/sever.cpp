#include "sever.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "paths.h"
#include "peers.h"
#include "ref_handle.h"
#include "settings.h"
#include "sever_effects.h"
#include "sever_limb.h"

namespace tesruntime {

namespace {

// --------------------------------------------------------- engine layout ----

constexpr std::size_t kHitPosition  = 0x00;   // NiPoint3, game units
constexpr std::size_t kHitAggressor = 0x18;   // handle
constexpr std::size_t kHitSource = 0x20;      // handle: the projectile or the explosion (HitData::InitializeExplosionData)
constexpr std::size_t kHitWeapon    = 0x30;   // TESObjectWEAP*
constexpr std::size_t kRefBaseObject = 0x40;  // TESObjectREFR: the placed base form
constexpr std::size_t kRefPosition = 0x54;    // TESObjectREFR: NiPoint3 position
constexpr std::uint8_t kFormTypeExplosion = 87;  // EXPL
constexpr std::uint8_t kFormTypeNpc = 0x2B;      // NPC_
constexpr std::size_t kNpcSexFlags = 0x38;       // TESNPC: bit 0 female (TESNPC::GetSex)
constexpr std::size_t kHitTotalDamage = 0x50;  // float: the health the hit takes off (measured: health drops by it)

// BSGeometry's skin instance; BSDismemberSkinInstance's partition count, array and visible summary, as the
// engine's own partition walk (id 37641) and its setter read them. VR's NiAVObject is larger and its skin
// instance smaller.
struct SkinLayout {
    std::size_t skin, count, partitions, summary;
};
constexpr SkinLayout kSkin{0x130, 0x88, 0x90, 0x98};
constexpr SkinLayout kSkinVr{0x170, 0x68, 0x70, 0x78};

// NiAVObject::local (NiTransform at +0x48) scale, +0x30 into it.
constexpr std::size_t kLocalScale = 0x78;

// FO3 partition numbering (wbBodyLocationEnum): sections 0-14, limb caps
// 100+type, torso caps 200+type, adjoining torso sections 1000*type.
constexpr int kLimbCapBase   = 100;
constexpr int kTorsoCapBase  = 200;

// WEAP DNAM "On Hit" (FO3/FNV WEAPONHITBEHAVIOR). A weapon with none listed
// is not a Fallout weapon and never dismembers.
constexpr int kOnHitNormal = 0;
constexpr int kOnHitExplodeOnly = 2;
constexpr int kOnHitNoDismember = 3;

constexpr int kOnHitDismemberOnly = 1;

// iCombatDismemberPartChance / iCombatExplodePartChance as FalloutNV.exe
// initializes them; a sidecar carries the value its plugin's GMST sets.
constexpr int kDefaultDismemberChance = 25;
constexpr int kDefaultExplodeChance = 5;
// A limb's condition starts at 100 and the limb is crippled at 0 (FNV's
// limb condition actor values); its damage is what has been taken off.
constexpr float kLimbCondition = 100.0f;
constexpr int kTorso = 0;
constexpr int kWeaponPart = 14;
// Explosion::CheckLimbTarget keeps each struck actor's this many nearest parts.
constexpr int kBlastParts = 2;
// Actor::GetClosestBone's fallback: the closest bone within this many units of the hit.
constexpr float kMaxBoneDistance = 200.0f;
// ActorValueOwner: GetActorValue and GetBaseActorValue.
constexpr std::size_t kVtActorValue = 1;
constexpr std::size_t kVtBaseActorValue = 3;

constexpr std::uint32_t kSaveRecord = 'SEVR';
constexpr std::uint32_t kSaveVersion = 1;
constexpr std::uint32_t kSaveLimbRecord = 'SEVL';
constexpr std::uint32_t kSaveLimbVersion = 1;
constexpr int kSidecarVersion = 5;

using ApplyHitFn = void (*)(void* actor, void* hitData);
using ReapplyFn = void (*)(void* actor);
using BodyPartDataFn = void* (*)(void* actor);
using RttiCastFn = void* (*)(void* rtti, void* object);
using GetObjectByNameFn = void* (*)(void* self, void* fixedString);
using Get3DFn = void* (*)(void* self);
using AsNodeFn = void* (*)(void* self);
using ActorValueFn = float (*)(void* owner, int value);
using ActorQueryFn = bool (*)(void* vm, std::uint32_t stack, void* actor);
using ShouldQueueFn = bool (*)();

// A part's effect set as the sidecar names it ("File.esm:LLLLLL" refs, a debris key).
struct PendingEffects {
    std::string explosion, impact, debris;
    int debrisCount = 0;
    float debrisScale = 1.0f;
};

struct Part {
    std::string node, goreNode;
    int type = 0;
    int actorValue = -1;
    int healthPercent = 0;
    float damageMult = 1.0f;  // BPND's health damage multiplier for a ranged hit here
    int explodeChance = 0;
    bool severable = false;
    bool explodable = false;
    bool explodeAbsolute = false;
    std::uint32_t limbLocal = 0;
    void* limbForm = nullptr;
    float limbScale = 1.0f;
    PendingEffects pendingExplode, pendingSever;
    GoreEffects explode, sever;
};

struct PendingDebris {
    int percent = 0;
    bool collision = false;
    std::uint32_t local = 0;
    std::string file;
};

struct PendingRecord {
    std::uint32_t local = 0;
    std::string file, limbFile;
    bool isForm = false;      // a record in the load order (Skyrim's DefaultBodyPartData), not sidecar data
    std::vector<Part> parts;
};

// A Fallout weapon's authored hit data: On Hit, Limb Dmg Mult, and whether
// TESObjectWEAP::IsMeleeWeapon counts it melee (no body part multiplier then).
struct Weapon {
    int onHit = kOnHitNormal;
    float limbMult = 1.0f;
    bool melee = false;
};

struct PendingWeapon {
    std::uint32_t local = 0;
    std::string file;
    Weapon weapon;
};

// A generated creature body part record standing in for an authored one.
struct PendingAlias {
    std::uint32_t local = 0, ofLocal = 0;
    std::string file, ofFile;
};

struct LastHit {
    int onHit = kOnHitNormal;
    int part = -1;            // the hit part's type, -1 when the hit found none
    int blastParts[kBlastParts] = {-1, -1};  // an explosion's hit: the types of the parts it struck
};

// What one hit does to a body, worked out before it lands as HitData::SetTargetedLimb
// and HitData::DetermineOutcome do: the part, its limb damage, and the outcome
// rolled when the hit kills (or lands on a corpse).
struct HitPlan {
    const Part* part = nullptr;
    float limbDamage = 0.0f;
    bool dismember = false, explode = false;
    bool blast = false;                      // an explosion's hit: the parts below instead of `part`
    const Part* blastParts[kBlastParts] = {};
    float blastDamage[kBlastParts] = {};
};

struct Engine {
    ApplyHitFn   originalApplyHit = nullptr;
    ReapplyFn    originalReapply = nullptr;
    BodyPartDataFn bodyPartData = nullptr;
    RttiCastFn   rttiCast = nullptr;
    void*        dismemberRtti = nullptr;
    ActorQueryFn isDead = nullptr;
    ShouldQueueFn shouldQueue = nullptr;
};

Engine g_engine;
std::vector<PendingRecord> g_pending;
std::vector<PendingWeapon> g_pendingWeapons;
std::vector<PendingAlias> g_pendingAliases;
std::map<std::uint32_t, std::vector<Part>> g_parts;     // BPTD FormID -> parts
std::map<std::uint32_t, Weapon> g_weapons;               // WEAP FormID -> its hit data
std::map<std::uint32_t, std::set<int>> g_severed;       // actor FormID -> types
std::map<std::uint32_t, LastHit> g_lastHit;              // actor FormID -> last Fallout-weapon hit
std::map<std::uint32_t, std::map<int, float>> g_limbDamage;  // actor FormID -> condition AV -> damage, kept past death
std::map<std::string, std::vector<PendingDebris>> g_pendingDebris;  // "File:LLLLLL" -> models
std::map<std::string, std::vector<DebrisModel>> g_debris;
int g_dismemberChance = kDefaultDismemberChance;
int g_explodeChance = kDefaultExplodeChance;
// The sidecars' cap bodies, male then female: where a capless body borrows its gore caps.
std::string g_capBodies[2];
std::mutex g_mutex;
// [Dismemberment] Enabled (settings.h): off, no part comes off and none is put back on a 3D load.
std::atomic<bool> g_enabled{true};
// The actor a hit is being applied to on this thread, and a death that began inside it.
thread_local void* t_applying = nullptr;
thread_local bool t_diedInHit = false;

// ---------------------------------------------------------------- sidecar ----

PendingEffects ReadEffects(const Json& e) {
    PendingEffects fx;
    fx.explosion = e["explosion"].asString();
    fx.impact = e["impact"].asString();
    fx.debris = e["debris"].asString();
    fx.debrisCount = e["debris_count"].asInt();
    fx.debrisScale = static_cast<float>(e["debris_scale"].asNumber(1.0));
    return fx;
}

Part ReadPart(const Json& p) {
    Part part;
    part.node = p["node"].asString();
    part.goreNode = p["gore_bone"].asString();
    part.type = p["type"].asInt();
    part.actorValue = p["actor_value"].asInt();
    part.healthPercent = p["health_percent"].asInt();
    part.damageMult = static_cast<float>(p["damage_mult"].asNumber(1.0));
    part.explodeChance = p["explode_chance"].asInt();
    part.severable = p["severable"].asBool();
    part.explodable = p["explodable"].asBool();
    part.explodeAbsolute = p["explode_absolute"].asBool();
    part.limbLocal = p["limb_local"].asU32();
    part.limbScale = static_cast<float>(p["limb_scale"].asNumber(1.0));
    part.pendingExplode = ReadEffects(p["explode_effects"]);
    part.pendingSever = ReadEffects(p["sever_effects"]);
    return part;
}

void LoadSidecar(const std::string& name, const Json& doc) {
    if (doc["version"].asInt() != kSidecarVersion) {
        Log("sever: %s has version %d, want %d", name.c_str(), doc["version"].asInt(), kSidecarVersion);
        return;
    }
    for (const auto& kv : doc["bodyparts"].fields()) {
        PendingRecord rec;
        rec.local = kv.second["local"].asU32();
        rec.file = kv.second["file"].asString();
        rec.limbFile = doc["limb_file"].asString();
        rec.isForm = kv.second["is_form"].asBool();
        for (const auto& p : kv.second["parts"].items()) {
            Part part = ReadPart(p);
            if (part.type >= 0 && !part.node.empty()) rec.parts.push_back(part);
        }
        g_pending.push_back(std::move(rec));
    }
    const std::string limbFile = doc["limb_file"].asString();
    for (const auto& kv : doc["debris"].fields()) {
        std::vector<PendingDebris>& models = g_pendingDebris[kv.first];
        for (const auto& m : kv.second.items()) {
            models.push_back({m["percent"].asInt(), m["collision"].asBool(), m["local"].asU32(), limbFile});
        }
    }
    const Json& settings = doc["settings"];
    if (settings.has("dismember_chance")) g_dismemberChance = settings["dismember_chance"].asInt();
    if (settings.has("explode_chance")) g_explodeChance = settings["explode_chance"].asInt();
    for (const auto& w : doc["weapons"].items()) {
        const Weapon weapon{w["on_hit"].asInt(), static_cast<float>(w["limb_damage_mult"].asNumber(1.0)),
                            w["melee"].asBool()};
        g_pendingWeapons.push_back({w["local"].asU32(), w["file"].asString(), weapon});
    }
    const Json& capBodies = doc["cap_bodies"];
    for (int sex = 0; sex < 2; ++sex) {
        const char* key = sex ? "female" : "male";
        if (g_capBodies[sex].empty() && capBodies.has(key)) g_capBodies[sex] = capBodies[key].asString();
    }
    for (const auto& a : doc["aliases"].items()) {
        g_pendingAliases.push_back({a["local"].asU32(), a["of_local"].asU32(), a["file"].asString(),
                                    a["of_file"].asString()});
    }
    Log("sever: %s: %zu body part records, %zu weapons, %zu creature aliases", name.c_str(),
        doc["bodyparts"].size(), doc["weapons"].size(), doc["aliases"].size());
}

// ------------------------------------------------------------- 3D helpers ----

// The distance from `p` to the segment a-b.
float SegmentDistance(const float* p, const float* a, const float* b) {
    float ab[3], ap[3];
    for (int i = 0; i < 3; ++i) { ab[i] = b[i] - a[i]; ap[i] = p[i] - a[i]; }
    const float len2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2];
    float t = len2 > 0 ? (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / len2 : 0.0f;
    t = t < 0 ? 0 : (t > 1 ? 1 : t);
    float d2 = 0;
    for (int i = 0; i < 3; ++i) { const float d = ap[i] - t * ab[i]; d2 += d * d; }
    return std::sqrt(d2);
}

// A shape's BSDismemberSkinInstance partition entries {u8 visible, u8, u16 bodyPart}, as the
// engine's own partition walk (id 37641) reads them; none for any other shape.
struct Partitions {
    void* skin = nullptr;
    std::uint8_t* entries = nullptr;
    std::uint32_t count = 0;
};

Partitions PartitionsOf(void* shape) {
    Partitions p;
    if (!VCall<AsNodeFn>(shape, kVtAsGeometry)(shape)) return p;
    const SkinLayout& layout = IsVr() ? kSkinVr : kSkin;
    void* skin = At<void*>(shape, layout.skin);
    p.skin = skin ? g_engine.rttiCast(g_engine.dismemberRtti, skin) : nullptr;
    if (!p.skin) return p;
    p.count = At<std::uint32_t>(p.skin, layout.count);
    p.entries = At<std::uint8_t*>(p.skin, layout.partitions);
    return p;
}

int BodyPartAt(const Partitions& p, std::uint32_t i) {
    std::uint16_t part;
    std::memcpy(&part, p.entries + i * 4 + 2, sizeof(part));
    return part;
}

bool Holds(const Partitions& p, int bodyPart) {
    for (std::uint32_t i = 0; p.entries && i < p.count; ++i) {
        if (BodyPartAt(p, i) == bodyPart) return true;
    }
    return false;
}

// Sets each entry's visibility to `visible(bodyPart, was)` and the skin's visible summary.
template <class Visible>
void SetEntries(const Partitions& p, Visible visible) {
    std::uint8_t summary = 0;
    for (std::uint32_t i = 0; p.entries && i < p.count; ++i) {
        std::uint8_t& shown = p.entries[i * 4];
        shown = visible(BodyPartAt(p, i), shown != 0) ? 1 : 0;
        summary |= shown;
    }
    At<std::uint8_t>(p.skin, (IsVr() ? kSkinVr : kSkin).summary) = summary;
}

// Sets every partition numbered `bodyPart` under `node` (dropped limbs skipped); the number set.
// FO3 hides every cap until its limb comes off, and a converted cap shape carries the hidden bit
// instead, so the first cap shown on such a shape shows the shape with its other caps hidden.
int SetPartitionVisible(void* node, int bodyPart, bool visible) {
    if (!node) return 0;
    int changed = 0;
    if (VCall<AsNodeFn>(node, kVtAsNode)(node)) {
        ForEachChild(node, [&](void* child) {
            if (!IsDroppedLimb(child)) changed += SetPartitionVisible(child, bodyPart, visible);
        });
        return changed;
    }
    const Partitions p = PartitionsOf(node);
    if (!Holds(p, bodyPart)) return 0;
    const bool reveal = visible && NodeHidden(node);
    SetEntries(p, [&](int part, bool was) {
        if (part == bodyPart) return ++changed, visible;
        return was && !(reveal && part >= kLimbCapBase);
    });
    if (reveal) SetNodeHidden(node, false);
    return changed;
}

// Whether any shape under `node` (dropped limbs skipped) has a partition numbered `bodyPart`.
bool HasPartition(void* node, int bodyPart) {
    if (!node) return false;
    if (!VCall<AsNodeFn>(node, kVtAsNode)(node)) return Holds(PartitionsOf(node), bodyPart);
    bool found = false;
    ForEachChild(node, [&](void* child) { found = found || (!IsDroppedLimb(child) && HasPartition(child, bodyPart)); });
    return found;
}

// A body with no torso cap for FO3 part `type` borrows the cap body's caps (male or female by the
// actor's base), so a cut shows a stump on Skyrim's and Oblivion's bodies too.
void BorrowCaps(void* actor, void* root, int type) {
    if (HasPartition(root, kTorsoCapBase + type)) return;
    void* base = At<void*>(actor, kRefBaseObject);
    const bool female = base && At<std::uint8_t>(base, kFormType) == kFormTypeNpc &&
                        (At<std::uint8_t>(base, kNpcSexFlags) & 1) != 0;
    AttachGoreCaps(root, g_capBodies[female].empty() ? g_capBodies[0] : g_capBodies[female]);
}

// BGSBodyPart::HideLimb, then the body's own fallback: the part's section partitions hidden
// and its torso cap (200 + type) shown where the worn meshes carry them; with no section
// partitions (every converted mesh: they carry Skyrim's slots), the part's bone gets local
// scale 0, folding it and its children into the joint. "partitions" or "bone" for the log,
// null when neither applied.
const char* CutPart(void* root, const Part& part, int* caps) {
    *caps = SetPartitionVisible(root, kTorsoCapBase + part.type, true);
    if (SetPartitionVisible(root, part.type, false) > 0) return "partitions";
    void* node = FindNode(root, part.node);
    if (!node) return nullptr;
    At<float>(node, kLocalScale) = 0.0f;
    return "bone";
}

// ---------------------------------------------------------------- severing ----

const std::vector<Part>* PartsOf(void* actor) {
    void* bpd = g_engine.bodyPartData(actor);
    if (!bpd) return nullptr;
    auto it = g_parts.find(At<std::uint32_t>(bpd, kFormID));
    return it == g_parts.end() ? nullptr : &it->second;
}

// Actor::GetClosestBone then Actor::GetDamageLocation: the bone nearest the
// hit (each bone the segment to its child bones), within kMaxBoneDistance, and
// the part whose node is that bone or its nearest ancestor that is a part node.
class BonePick {
public:
    BonePick(const std::vector<Part>& parts, void* root, const float* pos) : pos_(pos) {
        for (const Part& p : parts) {
            if (void* node = FindNode(root, p.node)) partOf_[node] = &p;
        }
        Walk(root, nullptr);
    }
    const Part* part() const { return part_; }
    // Explosion::CheckLimbTarget: the `n` parts nearest the point (no distance limit), nearest first.
    std::vector<const Part*> Nearest(std::size_t n) const {
        std::vector<std::pair<float, const Part*>> order;
        for (const auto& kv : nearest_) order.push_back({kv.second, kv.first});
        std::sort(order.begin(), order.end());
        std::vector<const Part*> out;
        for (std::size_t i = 0; i < order.size() && i < n; ++i) out.push_back(order[i].second);
        return out;
    }

private:
    void Consider(float d, const Part* enclosing) {
        if (d < best_) { best_ = d; part_ = enclosing; }
        if (!enclosing || enclosing->type == kWeaponPart) return;
        auto it = nearest_.find(enclosing);
        if (it == nearest_.end() || d < it->second) nearest_[enclosing] = d;
    }
    void Walk(void* node, const Part* enclosing) {
        auto it = partOf_.find(node);
        if (it != partOf_.end()) enclosing = it->second;
        const float* a = &At<float>(node, kWorldTranslate);
        bool leaf = true;
        ForEachChild(node, [&](void* child) {
            if (!VCall<AsNodeFn>(child, kVtAsNode)(child) || IsDroppedLimb(child)) return;
            leaf = false;
            Consider(SegmentDistance(pos_, a, &At<float>(child, kWorldTranslate)), enclosing);
            Walk(child, enclosing);
        });
        if (leaf) Consider(SegmentDistance(pos_, a, a), enclosing);
    }
    const float* pos_;
    std::map<void*, const Part*> partOf_;
    float best_ = kMaxBoneDistance;
    const Part* part_ = nullptr;
    std::map<const Part*, float> nearest_;
};

const Part* PartOfType(const std::vector<Part>& parts, int type) {
    for (const Part& p : parts) {
        if (p.type == type) return &p;
    }
    return nullptr;
}

// Where a hit landed: its impact point, or for a melee hit (no impact point)
// the attacker's weapon node, falling back to the attacker's position.
bool HitOrigin(void* hitData, void* actor, float* pos) {
    const float* hp = &At<float>(hitData, kHitPosition);
    if (hp[0] != 0 || hp[1] != 0 || hp[2] != 0) {
        std::memcpy(pos, hp, 3 * sizeof(float));
        return true;
    }
    void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
    if (!attacker) return RefPosition(actor, pos);
    void* root = VCall<Get3DFn>(attacker, kVtGet3D)(attacker);
    void* weapon = root ? FindNode(root, "WEAPON") : nullptr;
    bool ok = weapon != nullptr;
    if (ok) std::memcpy(pos, &At<float>(weapon, kWorldTranslate), 3 * sizeof(float));
    else ok = RefPosition(attacker, pos);
    ReleaseRef(attacker);
    return ok;
}

// The world position of the explosion whose hit this is (its reference's position: an explosion
// has no 3D, and the engine's explosion damage reads the same field); false for any other hit.
bool BlastOrigin(void* hitData, float* pos) {
    void* source = RefFromHandle(At<std::uint32_t>(hitData, kHitSource));
    if (!source) return false;
    void* base = At<void*>(source, kRefBaseObject);
    const bool blast = base && At<std::uint8_t>(base, kFormType) == kFormTypeExplosion;
    if (blast) std::memcpy(pos, &At<float>(source, kRefPosition), 3 * sizeof(float));
    ReleaseRef(source);
    return blast;
}

// The hit's weapon as a sidecar lists it, or null for any other weapon (or none).
const Weapon* FalloutWeapon(void* hitData) {
    void* weapon = At<void*>(hitData, kHitWeapon);
    if (!weapon || At<std::uint8_t>(weapon, kFormType) != kFormTypeWeapon) return nullptr;
    auto it = g_weapons.find(At<std::uint32_t>(weapon, kFormID));
    return it == g_weapons.end() ? nullptr : &it->second;
}

float Health(void* actor, std::size_t slot) {
    void* owner = static_cast<char*>(actor) + ActorField(kActorValueOwner);
    return VCall<ActorValueFn>(owner, slot)(owner, kActorValueHealth);
}

// The mean of every part node's position: the middle of the body the parts span.
void BodyCenter(const std::vector<Part>& parts, void* root, float* out) {
    std::memcpy(out, &At<float>(root, kWorldTranslate), 3 * sizeof(float));
    float sum[3] = {};
    int n = 0;
    for (const Part& p : parts) {
        void* node = FindNode(root, p.node);
        if (!node) continue;
        const float* t = &At<float>(node, kWorldTranslate);
        for (int i = 0; i < 3; ++i) sum[i] += t[i];
        ++n;
    }
    for (int i = 0; n && i < 3; ++i) out[i] = sum[i] / n;
}

// Actor::DismemberLimb: a sever drops the actor's own limb where it was, then the body loses
// it; an explode leaves only the limb replacement model (Actor::ExplodeLimb) and the gore.
void Sever(void* actor, void* root, const Part& part, bool explode) {
    BorrowCaps(actor, root, part.type);
    void* limb = FindNode(root, part.node);
    float body[3];
    BodyCenter(*PartsOf(actor), root, body);
    const bool dropped = !explode && limb && DropLimb(actor, root, limb, part.type, body);
    int caps = 0;
    const char* how = CutPart(root, part, &caps);
    if (!how) return;
    g_severed[At<std::uint32_t>(actor, kFormID)].insert(part.type);
    GoreSite site;
    site.actor = actor;
    void* node = part.goreNode.empty() ? nullptr : FindNode(root, part.goreNode);
    if (!node) node = limb;
    if (node) std::memcpy(site.pos, &At<float>(node, kWorldTranslate), sizeof(site.pos));
    else RefPosition(actor, site.pos);
    std::memcpy(site.body, body, sizeof(body));
    site.limbForm = explode ? part.limbForm : nullptr;
    site.limbScale = part.limbScale;
    const std::string effects = SpawnGore(site, explode ? part.explode : part.sever);
    Log("sever: %08X %s (type %d) by %s, %d cap partition(s) shown, %s%s, %s", At<std::uint32_t>(actor, kFormID),
        part.node.c_str(), part.type, how, caps, explode ? "exploded" : "severed", dropped ? ", limb dropped in place" : "",
        effects.c_str());
}

// CombatFormulas::CheckDismemberOrExplode: one roll against the explode chance,
// then the dismember chance; the weapon's On Hit then overrides the outcome.
void RollOutcome(const Part& part, int onHit, bool* dismember, bool* explode) {
    const int base = part.explodable ? part.explodeChance : 0;
    const int roll = RandomBelow(100);
    const int explodeChance = part.explodeAbsolute ? base : static_cast<int>(g_explodeChance * (base * 0.01));
    *explode = roll < explodeChance;
    *dismember = !*explode && roll < g_dismemberChance;
    if (*explode || *dismember) {
        if (onHit == kOnHitDismemberOnly) { *dismember = true; *explode = false; }
        if (onHit == kOnHitExplodeOnly) { *dismember = false; *explode = true; }
        if (onHit == kOnHitNoDismember) { *dismember = false; *explode = false; }
    }
    Log("sever: roll %d, explode under %d, dismember under %d, on hit %d -> %s", roll, explodeChance,
        g_dismemberChance, onHit, *explode ? "explode" : *dismember ? "dismember" : "nothing");
}

// CombatFormulas::CalcTargetedLimbDamage: the hit's health damage as a share
// of the part's slice of base health (BPND health %), in condition points.
float LimbDamage(void* actor, const Part& part, float healthDamage) {
    const float base = Health(actor, kVtBaseActorValue);
    const float share = part.healthPercent * 0.01f;
    if (base <= 0) return healthDamage;
    return share > 0 ? healthDamage / (share * base) * kLimbCondition : 0.0f;
}

float Condition(std::uint32_t actor, int actorValue) {
    const auto a = g_limbDamage.find(actor);
    if (a == g_limbDamage.end()) return kLimbCondition;
    const auto v = a->second.find(actorValue);
    return kLimbCondition - (v == a->second.end() ? 0.0f : v->second);
}

bool AlwaysExplodes(const Part& part) {
    return part.explodable && part.explodeAbsolute && part.explodeChance >= 100;
}

// HitData::SetTargetedLimb and HitData::DetermineOutcome, before the hit lands:
// the struck part and its limb damage (times the weapon's Limb Dmg Mult), the
// part's multiplier on a ranged hit's health damage, and when the hit kills
// (a corpse's every hit does) the dismember-or-explode roll.
HitPlan PlanHit(void* actor, void* hitData, const Weapon* weapon) {
    HitPlan plan;
    const std::vector<Part>* parts = PartsOf(actor);
    void* root = VCall<Get3DFn>(actor, kVtGet3D)(actor);
    float pos[3];
    if (!parts || !root) return plan;
    float& damage = At<float>(hitData, kHitTotalDamage);
    if (BlastOrigin(hitData, pos)) {
        // Actor::HitMe's explosion branch: each listed part loses the blast's health damage as limb damage.
        plan.blast = true;
        const std::vector<const Part*> near = BonePick(*parts, root, pos).Nearest(kBlastParts);
        for (std::size_t i = 0; i < near.size(); ++i) {
            plan.blastParts[i] = near[i];
            plan.blastDamage[i] = LimbDamage(actor, *near[i], damage);
        }
        return plan;
    }
    if (!HitOrigin(hitData, actor, pos)) return plan;
    plan.part = BonePick(*parts, root, pos).part();
    if (!plan.part) return plan;
    float& health = At<float>(hitData, kHitTotalDamage);
    plan.limbDamage = LimbDamage(actor, *plan.part, health) * (weapon ? weapon->limbMult : 1.0f);
    if (weapon && !weapon->melee && plan.part->damageMult > 0) health *= plan.part->damageMult;
    if (!weapon || Health(actor, kVtActorValue) - health > 0) return plan;
    plan.explode = AlwaysExplodes(*plan.part);
    if (!plan.explode) RollOutcome(*plan.part, weapon->onHit, &plan.dismember, &plan.explode);
    return plan;
}

// Actor::Dismember: every part on `struck`'s condition actor value that is still on comes off,
// exploding where it is explodable.
void CutLimb(void* actor, void* root, const Part& struck, bool explode) {
    const std::set<int>& severed = g_severed[At<std::uint32_t>(actor, kFormID)];
    for (const Part& p : *PartsOf(actor)) {
        if (p.actorValue != struck.actorValue || severed.count(p.type) || !FindNode(root, p.node)) continue;
        if (explode && !p.explodable) explode = false;
        if (p.severable || p.explodable) Sever(actor, root, p, explode);
    }
}

// Actor::DismemberLimbs' explosion branch: each part the blast struck but the torso comes off
// when Actor::Dismember's roll comes up (no limb condition asked).
void DismemberBlast(void* actor, void* root, const HitPlan& plan, int onHit) {
    for (const Part* p : plan.blastParts) {
        if (!p || p->type == kTorso || p->actorValue < 0) continue;
        bool dismember = false, explode = AlwaysExplodes(*p);
        if (!explode) RollOutcome(*p, onHit, &dismember, &explode);
        Log("sever: %08X dead, blast struck %s (type %d)", At<std::uint32_t>(actor, kFormID), p->node.c_str(), p->type);
        if (dismember || explode) CutLimb(actor, root, *p, explode);
    }
}

// Actor::DismemberLimbs, without Bloody Mess, on a dead body: the struck part
// comes off when its limb is crippled (the torso only when it always explodes)
// and the hit's roll came up, with every other part on that limb's condition.
void Dismember(void* actor, const HitPlan& plan, int onHit) {
    const Part* struck = plan.part;
    void* root = VCall<Get3DFn>(actor, kVtGet3D)(actor);
    if (root && plan.blast) DismemberBlast(actor, root, plan, onHit);
    if (!struck || !root || struck->actorValue < 0) return;
    const std::uint32_t id = At<std::uint32_t>(actor, kFormID);
    const float condition = Condition(id, struck->actorValue);
    if ((struck->type == kTorso && !AlwaysExplodes(*struck)) || condition > 0) return;
    Log("sever: %08X dead, struck %s (type %d), limb condition %.0f", id, struck->node.c_str(), struck->type,
        condition);
    if (plan.explode || plan.dismember) CutLimb(actor, root, *struck, plan.explode);
}

// A death that began outside any hit (a killmove, or an explosion's, which the engine
// decides after the hit): the last Fallout-weapon hit's part, or the parts its blast
// struck, rolled as a killing blow.
void DecideDeath(void* actor) {
    auto it = g_lastHit.find(At<std::uint32_t>(actor, kFormID));
    const std::vector<Part>* parts = PartsOf(actor);
    if (it == g_lastHit.end() || !parts) return;
    HitPlan plan;
    for (int i = 0; i < kBlastParts; ++i) {
        plan.blastParts[i] = PartOfType(*parts, it->second.blastParts[i]);
        plan.blast = plan.blast || plan.blastParts[i];
    }
    plan.part = plan.blast ? nullptr : PartOfType(*parts, it->second.part);
    if (plan.part) {
        plan.explode = AlwaysExplodes(*plan.part);
        if (!plan.explode) RollOutcome(*plan.part, it->second.onHit, &plan.dismember, &plan.explode);
    }
    Dismember(actor, plan, it->second.onHit);
}

// The shared death sink's call as `actor` begins dying (a fatal blow, a
// killmove, anything). A death that begins inside a hit is decided by that hit.
void OnActorDying(void* actor) {
    if (!g_enabled) return;
    if (actor == t_applying) {
        t_diedInHit = true;
        return;
    }
    std::lock_guard<std::mutex> lk(g_mutex);
    DecideDeath(actor);
}

// Actor::HitMe's limb half: the struck limb loses its condition, dead or
// alive, and a hit that leaves the body dead (Actor::DamageHealthAndFatigue's
// IsDead) dismembers it.
void LandHit(void* actor, const HitPlan& plan, const Weapon* weapon) {
    const std::uint32_t id = At<std::uint32_t>(actor, kFormID);
    if (plan.part && plan.part->actorValue >= 0) g_limbDamage[id][plan.part->actorValue] += plan.limbDamage;
    for (int i = 0; i < kBlastParts; ++i) {
        const Part* p = plan.blastParts[i];
        if (p && p->actorValue >= 0) g_limbDamage[id][p->actorValue] += plan.blastDamage[i];
    }
    if (weapon) {
        LastHit& last = g_lastHit[id];
        last = {weapon->onHit, plan.part ? plan.part->type : -1};
        for (int i = 0; i < kBlastParts; ++i) last.blastParts[i] = plan.blastParts[i] ? plan.blastParts[i]->type : -1;
    } else {
        g_lastHit.erase(id);
    }
    const bool dead = t_diedInHit || (g_engine.isDead && g_engine.isDead(g_api.vm, 0, actor));
    if (weapon && dead) Dismember(actor, plan, weapon->onHit);
}

// Replacement for the hit-apply routine every melee and projectile hit reaches.
// A call on a thread that must queue 3D work only queues the hit (the queued
// copy comes back through here), so it is passed straight on.
void ApplyHitHook(void* actor, void* hitData) {
    const bool queued = g_engine.shouldQueue && g_engine.shouldQueue();
    const bool body = actor && g_enabled && !queued && At<std::uint8_t>(actor, kFormType) == kFormTypeActor;
    const Weapon* weapon = body ? FalloutWeapon(hitData) : nullptr;
    HitPlan plan;
    if (body) {
        std::lock_guard<std::mutex> lk(g_mutex);
        plan = PlanHit(actor, hitData, weapon);
    }
    t_applying = actor;
    t_diedInHit = false;
    g_engine.originalApplyHit(actor, hitData);
    t_applying = nullptr;
    if (body) {
        std::lock_guard<std::mutex> lk(g_mutex);
        LandHit(actor, plan, weapon);
    }
    t_diedInHit = false;
}

void Reapply(void* actor) {
    auto it = g_severed.find(At<std::uint32_t>(actor, kFormID));
    if (!g_enabled || it == g_severed.end()) return;
    const std::vector<Part>* parts = PartsOf(actor);
    void* root = VCall<Get3DFn>(actor, kVtGet3D)(actor);
    if (!parts || !root) return;
    for (const Part& p : *parts) {
        int caps = 0;
        if (!it->second.count(p.type)) continue;
        BorrowCaps(actor, root, p.type);
        CutPart(root, p, &caps);
    }
}

// Replacement for the engine's own on-3D-load dismemberment re-apply.
void ReapplyHook(void* actor) {
    g_engine.originalReapply(actor);
    if (!actor || At<std::uint8_t>(actor, kFormType) != kFormTypeActor) return;
    std::lock_guard<std::mutex> lk(g_mutex);
    Reapply(actor);
}

class ReapplyAllTask : public TaskDelegate {
public:
    void Run() override {
        if (!g_api.lookupForm) return;
        std::lock_guard<std::mutex> lk(g_mutex);
        for (const auto& kv : g_severed) {
            void* actor = g_api.lookupForm(kv.first);
            if (actor && At<std::uint8_t>(actor, kFormType) == kFormTypeActor) Reapply(actor);
        }
    }
    void Dispose() override { delete this; }
};

// The sidecars' "File.esm:LLLLLL" key of a record.
std::string RefKey(const std::string& file, std::uint32_t local) {
    char hex[8];
    std::snprintf(hex, sizeof(hex), "%06X", local);
    return file + ":" + hex;
}

// "File.esm:LLLLLL" -> the form, or null.
void* FormFromRef(const std::string& ref) {
    const std::size_t colon = ref.rfind(':');
    if (colon == std::string::npos) return nullptr;
    return FormFromFile(static_cast<std::uint32_t>(std::strtoul(ref.c_str() + colon + 1, nullptr, 16)),
                        ref.substr(0, colon));
}

GoreEffects ResolveEffects(const PendingEffects& p) {
    GoreEffects fx;
    fx.explosion = FormFromRef(p.explosion);
    fx.impact = FormFromRef(p.impact);
    auto it = g_debris.find(p.debris);
    fx.debris = it == g_debris.end() ? nullptr : &it->second;
    fx.debrisCount = p.debrisCount;
    fx.debrisScale = p.debrisScale;
    return fx;
}

}  // namespace

void ShowLimbCap(void* shape, int type) {
    const Partitions p = PartitionsOf(shape);
    if (!p.entries) return;
    const int cap = kLimbCapBase + type;
    SetEntries(p, [&](int part, bool was) { return part >= kLimbCapBase ? part == cap : was; });
    if (Holds(p, cap)) SetNodeHidden(shape, false);
}

bool IsCapShape(void* shape) {
    const Partitions p = PartitionsOf(shape);
    for (std::uint32_t i = 0; p.entries && i < p.count; ++i) {
        if (BodyPartAt(p, i) < kLimbCapBase) return false;
    }
    return p.entries && p.count > 0;
}

void* FindNode(void* root, const std::string& name) {
    FixedString fs(name.c_str());
    return VCall<GetObjectByNameFn>(root, IsVr() ? kVtGetObjectByNameVr : kVtGetObjectByName)(root, &fs.ptr);
}

bool InstallSevering() {
    ForEachSidecar("bodyparts.json", LoadSidecar);
    if (g_pending.empty() && g_pendingWeapons.empty()) {
        Log("sever: nothing to sever; hooks not installed");
        return false;
    }
    const std::uintptr_t applyHit = Resolve("Actor::ApplyHit", ids::kApplyHit, nullptr);
    const std::uintptr_t reapply = Resolve("ReapplyDismemberment", ids::kReapplyDismember, nullptr);
    const std::uintptr_t bpd = Resolve("Actor::GetBodyPartData", ids::kActorBodyPartData, nullptr);
    const std::uintptr_t cast = Resolve("NiRTTI cast", ids::kRttiCast, nullptr);
    const std::uintptr_t rtti = Resolve("BSDismemberSkinInstance RTTI", ids::kDismemberSkinRtti, nullptr);
    if (!applyHit || !reapply || !bpd || !cast || !rtti) {
        Log("sever: an address is unresolved; limb severing disabled");
        return false;
    }
    g_engine.originalApplyHit = reinterpret_cast<ApplyHitFn>(applyHit);
    g_engine.originalReapply = reinterpret_cast<ReapplyFn>(reapply);
    g_engine.bodyPartData = reinterpret_cast<BodyPartDataFn>(bpd);
    g_engine.rttiCast = reinterpret_cast<RttiCastFn>(cast);
    g_engine.dismemberRtti = reinterpret_cast<void*>(rtti);
    g_engine.isDead = reinterpret_cast<ActorQueryFn>(Resolve("Actor.IsDead", ids::kActorIsDeadNative, nullptr));
    g_engine.shouldQueue = reinterpret_cast<ShouldQueueFn>(Resolve("ShouldQueue3DTask", ids::kShouldQueue3DTask, nullptr));
    ResolveLimbDrop();
    if (!ResolveGoreNatives()) Log("sever: PlaceAtMe or SetPosition unresolved; no limbs, debris or explosions");
    const int a = PatchAllCalls(applyHit, reinterpret_cast<void*>(&ApplyHitHook), "ApplyHit");
    const int b = PatchAllCalls(reapply, reinterpret_cast<void*>(&ReapplyHook), "ReapplyDismember");
    if (a <= 0 || b <= 0) return false;
    PeerCalls().actorDying = OnActorDying;
    WatchSetting(kDismembermentEnabled, [](int on) {
        const bool was = g_enabled.exchange(on != 0);
        Log("sever: limb severing %s", on ? "on" : "off");
        if (on && !was) SeverReapplyAll();
    });
    return true;
}

void ResolveSeverForms() {
    std::lock_guard<std::mutex> lk(g_mutex);
    int records = 0, limbs = 0;
    for (const auto& kv : g_pendingDebris) {
        std::vector<DebrisModel>& models = g_debris[kv.first];
        for (const PendingDebris& d : kv.second) {
            models.push_back({d.percent, d.collision, FormFromFile(d.local, d.file)});
        }
    }
    std::map<std::string, std::vector<Part>> byRef;   // "File:LLLLLL" -> parts, for the aliases
    for (const PendingRecord& rec : g_pending) {
        std::vector<Part> parts = rec.parts;
        for (Part& p : parts) {
            if (p.limbLocal) p.limbForm = FormFromFile(p.limbLocal, rec.limbFile);
            if (p.limbForm) ++limbs;
            p.explode = ResolveEffects(p.pendingExplode);
            p.sever = ResolveEffects(p.pendingSever);
        }
        void* form = rec.isForm ? FormFromFile(rec.local, rec.file) : nullptr;
        if (form) {
            g_parts[At<std::uint32_t>(form, kFormID)] = parts;
            ++records;
        }
        byRef[RefKey(rec.file, rec.local)] = std::move(parts);
    }
    for (const PendingWeapon& w : g_pendingWeapons) {
        if (void* form = FormFromFile(w.local, w.file)) g_weapons[At<std::uint32_t>(form, kFormID)] = w.weapon;
    }
    int aliases = 0;
    for (const PendingAlias& a : g_pendingAliases) {
        auto it = byRef.find(RefKey(a.ofFile, a.ofLocal));
        void* form = it == byRef.end() ? nullptr : FormFromFile(a.local, a.file);
        if (!form) continue;
        g_parts[At<std::uint32_t>(form, kFormID)] = it->second;
        ++aliases;
    }
    Log("sever: %d body part records in the load order (%zu in all), %d limb statics, %zu of %zu weapons, %d of %zu creature "
        "aliases", records, g_pending.size(), limbs, g_weapons.size(), g_pendingWeapons.size(), aliases,
        g_pendingAliases.size());
}

void SeverSave(SKSESerializationInterface* intfc) {
    std::lock_guard<std::mutex> lk(g_mutex);
    std::vector<std::uint32_t> blob;
    for (const auto& kv : g_severed) {
        if (kv.second.empty()) continue;
        blob.push_back(kv.first);
        blob.push_back(static_cast<std::uint32_t>(kv.second.size()));
        for (int t : kv.second) blob.push_back(static_cast<std::uint32_t>(t));
    }
    intfc->WriteRecord(kSaveRecord, kSaveVersion, blob.data(),
                       static_cast<UInt32>(blob.size() * sizeof(std::uint32_t)));
    std::vector<std::uint32_t> limbs;   // actor, count, then (condition AV, damage bits) pairs
    for (const auto& kv : g_limbDamage) {
        limbs.push_back(kv.first);
        limbs.push_back(static_cast<std::uint32_t>(kv.second.size()));
        for (const auto& av : kv.second) {
            std::uint32_t bits;
            std::memcpy(&bits, &av.second, sizeof(bits));
            limbs.push_back(static_cast<std::uint32_t>(av.first));
            limbs.push_back(bits);
        }
    }
    intfc->WriteRecord(kSaveLimbRecord, kSaveLimbVersion, limbs.data(),
                       static_cast<UInt32>(limbs.size() * sizeof(std::uint32_t)));
}

// The limb damage record: each actor's damage per condition actor value.
static void LoadLimbDamage(SKSESerializationInterface* intfc, const std::vector<std::uint32_t>& blob) {
    for (std::size_t i = 0; i + 1 < blob.size();) {
        const std::uint32_t fid = blob[i], n = blob[i + 1];
        i += 2;
        std::uint32_t resolved = 0;
        const bool ok = intfc->ResolveFormId(fid, &resolved);
        for (std::uint32_t k = 0; k < n && i + 1 < blob.size(); ++k, i += 2) {
            float damage;
            std::memcpy(&damage, &blob[i + 1], sizeof(damage));
            if (ok) g_limbDamage[resolved][static_cast<int>(blob[i])] = damage;
        }
    }
    Log("sever: limb damage of %zu actors loaded", g_limbDamage.size());
}

bool SeverLoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                     const std::string& body) {
    if (type != kSaveRecord && type != kSaveLimbRecord) return false;
    if (version != (type == kSaveRecord ? kSaveVersion : kSaveLimbVersion)) return true;
    std::lock_guard<std::mutex> lk(g_mutex);
    std::vector<std::uint32_t> blob(body.size() / sizeof(std::uint32_t));
    std::memcpy(blob.data(), body.data(), blob.size() * sizeof(std::uint32_t));
    if (type == kSaveLimbRecord) {
        LoadLimbDamage(intfc, blob);
        return true;
    }
    for (std::size_t i = 0; i + 1 < blob.size();) {
        const std::uint32_t fid = blob[i], n = blob[i + 1];
        i += 2;
        std::uint32_t resolved = 0;
        const bool ok = intfc->ResolveFormId(fid, &resolved);
        for (std::uint32_t k = 0; k < n && i < blob.size(); ++k, ++i) {
            if (ok) g_severed[resolved].insert(static_cast<int>(blob[i]));
        }
    }
    Log("sever: %zu severed actors loaded", g_severed.size());
    return true;
}

void SeverRevert() {
    std::lock_guard<std::mutex> lk(g_mutex);
    g_severed.clear();
    g_lastHit.clear();
    g_limbDamage.clear();
}

void SeverReapplyAll() {
    RunOnMainThread(new ReapplyAllTask());
}

}  // namespace tesruntime
