#include "perk_trees.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

#include "log.h"
#include "store.h"

namespace tesruntime::mw {

namespace {

constexpr const char* kBought = "bought.";
constexpr const char* kCells = "cells.";
constexpr const char* kSexed = "sexed.";
constexpr std::size_t kMaxRanks = 10;

std::map<std::string, std::vector<PerkRank>> g_stars;
std::map<std::string, FormRef> g_forms;
std::vector<FormRef> g_base;
std::map<std::string, std::vector<FormRef>> g_perkForms;
std::map<std::string, std::vector<int>> g_cells;
std::map<std::string, SexedPerk> g_sexed;

// The rank `<star>.<rank>` names, made when new; null when malformed.
PerkRank* RankOf(const std::string& key) {
    const std::size_t dot = key.rfind('.');
    if (dot == std::string::npos || dot == 0) return nullptr;
    const std::size_t rank = static_cast<std::size_t>(std::atoi(key.c_str() + dot + 1));
    if (rank >= kMaxRanks) return nullptr;
    std::vector<PerkRank>& ranks = g_stars[key.substr(0, dot)];
    if (ranks.size() <= rank) ranks.resize(rank + 1);
    return &ranks[rank];
}

// Whose a game's perk is, as its row's third field says.
PerkFor WhomOf(const std::string& value) {
    const std::string whom = value.substr(value.rfind('|') + 1);
    return whom == "male" ? PerkFor::Man : whom == "female" ? PerkFor::Woman : PerkFor::Anyone;
}

// `a|b|1|2`; empty names when malformed.
SexedPerk ReadSexed(const std::string& value) {
    SexedPerk perk;
    const std::size_t first = value.find('|');
    const std::size_t second = first == std::string::npos ? first : value.find('|', first + 1);
    const std::size_t third = second == std::string::npos ? second : value.find('|', second + 1);
    if (third == std::string::npos) return perk;
    perk.names[0] = value.substr(0, first);
    perk.names[1] = value.substr(first + 1, second - first - 1);
    perk.cells[0] = std::atoi(value.c_str() + second + 1);
    perk.cells[1] = std::atoi(value.c_str() + third + 1);
    return perk;
}

std::vector<int> Numbers(const std::string& list) {
    std::vector<int> out;
    std::size_t at = 0;
    while (at < list.size()) {
        out.push_back(std::atoi(list.c_str() + at));
        const std::size_t comma = list.find(',', at);
        at = comma == std::string::npos ? list.size() : comma + 1;
    }
    return out;
}

}  // namespace

void LoadPerkRows(const std::string& path) {
    ForEachTableRow(path, [](const std::string& key, const std::string& value) {
        if (key.rfind(kCells, 0) == 0) {
            g_cells[key.substr(std::strlen(kCells))] = Numbers(value);
            return;
        }
        if (key.rfind(kSexed, 0) == 0) {
            g_sexed[key.substr(std::strlen(kSexed))] = ReadSexed(value);
            return;
        }
        const FormRef form = ParseFormRefField(value);
        if (key.rfind(kBought, 0) != 0) {
            g_forms[key] = form;
        } else if (PerkRank* rank = RankOf(key.substr(std::strlen(kBought)))) {
            rank->bought = form;
        }
    });
}

void AddPerkForm(const std::string& name, const FormRef& form) { g_perkForms[name].push_back(form); }

void AddGamePerk(const std::string& key, const std::string& value) {
    const FormRef form = ParseFormRefField(value);
    if (key.empty()) {
        g_base.push_back(form);
    } else if (PerkRank* rank = RankOf(key)) {
        rank->games.push_back({form, WhomOf(value)});
    } else {
        Log("perks: row 'perk.%s' not read", key.c_str());
    }
}

void ClearGamePerks() {
    g_base.clear();
    g_perkForms.clear();
    for (auto& [star, ranks] : g_stars) {
        for (PerkRank& rank : ranks) rank.games.clear();
    }
}

const std::map<std::string, std::vector<PerkRank>>& PerkStars() { return g_stars; }

const std::map<std::string, SexedPerk>& SexedPerks() { return g_sexed; }

const std::vector<FormRef>& BasePerks() { return g_base; }

const std::vector<FormRef>& PerkForms(const std::string& name) {
    static const std::vector<FormRef> none;
    const auto found = g_perkForms.find(name);
    return found == g_perkForms.end() ? none : found->second;
}

bool GameHasStar(const std::string& star) {
    const auto found = g_stars.find(star);
    return found != g_stars.end() &&
           std::any_of(found->second.begin(), found->second.end(),
                       [](const PerkRank& rank) { return !rank.games.empty(); });
}

const FormRef* PerkForm(const std::string& row) {
    const auto found = g_forms.find(row);
    return found == g_forms.end() ? nullptr : &found->second;
}

const std::vector<int>* PerkCells(const std::string& menu, int tree) {
    const auto found = g_cells.find(menu + "." + std::to_string(tree));
    return found == g_cells.end() ? nullptr : &found->second;
}

void DropPerkCell(const std::string& menu, int tree, std::size_t perk) {
    const auto found = g_cells.find(menu + "." + std::to_string(tree));
    if (found == g_cells.end() || perk >= found->second.size()) return;
    found->second.erase(found->second.begin() + static_cast<std::ptrdiff_t>(perk));
}

bool HasPerkCells(const std::string& menu) {
    const auto found = g_cells.lower_bound(menu + ".");
    return !menu.empty() && found != g_cells.end() && found->first.rfind(menu + ".", 0) == 0;
}

}  // namespace tesruntime::mw
