// Writes each value stream of a plane: tree headers first, then one chunk per block row.
#include "bundles.h"

#include <algorithm>
#include <cstdlib>
#include <numeric>
#include <utility>

#include "tables.h"

namespace bink {
namespace {

// Lengths of the four block-type symbols (12 to 15) that repeat the last type.
const int kTypeRuns[4] = {4, 8, 12, 32};

int magnitude_bits(int value)
{
    int bits = 0;
    for (value = std::abs(value); value; value >>= 1) ++bits;
    return bits;
}

// Bits of a chunk's length field for a row that holds up to `row_values` values.
int length_bits(int row_values)
{
    return magnitude_bits(row_values + 511);
}

bool all_equal(const std::vector<int> &v, size_t begin, size_t end)
{
    return std::all_of(v.begin() + begin, v.begin() + end, [&](int x) { return x == v[begin]; });
}

// A row's block types with repeats folded into run symbols.
std::vector<int> type_symbols(const std::vector<int> &types, size_t begin, size_t end)
{
    std::vector<int> out;
    int last = 0;
    for (size_t at = begin; at < end;) {
        size_t same = at;
        while (same < end && types[same] == last) ++same;
        int code = 3;
        while (code >= 0 && kTypeRuns[code] > static_cast<int>(same - at)) --code;
        if (code >= 0) {
            out.push_back(12 + code);
            at += kTypeRuns[code];
        } else {
            last = types[at++];
            out.push_back(last);
        }
    }
    return out;
}

// Calls `use(begin, end)` for each chunk of `bundle` that is coded value by value.
template <class Use>
void each_coded_chunk(const Bundle &bundle, Use use)
{
    ChunkCursor cursor(bundle);
    size_t begin, end;
    for (size_t row = 0; row < bundle.row_end.size(); ++row)
        if (cursor.next(row, begin, end) && end > begin && !all_equal(bundle.values, begin, end)) use(begin, end);
}

SymbolTree type_tree(const Bundle &types)
{
    int counts[16] = {};
    each_coded_chunk(types, [&](size_t begin, size_t end) {
        for (int s : type_symbols(types.values, begin, end)) ++counts[s];
    });
    return SymbolTree(counts);
}

SymbolTree motion_tree(const Bundle &offsets)
{
    int counts[16] = {};
    each_coded_chunk(offsets, [&](size_t begin, size_t end) {
        for (size_t i = begin; i < end; ++i) ++counts[std::abs(offsets.values[i])];
    });
    return SymbolTree(counts);
}

// The trees of the color stream: one for the high nibble after each high nibble, one for the low nibble.
struct ColorTrees {
    std::vector<SymbolTree> high;
    std::vector<SymbolTree> low;
};

ColorTrees color_trees(const Bundle &colors)
{
    int high[16][16] = {}, low[16] = {};
    int last = 0;
    for (int color : colors.values) {
        ++high[last][color >> 4];
        ++low[color & 15];
        last = color >> 4;
    }
    ColorTrees trees;
    for (auto &counts : high) trees.high.emplace_back(counts);
    trees.low.emplace_back(low);
    return trees;
}

void put_types(BitWriter &out, const SymbolTree &tree, const std::vector<int> &v, size_t begin, size_t end)
{
    const bool same = all_equal(v, begin, end);
    out.put(same, 1);
    if (same) out.put(v[begin], 4);
    else for (int s : type_symbols(v, begin, end)) tree.put(out, s);
}

void put_motion(BitWriter &out, const SymbolTree &tree, const std::vector<int> &v, size_t begin, size_t end)
{
    const bool same = all_equal(v, begin, end);
    out.put(same, 1);
    for (size_t i = begin; i < (same ? begin + 1 : end); ++i) {
        if (same) out.put(std::abs(v[i]), 4);
        else tree.put(out, std::abs(v[i]));
        if (v[i]) out.put(v[i] < 0, 1);
    }
}

// DC levels: the first as it is, the rest as differences in groups of eight that share a width.
void put_dcs(BitWriter &out, const std::vector<int> &v, size_t begin, size_t end, bool with_sign)
{
    out.put(std::abs(v[begin]), with_sign ? 10 : 11);
    if (with_sign && v[begin]) out.put(v[begin] < 0, 1);
    for (size_t i = begin + 1; i < end; i += 8) {
        const size_t stop = std::min(i + 8, end);
        int width = 0;
        for (size_t k = i; k < stop; ++k) width = std::max(width, magnitude_bits(v[k] - v[k - 1]));
        out.put(width, 4);
        for (size_t k = i; width && k < stop; ++k) {
            const int delta = v[k] - v[k - 1];
            out.put(std::abs(delta), width);
            if (delta) out.put(delta < 0, 1);
        }
    }
}

}  // namespace

SymbolTree::SymbolTree(const int (&counts)[16])
{
    std::iota(place_, place_ + 16, 0);
    int best = cost(counts, 0);
    int by_count[16];
    std::iota(by_count, by_count + 16, 0);
    std::stable_sort(by_count, by_count + 16, [&](int a, int b) { return counts[a] > counts[b]; });
    SymbolTree trial = *this, chosen = *this;
    for (trial.listed_ = 0; trial.listed_ <= 8; ++trial.listed_) {
        const int sorted = trial.listed_ ? trial.listed_ : 16;
        int next = sorted;
        std::fill(trial.place_, trial.place_ + 16, -1);
        for (int i = 0; i < sorted; ++i) trial.place_[by_count[i]] = i;
        for (int &place : trial.place_)
            if (place < 0) place = next++;
        for (trial.table_ = 1; trial.table_ < 16; ++trial.table_) {
            const int bits = trial.cost(counts, trial.table_);
            if (bits < best) {
                best = bits;
                chosen = trial;
            }
        }
    }
    *this = chosen;
}

int SymbolTree::cost(const int (&counts)[16], int table) const
{
    int bits = !table ? 4 : listed_ ? 8 + 4 * listed_ : 56;
    for (int s = 0; s < 16; ++s) bits += counts[s] * kTreeLens[table][place_[s]];
    return bits;
}

void SymbolTree::write_header(BitWriter &out) const
{
    out.put(table_, 4);
    if (!table_) return;
    out.put(listed_ > 0, 1);
    if (listed_) {
        out.put(listed_ - 1, 3);
        for (int i = 0; i < listed_; ++i)
            out.put(static_cast<uint32_t>(std::find(place_, place_ + 16, i) - place_), 4);
        return;
    }
    out.put(3, 2);
    int from[16], to[16];
    std::iota(from, from + 16, 0);
    for (int size = 1; size < 16; size <<= 1) {
        for (int t = 0; t < 16; t += 2 * size) {
            int a = t, b = t + size, at = t;
            while (a < t + size && b < t + 2 * size) {
                const bool second = place_[from[b]] < place_[from[a]];
                out.put(second, 1);
                to[at++] = from[second ? b++ : a++];
            }
            while (a < t + size) to[at++] = from[a++];
            while (b < t + 2 * size) to[at++] = from[b++];
        }
        std::copy(to, to + 16, from);
    }
}

void SymbolTree::put(BitWriter &out, int symbol) const
{
    out.put(kTreeBits[table_][place_[symbol]], kTreeLens[table_][place_[symbol]]);
}

bool ChunkCursor::next(size_t row, size_t &begin, size_t &end)
{
    const size_t used = row ? bundle_.row_end[row - 1] : 0;
    if (closed_ || sent_ > used) return false;
    begin = end = sent_;
    while (row < bundle_.row_end.size() && end == begin) end = bundle_.row_end[row++];
    closed_ = end == begin;
    sent_ = end;
    return true;
}

void PlaneBundles::add_row(const PlaneBundles &row, const BitWriter &coefs)
{
    for (Bundle PlaneBundles::*b : {&PlaneBundles::types, &PlaneBundles::colors, &PlaneBundles::x_offsets,
                                    &PlaneBundles::y_offsets, &PlaneBundles::intra_dc, &PlaneBundles::inter_dc})
        (this->*b).add_row(row.*b);
    coefficients.push_back(coefs);
}

void PlaneBundles::write(BitWriter &out, int plane_width) const
{
    const int blocks = plane_width / 8, small = length_bits(blocks), closed = 0;
    const SymbolTree type = type_tree(types), x_tree = motion_tree(x_offsets), y_tree = motion_tree(y_offsets);
    const ColorTrees color = color_trees(colors);
    type.write_header(out);
    out.put(closed, 4);
    for (const SymbolTree &tree : color.high) tree.write_header(out);
    color.low[0].write_header(out);
    out.put(closed, 4);
    x_tree.write_header(out);
    y_tree.write_header(out);
    out.put(closed, 4);

    ChunkCursor type_at(types), color_at(colors), x_at(x_offsets), y_at(y_offsets), intra_at(intra_dc),
        inter_at(inter_dc);
    int high = 0;
    size_t begin, end;
    const auto chunk = [&](ChunkCursor &cursor, size_t row, int bits) {
        if (!cursor.next(row, begin, end)) return false;
        out.put(static_cast<uint32_t>(end - begin), bits);
        return end > begin;
    };
    for (size_t row = 0; row < types.row_end.size(); ++row) {
        if (chunk(type_at, row, small)) put_types(out, type, types.values, begin, end);
        if (!row) out.put(0, length_bits(blocks / 2));
        if (chunk(color_at, row, length_bits(blocks * 64))) {
            out.put(0, 1);
            for (size_t i = begin; i < end; ++i) {
                color.high[high].put(out, colors.values[i] >> 4);
                color.low[0].put(out, colors.values[i] & 15);
                high = colors.values[i] >> 4;
            }
        }
        if (!row) out.put(0, length_bits(blocks * 8));
        if (chunk(x_at, row, small)) put_motion(out, x_tree, x_offsets.values, begin, end);
        if (chunk(y_at, row, small)) put_motion(out, y_tree, y_offsets.values, begin, end);
        if (chunk(intra_at, row, small)) put_dcs(out, intra_dc.values, begin, end, false);
        if (chunk(inter_at, row, small)) put_dcs(out, inter_dc.values, begin, end, true);
        if (!row) out.put(0, length_bits(blocks * 48));
        out.append(coefficients[row]);
    }
    out.align();
}

}  // namespace bink
