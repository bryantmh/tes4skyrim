#include "attribute_screen.h"

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

#include "actor_stats.h"
#include "conversation.h"
#include "dialogue_state.h"
#include "leveling.h"
#include "log.h"
#include "menu.h"
#include "menu_widgets.h"
#include "script_tables.h"
#include "stat_tip.h"
#include "stats_layout.h"

namespace tesruntime::mw {

namespace {

namespace sl = stats_layout;

constexpr const char* kPlayer = "player";

// A fresh start: every attribute at 40 and 10 points to place (8 x 40 + 10 =
// 330, a Morrowind race and class); each stays within Fallout's 1-10, x 10.
constexpr int kStart = 40;
constexpr int kFreePoints = 10;
constexpr int kFloor = 10;
constexpr int kCeiling = 100;

constexpr Rect kOk{sl::kOkX, sl::kOkY, sl::kOkW, sl::kOkH};

std::vector<int> g_values(kAttributeCount, kStart);
int g_points = 0;
bool g_pending = false;
int g_hover = -1;
bool g_hoverOk = false;

CustomMenu& Menu() {
    static CustomMenu menu("MorrowindAttributeMenu", "morrowind_levelup");
    return menu;
}

StatTip& Tip() {
    static StatTip tip(Menu());
    return tip;
}

std::string Field(const char* name, int index, const char* property) {
    return "_root." + std::string(name) + std::to_string(index) + property;
}

int RowX(int attribute) {
    return sl::kGridX + (attribute / sl::kGridPerColumn) * sl::kGridColumnStep;
}

int RowY(int attribute) {
    return sl::kGridY + (attribute % sl::kGridPerColumn) * sl::kGridRowH;
}

// The name raises an attribute; the column before it, marked "-", lowers it.
Rect RaiseRect(int attribute) {
    return {RowX(attribute) + sl::kMultiplierW, RowY(attribute), sl::kNameW, sl::kGridRowH};
}

Rect LowerRect(int attribute) {
    return {RowX(attribute), RowY(attribute), sl::kMultiplierW, sl::kGridRowH};
}

bool CanRaise(int attribute) { return g_points > 0 && g_values[attribute] < kCeiling; }

bool CanLower(int attribute) { return g_values[attribute] > kFloor; }

void PushAttribute(int attribute) {
    const std::string name = AttributeName(attribute);
    Menu().SetText(Field("Mult", attribute, ".text").c_str(), CanLower(attribute) ? "-" : "");
    Menu().SetText(Field("AttrName", attribute, ".text").c_str(), name.c_str());
    Menu().SetText(Field("AttrValue", attribute, ".text").c_str(),
                   std::to_string(g_values[attribute]).c_str());
    unsigned color = attribute == g_hover ? Colors().normalOver : Colors().normal;
    if (!CanRaise(attribute)) color = Colors().disabled;
    Menu().SetNumber(Field("AttrName", attribute, ".textColor").c_str(), color);
    Menu().SetNumber(Field("AttrValue", attribute, "._x").c_str(),
                     RowX(attribute) + sl::kMultiplierW + TextWidth(name) + 4);
}

// The box's picture, for an icon set with no class pictures: the hovered attribute's, else Strength's.
void PushPicture() {
    const int shown = g_hover >= 0 ? g_hover : 0;
    for (int attribute = 0; attribute < kAttributeCount; ++attribute) {
        Menu().SetNumber(("_root.AttrPic" + std::to_string(attribute) + "._visible").c_str(),
                         attribute == shown ? 1 : 0);
    }
}

void PushAll() {
    PushPicture();
    const std::string left = "Attribute points left: " + std::to_string(g_points);
    Menu().SetText("_root.LevelText.text", left.c_str());
    Menu().SetText("_root.Description.text",
                   "Click an attribute to raise it, or the - beside it to lower it.");
    for (int attribute = 0; attribute < kAttributeCount; ++attribute) PushAttribute(attribute);
    for (int i = 0; i < sl::kCoins; ++i) {
        Menu().SetNumber(("_root.Coin" + std::to_string(i) + "._visible").c_str(), 0);
    }
    for (int i = 0; i < sl::kClassImageCount; ++i) {
        Menu().SetNumber(("_root.Class_" + std::string(sl::kClassImages[i]) + "._visible").c_str(), 0);
    }
    Menu().SetText("_root.OkCaption.text", GmstText("sOK", "OK").c_str());
    unsigned ok = g_hoverOk ? Colors().normalOver : Colors().normal;
    if (g_points > 0) ok = Colors().disabled;
    Menu().SetNumber("_root.OkCaption.textColor", ok);
}

// One point onto (`step` 1) or off (-1) an attribute, where the bounds allow it.
void Step(int attribute, int step) {
    if (step > 0 && !CanRaise(attribute)) return;
    if (step < 0 && !CanLower(attribute)) return;
    g_values[attribute] += step;
    g_points -= step;
    PushAll();
}

int RowAt(double x, double y, bool lower) {
    for (int attribute = 0; attribute < kAttributeCount; ++attribute) {
        if ((lower ? LowerRect(attribute) : RaiseRect(attribute)).Contains(x, y)) return attribute;
    }
    return -1;
}

// OK, once every point is placed; false while points are left.
bool Confirm() {
    if (g_points > 0) return false;
    Log("attributes: chose %d %d %d %d %d %d %d %d", g_values[0], g_values[1], g_values[2], g_values[3],
        g_values[4], g_values[5], g_values[6], g_values[7]);
    ChooseAttributes(g_values);
    Menu().Close();
    return true;
}

void OnClick(double x, double y) {
    if (const int raise = RowAt(x, y, false); raise >= 0) return Step(raise, 1);
    if (const int lower = RowAt(x, y, true); lower >= 0) return Step(lower, -1);
    if (kOk.Contains(x, y)) Confirm();
}

void OnWheel(double x, double y, double delta) {
    int attribute = RowAt(x, y, false);
    if (attribute < 0) attribute = RowAt(x, y, true);
    if (attribute >= 0 && delta != 0.0) Step(attribute, delta > 0.0 ? 1 : -1);
}

void OnHover(double x, double y) {
    const int hover = RowAt(x, y, false);
    const bool ok = kOk.Contains(x, y);
    Tip().HoverAttribute(hover, x, y);
    if (hover == g_hover && ok == g_hoverOk) return;
    g_hover = hover;
    g_hoverOk = ok;
    PushAll();
}

// A fresh start, or the character's own attributes to redistribute.
void Reset() {
    const bool again = AttributesChosen();
    for (int attribute = 0; attribute < kAttributeCount; ++attribute) {
        const int base = static_cast<int>(std::lround(ActorBaseAttribute(kPlayer, attribute)));
        g_values[attribute] = again ? std::clamp(base, kFloor, kCeiling) : kStart;
    }
    g_points = again ? 0 : kFreePoints;
    g_hover = -1;
    g_hoverOk = false;
}

}  // namespace

bool InstallAttributeScreen() {
    MenuInput input;
    input.click = OnClick;
    input.hover = OnHover;
    input.wheel = OnWheel;
    input.opened = []() {
        PickColors(Menu());
        Tip().Hide();
        PushAll();
    };
    input.tick = []() { Tip().Tick(); };
    Menu().SetInput(input);
    return Menu().Install();
}

void AskAttributeScreen() {
    DiscardAttributeGlobalWrites();
    if (!AttributesChosen() && !ChosenClass().empty()) {
        Log("attributes: screen skipped -- class %s already set this character's attributes",
            ChosenClass().c_str());
        return;
    }
    g_pending = true;
}

bool TickAttributeScreen() {
    if (Menu().IsOpen()) return true;
    if (!g_pending) return false;
    if (!Hooks().playerInWorld || !Hooks().playerInWorld()) return true;
    if (Hooks().gamePaused && Hooks().gamePaused()) return true;
    if (ConversationOpen()) return true;
    g_pending = false;
    Reset();
    Log("attributes: screen opened, %d point(s) to place", g_points);
    Menu().Open();
    return true;
}

bool AttributeScreenOpen() { return Menu().IsOpen(); }

bool PickAttributeScreen(const std::string& name) {
    if (!Menu().IsOpen()) return false;
    if (_stricmp(name.c_str(), GmstText("sOK", "OK").c_str()) == 0) return Confirm();
    const bool lower = !name.empty() && name[0] == '-';
    const int attribute = AttributeNamed(lower ? name.substr(1) : name);
    if (attribute < 0 || !(lower ? CanLower(attribute) : CanRaise(attribute))) return false;
    Step(attribute, lower ? -1 : 1);
    return true;
}

}  // namespace tesruntime::mw
