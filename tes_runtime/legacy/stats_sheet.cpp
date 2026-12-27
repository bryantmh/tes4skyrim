#include "stats_sheet.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <iterator>
#include <string>
#include <vector>

#include "activation.h"
#include "actor_stats.h"
#include "attribute_buffs.h"
#include "chargen_menu.h"
#include "conversation.h"
#include "custom_skills.h"
#include "dialogue_state.h"
#include "engine.h"
#include "hero_menu.h"
#include "leveling.h"
#include "levelup_menu.h"
#include "side_panel.h"
#include "log.h"
#include "main_thread.h"
#include "main_tick.h"
#include "menu.h"
#include "menu_layout.h"
#include "menu_widgets.h"
#include "more_perks.h"
#include "paths.h"
#include "perks_button.h"
#include "perks_skills.h"
#include "scope.h"
#include "script_tables.h"
#include "settings.h"
#include "stat_rows.h"
#include "stat_tip.h"
#include "stats_layout.h"

namespace tesruntime::mw {

namespace {

namespace sl = stats_layout;

// LegacyRuntime.ini's [CharacterSheet] (settings.h), each applied as the MCM
// changes it. The hotkey is C by default: the sheet opens from the perks menu,
// where Skyrim's controlmap.txt leaves C free (it binds it only in gameplay,
// Auto-Move, and the item menus, Item Zoom).
// See: docs/commentary/morrowind_runtime.md#character-sheet
std::atomic<int> g_hotkey{kSheetHotkey.fallback};

// Whether the windows installed and the tick runs: the sheet opens, and the
// skill cap applies, only then.
bool g_menus = false;
bool g_watching = false;
bool g_skillCapSet = true;

// The tick's period, and how many ticks pass between reads of the skills.
constexpr int kTickMs = 33;
constexpr int kSampleEvery = 10;

// Rows the wheel moves per notch.
constexpr int kWheelRows = 3;

// The sheet's depth over the perks menu: above its 3, and under the 6 below
// which the engine names the top menu, so the perks stop taking input under it.
// See: docs/commentary/morrowind_runtime.md#perks-button
constexpr std::uint8_t kOverPerksDepth = 4;

constexpr const char* kPlayer = "player";

// Skyrim's choice of Health, Magicka or Stamina, which waits over the perks menu.
constexpr const char* kLevelUpMenu = "LevelUp Menu";

// The packaged table of Skyrim's own skill names and descriptions.
constexpr const char* kSkillTable = "skyrim_skills.txt";

constexpr Rect kSkillView{sl::kSkillViewX, sl::kSkillViewY, sl::kSkillViewW,
                          sl::kSkillViewH};
constexpr Rect kSkillScroll{sl::kSkillScrollX, sl::kSkillScrollY,
                            sl::kSkillScrollW, sl::kSkillScrollH};
constexpr Rect kLevelRow{sl::kLevelRowX, sl::kLevelRowY, sl::kLevelRowW, sl::kLevelRowH};
// Where a row's one line sits in its 18 px row, as the movie placed it.
constexpr int kTextShift = (sl::kRowH - layout::kFontPx) / 2 - layout::kTextGutter;

// One line of the list: a heading in the header color, or a name with
// its value. A blank line separates groups.
struct Row {
    std::string name;
    std::string value;
    bool heading = false;
    // A faction row's 0-based rank and its FACT (null when the plugin has
    // none), for its tooltip; rank -1 for any other row.
    int rank = -1;
    const FactionDef* faction = nullptr;
};

std::vector<Row> g_rows;
int g_scroll = 0;
bool g_captionDirty = false;
bool g_keyWasDown = false;
int g_untilSample = 0;
// The class and birthsign menus installed, so the tick serves their requests.
bool g_chargen = false;
ThumbDrag g_drag;

CustomMenu& Menu() {
    static CustomMenu menu("MorrowindStatsMenu", "morrowind_stats");
    return menu;
}

StatTip& Tip() {
    static StatTip tip(Menu());
    return tip;
}

// The attribute whose row is under the point, or -1.
int AttributeAt(double x, double y) {
    for (int i = 0; i < sl::kAttributeRows; ++i) {
        const Rect row{sl::kAttrRowX, sl::kAttrRowY + i * sl::kRowH, sl::kAttrRowW, sl::kRowH};
        if (row.Contains(x, y)) return i;
    }
    return -1;
}

std::string Path(const std::string& name, const char* property) {
    return "_root." + name + property;
}

std::string Indexed(const char* name, int index, const char* property) {
    return Path(name + std::to_string(index), property);
}

void SetText(const std::string& path, const std::string& text) {
    Menu().SetText(path.c_str(), text.c_str());
}

// ------------------------------------------------------------- the panes

// Level (its tooltip tells the next one's attribute gains), class and birthsign; a
// name without a value is left out. A custom class's name is kept short enough to fit (chargen_menu.cpp).
void PushInfo() {
    std::vector<StatisticRow> rows = {
        {GmstText("sLevel", "Level"), std::to_string(Hooks().playerLevel ? Hooks().playerLevel() : 1)}};
    for (const StatisticRow& row : IdentityRows()) rows.push_back(row);
    rows.resize(sl::kInfoRows);
    for (int row = 0; row < sl::kInfoRows; ++row) {
        SetText(Indexed("InfoName", row, ".text"), rows[row].name);
        SetText(Indexed("InfoValue", row, ".text"), rows[row].value);
    }
}

// The eight attributes; blank in a game without them (only custom skills staged).
void PushAttributes() {
    const bool shown = SkillCount() > 0;
    for (int i = 0; i < sl::kAttributeRows; ++i) {
        SetText(Indexed("AttrName", i, ".text"), shown ? AttributeName(i) : std::string());
        SetText(Indexed("AttrValue", i, ".text"),
                shown ? std::to_string(static_cast<int>(ActorAttribute(kPlayer, i))) : std::string());
    }
}

// Karma, the factions the player belongs to, then each game's own statistics: what no
// menu of Skyrim's shows.
void BuildRows() {
    g_rows.clear();
    for (const StatisticRow& karma : KarmaRows()) g_rows.push_back({karma.name, karma.value});
    const std::vector<FactionStanding> factions = PlayerFactions();
    if (!factions.empty()) {
        if (!g_rows.empty()) g_rows.push_back({});
        g_rows.push_back({GmstText("sFaction", "Faction"), "", true});
    }
    for (const FactionStanding& faction : factions) {
        g_rows.push_back({faction.name, faction.rankName, false, faction.rank, faction.def});
    }
    for (const StatisticGame& game : StatisticGames()) {
        if (!g_rows.empty()) g_rows.push_back({});
        g_rows.push_back({game.title, "", true});
        for (const StatisticRow& row : game.rows) g_rows.push_back({row.name, row.value, row.heading});
    }
}

int ListRange() {
    return std::max(0, static_cast<int>(g_rows.size()) * sl::kRowH - kSkillView.h);
}

// Places the pooled row fields over the visible rows; a row only partly in
// the view is hidden, as the dialogue window's topic list does.
void PushRows() {
    const int first = g_scroll / sl::kRowH;
    for (int field = 0; field < sl::kSkillFields; ++field) {
        const int index = first + field;
        const int top = kSkillView.y + index * sl::kRowH - g_scroll;
        const bool shown = index < static_cast<int>(g_rows.size()) &&
                           top >= kSkillView.y &&
                           top + sl::kRowH <= kSkillView.y + kSkillView.h;
        const std::string name = "SkillName" + std::to_string(field);
        const std::string value = "SkillValue" + std::to_string(field);
        Menu().SetNumber(Path(name, "._visible").c_str(), shown ? 1 : 0);
        Menu().SetNumber(Path(value, "._visible").c_str(), shown ? 1 : 0);
        if (!shown) continue;
        const Row& row = g_rows[static_cast<std::size_t>(index)];
        SetText(Path(name, ".text"), row.name);
        SetText(Path(value, ".text"), row.value);
        Menu().SetNumber(Path(name, ".textColor").c_str(),
                         row.heading ? Colors().header : Colors().normal);
        Menu().SetNumber(Path(name, "._y").c_str(), top + kTextShift);
        Menu().SetNumber(Path(value, "._y").c_str(), top + kTextShift);
    }
    const int range = ListRange();
    PushScrollbar(Menu(), kSkillScroll, "_root.SkillScroll", "_root.SkillThumb",
                  range > 0, range > 0 ? static_cast<double>(g_scroll) / range : 0);
}

// The caption plate's gap around the name, once the field has measured it.
void PushCaption() {
    double width = 0;
    if (!Menu().GetNumber("_root.Title.textWidth", &width)) return;
    const double gap = width + 2 * sl::kCaptionPad;
    const double left = sl::kCaptionX + (sl::kCaptionW - gap) / 2;
    Menu().SetNumber("_root.Cover._x", left);
    Menu().SetNumber("_root.Cover._width", gap);
    Menu().SetNumber("_root.CapLeft._x", left - 2);
    Menu().SetNumber("_root.CapRight._x", left + gap);
    g_captionDirty = false;
}

void PushAll() {
    PickColors(Menu());
    Tip().Hide();
    SetText("_root.Title.text", PlayerName());
    g_captionDirty = true;
    PushInfo();
    PushAttributes();
    BuildRows();
    g_scroll = std::clamp(g_scroll, 0, ListRange());
    PushRows();
    side_panel::Push(Menu());
}

void Scroll(int pixels) {
    g_scroll = std::clamp(g_scroll + pixels, 0, ListRange());
    PushRows();
}

// ------------------------------------------------------------- the input

void OnClick(double x, double y) {
    if (side_panel::Click(x, y)) return;
    const int range = ListRange();
    if (!kSkillScroll.Contains(x, y) || range <= 0) return;
    const double fraction = static_cast<double>(g_scroll) / range;
    if (g_drag.Begin(kSkillScroll, x, y, fraction)) return;
    const int page = kSkillView.h / sl::kRowH;
    Scroll(sl::kRowH * ScrollClick(kSkillScroll, y, fraction, page));
}

// The list row fully in view under the point, or -1.
int RowAt(double x, double y) {
    if (!kSkillView.Contains(x, y)) return -1;
    const int index = (static_cast<int>(y) - kSkillView.y + g_scroll) / sl::kRowH;
    const int top = kSkillView.y + index * sl::kRowH - g_scroll;
    const bool shown = index < static_cast<int>(g_rows.size()) && top >= kSkillView.y &&
                       top + sl::kRowH <= kSkillView.y + kSkillView.h;
    return shown ? index : -1;
}

// The tooltip for what is under the point: an attribute, the level, or a
// faction row; none while the thumb is dragged.
void HoverTip(double x, double y) {
    const bool idle = !g_drag.Active();
    const int attribute = idle && SkillCount() > 0 ? AttributeAt(x, y) : -1;
    const bool level = idle && kLevelRow.Contains(x, y);
    const int index = idle ? RowAt(x, y) : -1;
    const Row* row = index >= 0 ? &g_rows[static_cast<std::size_t>(index)] : nullptr;
    if (attribute >= 0) {
        Tip().HoverAttribute(attribute, x, y);
    } else if (level) {
        Tip().HoverLevel(true, x, y);
    } else {
        const bool faction = row && row->rank >= 0;
        Tip().HoverFaction(faction ? index : -1, faction ? row->faction : nullptr, faction ? row->rank : -1, x, y);
    }
}

void OnHover(double x, double y) {
    HoverTip(x, y);
    if (!g_drag.Active()) return;
    const int to = static_cast<int>(std::lround(g_drag.Fraction(y) * ListRange()));
    if (to != g_scroll) Scroll(to - g_scroll);
}

void OnWheel(double x, double y, double delta) {
    if (kSkillView.Contains(x, y) || kSkillScroll.Contains(x, y)) {
        Scroll(-static_cast<int>(delta) * kWheelRows * sl::kRowH);
    }
}

void OnTick() {
    if (g_captionDirty) PushCaption();
    side_panel::Tick(Menu());
    Tip().Tick();
}

// ------------------------------------------------------------- the tick

// Out in the world with nothing open: no menu pausing the game, no
// conversation, a game loaded.
bool InGameplay() {
    return Hooks().playerInWorld && Hooks().playerInWorld() &&
           Hooks().gamePaused && !Hooks().gamePaused() && !ConversationOpen();
}

// Now and then out in the world: the skills and level are read, the TES4
// scripts' attribute globals settled, and the buffs held where the attributes
// put them -- or handed back with the sheet off. True when a level-up step is
// waiting.
bool Sample() {
    if (--g_untilSample > 0) return false;
    g_untilSample = kSampleEvery;
    // Only a game with attributes (a staged SKIL table) has a level-up step.
    const bool attributes = g_menus && SheetEnabled() && SkillCount() > 0;
    if (attributes) SampleLeveling();
    if (Hooks().syncAttributeGlobals) Hooks().syncAttributeGlobals();
    if (Hooks().tickCustomSkills) Hooks().tickCustomSkills();
    if (Hooks().syncKarma) Hooks().syncKarma();
    HoldAttributeBuffs();
    return attributes && PendingLevelUps() > 0;
}

void OpenSheet(std::uint8_t depth) {
    Menu().SetDepth(depth);
    PushAll();
    Menu().Open();
}

// The hotkey or the perks menu's button toggles the window, which opens only
// over the perks or Enderal's Hero Menu -- in the world on a build that cannot see that menu; a
// script's class or birthsign menu, then a pending level-up step, open before
// anything else. Ticks at UI time: it fills and paints movies.
// See: docs/commentary/morrowind_runtime.md#movies-are-touched-at-ui-time
void Tick() {
    const bool usable = g_menus && SheetEnabled();
    const bool down = GameKeyDown(g_hotkey);
    const bool pressed = down && !g_keyWasDown && usable;
    g_keyWasDown = down;
    if (g_chargen && TickChargen()) return;
    const bool perks = PerksMenuOpen();
    TickMorePerks(perks, InGameplay());
    const bool trees = MorePerksOpen();
    const PerksClicks clicks =
        TickPerksButtons({usable && !trees, Menu().IsOpen(), MorePerksAvailable() && !trees && !EngineMenuOpen(kLevelUpMenu)});
    if (trees) return;
    const bool toggled = clicks.sheet || pressed;
    if (Menu().IsOpen()) {
        if (toggled || !usable) Menu().Close();
        return;
    }
    if (LevelUpOpen()) return;
    if (perks) {
        TickPerksSkills();
        if (toggled) OpenSheet(kOverPerksDepth);
        if (clicks.more) OpenMorePerks();
        return;
    }
    if (HeroMenuOpen()) {
        GuardHeroMenu(StatsSheetOpen, []() { Menu().Close(); });
        if (toggled) OpenSheet(0);
        return;
    }
    if (!InGameplay()) return;
    if (Sample()) {
        OpenLevelUp();
        return;
    }
    if (pressed && !EngineMenusQueryable()) OpenSheet(0);
}

// The skill cap holds only while the level-up step that raises its attribute
// runs (the windows installed and ticking) and the sheet is on.
void ApplySkillCap(int on) {
    g_skillCapSet = on != 0;
    SetSkillCapEnabled(g_menus && g_watching && g_skillCapSet);
}

// Off, attributes read 100 and the tick hands back a save's buffs; the windows
// stay installed so the sheet can come back on mid-game.
void ApplyEnabled(int on) {
    SetSheetEnabled(on != 0);
    Log("sheet: %s", on ? "on" : "off; attributes read 100, buffs released");
}

void ApplyHotkey(int key) {
    g_hotkey = key;
    SetPerksButtonKey(key);
}

}  // namespace

void InstallCharacterSheet() {
    WatchSetting(kSheetEnabled, ApplyEnabled);
    WatchSetting(kSheetHotkey, ApplyHotkey);
    LoadSkyrimSkills(SidecarFile(kSkillTable));
    const bool stats = Menu().Install();
    const bool levelUp = InstallLevelUpMenu();
    g_chargen = InstallChargenMenus();
    const bool button = InstallPerksButton();
    InstallMorePerks();
    MenuInput input;
    input.click = OnClick;
    input.hover = OnHover;
    input.release = []() { g_drag.End(); };
    input.wheel = OnWheel;
    input.cancel = []() { Menu().Close(); };
    input.opened = PushAll;
    input.closed = []() { g_drag.End(); };
    input.tick = OnTick;
    Menu().SetInput(input);
    g_menus = stats && levelUp;
    // Ticking with the sheet off too: a save made with it on holds buffs to hand back.
    g_watching = CanPostToMainThread() && StartTick(PostToUiThread, kTickMs, Tick);
    WatchSetting(kSheetSkillCap, ApplySkillCap);
    Log("sheet: stats window %s, level-up %s, perks button %s, hotkey %d %s, skill cap %s",
        stats ? "ok" : "FAILED", levelUp ? "ok" : "FAILED",
        !button ? "FAILED" : EngineMenusQueryable() ? "ok" : "unavailable (hotkey opens in the world)",
        g_hotkey.load(), g_watching ? "watching" : "NOT watching", SkillCapEnabled() ? "on" : "off");
}

bool StatsSheetOpen() { return Menu().IsOpen(); }

}  // namespace tesruntime::mw
