#include "gun_pair_ammo.h"

#include <atomic>
#include <cstring>

#include "addresses.h"
#include "condition_ui.h"
#include "custom_menu.h"
#include "engine.h"
#include "fire.h"
#include "gun_pair.h"
#include "ids.h"
#include "inventory_use.h"
#include "log.h"
#include "skse_abi.h"

namespace tesruntime {

namespace {

constexpr std::uint32_t kSaveRecord = 'PAMO';
constexpr std::uint32_t kSaveVersion = 1;
constexpr std::uint32_t kLeftSlot = 0x13f43;  // Skyrim.esm's EQUP LeftHand
constexpr int kRestoreTicks = 20;             // HUD ticks a loaded pair has to be whole again

// The left gun's round, and the last equipped one the right gun took.
std::atomic<void*> g_left{nullptr};
void* g_right = nullptr;
// Whether the item menus were asked for extended rows, which the marks are written on.
bool g_asked = false;
// The left gun of a loaded save, which the engine does not put back in the hand, and the ticks left to do it.
std::atomic<void*> g_gun{nullptr};
int g_wait = 0;

using EquipObjectFn = void (*)(void* manager, void* actor, void* item, void* extra, std::uint32_t count, void* slot,
                               bool queue, bool force, bool sounds, bool applyNow);
EquipObjectFn g_equipObject = nullptr;
void** g_equipManager = nullptr;

bool Takes(const std::vector<void*>* rounds, void* round) {
    if (!rounds || !round) return false;
    for (void* one : *rounds) {
        if (one == round) return true;
    }
    return false;
}

void ChooseLeft(void* round) {
    if (g_left.exchange(round) != round) Log("pair: the left gun takes round %p", round);
}

// Puts a loaded pair's left gun back in the hand. True while it is on its way, and its round is to be kept.
// See: docs/commentary/tes_runtime_guns.md#pair-load
bool RestoringPair(void* player) {
    void* gun = g_gun;
    if (!gun) return false;
    if (HoldsPair(player) || --g_wait <= 0) {
        g_gun = nullptr;
        return false;
    }
    void* slot = FormFromFile(kLeftSlot, "Skyrim.esm");
    const int needed = gun == HeldForm(player, false) ? 2 : 1;
    if (g_wait == kRestoreTicks / 2 && slot && !HeldForm(player, true) && CarriedRounds(player, gun) >= needed) {
        Log("pair: the save's left gun %p goes back in the hand", gun);
        g_equipObject(*g_equipManager, player, gun, nullptr, 1, slot, true, false, false, false);
    }
    return true;
}

// An inventory click on a round while a pair is held. Both hands are answered here: the engine ignores a click that
// names a hand on ammo, and its plain one would put away a round that is already equipped.
bool UseRound(void* form) {
    void* player = Player();
    if (!IsGunRound(form) || !HoldsPair(player)) return false;
    const bool left = Takes(HeldRounds(player, true), form), right = Takes(HeldRounds(player, false), form);
    if (!left && !right) return false;
    if (left && (!right || ClickedLeftHand())) {
        ChooseLeft(form);
    } else if (CurrentAmmo(player) != form) {
        Log("pair: the right gun takes round %p", form);
        EquipForm(player, form);
        return true;
    }
    RefreshInventory(player);
    return true;
}

}  // namespace

void* LeftRound(void* player, const std::vector<void*>& rounds) {
    void* chosen = g_left;
    if (Takes(&rounds, chosen) && CarriedRounds(player, chosen) > 0) return chosen;
    void* current = CurrentAmmo(player);
    void* found = Takes(&rounds, current) ? current : nullptr;
    for (std::size_t i = 0; !found && i < rounds.size(); ++i) {
        if (CarriedRounds(player, rounds[i]) > 0) found = rounds[i];
    }
    if (found) ChooseLeft(found);
    return found;
}

void KeepPairAmmo(void* player) {
    const std::vector<void*>* right = HeldRounds(player, false);
    if (!right || RestoringPair(player)) return;
    void* current = CurrentAmmo(player);
    const bool fits = Takes(right, current);
    if (HoldsPair(player)) {
        if (!g_asked) condition::AskForItemRows();
        g_asked = true;
        if (fits) {
            // The equip lands after the click that asked for it, and the marks follow what is equipped.
            if (g_right != current && EngineMenuOpen("InventoryMenu")) RefreshInventory(player);
            g_right = current;
        } else if (Takes(HeldRounds(player, true), current)) {
            ChooseLeft(current);
            if (Takes(right, g_right) && CarriedRounds(player, g_right) > 0) EquipForm(player, g_right);
        }
        return;
    }
    void* left = g_left.exchange(nullptr);
    if (!fits && Takes(right, left) && CarriedRounds(player, left) > 0) EquipForm(player, left);
}

int PairRoundState(void* form) {
    void* player = Player();
    if (!IsGunRound(form) || !HoldsPair(player)) return -1;
    const std::vector<void*>* rounds = HeldRounds(player, true);
    const bool left = rounds && LeftRound(player, *rounds) == form;
    const bool right = CurrentAmmo(player) == form && Takes(HeldRounds(player, false), form);
    return left ? (right ? 4 : 2) : (right ? 3 : 0);
}

bool InstallPairAmmo() {
    g_equipManager = reinterpret_cast<void**>(Resolve("ActorEquipManager singleton", ids::kPairEquipManager, nullptr));
    g_equipObject = reinterpret_cast<EquipObjectFn>(Resolve("ActorEquipManager::EquipObject", ids::kPairEquipObject, nullptr));
    return OnInventoryUse(UseRound);
}

void PairAmmoSave(SKSESerializationInterface* intfc) {
    void* player = Player();
    if (!HoldsPair(player)) return;
    void* round = g_left;
    const std::uint32_t ids[2] = {At<std::uint32_t>(HeldForm(player, true), kFormID),
                                  round ? At<std::uint32_t>(round, kFormID) : 0};
    intfc->WriteRecord(kSaveRecord, kSaveVersion, ids, sizeof(ids));
}

bool PairAmmoLoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, const std::string& body) {
    if (type != kSaveRecord) return false;
    std::uint32_t ids[2] = {}, now = 0;
    if (body.size() < sizeof(ids)) return true;
    std::memcpy(ids, body.data(), sizeof(ids));
    if (ids[1] && intfc->ResolveFormId(ids[1], &now)) g_left = g_api.lookupForm(now);
    g_wait = kRestoreTicks;
    if (g_equipObject && g_equipManager && intfc->ResolveFormId(ids[0], &now)) g_gun = g_api.lookupForm(now);
    return true;
}

void PairAmmoRevert() {
    g_left = nullptr;
    g_right = nullptr;
    g_gun = nullptr;
}

}  // namespace tesruntime
