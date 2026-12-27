#include "sever_mesh.h"

#include <d3d11.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
#include <tuple>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "log.h"
#include "sever.h"
#include "sever_limb.h"

namespace tesruntime {

namespace {

// ------------------------------------------------------------ engine layout ----

constexpr std::size_t kName = 0x10;             // NiObjectNET: name; its extra data array and their count
constexpr std::size_t kExtraData = 0x20;
constexpr std::size_t kExtraDataCount = 0x28;
constexpr std::size_t kIntegersCount = 0x18;    // NiIntegersExtraData
constexpr std::size_t kIntegers = 0x20;
constexpr std::size_t kNodeParent = 0x30;       // NiAVObject
constexpr std::size_t kWorldTransform = 0x7c;
constexpr std::size_t kSkinData = 0x10;         // NiSkinInstance: skin data, skin partition, bones
constexpr std::size_t kSkinPartition = 0x18;
constexpr std::size_t kDataBones = 0x50;        // NiSkinData: its bones, each led by the skin-to-bone transform
constexpr std::size_t kDataBoneSize = 0x58;
constexpr std::size_t kDynamicData = 0x160;     // BSDynamicTriShape: its points, and past them their size in bytes
constexpr std::size_t kDynamicDataVr = 0x1a0;
constexpr std::size_t kDynamicSize = 0x10;
constexpr std::uint64_t kVertexHasPosition = 1ull << 44;   // BSVertexDesc: the first flag; the low 4 bits: size / 4

// BSGraphics::TriShape: one partition's buffers and the CPU copies of them.
struct TriShape {
    ID3D11Buffer* vertices;
    ID3D11Buffer* indices;
    std::uint64_t desc;
    std::uint32_t refs;
    std::uint32_t pad;
    std::uint8_t* rawVertices;
    std::uint16_t* rawIndices;
};

// NiSkinPartition::Partition. `triangles` index the shape's points, `vertexMap` names the point of each weighted one.
struct Partition {
    std::uint64_t desc;
    std::uint16_t* bones;
    float* weights;
    std::uint16_t* vertexMap;
    std::uint8_t* palette;
    std::uint16_t* triangles;
    std::uint16_t* stripLengths;
    std::uint16_t vertexCount, triangleCount, boneCount, stripCount, bonesPerVertex, pad;
    std::uint32_t pad44;
    TriShape* buffers;
};
static_assert(sizeof(Partition) == 0x50, "NiSkinPartition::Partition");

struct SkinPartition {
    void* vtable;
    std::uint32_t refs, pad0c;
    std::uint32_t count, pad14;
    Partition* parts;
    std::uint32_t vertexCount, pad24;
};
static_assert(sizeof(SkinPartition) == 0x28, "NiSkinPartition");

struct Transform {
    float rotate[3][3];
    float translate[3];
    float scale;
};

// -------------------------------------------------------------- the cut skins ----

// One cut shape's partition: our own object, which the engine sees held once more than it holds it, so it is never the
// one to delete it. It is freed when only that hold is left.
struct CutSkin {
    SkinPartition skin{};
    SkinPartition* source = nullptr;      // the shape's own partition, held
    std::vector<Partition> parts;
    std::vector<TriShape> buffers;
    std::vector<std::vector<std::uint16_t>> indices;
    std::vector<std::uint8_t> vertices;   // the moved points; empty while the source's serve
    std::string key;                      // which cuts it has
};

std::unordered_map<void*, CutSkin*> g_cut;   // by &CutSkin::skin

void Free(CutSkin* cut) {
    for (TriShape& b : cut->buffers) {
        if (b.vertices) b.vertices->Release();
        if (b.indices) b.indices->Release();
    }
    ReleaseObject(cut->source);
    delete cut;
}

// Frees every cut partition no shape uses any more.
void Sweep() {
    for (auto it = g_cut.begin(); it != g_cut.end();) {
        if (it->second->skin.refs > 1) { ++it; continue; }
        Free(it->second);
        it = g_cut.erase(it);
    }
}

// ------------------------------------------------------------------- a shape ----

const char* NameOf(void* object) {
    const char* name = At<const char*>(object, kName);
    return name ? name : "";
}

// A skinned shape as the cut reads it: its own (uncut) partition, bones and authored sections.
struct Shape {
    void* object = nullptr;
    void* skin = nullptr;
    SkinPartition* current = nullptr;
    SkinPartition* source = nullptr;
    std::vector<SkinBone> bones;
    std::uint8_t* boneData = nullptr;

    const Transform& SkinToBone(std::uint32_t bone) const {
        return *reinterpret_cast<const Transform*>(boneData + bone * kDataBoneSize);
    }
    int BoneNamed(const std::string& name) const {
        for (std::size_t i = 0; i < bones.size(); ++i) {
            if (name == bones[i].name) return static_cast<int>(i);
        }
        return -1;
    }
    const std::uint8_t* points = nullptr;   // the CPU copy of the points; null for a shape that has none
    std::size_t stride = 0;
    bool fixed = false;                     // whether the points stay put: a face's are written anew as it moves

    const std::uint8_t* Points() const { return points; }
    std::size_t Stride() const { return stride; }
    const float* Point(std::uint16_t v) const { return reinterpret_cast<const float*>(points + v * stride); }
};

// Where `s` keeps its points: its first partition's vertices, or a face's (BSDynamicTriShape) own buffer.
void FindPoints(Shape* s) {
    const TriShape& b = *s->source->parts[0].buffers;
    if (b.desc & kVertexHasPosition) {
        s->points = b.rawVertices;
        s->stride = (b.desc & 0xF) * 4;
        s->fixed = true;
        return;
    }
    const char* data = static_cast<const char*>(s->object) + (IsVr() ? kDynamicDataVr : kDynamicData);
    if (!IsKind(s->object, "BSDynamicTriShape") || !s->source->vertexCount) return;
    s->points = *reinterpret_cast<const std::uint8_t* const*>(data);
    s->stride = *reinterpret_cast<const std::uint32_t*>(data + kDynamicSize) / s->source->vertexCount;
    if (s->stride < 3 * sizeof(float)) s->points = nullptr;
}

bool Read(void* object, Shape* s) {
    s->object = object;
    s->skin = SkinOf(object);
    void* data = s->skin ? At<void*>(s->skin, kSkinData) : nullptr;
    s->current = data ? At<SkinPartition*>(s->skin, kSkinPartition) : nullptr;
    if (!s->current || !s->current->parts) return false;
    auto it = g_cut.find(s->current);
    s->source = it == g_cut.end() ? s->current : it->second->source;
    s->bones = BonesOf(s->skin);
    s->boneData = At<std::uint8_t*>(data, kDataBones);
    if (s->bones.empty() || !s->boneData) return false;
    for (std::uint32_t i = 0; i < s->source->count; ++i) {
        const Partition& p = s->source->parts[i];
        if (!p.buffers || !p.buffers->indices || !p.triangles || !p.weights || !p.vertexMap || !p.palette) return false;
    }
    if (!s->source->count) return false;
    FindPoints(s);
    return true;
}

// The FO3 section of every triangle, partition after partition; empty when the shape has none, or not one for each.
std::vector<int> SectionsOf(const Shape& s) {
    std::vector<int> out;
    void** extra = At<void**>(s.object, kExtraData);
    const std::uint16_t count = extra ? At<std::uint16_t>(s.object, kExtraDataCount) : 0;
    for (std::uint16_t i = 0; i < count; ++i) {
        if (!extra[i] || std::strcmp(NameOf(extra[i]), kSectionsName) != 0) continue;
        const std::uint32_t runs = At<std::uint32_t>(extra[i], kIntegersCount);
        const std::uint32_t* run = At<std::uint32_t*>(extra[i], kIntegers);
        for (std::uint32_t r = 0; run && r < runs; ++r) out.insert(out.end(), run[r] & 0xFFFF, static_cast<int>(run[r] >> 16));
    }
    std::size_t triangles = 0;
    for (std::uint32_t i = 0; i < s.source->count; ++i) triangles += s.source->parts[i].triangleCount;
    if (!out.empty() && out.size() != triangles) {
        Log("sever: %s lists %zu sections for %zu triangles; its limbs are cut without them", NameOf(s.object), out.size(),
            triangles);
        out.clear();
    }
    return out;
}

// Each point's summed weight on the bones at or beyond `top`, but not on those leading to `cap` (null: none), the bone
// further out that the stump cap hangs on: the upper arm stays when the arm ends at the forearm.
std::vector<float> WeightBeyond(const Shape& s, void* top, void* cap) {
    std::vector<char> beyond(s.bones.size());
    for (std::size_t i = 0; i < beyond.size(); ++i) {
        void* bone = s.bones[i].nearest;
        beyond[i] = IsUnder(bone, top) && (bone == cap || !IsUnder(cap, bone));
    }
    std::vector<float> out;
    for (std::uint32_t i = 0; i < s.source->count; ++i) {
        const Partition& p = s.source->parts[i];
        for (std::uint32_t v = 0; v < p.vertexCount; ++v) {
            float sum = 0.0f;
            for (std::uint32_t k = 0; k < p.bonesPerVertex; ++k) {
                const std::size_t at = v * p.bonesPerVertex + k;
                const std::uint16_t bone = p.palette[at] < p.boneCount ? p.bones[p.palette[at]] : 0xFFFF;
                if (bone < s.bones.size() && beyond[bone]) sum += p.weights[at];
            }
            const std::uint16_t point = p.vertexMap[v];
            if (point >= out.size()) out.resize(point + 1u, 0.0f);
            out[point] = sum;
        }
    }
    return out;
}

// ---------------------------------------------------------------- the cap plane ----

void Apply(const Transform& t, const float* p, float* out) {
    for (int i = 0; i < 3; ++i) {
        out[i] = t.translate[i];
        for (int k = 0; k < 3; ++k) out[i] += t.scale * t.rotate[i][k] * p[k];
    }
}

// The transform that applies `first`, then `then`.
Transform Chain(const Transform& then, const Transform& first) {
    Transform out;
    Apply(then, first.translate, out.translate);
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            out.rotate[i][j] = 0;
            for (int k = 0; k < 3; ++k) out.rotate[i][j] += then.rotate[i][k] * first.rotate[k][j];
        }
    }
    out.scale = then.scale * first.scale;
    return out;
}

Transform Inverse(const Transform& t) {
    Transform out;
    out.scale = 1.0f / t.scale;
    for (int i = 0; i < 3; ++i) {
        out.translate[i] = 0;
        for (int k = 0; k < 3; ++k) {
            out.rotate[i][k] = t.rotate[k][i];
            out.translate[i] -= out.scale * t.rotate[k][i] * t.translate[k];
        }
    }
    return out;
}

// How far past its cap's rim a body is cut, in game units: the cap laps over the skin, as its rim is ragged. Median of
// 323 cuts of 160 FNV outfits: 4.6 to 4.9 on arms, 6.6 to 7.1 on legs.
constexpr float kPastRim = 5.0f;

// Where a limb comes off: parallel to its stump cap's open rim, in the space of the bone the cap hangs on, `normal`
// toward the limb.
struct Plane {
    struct Link { std::string bone; Transform toPlane; };
    std::vector<Link> links;   // the cap's bones and the way from each one's space: the bone it hangs on, then by weight
    void* node = nullptr;
    float center[3] = {};
    float normal[3] = {};
    bool ok = false;

    float Beyond(const float* p) const {
        return (p[0] - center[0]) * normal[0] + (p[1] - center[1]) * normal[1] + (p[2] - center[2]) * normal[2];
    }
    // The way from `s`'s own space to the plane's, through the first bone both have: Skyrim's body has no head bone,
    // where the neck's cap hangs, but shares its neck. False when they share none.
    bool Reach(const Shape& s, Transform* out) const {
        for (const Link& link : links) {
            const int bone = s.BoneNamed(link.bone);
            if (bone < 0) continue;
            *out = Chain(link.toPlane, s.SkinToBone(bone));
            return true;
        }
        return false;
    }
};

// The bones that move partition `p`, the one with the most weight first.
std::vector<int> BonesByWeight(const Shape& s, const Partition& p) {
    std::vector<float> sum(s.bones.size());
    for (std::size_t at = 0; at < std::size_t(p.vertexCount) * p.bonesPerVertex; ++at) {
        const std::uint16_t bone = p.palette[at] < p.boneCount ? p.bones[p.palette[at]] : 0xFFFF;
        if (bone < s.bones.size()) sum[bone] += p.weights[at];
    }
    std::vector<int> out;
    for (std::size_t i = 0; i < sum.size(); ++i) {
        if (sum[i] > 0) out.push_back(static_cast<int>(i));
    }
    std::sort(out.begin(), out.end(), [&](int a, int b) { return sum[a] > sum[b]; });
    return out;
}

// An edge of a cap's open rim, in the space of the bone the cap hangs on.
struct Edge { float first[3], second[3]; };

// The plane of partition `p`'s open rim: the mean of the edges only one triangle has (points in one place are one
// point), and the area they enclose, which faces the way the cap does. The edges go to `edges`.
Plane RimPlane(const Shape& s, const Partition& p, std::vector<Edge>* edges = nullptr) {
    Plane plane;
    const std::vector<int> bones = BonesByWeight(s, p);
    const int bone = bones.empty() ? -1 : bones[0];
    using Spot = std::tuple<int, int, int>;
    std::map<std::pair<Spot, Spot>, std::pair<const float*, const float*>> open;
    const auto spot = [](const float* v) {
        return Spot(std::lround(v[0] * 100), std::lround(v[1] * 100), std::lround(v[2] * 100));
    };
    for (std::uint32_t t = 0; t < p.triangleCount; ++t) {
        for (int e = 0; e < 3; ++e) {
            const float* a = s.Point(p.triangles[t * 3 + e]);
            const float* b = s.Point(p.triangles[t * 3 + (e + 1) % 3]);
            if (spot(a) == spot(b)) continue;
            if (!open.erase({spot(b), spot(a)})) open[{spot(a), spot(b)}] = {a, b};
        }
    }
    if (bone < 0 || !s.bones[bone].nearest || open.size() < 3) return plane;
    std::vector<Edge> rim(open.size());
    std::size_t n = 0;
    for (const auto& edge : open) {
        Apply(s.SkinToBone(bone), edge.second.first, rim[n].first);
        Apply(s.SkinToBone(bone), edge.second.second, rim[n].second);
        for (int i = 0; i < 3; ++i) plane.center[i] += rim[n].first[i] / open.size();
        ++n;
    }
    for (const Edge& edge : rim) {
        float a[3], b[3];
        for (int i = 0; i < 3; ++i) { a[i] = edge.first[i] - plane.center[i]; b[i] = edge.second[i] - plane.center[i]; }
        for (int i = 0; i < 3; ++i) plane.normal[i] += a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3];
    }
    const float length = std::sqrt(plane.normal[0] * plane.normal[0] + plane.normal[1] * plane.normal[1] +
                                   plane.normal[2] * plane.normal[2]);
    for (float& v : plane.normal) v = length > 0 ? v / length : 0.0f;
    for (int other : bones) {
        plane.links.push_back({s.bones[other].name, Chain(s.SkinToBone(bone), Inverse(s.SkinToBone(other)))});
    }
    plane.node = s.bones[bone].nearest;
    for (int i = 0; i < 3; ++i) plane.center[i] += plane.normal[i] * kPastRim;
    plane.ok = length > 0;
    if (edges) *edges = std::move(rim);
    return plane;
}

// The plane of the stump cap (200 + `type`) some shape under `node` carries.
Plane PlaneOf(void* node, int type) {
    Plane plane;
    ForEachChild(node, [&](void* child) {
        if (plane.ok || IsDroppedLimb(child)) return;
        Shape s;
        const int at = SkinOf(child) ? CapPartition(child, type) : -1;
        if (at >= 0 && Read(child, &s) && s.Points() && at < static_cast<int>(s.source->count)) {
            plane = RimPlane(s, s.source->parts[at]);
        } else if (!SkinOf(child)) {
            plane = PlaneOf(child, type);
        }
    });
    return plane;
}

// ------------------------------------------------------------- limb triangles ----

// A point is the limb's when the limb has at least this much of its weight. The plane alone would also take the other
// leg, a hand by the thigh, and the side of the chest below the armpit.
constexpr float kMovedByLimb = 0.5f;

// One limb's hold on a shape's points and triangles.
class Limb {
public:
    Limb(const Shape& s, const LimbCut& cut, const Plane& plane) : shape_(s), cut_(cut), plane_(plane) {
        hasPlane_ = plane.ok && s.Points() && plane.Reach(s, &toPlane_);
        weight_ = WeightBeyond(s, cut.node, hasPlane_ ? nullptr : plane.node);
        if (!hasPlane_) return;
        bool onlyLimb = true, reaches = false;
        for (std::uint32_t v = 0; v < s.source->vertexCount; ++v) {
            onlyLimb = onlyLimb && Moves(static_cast<std::uint16_t>(v));
            reaches = reaches || Point(static_cast<std::uint16_t>(v));
        }
        whole_ = IsHair(s.object) || (!s.fixed && onlyLimb);
        gone_ = whole_ && reaches;
    }
    // Whether the cut runs through the shape, so its points are drawn in to the plane.
    bool HasPlane() const { return hasPlane_ && !whole_; }
    bool Section(int section) const {
        return cut_.type == 0 || section == cut_.type || std::find(cut_.beyond.begin(), cut_.beyond.end(), section) != cut_.beyond.end();
    }
    // How far `v` lies beyond the cut, in the limb bone's space.
    float Beyond(std::uint16_t v) const {
        float p[3];
        Apply(toPlane_, shape_.Point(v), p);
        return plane_.Beyond(p);
    }
    bool Moves(std::uint16_t v) const { return v < weight_.size() && weight_[v] > kMovedByLimb; }
    bool Point(std::uint16_t v) const { return Moves(v) && (!hasPlane_ || Beyond(v) > 0.0f); }
    // Whether triangle `t` is the limb's, seen from the body's side or (`limbSide`) the limb's. One across the plane is
    // kept on both and drawn in to it, so each edge meets its cap; the limb keeps none that reaches to the body. A
    // face's points cannot be drawn in: neither side keeps it, and the caps' ragged rims lap over what is left.
    bool Triangle(const std::uint16_t* t, bool limbSide) const {
        if (whole_) return gone_;
        const int points = Point(t[0]) + Point(t[1]) + Point(t[2]);
        if (!hasPlane_) return points >= 2;
        if (!shape_.fixed) return points == 3 || (!limbSide && points > 0);
        return limbSide ? points > 0 && Moves(t[0]) && Moves(t[1]) && Moves(t[2]) : points == 3;
    }
    // Moves point `at` of the limb bone's space `by` along the plane's normal, in the shape's own space.
    void Slide(float* at, float by) const {
        for (int i = 0; i < 3; ++i) {
            for (int k = 0; k < 3; ++k) at[i] += toPlane_.rotate[k][i] * plane_.normal[k] * by / toPlane_.scale;
        }
    }

private:
    const Shape& shape_;
    const LimbCut& cut_;
    const Plane& plane_;
    Transform toPlane_{};
    bool hasPlane_ = false;
    bool whole_ = false;   // hair, or a part of the face that only the limb moves (a beard): no cut divides it
    bool gone_ = false;    // whether it is the limb's
    std::vector<float> weight_;
};

// --------------------------------------------------------------- new partitions ----

ID3D11Buffer* Buffer(ID3D11Buffer* like, const void* data, std::size_t size) {
    ID3D11Device* device = nullptr;
    like->GetDevice(&device);
    if (!device) return nullptr;
    D3D11_BUFFER_DESC desc;
    like->GetDesc(&desc);
    desc.ByteWidth = static_cast<UINT>(size);
    const D3D11_SUBRESOURCE_DATA initial{data, 0, 0};
    ID3D11Buffer* made = nullptr;
    if (FAILED(device->CreateBuffer(&desc, &initial, &made))) made = nullptr;
    device->Release();
    return made;
}

// Which triangles of `s` stay, and the points to draw in to a cut's plane.
struct Kept {
    std::vector<std::vector<std::uint16_t>> indices;   // per partition
    std::vector<std::uint8_t> vertices;
    std::size_t before = 0, after = 0;
};

// `keep` limb (null: none, the body's side) and the limbs that are off.
Kept KeepTriangles(const Shape& s, const Limb* keep, const std::vector<Limb>& gone) {
    Kept out;
    const std::vector<int> sections = SectionsOf(s);
    const auto limbs = [&](const Limb& limb, const std::uint16_t* t, std::size_t at) {
        return sections.empty() ? limb.Triangle(t, &limb == keep) : limb.Section(sections[at]);
    };
    // A triangle that stays across a cut's plane has its far points drawn in to the plane.
    const auto draw = [&](const Limb& limb, const std::uint16_t* t, bool beyondCut) {
        if (!sections.empty() || !limb.HasPlane() || !s.fixed) return;
        for (int i = 0; i < 3; ++i) {
            const float beyond = limb.Beyond(t[i]);
            if ((beyond > 0.0f) != beyondCut || (beyondCut && !limb.Point(t[i]))) continue;
            if (out.vertices.empty()) out.vertices.assign(s.Points(), s.Points() + s.source->vertexCount * s.Stride());
            float* moved = reinterpret_cast<float*>(out.vertices.data() + t[i] * s.Stride());
            if (std::memcmp(moved, s.Point(t[i]), 3 * sizeof(float)) == 0) limb.Slide(moved, -beyond);
        }
    };
    for (std::uint32_t i = 0; i < s.source->count; ++i) {
        const Partition& p = s.source->parts[i];
        out.indices.emplace_back();
        for (std::uint32_t n = 0; n < p.triangleCount; ++n, ++out.before) {
            const std::uint16_t* t = p.triangles + n * 3;
            bool stays = !keep || limbs(*keep, t, out.before);
            for (const Limb& limb : gone) stays = stays && !limbs(limb, t, out.before);
            if (!stays) continue;
            out.indices.back().insert(out.indices.back().end(), t, t + 3);
            if (keep) draw(*keep, t, false);
            for (const Limb& limb : gone) draw(limb, t, true);
            ++out.after;
        }
    }
    return out;
}

// Gives `s` a partition of its own that draws only `kept`; false when a buffer could not be made.
bool Swap(const Shape& s, Kept&& kept, const std::string& key) {
    auto* cut = new CutSkin;
    cut->source = s.source;
    HoldObject(s.source);
    cut->key = key;
    cut->parts.assign(s.source->parts, s.source->parts + s.source->count);
    cut->buffers.resize(s.source->count);
    cut->indices = std::move(kept.indices);
    cut->vertices = std::move(kept.vertices);
    ID3D11Buffer* moved = cut->vertices.empty()
                              ? nullptr
                              : Buffer(s.source->parts[0].buffers->vertices, cut->vertices.data(), cut->vertices.size());
    bool made = cut->vertices.empty() || moved;
    for (std::uint32_t i = 0; i < s.source->count; ++i) {
        TriShape& b = cut->buffers[i];
        b = *s.source->parts[i].buffers;
        b.refs = 1;
        std::vector<std::uint16_t>& indices = cut->indices[i];
        cut->parts[i].triangleCount = static_cast<std::uint16_t>(indices.size() / 3);
        if (indices.empty()) indices.assign(3, 0);   // a buffer of no bytes cannot be made
        if (moved) { b.vertices = moved; b.rawVertices = cut->vertices.data(); }
        if (b.vertices) b.vertices->AddRef();
        b.indices = Buffer(b.indices, indices.data(), indices.size() * sizeof(indices[0]));
        b.rawIndices = cut->parts[i].triangles = indices.data();
        cut->parts[i].buffers = &b;
        made = made && b.indices;
    }
    if (moved) moved->Release();
    if (!made) {
        Free(cut);
        return false;
    }
    cut->skin = *s.source;
    cut->skin.refs = 2;   // the shape's and ours
    cut->skin.parts = cut->parts.data();
    g_cut[&cut->skin] = cut;
    At<void*>(s.skin, kSkinPartition) = &cut->skin;
    ReleaseObject(s.current);
    return true;
}

// --------------------------------------------------------------- fitted caps ----

// A borrowed cap is stretched to the body it is lent to: around its rim, to the body's own outline there.
constexpr int kRays = 32;
constexpr float kTau = 6.2831853f;
// A cap's rim over the body's outline: the median of every cap of 130 FNV outfits and both bare bodies.
constexpr float kCapOverBody = 1.03f;
// A surface further out than this many times the cap's own rim is another limb or a loose skirt.
constexpr float kFarthest = 2.0f;

struct Segment { float ax, ay, bx, by; };
struct Outline {
    float x = 0, y = 0;             // the center the rays leave from
    float radius[kRays] = {};       // 0: no surface that way
    int hits = 0;

    float At(float angle) const {
        const float at = (angle < 0 ? angle + kTau : angle) / kTau * kRays;
        const int i = static_cast<int>(at);
        const float part = at - i;
        return radius[i % kRays] * (1 - part) + radius[(i + 1) % kRays] * part;
    }
};

// The outline of `lines` from (x, y): along each ray the nearest line, or the farthest, no further out than `limit`.
Outline Trace(const std::vector<Segment>& lines, float x, float y, bool nearest, float limit) {
    Outline out;
    out.x = x;
    out.y = y;
    for (int i = 0; i < kRays; ++i) {
        const float dx = std::cos(kTau * i / kRays), dy = std::sin(kTau * i / kRays);
        float& best = out.radius[i];
        for (const Segment& s : lines) {
            const float ex = s.bx - s.ax, ey = s.by - s.ay, px = s.ax - x, py = s.ay - y;
            const float across = dx * ey - dy * ex;
            if (std::fabs(across) < 1e-9f) continue;
            const float reach = (px * ey - py * ex) / across, along = (px * dy - py * dx) / across;
            if (along < 0 || along > 1 || reach <= 0.01f || reach > limit) continue;
            if (best == 0 || (nearest ? reach < best : reach > best)) best = reach;
        }
        out.hits += best > 0;
    }
    return out;
}

// Gives each ray that met nothing the radius between its neighbors' that did.
void FillGaps(Outline* o) {
    const Outline seen = *o;
    for (int i = 0; i < kRays; ++i) {
        if (seen.radius[i] > 0) continue;
        int back = 1, on = 1;
        while (seen.radius[(i + kRays - back) % kRays] == 0) ++back;
        while (seen.radius[(i + on) % kRays] == 0) ++on;
        o->radius[i] = (seen.radius[(i + kRays - back) % kRays] * on + seen.radius[(i + on) % kRays] * back) / (back + on);
    }
}

// The rim's own plane: its center and two axes across it, in the space of the bone the cap hangs on.
struct RimFrame {
    float center[3], normal[3], u[3], v[3];

    explicit RimFrame(const Plane& plane) {
        const int least = std::fabs(plane.normal[0]) < 0.7f ? 0 : 1;
        float length = 0;
        for (int i = 0; i < 3; ++i) {
            normal[i] = plane.normal[i];
            center[i] = plane.center[i] - normal[i] * kPastRim;
            u[i] = (i == least) - normal[least] * normal[i];
            length += u[i] * u[i];
        }
        for (float& x : u) x /= std::sqrt(length);
        for (int i = 0; i < 3; ++i) v[i] = normal[(i + 1) % 3] * u[(i + 2) % 3] - normal[(i + 2) % 3] * u[(i + 1) % 3];
    }
    // `p` across the plane (out[0], out[1]) and above it (out[2]).
    void Flat(const float* p, float* out) const {
        out[0] = out[1] = out[2] = 0;
        for (int i = 0; i < 3; ++i) {
            const float d = p[i] - center[i];
            out[0] += d * u[i]; out[1] += d * v[i]; out[2] += d * normal[i];
        }
    }
};

// Where the uncut `body` crosses the rim's plane.
std::vector<Segment> Section(const std::vector<Shape>& body, const Plane& plane, const RimFrame& frame) {
    std::vector<Segment> out;
    for (const Shape& s : body) {
        Transform toPlane;
        if (!plane.Reach(s, &toPlane)) continue;
        std::vector<float> flat(std::size_t(s.source->vertexCount) * 3);
        for (std::uint32_t v = 0; v < s.source->vertexCount; ++v) {
            float p[3];
            Apply(toPlane, s.Point(static_cast<std::uint16_t>(v)), p);
            frame.Flat(p, &flat[v * 3]);
        }
        for (std::uint32_t i = 0; i < s.source->count; ++i) {
            const Partition& p = s.source->parts[i];
            for (std::uint32_t n = 0; n < p.triangleCount; ++n) {
                float ends[4];
                int found = 0;
                for (int e = 0; e < 3 && found < 4; ++e) {
                    const float* a = &flat[p.triangles[n * 3 + e] * 3];
                    const float* b = &flat[p.triangles[n * 3 + (e + 1) % 3] * 3];
                    if ((a[2] > 0) == (b[2] > 0)) continue;
                    const float part = a[2] / (a[2] - b[2]);
                    ends[found++] = a[0] + (b[0] - a[0]) * part;
                    ends[found++] = a[1] + (b[1] - a[1]) * part;
                }
                if (found == 4) out.push_back({ends[0], ends[1], ends[2], ends[3]});
            }
        }
    }
    return out;
}

// Moves the points of cap partition `p` of `s`, in `vertices`, so its rim follows `body`'s outline; false when the
// body has no closed outline there.
bool FitCap(const Shape& s, const Partition& p, const std::vector<Shape>& body, std::vector<std::uint8_t>* vertices) {
    std::vector<Edge> edges;
    const Plane plane = RimPlane(s, p, &edges);
    if (!plane.ok) return false;
    const RimFrame frame(plane);
    std::vector<Segment> rim;
    for (const Edge& e : edges) {
        float a[3], b[3];
        frame.Flat(e.first, a);
        frame.Flat(e.second, b);
        rim.push_back({a[0], a[1], b[0], b[1]});
    }
    constexpr int kEnough = kRays * 3 / 4;
    Outline cap = Trace(rim, 0, 0, false, 1e9f);
    if (cap.hits < kEnough) return false;
    FillGaps(&cap);
    const float limit = kFarthest * *std::max_element(cap.radius, cap.radius + kRays);
    const std::vector<Segment> section = Section(body, plane, frame);
    Outline skin;
    for (int pass = 0; pass < 4; ++pass) {   // the rays leave from the middle of what they meet
        skin = Trace(section, skin.x, skin.y, true, limit);
        if (skin.hits < kEnough) return false;
        if (pass == 3) break;
        float x = 0, y = 0;
        for (int i = 0; i < kRays; ++i) {
            x += skin.radius[i] * std::cos(kTau * i / kRays) / skin.hits;
            y += skin.radius[i] * std::sin(kTau * i / kRays) / skin.hits;
        }
        skin.x += x;
        skin.y += y;
    }
    FillGaps(&skin);
    const Transform& toBone = s.SkinToBone(s.BoneNamed(plane.links[0].bone));
    for (std::size_t i = 0; i < std::size_t(p.triangleCount) * 3; ++i) {
        const std::uint16_t v = p.triangles[i];
        float* moved = reinterpret_cast<float*>(vertices->data() + v * s.Stride());
        if (std::memcmp(moved, s.Point(v), 3 * sizeof(float)) != 0) continue;
        float at[3], flat[3];
        Apply(toBone, s.Point(v), at);
        frame.Flat(at, flat);
        const float angle = std::atan2(flat[1], flat[0]);
        const float grow = kCapOverBody * skin.At(angle) / cap.At(angle);
        const float du = skin.x + flat[0] * grow - flat[0], dv = skin.y + flat[1] * grow - flat[1];
        for (int c = 0; c < 3; ++c) {
            for (int k = 0; k < 3; ++k) {
                moved[c] += toBone.rotate[k][c] * (frame.u[k] * du + frame.v[k] * dv) / toBone.scale;
            }
        }
    }
    return true;
}

std::vector<Plane> PlanesOf(void* root, const std::vector<LimbCut>& cuts) {
    std::vector<Plane> planes;
    for (const LimbCut& cut : cuts) planes.push_back(PlaneOf(root, cut.type));
    return planes;
}

std::vector<Limb> LimbsOf(const Shape& s, const std::vector<LimbCut>& cuts, const std::vector<Plane>& planes) {
    std::vector<Limb> limbs;
    for (std::size_t i = 0; i < cuts.size(); ++i) limbs.emplace_back(s, cuts[i], planes[i]);
    return limbs;
}

// Every skinned shape under `node` but the gore caps and dropped limbs.
void CollectShapes(void* node, std::vector<void*>* out) {
    ForEachChild(node, [&](void* child) {
        if (SkinOf(child)) {
            if (!IsCapShape(child)) out->push_back(child);
        } else if (!IsDroppedLimb(child)) {
            CollectShapes(child, out);
        }
    });
}

}  // namespace

bool IsUnder(void* node, void* top) {
    for (; node; node = At<void*>(node, kNodeParent)) {
        if (node == top) return true;
    }
    return false;
}

bool IsHeadPart(void* shape) {
    void* parent = At<void*>(shape, kNodeParent);
    return parent && std::strcmp(NameOf(parent), "BSFaceGenNiNodeSkinned") == 0;
}

bool WoundOf(void* root, int type, float* position, float* outward) {
    const Plane plane = PlaneOf(root, type);
    if (!plane.ok) return false;
    Transform world;
    std::memcpy(&world, &At<float>(plane.node, kWorldTransform), sizeof(world));
    Apply(world, plane.center, position);
    for (int i = 0; i < 3; ++i) {
        outward[i] = 0.0f;
        for (int k = 0; k < 3; ++k) outward[i] += world.rotate[i][k] * plane.normal[k];
    }
    return true;
}

int CutBody(void* root, const std::vector<LimbCut>& cuts) {
    std::string key;
    for (const LimbCut& cut : cuts) key += std::to_string(cut.type) + ' ';
    std::vector<void*> objects;
    CollectShapes(root, &objects);
    std::vector<Plane> planes;
    int changed = 0;
    for (void* object : objects) {
        Shape s;
        if (!Read(object, &s)) continue;
        auto it = g_cut.find(s.current);
        if (it != g_cut.end() && it->second->key == key) continue;
        if (planes.empty()) planes = PlanesOf(root, cuts);
        if (Swap(s, KeepTriangles(s, nullptr, LimbsOf(s, cuts, planes)), key)) ++changed;
    }
    Sweep();
    return changed;
}

int FitCaps(void* root, void* caps) {
    std::vector<void*> objects;
    CollectShapes(root, &objects);
    std::vector<Shape> body;
    for (void* object : objects) {
        Shape s;
        if (Read(object, &s) && s.Points()) body.push_back(std::move(s));
    }
    int fitted = 0, all = 0;
    ForEachChild(caps, [&](void* child) {
        Shape s;
        if (!SkinOf(child) || !Read(child, &s) || !s.Points()) return;
        Kept kept;
        kept.vertices.assign(s.Points(), s.Points() + s.source->vertexCount * s.Stride());
        for (std::uint32_t i = 0; i < s.source->count; ++i) {
            const Partition& p = s.source->parts[i];
            kept.indices.emplace_back(p.triangles, p.triangles + std::size_t(p.triangleCount) * 3);
            fitted += FitCap(s, p, body, &kept.vertices);
            ++all;
        }
        Swap(s, std::move(kept), "fitted");
    });
    Sweep();
    Log("sever: %d of %d borrowed gore caps fitted to the body", fitted, all);
    return fitted;
}

bool KeepLimb(void* root, void* shape, void* copy, const LimbCut& limb, const std::vector<LimbCut>& gone) {
    Shape s;
    if (!Read(copy, &s)) return false;
    s.bones = BonesOf(SkinOf(shape));
    const Plane plane = PlaneOf(root, limb.type);
    const std::vector<Plane> planes = PlanesOf(root, gone);
    const Limb keep(s, limb, plane);
    Kept kept = KeepTriangles(s, &keep, LimbsOf(s, gone, planes));
    return kept.after > 0 && Swap(s, std::move(kept), "piece");
}

}  // namespace tesruntime
