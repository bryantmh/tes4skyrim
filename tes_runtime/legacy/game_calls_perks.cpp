#include "perk_calls.h"

#include <cstdint>
#include <cstring>

#include "activation.h"
#include "addresses.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "perk_trees.h"

namespace tesruntime::mw {

namespace {

using HasPerkFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* perk);
using AddPerkFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* perk);

HasPerkFn g_hasPerk = nullptr;
AddPerkFn g_addPerk = nullptr, g_removePerk = nullptr;

constexpr std::uint32_t kShieldSlot = 0x00000200;

// BGSPerk's name: TESFullName follows TESForm (0x20 bytes) on every build.
constexpr std::size_t kPerkName = 0x28;

// Second Skin's share per rank, and the two perks for going without: with nothing on the head,
// body, hands and feet, and with no shield either. perk_stars.py's texts give the same numbers.
constexpr float kSecondSkin = 0.20f;
constexpr float kUnencumbered = 1.25f;
constexpr float kEmptyHands = 1.20f;

bool Holds(const FormRef& ref) {
    void* player = gamecalls::PlayerRef();
    void* perk = player ? gamecalls::Form(&ref) : nullptr;
    return perk && g_hasPerk(PapyrusVm(), 0, player, perk);
}

// Gives the perk unless it is held already; 1 when given.
int Give(const FormRef& ref) {
    void* perk = gamecalls::Form(&ref);
    if (!perk || Holds(ref)) return 0;
    g_addPerk(PapyrusVm(), 0, gamecalls::PlayerRef(), perk);
    return 1;
}

}  // namespace

bool InstallPerkCalls() {
    g_hasPerk = gamecalls::Native<HasPerkFn>("Actor.HasPerk", ids::kActorHasPerk);
    g_addPerk = gamecalls::Native<AddPerkFn>("Actor.AddPerk", ids::kActorAddPerk);
    g_removePerk = gamecalls::Native<AddPerkFn>("Actor.RemovePerk", ids::kActorRemovePerk);
    return g_hasPerk && g_addPerk && g_removePerk;
}

int PerkRanksHeld(const std::string& star) {
    const auto found = PerkStars().find(star);
    if (!g_hasPerk || found == PerkStars().end()) return 0;
    int held = 0;
    for (const PerkRank& rank : found->second) {
        if (!Holds(rank.bought)) break;
        ++held;
    }
    return held;
}

bool PlayerIsWoman() { return Hooks().female && Hooks().female("player"); }

void NamePerksForPlayer() {
    for (const auto& [star, sexed] : SexedPerks()) {
        const auto found = PerkStars().find(star);
        if (found == PerkStars().end()) continue;
        const std::string& name = sexed.names[PlayerIsWoman() ? 1 : 0];
        for (const PerkRank& rank : found->second) {
            void* perk = gamecalls::Form(&rank.bought);
            const char* now = perk ? At<const char*>(perk, kPerkName) : nullptr;
            void* text = nullptr;
            if (!perk || name.empty() || (now && name == now) || !FixedString(&text, name.c_str())) continue;
            At<void*>(perk, kPerkName) = text;
        }
    }
}

void GiveGamePerks() {
    if (!g_addPerk || !gamecalls::PlayerRef()) return;
    int given = 0;
    const PerkFor sex = PlayerIsWoman() ? PerkFor::Woman : PerkFor::Man;
    for (const FormRef& ref : BasePerks()) given += Give(ref);
    for (const auto& [star, ranks] : PerkStars()) {
        for (const PerkRank& rank : ranks) {
            if (rank.games.empty() || !Holds(rank.bought)) continue;
            for (const GamePerk& perk : rank.games) {
                if (perk.whom == PerkFor::Anyone || perk.whom == sex) given += Give(perk.form);
            }
        }
    }
    if (given) Log("perks: %d of the loaded games' own perks given", given);
}

void TakeGamePerks(const std::vector<std::string>& stars) {
    int taken = 0;
    for (const std::string& star : stars) {
        const auto found = PerkStars().find(star);
        if (found == PerkStars().end()) continue;
        for (const PerkRank& rank : found->second) {
            if (rank.games.empty() || !Holds(rank.bought)) continue;
            for (const GamePerk& perk : rank.games) {
                if (!Holds(perk.form)) continue;
                g_removePerk(PapyrusVm(), 0, gamecalls::PlayerRef(), gamecalls::Form(&perk.form));
                ++taken;
            }
        }
    }
    Log("perks: %d of the loaded games' own perks taken back", taken);
}

void SetPerkGlobal(const std::string& row, float value) {
    void* global = gamecalls::Form(PerkForm(row));
    if (global) At<float>(global, ids::kOffGlobalValue) = value;
}

float UnarmoredPerkScale(std::uint32_t covered) {
    float scale = 1.0f + kSecondSkin * static_cast<float>(PerkRanksHeld("secondskin"));
    if (!(covered & ~kShieldSlot) && PerkRanksHeld("unencumbered")) scale *= kUnencumbered;
    if (!covered && PerkRanksHeld("emptyhands")) scale *= kEmptyHands;
    return scale;
}

}  // namespace tesruntime::mw
