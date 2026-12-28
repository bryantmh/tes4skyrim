// SpeedTreeRT 4.x tree generation, copied from the Fallout: New Vegas decompilation (fnv_decomp,
// src/speedtree/) and reduced to what a converted tree uses: branch geometry, leaf positions and the
// length of the bare trunk. Each function names the FalloutNV.exe 1.4.0.525 address it came from.
// Oblivion generates its trees with the same functions; the output is checked bit for bit against
// geometry Oblivion.exe itself produced.
// See: docs/commentary/asset_convert_speedtree.md#native-generator
#pragma once

#include <cstdint>
#include <cstring>
#include <memory>
#include <vector>

namespace speedtree {

// The engine computes with the x87 unit set to 24-bit precision, so every operation rounds to float:
// plain float arithmetic (SSE, /fp:precise) reproduces it. Only library calls go through double.
struct Vec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};

struct Matrix {
    float m[3][3] = {{1.0f, 0.0f, 0.0f}, {0.0f, 1.0f, 0.0f}, {0.0f, 0.0f, 1.0f}};
};

// Newran's Lewis-Goodman-Miller generator with a Bays-Durham shuffle; the engine shares one stream.
class Random {
public:
    void reseed(long value);
    float range(float lo, float hi);

private:
    float raw();
    float next();

    // The seed directly follows the 128 samples in the engine, and a draw that rounds up to 1.0 uses
    // slot 128: keeping that layout keeps such a draw identical instead of out of bounds.
    float samples_[130] = {};
};

// The C runtime's rand(), which only the trunk flares use.
class CrtRandom {
public:
    void seed(uint32_t value) { state_ = value; }
    float range(float lo, float hi);

private:
    uint32_t state_ = 1;
};

struct ControlPoint {
    float x, y, tangent_x, tangent_y, tangent_length;
};

// A "BezierSpline" parameter: a curve sampled at 500 even steps, scaled to [lo, hi], plus a variance.
class Spline {
public:
    void build(float lo, float hi, float variance, const std::vector<ControlPoint> &points);
    float evaluate(float percent, Random &rng) const;
    float scaled_variance(float percent, Random &rng) const;

private:
    float lo_ = 0.0f, hi_ = 1.0f, variance_ = 0.0f;
    std::vector<float> samples_;
};

struct BranchInfo {
    Spline disturbance, gravity, flexibility, flexibility_scale, length, radius, radius_scale, start_angle,
        angle_profile;
    int cross_segments = 0, segments = 0;
    float first_branch = 0.0f, last_branch = 0.0f, frequency = 0.0f, s_tile = 0.0f, t_tile = 0.0f;
    bool s_absolute = false, t_absolute = false, random_offset = false;
    float twist = 0.0f, packing_exponent = 1.0f;
    int flares = 0;
    float flare_balance = 0.0f, radial_influence = 0.0f, radial_influence_var = 0.0f, radial_exponent = 0.0f,
          radial_distance = 0.0f, radial_distance_var = 0.0f, length_distance = 0.0f, length_distance_var = 0.0f,
          length_exponent = 0.0f;
};

struct LeafTexture {
    bool blossom = false;
    float size_x = 0.0f, size_y = 0.0f;
    float color_variance = 0.0f;
};

struct TreeInfo {
    int seed = 1200, flare_seed = 444;
    float size = 50.0f, size_variance = 0.0f;
    bool fronds = false;
    int frond_level = 0;
    int lod_levels = 6;
    float max_volume = 1.0f, fuzziness = 0.0f, large_branch = 0.05f;
    float blossom_distance = 0.0f, blossom_weight = 0.0f, spacing_tolerance = 0.0f;
    int blossom_level = 0, collision = 0;
    std::vector<BranchInfo> levels;
    std::vector<LeafTexture> leaves;
};

struct Geometry {
    std::vector<float> coords, normals, uvs;
    std::vector<std::vector<uint16_t>> strips;
    std::vector<Vec3> leaves;
    float trunk_length = 0.0f;
};

Geometry generate(const TreeInfo &info);

}  // namespace speedtree
