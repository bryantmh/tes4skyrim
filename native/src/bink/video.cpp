// Bink video: every 8x8 block takes the cheapest of skip, motion, fill, intra DCT and inter DCT.
#include <emmintrin.h>

#include <algorithm>
#include <atomic>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <utility>

#include "bundles.h"
#include "tables.h"

namespace bink {
namespace {

enum BlockType { kSkip = 0, kMotion = 2, kIntra = 5, kFill = 6, kInter = 7, kRaw = 9 };

// The furthest a motion vector reaches on either axis.
const int kReach = 15;
const int kNoCost = INT_MAX / 4;

// One pass of the player's inverse transform, over eight values `step` apart.
template <class T, class Mul>
void idct_pass(const T *src, T *dst, int step, Mul mul)
{
    const auto at = [&](int i) { return src[i * step]; };
    const T a0 = at(0) + at(4), a1 = at(0) - at(4), a2 = at(2) + at(6), a3 = mul(2896, at(2) - at(6));
    const T a4 = at(5) + at(3), a5 = at(5) - at(3), a6 = at(1) + at(7), a7 = at(1) - at(7);
    const T b0 = a4 + a6, b1 = mul(3784, a5 + a7), b2 = mul(-5352, a5) - b0 + b1;
    const T b3 = mul(2896, a6 - a4) - b2, b4 = mul(2217, a7) + b3 - b1;
    const T out[8] = {a0 + a2 + b0, a1 + a3 - a2 + b2, a1 - a3 + a2 + b3, a0 - a2 - b4,
                      a0 - a2 + b4, a1 - a3 + a2 - b3, a1 + a3 - a2 - b2, a0 + a2 - b0};
    for (int i = 0; i < 8; ++i) dst[i * step] = out[i];
}

int fixed_mul(int factor, int value)
{
    return static_cast<int>(static_cast<unsigned>(factor) * static_cast<unsigned>(value)) >> 11;
}

void idct(int *block)
{
    for (int i = 0; i < 8; ++i) idct_pass(block + i, block + i, 8, fixed_mul);
    for (int i = 0; i < 8; ++i) {
        idct_pass(block + 8 * i, block + 8 * i, 1, fixed_mul);
        for (int k = 0; k < 8; ++k) block[8 * i + k] = (block[8 * i + k] + 0x7F) >> 8;
    }
}

// The forward transform that inverts `idct`, and per scan position the pixel norm of one unit.
struct Transform {
    float forward[8][8];
    float norm[64];
    Transform()
    {
        double length[8];
        for (int u = 0; u < 8; ++u) {
            double unit[8] = {}, wave[8], energy = 0;
            unit[u] = 1;
            idct_pass(unit, wave, 1, [](int factor, double value) { return factor * value / 2048; });
            for (double w : wave) energy += w * w;
            for (int n = 0; n < 8; ++n) forward[u][n] = static_cast<float>(wave[n] / energy * 16);
            length[u] = std::sqrt(energy);
        }
        for (int i = 0; i < 64; ++i)
            norm[i] = static_cast<float>(length[kScan[i] >> 3] * length[kScan[i] & 7] / 256);
    }
};
const Transform kTransform;

void multiply(const float *a, const float *b, float *out)
{
    for (int r = 0; r < 8; ++r) {
        __m128 lo = _mm_setzero_ps(), hi = lo;
        for (int k = 0; k < 8; ++k) {
            const __m128 f = _mm_set1_ps(a[8 * r + k]);
            lo = _mm_add_ps(lo, _mm_mul_ps(f, _mm_loadu_ps(b + 8 * k)));
            hi = _mm_add_ps(hi, _mm_mul_ps(f, _mm_loadu_ps(b + 8 * k + 4)));
        }
        _mm_storeu_ps(out + 8 * r, lo);
        _mm_storeu_ps(out + 8 * r + 4, hi);
    }
}

// The coefficients of an 8x8 block, by raster position.
void fdct(const int *pixels, float *coefs)
{
    static const auto transposed = [] {
        std::vector<float> t(64);
        for (int i = 0; i < 64; ++i) t[i] = kTransform.forward[i & 7][i >> 3];
        return t;
    }();
    float x[64], half[64];
    for (int i = 0; i < 64; ++i) x[i] = static_cast<float>(pixels[i]);
    multiply(kTransform.forward[0], x, half);
    multiply(half, transposed.data(), coefs);
}

__m128i load8(const uint8_t *p)
{
    return _mm_loadl_epi64(reinterpret_cast<const __m128i *>(p));
}

int sad(const uint8_t *a, const uint8_t *b, int stride)
{
    __m128i sum = _mm_setzero_si128();
    for (int y = 0; y < 8; ++y)
        sum = _mm_add_epi32(sum, _mm_sad_epu8(load8(a + y * stride), load8(b + y * stride)));
    return _mm_cvtsi128_si32(sum);
}

int squared_error(const uint8_t *a, int a_stride, const uint8_t *b, int b_stride)
{
    const __m128i zero = _mm_setzero_si128();
    __m128i sum = zero;
    for (int y = 0; y < 8; ++y) {
        const __m128i d = _mm_sub_epi16(_mm_unpacklo_epi8(load8(a + y * a_stride), zero),
                                        _mm_unpacklo_epi8(load8(b + y * b_stride), zero));
        sum = _mm_add_epi32(sum, _mm_madd_epi16(d, d));
    }
    sum = _mm_add_epi32(sum, _mm_srli_si128(sum, 8));
    sum = _mm_add_epi32(sum, _mm_srli_si128(sum, 4));
    return _mm_cvtsi128_si32(sum);
}

void copy_block(uint8_t *to, int to_stride, const uint8_t *from, int from_stride)
{
    for (int y = 0; y < 8; ++y) std::memcpy(to + y * to_stride, from + y * from_stride, 8);
}

struct BitCounter {
    int bits = 0;
    void put(uint32_t, int n) { bits += n; }
};

int magnitude_bits(int value)
{
    int bits = 0;
    for (value = std::abs(value); value; value >>= 1) ++bits;
    return bits;
}

// Writes the 63 levels after the first, by scan position, as the player's significance lists read them.
template <class Out>
void put_levels(Out &out, const int *levels, int quant)
{
    enum { kGroup, kGroupRest, kFour, kOne };
    struct Entry { int at, mode; } list[128];
    int start = 64, end = 64, width[64], top = 0;
    for (int i = 0; i < 64; ++i) width[i] = i ? magnitude_bits(levels[i]) : 0;
    for (int i = 1; i < 64; ++i) top = std::max(top, width[i]);
    for (const Entry &e : {Entry{4, kGroup}, {24, kGroup}, {44, kGroup}, {1, kOne}, {2, kOne}, {3, kOne}})
        list[end++] = e;
    out.put(top, 4);
    const auto put_value = [&](int at, int bits) {
        if (bits) out.put(std::abs(levels[at]) & ((1 << bits) - 1), bits);
        out.put(levels[at] < 0, 1);
    };
    const int span[4] = {20, 16, 4, 1};
    for (int bits = top - 1; bits >= 0; --bits) {
        for (int pos = start; pos < end;) {
            const Entry e = list[pos];
            if (!(e.at | e.mode)) {
                ++pos;
                continue;
            }
            const bool open = std::any_of(width + e.at, width + e.at + span[e.mode], [&](int w) { return w == bits + 1; });
            out.put(open, 1);
            if (!open) {
                ++pos;
                continue;
            }
            if (e.mode == kGroupRest) {
                list[pos].mode = kFour;
                for (int i = 1; i < 4; ++i) list[end++] = {e.at + 4 * i, kFour};
                continue;
            }
            if (e.mode == kGroup) list[pos] = {e.at + 4, kGroupRest};
            else list[pos++] = {0, 0};
            if (e.mode == kOne) {
                put_value(e.at, bits);
                continue;
            }
            for (int at = e.at; at < e.at + 4; ++at) {
                const bool later = width[at] != bits + 1;
                out.put(later, 1);
                if (later) list[--start] = {at, kOne};
                else put_value(at, bits);
            }
        }
    }
    out.put(quant, 4);
}

// A block coded with a DCT: its levels by scan position, the picture they give, and what they cost.
struct Coded {
    int levels[64];
    uint8_t pixels[64];
    int bits = kNoCost;
};

// How a block is coded and what it looks like to the player.
struct Choice {
    BlockType type = kSkip;
    int mx = 0, my = 0;
    double cost = 1e30;
    uint8_t pixels[64];
    int levels[64];
};

// Codes one row of blocks of a plane; rows depend only on the last picture, so they run in any order.
class RowCoder {
public:
    // `motion` is the plane's motion field, a (mx, my) pair per block: the last picture's on entry.
    RowCoder(const Plane &source, const Plane &last, Plane &next, int quant, bool key, int16_t *motion);
    void run(int y);
    PlaneBundles bundles;
    BitWriter coefficients;

private:
    void block(int x, int y);
    void find_motion(int x, int y, int &mx, int &my) const;
    bool quantize(const int *residual, const uint8_t *base, bool intra, Coded &out) const;
    void offer(BlockType type, const uint8_t *pixels, int stride, int bits, int mx = 0, int my = 0,
               const int *levels = nullptr);
    void try_dct(const uint8_t *reference, int mx, int my);
    void commit(int x, int y);

    const Plane &source_, &last_;
    Plane &next_;
    const int quant_, stride_;
    const bool key_;
    int16_t *motion_;
    double lambda_ = 0;
    const uint8_t *from_ = nullptr;
    Choice best_;
};

RowCoder::RowCoder(const Plane &source, const Plane &last, Plane &next, int quant, bool key, int16_t *motion)
    : source_(source), last_(last), next_(next), quant_(quant), stride_(source.width), key_(key), motion_(motion)
{
    double step = 0;
    for (int i = 1; i < 16; ++i) step += kInterQuant[quant][i] / 2048.0 * kTransform.norm[i] / 15;
    lambda_ = 0.15 * step * step;
}

void RowCoder::run(int y)
{
    motion_ += y / 8 * (stride_ / 4);
    for (int x = 0; x < stride_; x += 8) block(x, y);
}

void RowCoder::find_motion(int x, int y, int &mx, int &my) const
{
    const uint8_t *from = source_.at(x, y);
    int best = INT_MAX;
    const auto look = [&](int dx, int dy) {
        if (std::abs(dx) > kReach || std::abs(dy) > kReach || x + dx < 0 || y + dy < 0 || x + dx + 8 > source_.width ||
            y + dy + 8 > source_.height)
            return false;
        const int score = sad(from, last_.at(x + dx, y + dy), stride_) + 2 * (std::abs(dx) + std::abs(dy) > 0);
        if (score >= best) return false;
        best = score;
        mx = dx;
        my = dy;
        return true;
    };
    look(0, 0);
    const int column = x / 4;
    look(motion_[column], motion_[column + 1]);
    if (x) look(motion_[column - 2], motion_[column - 1]);
    if (best > 64)
        for (int dy = -12; dy <= 12; dy += 4)
            for (int dx = -12; dx <= 12; dx += 4) look(dx, dy);
    for (int step = 2; step; step >>= 1)
        for (bool moved = true; moved;) {
            const int cx = mx, cy = my;
            moved = false;
            for (int dy = -step; dy <= step; dy += step)
                for (int dx = -step; dx <= step; dx += step) moved |= look(cx + dx, cy + dy);
        }
}

bool RowCoder::quantize(const int *residual, const uint8_t *base, bool intra, Coded &out) const
{
    const int32_t *quant = intra ? kIntraQuant[quant_] : kInterQuant[quant_];
    const float rounding = intra ? 0.36f : 0.22f;
    float coefs[64];
    fdct(residual, coefs);
    int block[64] = {};
    for (int i = 0; i < 64; ++i) {
        const float level = coefs[kScan[i]] * 2048 / quant[i];
        const int size = static_cast<int>(std::fabs(level) + (i ? rounding : 0.5f));
        out.levels[i] = level < 0 ? -size : size;
        if (size >= (i ? 32768 : intra ? 2048 : 1024)) return false;
        block[kScan[i]] = (out.levels[i] * quant[i]) >> 11;
    }
    if (intra && out.levels[0] < 0) return false;
    idct(block);
    for (int i = 0; i < 64; ++i) {
        const int value = block[i] + (base ? base[(i >> 3) * stride_ + (i & 7)] : 0);
        if (value < 0 || value > 255) return false;
        out.pixels[i] = static_cast<uint8_t>(value);
    }
    BitCounter count;
    put_levels(count, out.levels, quant_);
    out.bits = count.bits + 6;
    return true;
}

void RowCoder::offer(BlockType type, const uint8_t *pixels, int stride, int bits, int mx, int my, const int *levels)
{
    const double cost = squared_error(from_, stride_, pixels, stride) + lambda_ * bits;
    if (cost >= best_.cost) return;
    best_.type = type;
    best_.cost = cost;
    best_.mx = mx;
    best_.my = my;
    copy_block(best_.pixels, 8, pixels, stride);
    if (levels) std::copy(levels, levels + 64, best_.levels);
}

void RowCoder::try_dct(const uint8_t *reference, int mx, int my)
{
    int pixels[64], residual[64], sum = 0;
    for (int i = 0; i < 64; ++i) {
        const int at = (i >> 3) * stride_ + (i & 7);
        pixels[i] = from_[at];
        residual[i] = pixels[i] - reference[at];
        sum += pixels[i];
    }
    const int mean = (sum + 32) / 64;
    int plain = 0, predicted = 0;
    for (int i = 0; i < 64; ++i) {
        plain += std::abs(pixels[i] - mean);
        predicted += std::abs(residual[i]);
    }
    uint8_t flat[64];
    std::memset(flat, mean, 64);
    offer(kFill, flat, 8, 9);
    Coded coded;
    if (!key_ && 2 * predicted < 3 * plain && quantize(residual, reference, false, coded))
        offer(kInter, coded.pixels, 8, coded.bits + 10, mx, my, coded.levels);
    if ((key_ || 4 * plain < 5 * predicted) && quantize(pixels, nullptr, true, coded))
        offer(kIntra, coded.pixels, 8, coded.bits + 3, 0, 0, coded.levels);
    offer(kRaw, from_, stride_, 512);
}

void RowCoder::block(int x, int y)
{
    from_ = source_.at(x, y);
    best_.cost = 1e30;
    int mx = 0, my = 0;
    if (!key_) offer(kSkip, last_.at(x, y), stride_, 1);
    if (best_.cost > 4 * lambda_) {
        if (!key_) find_motion(x, y, mx, my);
        const uint8_t *reference = last_.at(x + mx, y + my);
        if (mx || my) offer(kMotion, reference, stride_, 10, mx, my);
        if (best_.cost > 12 * lambda_) try_dct(reference, mx, my);
    }
    motion_[x / 4] = static_cast<int16_t>(mx);
    motion_[x / 4 + 1] = static_cast<int16_t>(my);
    commit(x, y);
}

void RowCoder::commit(int x, int y)
{
    copy_block(next_.at(x, y), stride_, best_.pixels, 8);
    bundles.types.values.push_back(best_.type);
    if (best_.type == kMotion || best_.type == kInter) {
        bundles.x_offsets.values.push_back(best_.mx);
        bundles.y_offsets.values.push_back(best_.my);
    }
    if (best_.type == kFill) bundles.colors.values.push_back(best_.pixels[0]);
    if (best_.type == kRaw) bundles.colors.values.insert(bundles.colors.values.end(), best_.pixels, best_.pixels + 64);
    if (best_.type != kIntra && best_.type != kInter) return;
    (best_.type == kIntra ? bundles.intra_dc : bundles.inter_dc).values.push_back(best_.levels[0]);
    put_levels(coefficients, best_.levels, quant_);
}

}  // namespace

VideoEncoder::VideoEncoder(int width, int height, int quant) : last_(width, height), next_(width, height), quant_(quant)
{
    for (int plane = 0; plane < 3; ++plane) motion_[plane].resize(last_.planes[plane].px.size() / 32);
}

std::vector<uint32_t> VideoEncoder::encode(const Picture &source)
{
    struct Row { int plane, y; };
    std::vector<Row> rows;
    std::vector<RowCoder> coders;
    for (int plane : {0, 2, 1})
        for (int y = 0; y < source.planes[plane].height; y += 8) {
            rows.push_back({plane, y});
            coders.emplace_back(source.planes[plane], last_.planes[plane], next_.planes[plane], quant_, key_,
                                motion_[plane].data());
        }
    std::atomic<size_t> taken{0};
    const auto work = [&] {
        for (size_t i; (i = taken++) < rows.size();) coders[i].run(rows[i].y);
    };
    std::vector<std::thread> helpers;
    for (unsigned i = 2; i < std::thread::hardware_concurrency(); ++i) helpers.emplace_back(work);
    work();
    for (std::thread &helper : helpers) helper.join();

    BitWriter out, luma;
    PlaneBundles planes[3];
    for (size_t i = 0; i < rows.size(); ++i) planes[rows[i].plane].add_row(coders[i].bundles, coders[i].coefficients);
    planes[0].write(luma, source.planes[0].width);
    out.put(static_cast<uint32_t>(4 * (luma.words().size() + 1)), 32);
    out.append(luma);
    for (int plane : {2, 1}) planes[plane].write(out, source.planes[plane].width);
    std::swap(last_, next_);
    key_ = false;
    return out.words();
}

}  // namespace bink
