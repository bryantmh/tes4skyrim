// Bink DCT audio: each block is a DCT-II per channel, quantized per critical band.
#include "bink.h"
#include "tables.h"

#include <algorithm>
#include <cmath>
#include <complex>

namespace bink {
namespace {

using Complex = std::complex<double>;

const double kPi = 3.14159265358979323846;
// Natural log of the ratio between two neighboring entries of the quantizer table.
const double kStepLog = 0.15289164787221953823;
// Quantizer step as a share of the band's RMS level: about 25 dB of signal over noise.
const double kStepShare = 0.2;
// The scale of every coefficient, and of the first one besides, against the sum `dct` returns.
const double kAudioScale = 1.0, kAudioDcScale = 0.5;
const int kRuns[16] = {2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 32, 64};

int transform_size(int rate)
{
    return rate < 22050 ? 512 : rate < 44100 ? 1024 : 2048;
}

void fft(std::vector<Complex> &a)
{
    const size_t n = a.size();
    for (size_t i = 1, j = 0; i < n; ++i) {
        size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) std::swap(a[i], a[j]);
    }
    for (size_t len = 2; len <= n; len <<= 1) {
        const Complex step = std::polar(1.0, -2 * kPi / static_cast<double>(len));
        for (size_t i = 0; i < n; i += len) {
            Complex w = 1;
            for (size_t k = 0; k < len / 2; ++k, w *= step) {
                const Complex u = a[i + k], v = a[i + k + len / 2] * w;
                a[i + k] = u + v;
                a[i + k + len / 2] = u - v;
            }
        }
    }
}

// DCT-II: out[k] = sum of x[n] cos(pi k (2n + 1) / 2N).
std::vector<double> dct(const std::vector<double> &x)
{
    const size_t n = x.size();
    std::vector<Complex> a(n);
    for (size_t i = 0; i < n / 2; ++i) {
        a[i] = x[2 * i];
        a[n - 1 - i] = x[2 * i + 1];
    }
    fft(a);
    std::vector<double> out(n);
    for (size_t k = 0; k < n; ++k) out[k] = (a[k] * std::polar(1.0, -kPi * k / (2.0 * n))).real();
    return out;
}

// The first coefficient of every band, then the transform size, as the player derives them.
std::vector<int> band_edges(int rate, int size)
{
    const int half = (rate + 1) / 2;
    int count = 1;
    while (count < 25 && half > kCriticalFreqs[count - 1]) ++count;
    std::vector<int> edges{2};
    for (int i = 1; i < count; ++i) edges.push_back((kCriticalFreqs[i - 1] * size / half) & ~1);
    edges.push_back(size);
    return edges;
}

void put_float(BitWriter &out, double value)
{
    int power = 0;
    std::frexp(std::fabs(value), &power);
    power = std::clamp(power, 0, 31);
    const double mantissa = std::ldexp(std::fabs(value), 23 - power);
    out.put(power, 5);
    out.put(static_cast<uint32_t>(std::min(mantissa, 8388607.0)), 23);
    out.put(value < 0, 1);
}

int bit_width(int value)
{
    int bits = 0;
    for (; value; value >>= 1) ++bits;
    return bits;
}

// The longest run the format can state that fits in `groups`, as its code; -1 for a single group.
int run_code(int groups)
{
    int code = -1;
    while (code < 15 && kRuns[code + 1] <= groups) ++code;
    return code;
}

void put_levels(BitWriter &out, const std::vector<int> &levels)
{
    const int size = static_cast<int>(levels.size());
    std::vector<int> widths;
    for (int i = 2; i < size; i += 8) {
        int top = 0;
        for (int k = i; k < std::min(i + 8, size); ++k) top = std::max(top, std::abs(levels[k]));
        widths.push_back(bit_width(top));
    }
    for (size_t g = 0; g < widths.size();) {
        size_t end = g + 1;
        while (end < widths.size() && widths[end] == widths[g]) ++end;
        const int code = run_code(static_cast<int>(end - g));
        out.put(code >= 0, 1);
        if (code >= 0) out.put(code, 4);
        end = g + (code >= 0 ? kRuns[code] : 1);
        out.put(widths[g], 4);
        for (int k = 2 + 8 * static_cast<int>(g); widths[g] && k < std::min(2 + 8 * static_cast<int>(end), size); ++k) {
            out.put(std::abs(levels[k]), widths[g]);
            if (levels[k]) out.put(levels[k] < 0, 1);
        }
        g = end;
    }
}

void put_channel(BitWriter &out, const std::vector<double> &coefs, const std::vector<int> &edges)
{
    put_float(out, coefs[0]);
    put_float(out, coefs[1]);
    std::vector<int> levels(coefs.size());
    for (size_t band = 0; band + 1 < edges.size(); ++band) {
        double energy = 0;
        for (int k = edges[band]; k < edges[band + 1]; ++k) energy += coefs[k] * coefs[k];
        const double rms = std::sqrt(energy / std::max(1, edges[band + 1] - edges[band]));
        const int index = rms > 0 ? std::clamp(static_cast<int>(std::log(rms * kStepShare) / kStepLog), 0, 95) : 0;
        const double step = std::exp(index * kStepLog);
        for (int k = edges[band]; k < edges[band + 1]; ++k)
            levels[k] = std::clamp(static_cast<int>(std::lround(coefs[k] / step)), -32767, 32767);
        out.put(index, 8);
    }
    put_levels(out, levels);
}

}  // namespace

int block_samples(int rate)
{
    return transform_size(rate) * 15 / 16;
}

std::vector<std::vector<uint32_t>> encode_audio(const int16_t *pcm, size_t samples, int rate, int channels)
{
    const int size = transform_size(rate), step = block_samples(rate);
    const std::vector<int> edges = band_edges(rate, size);
    const double scale = kAudioScale / std::sqrt(static_cast<double>(size));
    std::vector<std::vector<uint32_t>> blocks;
    for (size_t start = 0; start < samples; start += step) {
        BitWriter out;
        out.put(0, 2);
        for (int ch = 0; ch < channels; ++ch) {
            std::vector<double> x(size);
            for (size_t n = 0; n < x.size() && start + n < samples; ++n) x[n] = pcm[(start + n) * channels + ch];
            std::vector<double> coefs = dct(x);
            for (double &c : coefs) c *= scale;
            coefs[0] *= kAudioDcScale;
            put_channel(out, coefs, edges);
        }
        out.align();
        blocks.push_back(out.words());
    }
    return blocks;
}

}  // namespace bink
