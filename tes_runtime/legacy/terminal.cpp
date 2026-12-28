#include "terminal.h"

#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include "addresses.h"
#include "custom_menu.h"
#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "mod_event.h"
#include "peers.h"
#include "terminal_hack.h"
#include "terminal_layout.h"
#include "terminal_lock.h"
#include "terminal_sound.h"

namespace tesruntime::fallout {

namespace {

// The menu's registered name (TES4_Terminal.psc's TES4Screen) and its movie.
constexpr const char* kMenuName = "FalloutTerminalMenu";
constexpr const char* kMovie = "fallout_terminal";
constexpr const char* kEventName = "FalloutTerminal";

// The script's pick handshake: Pick = ticket * kTicket + item + 1, answered in Ran.
constexpr const char* kPickPath = "_root.Pick";
constexpr const char* kRanPath = "_root.Ran";

// A hack's result for the script: opening * kHackSerial + 1 hacked, + 2 locked out, + 0 neither (yet).
constexpr const char* kHackedPath = "_root.Hacked";
constexpr int kHackSerial = 4, kHackNone = 0, kHackHacked = 1, kHackLockedOut = 2;

// The mod event's string: the terminal's screen, its puzzle at a lock level, or its locked display.
// A BSFixedString, interned without case: "locked" can arrive as another string's "Locked".
constexpr const char* kHackArg = "hack";
constexpr const char* kLockedArg = "locked";

// Skyrim's lockpicking experience per lock level, which a hack pays Science (MorrowindRuntime).
// See: docs/commentary/tes_runtime_terminals.md#hacking
constexpr const char* kHackExperience[] = {"fSkillUsageLockPickVeryEasy", "fSkillUsageLockPickEasy",
                                           "fSkillUsageLockPickAverage", "fSkillUsageLockPickHard",
                                           "fSkillUsageLockPickVeryHard"};
constexpr int kTicket = 1024;

// ComputersMenu types a line starting with this character letter by letter, with a tick per letter.
constexpr char kTypedMark = '>';

// How long a pick waits for its script before the screen goes on without it.
constexpr ULONGLONG kScriptPatienceMs = 3000;

// Two picks closer than this are one press arriving twice (Enter is a key AND Accept).
constexpr ULONGLONG kPickDebounceMs = 300;

// The prompt's cursor blinks at this period (ComputersMenu::UpdateBlink).
constexpr ULONGLONG kBlinkMs = 500;

// Item flags (TERM ANAM): Add Note, Force Redraw.
constexpr int kFlagForceRedraw = 0x02;

// The result line, and the screen's bottom edge for item rows.
constexpr int kResultY = 612;

// Windows virtual keys the screen reads.
constexpr std::uint32_t kKeyUp = 0x26, kKeyDown = 0x28, kKeyW = 0x57, kKeyS = 0x53;

using IsTrueFn = bool (*)(void* condition, void* subject, void* target);

struct FileLocal {
    std::string file;
    std::uint32_t local = 0;
};

struct Item {
    std::string text, result, note;
    int flags = 0, sub = -1, script = -1, button = 0;
    FileLocal page;
    void* pageForm = nullptr;
};

struct Menu {
    std::string text;
    int server = 0;
    std::vector<Item> items;
};

struct Settings {
    std::string headers[2];
    std::vector<std::string> servers;
    std::string back;
    int rate = 150, noteRate = 150, resultTimeout = 5;
};

struct Terminal {
    std::shared_ptr<Settings> settings;
    std::vector<Menu> menus;
    int hackLength = 0;
};

// How the script asked for the screen.
enum class Mode { Terminal, Hack, Locked };

std::vector<std::pair<FileLocal, Terminal>> g_pending;
std::unordered_map<void*, Terminal> g_terminals;
IsTrueFn g_isTrue = nullptr;
void** g_player = nullptr;

CustomMenu& Screen() {
    static CustomMenu menu(kMenuName, kMovie);
    return menu;
}

// ---------------------------------------------------------------------------
// The sidecar
// ---------------------------------------------------------------------------

std::string Lines(std::string text) {
    std::string out;
    for (std::size_t i = 0; i < text.size(); ++i) {
        if (text[i] == '\r') {
            out += '\n';
            if (i + 1 < text.size() && text[i + 1] == '\n') ++i;
        } else {
            out += text[i];
        }
    }
    return out;
}

FileLocal FormOf(const Json& j) {
    FileLocal f;
    f.file = j["file"].asString();
    f.local = static_cast<std::uint32_t>(std::strtoul(j["id"].asString().c_str(), nullptr, 16));
    return f;
}

Item ItemOf(const Json& j) {
    Item it;
    it.text = Lines(j["text"].asString());
    it.result = Lines(j["result"].asString());
    it.note = Lines(j["note"].asString());
    it.flags = j["flags"].asInt();
    it.sub = j["sub"].asInt(-1);
    it.script = j["script"].asInt(-1);
    it.button = j["button"].asInt();
    it.page = FormOf(j["page"]);
    return it;
}

std::shared_ptr<Settings> SettingsOf(const Json& doc) {
    auto s = std::make_shared<Settings>();
    for (int i = 0; i < 2; ++i) s->headers[i] = doc["headers"].items().size() > static_cast<std::size_t>(i)
                                                    ? doc["headers"].items()[i].asString() : "";
    for (const Json& server : doc["servers"].items()) s->servers.push_back(server.asString());
    s->back = doc["back"].asString();
    s->rate = std::max(1, doc["rate"].asInt(150));
    s->noteRate = std::max(1, doc["note_rate"].asInt(150));
    s->resultTimeout = doc["result_timeout"].asInt(5);
    return s;
}

void LoadSidecar(const std::string& name, const Json& doc) {
    if (doc["version"].asInt() != 1) {
        Log("terminals: %s has version %d, want 1", name.c_str(), doc["version"].asInt());
        return;
    }
    const auto settings = SettingsOf(doc);
    LoadHacking(doc["hacking"]);
    LoadTerminalSounds(doc["sounds"]);
    int n = 0;
    for (const auto& kv : doc["terminals"].fields()) {
        Terminal t;
        t.settings = settings;
        t.hackLength = kv.second["hack_length"].asInt();
        for (const Json& m : kv.second["menus"].items()) {
            Menu menu;
            menu.text = Lines(m["text"].asString());
            menu.server = m["server"].asInt();
            for (const Json& it : m["items"].items()) menu.items.push_back(ItemOf(it));
            t.menus.push_back(std::move(menu));
        }
        FileLocal base;
        base.file = kv.second["file"].asString();
        base.local = static_cast<std::uint32_t>(std::strtoul(kv.first.c_str(), nullptr, 16));
        g_pending.emplace_back(base, std::move(t));
        ++n;
    }
    Log("terminals: %s: %d terminals", name.c_str(), n);
}

// ---------------------------------------------------------------------------
// The screen's state, touched only on the UI thread (the menu's callbacks)
// ---------------------------------------------------------------------------

// One field typed out a character at a time.
struct Typed {
    std::string path, text;
    int rate = 150;
};

struct ScreenState {
    void* ref = nullptr;
    const Terminal* term = nullptr;
    std::vector<int> history;       // menus shown, the current one last
    std::vector<int> rows;          // item index per row, -1 for the Back line
    int top = 0, highlight = 0, visibleRows = 0;
    double rowsY = 0;
    std::vector<Typed> typing;
    std::size_t typed = 0, chars = 0;
    double carry = 0;
    ULONGLONG lastTick = 0, resultUntil = 0, lastPick = 0, pickSentAt = 0;
    bool noteOpen = false, noteRedraws = false;
    int waitingFor = 0, waitingItem = -1;
};

ScreenState g_s;

// Never reset, so a pick never repeats one an earlier opening left in the movie.
int g_ticket = 0;

// Counts openings, so a hack result never repeats one an earlier opening left in the movie.
int g_opening = 0;

// The open request a mod event leaves for the menu's open, which runs on the UI thread.
std::mutex g_requestMutex;
void* g_requestRef = nullptr;
const Terminal* g_requestTerm = nullptr;
Mode g_requestMode = Mode::Terminal;
int g_requestLevel = 0;
float g_requestScience = 0;
Mode g_mode = Mode::Terminal;
int g_level = 0;

std::string Field(const char* base, int n, const char* prop) {
    return std::string(base) + std::to_string(n) + prop;
}

std::string Path(const char* base, const char* prop) { return std::string(base) + prop; }

const Menu& Current() { return g_s.term->menus[g_s.history.back()]; }

void* Player() { return g_player ? *g_player : nullptr; }

// Whether an item's conditions pass on the terminal reference, as DisplayTerminal asks.
bool Shows(const Item& it) {
    if (!it.pageForm || !g_isTrue) return true;
    char* node = static_cast<char*>(it.pageForm) + ids::kOffMessageButtons;
    for (int i = 0; node; ++i) {
        char* button = At<char*>(node, 0);
        if (!button) return true;
        if (i == it.button) return g_isTrue(button + ids::kOffButtonConditions, g_s.ref, Player());
        node = At<char*>(node, 8);
    }
    return true;
}

void Type(const std::string& path, const std::string& text, int rate) {
    Screen().SetText(path.c_str(), "");
    g_s.typing.push_back({path, text, rate});
}

// Every field still being typed gets its whole text at once (a click while typing).
void FinishTyping() {
    for (std::size_t i = g_s.typed; i < g_s.typing.size(); ++i) {
        Screen().SetText(g_s.typing[i].path.c_str(), g_s.typing[i].text.c_str());
    }
    g_s.typing.clear();
    g_s.typed = g_s.chars = 0;
}

bool Typing() { return g_s.typed < g_s.typing.size(); }

// A "> " line ticks once per new letter, spread over the frame, and clicks when done; false for other text.
bool TypingSounds(const std::string& text, std::size_t step, double elapsed, bool done) {
    if (text.empty() || text[0] != kTypedMark) return false;
    for (std::size_t i = 0; i < step; ++i) {
        QueueTerminalSound(TermSound::Single, static_cast<unsigned>(elapsed * static_cast<double>(i) / step));
    }
    if (done) PlayTerminalSound(TermSound::Enter);
    return true;
}

void AdvanceTyping(ULONGLONG now) {
    const double elapsed = g_s.lastTick ? static_cast<double>(now - g_s.lastTick) : 0.0;
    g_s.lastTick = now;
    if (!Typing()) return;
    g_s.carry += elapsed * g_s.typing[g_s.typed].rate / 1000.0;
    bool scroll = false;
    while (g_s.carry >= 1.0 && Typing()) {
        const Typed& t = g_s.typing[g_s.typed];
        const std::size_t step = std::min<std::size_t>(static_cast<std::size_t>(g_s.carry), t.text.size() - g_s.chars);
        g_s.chars += step;
        g_s.carry -= static_cast<double>(step);
        Screen().SetText(t.path.c_str(), t.text.substr(0, g_s.chars).c_str());
        const bool done = g_s.chars >= t.text.size();
        scroll |= !TypingSounds(t.text, step, elapsed, done);
        if (done) {
            ++g_s.typed;
            g_s.chars = 0;
        }
    }
    if (scroll) PlayTerminalSound(TermSound::Scroll);
    if (!Typing()) {
        g_s.typing.clear();
        g_s.typed = 0;
    }
}

// ---------------------------------------------------------------------------
// Drawing
// ---------------------------------------------------------------------------

std::string RowText(int row) {
    const int item = g_s.rows[row];
    return "> " + (item < 0 ? g_s.term->settings->back : Current().items[item].text);
}

// A row's text as the field's HTML, in the screen's color when lit, else in green.
std::string RowHtml(int row, bool lit) {
    char open[32];
    std::snprintf(open, sizeof(open), "<font color='#%06X'>", lit ? layout::kScreen : layout::kGreen);
    std::string out = open;
    for (const char c : RowText(row)) {
        if (c == '<') out += "&lt;";
        else if (c == '>') out += "&gt;";
        else if (c == '&') out += "&amp;";
        else out += c;
    }
    return out + "</font>";
}

void PaintRows() {
    const bool still = !Typing() && !g_s.noteOpen;
    for (int i = 0; i < layout::kItemRows; ++i) {
        const int row = g_s.top + i;
        const bool shown = i < g_s.visibleRows && row < static_cast<int>(g_s.rows.size());
        const bool lit = shown && still && row == g_s.highlight;
        const double y = g_s.rowsY + i * layout::kLineH;
        Screen().SetNumber(Field(layout::kFieldItem, i, "._y").c_str(), y);
        Screen().SetNumber(Field(layout::kSpriteBar, i, "._y").c_str(), y);
        Screen().SetNumber(Field(layout::kSpriteBar, i, "._alpha").c_str(), lit ? 100 : 0);
        if (shown && still) Screen().SetText(Field(layout::kFieldItem, i, ".htmlText").c_str(), RowHtml(row, lit).c_str());
    }
}

void ClearRows() {
    for (int i = 0; i < layout::kItemRows; ++i) Screen().SetText(Field(layout::kFieldItem, i, ".text").c_str(), "");
}

// The rows start under the welcome text, as tall as it lays out (never past its field).
void PlaceRows() {
    double height = 0;
    Screen().SetText(Path(layout::kFieldBody, ".text").c_str(), Current().text.c_str());
    Screen().GetNumber(Path(layout::kFieldBody, ".textHeight").c_str(), &height);
    height = std::min<double>(height, layout::kBodyH);
    g_s.rowsY = layout::kBodyY + height + (height > 0 ? layout::kLineH / 2 : 0);
    g_s.visibleRows = std::max(1, std::min(layout::kItemRows, static_cast<int>((kResultY - g_s.rowsY) / layout::kLineH)));
}

// ComputersMenu::DisplayTerminal: the welcome text, then a `> ` row per item that shows,
// and Back when an earlier terminal is on the history.
void DisplayTerminal(bool type) {
    FinishTyping();
    ClearRows();
    PlaceRows();
    g_s.rows.clear();
    const Menu& menu = Current();
    for (int i = 0; i < static_cast<int>(menu.items.size()); ++i) {
        if (Shows(menu.items[i])) g_s.rows.push_back(i);
    }
    if (g_s.history.size() > 1) g_s.rows.push_back(-1);
    g_s.top = g_s.highlight = 0;
    const int rate = g_s.term->settings->rate;
    if (type) Type(Path(layout::kFieldBody, ".text"), menu.text, rate);
    for (int i = 0; i < g_s.visibleRows && i < static_cast<int>(g_s.rows.size()); ++i) {
        const std::string path = Field(layout::kFieldItem, i, ".text");
        if (type) Type(path, RowText(i), rate);
        else Screen().SetText(path.c_str(), RowText(i).c_str());
    }
    PaintRows();
}

void ScrollTo(int highlight) {
    const int count = static_cast<int>(g_s.rows.size());
    if (!count) return;
    g_s.highlight = std::clamp(highlight, 0, count - 1);
    if (g_s.highlight < g_s.top) g_s.top = g_s.highlight;
    if (g_s.highlight >= g_s.top + g_s.visibleRows) g_s.top = g_s.highlight - g_s.visibleRows + 1;
    for (int i = 0; i < g_s.visibleRows; ++i) {
        const int row = g_s.top + i;
        Screen().SetText(Field(layout::kFieldItem, i, ".text").c_str(), row < count ? RowText(row).c_str() : "");
    }
    PaintRows();
}

void ShowNote(const Item& it) {
    FinishTyping();
    g_s.noteOpen = true;
    g_s.noteRedraws = (it.flags & kFlagForceRedraw) != 0;
    Screen().SetText(Path(layout::kFieldBody, ".text").c_str(), "");
    ClearRows();
    PaintRows();
    Type(Path(layout::kFieldNote, ".text"), it.note, g_s.term->settings->noteRate);
}

// Back from a note to the menu: drawn again when the item forces it, else restored as it was.
void CloseNote() {
    FinishTyping();
    g_s.noteOpen = false;
    Screen().SetText(Path(layout::kFieldNote, ".text").c_str(), "");
    Screen().SetNumber(Path(layout::kFieldNote, ".scroll").c_str(), 1);
    if (g_s.noteRedraws) {
        DisplayTerminal(true);
        return;
    }
    PlaceRows();
    ScrollTo(g_s.highlight);
}

// ---------------------------------------------------------------------------
// Picking (ComputersMenu::DoClick)
// ---------------------------------------------------------------------------

void Back() {
    if (g_s.history.size() <= 1) {
        Screen().Close();
        return;
    }
    g_s.history.pop_back();
    DisplayTerminal(true);
}

// What an item does on the screen once its script has run.
void AfterScript(int index) {
    const Item& it = Current().items[index];
    if (it.sub >= 0 && it.sub < static_cast<int>(g_s.term->menus.size())) {
        g_s.history.push_back(it.sub);
        DisplayTerminal(true);
        return;
    }
    if (!it.result.empty()) {
        Type(Path(layout::kFieldResult, ".text"), it.result, g_s.term->settings->rate);
        g_s.resultUntil = GetTickCount64() + static_cast<ULONGLONG>(g_s.term->settings->resultTimeout) * 1000;
    }
    if (!it.note.empty()) {
        ShowNote(it);
    } else if (it.flags & kFlagForceRedraw) {
        DisplayTerminal(true);
    }
}

void Pick(int row) {
    const ULONGLONG now = GetTickCount64();
    if (g_s.waitingFor || now - g_s.lastPick < kPickDebounceMs) return;
    if (row < 0 || row >= static_cast<int>(g_s.rows.size())) return;
    g_s.lastPick = now;
    PlayTerminalSound(TermSound::Enter);
    const int index = g_s.rows[row];
    if (index < 0) {
        Back();
        return;
    }
    const Item& it = Current().items[index];
    Log("terminal: picked '%s' (script %d)", it.text.c_str(), it.script);
    if (it.script < 0) {
        AfterScript(index);
        return;
    }
    g_s.waitingFor = ++g_ticket * kTicket + it.script + 1;
    g_s.waitingItem = index;
    g_s.pickSentAt = now;
    Screen().SetNumber(kPickPath, g_s.waitingFor);
}

void WaitForScript(ULONGLONG now) {
    if (!g_s.waitingFor) return;
    double ran = 0;
    const bool answered = Screen().GetNumber(kRanPath, &ran) && static_cast<int>(ran) == g_s.waitingFor;
    if (!answered && now - g_s.pickSentAt < kScriptPatienceMs) return;
    if (!answered) Log("terminal: the item's script did not answer in %llu ms", kScriptPatienceMs);
    const int index = g_s.waitingItem;
    g_s.waitingFor = 0;
    g_s.waitingItem = -1;
    AfterScript(index);
}

int RowAt(double x, double y) {
    if (g_s.noteOpen || x < layout::kTextX || x > layout::kTextX + layout::kTextW || y < g_s.rowsY) return -1;
    const int i = static_cast<int>((y - g_s.rowsY) / layout::kLineH);
    const int row = g_s.top + i;
    return i < g_s.visibleRows && row < static_cast<int>(g_s.rows.size()) ? row : -1;
}

// ---------------------------------------------------------------------------
// The menu's callbacks
// ---------------------------------------------------------------------------

void OnHover(double x, double y) {
    if (HackActive()) {
        HackHover(x, y);
        return;
    }
    const int row = RowAt(x, y);
    if (row >= 0 && row != g_s.highlight && !Typing()) {
        g_s.highlight = row;
        PaintRows();
    }
}

void OnClick(double x, double y) {
    if (HackActive()) {
        HackClick(x, y);
        return;
    }
    if (Typing()) {
        FinishTyping();
        PaintRows();
    } else if (g_s.noteOpen) {
        CloseNote();
    } else {
        const int row = RowAt(x, y);
        Pick(row >= 0 ? row : g_s.highlight);
    }
}

// A note taller than its field scrolls a line at a time (TextField.scroll runs 1..maxscroll).
void ScrollNote(int lines) {
    const std::string scroll = Path(layout::kFieldNote, ".scroll");
    double at = 1, most = 1;
    Screen().GetNumber(scroll.c_str(), &at);
    Screen().GetNumber(Path(layout::kFieldNote, ".maxscroll").c_str(), &most);
    Screen().SetNumber(scroll.c_str(), std::clamp(at + lines, 1.0, most));
}

void Step(int delta) {
    if (Typing()) return;
    if (g_s.noteOpen) ScrollNote(delta);
    else ScrollTo(g_s.highlight + delta);
}

void OnKey(std::uint32_t code, char, std::uint8_t) {
    if (code == kKeyUp || code == kKeyW) Step(-1);
    if (code == kKeyDown || code == kKeyS) Step(1);
}

void OnWheel(double, double, double delta) { Step(delta > 0 ? -3 : 3); }

// Tab: a note closes, else the previous terminal, else the screen (HandleButtonInput 0xa).
void OnCancel() {
    if (HackActive()) {
        Screen().Close();
    } else if (g_s.noteOpen) {
        CloseNote();
    } else {
        Back();
    }
}

// Blanks what an earlier opening left on the terminal's own layer, which the movie keeps.
void ClearTerminalLayer() {
    for (int i = 0; i < 3; ++i) Screen().SetText(Field(layout::kFieldHeader, i, ".text").c_str(), "");
    for (const char* field : {layout::kFieldBody, layout::kFieldNote, layout::kFieldResult, layout::kFieldPrompt}) {
        Screen().SetText(Path(field, ".text").c_str(), "");
    }
    ClearRows();
    PaintRows();
}

// The terminal's own screen: the header lines typed, then its root menu.
void OpenTerminal() {
    const Settings& set = *g_s.term->settings;
    const int server = g_s.term->menus[0].server;
    Screen().SetText(Path(layout::kFieldNote, ".text").c_str(), "");
    Screen().SetText(Path(layout::kFieldResult, ".text").c_str(), "");
    Type(Field(layout::kFieldHeader, 0, ".text"), set.headers[0], set.rate);
    Type(Field(layout::kFieldHeader, 1, ".text"), set.headers[1], set.rate);
    const bool known = server >= 0 && server < static_cast<int>(set.servers.size());
    Type(Field(layout::kFieldHeader, 2, ".text"), known ? set.servers[server] : "", set.rate);
    g_s.history.push_back(0);
    std::vector<Typed> header;
    header.swap(g_s.typing);
    DisplayTerminal(true);
    header.insert(header.end(), g_s.typing.begin(), g_s.typing.end());
    g_s.typing.swap(header);
    g_s.lastTick = GetTickCount64();
}

void ReportHack(int code) { Screen().SetNumber(kHackedPath, g_opening * kHackSerial + code); }

void OnOpened() {
    float science = 0;
    {
        const std::lock_guard<std::mutex> lock(g_requestMutex);
        g_s = ScreenState();
        g_s.ref = g_requestRef;
        g_s.term = g_requestTerm;
        g_mode = g_requestMode;
        g_level = g_requestLevel;
        science = g_requestScience;
    }
    ++g_opening;
    ReportHack(kHackNone);
    if (!g_s.term) {
        Screen().Close();
        return;
    }
    StartTerminalHum();
    if (g_mode != Mode::Terminal) {
        ClearTerminalLayer();
        const unsigned letterMs = 1000u / static_cast<unsigned>(g_s.term->settings->rate);
        const bool locked = g_mode == Mode::Locked && !PerkHeld("computerwhiz");
        if (StartHack(Screen(), g_s.term->hackLength, g_level, science, locked, letterMs)) return;
    }
    OpenTerminal();
}

// Science's experience for a hack, through the custom skills; nothing while they are off.
void PayScience() {
    const auto use = PeerCalls().customSkillUse;
    const char* setting = kHackExperience[std::clamp(g_level, 0, 4)];
    Log("terminal: hacked; Science %s (%s)", use && use("science", setting) ? "paid" : "NOT paid", setting);
}

// The puzzle's turn: its outcome goes to the script at once; on success the
// terminal opens on the same screen once the message has shown.
void TickHack(ULONGLONG now) {
    const HackOutcome outcome = HackTick(now);
    if (outcome == HackOutcome::Hacked) {
        ReportHack(kHackHacked);
        PayScience();
    } else if (outcome == HackOutcome::Granted) {
        EndHack();
        OpenTerminal();
    } else if (outcome == HackOutcome::LockedOut) {
        ReportHack(kHackLockedOut);
        Log("terminal: locked out");
    }
}

void OnTick() {
    if (!g_s.term) return;
    const ULONGLONG now = GetTickCount64();
    PumpTerminalSounds(now);
    if (HackActive()) {
        TickHack(now);
        return;
    }
    const bool wasTyping = Typing();
    AdvanceTyping(now);
    if (wasTyping && !Typing()) PaintRows();
    WaitForScript(now);
    if (g_s.resultUntil && now > g_s.resultUntil) {
        g_s.resultUntil = 0;
        Screen().SetText(Path(layout::kFieldResult, ".text").c_str(), "");
    }
    const bool on = !Typing() && (now / kBlinkMs) % 2 == 0;
    Screen().SetText(Path(layout::kFieldPrompt, ".text").c_str(), on ? "> _" : "> ");
}

void OnClosed() {
    if (g_s.term) {
        StopTerminalHum();
        ClearQueuedTerminalSounds();
        PlayTerminalSound(TermSound::Off);
    }
    EndHack();
    g_s.term = nullptr;
    g_s.ref = nullptr;
}

// ---------------------------------------------------------------------------
// The mod event
// ---------------------------------------------------------------------------

class TerminalSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || std::strcmp(event->eventName, kEventName) != 0) return 0;
        void* ref = event->sender;
        void* base = ref ? At<void*>(ref, ids::kOffRefBase) : nullptr;
        const auto it = g_terminals.find(base);
        if (it == g_terminals.end()) {
            Log("terminal: %p has no terminal in any sidecar", ref);
            return 0;
        }
        const std::string arg = event->strArg ? event->strArg : "";
        Log("terminal: opening with '%s'", arg.c_str());
        {
            const std::lock_guard<std::mutex> lock(g_requestMutex);
            g_requestRef = ref;
            g_requestTerm = &it->second;
            g_requestMode = _strnicmp(arg.c_str(), kHackArg, std::strlen(kHackArg)) == 0 ? Mode::Hack
                            : _stricmp(arg.c_str(), kLockedArg) == 0                    ? Mode::Locked
                                                                                        : Mode::Terminal;
            g_requestLevel = g_requestMode == Mode::Hack ? std::atoi(arg.c_str() + std::strlen(kHackArg)) : 0;
            g_requestScience = event->numArg;
        }
        Screen().Open();
        return 0;
    }
};

TerminalSink g_sink;

}  // namespace

// `pick solve` plays the hacking puzzle a move per try; it is answered once the
// terminal itself is up. `pick fail` guesses wrong words until TERMINAL LOCKED shows.
bool TestPick(const char* text) {
    if (text && _stricmp(text, "fail") == 0) {
        const ULONGLONG now = GetTickCount64();
        static ULONGLONG last = 0;
        if (HackActive() && now - last > kPickDebounceMs) {
            last = now;
            PostToUiTask([]() { HackFailStep(); });
        }
        return HackLockedDisplay();
    }
    if (text && _stricmp(text, "solve") == 0) {
        const ULONGLONG now = GetTickCount64();
        static ULONGLONG last = 0;
        if (HackActive() && now - last > kPickDebounceMs) {
            last = now;
            PostToUiTask([]() { HackSolveStep(); });
        }
        return !HackActive() && g_s.term && !Typing();
    }
    if (!text || !g_s.term || Typing() || g_s.noteOpen || g_s.waitingFor) return false;
    for (int row = 0; row < static_cast<int>(g_s.rows.size()); ++row) {
        if (_stricmp(RowText(row).c_str() + 2, text) != 0) continue;
        return PostToUiTask([row]() {
            g_s.highlight = row;
            Pick(row);
        });
    }
    return false;
}

void LoadTerminals() {
    ForEachSidecar("terminals.json", LoadSidecar);
}

bool InstallTerminals(SKSEMessagingInterface* messaging) {
    if (g_pending.empty()) {
        Log("terminals: no terminal sidecars; the screen is not installed");
        return false;
    }
    g_isTrue = reinterpret_cast<IsTrueFn>(Resolve("TESCondition::IsTrue", ids::kConditionIsTrue, nullptr));
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    int resolved = 0;
    for (auto& entry : g_pending) {
        void* base = FormFromFile(entry.first.local, entry.first.file);
        if (!base) continue;
        for (Menu& menu : entry.second.menus) {
            for (Item& it : menu.items) it.pageForm = FormFromFile(it.page.local, it.page.file);
        }
        g_terminals[base] = std::move(entry.second);
        ++resolved;
    }
    g_pending.clear();
    ResolveTerminalSounds();
    Log("terminals: %d terminals resolved; conditions %s", resolved, g_isTrue ? "evaluated" : "NOT evaluated");
    MenuInput input;
    input.hover = OnHover;
    input.click = OnClick;
    input.key = OnKey;
    input.wheel = OnWheel;
    input.cancel = OnCancel;
    input.opened = OnOpened;
    input.closed = OnClosed;
    input.tick = OnTick;
    Screen().SetInput(input);
    InstallTerminalLocks();
    return Screen().Install() && AddModEventSink(messaging, &g_sink, "terminal");
}

bool IsTerminal(void* base) { return g_terminals.count(base) != 0; }

}  // namespace tesruntime::fallout
