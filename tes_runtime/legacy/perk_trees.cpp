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
constexpr std::size_t kMaxRanks = 10;

std::map<std::string, std::vector<PerkRank>> g_stars;
std::map<std::string, FormRef> g_forms;
std::vector<FormRef> g_base;
std::map<std::string, std::vector<int>> g_cells;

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
        const FormRef form = ParseFormRefField(value);
        if (key.rfind(kBought, 0) != 0) {
            g_forms[key] = form;
        } else if (PerkRank* rank = RankOf(key.substr(std::strlen(kBought)))) {
            rank->bought = form;
        }
    });
}

void AddGamePerk(const std::string& key, const FormRef& form) {
    if (key.empty()) {
        g_base.push_back(form);
    } else if (PerkRank* rank = RankOf(key)) {
        rank->games.push_back(form);
    } else {
        Log("perks: row 'perk.%s' not read", key.c_str());
    }
}

void ClearGamePerks() {
    g_base.clear();
    for (auto& [star, ranks] : g_stars) {
        for (PerkRank& rank : ranks) rank.games.clear();
    }
}

const std::map<std::string, std::vector<PerkRank>>& PerkStars() { return g_stars; }

const std::vector<FormRef>& BasePerks() { return g_base; }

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

bool HasPerkCells(const std::string& menu) {
    const auto found = g_cells.lower_bound(menu + ".");
    return !menu.empty() && found != g_cells.end() && found->first.rfind(menu + ".", 0) == 0;
}

}  // namespace tesruntime::mw
