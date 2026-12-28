#include "more_perks.h"

#include <windows.h>

#include <cstring>
#include <string>

#include "actor_stats.h"
#include "addresses.h"
#include "custom_skills.h"
#include "game_calls_internal.h"
#include "held_screen.h"
#include "ids.h"
#include "leveling.h"
#include "living_anatomy.h"
#include "log.h"
#include "paths.h"
#include "perk_calls.h"
#include "perk_menu.h"
#include "perk_powers.h"
#include "perk_tiles.h"
#include "perk_trees.h"
#include "ui_message.h"

namespace tesruntime::mw {

namespace {

// The trees' own rows, which the packager ships with this runtime.
constexpr const char* kOwnRows = "legacy_perks.txt";

constexpr const char* kTweenMenu = "TweenMenu";

// A star only New Vegas has and one only Fallout 3 has, and the skill that is the player's own level (perk_stars.py).
constexpr const char* kNewVegasStar = "cowboy";
constexpr const char* kFallout3Star = "lawbringer";
constexpr const char* kOwnLevel = "level.wastelander";
constexpr const char* kPlayerLevel = "ownlevel";
constexpr const char* kOwnProgress = "progress.wastelander";

// The attributes by their TES3 index; Fallout's SPECIAL reads six of them. With the sheet off there are none to ask.
constexpr const char* kAttributes[kAttributeCount] = {"strength", "intelligence", "willpower", "agility",
                                                      "speed", "endurance", "personality", "luck"};
constexpr const char* kPlayer = "player";
constexpr float kNoSheet = 100.0f;

// Ticks between looks at which perks the player holds: ten seconds at the sheet's 33 ms tick.
constexpr int kGiveEvery = 300;

// Ticks VR's next menu has to open, and any to show itself, before it is taken as gone or as there.
constexpr int kOpenWithin = 90, kShowWithin = 150;

// From one perks menu to the other: the new one takes the old one's place and shows. In VR the screen goes black and
// the old menu closes first.
enum class Stage { Closed, Darkening, Leaving, Opening, Showing, Open };
Stage g_stage = Stage::Closed;
bool g_toSkyrim = false;
std::string g_menuName;
bool g_calls = false;
int g_untilGive = 0;
int g_waited = 0;
bool g_changed = false;   // whether the next menu has its trees

// The menu for the games loaded, as legacy_perks.txt names it; empty for none.
std::string MenuName() {
    std::string name;
    if (SheetEnabled() && CustomSkillActive(CustomSkill::Unarmored)) name += "morrowind";
    if (CustomSkillActive(CustomSkill::Guns)) {
        const bool both = GameHasStar(kNewVegasStar) && GameHasStar(kFallout3Star);
        name += both ? "fallouts" : GameHasStar(kNewVegasStar) ? "newvegas" : "fallout3";
    }
    return name.empty() ? name : "legacy" + name;
}

void Go(Stage stage) {
    g_stage = stage;
    g_waited = 0;
}

// Which trees the next perks menu opens on.
void ChooseTrees() {
    g_changed = true;
    ReturnPerkTrees();
    UsePerkTiles("");
    if (!g_toSkyrim && LendPerkTrees(g_menuName)) UsePerkTiles(g_menuName);
}

// Under the kept screen, between two frames.
void ChangeMenus() {
    ChooseTrees();
    ReplacePerksMenu();
    CloseMenuNamed(kTweenMenu);
}

void Switch(bool toSkyrim) {
    g_toSkyrim = toSkyrim;
    g_changed = false;
    Go(IsVr() ? Stage::Darkening : Stage::Showing);
    HoldScreen(ChangeMenus, PerksMenuBuilt);
}

void Finish(Stage stage) {
    if (IsVr()) ShowScreen();
    Go(stage);
    if (stage != Stage::Closed) return;
    g_untilGive = 0;
    if (g_toSkyrim) return;
    ReturnPerkTrees();
    UsePerkTiles("");
}

// One step from the old menu to the new.
void Follow(bool perksOpen) {
    ++g_waited;
    switch (g_stage) {
        case Stage::Darkening:
            if (!ScreenBlack()) break;
            CloseMenuNamed(ids::kPerksMenu);
            CloseMenuNamed(kTweenMenu);
            Go(Stage::Leaving);
            break;
        case Stage::Leaving:
            if (perksOpen) break;
            ChooseTrees();
            OpenMenuNamed(ids::kPerksMenu);
            Go(Stage::Opening);
            break;
        case Stage::Opening:
            if (perksOpen) {
                Go(Stage::Showing);
            } else if (g_waited > kOpenWithin) {
                Finish(Stage::Closed);
            }
            break;
        case Stage::Showing:
            if (!perksOpen || (g_changed && PerksMenuBuilt()) || g_waited > kShowWithin) {
                Finish(perksOpen && !g_toSkyrim ? Stage::Open : Stage::Closed);
            }
            break;
        case Stage::Open:
            if (!perksOpen) Finish(Stage::Closed);
            break;
        case Stage::Closed:
            break;
    }
}

}  // namespace

bool InstallMorePerks() {
    LoadPerkRows(SidecarFile(kOwnRows));
    g_calls = InstallPerkCalls();
    if (g_calls) InstallPerkTiles();
    if (g_calls) InstallPerkPowers();
    if (g_calls) InstallLivingAnatomy();
    if (g_calls) InstallPerkMenu();
    if (g_calls) InstallHeldScreen();
    Log("perks: %zu star(s)%s", PerkStars().size(), g_calls ? "" : ", perk natives MISSING");
    return g_calls;
}

bool MorePerksAvailable() { return g_calls && PerkMenuReady() && !MenuName().empty(); }

bool MorePerksOpen() { return g_stage != Stage::Closed && !g_toSkyrim; }

bool PerksSwitching() { return g_stage != Stage::Closed && g_stage != Stage::Open; }

void BackToSkyrimPerks() {
    if (g_stage != Stage::Open) return;
    Switch(true);
}

void OpenMorePerks() {
    for (int i = 0; i < kCustomSkillCount; ++i) {
        const auto skill = static_cast<CustomSkill>(i);
        SetPerkGlobal(std::string("level.") + CustomSkillKey(skill), CustomSkillLevel(skill));
        SetPerkGlobal(std::string("progress.") + CustomSkillKey(skill), static_cast<float>(CustomSkillProgress(skill)));
    }
    for (int i = 0; i < kAttributeCount; ++i) {
        SetPerkGlobal(std::string("attribute.") + kAttributes[i], SheetEnabled() ? ActorBaseAttribute(kPlayer, i) : kNoSheet);
    }
    float points = 0.0f, most = 0.0f;
    const bool known = Hooks().levelProgress && Hooks().levelProgress(&points, &most);
    const float level = Hooks().playerLevel ? static_cast<float>(Hooks().playerLevel()) : 1.0f;
    for (const char* row : {kOwnLevel, kPlayerLevel}) SetPerkGlobal(row, level);
    SetPerkGlobal(kOwnProgress, known ? points / most : 0.0f);
    NamePerksForPlayer();
    g_menuName = MenuName();
    Switch(false);
    Log("perks: %s", g_menuName.c_str());
}

void TickMorePerks(bool perksOpen, bool inPlay) {
    Follow(perksOpen);
    if (!inPlay || g_stage != Stage::Closed || --g_untilGive > 0) return;
    g_untilGive = kGiveEvery;
    if (g_calls) GiveGamePerks();
}

}  // namespace tesruntime::mw
