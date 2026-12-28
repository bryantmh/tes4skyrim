// The spellmaking window: the known effects (or the spells already made) on
// the left, the spell being made on the right. The effects are read and the
// spell is made on the game thread; the movie is written at UI time.
// See: docs/commentary/tes_runtime_spellmaking.md#window

#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "engine.h"
#include "game_calls_internal.h"
#include "log.h"
#include "main_thread.h"
#include "menu.h"
#include "menu_widgets.h"
#include "mod_event.h"
#include "persuasion.h"
#include "script_tables.h"
#include "spellmaking.h"
#include "spellmaking_layout.h"

namespace tesruntime::spellmaking {

namespace {

namespace sl = mw::spellmaking_layout;
using mw::Colors;
using mw::GmstText;
using mw::PostToMainThread;
using mw::PostToUiThread;
using mw::Rect;

constexpr const char* kEvent = "LegacyRuntimeSpellmaking";
constexpr char32_t kBackspace = 8, kFirstPrintable = 0x20, kDelete = 0x7f, kLastLatin1 = 0xff;
constexpr double kNameRoom = 290;

constexpr Rect kRange{sl::kEditRangeX, sl::kEditRangeY, sl::kEditRangeW, sl::kEditRangeH};
constexpr Rect kStat{sl::kEditStatX, sl::kEditStatY, sl::kEditStatW, sl::kEditStatH};

// The window's four buttons, by the field their caption is.
enum Button { kMode, kRemove, kCreate, kCancel, kButtons };
struct ButtonSpot {
    const char* field;
    Rect rect;
};
constexpr ButtonSpot kSpots[kButtons] = {
    {"Mode", {sl::kModeX, sl::kModeY, sl::kModeW, sl::kModeH}},
    {"Remove", {sl::kRemoveX, sl::kRemoveY, sl::kRemoveW, sl::kRemoveH}},
    {"Create", {sl::kCreateX, sl::kCreateY, sl::kCreateW, sl::kCreateH}},
    {"Cancel", {sl::kCancelX, sl::kCancelY, sl::kCancelW, sl::kCancelH}}};

// Everything the window shows. Read and written at UI time.
struct State {
    Seller seller;
    std::vector<Row> rows;
    std::vector<Made> made;
    std::vector<Part> parts;
    std::string name, message;
    Quote quote;
    int gold = 0;
    int chosen = -1;     // the effect of the spell being edited
    bool showMade = false;
    int hover = -1;      // a Button
    int dragging = -1;   // a bar held by the mouse
};
State g_state;
bool g_installed = false;

mw::ListPane g_list{{sl::kListViewX, sl::kListViewY, sl::kListViewW, sl::kListViewH},
                    {sl::kListScrollX, sl::kListScrollY, sl::kListScrollW, sl::kListScrollH},
                    sl::kRowH,
                    sl::kListRows};

CustomMenu& Menu() {
    static CustomMenu menu("LegacySpellmakingMenu", "morrowind_spellmaking");
    return menu;
}

void SetText(const std::string& field, const std::string& text) {
    Menu().SetText(("_root." + field + ".text").c_str(), text.c_str());
}
void SetNumber(const std::string& path, double value) { Menu().SetNumber(("_root." + path).c_str(), value); }

Part* Chosen() {
    const auto index = static_cast<std::size_t>(g_state.chosen);
    return g_state.chosen >= 0 && index < g_state.parts.size() ? &g_state.parts[index] : nullptr;
}

// ------------------------------------------------------------- the text ----

std::string RangeName(const Range& range) {
    std::string name = "On ground";
    if (range.delivery == kSelf) name = GmstText("sRangeSelf", "Self");
    if (range.delivery == kTargetActor) name = GmstText("sRangeTouch", "Touch");
    if (range.delivery == kAimed) name = GmstText("sRangeTarget", "Target");
    return range.cast == kConcentration ? name + ", concentration" : name;
}

// The three numbers of an effect, as the bars hold them.
struct Bar {
    const char* gmst;
    const char* label;
    bool used;
    int value, low, high;
};

Bar BarOf(const Part& part, int index) {
    const Pricing& pricing = part.Chosen().pricing;
    const Numbers most = Limits(pricing.rules);
    switch (index) {
        case 0: return {"sMagnitude", "Magnitude", pricing.magnitude, static_cast<int>(part.numbers.magnitude), 1,
                        static_cast<int>(most.magnitude)};
        case 1: return {"sDuration", "Duration", pricing.duration, part.numbers.duration, 1, most.duration};
        // An effect cast on oneself that takes an area works on nobody without one.
        default: return {"sArea", "Area", pricing.area, part.numbers.area, part.Chosen().delivery == kSelf ? 5 : 0,
                         most.area};
    }
}

void SetBar(Part* part, int index, int value) {
    const Bar bar = BarOf(*part, index);
    if (!bar.used) return;
    value = std::clamp(value, bar.low, bar.high);
    if (index == 0) part->numbers.magnitude = static_cast<float>(value);
    if (index == 1) part->numbers.duration = value;
    if (index == 2) part->numbers.area = value;
}

std::string Summary(const Part& part) {
    std::string text = part.Name();
    const Bar magnitude = BarOf(part, 0), duration = BarOf(part, 1), area = BarOf(part, 2);
    if (magnitude.used) text += " " + std::to_string(magnitude.value);
    if (duration.used) text += " for " + std::to_string(duration.value) + "s";
    if (area.used && area.value) text += " in " + std::to_string(area.value) + "ft";
    return text + ", " + RangeName(part.Chosen());
}

std::string Fitted(std::string text, double room) {
    if (mw::TextWidth(text) <= room) return text;
    while (!text.empty() && mw::TextWidth(text + "...") > room) text.pop_back();
    return text + "...";
}

// `text` in at most `count` lines of `room`, the last one cut short.
std::vector<std::string> Wrapped(const std::string& text, double room, int count) {
    std::vector<std::string> lines(1);
    std::size_t at = 0;
    while (at < text.size()) {
        const std::size_t space = std::min(text.find(' ', at), text.size());
        const std::string word = text.substr(at, space - at);
        std::string& line = lines.back();
        if (static_cast<int>(lines.size()) == count) {
            line = Fitted(line.empty() ? text.substr(at) : line + " " + text.substr(at), room);
            break;
        }
        if (line.empty() || mw::TextWidth(line + " " + word) <= room) {
            line += (line.empty() ? "" : " ") + word;
        } else {
            lines.push_back("");
            continue;
        }
        at = space + 1;
    }
    lines.resize(static_cast<std::size_t>(count));
    return lines;
}

// ------------------------------------------------------------ the movie ----

void PushList() {
    std::vector<std::string> names;
    if (g_state.showMade) {
        for (const Made& made : g_state.made) names.push_back(Fitted(made.name, sl::kListViewW - 6));
    } else {
        for (const Row& row : g_state.rows) names.push_back(Fitted(row.label, sl::kListViewW - 6));
    }
    g_list.count = static_cast<int>(names.size());
    if (!g_state.showMade) g_list.chosen = -1;
    g_list.Scroll(0);
    g_list.Push(Menu(), names);
    SetText("LeftHeader", g_state.showMade ? "Your spells" : "Known effects");
}

void PushBar(const Part* part, int index) {
    const std::string n = std::to_string(index);
    const Bar bar = part ? BarOf(*part, index) : Bar{"", "", false, 0, 0, 1};
    SetNumber("Bar" + n + "._visible", bar.used);
    SetNumber("BarCover" + n + "._visible", bar.used);
    SetText("BarLabel" + n, bar.used ? GmstText(bar.gmst, bar.label) : "");
    SetText("Minus" + n, bar.used ? "-" : "");
    SetText("Plus" + n, bar.used ? "+" : "");
    SetText("BarValue" + n, bar.used ? std::to_string(bar.value) : "");
    if (!bar.used) return;
    const double fill = sl::kBarFill0W * static_cast<double>(bar.value - bar.low) / (bar.high - bar.low);
    SetNumber("BarCover" + n + "._x", sl::kBarFill0X + fill);
    SetNumber("BarCover" + n + "._width", sl::kBarFill0W - fill);
}

void PushSpell() {
    for (int i = 0; i < sl::kParts; ++i) {
        const std::string field = "Part" + std::to_string(i);
        const bool shown = i < static_cast<int>(g_state.parts.size());
        SetText(field, shown ? Fitted(Summary(g_state.parts[static_cast<std::size_t>(i)]), sl::kPart0W - 6) : "");
        SetNumber(field + ".textColor", i == g_state.chosen ? Colors().normalPressed : Colors().normal);
    }
    const Part* part = Chosen();
    SetText("EditName", part ? part->Name() : "");
    SetText("EditRange", part ? "Range: " + RangeName(part->Chosen()) : "");
    SetText("EditStat", part && !part->ChosenStat().name.empty() ? "Affects: " + part->ChosenStat().name : "");
    for (int bar = 0; bar < sl::kBars; ++bar) PushBar(part, bar);
    const std::vector<std::string> about = Wrapped(part ? part->About() : "", sl::kPart0W - 6, sl::kAboutLines);
    for (int i = 0; i < sl::kAboutLines; ++i) {
        SetText("About" + std::to_string(i), about[static_cast<std::size_t>(i)]);
    }
}

std::string CostLine() {
    const Quote& quote = g_state.quote;
    if (g_state.parts.empty()) return "";
    std::string text = "Magicka " + std::to_string(static_cast<int>(quote.cost)) + "    Price " +
                       std::to_string(quote.gold) + " of " + std::to_string(g_state.gold) + " gold";
    if (quote.skill && !quote.school.empty()) text += "    " + quote.school + " " + std::to_string(quote.skill);
    return text;
}

void Push() {
    if (!Menu().IsOpen()) return;
    SetText("Title", GmstText("sSpellmakingMenuTitle", "Spellmaking"));
    SetText("NameLabel", GmstText("sName", "Name"));
    SetText("NameText", g_state.name + "_");
    SetText("RightHeader", "This spell");
    PushList();
    PushSpell();
    SetText("Cost", CostLine());
    SetText("Message", g_state.message);
    const std::string captions[kButtons] = {g_state.showMade ? "Known effects" : "Your spells",
                                            g_state.showMade ? "Delete spell" : "Remove effect",
                                            GmstText("sCreate", "Create"), GmstText("sCancel", "Cancel")};
    for (int b = 0; b < kButtons; ++b) {
        const std::string caption = std::string(kSpots[b].field) + "Caption";
        SetText(caption, captions[b]);
        SetNumber(caption + ".textColor", b == g_state.hover ? Colors().normalOver : Colors().normal);
    }
}

// Prices the spell on the game thread, then shows it.
void Reprice() {
    Push();
    PostToMainThread([parts = g_state.parts, seller = g_state.seller] {
        const Quote quote = PriceOf(parts, seller);
        const int gold = mw::PlayerGold();
        PostToUiThread([quote, gold] {
            g_state.quote = quote;
            g_state.gold = gold;
            Push();
        });
    });
}

// ---------------------------------------------------------- what a click does ----

// Whether one spell can hold both: every effect shares one casting type, and only a spell cast at once can work on
// the caster and others.
bool Together(const Range& a, const Range& b) {
    const bool whole = a.cast == kFireAndForget && a.delivery != kTargetLocation && b.delivery != kTargetLocation;
    return a.cast == b.cast && (whole || a.delivery == b.delivery);
}

// The first range at or after `from`, going round, that goes together with `other` (null: any does); -1 for none.
int NextRange(const Stat& stat, int from, const Range* other) {
    const int count = static_cast<int>(stat.ranges.size());
    for (int step = 0; step < count; ++step) {
        const int at = (from + step) % count;
        if (!other || Together(stat.ranges[static_cast<std::size_t>(at)], *other)) return at;
    }
    return -1;
}

// The range of another effect of the spell, or null when `part` is alone.
const Range* OtherRange(const Part* part) {
    for (const Part& other : g_state.parts) {
        if (&other != part) return &other.Chosen();
    }
    return nullptr;
}

void AddEffect(const Row& row) {
    if (static_cast<int>(g_state.parts.size()) >= kMaxParts) {
        g_state.message = GmstText("sNotifyMessage28", "A spell cannot hold more effects.");
        return;
    }
    Part part;
    part.row = row;
    part.numbers = {10.0f, 10, 0};
    part.range = NextRange(row.stats[0], 0, OtherRange(nullptr));
    if (part.range < 0) {
        g_state.message = row.label + " cannot be cast together with these effects.";
        return;
    }
    SetBar(&part, 2, part.numbers.area);
    g_state.message.clear();
    g_state.parts.push_back(part);
    g_state.chosen = static_cast<int>(g_state.parts.size()) - 1;
}

void CycleRange() {
    Part* part = Chosen();
    if (!part) return;
    const int next = NextRange(part->ChosenStat(), part->range + 1, OtherRange(part));
    if (next >= 0) part->range = next;
    SetBar(part, 2, part->numbers.area);
}

// The next attribute or skill, keeping the range when it has it.
void CycleStat() {
    Part* part = Chosen();
    if (!part || part->row.stats.size() < 2) return;
    part->stat = (part->stat + 1) % static_cast<int>(part->row.stats.size());
    const int range = NextRange(part->ChosenStat(), std::min(part->range,
                                static_cast<int>(part->ChosenStat().ranges.size()) - 1), OtherRange(part));
    part->range = std::max(0, range);
}

void RemoveChosen() {
    if (Chosen()) g_state.parts.erase(g_state.parts.begin() + g_state.chosen);
    g_state.chosen = std::min(g_state.chosen, static_cast<int>(g_state.parts.size()) - 1);
}

void DeleteMade(int index) {
    if (index < 0 || index >= static_cast<int>(g_state.made.size())) return;
    PostToMainThread([slot = g_state.made[static_cast<std::size_t>(index)].slot] {
        Forget(slot);
        PostToUiThread([made = MadeSpells()] {
            g_state.made = made;
            g_list.chosen = -1;
            Push();
        });
    });
}

void Create() {
    PostToMainThread([name = g_state.name, parts = g_state.parts, seller = g_state.seller] {
        const std::string refusal = Make(name, parts, seller);
        if (!refusal.empty()) Log("spellmaking: refused: %s", refusal.c_str());
        PostToUiThread([refusal, name] {
            g_state.message = refusal;
            if (!refusal.empty()) return Push();
            Menu().Close();
        });
        if (refusal.empty()) mw::gamecalls::Notify(name + " added.");
    });
}

void Press(int button) {
    g_state.message.clear();
    switch (button) {
        case kMode:
            g_state.showMade = !g_state.showMade;
            g_list.top = 0;
            g_list.chosen = -1;
            break;
        case kRemove:
            if (g_state.showMade) return DeleteMade(g_list.chosen);
            RemoveChosen();
            break;
        case kCreate: return Create();
        default: Menu().Close(); return;
    }
    Reprice();
}

int ButtonAt(double x, double y) {
    for (int b = 0; b < kButtons; ++b) {
        if (kSpots[b].rect.Contains(x, y)) return b;
    }
    return -1;
}

Rect Lowered(int x, int y, int w, int h, int bar) { return {x, y + sl::kEditRow * bar, w, h}; }

void DragBar(double x) {
    Part* part = Chosen();
    if (!part || g_state.dragging < 0) return;
    const Bar bar = BarOf(*part, g_state.dragging);
    const double share = std::clamp((x - sl::kBarFill0X) / sl::kBarFill0W, 0.0, 1.0);
    SetBar(part, g_state.dragging, bar.low + static_cast<int>(share * (bar.high - bar.low) + 0.5));
}

// A click in the chosen effect's box: true when it changed something.
bool ClickEdit(double x, double y) {
    Part* part = Chosen();
    if (!part) return false;
    if (kRange.Contains(x, y)) return CycleRange(), true;
    if (kStat.Contains(x, y)) return CycleStat(), true;
    for (int bar = 0; bar < sl::kBars; ++bar) {
        const int value = BarOf(*part, bar).value;
        if (Lowered(sl::kMinus0X, sl::kMinus0Y, sl::kMinus0W, sl::kMinus0H, bar).Contains(x, y)) {
            return SetBar(part, bar, value - 1), true;
        }
        if (Lowered(sl::kPlus0X, sl::kPlus0Y, sl::kPlus0W, sl::kPlus0H, bar).Contains(x, y)) {
            return SetBar(part, bar, value + 1), true;
        }
        if (Lowered(sl::kBarFill0X, sl::kBarFill0Y, sl::kBarFill0W, sl::kBarFill0H, bar).Contains(x, y)) {
            g_state.dragging = bar;
            return DragBar(x), true;
        }
    }
    return false;
}

int PartAt(double x, double y) {
    const Rect all{sl::kPart0X, sl::kPart0Y, sl::kPart0W, sl::kPart0H * sl::kParts};
    const int row = all.Contains(x, y) ? (static_cast<int>(y) - all.y) / sl::kPart0H : -1;
    return row < static_cast<int>(g_state.parts.size()) ? row : -1;
}

void OnClick(double x, double y) {
    const int button = ButtonAt(x, y);
    if (button >= 0) return Press(button);
    const int row = g_list.RowAt(x, y), part = PartAt(x, y);
    if (row >= 0 && !g_state.showMade) {
        AddEffect(g_state.rows[static_cast<std::size_t>(row)]);
    } else if (part >= 0) {
        g_state.chosen = part;
    } else if (!ClickEdit(x, y) && !g_list.Click(x, y)) {
        return;
    }
    Reprice();
}

void OnHover(double x, double y) {
    if (g_state.dragging >= 0) {
        DragBar(x);
        return Push();
    }
    const int hover = g_list.RowAt(x, y), button = ButtonAt(x, y), top = g_list.top;
    g_list.Follow(y);
    if (hover == g_list.hover && button == g_state.hover && top == g_list.top) return;
    g_list.hover = hover;
    g_state.hover = button;
    Push();
}

void OnRelease() {
    g_list.drag.End();
    if (g_state.dragging < 0) return;
    g_state.dragging = -1;
    Reprice();
}

void OnTyped(std::uint32_t character) {
    std::string& name = g_state.name;
    if (character == kBackspace) {
        while (!name.empty() && (static_cast<unsigned char>(name.back()) & 0xc0) == 0x80) name.pop_back();
        if (!name.empty()) name.pop_back();
    } else if (character >= kFirstPrintable && character != kDelete && character <= kLastLatin1) {
        const std::string typed = character < 0x80
            ? std::string(1, static_cast<char>(character))
            : std::string{static_cast<char>(0xc0 | (character >> 6)), static_cast<char>(0x80 | (character & 0x3f))};
        if ((name.empty() && typed == " ") || mw::TextWidth(name + typed) > kNameRoom) return;
        name += typed;
    }
    Push();
}

MenuInput Input() {
    MenuInput input;
    input.click = OnClick;
    input.hover = OnHover;
    input.release = OnRelease;
    input.typed = OnTyped;
    input.wheel = [](double x, double y, double delta) {
        g_list.Wheel(x, y, delta);
        Push();
    };
    input.cancel = [] { Menu().Close(); };
    input.opened = [] {
        mw::PickColors(Menu());
        Push();
    };
    return input;
}

// ------------------------------------------------------- the test runner ----

// `pick` steps by what the player reads: an effect or button by its caption, and "Name=", "Magnitude=",
// "Duration=", "Area=", "Range=" or "Affects=" with the value wanted.
bool PickValue(const std::string& what, const std::string& value) {
    if (what == "name") return g_state.name = value, true;
    Part* part = Chosen();
    if (!part) return false;
    const char* bars[] = {"magnitude", "duration", "area"};
    for (int bar = 0; bar < sl::kBars; ++bar) {
        if (what != bars[bar]) continue;
        SetBar(part, bar, std::atoi(value.c_str()));
        return BarOf(*part, bar).used;
    }
    const bool stat = what == "affects";
    const std::size_t tries = stat ? part->row.stats.size() : part->ChosenStat().ranges.size();
    for (std::size_t i = 0; i < tries; ++i) {
        const std::string now = stat ? part->ChosenStat().name : RangeName(part->Chosen());
        if (_stricmp(now.c_str(), value.c_str()) == 0) return true;
        stat ? CycleStat() : CycleRange();
    }
    return false;
}

bool PickNow(const std::string& name) {
    const std::size_t equals = name.find('=');
    if (equals != std::string::npos) {
        std::string what = name.substr(0, equals);
        for (char& c : what) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        return PickValue(what, name.substr(equals + 1));
    }
    const char* buttons[kButtons] = {"Your spells", "Remove", "Create", "Cancel"};
    for (int b = 0; b < kButtons; ++b) {
        if (_stricmp(name.c_str(), buttons[b]) == 0) return Press(b), true;
    }
    for (std::size_t i = 0; g_state.showMade && i < g_state.made.size(); ++i) {
        if (g_state.made[i].name == name) return g_list.chosen = static_cast<int>(i), true;
    }
    for (const Row& row : g_state.rows) {
        if (_stricmp(row.label.c_str(), name.c_str()) == 0) return AddEffect(row), true;
    }
    return false;
}

bool Pick(const std::string& name) {
    if (!Menu().IsOpen()) return false;
    const bool done = PickNow(name);
    if (done) PostToUiThread(Reprice);
    return done;
}

// Papyrus: ShowSpellMaking, from an altar or a line of talk.
class SpellmakingSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (event && event->eventName && _stricmp(event->eventName, kEvent) == 0) {
            PostToMainThread([] { Open({}); });
        }
        return 0;
    }
};

SpellmakingSink g_sink;

}  // namespace

bool InstallMenu(SKSEMessagingInterface* messaging) {
    Menu().SetInput(Input());
    g_installed = Menu().Install();
    const bool events = AddModEventSink(messaging, &g_sink, "spellmaking");
    static const auto pick = mw::Hooks().menuPick;
    mw::Hooks().menuPick = [](const std::string& name) { return Pick(name) || (pick && pick(name)); };
    Log("spellmaking: window %s, altars %s", g_installed ? "installed" : "NOT installed",
        events ? "heard" : "NOT heard");
    return g_installed;
}

// Game thread.
void Open(const Seller& seller) {
    if (!g_installed || Menu().IsOpen()) return;
    g_state = State();
    g_state.seller = seller;
    g_state.rows = KnownEffects();
    g_state.made = MadeSpells();
    g_state.gold = mw::PlayerGold();
    g_list.hover = g_list.chosen = -1;
    g_list.top = 0;
    Log("spellmaking: opens for %08X with %zu effect(s)", seller.ref, g_state.rows.size());
    for (const Row& row : g_state.rows) {
        Log("spellmaking:   %s [%s], %zu stat(s), %zu range(s)", row.label.c_str(), row.source.c_str(),
            row.stats.size(), row.stats[0].ranges.size());
    }
    Menu().Open();
}

}  // namespace tesruntime::spellmaking
