// LegacyRuntime's shared part, for what every converted game needs:
//
//   * points every converted crime faction at the jail nearest the player
//     (crime.cpp, docs/commentary/tes_runtime_crime.md#nearest-jail);
//   * gives a clicked quest objective the journal text it was shown with
//     (journal_objectives.cpp,
//     docs/commentary/tes_runtime_journal.md#journal-stage-text);
//   * opens Skyrim's alchemy menu from a carried apparatus and scales the
//     potion by the tools, and owns the crafting-bench hook every part
//     shares (alchemy_hooks.cpp, crafting.cpp,
//     docs/commentary/tes_runtime_alchemy.md#alchemy-apparatus);
//   * turns and moves what a converted TES4 GameMode block steps every frame,
//     at a steady 30 Hz (spin.cpp,
//     docs/commentary/morrowind_runtime.md#move-and-rotate-are-rates);
//   * answers TES4 IsAnimPlaying on a reference with no behavior graph from its own
//     NiControllerManager (anim_playing.cpp, docs/commentary/tes_runtime_anim.md#is-anim-playing);
//   * keeps a conversation a converted force greet opened while a line's choices are offered, as Oblivion hides Goodbye then
//     (exit_hold.cpp, docs/commentary/tes_runtime_dialogue.md#no-exit-while-choices-are-offered);
//   * sets a converted script's SetNoRumors on an actor, as the engine's own command does
//     (no_rumors.cpp, docs/commentary/tes5_import_dialogue.md#no-rumors);
//   * gives SkyUI's item menus the icons and type names of converted items
//     (item_icons.cpp, docs/commentary/asset_convert_ui_item_icons.md#runtime-loader);
//   * runs headless quest cases when the test harness asks for them
//     (test_game.cpp, docs/commentary/headless_testing.md#tes4-quest-cases).

#include <iterator>

#include "addresses.h"
#include "alchemy.h"
#include "anim_playing.h"
#include "crafting.h"
#include "crime.h"
#include "exit_hold.h"
#include "ids_pre_ae.h"
#include "item_icons.h"
#include "journal_objectives.h"
#include "log.h"
#include "no_rumors.h"
#include "part.h"
#include "spin.h"
#include "test_game.h"

namespace tesruntime {

namespace {

bool g_engineResolved = false;
bool g_crimeInstalled = false;
bool g_journalInstalled = false;
bool g_exitHoldInstalled = false;
bool g_itemIconsInstalled = false;

void AddPreAe(std::uint32_t runtime) {
    g_versionDb.LoadPreAe(runtime, pre_ae::kTables, std::size(pre_ae::kTables));
}

void Load(const PartStart& start) {
    // Jails, spin, SetNoRumors and IsAnimPlaying have pre-AE tables (pre_ae_ids.txt); the rest stays off on
    // SE 1.5.97 and VR until its ids and offsets are checked there.
    g_engineResolved = start.engine && start.addressLibrary;
    g_crimeInstalled = start.engine && LoadCrimeSidecars();
    g_journalInstalled = InstallJournal();
    const bool spin = start.engine && InstallSpin(start.messaging);
    const bool anim = InstallAnimPlaying();
    g_exitHoldInstalled = InstallExitHold(start.messaging);
    const bool rumors = start.engine && InstallNoRumors(start.messaging);
    g_itemIconsInstalled = InstallItemIcons();
    Log("hooks: jails %s, journal stage text %s, GameMode spin %s, IsAnimPlaying %s, choice hold %s, SetNoRumors %s",
        g_crimeInstalled ? "installed" : "NOT installed",
        g_journalInstalled ? "installed" : "NOT installed",
        spin ? "installed" : "NOT installed",
        anim ? "installed" : "NOT installed", g_exitHoldInstalled ? "installed" : "NOT installed",
        rumors ? "installed" : "NOT installed");
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type == SKSEMessagingInterface::kMessage_NewGame) {
        JournalRevert();
    } else if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) {
        if (g_crimeInstalled) {
            ResolveCrimeForms();
            StartCrimeTick();
        }
        if (g_journalInstalled) StartJournalTick();
        if (g_exitHoldInstalled) StartExitHoldTick();
        if (g_itemIconsInstalled) StartItemIconsTick();
        if (g_engineResolved) {
            // The bench opener first: the apparatus hooks refuse to go in
            // without it.
            InstallCrafting();
            InstallAlchemy();
            InstallTestRunner();
        }
    }
}

}  // namespace

const Part& TesPart() {
    static const Part part = [] {
        Part p;
        p.name = "TES";
        p.addPreAe = AddPreAe;
        p.load = Load;
        p.message = OnMessage;
        p.save = JournalSave;
        p.loadRecord = JournalLoadRecord;
        p.revert = JournalRevert;
        return p;
    }();
    return part;
}

}  // namespace tesruntime
