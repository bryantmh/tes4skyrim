// The rows of the stats window's Statistics tab and of Skyrim's own statistics
// page (journal_stats.cpp): the birthsign chosen and Morrowind's
// reputation, then each converted game's bounty per realm, Fame, Infamy, the
// general statistics Skyrim does not keep and the rows of the game's own
// statistics page, read from what stats.txt names.
// See: docs/commentary/morrowind_runtime.md#statistics-tab

#pragma once

#include <string>
#include <vector>

#include "script_tables.h"

namespace tesruntime::mw {

// One line of the tab: a heading (no value), a name with its value, or blank.
struct StatisticRow {
    std::string name;
    std::string value;
    bool heading = false;
    // The crime realm whose bounty the row shows; "" for any other row.
    std::string realm;
    // What others think of the player: reputation, fame or infamy.
    bool standing = false;
};

// One converted game's rows under its heading.
struct StatisticGame {
    std::string title;
    std::vector<StatisticRow> rows;
};

// A faction the player belongs to: its rank by name and 0-based number, and
// its FACT (null when the plugin has none).
struct FactionStanding {
    std::string name;
    std::string rankName;
    int rank = 0;
    const FactionDef* def = nullptr;
    // The title of the game it is in.
    std::string game;
};

// Each loaded game with a row to show, masters first.
std::vector<StatisticGame> StatisticGames();

// The class and birthsign, each once one is chosen.
std::vector<StatisticRow> IdentityRows();

// Karma, in a game that keeps it.
std::vector<StatisticRow> KarmaRows();

std::vector<FactionStanding> PlayerFactions();

// Every row, in order. Game thread: the globals are read in place.
std::vector<StatisticRow> StatisticRows();

// The chosen class as its menu spells it, a custom one capitalized.
std::string ChosenClassText();

}  // namespace tesruntime::mw
