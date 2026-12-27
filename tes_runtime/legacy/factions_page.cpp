// The side panel's Factions page: every New Vegas faction that has heard of the
// player, by name, with the title it gives them, and what the chosen one thinks.
// See: docs/commentary/tes_runtime_side_panel.md#factions

#include <algorithm>
#include <cstdlib>
#include <string>
#include <vector>

#include "dialogue_state.h"
#include "script_tables.h"
#include "side_panel.h"

namespace tesruntime::mw::side_panel {

namespace {

constexpr int kRanks = 3;

struct Standing {
    std::string name;
    std::string title;
    std::string description;
};

std::string g_open;

float ValueOf(const FormRef& global) {
    const float* slot = Hooks().globalSlot ? Hooks().globalSlot(global.plugin, global.formId) : nullptr;
    return slot ? *slot : 0.0f;
}

// TESReputation::GetReputationRank (FNV 0x00616950).
int RankOf(float value, float max) {
    int rank = 0;
    while (rank < kRanks && value / max >= std::atof(ReputationText("threshold." + std::to_string(rank)).c_str())) {
        ++rank;
    }
    return rank;
}

std::vector<Standing> Known() {
    std::vector<Standing> out;
    for (const Reputation& held : Reputations()) {
        const float fame = ValueOf(held.fame);
        const float infamy = ValueOf(held.infamy);
        if (held.max <= 0.0f || (fame <= 0.0f && infamy <= 0.0f)) continue;
        const std::string title = std::to_string(RankOf(infamy, held.max) * (kRanks + 1) + RankOf(fame, held.max));
        out.push_back({held.name, ReputationText("title." + title), ReputationText("desc." + title)});
    }
    std::sort(out.begin(), out.end(), [](const Standing& a, const Standing& b) { return a.name < b.name; });
    return out;
}

}  // namespace

bool FactionsShown() { return !Reputations().empty(); }

Page FactionsPage() {
    Page page;
    const std::vector<Standing> known = Known();
    if (known.empty()) return page;
    const Standing* open = &known.front();
    for (const Standing& faction : known) {
        if (faction.name == g_open) open = &faction;
    }
    for (const Standing& faction : known) {
        page.rows.push_back({faction.name, faction.title, &faction == open, [name = faction.name] { g_open = name; }});
    }
    page.rows.push_back({});
    for (const std::string& line : Wrapped(open->description)) page.rows.push_back({line, ""});
    return page;
}

}  // namespace tesruntime::mw::side_panel
