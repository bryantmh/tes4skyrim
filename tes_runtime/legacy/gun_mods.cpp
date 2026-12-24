#include "gun_mods.h"

#include <algorithm>
#include <cstdint>
#include <vector>

#include "addresses.h"
#include "condition.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "inventory_use.h"
#include "log.h"

namespace tesruntime {

namespace {

using condition::Carried;
using mw::PapyrusVm;
using mw::gamecalls::Notify;

struct Swap {
    void* kit;
    void* gun;
    void* modded;
};
std::vector<GunModRow> g_rows;
std::vector<Swap> g_swaps;

using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool lock, bool silent);
using AddFn = void (*)(void* ref, void* form, int count, bool silent, std::uint32_t stack, void* vm);
EquipFn g_equip = nullptr;
AddFn g_add = nullptr;

// The carried gun `form`: the one in hand, else the most worn, else none.
Carried CarriedGun(void* player, void* form) {
    Carried best;
    for (const Carried& item : condition::CarriedWeapons(player)) {
        if (item.form != form) continue;
        if (item.worn) return item;
        if (!best.form || item.condition < best.condition) best = item;
    }
    if (!best.form && condition::CountOf(player, form) > 0) best.form = form;
    return best;
}

// What `kit` can go on: a gun in hand before one in the pack.
const Swap* Choose(void* player, void* kit, Carried* gun) {
    const Swap* chosen = nullptr;
    for (const Swap& swap : g_swaps) {
        if (swap.kit != kit) continue;
        const Carried carried = CarriedGun(player, swap.gun);
        if (!carried.form || (chosen && !carried.worn)) continue;
        chosen = &swap;
        *gun = carried;
        if (carried.worn) break;
    }
    return chosen;
}

// The kit and the plain gun go, the modded one comes in the same condition and, if the plain one was held, to hand.
// The add is the worker under ObjectReference.AddItem: the native itself is queued, and Actor.EquipItem adds a gun
// of its own when the player has none yet.
void FitKit(void* player, const Swap& swap, const Carried& gun) {
    condition::Remove(player, swap.gun, gun.list);
    condition::Remove(player, swap.kit, nullptr);
    g_add(player, swap.modded, 1, true, 0, PapyrusVm());
    for (const Carried& item : condition::CarriedWeapons(player)) {
        if (item.form != swap.modded || item.list || gun.condition >= 1.0f) continue;
        condition::SetCondition(player, item, gun.condition);
        break;
    }
    if (gun.worn) g_equip(PapyrusVm(), 0, player, swap.modded, false, true);
    Log("mods: kit %p makes gun %p into %p at %.3f", swap.kit, swap.gun, swap.modded, gun.condition);
}

struct FitTask : TaskDelegate {
    void* kit;
    explicit FitTask(void* k) : kit(k) {}
    void Run() override {
        void* player = mw::gamecalls::PlayerRef();
        Carried gun;
        const Swap* swap = player ? Choose(player, kit, &gun) : nullptr;
        if (!swap) {
            Notify("You carry no weapon this fits.");
            return;
        }
        FitKit(player, *swap, gun);
        Carried fitted;
        fitted.form = swap->modded;
        Notify(condition::ItemName(fitted));
    }
    void Dispose() override { delete this; }
};

bool UseKit(void* form) {
    for (const Swap& swap : g_swaps) {
        if (swap.kit != form) continue;
        LeaveInventory();
        RunOnMainThread(new FitTask(form));
        return true;
    }
    return false;
}

}  // namespace

void AddGunModRow(GunModRow row) { g_rows.push_back(std::move(row)); }

void InstallGunMods() {
    for (const GunModRow& row : g_rows) {
        const Swap swap{FormFromFile(row.kit, row.kitFile), FormFromFile(row.gun, row.gunFile),
                        FormFromFile(row.modded, row.moddedFile)};
        if (swap.kit && swap.gun && swap.modded) g_swaps.push_back(swap);
    }
    Log("mods: %zu of %zu kit fittings resolved", g_swaps.size(), g_rows.size());
    if (g_swaps.empty()) return;
    g_equip = reinterpret_cast<EquipFn>(Resolve("Actor.EquipItem", mw::ids::kActorEquipItem, nullptr));
    g_add = reinterpret_cast<AddFn>(Resolve("ObjectReference AddItem worker", mw::ids::kRefAddForm, nullptr));
    if (g_equip && g_add) OnInventoryUse(UseKit);
}

bool IsModded(void* gun) {
    return std::any_of(g_swaps.begin(), g_swaps.end(), [gun](const auto& swap) { return swap.modded == gun; });
}

}  // namespace tesruntime
