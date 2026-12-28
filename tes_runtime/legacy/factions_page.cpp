// New Vegas's reputations on the character sheet's Standing page: every faction that has heard of the player,
// by name, with the title it gives them; its tooltip tells what it thinks.
// See: docs/commentary/tes_runtime_side_panel.md#factions

#include <algorithm>
#include <cstdlib>
#include <string>
#include <vector>

#include "dialogue_state.h"
#include "menu_widgets.h"
#include "script_tables.h"
#include "sheet_page.h"

namespace tesruntime::mw::sheet {

namespace {

constexpr int kRanks = 3;

struct Standing {
    std::string name;
    std::string title;
    std::string description;
};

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

bool ReputationsShown() { return !Reputations().empty(); }

void AddReputations(Lines& out) {
    for (const Standing& faction : Known()) {
        Line line{faction.name, faction.title, "New Vegas", Kind::kFactions};
        line.tip = HtmlColored(faction.description, Colors().normal);
        out.push_back(std::move(line));
    }
}

}  // namespace tesruntime::mw::sheet
