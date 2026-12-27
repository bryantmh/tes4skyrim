#include "more_perks.h"

#include <windows.h>

#include <cstring>
#include <string>

#include "actor_stats.h"
#include "custom_skills.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "paths.h"
#include "perk_calls.h"
#include "perk_tiles.h"
#include "perk_trees.h"
#include "ui_message.h"

namespace tesruntime::mw {

namespace {

// The trees' own rows, which the packager ships with this runtime.
constexpr const char* kOwnRows = "legacy_perks.txt";

constexpr const char* kFramework = "CustomSkills.dll";
constexpr const char* kMissing =
    "The perks of these skills need the mod Custom Skills Framework, which is not installed.";

// What a menu's `show.` row starts with, before the name its `cells.` rows use.
constexpr const char* kShow = "show.";

constexpr const char* kTweenMenu = "TweenMenu";

// A star only New Vegas has (perk_stars.py).
constexpr const char* kNewVegasStar = "cowboy";

// Ticks between looks at which perks the player holds: ten seconds at the sheet's 33 ms tick.
constexpr int kGiveEvery = 300;

// Ticks the framework has to open the menu before the trees count as closed.
constexpr int kOpenWithin = 90;

// Leaving: Skyrim's perks still close. Opening: the framework's menu is awaited.
enum class Stage { Closed, Leaving, Opening, Open };
Stage g_stage = Stage::Closed;
bool g_calls = false;
int g_untilGive = 0;
int g_waited = 0;

// The menu for the games loaded, as legacy_perks.txt names it; empty for none.
std::string MenuName() {
    std::string name;
    if (SheetEnabled() && CustomSkillActive(CustomSkill::Unarmored)) name += "morrowind";
    if (CustomSkillActive(CustomSkill::Guns)) name += GameHasStar(kNewVegasStar) ? "newvegas" : "fallout3";
    return name.empty() ? name : std::string(kShow) + "legacy" + name;
}

}  // namespace

bool InstallMorePerks() {
    LoadPerkRows(SidecarFile(kOwnRows));
    g_calls = InstallPerkCalls();
    if (g_calls) InstallPerkTiles();
    Log("perks: %zu star(s)%s, Custom Skills Framework %s", PerkStars().size(),
        g_calls ? "" : ", perk natives MISSING", GetModuleHandleA(kFramework) ? "found" : "not loaded yet");
    return g_calls;
}

bool MorePerksAvailable() { return g_calls && PerkForm(MenuName()); }

bool MorePerksOpen() { return g_stage != Stage::Closed; }

void OpenMorePerks() {
    if (!GetModuleHandleA(kFramework)) {
        gamecalls::ShowBox(kMissing, {"OK"}, [](unsigned int) {});
        return;
    }
    for (int i = 0; i < kCustomSkillCount; ++i) {
        const auto skill = static_cast<CustomSkill>(i);
        SetPerkGlobal(std::string("level.") + CustomSkillKey(skill), CustomSkillLevel(skill));
        SetPerkGlobal(std::string("progress.") + CustomSkillKey(skill), static_cast<float>(CustomSkillProgress(skill)));
    }
    const std::string menu = MenuName();
    UsePerkTiles(menu.substr(std::strlen(kShow)));
    SetPerkGlobal(menu, 1.0f);
    g_stage = Stage::Leaving;
    g_waited = 0;
    CloseMenuNamed(ids::kPerksMenu);
    CloseMenuNamed(kTweenMenu);
    Log("perks: %s", menu.c_str());
}

void TickMorePerks(bool perksOpen, bool inPlay) {
    if (g_stage == Stage::Leaving && !perksOpen) g_stage = Stage::Opening;
    if (g_stage == Stage::Opening && perksOpen) g_stage = Stage::Open;
    const bool gone = g_stage == Stage::Opening && ++g_waited > kOpenWithin;
    if (gone || (g_stage == Stage::Open && !perksOpen)) {
        g_stage = Stage::Closed;
        g_untilGive = 0;
        UsePerkTiles("");
    }
    if (!inPlay || g_stage != Stage::Closed || --g_untilGive > 0) return;
    g_untilGive = kGiveEvery;
    if (g_calls) GiveGamePerks();
}

}  // namespace tesruntime::mw
