// A 64-bit Havok packfile held for editing (hk_2010.2.0-r1, Skyrim SE).
//
// The __data__ section stays the bytes it was read as; everything added is
// appended after it, and the three relocation tables are kept as maps keyed
// by the address that holds the pointer, so moving an array is a range
// re-key. Write() lays the file out again with fresh section offsets.
// Format: .claude/skills/skyrim-creature-system/references/hkx_container.md
// See: docs/commentary/tes_runtime_behavior_patches.md#packfile-edits

#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "hkx_layout.h"

namespace tesruntime {

class Packfile {
public:
    // False (with `err`) unless `bytes` is a little-endian 64-bit packfile.
    bool Parse(const std::string& bytes, std::string* err);
    std::string Write() const;

    // --- reading ----------------------------------------------------------
    std::uint32_t Size() const { return static_cast<std::uint32_t>(data_.size()); }
    std::int32_t  I32(std::uint32_t at) const;
    std::uint8_t  U8(std::uint32_t at) const { return data_[at]; }
    std::int16_t  I16(std::uint32_t at) const;
    const std::uint8_t* Bytes(std::uint32_t at) const { return data_.data() + at; }

    // The object a pointer at `at` refers to; 0xFFFFFFFF when null.
    std::uint32_t Pointer(std::uint32_t at) const;
    // The C string a string pointer at `at` refers to ("" when null).
    std::string String(std::uint32_t at) const;
    // The start of an array's elements (0xFFFFFFFF when empty) and its size.
    std::uint32_t ArrayData(std::uint32_t at) const;
    std::int32_t  ArraySize(std::uint32_t at) const { return I32(at + 8); }

    // Every object: offset -> class name, in address order.
    const std::map<std::uint32_t, std::string>& Objects() const { return objects_; }
    const HkClass* ClassAt(std::uint32_t obj) const;
    // The byte offset of `member` in the object at `obj` (0xFFFFFFFF when unknown).
    std::uint32_t MemberAt(std::uint32_t obj, const char* member) const;
    // Every object of class `cls`.
    std::vector<std::uint32_t> OfClass(const std::string& cls) const;

    // --- writing ----------------------------------------------------------
    void SetI32(std::uint32_t at, std::int32_t v);
    void SetI16(std::uint32_t at, std::int16_t v);
    void SetU8(std::uint32_t at, std::uint8_t v) { data_[at] = v; }
    void SetF32(std::uint32_t at, float v);
    void SetPointer(std::uint32_t at, std::uint32_t target);  // 0xFFFFFFFF clears it
    void SetString(std::uint32_t at, const std::string& s);
    // `n` zero bytes at the end of the data, 16-aligned; their offset.
    std::uint32_t Append(std::uint32_t n);
    // A zeroed object of `cls` (its class name registered); its offset.
    std::uint32_t NewObject(const HkClass* cls);
    // Grows the array at `at` by `n` zeroed elements of `elem` bytes inserted
    // before element `index` (size = append); the offset of the first one.
    std::uint32_t ArrayInsert(std::uint32_t at, std::uint32_t elem, std::int32_t index, std::int32_t n);
    // Copies the relocations of [from, from+n) onto [to, to+n) (a template element).
    void CopyRelocations(std::uint32_t from, std::uint32_t to, std::uint32_t n);

    // Appends every byte of `other`'s data, with its relocations, at a new
    // offset; the offset. `redirect` maps an object of `other` to an offset
    // already in this file: pointers to it are bound there instead, and it
    // is not registered as an object. Objects in `skip` are not registered.
    std::uint32_t Absorb(const Packfile& other, const std::map<std::uint32_t, std::uint32_t>& redirect,
                         const std::vector<std::uint32_t>& skip);

private:
    struct Global { std::uint32_t section; std::uint32_t dst; };

    void RegisterClass(const std::string& name, std::uint32_t signature);
    // Every array of the object (or struct) of `cls` at `at` gets the
    // don't-deallocate capacity a file stores even for an empty array.
    void MarkEmptyArrays(std::uint32_t at, const HkClass* cls);
    void MoveRelocations(std::uint32_t from, std::uint32_t to, std::uint32_t n);

    std::string header_;                       // the 0x40 header bytes as read
    std::vector<std::pair<std::uint32_t, std::string>> classes_;  // (signature, name)
    std::vector<std::uint8_t> data_;
    std::map<std::uint32_t, std::uint32_t> local_;
    std::map<std::uint32_t, Global> global_;
    std::map<std::uint32_t, std::string> objects_;
};

}  // namespace tesruntime
