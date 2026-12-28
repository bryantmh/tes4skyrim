// Bink 1 (revision i) encoding: one video packet per picture, one audio block per transform.
// See: docs/commentary/asset_convert_redguard_movies.md#bink-encoder
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace bink {

// Bits packed from the lowest one up, into little-endian 32-bit words.
class BitWriter {
public:
    void put(uint32_t value, int bits)
    {
        pending_ |= static_cast<uint64_t>(value) << held_;
        held_ += bits;
        if (held_ >= 32) {
            words_.push_back(static_cast<uint32_t>(pending_));
            pending_ >>= 32;
            held_ -= 32;
        }
    }
    void align()
    {
        if (held_) put(0, 32 - held_);
    }
    void append(const BitWriter &other)
    {
        for (uint32_t word : other.words_) put(word, 32);
        if (other.held_) put(static_cast<uint32_t>(other.pending_), other.held_);
    }
    const std::vector<uint32_t> &words() const { return words_; }

private:
    std::vector<uint32_t> words_;
    uint64_t pending_ = 0;
    int held_ = 0;
};

// One 8-bit plane; width and height are multiples of 8.
struct Plane {
    Plane(int w, int h) : width(w), height(h), px(static_cast<size_t>(w) * h) {}
    uint8_t *at(int x, int y) { return px.data() + static_cast<size_t>(y) * width + x; }
    const uint8_t *at(int x, int y) const { return px.data() + static_cast<size_t>(y) * width + x; }
    int width, height;
    std::vector<uint8_t> px;
};

// Y, U and V of one 4:2:0 picture.
struct Picture {
    Picture(int w, int h) : planes{Plane(w, h), Plane(w / 2, h / 2), Plane(w / 2, h / 2)} {}
    Plane planes[3];
};

// Encodes pictures in order; each one is predicted from the last as the player will have decoded it.
class VideoEncoder {
public:
    // `quant` is the quantizer, 0 (finest) to 15; width and height are multiples of 16.
    VideoEncoder(int width, int height, int quant);
    std::vector<uint32_t> encode(const Picture &source);
    int width() const { return last_.planes[0].width; }
    int height() const { return last_.planes[0].height; }

private:
    Picture last_, next_;
    std::vector<int16_t> motion_[3];    // a (mx, my) pair per block of the last picture
    int quant_;
    bool key_ = true;                   // the first picture may not refer to another
};

// Interleaved 16-bit samples as Bink DCT audio blocks, each holding `block_samples(rate)` per channel.
std::vector<std::vector<uint32_t>> encode_audio(const int16_t *pcm, size_t samples, int rate, int channels);

// Samples per channel a block adds to the track: the transform size less its 1/16 overlap.
int block_samples(int rate);

}  // namespace bink
