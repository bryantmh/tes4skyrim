#include "side_panel.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <iterator>
#include <sstream>

#include "condition.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "main_thread.h"
#include "menu_widgets.h"
#include "radiation.h"
#include "stats_layout.h"

namespace tesruntime::mw::side_panel {

namespace {

namespace sl = stats_layout;

constexpr Rect kTab{sl::kSideTabX, sl::kSideTabY, sl::kSideTabW, sl::kSideTabH};
constexpr Rect kRow{sl::kSideRowX, sl::kSideRowY, sl::kSideRowW, sl::kSideRowH};
constexpr const char* kTabNames[sl::kSideTabs] = {"Limbs", "Radiation", "Factions", "Radio"};
// What the panel shows is looked at again this often.
constexpr ULONGLONG kLookMs = 100;
// Letters of the panel's face that fit a row.
constexpr std::size_t kRowLetters = 46;
// The needle's last rads (HUDMainMenu::UpdateRadMeter), and the first row under the meter.
constexpr float kMaxRads = 1000.0f;
constexpr int kFirstRadRow = 5;
// A row's opacity, in percent.
constexpr double kFull = 100.0;
constexpr double kFaint = 40.0;

using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool prevent, bool silent);

int g_tab = 0;
Page g_page;
std::string g_drawn;
ULONGLONG g_lookedAt = 0;

std::string Whole(float value) { return std::to_string(static_cast<int>(std::lround(value))); }

// ----------------------------------------------------------------- the pages ----

Page RadiationPage() {
    const RadiationView now = CurrentRadiation();
    Page page;
    page.rows.resize(kFirstRadRow);
    page.rows.push_back({"Rads", Whole(now.rads)});
    page.rows.push_back({"Radiation Resistance", Whole(now.resistance) + "%"});
    if (now.exposure > 0.0f) page.rows.push_back({"Exposure", "+" + Whole(now.exposure) + " a second"});
    page.rows.push_back({});
    page.rows.push_back({now.sickness.empty() ? "No radiation sickness" : now.sickness, ""});
    if (now.healthCut > 0.0f) page.rows.push_back({"Health", "-" + Whole(now.healthCut)});
    page.rows.push_back({});
    for (void* form : gamecalls::RadiationMedicines()) {
        const CarriedItem held = Carried(form);
        if (held.count <= 0) continue;
        page.rows.push_back({held.name, std::to_string(held.count), false, [form] { UseItem(form); }});
    }
    return page;
}

void DrawRadMeter(CustomMenu& menu, bool shown) {
    const float rads = std::clamp(CurrentRadiation().rads, 0.0f, kMaxRads);
    menu.SetNumber("_root.Side.RadBracket._visible", shown);
    menu.SetNumber("_root.Side.RadNeedle._visible", shown);
    menu.SetNumber("_root.Side.RadNeedle._x", sl::kNeedleX + sl::kNeedleRun * rads / kMaxRads);
}

bool Available(int tab) {
    switch (tab) {
        case 0: return LimbsShown();
        case 1: return CurrentRadiation().on;
        case 2: return FactionsShown();
        case 3: return RadioShown();
        default: return false;
    }
}

Page Build(int tab) {
    switch (tab) {
        case 0: return LimbPage();
        case 1: return RadiationPage();
        case 2: return FactionsPage();
        case 3: return RadioPage();
        default: return {};
    }
}

// ----------------------------------------------------------------- the panel ----

// The pages there are, in the order their tabs stand, with no gap for one that is missing.
std::vector<int> Tabs() {
    std::vector<int> tabs;
    for (int tab = 0; tab < sl::kSideTabs; ++tab) {
        if (Available(tab)) tabs.push_back(tab);
    }
    return tabs;
}

// The page open, or the first there is; -1 with none.
int OpenTab() {
    if (Available(g_tab)) return g_tab;
    const std::vector<int> tabs = Tabs();
    return tabs.empty() ? -1 : tabs.front();
}

std::string Path(const char* name, int index, const char* property) {
    return "_root.Side." + std::string(name) + std::to_string(index) + property;
}

void DrawTabs(CustomMenu& menu, int open) {
    std::vector<int> tabs = Tabs();
    tabs.resize(sl::kSideTabs, -1);
    for (int i = 0; i < sl::kSideTabs; ++i) {
        menu.SetText(Path("Tab", i, ".text").c_str(), tabs[i] < 0 ? "" : kTabNames[tabs[i]]);
        menu.SetNumber(Path("Tab", i, ".textColor").c_str(), tabs[i] == open ? Colors().normal : Colors().disabled);
    }
}

void DrawRows(CustomMenu& menu) {
    for (int i = 0; i < sl::kSideRows; ++i) {
        const Row row = i < static_cast<int>(g_page.rows.size()) ? g_page.rows[i] : Row{};
        menu.SetText(Path("RowName", i, ".text").c_str(), row.name.c_str());
        menu.SetText(Path("RowValue", i, ".text").c_str(), row.value.c_str());
        menu.SetNumber(Path("RowName", i, ".textColor").c_str(), row.click && !row.lit ? Colors().disabled : Colors().normal);
        menu.SetNumber(Path("RowName", i, "._alpha").c_str(), row.faint ? kFaint : kFull);
    }
}

// Everything the panel shows, as text: it is drawn again when this changes.
std::string StateOf(int open) {
    std::ostringstream state;
    state << open << '|';
    for (int tab = 0; tab < sl::kSideTabs; ++tab) state << Available(tab);
    for (const Row& row : g_page.rows) state << '\n' << row.name << '\t' << row.value << '\t' << row.lit << row.faint;
    if (open == 0) state << VaultBoyState();
    return state.str();
}

void Look(CustomMenu& menu, bool always) {
    const int open = OpenTab();
    g_page = Build(open);
    std::string state = StateOf(open);
    if (!always && state == g_drawn) return;
    g_drawn = std::move(state);
    menu.SetNumber("_root.Side._visible", open >= 0);
    if (open < 0) return;
    DrawTabs(menu, open);
    DrawRows(menu);
    DrawVaultBoy(menu, open == 0);
    DrawRadMeter(menu, open == 1);
}

}  // namespace

CarriedItem Carried(void* form) {
    void* player = gamecalls::PlayerRef();
    condition::Carried item;
    item.form = form;
    return {condition::ItemName(item), player ? condition::CountOf(player, form) : 0};
}

void UseItem(void* form) {
    PostToMainThread([form] {
        static const auto equip = gamecalls::Native<EquipFn>("Actor.EquipItem", ids::kActorEquipItem);
        void* player = gamecalls::PlayerRef();
        if (player && equip) equip(PapyrusVm(), 0, player, form, false, true);
    });
}

std::vector<std::string> Wrapped(const std::string& text) {
    std::vector<std::string> lines(1);
    std::istringstream words(text);
    for (std::string word; words >> word;) {
        if (!lines.back().empty() && lines.back().size() + word.size() >= kRowLetters) lines.emplace_back();
        lines.back() += (lines.back().empty() ? "" : " ") + word;
    }
    return lines;
}

void Push(CustomMenu& menu) { Look(menu, true); }

void Tick(CustomMenu& menu) {
    const ULONGLONG now = GetTickCount64();
    if (now - g_lookedAt < kLookMs) return;
    g_lookedAt = now;
    Look(menu, false);
}

bool Click(double x, double y) {
    const int open = OpenTab();
    if (open < 0) return false;
    const Rect tabs{kTab.x, kTab.y, kTab.w * sl::kSideTabs, kTab.h};
    const Rect rows{kRow.x, kRow.y, kRow.w, kRow.h * sl::kSideRows};
    if (tabs.Contains(x, y)) {
        const std::vector<int> there = Tabs();
        const std::size_t at = (static_cast<int>(x) - kTab.x) / kTab.w;
        if (at < there.size()) g_tab = there[at];
        return true;
    }
    if (!rows.Contains(x, y)) return false;
    const std::size_t row = (static_cast<int>(y) - kRow.y) / kRow.h;
    if (row < g_page.rows.size() && g_page.rows[row].click) {
        g_page.rows[row].click();
        return true;
    }
    if (open == 0) ClickVaultBoy(x, y);
    return true;
}

}  // namespace tesruntime::mw::side_panel
