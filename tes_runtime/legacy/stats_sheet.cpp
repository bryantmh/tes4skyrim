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
#include "sheet_view.h"
#include "log.h"
#include "main_thread.h"
#include "main_tick.h"
#include "menu.h"
#include "menu_widgets.h"
#include "more_perks.h"
#include "paths.h"
#include "perks_button.h"
#include "perks_skills.h"
#include "scope.h"
#include "script_tables.h"
#include "settings.h"
#include "stat_tip.h"

namespace tesruntime::mw {

namespace {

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

// The sheet's depth over the perks menu: above its 3, and under the 6 below
// which the engine names the top menu, so the perks stop taking input under it.
// See: docs/commentary/morrowind_runtime.md#perks-button
constexpr std::uint8_t kOverPerksDepth = 4;

// Skyrim's choice of Health, Magicka or Stamina, which waits over the perks menu.
constexpr const char* kLevelUpMenu = "LevelUp Menu";

// The packaged table of Skyrim's own skill names and descriptions.
constexpr const char* kSkillTable = "skyrim_skills.txt";

bool g_keyWasDown = false;
int g_untilSample = 0;
// The class and birthsign menus installed, so the tick serves their requests.
bool g_chargen = false;
CustomMenu& Menu() {
    static CustomMenu menu("MorrowindStatsMenu", "morrowind_stats");
    return menu;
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
    sheet::Open(Menu());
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
    const PerksClicks clicks = TickPerksButtons(
        {usable, Menu().IsOpen(), MorePerksAvailable() && !trees && !EngineMenuOpen(kLevelUpMenu), trees});
    if (PerksSwitching()) return;
    const bool toggled = clicks.sheet || pressed;
    if (Menu().IsOpen()) {
        if (toggled || !usable) Menu().Close();
        return;
    }
    if (LevelUpOpen()) return;
    if (perks) {
        if (!trees) TickPerksSkills();
        if (toggled) OpenSheet(kOverPerksDepth);
        if (clicks.more) trees ? BackToSkyrimPerks() : OpenMorePerks();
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
    input.click = sheet::Click;
    input.hover = sheet::Hover;
    input.release = sheet::Release;
    input.wheel = sheet::Wheel;
    input.pressed = sheet::Press;
    input.cancel = []() { Menu().Close(); };
    input.opened = []() { sheet::Open(Menu()); };
    input.closed = sheet::Close;
    input.tick = sheet::Tick;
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
