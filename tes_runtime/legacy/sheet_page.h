// The pages of the character sheet's right side. A feature (limbs, radiation, factions, the radio) adds its
// lines to a topic; the sheet shows a tab for each topic with lines, and knows nothing of any game.
// See: docs/commentary/tes_runtime_side_panel.md

#pragma once

#include <functional>
#include <string>
#include <vector>

#include "custom_menu.h"
#include "sheet_layout.h"

namespace tesruntime::mw::sheet {

using ::tesruntime::CustomMenu;

// The tabs, in the order they stand.
enum class Topic { kCondition, kStanding, kRecords, kRadio };
constexpr int kTopics = 4;

// What a line under Standing is about; the page groups by it.
enum class Kind { kNone, kReputation, kFactions, kBounty };

struct Line {
    std::string name;
    std::string value;
    // Whose line it is, a game's title: told only where another game has a line of the same name.
    std::string game;
    Kind kind = Kind::kNone;
    // A tooltip's text under the name and value, as HTML; none without it.
    std::string tip;
    // What a click does, on the UI thread; empty for a line that only tells.
    std::function<void()> click;
    // The one line of the page with a mark: the station tuned to.
    bool lit = false;
    bool faint = false;
    bool heading = false;
    // Its meter, 0 to 1; none below 0. A page has one.
    float meter = -1.0f;
};
using Lines = std::vector<Line>;

// The topic's lines as the page lists them, headings included. UI thread.
Lines PageOf(Topic topic);

// Whether any loaded game has the topic at all.
bool TopicShown(Topic topic);

// An item the player carries, as a page lists it.
struct CarriedItem {
    std::string name;
    int count = 0;
};
CarriedItem Carried(void* form);

// Uses an item as from the inventory. UI thread.
void UseItem(void* form);

// Where the parts of the open sheet stand.
const sheet_layout::Layout& Placed();

// ------------------------------------------------------- what the features add ----

bool LimbsShown();
void AddLimbs(Lines& out);
bool RadiationShown();
void AddRadiation(Lines& out);
bool ReputationsShown();
void AddReputations(Lines& out);
bool RadioShown();
void AddRadio(Lines& out);
// Whether the player's radio is on, tuned to a station that reaches them.
bool RadioPlays();

// ------------------------------------------------------------- the waveform ----

// The wave beside the stations at this moment, a flat line while the radio is off. The menu's tick.
void DrawWaveform(CustomMenu& menu, bool shown);

// -------------------------------------------------------------- the Vault Boy ----

// He stands beside the Condition page where limbs can be crippled: drawn by the limbs and health of the moment.
void DrawVaultBoy(CustomMenu& menu, bool shown);
// His state, so a change draws him again.
std::string VaultBoyState();
// The pointer over him: a hurt limb the chosen medicine can go on flashes until it is left, as on the Pip-Boy.
void HoverVaultBoy(CustomMenu& menu, double x, double y);
void LeaveVaultBoy(CustomMenu& menu);
// The flashing limb at this moment. The menu's tick.
void FlashVaultBoy(CustomMenu& menu);
// A click on such a limb uses the medicine there; true when there was one.
bool ClickVaultBoy(double x, double y);

}  // namespace tesruntime::mw::sheet
