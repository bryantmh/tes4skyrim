// Repairing weapons: what the player can mend with the tools, spares and parts
// carried, or buy from a seller, as rows for the window (repair_menu.cpp).
// See: docs/commentary/tes_runtime_condition.md#what-repairs-what

#pragma once

#include <string>
#include <vector>

#include "condition.h"
#include "skse_abi.h"

namespace tesruntime::repair {

// One line of the window: a worn weapon and one way to mend it.
struct Row {
    condition::Carried item;
    std::string name;
    // What mends it, or the seller's price; `ready` is false when it is only what is missing.
    std::string means;
    bool ready = false;
    int price = 0;
    void* tool = nullptr;       // the hammer or part spent
    condition::Carried spare;   // or the weapon taken apart
};

// Who repairs: the player, or the reference `seller` at `skill`.
struct Session {
    std::uint32_t seller = 0;
    float skill = 0.0f;
};

// The player's own Repair (Fallout), Armorer or Smithing.
float PlayerSkill(const condition::Kind& kind);

// `seller`'s own skill, for one who names none.
float SellerSkill(void* seller);

// Every worn weapon the player carries, the most worn first. Game thread.
std::vector<Row> Rows(const Session& session);

// Does `row`: spends the tool, spare or gold and mends the weapon. Game thread.
void Do(const Session& session, const Row& row);

// The line under the list: the player's gold, or what `row` spends.
std::string Footer(const Session& session, const Row* row);

// The co-save: how many uses are left in the hammer in use, per tool form.
void Save(SKSESerializationInterface* intfc);
bool LoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                const std::string& body);
void Revert();

// The window. repair_menu.cpp.
bool InstallMenu(SKSEMessagingInterface* messaging);
void Open(const Session& session);
bool Pick(const std::string& name);

}  // namespace tesruntime::repair
