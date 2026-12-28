#include "stat_tip.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <string.h>
#include <vector>

#include "activation.h"
#include "actor_stats.h"
#include "addresses.h"
#include "custom_skills.h"
#include "dialogue_state.h"
#include "leveling.h"
#include "log.h"
#include "menu.h"
#include "menu_widgets.h"
#include "script_tables.h"
#include "stats_layout.h"
#include "store.h"

namespace tesruntime::mw {

namespace {

namespace sl = stats_layout;

// The attribute names' GMSTs and Morrowind.esm's text for them.
constexpr const char* kAttributeGmst[][2] = {
    {"sAttributeStrength", "Strength"}, {"sAttributeIntelligence", "Intelligence"},
    {"sAttributeWillpower", "Willpower"}, {"sAttributeAgility", "Agility"},
    {"sAttributeSpeed", "Speed"}, {"sAttributeEndurance", "Endurance"},
    {"sAttributePersonality", "Personality"}, {"sAttributeLuck", "Luck"}};
constexpr int kAttributes = 8;

// Skyrim's skills by actor value from 6: the English names, for an install
// packaged without skyrim_skills.txt.
constexpr const char* kSkyrimSkillNames[] = {
    "One-handed", "Two-handed", "Archery", "Block", "Smithing", "Heavy Armor",
    "Light Armor", "Pickpocket", "Lockpicking", "Sneak", "Alchemy", "Speech",
    "Alteration", "Conjuration", "Destruction", "Illusion", "Restoration", "Enchanting"};
constexpr int kFirstSkill = 6;
constexpr int kSkills = 18;

// Skyrim's own name per skill, in the install's language: skyrim_skills.txt
// (`av=name|description`), packaged with the menus.
// See: docs/commentary/morrowind_runtime.md#skyrim-skill-list
std::string g_skills[kSkills];

bool IsSkill(int av) { return av >= kFirstSkill && av < kFirstSkill + kSkills; }

// The 18 skills' AVIF records in Skyrim.esm, in actor value order, and the BSFixedString of
// TESFullName in one (a TESForm is 0x20 bytes, then the name's vtable), the same on every build.
constexpr std::uint32_t kFirstSkillInfo = 0x44C;
constexpr std::size_t kOffSkillInfoName = 0x28;

// The level's and a page row's hover keys, past the attributes'.
constexpr int kLevelKey = 200;
constexpr int kTextKey = 1000;

// A Skyrim skill's actor value by its name ("OneHanded"), or -1.
int SkillValue(const char* name) {
    for (int av = kFirstSkill; name && av < kFirstSkill + kSkills; ++av) {
        const char* own = SkillName(av);
        if (own && _stricmp(own, name) == 0) return av;
    }
    return -1;
}

// A faction's skills as StatsWindow::updateSkillArea lists them, each named
// by the Skyrim skills the player's value for it is read from, once each.
std::string FavoredSkills(const FactionDef& def) {
    std::vector<int> avs;
    for (int index : def.skills) {
        const char* names[2] = {};
        SkyrimSkillsOf(index, &names[0], &names[1]);
        for (const char* name : names) {
            const int av = SkillValue(name);
            if (av >= 0 && std::find(avs.begin(), avs.end(), av) == avs.end()) avs.push_back(av);
        }
    }
    std::string out;
    for (int av : avs) out += (out.empty() ? "" : ", ") + SkyrimSkillName(av);
    return out;
}

// What the next rank asks, after its name: the two attributes, the favored
// skills, and the skill levels, as OpenMW's FactionToolTip text has them.
std::string NextRankHtml(const FactionDef& def, int next) {
    const RankReq& req = def.ranks[next];
    std::string body = AttributeName(def.attribute[0]) + ": " + std::to_string(req.attribute1) +
                       ", " + AttributeName(def.attribute[1]) + ": " +
                       std::to_string(req.attribute2);
    std::string html = HtmlColored(GmstText("sNextRank", "Next Rank:") + " " +
                                       def.rankNames[next], Colors().header) +
                       HtmlColored("\n" + body, Colors().normal) +
                       HtmlColored("\n\n" + GmstText("sFavoriteSkills", "Favorite Skills"),
                                   Colors().header);
    std::string need;
    if (req.primarySkill > 0) {
        need += "\n" + GmstText("sNeedOneSkill", "Need one skill at") + " " +
                std::to_string(req.primarySkill);
    }
    if (req.favouredSkill > 0) {
        need += " " + GmstText("sand", "and") + " " +
                GmstText("sNeedTwoSkills", "Need two skills at") + " " +
                std::to_string(req.favouredSkill);
    }
    return html + HtmlColored("\n" + FavoredSkills(def) + "\n" + need, Colors().normal);
}

// Each attribute's description: Morrowind's own (sStrDesc and kin) where it
// still holds, so a translated Morrowind keeps its language, and Morrowind's
// words cut down to what the attribute does here where it does not. Fatigue
// is Skyrim's Stamina.
// See: docs/commentary/morrowind_runtime.md#attribute-tooltips
constexpr const char* kDescription[][2] = {
    {nullptr, "Affects how much you can carry."},
    {nullptr, "Affects your maximum amount of Magicka."},
    {nullptr, "Affects how quickly your Magicka returns."},
    {nullptr, "Affects your maximum Stamina."},
    {nullptr, "Affects how quickly your Stamina returns."},
    {nullptr, "Affects your Health gain per level."},
    {"sPerDesc", "Affects your ability to deal with other characters and how much they like you."},
    {nullptr, "Affects your chance of a critical hit, and every other action in a small way."}};

std::string Description(int attribute) {
    const auto& row = kDescription[attribute];
    return row[0] ? GmstText(row[0], row[1]) : row[1];
}

// ToolTips::position: 32 px below the pointer, shifted left by the pointer's
// share of the screen, kept on it, and above the pointer at the bottom edge.
constexpr double kBelow = 32;
constexpr double kAboveGap = 8;

// The progress bar's fill sits inside its 2 px box border, as the stat bars'.
constexpr double kBarInset = 2;
constexpr int kMaxed = 100;

constexpr const char* kPieces[] = {"TipTop", "TipMid", "TipBottom", "TipName",
                                   "TipText", "TipLabel", "TipProgress", "TipBar",
                                   "TipBarCover"};
// The pieces only some boxes have.
constexpr const char* kExtras[] = {"TipName", "TipLabel", "TipProgress", "TipBar", "TipBarCover"};

std::string Path(const std::string& name, const char* property) {
    return "_root." + name + property;
}

// The skills whose rises `attribute` is credited with, Skyrim's and the added ones.
std::string GovernedSkills(int attribute) {
    std::string out;
    const auto add = [&out](const std::string& name) { out += (out.empty() ? "" : ", ") + name; };
    for (int av = kFirstSkill; av < kFirstSkill + kSkills; ++av) {
        if (GoverningAttribute(av) == attribute) add(SkyrimSkillName(av));
    }
    for (int i = 0; i < kCustomSkillCount; ++i) {
        const auto skill = static_cast<CustomSkill>(i);
        if (CustomSkillActive(skill) && CustomSkillAttribute(skill) == attribute) add(CustomSkillName(skill));
    }
    return out;
}

}  // namespace

std::string AttributeName(int attribute) {
    if (attribute < 0 || attribute >= kAttributes) return std::string();
    return GmstText(kAttributeGmst[attribute][0], kAttributeGmst[attribute][1]);
}

int AttributeNamed(const std::string& name) {
    for (int attribute = 0; attribute < kAttributes; ++attribute) {
        if (_stricmp(AttributeName(attribute).c_str(), name.c_str()) == 0) return attribute;
    }
    return -1;
}

namespace {

// The packaged table's name of a skill, or English without the table.
std::string PackagedName(int av) {
    const std::string& name = g_skills[av - kFirstSkill];
    return name.empty() ? kSkyrimSkillNames[av - kFirstSkill] : name;
}

}  // namespace

// The skill's own record in the running game, which Enderal and other mods rename.
std::string SkyrimSkillName(int av) {
    if (!IsSkill(av)) return std::string();
    void* info = FormFromFile("Skyrim.esm", kFirstSkillInfo + static_cast<std::uint32_t>(av - kFirstSkill));
    const char* live = info ? At<const char*>(info, kOffSkillInfoName) : nullptr;
    return live && *live ? live : PackagedName(av);
}

void LoadSkyrimSkills(const std::string& path) {
    std::ifstream in(path);
    std::string line;
    int loaded = 0;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        const std::size_t eq = line.find('=');
        const std::size_t bar = line.find('|', eq);
        const int av = eq == std::string::npos ? -1 : std::atoi(line.substr(0, eq).c_str());
        if (!IsSkill(av) || bar == std::string::npos) continue;
        g_skills[av - kFirstSkill] = line.substr(eq + 1, bar - eq - 1);
        ++loaded;
    }
    Log("sheet: %d Skyrim skill name(s) from %s", loaded, path.c_str());
}

void StatTip::Hide() {
    for (const char* piece : kPieces) {
        mMenu.SetNumber(Path(piece, "._visible").c_str(), 0);
    }
    for (int i = 0; i < sl::kTipIcons; ++i) {
        mMenu.SetNumber(Path("TipIcon" + std::to_string(i), "._visible").c_str(), 0);
    }
    mShown = -1;
    mDirty = false;
}

void StatTip::HoverAttribute(int attribute, double x, double y) {
    const bool on = attribute >= 0 && attribute < kAttributes;
    Hover(on ? attribute : -1, x, y, [this, attribute]() { FillAttribute(attribute); });
}

void StatTip::HoverText(int row, const std::string& html, double x, double y) {
    Hover(row >= 0 ? kTextKey + row : -1, x, y, [this, &html]() { SetText(html); });
}

void StatTip::HoverLevel(bool over, double x, double y) {
    Hover(over ? kLevelKey : -1, x, y, [this]() { FillLevel(); });
}

// From one box straight to another, the new one is laid out at once: waiting for
// the tick, as the first one does, would leave a frame with no box.
template <typename Fill>
void StatTip::Hover(int key, double x, double y, Fill fill) {
    if (key < 0) {
        if (mShown >= 0) Hide();
        return;
    }
    mX = x;
    mY = y;
    mDirty = true;
    if (key == mShown) return;
    const bool open = mShown >= 0;
    if (open) HideExtras();
    mShown = key;
    mIcon.clear();
    mProgress = -1;
    fill();
    double height = 0;
    if (open && mMenu.GetNumber("_root.TipText.textHeight", &height)) Place(height);
}

void StatTip::HideExtras() {
    for (const char* piece : kExtras) mMenu.SetNumber(Path(piece, "._visible").c_str(), 0);
    if (!mIcon.empty()) mMenu.SetNumber(Path(mIcon, "._visible").c_str(), 0);
}

void StatTip::SetText(const std::string& html) {
    mMenu.SetText("_root.TipText.htmlText", html.c_str());
}

void StatTip::FillAttribute(int attribute) {
    mIcon = "TipIcon" + std::to_string(attribute);
    mMenu.SetText("_root.TipName.text", AttributeName(attribute).c_str());
    std::string html = HtmlColored(Description(attribute), Colors().normal);
    const std::string skills = GovernedSkills(attribute);
    if (!skills.empty()) {
        html += HtmlColored("\n\n" + GmstText("sSkills", "Skills") + ": ", Colors().header) +
                HtmlColored(skills, Colors().normal);
    }
    SetText(html);
}

std::string FactionTip(const FactionDef* def, int rank) {
    const int next = std::max(0, rank) + 1;
    const bool more = def && next < static_cast<int>(def->rankNames.size()) &&
                      next < static_cast<int>(std::size(def->ranks)) && !def->rankNames[next].empty();
    return more ? NextRankHtml(*def, next) : std::string();
}

// LevelToolTip: the label and bar above, then one "Attribute xN" line per
// multiplier above 1. The bar is Skyrim's experience, which decides the level.
void StatTip::FillLevel() {
    float points = 0.0f, most = 0.0f;
    const bool known = Hooks().levelProgress && Hooks().levelProgress(&points, &most);
    mProgress = known ? std::clamp(static_cast<int>(points * 100.0f / most), 0, kMaxed - 1) : 0;
    std::string detail;
    for (int attribute = 0; attribute < kAttributes; ++attribute) {
        const int gain = AttributeGain(attribute);
        if (gain <= 1) continue;
        if (!detail.empty()) detail += "\n";
        detail += AttributeName(attribute) + " x" + std::to_string(gain);
    }
    mMenu.SetText("_root.TipLabel.text",
                  GmstText("sLevelProgress", "Progress towards level increase").c_str());
    const std::string value = known ? std::to_string(static_cast<int>(points)) + "/" +
                                          std::to_string(static_cast<int>(std::lround(most)))
                                    : std::string();
    mMenu.SetText("_root.TipProgress.text", value.c_str());
    SetText(detail.empty() ? std::string()
                           : "<p align=\"center\">" + HtmlColored(detail, Colors().normal) + "</p>");
}

void StatTip::Tick() {
    double height = 0;
    if (!mDirty || !mMenu.GetNumber("_root.TipText.textHeight", &height)) return;
    Place(height);
    mDirty = false;
}

// The label, and below it the bar with its number and the cover over the part
// past the progress.
void StatTip::PlaceProgress(double left, double top) {
    const auto put = [this](const char* name, double x, double y) {
        mMenu.SetNumber(Path(name, "._x").c_str(), x);
        mMenu.SetNumber(Path(name, "._y").c_str(), y);
        mMenu.SetNumber(Path(name, "._visible").c_str(), 1);
    };
    const double labelY = top + sl::kTipGap;
    put("TipLabel", left + sl::kTipPad, labelY + sl::kTipLabelDy);
    const double barX = left + (sl::kTipW - sl::kTipBarW) / 2.0;
    const double barY = labelY + sl::kTipLabelH;
    const double fill = sl::kTipBarW - 2 * kBarInset;
    const double filled = fill * mProgress / kMaxed;
    put("TipBar", barX, barY);
    put("TipBarCover", barX + kBarInset + filled, barY + kBarInset);
    mMenu.SetNumber("_root.TipBarCover._width", std::max(1.0, fill - filled));
    put("TipProgress", barX, barY + sl::kTipBarTextDy);
}

// The box from its top piece down: an icon heads an attribute's,
// and a box without one is at least as tall as its top and bottom pieces.
void StatTip::Place(double textHeight) {
    const double extra = mProgress < 0 ? 0 : sl::kTipGap + sl::kTipLabelH + sl::kTipBarH;
    const double head = mIcon.empty() ? sl::kTipPad : sl::kTipTop;
    const double w = sl::kTipW;
    const double h = std::max(head + textHeight + extra, sl::kTipTop + 1.0) + sl::kTipPad;
    double left = mX - mX / sl::kStageW * w;
    double top = mY + kBelow;
    left = std::min(left, sl::kStageW - w);
    if (top + h > sl::kStageH) top = mY - h - kAboveGap;
    const auto put = [this](const std::string& name, double x, double y) {
        mMenu.SetNumber(Path(name, "._x").c_str(), x);
        mMenu.SetNumber(Path(name, "._y").c_str(), y);
        mMenu.SetNumber(Path(name, "._visible").c_str(), 1);
    };
    put("TipTop", left, top);
    put("TipMid", left, top + sl::kTipTop);
    mMenu.SetNumber("_root.TipMid._height", h - sl::kTipTop - sl::kTipPad);
    put("TipBottom", left, top + h - sl::kTipPad);
    if (!mIcon.empty()) {
        put(mIcon, left + sl::kTipPad, top + sl::kTipPad);
        put("TipName", left + sl::kTipNameX, top + sl::kTipNameDy);
    }
    const double body = top + head;
    if (mProgress >= 0) PlaceProgress(left, body - sl::kTipGap);
    put("TipText", left + sl::kTipPad, mProgress < 0 ? body : body + extra - sl::kTipGap);
}

}  // namespace tesruntime::mw
