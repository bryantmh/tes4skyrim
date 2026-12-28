#include "own_level_tree.h"

#include <algorithm>
#include <cctype>
#include <string>

#include "addresses.h"
#include "custom_menu.h"
#include "engine.h"
#include "ids.h"

namespace tesruntime::mw {

namespace {

// Skill <n>'s clip: in the menu's own movie, and in VR in the one its ring of names is drawn from.
constexpr const char* kName = "_root.StatsMenuBaseInstance.AnimatingSkillTextInstance.SkillText";
constexpr const char* kRingMenuVr = "StatsMenuSkillRing";
constexpr const char* kNameVr = "_root.SkillHolder_mc.SkillInstance";
constexpr const char* kCard = "_root.StatsMenuBaseInstance.DescriptionCardInstance.SkillRequirementText.htmlText";
constexpr const char* kLevel = "LEVEL ";

struct Run {
    std::size_t at, end;
};

// The first words between two tags of `html`, or its last ones; empty at its end without any.
Run Words(const std::string& html, bool last) {
    Run found{html.size(), html.size()};
    for (std::size_t open = html.find('>'); open != std::string::npos; open = html.find('>', open + 1)) {
        const std::size_t next = std::min(html.find('<', open), html.size());
        if (next <= open + 1) continue;
        found = {open + 1, next};
        if (!last) break;
    }
    return found;
}

void DropNumber(void* view, const std::string& clip) {
    std::string html;
    const std::string label = clip + ".LabelInstance.htmlText";
    if (!MovieGetText(view, label.c_str(), &html)) return;
    const Run number = Words(html, true);
    if (number.at == html.size() || !std::isdigit(static_cast<unsigned char>(html[number.at]))) return;
    html.erase(number.at, number.end - number.at);
    MovieSetText(view, label.c_str(), html.c_str());
    MovieSetNumber(view, (clip + ".ShortBar._visible").c_str(), 0);
}

void NameLevel(void* view) {
    std::string html;
    if (!MovieGetText(view, kCard, &html)) return;
    const Run name = Words(html, false);
    if (name.at == html.size() || html.compare(name.at, name.end - name.at, kLevel) == 0) return;
    html.replace(name.at, name.end - name.at, kLevel);
    MovieSetText(view, kCard, html.c_str());
}

}  // namespace

void NameOwnLevelTree(int number, bool inside) {
    void* names = nullptr;
    if (EngineMenuObject(IsVr() ? kRingMenuVr : ids::kPerksMenu, &names) && names) {
        DropNumber(names, (IsVr() ? kNameVr : kName) + std::to_string(number));
    }
    void* menu = nullptr;
    if (inside && EngineMenuObject(ids::kPerksMenu, &menu) && menu) NameLevel(menu);
}

}  // namespace tesruntime::mw
