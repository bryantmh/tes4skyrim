// OpenMW's AttributeToolTip, FactionToolTip and LevelToolTip, in a box beside
// the pointer: an attribute's icon, name, what it does and the skills it
// governs; a faction's rank and what the next one asks; the level's progress and the
// attribute multipliers earned. The stats window and the level-up dialog each
// carry the movie's Tip* pieces (gen_morrowind_stats_swf.py), and each owns
// one of these over its own menu.
// See: docs/commentary/morrowind_runtime.md#attribute-tooltips
// See: docs/commentary/morrowind_runtime.md#skill-tooltips
// See: docs/commentary/morrowind_runtime.md#faction-and-level-tooltips

#pragma once

#include <string>

#include "custom_menu.h"

namespace tesruntime::mw {

using ::tesruntime::CustomMenu;
struct FactionDef;

// An attribute's name by TES3 index: its GMST, else Morrowind.esm's text.
std::string AttributeName(int attribute);

// The TES3 index of the attribute named `name` (any case), or -1.
int AttributeNamed(const std::string& name);

// A Skyrim skill's name by actor value (6..23): skyrim_skills.txt's, which is
// Skyrim's own in the install's language, else English.
// See: docs/commentary/morrowind_runtime.md#skyrim-skill-list
std::string SkyrimSkillName(int av);

// Reads skyrim_skills.txt (`av=name|description`); once, at install.
void LoadSkyrimSkills(const std::string& path);

// What faction `def` (null when the plugin has none) asks of a member at 0-based `rank` for the next, as HTML;
// "" at the last one.
std::string FactionTip(const FactionDef* def, int rank);

class StatTip {
public:
    explicit StatTip(CustomMenu& menu) : mMenu(menu) {}

    // The pointer is over `attribute` (TES3 index; -1 for none) at stage pixels x, y.
    void HoverAttribute(int attribute, double x, double y);

    // The pointer is over the page's `row`, whose box says `html`; over the level row; or, -1 or false, off it.
    void HoverText(int row, const std::string& html, double x, double y);
    void HoverLevel(bool over, double x, double y);

    // Hides every piece; the owner calls it whenever its menu opens.
    void Hide();

    // Lays the box out once the movie has measured the description. The
    // owner's menu tick.
    void Tick();

private:
    // Shows `key`'s box, filled by `fill` when it is not the one shown.
    template <typename Fill>
    void Hover(int key, double x, double y, Fill fill);
    // Hides the pieces the next box may not have.
    void HideExtras();
    void FillAttribute(int attribute);
    void FillLevel();
    void SetText(const std::string& html);
    void Place(double textHeight);
    void PlaceProgress(double left, double top);

    CustomMenu& mMenu;
    int mShown = -1;
    // The icon sprite shown ("" for none), and the level's progress above the text: -1 none, else 0..99.
    std::string mIcon;
    int mProgress = -1;
    double mX = 0;
    double mY = 0;
    bool mDirty = false;
};

}  // namespace tesruntime::mw
