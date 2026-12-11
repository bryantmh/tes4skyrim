#include "gun_holster.h"

#include <cstdint>
#include <memory>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "fire.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

// (unused, TESObjectWEAP*, draw, the actor's 3D root, left hand) (0x69f780 on
// 1.6.1170): moves every child of the sheath node to the hand node on a draw,
// back on a sheathe; the weapon's anim type (+0x19d) picks both names.
using MoveWeaponFn = void (*)(void* unused, void* weapon, bool draw, void* root, bool left);
// The sheath node name (a BSFixedString*) of an anim type (0x283020 on 1.6.1170).
using SheathNameFn = const void* (*)(int type);

using ObjectByNameFn = void* (*)(void* root, const void* name, bool recurse);

MoveWeaponFn g_origMove = nullptr;
SheathNameFn g_origSheath = nullptr;
ObjectByNameFn g_objectByName = nullptr;
std::unordered_map<void*, std::unique_ptr<FixedString>> g_holsters;
// The holster of the gun being drawn or sheathed on this thread; null otherwise.
thread_local const FixedString* t_holster = nullptr;

const void* SheathNameHook(int type) {
    return t_holster ? &t_holster->ptr : g_origSheath(type);
}

void MoveWeaponHook(void* unused, void* weapon, bool draw, void* root, bool left) {
    const auto it = left ? g_holsters.end() : g_holsters.find(weapon);
    t_holster = it != g_holsters.end() ? it->second.get() : nullptr;
    if (t_holster && draw && root && g_objectByName) {
        ShowChildren(g_objectByName(root, &t_holster->ptr, true), true);
    }
    g_origMove(unused, weapon, draw, root, left);
    t_holster = nullptr;
}

}  // namespace

bool InstallGunHolster() {
    const std::uintptr_t move = Resolve("weapon draw/sheathe move", ids::kWeaponMoveModel, nullptr);
    const std::uintptr_t sheath = Resolve("weapon sheath node name", ids::kWeaponSheathName, nullptr);
    if (!move || !sheath) {
        Log("holster: an address is unresolved; guns holster only on their type's node");
        return false;
    }
    g_origMove = reinterpret_cast<MoveWeaponFn>(move);
    g_origSheath = reinterpret_cast<SheathNameFn>(sheath);
    g_objectByName = reinterpret_cast<ObjectByNameFn>(Resolve("NiAVObject::GetObjectByName", ids::kObjectByName, nullptr));
    const int moves = PatchAllCalls(move, reinterpret_cast<void*>(&MoveWeaponHook), "weapon draw/sheathe move");
    const int names = PatchAllCalls(sheath, reinterpret_cast<void*>(&SheathNameHook), "weapon sheath node name");
    Log("holster: %d draw/sheathe and %d sheath-name call(s) patched", moves, names);
    return moves > 0 && names > 0;
}

void RegisterGunHolster(void* weapon, const std::string& node) {
    if (!node.empty()) g_holsters[weapon].reset(new FixedString(node.c_str()));
}

}  // namespace tesruntime
