#include "sheet_view.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <iterator>
#include <sstream>
#include <string>
#include <vector>

#include "actor_stats.h"
#include "dialogue_state.h"
#include "hero_menu.h"
#include "leveling.h"
#include "menu_widgets.h"
#include "script_tables.h"
#include "sheet_layout.h"
#include "sheet_page.h"
#include "stat_rows.h"
#include "stat_tip.h"

namespace tesruntime::mw::sheet {

namespace {

namespace sl = sheet_layout;

constexpr const char* kPlayer = "player";
constexpr const char* kTopicNames[kTopics] = {"Condition", "Standing", "Records", "Radio"};

// Rows the wheel moves per notch, and how often what the sheet shows is looked at again.
constexpr int kWheelRows = 3;
constexpr ULONGLONG kLookMs = 100;

// A line's opacity, in percent.
constexpr double kFull = 100.0;
constexpr double kFaint = 40.0;

// An attribute raised or lowered by magic: Skyrim's own green and red.
constexpr unsigned kRaised = 0x6fdc6a;
constexpr unsigned kLowered = 0xff7a66;

// The part the highlight is in, for the arrow keys and the controller.
enum class Pane { kNone, kAttributes, kPage };

struct View {
    CustomMenu* menu = nullptr;
    int topic = 0;
    Lines lines;
    std::string drawn;
    ULONGLONG lookedAt = 0;
    int top = 0;
    Pane pane = Pane::kNone;
    int row = -1;
    // Whether the arrow keys moved the highlight last, so Accept uses it and the mouse resting elsewhere does not take it back.
    bool byKeys = false;
    double mouseX = -1, mouseY = -1;
    ThumbDrag drag;
};
View g_view;

// The layout of the movie that is open, and whether Enderal's Hero Menu, which tells the level, is under it.
const sl::Layout* g_at = &sl::kWindow;
bool g_overHero = false;

StatTip& Tip() {
    static StatTip tip(*g_view.menu);
    return tip;
}

std::string Path(const char* name, int index, const char* property) {
    return "_root." + std::string(name) + (index < 0 ? "" : std::to_string(index)) + property;
}

void Text(const char* name, int index, const std::string& text) {
    g_view.menu->SetText(Path(name, index, ".text").c_str(), text.c_str());
}

void Number(const char* name, int index, const char* property, double value) {
    g_view.menu->SetNumber(Path(name, index, property).c_str(), value);
}

void Show(const char* name, int index, bool shown) { Number(name, index, "._visible", shown ? 1 : 0); }

bool HasAttributes() { return SkillCount() > 0; }

bool WithVaultBoy() { return static_cast<Topic>(g_view.topic) == Topic::kCondition && LimbsShown(); }

// How far right the page's rows start, past the Vault Boy when he is there.
int Indent() { return WithVaultBoy() ? sl::kDollW : 0; }

bool WithWaveform() { return static_cast<Topic>(g_view.topic) == Topic::kRadio && RadioShown(); }

// Where the page's rows end, short of the waveform when it is there.
int RowsEnd() { return WithWaveform() ? g_at->wave.x : g_at->rows.x + g_at->rows.w; }

int Range() { return std::max(0, static_cast<int>(g_view.lines.size()) - g_at->pageRows); }

// ------------------------------------------------------------------- the left ----

void DrawAttribute(int i) {
    const bool shown = HasAttributes();
    const int value = shown ? static_cast<int>(ActorAttribute(kPlayer, i)) : 0;
    const int base = shown ? static_cast<int>(ActorBaseAttribute(kPlayer, i)) : 0;
    const int gain = shown && AttributeIncreases(i) > 0 ? AttributeGain(i) : 0;
    Text("AttrName", i, shown ? AttributeName(i) : "");
    Text("AttrValue", i, shown ? std::to_string(value) : "");
    Text("AttrGain", i, gain > 0 ? std::to_string(gain) : "");
    Number("AttrValue", i, ".textColor", value > base ? kRaised : value < base ? kLowered : Colors().header);
    Number("AttrFill", i, "._width", sl::kMeterW * std::clamp(value, 0, 100) / 100.0);
    for (const char* part : {"AttrIcon", "AttrTrack", "AttrFill"}) Show(part, i, shown);
    Show("AttrUp", i, gain > 0);
}

// Level, class and birthsign; a name without a value is left out.
void DrawInfo() {
    std::vector<StatisticRow> rows;
    if (!g_overHero) rows.push_back({GmstText("sLevel", "Level"), std::to_string(Hooks().playerLevel ? Hooks().playerLevel() : 1)});
    for (const StatisticRow& row : IdentityRows()) rows.push_back(row);
    Show("InfoLine", -1, !rows.empty());
    rows.resize(sl::kInfoRows);
    for (int i = 0; i < sl::kInfoRows; ++i) {
        Text("InfoName", i, rows[i].name);
        Text("InfoValue", i, rows[i].value);
    }
}

// ------------------------------------------------------------------- the tabs ----

std::vector<int> Shown() {
    std::vector<int> topics;
    for (int i = 0; i < kTopics; ++i) {
        if (TopicShown(static_cast<Topic>(i))) topics.push_back(i);
    }
    return topics;
}

// Where the first of `count` tabs stands so that all are centered over the page.
int FirstTab(std::size_t count) {
    const int wide = static_cast<int>(count) * sl::kTabStep - (sl::kTabStep - sl::kTabW);
    return g_at->tabs.x + (g_at->tabs.w - wide) / 2;
}

void DrawTabs(const std::vector<int>& topics) {
    const int first = FirstTab(topics.size());
    for (int i = 0; i < sl::kTabs; ++i) {
        const bool shown = i < static_cast<int>(topics.size());
        Show("TabName", i, shown);
        Show("TabBack", i, shown);
        if (!shown) continue;
        Text("TabName", i, kTopicNames[topics[i]]);
        Number("TabName", i, "._x", first + i * sl::kTabStep);
        Number("TabBack", i, "._x", first + i * sl::kTabStep);
        Number("TabName", i, ".textColor", topics[i] == g_view.topic ? Colors().header : Colors().disabled);
    }
}

// ------------------------------------------------------------------- the page ----

const Line* LineIn(int row) {
    const std::size_t at = static_cast<std::size_t>(g_view.top + row);
    return row >= 0 && row < g_at->pageRows && at < g_view.lines.size() ? &g_view.lines[at] : nullptr;
}

void DrawRow(int row, int left) {
    const Line* line = LineIn(row);
    for (const char* part : {"RowName", "RowValue"}) Show(part, row, line != nullptr);
    Show("RowLine", row, line && line->heading);
    if (!line) return;
    const int y = g_at->rows.y + row * sl::kRowH;
    Text("RowName", row, line->name);
    Text("RowValue", row, line->value);
    Number("RowName", row, "._x", left + sl::kTextX + (line->lit ? sl::kMark + sl::kTextX / 2 : 0));
    Number("RowName", row, ".textColor", line->heading || line->lit ? Colors().header : Colors().normal);
    Number("RowName", row, "._alpha", line->faint ? kFaint : kFull);
    Number("RowLine", row, "._x", left);
    Number("RowLine", row, "._width", RowsEnd() - left);
    if (line->lit) {
        Number("Mark", -1, "._x", left + sl::kTextX);
        Number("Mark", -1, "._y", y + (sl::kRowH - sl::kMark) / 2);
    }
    if (line->meter >= 0.0f) {
        const double x = left + sl::kTextX + TextWidth(line->name) + 3 * sl::kTextX;
        Number("PageTrack", -1, "._x", x);
        Number("PageFill", -1, "._x", x);
        Number("PageFill", -1, "._width", sl::kPageMeterW * line->meter);
        for (const char* part : {"PageTrack", "PageFill"}) Number(part, -1, "._y", y + (sl::kRowH - sl::kMeterH) / 2);
    }
}

void DrawPage() {
    g_view.top = std::clamp(g_view.top, 0, Range());
    bool lit = false, metered = false;
    for (int row = 0; row < g_at->pageRows; ++row) {
        const Line* line = LineIn(row);
        lit |= line && line->lit;
        metered |= line && line->meter >= 0.0f;
        DrawRow(row, g_at->rows.x + Indent());
    }
    Show("Mark", -1, lit);
    for (const char* part : {"PageTrack", "PageFill"}) Show(part, -1, metered);
    const int range = Range();
    PushScrollbar(*g_view.menu, g_at->scroll, "_root.PageScroll", "_root.PageThumb", range > 0,
                  range > 0 ? static_cast<double>(g_view.top) / range : 0);
    DrawVaultBoy(*g_view.menu, WithVaultBoy());
    DrawWaveform(*g_view.menu, WithWaveform());
}

void DrawHighlight() {
    const bool attribute = g_view.pane == Pane::kAttributes;
    const Line* line = g_view.pane == Pane::kPage ? LineIn(g_view.row) : nullptr;
    const bool shown = (attribute && HasAttributes()) || (line && (line->click || !line->tip.empty()));
    Show("Highlight", -1, shown);
    if (!shown) return;
    const int left = attribute ? g_at->attrs.x : g_at->rows.x + Indent();
    const int row = attribute ? sl::kAttrRowH : sl::kRowH;
    // A heading's own line stays clear of it.
    const int height = line && line->heading ? sl::kLineDy : row;
    Number("Highlight", -1, "._x", left);
    Number("Highlight", -1, "._y", (attribute ? g_at->attrs.y : g_at->rows.y) + g_view.row * row);
    Number("Highlight", -1, "._width", (attribute ? g_at->attrs.x + g_at->attrs.w : RowsEnd()) - left);
    Number("Highlight", -1, "._height", height);
}

// ----------------------------------------------------------- what it all shows ----

// Everything that can change while the sheet is open, as text: it is drawn again when this does.
std::string StateOf(const std::vector<int>& topics) {
    std::ostringstream state;
    for (const int topic : topics) state << topic << ' ';
    state << g_view.topic;
    for (int i = 0; HasAttributes() && i < sl::kAttributeRows; ++i) state << ' ' << ActorAttribute(kPlayer, i);
    for (const Line& line : g_view.lines) {
        state << '\n' << line.name << '\t' << line.value << '\t' << line.lit << line.faint << line.meter;
    }
    if (WithVaultBoy()) state << VaultBoyState();
    return state.str();
}

void Look(bool always) {
    const std::vector<int> topics = Shown();
    if (!topics.empty() && std::find(topics.begin(), topics.end(), g_view.topic) == topics.end()) g_view.topic = topics.front();
    g_view.lines = topics.empty() ? Lines{} : PageOf(static_cast<Topic>(g_view.topic));
    std::string state = StateOf(topics);
    if (!always && state == g_view.drawn) return;
    g_view.drawn = std::move(state);
    for (int i = 0; i < sl::kAttributeRows; ++i) DrawAttribute(i);
    DrawInfo();
    DrawTabs(topics);
    DrawPage();
    DrawHighlight();
}

void OpenTopic(int topic) {
    g_view.topic = topic;
    g_view.top = 0;
    if (g_view.pane == Pane::kPage) g_view.row = 0;
    Tip().Hide();
    LeaveVaultBoy(*g_view.menu);
    Look(true);
}

void ScrollTo(int top) {
    g_view.top = std::clamp(top, 0, Range());
    DrawPage();
    DrawHighlight();
}

// ------------------------------------------------------------------- pointing ----

// The box for what is highlighted, at a pointer at (`x`, `y`).
void Explain(double x, double y) {
    const Line* line = g_view.pane == Pane::kPage ? LineIn(g_view.row) : nullptr;
    if (g_view.pane == Pane::kAttributes && HasAttributes()) {
        Tip().HoverAttribute(g_view.row, x, y);
    } else if (!g_overHero && g_at->info.Contains(x, y)) {
        Tip().HoverLevel(true, x, y);
    } else if (line && !line->tip.empty()) {
        const std::string title = HtmlColored(line->name, Colors().header) + HtmlColored("\n" + line->value + "\n\n", Colors().normal);
        Tip().HoverText(g_view.top + g_view.row, title + line->tip, x, y);
    } else {
        Tip().HoverText(-1, "", x, y);
    }
}

void PointAt(double x, double y) {
    const Pane before = g_view.pane;
    const int row = g_view.row;
    g_view.pane = Pane::kNone;
    if (g_at->attrs.Contains(x, y)) {
        g_view.pane = Pane::kAttributes;
        g_view.row = (static_cast<int>(y) - g_at->attrs.y) / sl::kAttrRowH;
    } else if (g_at->page.Contains(x, y) && x >= g_at->rows.x + Indent() && x < RowsEnd() && y >= g_at->rows.y) {
        g_view.pane = Pane::kPage;
        g_view.row = (static_cast<int>(y) - g_at->rows.y) / sl::kRowH;
    }
    if (g_view.pane != before || g_view.row != row) DrawHighlight();
}

bool ClickTab(double x, double y) {
    if (y < g_at->tabs.y || y >= g_at->tabs.y + g_at->tabs.h) return false;
    const std::vector<int> topics = Shown();
    const int from = static_cast<int>(x) - FirstTab(topics.size());
    const std::size_t at = static_cast<std::size_t>(from / sl::kTabStep);
    if (from < 0 || at >= topics.size() || from % sl::kTabStep >= sl::kTabW) return false;
    OpenTopic(topics[at]);
    return true;
}

bool ClickScroll(double x, double y) {
    const int range = Range();
    if (range <= 0 || !g_at->scroll.Contains(x, y)) return false;
    const double fraction = static_cast<double>(g_view.top) / range;
    if (!g_view.drag.Begin(g_at->scroll, x, y, fraction)) ScrollTo(g_view.top + ScrollClick(g_at->scroll, y, fraction, g_at->pageRows));
    return true;
}

// What a click on the highlighted line does.
void Use() {
    const Line* line = g_view.pane == Pane::kPage ? LineIn(g_view.row) : nullptr;
    if (!line || !line->click) return;
    const auto click = line->click;
    click();
    Look(true);
}

// ----------------------------------------------------- the arrows and the D-pad ----

// The highlight moved to `row` by a key: the page follows it, and its box hangs from the row.
void MoveTo(Pane pane, int row) {
    g_view.byKeys = true;
    g_view.pane = pane;
    g_view.row = row;
    if (pane == Pane::kPage && (row < 0 || row >= g_at->pageRows)) {
        ScrollTo(g_view.top + (row < 0 ? row : row - g_at->pageRows + 1));
        g_view.row = std::clamp(row, 0, g_at->pageRows - 1);
    }
    DrawHighlight();
    const bool attribute = pane == Pane::kAttributes;
    const int height = attribute ? sl::kAttrRowH : sl::kRowH;
    Explain((attribute ? g_at->attrs.x : g_at->rows.x + Indent()) + 4 * height,
            (attribute ? g_at->attrs.y : g_at->rows.y) + (g_view.row + 1) * height - height / 2.0);
}

// The next row up or down that does or tells something.
void Step(int by) {
    if (g_view.pane != Pane::kPage) {
        const int from = g_view.pane == Pane::kNone ? -1 : g_view.row;
        if (from + by >= 0 && from + by < sl::kAttributeRows) MoveTo(Pane::kAttributes, from + by);
        return;
    }
    const int count = static_cast<int>(g_view.lines.size());
    for (int at = g_view.top + g_view.row + by; at >= 0 && at < count; at += by) {
        if (g_view.lines[at].click || !g_view.lines[at].tip.empty()) {
            MoveTo(Pane::kPage, at - g_view.top);
            return;
        }
    }
    ScrollTo(g_view.top + by);
}

// Right goes from the attributes to the page and on through the tabs; left goes back.
void Turn(int by) {
    const std::vector<int> topics = Shown();
    if (topics.empty()) return;
    const int at = static_cast<int>(std::find(topics.begin(), topics.end(), g_view.topic) - topics.begin());
    if (g_view.pane != Pane::kPage) {
        if (by > 0) MoveTo(Pane::kPage, 0);
    } else if (at + by < 0) {
        MoveTo(Pane::kAttributes, 0);
    } else if (at + by < static_cast<int>(topics.size())) {
        OpenTopic(topics[at + by]);
    }
}

}  // namespace

const sl::Layout& Placed() { return *g_at; }

void Open(CustomMenu& menu) {
    double x = 0;
    g_at = menu.GetNumber(sl::kHeroMarker, &x) ? &sl::kHeroWindow : &sl::kWindow;
    g_overHero = HeroMenuOpen();
    g_view.menu = &menu;
    g_view.pane = Pane::kNone;
    PickColors(menu);
    Tip().Hide();
    Look(true);
}

void Close() {
    g_view.drag.End();
    LeaveVaultBoy(*g_view.menu);
}

void Tick() {
    Tip().Tick();
    FlashVaultBoy(*g_view.menu);
    if (WithWaveform()) DrawWaveform(*g_view.menu, true);
    const ULONGLONG now = GetTickCount64();
    if (now - g_view.lookedAt < kLookMs) return;
    g_view.lookedAt = now;
    Look(false);
}

void Hover(double x, double y) {
    if (x == g_view.mouseX && y == g_view.mouseY) return;
    g_view.mouseX = x;
    g_view.mouseY = y;
    g_view.byKeys = false;
    if (g_view.drag.Active()) {
        ScrollTo(static_cast<int>(std::lround(g_view.drag.Fraction(y) * Range())));
        return;
    }
    PointAt(x, y);
    Explain(x, y);
    if (WithVaultBoy()) HoverVaultBoy(*g_view.menu, x, y);
}

void Click(double x, double y) {
    if (ClickTab(x, y) || ClickScroll(x, y)) return;
    if (WithVaultBoy() && ClickVaultBoy(x, y)) return;
    PointAt(x, y);
    Use();
    Explain(x, y);
}

void Release() { g_view.drag.End(); }

void Wheel(double x, double y, double delta) {
    if (!g_at->page.Contains(x, y)) return;
    ScrollTo(g_view.top - static_cast<int>(delta) * kWheelRows);
    Explain(x, y);
}

bool Press(const char* event) {
    if (_stricmp(event, "Up") == 0) Step(-1);
    else if (_stricmp(event, "Down") == 0) Step(1);
    else if (_stricmp(event, "Left") == 0) Turn(-1);
    else if (_stricmp(event, "Right") == 0) Turn(1);
    else if (_stricmp(event, "Accept") == 0 && g_view.byKeys) Use();
    else return false;
    return true;
}

}  // namespace tesruntime::mw::sheet
