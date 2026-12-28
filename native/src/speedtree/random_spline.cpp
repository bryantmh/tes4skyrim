// Random streams and parameter curves: librandom_source/ and libspline_source/ of the decompilation.
#include "speedtree.h"

#include <algorithm>
#include <cmath>

namespace speedtree {

// Random::Raw, 0x00b43310
float Random::raw()
{
    double seed;
    std::memcpy(&seed, &samples_[128], sizeof(seed));
    int32_t value = static_cast<int32_t>(seed);
    const int32_t hi = value / 127773;
    const int32_t lo = value - hi * 127773;
    value = 16807 * lo - 2836 * hi;
    if (value <= 0) value += 2147483647;
    seed = value;
    std::memcpy(&samples_[128], &seed, sizeof(seed));
    return static_cast<float>(static_cast<float>(seed) * 4.656612873077393e-10);
}

// CIdvRandom::Reseed, 0x00b3f160, and Random::SetLong, 0x00b435f0
void Random::reseed(long value)
{
    const double seed = value <= 1 ? 1 : value;
    std::memcpy(&samples_[128], &seed, sizeof(seed));
    for (int i = 0; i < 128; ++i) samples_[i] = raw();
}

// Random::Next, 0x00b433a0
float Random::next()
{
    const int i = static_cast<int>(raw() * 128.0f);
    const float value = samples_[i];
    samples_[i] = raw();
    return value;
}

// CIdvRandom::GetUniform, 0x00b3f130
float Random::range(float lo, float hi)
{
    return (hi - lo) * next() + lo;
}

// GetRandom, 0x00b14e90
float CrtRandom::range(float lo, float hi)
{
    state_ = state_ * 214013u + 2531011u;
    const float unit = static_cast<float>(static_cast<int>((state_ >> 16) & 0x7fff) / 32767.0);
    return unit * (hi - lo) + lo;
}

namespace {

constexpr int SAMPLES = 500;
constexpr float SPACING = 1.0f / 499.0f;

struct Vec2 {
    float x = 0.0f, y = 0.0f;
};

float lerp(float a, float b, float t)
{
    return (b - a) * t + a;
}

// The curve tables are built while the tree loads, where the engine computes in double and rounds each
// stored value to float; everything after loading rounds every operation to float.
float table_lerp(float a, float b, float t)
{
    return static_cast<float>((static_cast<double>(b) - a) * t + a);
}

Vec2 lerp(const Vec2 &a, const Vec2 &b, float t)
{
    return {table_lerp(a.x, b.x, t), table_lerp(a.y, b.y, t)};
}

// CIdvBezierSpline::EvaluateRawPoint, 0x00b38b50, with the de Casteljau step of 0x00b38f40
Vec2 raw_point(const std::vector<Vec2> &control, const std::vector<Vec2> &curve, float percent)
{
    const int count = static_cast<int>(control.size());
    if (count < 2) return {};
    percent = std::min(std::max(0.0f, percent), 1.0f) * static_cast<float>(count - 1);
    const float t = percent - static_cast<float>(static_cast<int>(percent));
    for (int i = 0; i < count - 1; ++i) {
        if (!(percent >= static_cast<float>(i) && percent < static_cast<float>(i + 1))) continue;
        const Vec2 *p = &curve[i * 3];
        const Vec2 b = lerp(p[1], p[2], t);
        return lerp(lerp(lerp(p[0], p[1], t), b, t), lerp(b, lerp(p[2], p[3], t), t), t);
    }
    return control.back();
}

}  // namespace

// CIdvBezierSpline::AddControlPoint, 0x00b380e0, and CreateEvenlySpacedPoints, 0x00b38430
void Spline::build(float lo, float hi, float variance, const std::vector<ControlPoint> &points)
{
    lo_ = lo;
    hi_ = hi;
    variance_ = variance;
    samples_.clear();
    if (points.empty()) return;
    std::vector<Vec2> control, tangent, curve;
    for (size_t i = 0; i < points.size(); ++i) {
        const ControlPoint &p = points[i];
        const float square = static_cast<float>(static_cast<double>(p.tangent_y) * p.tangent_y + p.tangent_x * p.tangent_x);
        const float size = std::sqrt(square);
        const Vec2 direction = size != 0.0f ? Vec2{p.tangent_x / size, p.tangent_y / size} : Vec2{};
        if (i) {
            const float reach = points[i - 1].tangent_length;
            curve.push_back({control[i - 1].x + tangent[i - 1].x * reach, control[i - 1].y + tangent[i - 1].y * reach});
            curve.push_back({p.x - direction.x * p.tangent_length, p.y - direction.y * p.tangent_length});
        }
        control.push_back({p.x, p.y});
        curve.push_back({p.x, p.y});
        tangent.push_back(direction);
    }
    std::vector<Vec2> raw(SAMPLES);
    for (int i = 0; i < SAMPLES; ++i) raw[i] = raw_point(control, curve, static_cast<float>(i) / SAMPLES);
    samples_.assign(SAMPLES, 0.0f);
    samples_.front() = control.front().y;
    samples_.back() = control.back().y;
    int segment = 0;
    for (int i = 1; i < SAMPLES - 1; ++i) {
        const float position = static_cast<float>(i) / SAMPLES;
        for (int j = segment; j < SAMPLES - 1; ++j) {
            if (position >= raw[j].x && position < raw[j + 1].x) {
                segment = j;
                break;
            }
        }
        const Vec2 &a = raw[segment], &b = raw[segment + 1];
        const double part = (static_cast<double>(position) - a.x) / (static_cast<double>(b.x) - a.x);
        samples_[i] = table_lerp(a.y, b.y, static_cast<float>(part));
    }
}

// CIdvBezierSpline::Evaluate, 0x00b37ad0
float Spline::evaluate(float percent, Random &rng) const
{
    if (samples_.empty()) return 0.0f;
    const int i = std::min(std::max(static_cast<int>(percent * 499.0f), 0), SAMPLES - 1);
    float value = samples_[i];
    if (i < SAMPLES - 1) value = lerp(value, samples_[i + 1], (percent - static_cast<float>(i) * SPACING) / SPACING);
    value = (hi_ - lo_) * value + lo_;
    return value + rng.range(-variance_, variance_);
}

// CIdvBezierSpline::ScaledVariance, 0x00b37fa0
float Spline::scaled_variance(float percent, Random &rng) const
{
    if (samples_.empty()) return 0.0f;
    const int i = std::min(std::max(static_cast<int>(percent * 499.0f + 0.5f), 0), SAMPLES - 1);
    return rng.range(-variance_ * samples_[i], variance_ * samples_[i]);
}

}  // namespace speedtree
