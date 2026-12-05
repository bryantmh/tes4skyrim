#include "hkx_layout.h"

#include <cstring>
#include <map>

namespace tesruntime {

namespace {

#include "hkx_layouts.inc"

const std::map<std::string, const HkClass*>& Index() {
    static const std::map<std::string, const HkClass*> index = [] {
        std::map<std::string, const HkClass*> m;
        for (const HkClass& c : kClasses) m[c.name] = &c;
        return m;
    }();
    return index;
}

std::uint32_t ScalarSize(HkType t, const char* cls) {
    switch (t) {
        case HkType::TYPE_BOOL: case HkType::TYPE_CHAR: case HkType::TYPE_INT8:
        case HkType::TYPE_UINT8: return 1;
        case HkType::TYPE_INT16: case HkType::TYPE_UINT16: case HkType::TYPE_HALF: return 2;
        case HkType::TYPE_INT32: case HkType::TYPE_UINT32: case HkType::TYPE_REAL: return 4;
        case HkType::TYPE_INT64: case HkType::TYPE_UINT64: case HkType::TYPE_ULONG:
        case HkType::TYPE_POINTER: case HkType::TYPE_CSTRING: case HkType::TYPE_STRINGPTR:
        case HkType::TYPE_FUNCTIONPOINTER: return 8;
        case HkType::TYPE_VECTOR4: case HkType::TYPE_QUATERNION: return 16;
        case HkType::TYPE_MATRIX3: case HkType::TYPE_ROTATION: return 48;
        case HkType::TYPE_QSTRANSFORM: return 48;
        case HkType::TYPE_MATRIX4: case HkType::TYPE_TRANSFORM: return 64;
        case HkType::TYPE_ARRAY: return 16;
        case HkType::TYPE_STRUCT: {
            const HkClass* c = FindHkClass(cls);
            return c ? c->size : 0;
        }
        default: return 0;
    }
}

}  // namespace

const HkClass* FindHkClass(const std::string& name) {
    auto it = Index().find(name);
    return it == Index().end() ? nullptr : it->second;
}

const HkMember* FindHkMember(const HkClass* cls, const std::string& member) {
    for (; cls; cls = *cls->parent ? FindHkClass(cls->parent) : nullptr) {
        for (std::uint16_t i = 0; i < cls->count; ++i)
            if (member == cls->members[i].name) return &cls->members[i];
    }
    return nullptr;
}

void ForEachHkMember(const HkClass* cls, const std::function<void(const HkMember&)>& fn) {
    if (!cls) return;
    if (*cls->parent) ForEachHkMember(FindHkClass(cls->parent), fn);
    for (std::uint16_t i = 0; i < cls->count; ++i) fn(cls->members[i]);
}

std::uint32_t HkElementSize(const HkMember& m) {
    if (m.type == HkType::TYPE_ARRAY) return ScalarSize(m.subtype, m.cls);
    if (m.type == HkType::TYPE_ENUM || m.type == HkType::TYPE_FLAGS) return ScalarSize(m.subtype, "");
    return ScalarSize(m.type, m.cls);
}

}  // namespace tesruntime
