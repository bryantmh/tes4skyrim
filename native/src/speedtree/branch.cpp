// Branch growth, trunk flares, leaf placement and strip selection: branch.cpp, branch_ob1_variant.cpp and
// treeengine_ob1_variant.cpp of the decompilation.
#include "speedtree.h"

#include <algorithm>
#include <cmath>

namespace speedtree {
namespace {

constexpr float TWO_PI = 6.2831855f;
constexpr float PI = 3.1415927f;
constexpr double LN_2 = 0.693147180559945309417;
constexpr float DEGREES = 57.29578f;
constexpr float PARENT_RADIUS_FACTOR = 0.85f;
constexpr float BUD_ANGLE = 60.0f;

float sine(float a) { return static_cast<float>(std::sin(static_cast<double>(a))); }
float cosine(float a) { return static_cast<float>(std::cos(static_cast<double>(a))); }

// The C runtime's pow: 2 to the b * log2(a), its two additions rounded to float like every other operation.
float power(float a, float b)
{
    if (b == 0.0f) return 1.0f;
    if (a == 0.0f) return b > 0.0f ? 0.0f : HUGE_VALF;
    const double exponent = static_cast<double>(b) * std::log2(static_cast<double>(a));
    const double whole = std::nearbyint(exponent);
    const float fraction = static_cast<float>(exponent - whole);
    const float mantissa = static_cast<float>(std::expm1(static_cast<double>(fraction) * LN_2) + 1.0);
    return std::ldexp(mantissa, static_cast<int>(whole));
}

// The C runtime's acos: the angle of (a, sqrt((1 + a) * (1 - a))), the square root rounded to float.
float arc_cosine(float a)
{
    const float side = std::sqrt((1.0f + a) * (1.0f - a));
    return static_cast<float>(std::atan2(static_cast<double>(side), static_cast<double>(a)));
}

float lerp(float a, float b, float t) { return (b - a) * t + a; }

Vec3 cross(const Vec3 &a, const Vec3 &b)
{
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

Vec3 between(const Vec3 &a, const Vec3 &b) { return {b.x - a.x, b.y - a.y, b.z - a.z}; }

// CVec3::Normalize, 0x00b12790
Vec3 normalized(const Vec3 &v)
{
    const float square = v.x * v.x + v.y * v.y + v.z * v.z;
    const float scale = 1.0f / static_cast<float>(std::sqrt(static_cast<double>(square)));
    return {v.x * scale, v.y * scale, v.z * scale};
}

// The engine's approximate square root, 0x00b14230
float fast_sqrt(float value)
{
    int32_t bits;
    std::memcpy(&bits, &value, sizeof(bits));
    bits = (bits >> 1) + 0x1fc00000;
    std::memcpy(&value, &bits, sizeof(bits));
    return value;
}

float distance(const Vec3 &a, const Vec3 &b)
{
    const Vec3 d = between(a, b);
    return fast_sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
}

Matrix multiply(const Matrix &a, const Matrix &b)
{
    Matrix out;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j)
            out.m[i][j] = a.m[i][0] * b.m[0][j] + a.m[i][1] * b.m[1][j] + a.m[i][2] * b.m[2][j];
    return out;
}

// CRotTransform::RotateAxisFromIdentity, 0x00b12ec0
Matrix axis_rotation(float angle, const Vec3 &axis)
{
    const float s = sine(angle / DEGREES), c = cosine(angle / DEGREES), t = 1.0f - c;
    const float x = axis.x, y = axis.y, z = axis.z;
    Matrix r;
    r.m[0][0] = t * x * x + c;
    r.m[0][1] = t * x * y + s * z;
    r.m[0][2] = t * x * z - s * y;
    r.m[1][0] = t * x * y - s * z;
    r.m[1][1] = t * y * y + c;
    r.m[1][2] = t * y * z + s * x;
    r.m[2][0] = t * x * z + s * y;
    r.m[2][1] = t * y * z - s * x;
    r.m[2][2] = t * z * z + c;
    return r;
}

// CRotTransform::RotateYZ, 0x00b12c00
Matrix yz_rotation(float y_angle, float z_angle)
{
    const float cy = cosine(y_angle / DEGREES), sy = sine(y_angle / DEGREES);
    const float cz = cosine(z_angle / DEGREES), sz = sine(z_angle / DEGREES);
    Matrix r;
    r.m[0][0] = cy * cz;
    r.m[0][1] = cy * sz;
    r.m[0][2] = -sy;
    r.m[1][0] = -sz;
    r.m[1][1] = cz;
    r.m[1][2] = 0.0f;
    r.m[2][0] = sy * cz;
    r.m[2][1] = sy * sz;
    r.m[2][2] = cy;
    return r;
}

Matrix y_rotation(float angle)
{
    const float c = cosine(angle / DEGREES), s = sine(angle / DEGREES);
    Matrix r;
    r.m[0][0] = c;
    r.m[0][2] = -s;
    r.m[2][0] = s;
    r.m[2][2] = c;
    return r;
}

Vec3 transform(const Matrix &a, const Vec3 &v)
{
    return {a.m[0][0] * v.x + a.m[0][1] * v.y + a.m[0][2] * v.z, a.m[1][0] * v.x + a.m[1][1] * v.y + a.m[1][2] * v.z,
            a.m[2][0] * v.x + a.m[2][1] * v.y + a.m[2][2] * v.z};
}

// A branch grows along its frame's first row: (1, 0, 0) times the matrix.
Vec3 forward(const Matrix &a) { return {a.m[0][0], a.m[0][1], a.m[0][2]}; }

struct Ring {
    Vec3 direction, position;
    float radius = 0.0f, distance = 0.0f;
    Matrix frame;
};

struct Flare {
    float angle, influence, radial_exponent, length, length_exponent, distance;

    // SIdvBranchFlare::Distance, 0x00b14980
    float at(float test_angle, float progress) const
    {
        float own = angle;
        if (std::fabs(test_angle - own) > PI) {
            if (test_angle < own) test_angle += TWO_PI;
            else own += TWO_PI;
        }
        const float difference = std::fabs(test_angle - own);
        const float remaining = length - progress;
        if (!(difference < influence) || !(remaining > 0.0f)) return 0.0f;
        const float radial = power(1.0f - difference / influence, radial_exponent);
        const float vertical = power(remaining / length, length_exponent);
        return distance * radial * vertical;
    }
};

struct Branch {
    float percent = 0.0f, volume = 0.0f, fuzzy_volume = 0.0f;
    std::vector<Ring> rings;
    std::vector<Flare> flares;
    std::vector<std::unique_ptr<Branch>> children;
    int cross_segments = 0, first_vertex = 0;
};

// Where a branch starts on its parent, and with which random seed.
struct Growth {
    int seed;
    int level;
    Vec3 base;
    float percent;
    Matrix frame;
    Vec3 axis;
    float parent_radius;
};

class Engine {
public:
    explicit Engine(const TreeInfo &info) : info_(info) {}
    Geometry run();

private:
    void grow(Branch &branch, const Growth &at);
    void grow_children(Branch &branch, const Growth &at, float length);
    void bend(Ring &ring, const BranchInfo &level, float progress, float gravity);
    void flare(Branch &branch, const BranchInfo &level);
    void cross_section(const Branch &branch, const Ring &ring, float progress, const Vec3 &tile, float offset);
    void normals(const Branch &branch);
    void bud(const Branch &branch, const BranchInfo &level, const Vec3 &base, float percent, const Ring &from);
    void leaf(const Branch &branch, const Vec3 &position, float percent);
    bool is_blossom(const Branch &branch, float percent);
    bool has_room(const Vec3 &position, const LeafTexture &texture, const std::vector<Vec3> &placed) const;
    void select_strips(Branch &trunk);
    void strip(const Branch &branch);
    bool is_frond(int level) const { return info_.fronds && level >= info_.frond_level; }

    const TreeInfo &info_;
    Random rng_;
    CrtRandom crt_;
    Geometry out_;
    float size_ = 0.0f;
    std::vector<int> blossoms_, foliage_;
    std::vector<Vec3> branch_leaves_;
};

// CTreeEngine::Compute, 0x00b2af80, and CIdvBranch::BuildBlossomVectors, 0x00b13a40
Geometry Engine::run()
{
    rng_.reseed(info_.seed);
    size_ = rng_.range(info_.size - info_.size_variance, info_.size + info_.size_variance);
    crt_.seed(static_cast<uint32_t>(info_.flare_seed));
    rng_.reseed(info_.seed);
    for (int i = 0; i < static_cast<int>(info_.leaves.size()); ++i) {
        std::vector<int> &group = info_.leaves[i].blossom ? blossoms_ : foliage_;
        group.push_back(i * 2);
        group.push_back(i * 2 + 1);
    }
    Branch trunk;
    if (!info_.levels.empty()) {
        grow(trunk, {info_.seed, 0, {}, 0.0f, {}, {0.0f, 0.0f, 1.0f}, -1.0f});
        select_strips(trunk);
    }
    return std::move(out_);
}

// The gravity bend CIdvBranch::Compute applies to each ring, 0x00b11050
void Engine::bend(Ring &ring, const BranchInfo &level, float progress, float gravity)
{
    const Vec3 down{0.0f, 0.0f, -1.0f};
    const Vec3 &d = ring.direction;
    const float dot = std::min(std::max(d.x * down.x + d.y * down.y + d.z * down.z, -1.0f), 1.0f);
    const float angle = arc_cosine(dot) * DEGREES;
    const float facing = 1.0f - (1.0f / 90.0f) * std::fabs(90.0f - angle);
    const Vec3 axis = normalized(cross(d, down));
    const float profile = -1.0f * ((level.angle_profile.evaluate(progress, rng_) - 0.5f) * 2.0f);
    ring.frame = multiply(ring.frame, axis_rotation(profile * gravity * angle * facing, axis));
}

// CIdvBranch::Compute, 0x00b11050. Every draw is kept in order, those for wind included.
void Engine::grow(Branch &branch, const Growth &at)
{
    const BranchInfo &level = info_.levels[at.level];
    const bool frond = is_frond(at.level);
    branch.percent = at.percent;
    branch.cross_segments = level.cross_segments;
    branch.first_vertex = static_cast<int>(out_.coords.size() / 3);
    if (!frond) flare(branch, level);
    const float length = level.length.evaluate(at.percent, rng_) * size_;
    const float azimuth = rng_.range(-180.0f, 180.0f);
    const float start_angle = level.start_angle.evaluate(at.percent, rng_);
    const float gravity = level.gravity.evaluate(at.percent, rng_);
    float radius = level.radius.evaluate(at.percent, rng_) * size_;
    level.flexibility.evaluate(at.percent, rng_);
    const float offset = level.random_offset ? azimuth + 0.5f + at.percent : 0.0f;
    const Vec3 tile{level.s_absolute ? level.s_tile : level.s_tile * radius * TWO_PI,
                    level.t_absolute ? level.t_tile : length / size_ * level.t_tile,
                    at.seed % 2 == 0 ? level.twist : -level.twist};
    const float first_radius = level.radius_scale.evaluate(0.0f, rng_) * radius;
    if (at.parent_radius > 0.0f && first_radius > at.parent_radius * PARENT_RADIUS_FACTOR)
        radius = at.parent_radius * PARENT_RADIUS_FACTOR;
    const int count = level.segments + 1;
    if (count < 2) return;
    branch.rings.resize(count);

    Ring &first = branch.rings[0];
    first.position = at.base;
    const float azimuth_shift = level.disturbance.scaled_variance(0.0f, rng_);
    const float pitch_shift = level.disturbance.scaled_variance(0.0f, rng_);
    first.frame = multiply(axis_rotation(azimuth, transform(at.frame, at.axis)), at.frame);
    first.frame = multiply(yz_rotation(start_angle + pitch_shift, azimuth_shift), first.frame);
    first.direction = forward(first.frame);
    first.radius = level.radius_scale.evaluate(0.0f, rng_) * radius;
    level.flexibility_scale.evaluate(0.0f, rng_);
    bend(first, level, 0.0f, gravity);
    first.direction = forward(first.frame);
    if (at.level == 0) out_.trunk_length = level.first_branch * length;
    if (!frond) cross_section(branch, first, 0.0f, tile, offset);

    float grown = 0.0f;
    for (int i = 1; i < count; ++i) {
        const Ring &last = branch.rings[i - 1];
        Ring &ring = branch.rings[i];
        const float progress = power(static_cast<float>(i) / static_cast<float>(count - 1), level.packing_exponent);
        const float step = progress * length - grown;
        ring.radius = level.radius_scale.evaluate(progress, rng_) * radius;
        level.flexibility_scale.evaluate(progress, rng_);
        ring.frame = last.frame;
        ring.direction = forward(ring.frame);
        bend(ring, level, progress, gravity);
        const float turn = level.disturbance.scaled_variance(progress, rng_);
        const float pitch = level.disturbance.scaled_variance(progress, rng_);
        ring.frame = multiply(yz_rotation(pitch, turn), ring.frame);
        ring.direction = forward(ring.frame);
        ring.position = {last.position.x + last.direction.x * step, last.position.y + last.direction.y * step,
                         last.position.z + last.direction.z * step};
        if (!frond) cross_section(branch, ring, progress, tile, offset);
        grown += step;
        ring.distance = grown;
    }
    if (!frond) normals(branch);
    grow_children(branch, at, length);

    // CIdvBranch::ComputeVolume, 0x00b14b40
    for (int i = 0; i < count - 1; ++i) {
        const Ring &a = branch.rings[i], &b = branch.rings[i + 1];
        branch.volume += (a.radius + b.radius) * distance(a.position, b.position);
    }
}

// The child loop of CIdvBranch::Compute, 0x00b11050, and CIdvBranch::FillBranch, 0x00b14be0
void Engine::grow_children(Branch &branch, const Growth &at, float length)
{
    const BranchInfo &level = info_.levels[at.level];
    const int levels = static_cast<int>(info_.levels.size()), next = at.level + 1;
    if (next >= levels) return;
    const bool buds = next == levels - 1;
    const int count = static_cast<int>(level.frequency / size_ * length);
    const float first = level.first_branch, last = level.last_branch;
    int seed = at.seed;
    for (int child = 0; child < count; ++child) {
        if (!buds) {
            seed += 3;
            rng_.reseed(seed);
        }
        const float percent = !buds && child == 0 ? rng_.range(lerp(first, last, 0.85f), lerp(first, last, 0.95f))
                                                  : rng_.range(first, last);
        const float target = percent * length;
        size_t index = 0;
        for (size_t i = 1; i < branch.rings.size(); ++i) {
            if (target < branch.rings[i].distance) {
                index = i - 1;
                break;
            }
        }
        const Ring &a = branch.rings[index], &b = branch.rings[index + 1];
        const float t = (target - a.distance) / (b.distance - a.distance);
        if (!buds) {
            rng_.reseed(seed);
            rng_.range(0.0f, 100.0f);
        }
        const Vec3 base{lerp(a.position.x, b.position.x, t), lerp(a.position.y, b.position.y, t),
                        lerp(a.position.z, b.position.z, t)};
        const float profile = last != first ? (percent - first) / (last - first) : 1.0f;
        if (buds) {
            bud(branch, info_.levels[next], base, profile, a);
            continue;
        }
        auto grown = std::make_unique<Branch>();
        grow(*grown, {seed, next, base, profile, a.frame, a.direction, lerp(a.radius, b.radius, t)});
        if (!is_frond(next)) branch.children.push_back(std::move(grown));
    }
    if (buds) branch_leaves_.clear();
}

// CIdvBranch::ComputeFlareEntries, 0x00b14ca0
void Engine::flare(Branch &branch, const BranchInfo &level)
{
    if (level.flares == 0) return;
    const float initial = crt_.range(0.0f, TWO_PI);
    const float balance = TWO_PI / static_cast<float>(level.flares);
    for (int i = 0; i < level.flares; ++i) {
        Flare f;
        f.angle = static_cast<float>(i) * crt_.range(level.flare_balance * balance, balance) + initial;
        if (f.angle > TWO_PI) f.angle -= TWO_PI;
        f.radial_exponent = level.radial_exponent;
        f.length_exponent = level.length_exponent;
        f.influence = crt_.range(level.radial_influence - level.radial_influence_var,
                                 level.radial_influence + level.radial_influence_var) / DEGREES;
        f.length = crt_.range(level.length_distance - level.length_distance_var,
                              level.length_distance + level.length_distance_var);
        f.distance = crt_.range(level.radial_distance - level.radial_distance_var,
                                level.radial_distance + level.radial_distance_var);
        branch.flares.push_back(f);
    }
}

// CIdvBranch::BuildCrossSection, 0x00b14450
void Engine::cross_section(const Branch &branch, const Ring &ring, float progress, const Vec3 &tile, float offset)
{
    const float (&m)[3][3] = ring.frame.m;
    const float step = 1.0f / static_cast<float>(branch.cross_segments);
    float around = 0.0f;
    for (int i = 0; i <= branch.cross_segments; ++i) {
        const float angle = TWO_PI * around;
        out_.uvs.push_back(around * tile.x + tile.z * progress);
        out_.uvs.push_back((progress + offset) * tile.y);
        const float c = cosine(angle), s = sine(angle);
        const Vec3 n{c * m[1][0] + s * m[2][0], c * m[1][1] + s * m[2][1], c * m[1][2] + s * m[2][2]};
        float added = 0.0f;
        for (const Flare &f : branch.flares) added += f.at(angle, progress);
        const float scale = 1.0f + added;
        out_.coords.push_back(n.x * ring.radius * scale + ring.position.x);
        out_.coords.push_back(n.y * ring.radius * scale + ring.position.y);
        out_.coords.push_back(n.z * ring.radius * scale + ring.position.z);
        around += step;
    }
}

// CIdvBranch::ComputeBranchNormals, 0x00b14ed0
void Engine::normals(const Branch &branch)
{
    const int sides = branch.cross_segments, row = sides + 1, count = static_cast<int>(branch.rings.size());
    const auto vertex = [&](int i) {
        const float *p = &out_.coords[3 * static_cast<size_t>(branch.first_vertex + i)];
        return Vec3{p[0], p[1], p[2]};
    };
    for (int i = 0; i < count; ++i) {
        for (int j = 0; j <= sides; ++j) {
            const int before = i * row + (j == 0 ? sides - 1 : j - 1);
            const int after = i * row + (j == sides ? 1 : j + 1);
            const int below = (i == 0 ? 0 : i - 1) * row + j;
            const int above = (i == count - 1 ? i : i + 1) * row + j;
            const Vec3 n = cross(normalized(between(vertex(before), vertex(after))),
                                 normalized(between(vertex(below), vertex(above))));
            out_.normals.insert(out_.normals.end(), {n.x, n.y, n.z});
        }
    }
}

// CIdvBranch::ComputeBud: a leaf sits at the end of a short twig off its branch
void Engine::bud(const Branch &branch, const BranchInfo &level, const Vec3 &base, float percent, const Ring &from)
{
    const float length = level.length.evaluate(percent, rng_) * size_;
    const float segment = length / static_cast<float>(level.segments);
    const float reach = segment > 0.01 ? segment : 0.01f;
    const float azimuth = rng_.range(-180.0f, 180.0f);
    Matrix frame = multiply(axis_rotation(azimuth, transform(from.frame, from.direction)), from.frame);
    frame = multiply(y_rotation(BUD_ANGLE), frame);
    const Vec3 d = forward(frame);
    leaf(branch, {base.x + d.x * reach, base.y + d.y * reach, base.z + d.z * reach}, percent);
}

// CIdvBranch::IsBlossom, 0x00b13b50: without a blossom level the test is on the branch, not the leaf
bool Engine::is_blossom(const Branch &branch, float percent)
{
    const float tested = info_.blossom_level == 0 ? branch.percent : percent;
    return tested > info_.blossom_distance && rng_.range(0.0f, 1.0f) <= info_.blossom_weight;
}

// CIdvBranch::RoomForLeaf, 0x00b14280
bool Engine::has_room(const Vec3 &p, const LeafTexture &texture, const std::vector<Vec3> &placed) const
{
    const float width = info_.size * texture.size_x, height = info_.size * texture.size_y;
    const float side = (width > height ? width : height) * info_.spacing_tolerance;
    return std::none_of(placed.begin(), placed.end(), [&](const Vec3 &q) {
        return p.x < q.x + side && p.x > q.x - side && p.y < q.y + side && p.y > q.y - side && p.z < q.z + side &&
               p.z > q.z - side;
    });
}

// CIdvBranch::MakeLeaf, 0x00b13c10. The last two draws pick the rocking group and the color.
void Engine::leaf(const Branch &branch, const Vec3 &position, float percent)
{
    if (info_.leaves.empty()) return;
    int index;
    if (!blossoms_.empty() && is_blossom(branch, percent)) {
        index = blossoms_[static_cast<unsigned>(rng_.range(0.0f, 100000.0f)) % blossoms_.size()];
    } else {
        if (foliage_.empty()) return;
        index = foliage_[static_cast<unsigned>(rng_.range(0.0f, 1000000.0f)) % foliage_.size()];
    }
    const LeafTexture &texture = info_.leaves[index / 2];
    if (info_.collision == 1 && !has_room(position, texture, branch_leaves_)) return;
    if (info_.collision == 2 && !has_room(position, texture, out_.leaves)) return;
    rng_.range(0.0f, 10000.0f);
    out_.leaves.push_back(position);
    if (info_.collision == 1) branch_leaves_.push_back(position);
    rng_.range(-texture.color_variance, texture.color_variance);
}

void collect(Branch &branch, std::vector<Branch *> &all)
{
    all.push_back(&branch);
    for (auto &child : branch.children) collect(*child, all);
}

// CTreeEngine::BuildBranchLods, 0x00b2c130, for the closest level of detail
void Engine::select_strips(Branch &trunk)
{
    if (out_.coords.empty()) return;
    std::vector<Branch *> all, large, rest;
    collect(trunk, all);
    float total = 0.0f, largest = 0.0f;
    for (const Branch *b : all) {
        total += b->volume;
        if (b->volume > largest) largest = b->volume;
    }
    const float keep = 1.0f - info_.large_branch;
    for (Branch *b : all) {
        if (b->volume > largest * keep) {
            large.push_back(b);
            continue;
        }
        const float fuzz = rng_.range(0.0f, info_.fuzziness);
        b->fuzzy_volume = std::max((1.0f - fuzz) * b->volume + fuzz * largest, 0.0f);
        rest.push_back(b);
    }
    const auto bigger = [](const Branch *a, const Branch *b) { return a->fuzzy_volume > b->fuzzy_volume; };
    std::sort(rest.begin(), rest.end(), bigger);
    std::sort(large.begin(), large.end(), bigger);
    std::vector<Branch *> order(large.rbegin(), large.rend());
    order.insert(order.end(), rest.begin(), rest.end());
    const float target = (info_.lod_levels < 2 ? 1.0f : info_.max_volume) * total;
    float drawn = 0.0f;
    for (size_t i = 0; i < order.size() && drawn < target; ++i) {
        drawn += order[i]->volume;
        strip(*order[i]);
    }
}

// CIdvBranch::ComputeLod: the branch's tube as one strip, a repeated index closing each ring
void Engine::strip(const Branch &branch)
{
    const int sides = branch.cross_segments, row = sides + 1;
    if (sides < 2) return;
    std::vector<uint16_t> indices;
    for (int i = 0; i + 1 < static_cast<int>(branch.rings.size()); ++i) {
        const int low = branch.first_vertex + i * row, high = low + row;
        for (int j = 0; j <= sides; ++j) {
            indices.push_back(static_cast<uint16_t>(high + j));
            indices.push_back(static_cast<uint16_t>(low + j));
        }
        indices.push_back(static_cast<uint16_t>(high));
        indices.push_back(static_cast<uint16_t>(high));
    }
    out_.strips.push_back(std::move(indices));
}

}  // namespace

Geometry generate(const TreeInfo &info)
{
    return Engine(info).run();
}

}  // namespace speedtree
