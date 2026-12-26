// The per-plane value streams ("bundles") of Bink video and the Huffman trees they are coded with.
#pragma once

#include <vector>

#include "bink.h"

namespace bink {

// One of the 16 fixed code tables with its symbols reordered; built for a histogram.
class SymbolTree {
public:
    explicit SymbolTree(const int (&counts)[16]);
    void write_header(BitWriter &out) const;
    void put(BitWriter &out, int symbol) const;

private:
    int cost(const int (&counts)[16], int table) const;
    int table_ = 0;
    int listed_ = 0;       // symbols named one by one; 0 when the order is written as merges
    int place_[16];        // symbol -> its position in the order
};

// The values of one kind, row by row, and how each row's chunk is written.
struct Bundle {
    std::vector<int> values;
    std::vector<size_t> row_end;
    void add_row(const Bundle &row)
    {
        values.insert(values.end(), row.values.begin(), row.values.end());
        row_end.push_back(values.size());
    }
};

// Walks a bundle's rows as the player buffers them: it reads a chunk whenever its buffer is empty, and a chunk of
// length 0 closes the bundle for the rest of the plane.
class ChunkCursor {
public:
    explicit ChunkCursor(const Bundle &bundle) : bundle_(bundle) {}
    // Whether a chunk is read at the start of `row`; it is values [begin, end), empty to close the bundle.
    bool next(size_t row, size_t &begin, size_t &end);

private:
    const Bundle &bundle_;
    size_t sent_ = 0;
    bool closed_ = false;
};

// What the blocks of one plane need, written out in the player's reading order.
struct PlaneBundles {
    Bundle types, colors, x_offsets, y_offsets, intra_dc, inter_dc;
    std::vector<BitWriter> coefficients;    // the bits written in block order, per row
    void add_row(const PlaneBundles &row, const BitWriter &coefs);
    void write(BitWriter &out, int plane_width) const;
};

}  // namespace bink
