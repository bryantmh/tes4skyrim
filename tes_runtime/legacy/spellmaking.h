// Making spells: the effects the player can use, and the blank spells of
// LegacyRuntime.esp a finished one is written into.
// See: docs/commentary/tes_runtime_spellmaking.md

#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "skse_abi.h"
#include "spellmaking_math.h"

namespace tesruntime::spellmaking {

// The most effects one spell holds, and the spells there can be. LegacyRuntime.esp has two blank ones for each
// (tools/release/spell_slots.py): the spell, and `kSlots` further on the one its Self effects are cast by.
constexpr int kMaxParts = 8;
constexpr std::uint32_t kFirstSlot = 0x900;
constexpr int kSlots = 128;

// Casting types and deliveries, as the engine numbers them.
enum Cast { kConstant = 0, kFireAndForget = 1, kConcentration = 2 };
enum Delivery { kSelf = 0, kContact = 1, kAimed = 2, kTargetActor = 3, kTargetLocation = 4 };

// One way to cast an effect: its MGEF, and the one with the area burst when it has its own.
struct Range {
    int cast = kFireAndForget;
    int delivery = kSelf;
    void* effect = nullptr;
    void* burst = nullptr;
    Pricing pricing;
    // The magnitude written when the effect takes none: Silence and Reanimate take everything.
    float amount = 0.0f;
};

// An effect on one attribute or skill; `name` is empty for an effect that has none.
struct Stat {
    std::string name;
    std::vector<Range> ranges;
};

// One line of the list. `key` is the source effect's EditorID, empty for Skyrim's own.
struct Row {
    std::string name, source, label, key;
    std::vector<Stat> stats;
};

// One effect of a spell being made. It holds its own copy of the row.
struct Part {
    Row row;
    int stat = 0, range = 0;
    Numbers numbers;

    const Stat& ChosenStat() const { return row.stats[static_cast<std::size_t>(stat)]; }
    const Range& Chosen() const { return ChosenStat().ranges[static_cast<std::size_t>(range)]; }
    float Cost() const;
    // What it does, in a sentence or two; empty when neither the game nor its numbers say.
    std::string About() const;
    // The effect's name, with its attribute or skill.
    std::string Name() const;
};

// A spell's cost, and the school its dearest effect belongs to (a Skyrim actor value name, may be empty).
struct Quote {
    float cost = 0.0f;
    int skill = 0;
    std::string school;
    int gold = 0;
};

// Who makes the spell: an NPC, whose barter prices it, or nobody (an altar).
struct Seller {
    std::string id;
    std::uint32_t ref = 0;
};

// A spell made earlier, by its slot.
struct Made {
    int slot = 0;
    std::string name;
};

// The effects the player can use now, in name order. Game thread.
std::vector<Row> KnownEffects();

// What a converted effect costs in its own game, or null for any other effect.
const Pricing* PricingOf(void* effect);

// Game thread.
Quote PriceOf(const std::vector<Part>& parts, const Seller& seller);

// Pays for the spell, writes it and teaches it. The reason it could not, or empty. Game thread.
std::string Make(const std::string& name, const std::vector<Part>& parts, const Seller& seller);

// The spells made so far, and forgetting one. Game thread.
std::vector<Made> MadeSpells();
void Forget(int slot);

// The window. spellmaking_menu.cpp.
bool InstallMenu(SKSEMessagingInterface* messaging);
void Open(const Seller& seller);

}  // namespace tesruntime::spellmaking
