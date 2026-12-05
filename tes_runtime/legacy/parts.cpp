#include "parts.h"

#include <cstdint>
#include <memory>
#include <string_view>

#include "addresses.h"
#include "engine.h"
#include "gamebryo_sequence.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using ObjectByNameFn = void* (*)(void* root, void** name, bool recurse);

ObjectByNameFn g_objectByName = nullptr;
std::unique_ptr<FixedString> g_weaponNode;
// The converter's FIRST_PERSON_PART_SUFFIX (gun_vocabulary_falloutnv.py): a first-person clip's part event.
constexpr std::string_view kFirstPersonSuffix = "_1st";

// Starts `tag` on every managed NiNode under the WEAPON bone (the attached
// weapon's root and, one level down, its parts); geometry is skipped.
int PlayUnder(void* object, void* tag, int depth) {
    void* node = object ? VCall<void* (*)(void*)>(object, kVtAsNode)(object) : nullptr;
    if (!node || depth > 2) return 0;
    int n = 0;
    void* manager = sequence::ManagerOf(node);
    if (void* seq = sequence::Named(manager, tag)) {
        // A clamped sequence stays active at its end; left on, every clip played since the draw blends in.
        // (docs/commentary/asset_convert_falloutnv.md#gun-part-views)
        sequence::StopAll(manager);
        sequence::Play(seq);
        ++n;
    }
    void* kids = At<void*>(node, kNodeChildren);
    const std::uint16_t count = At<std::uint16_t>(node, kNodeChildCount);
    for (std::uint16_t i = 0; kids && i < count; ++i) {
        n += PlayUnder(At<void*>(kids, i * sizeof(void*)), tag, depth + 1);
    }
    return n;
}

}  // namespace

bool InstallParts() {
    const std::uintptr_t byName = Resolve("NiAVObject::GetObjectByName", ids::kObjectByName, nullptr);
    if (!sequence::Install() || !byName) return false;
    g_objectByName = reinterpret_cast<ObjectByNameFn>(byName);
    g_weaponNode.reset(new FixedString("WEAPON"));
    return true;
}

int PlayPartSequence(void* actor, void* tag) {
    if (!g_objectByName || !actor || !tag) return 0;
    const std::string_view name(static_cast<const char*>(tag));
    const bool firstPerson = name.size() > kFirstPersonSuffix.size() &&
                             name.substr(name.size() - kFirstPersonSuffix.size()) == kFirstPersonSuffix;
    void* root = firstPerson ? VCall<void* (*)(void*, bool)>(actor, kVtGet3DFirstPerson)(actor, true)
                             : VCall<void* (*)(void*)>(actor, kVtGet3D)(actor);
    return root ? PlayUnder(g_objectByName(root, &g_weaponNode->ptr, true), tag, 0) : 0;
}

}  // namespace tesruntime
