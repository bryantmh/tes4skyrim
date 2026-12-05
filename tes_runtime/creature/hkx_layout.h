// The 64-bit Havok class layouts CreatureRuntime reads and writes packfile
// objects with: one entry per class (signature, size, parent) and one per
// member (type, element type, member class, byte offset). The table is
// generated from the HKX2 class library by tools/generators/hkx_class_layouts.py.
// See: docs/commentary/tes_runtime_behavior_patches.md#class-layouts

#pragma once

#include <cstdint>
#include <functional>
#include <string>

namespace tesruntime {

enum class HkType : std::uint8_t {
    TYPE_VOID, TYPE_BOOL, TYPE_CHAR, TYPE_INT8, TYPE_UINT8, TYPE_INT16, TYPE_UINT16,
    TYPE_INT32, TYPE_UINT32, TYPE_INT64, TYPE_UINT64, TYPE_REAL, TYPE_VECTOR4,
    TYPE_QUATERNION, TYPE_MATRIX3, TYPE_ROTATION, TYPE_QSTRANSFORM, TYPE_MATRIX4,
    TYPE_TRANSFORM, TYPE_ZERO, TYPE_POINTER, TYPE_FUNCTIONPOINTER, TYPE_ARRAY,
    TYPE_INPLACEARRAY, TYPE_ENUM, TYPE_STRUCT, TYPE_SIMPLEARRAY, TYPE_HOMOGENEOUSARRAY,
    TYPE_VARIANT, TYPE_CSTRING, TYPE_ULONG, TYPE_FLAGS, TYPE_HALF, TYPE_STRINGPTR,
    TYPE_RELARRAY, TYPE_MAX,
};

struct HkMember {
    const char*   name;
    HkType        type;
    HkType        subtype;   // element type of an array or pointer, storage of an enum
    const char*   cls;       // struct, pointee or element class; "" when none
    std::uint16_t offset;    // from the start of the object
    std::uint16_t arrSize;   // a fixed C array's length; 0 otherwise
    bool          ignored;   // SERIALIZE_IGNORED: runtime state, never in a file
};

struct HkClass {
    const char*     name;
    std::uint32_t   signature;
    std::uint32_t   size;
    const char*     parent;  // "" for a root class
    const HkMember* members; // this class's own members only
    std::uint16_t   count;
};

// The class named `name`, or null when the table does not hold it.
const HkClass* FindHkClass(const std::string& name);

// `member` of `cls` or of one of its parents, or null.
const HkMember* FindHkMember(const HkClass* cls, const std::string& member);

// Every member of `cls`, parents first.
void ForEachHkMember(const HkClass* cls, const std::function<void(const HkMember&)>& fn);

// The byte size one element of `m` (an array or a fixed C array) occupies.
std::uint32_t HkElementSize(const HkMember& m);

}  // namespace tesruntime
