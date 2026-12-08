#include "terminal_hack.h"

#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <map>
#include <random>
#include <string>
#include <utility>
#include <vector>

#include "log.h"
#include "terminal_layout.h"
#include "terminal_sound.h"

namespace tesruntime::fallout {

namespace {

namespace L = layout;

// HackingMenu's numbers (hackingmenu.cpp, cited as H:line in the doc).
constexpr int kBuffer = L::kHackRows * L::kHackCols * L::kHackRowChars;  // 408
constexpr int kRows = L::kHackRows * L::kHackCols;                       // 34
constexpr int kMinAttempts = 4;
constexpr int kMaxWords = 20;
constexpr int kWordGap = 2;
constexpr int kLogLines = L::kHackRows - 1;   // the last line shows the hovered token
constexpr std::uint64_t kAccessMs = 3000;     // H:3470, Exact match! to the terminal
constexpr std::uint64_t kLockoutMs = 1500;    // the log, before TERMINAL LOCKED
constexpr std::uint64_t kBlinkMs = 400;       // hacking_menu.xml _blink_interval
constexpr const char* kJunk = "!@#$%^*()_+=-`[]{}|;':,./<>?\\\"";
constexpr const char* kOpeners = "([{<";
constexpr const char* kClosers = ")]}>";

std::map<std::string, std::string> g_settings;
std::vector<std::string> g_words;

std::string Setting(const char* name) {
    const auto it = g_settings.find(name);
    return it == g_settings.end() ? std::string() : it->second;
}

int SettingInt(const char* name, int fallback) {
    const std::string value = Setting(name);
    return value.empty() ? fallback : std::atoi(value.c_str());
}

enum class Stage { Off, Playing, Granted, Lockout, Locked };

struct Word {
    std::string text;
    int offset = 0;
    bool removed = false;
};

struct Puzzle {
    CustomMenu* screen = nullptr;
    Stage stage = Stage::Off;
    int length = 0, attempts = 0, maxAttempts = 0;
    bool replenished = false, reported = false;
    std::string password;
    std::vector<Word> words;
    std::string buffer;
    std::vector<int> usedPairs;
    std::vector<std::string> log;
    std::vector<std::pair<std::string, int>> guesses;  // each wrong guess and its likeness
    unsigned address = 0;
    int hoverStart = -1, hoverEnd = -1;  // the highlighted token, [start, end)
    std::vector<std::uint8_t> lit;       // per cell: drawn highlighted
    std::uint64_t stageAt = 0;
    unsigned letterMs = 0;               // the terminal's typing time per letter
    HackOutcome decided = HackOutcome::Playing;  // a pick's outcome, until HackTick reports it
};

Puzzle g_p;
std::mt19937 g_rng{static_cast<unsigned>(GetTickCount())};

int Random(int bound) {
    return bound <= 0 ? 0 : static_cast<int>(g_rng() % static_cast<unsigned>(bound));
}

template <typename T>
void Shuffle(std::vector<T>& v) {
    std::shuffle(v.begin(), v.end(), g_rng);
}

// CountMatchingChars (H:278): equal letters at equal positions.
int Likeness(const std::string& a, const std::string& b) {
    int same = 0;
    for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) same += a[i] == b[i];
    return same;
}

// ------------------------------------------------------------------ the words

// SelectWordSet's acceptance (H:1395): a word must differ from every chosen one;
// before the last it must share a letter position with each (or pass a chance
// that grows with `ahead`); the last fills a likeness bucket at most `qty` deep.
bool Accepts(const std::vector<std::string>& chosen, const std::string& w, int count, int ahead, int qty,
             int* buckets) {
    const int len = static_cast<int>(w.size());
    for (const std::string& c : chosen) {
        const int sim = Likeness(w, c);
        if (sim == len) return false;
        if (static_cast<int>(chosen.size()) < count - 1) {
            if (!(sim > 0 || Random(10) < ahead)) return false;
        } else if (!(sim >= 8 || ++buckets[sim] <= qty)) {
            return false;
        }
    }
    return true;
}

std::vector<std::string> SelectWords(int length, int count) {
    std::vector<std::string> pool;
    for (const std::string& w : g_words) {
        if (static_cast<int>(w.size()) == length) pool.push_back(w);
    }
    std::vector<std::string> chosen;
    int qty = (count - 2) / length + 1, ahead = 0;
    for (int pass = 0; pass < 2000 && qty <= count / 2; ++pass) {
        chosen.clear();
        Shuffle(pool);
        int buckets[32] = {};
        for (const std::string& w : pool) {
            if (Accepts(chosen, w, count, ahead, qty, buckets)) chosen.push_back(w);
            if (static_cast<int>(chosen.size()) == count) return chosen;
        }
        if (++ahead == 10) {
            ahead = 0;
            ++qty;
        }
    }
    return chosen;
}

// GetLargestLowByteFrequency (H:943): the most times any likeness repeats in a row.
int RowFrequency(const std::vector<std::vector<int>>& m, int row, int* value) {
    int best = 0;
    for (int v = 0; v < 32; ++v) {
        const int n = static_cast<int>(std::count(m[row].begin(), m[row].end(), v));
        if (n > best) {
            best = n;
            *value = v;
        }
    }
    return best;
}

// ComputeRecursiveEntryValue (H:648): how many guesses the worst split needs.
int Recursive(const std::vector<std::vector<int>>& m) {
    const int n = static_cast<int>(m.size());
    int minimum = n ? 1 << 30 : 0;
    for (int r = 0; r < n; ++r) {
        int value = 0;
        minimum = std::min(minimum, RowFrequency(m, r, &value));
    }
    if (minimum <= 2) return minimum + 1;
    int best = n;
    for (int r = 0; r < n; ++r) {
        int value = 0;
        if (RowFrequency(m, r, &value) != minimum) continue;
        int worst = 0;
        for (int inner = 0; inner < n; ++inner) {
            if (std::count(m[r].begin(), m[r].end(), inner) != minimum) continue;
            std::vector<int> keep;
            for (int c = 0; c < n; ++c) {
                if (m[r][c] == inner) keep.push_back(c);
            }
            std::vector<std::vector<int>> sub(keep.size(), std::vector<int>(keep.size()));
            for (std::size_t i = 0; i < keep.size(); ++i) {
                for (std::size_t j = 0; j < keep.size(); ++j) sub[i][j] = m[keep[i]][keep[j]];
            }
            worst = std::max(worst, Recursive(sub));
        }
        best = std::min(best, worst);
        if (best <= 2) return best + 1;
    }
    return best + 1;
}

int Attempts(const std::vector<std::string>& words) {
    const int n = static_cast<int>(words.size());
    std::vector<std::vector<int>> m(n, std::vector<int>(n, 0xFF));
    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < n; ++j) {
            if (i != j) m[i][j] = Likeness(words[i], words[j]);
        }
    }
    return std::max(kMinAttempts, Recursive(m));
}

// The word count (H:2986): fewer the further Science sits above the minimum.
int WordCount(int difficulty, float science) {
    const int most = std::min(kMaxWords, SettingInt("iHackingMaxWords", 20));
    const int least = std::min(most, SettingInt("iHackingMinWords", 5));
    const float need = std::clamp(25.0f * static_cast<float>(difficulty), 0.0f, 100.0f);
    const float delta = std::max(0.0f, science - need);
    const float fraction = need < 100.0f ? 1.0f - delta / (100.0f - need) : 0.5f;
    return std::min(kMaxWords, least + static_cast<int>(std::lround((most - least) * std::max(0.0f, fraction))));
}

// ----------------------------------------------------------------- the screen

bool Free(const std::string& buffer, int pos, int len) {
    for (int i = std::max(0, pos - kWordGap); i < std::min(kBuffer, pos + len + kWordGap); ++i) {
        if (std::isupper(static_cast<unsigned char>(buffer[i]))) return false;
    }
    return true;
}

// The junk and each word placed at random, two junk characters apart (H:1558).
void BuildBuffer(const std::vector<std::string>& chosen) {
    for (int tries = 0; tries < 5; ++tries) {
        g_p.buffer.assign(kBuffer, ' ');
        for (char& c : g_p.buffer) c = kJunk[Random(static_cast<int>(std::strlen(kJunk)))];
        g_p.words.clear();
        for (const std::string& w : chosen) {
            const int len = static_cast<int>(w.size());
            for (int fail = 0; fail < 100; ++fail) {
                const int pos = Random(kBuffer + 1 - len - kWordGap);
                if (!Free(g_p.buffer, pos, len)) continue;
                g_p.buffer.replace(pos, len, w);
                g_p.words.push_back({w, pos});
                break;
            }
        }
        if (g_p.words.size() == chosen.size()) return;
    }
    Log("hacking: unable to construct a complete password file; continuing with %zu words", g_p.words.size());
}

std::string Escaped(char c) {
    if (c == '<') return "&lt;";
    if (c == '>') return "&gt;";
    if (c == '&') return "&amp;";
    return std::string(1, c);
}

std::string Path(const char* base, int n, const char* prop) {
    return std::string(base) + std::to_string(n) + prop;
}

void SetField(const char* base, int n, const std::string& text) {
    g_p.screen->SetText(Path(base, n, ".text").c_str(), text.c_str());
}

void PaintCell(int i) {
    char color[48] = "";
    if (g_p.lit[i]) std::snprintf(color, sizeof(color), "<font color='#%06X'>", L::kScreen);
    const std::string html = std::string(color) + Escaped(g_p.buffer[i]) + (g_p.lit[i] ? "</font>" : "");
    g_p.screen->SetText(Path(L::kFieldHackCell, i, ".htmlText").c_str(), html.c_str());
}

void PaintGrid() {
    for (int r = 0; r < kRows; ++r) {
        char addr[16];
        std::snprintf(addr, sizeof(addr), "0x%04X", (g_p.address + 12u * r) & 0xFFFFu);
        SetField(L::kFieldHackAddr, r, addr);
    }
    for (int i = 0; i < kBuffer; ++i) PaintCell(i);
}

// The bars behind the highlighted token, one per grid row it touches.
void PaintBars() {
    for (int r = 0; r < kRows; ++r) {
        const int rowStart = r * L::kHackRowChars, rowEnd = rowStart + L::kHackRowChars;
        const int from = std::max(rowStart, g_p.hoverStart), to = std::min(rowEnd, g_p.hoverEnd);
        const bool on = g_p.hoverStart >= 0 && from < to;
        const int col = r / L::kHackRows;
        const double x = on ? (col ? L::kHackCol1X : L::kHackCol0X) + (from - rowStart) * L::kHackCellW
                            : L::kHackBarParkedX;
        g_p.screen->SetNumber(Path(L::kSpriteHackBar, r, "._x").c_str(), x);
        g_p.screen->SetNumber(Path(L::kSpriteHackBar, r, "._y").c_str(),
                              L::kHackGridY + (r % L::kHackRows) * L::kLineH);
        g_p.screen->SetNumber(Path(L::kSpriteHackBar, r, "._width").c_str(),
                              on ? (to - from) * L::kHackCellW : L::kHackCellW);
    }
}

std::string Token() {
    return g_p.hoverStart < 0 ? std::string() : g_p.buffer.substr(g_p.hoverStart, g_p.hoverEnd - g_p.hoverStart);
}

// The log's newest lines at the bottom, above the hovered token's line.
void PaintLog() {
    const int size = static_cast<int>(g_p.log.size());
    const int shown = std::min(size, kLogLines);
    for (int i = 0; i < kLogLines; ++i) {
        const int at = size - shown + i - (kLogLines - shown);
        SetField(L::kFieldHackLog, i, at >= size - shown && at < size ? g_p.log[at] : "");
    }
    SetField(L::kFieldHackLog, kLogLines, g_p.stage == Stage::Playing ? ">" + Token() : "");
}

// One block per attempt left, after the attempts line (the face has no block glyph).
void PaintBlocks(int count) {
    double width = 0;
    g_p.screen->GetNumber(Path(L::kFieldHackHead, 2, ".textWidth").c_str(), &width);
    for (int i = 0; i < L::kHackBlocks; ++i) {
        const bool on = i < count;
        const double x = on ? L::kHackHeadX + width + L::kHackBlockPitch * (i + 1) : L::kHackBarParkedX;
        g_p.screen->SetNumber(Path(L::kSpriteHackBlock, i, "._x").c_str(), x);
        g_p.screen->SetNumber(Path(L::kSpriteHackBlock, i, "._y").c_str(), L::kHackBlockY);
    }
}

void PaintHead(std::uint64_t now) {
    const bool warn = g_p.stage == Stage::Playing && g_p.attempts == 1;
    SetField(L::kFieldHackHead, 0, Setting("sHackingHeader"));
    SetField(L::kFieldHackHead, 1, !warn ? Setting("sHackingHeader2")
                                         : (now / kBlinkMs) % 2 == 0 ? Setting("sHackingWarning") : "");
    SetField(L::kFieldHackHead, 2, std::to_string(g_p.attempts) + " " + Setting("sHackingHeader3"));
    PaintBlocks(g_p.attempts);
}

void AddLog(std::initializer_list<std::string> lines) {
    for (const std::string& line : lines) g_p.log.push_back(line);
}

// ----------------------------------------------------------------- the input

// The cell under a point, -1 for none.
int CellAt(double x, double y) {
    const int row = static_cast<int>((y - L::kHackGridY) / L::kLineH);
    if (y < L::kHackGridY || row >= L::kHackRows) return -1;
    for (int col = 0; col < L::kHackCols; ++col) {
        const double left = col ? L::kHackCol1X : L::kHackCol0X;
        const int i = static_cast<int>((x - left) / L::kHackCellW);
        if (x >= left && i < L::kHackRowChars) return (col * L::kHackRows + row) * L::kHackRowChars + i;
    }
    return -1;
}

// GetGarbageString (H:777): an opener with its closer later in the row and no
// letter between is a pair, unless it was used; else the one character.
void TokenAt(int cell, int* start, int* end) {
    *start = cell;
    *end = cell + 1;
    for (const Word& w : g_p.words) {
        if (!w.removed && cell >= w.offset && cell < w.offset + static_cast<int>(w.text.size())) {
            *start = w.offset;
            *end = w.offset + static_cast<int>(w.text.size());
            return;
        }
    }
    const char* opener = std::strchr(kOpeners, g_p.buffer[cell]);
    if (!opener || std::find(g_p.usedPairs.begin(), g_p.usedPairs.end(), cell) != g_p.usedPairs.end()) return;
    const int rowEnd = (cell / L::kHackRowChars + 1) * L::kHackRowChars;
    for (int i = cell + 1; i < rowEnd; ++i) {
        if (std::isalpha(static_cast<unsigned char>(g_p.buffer[i]))) return;
        if (g_p.buffer[i] == kClosers[opener - kOpeners]) {
            *end = i + 1;
            return;
        }
    }
}

// UpdateHighlight: a click, then the new token typed out, one tick per letter 1.5 letters' time apart.
void HoverSounds(int letters) {
    PlayTerminalSound(TermSound::Enter);
    ClearQueuedTerminalSounds();
    for (int i = 0; i < letters; ++i) {
        QueueTerminalSound(TermSound::Single, static_cast<unsigned>(g_p.letterMs * i * 1.5));
    }
}

void Highlight(int start, int end) {
    if (start == g_p.hoverStart && end == g_p.hoverEnd) return;
    if (start >= 0) HoverSounds(end - start);
    g_p.hoverStart = start;
    g_p.hoverEnd = end;
    for (int i = 0; i < kBuffer; ++i) {
        const std::uint8_t on = start >= 0 && i >= start && i < end;
        if (on == g_p.lit[i]) continue;
        g_p.lit[i] = on;
        PaintCell(i);
    }
    PaintBars();
    PaintLog();
}

// RemoveRandomWord (H:1113): a word that is not the password becomes dots.
void RemoveDud() {
    std::vector<Word*> duds;
    for (Word& w : g_p.words) {
        if (!w.removed && w.text != g_p.password) duds.push_back(&w);
    }
    if (duds.empty()) return;
    Word& w = *duds[Random(static_cast<int>(duds.size()))];
    w.removed = true;
    for (std::size_t i = 0; i < w.text.size(); ++i) {
        g_p.buffer[w.offset + i] = '.';
        PaintCell(w.offset + static_cast<int>(i));
    }
}

int WordsLeft() {
    return static_cast<int>(std::count_if(g_p.words.begin(), g_p.words.end(), [](const Word& w) { return !w.removed; }));
}

// A bracket pair (H:3418): a dud removed, or once per puzzle the attempts back.
void PickPair(const std::string& token) {
    AddLog({">" + token});
    if (WordsLeft() == 1) {
        AddLog({">" + Setting("sHackingDenied")});
        return;
    }
    g_p.usedPairs.push_back(g_p.hoverStart);
    if (g_p.replenished || Random(4) != 0) {
        RemoveDud();
        AddLog({">" + Setting("sHackingDudRemoved")});
    } else {
        g_p.replenished = true;
        g_p.attempts = g_p.maxAttempts;
        AddLog({">" + Setting("sHackingToleranceReset1"), ">" + Setting("sHackingToleranceReset2")});
    }
}

// A guessed word (HandleSelection, H:3463): the password, or one attempt less.
void PickWord(const std::string& word, std::uint64_t now) {
    const int likeness = Likeness(word, g_p.password);
    if (likeness == g_p.length) {
        AddLog({">" + word, ">" + Setting("sHackingGranted"), ">" + Setting("sHackingAccessing1"),
                ">" + Setting("sHackingAccessing2"), ">" + Setting("sHackingAccessing3")});
        g_p.stage = Stage::Granted;
        g_p.stageAt = now;
        g_p.decided = HackOutcome::Hacked;
        PlayTerminalSound(TermSound::Good);
        return;
    }
    PlayTerminalSound(TermSound::Bad);
    g_p.guesses.push_back({word, likeness});
    --g_p.attempts;
    if (g_p.attempts > 0) {
        AddLog({">" + word, ">" + Setting("sHackingDenied"),
                ">" + std::to_string(likeness) + "/" + std::to_string(g_p.length) + " " + Setting("sHackingCorrect") + "."});
        return;
    }
    AddLog({">" + word, ">" + Setting("sHackingDenied"), ">" + Setting("sHackingLockout1"), Setting("sHackingLockout2")});
    g_p.stage = Stage::Lockout;
    g_p.stageAt = now;
    g_p.decided = HackOutcome::LockedOut;
}

void ShowLocked() {
    g_p.stage = Stage::Locked;
    for (int i = 0; i < kBuffer; ++i) g_p.screen->SetText(Path(L::kFieldHackCell, i, ".text").c_str(), "");
    for (int r = 0; r < kRows; ++r) SetField(L::kFieldHackAddr, r, "");
    for (int i = 0; i <= kLogLines; ++i) SetField(L::kFieldHackLog, i, "");
    for (int i = 0; i < L::kHackHeadLines; ++i) SetField(L::kFieldHackHead, i, "");
    PaintBlocks(0);
    g_p.hoverStart = g_p.hoverEnd = -1;
    PaintBars();
    SetField(L::kFieldHackLocked, 0, Setting("sHackingLockout3"));
    SetField(L::kFieldHackLocked, 1, Setting("sHackingLockout4"));
}

// The words still possible after every wrong guess's likeness.
std::vector<std::string> Candidates() {
    std::vector<std::string> out;
    for (const Word& w : g_p.words) {
        bool fits = !w.removed;
        for (const auto& [guess, likeness] : g_p.guesses) fits = fits && Likeness(w.text, guess) == likeness;
        if (fits) out.push_back(w.text);
    }
    return out;
}

// The candidate whose worst likeness answer leaves the fewest candidates.
std::string BestGuess(const std::vector<std::string>& candidates) {
    std::string best;
    std::size_t bestWorst = SIZE_MAX;
    for (const std::string& guess : candidates) {
        std::map<int, std::size_t> split;
        for (const std::string& other : candidates) ++split[Likeness(guess, other)];
        std::size_t worst = 0;
        for (const auto& [likeness, n] : split) worst = std::max(worst, n);
        if (worst < bestWorst) {
            bestWorst = worst;
            best = guess;
        }
    }
    return best;
}

// The first cell of a token reading `text`, -1 for none.
int CellOf(const std::string& text) {
    for (int cell = 0; cell < kBuffer; ++cell) {
        int start = -1, end = -1;
        TokenAt(cell, &start, &end);
        if (start == cell && g_p.buffer.compare(start, end - start, text) == 0) return cell;
    }
    return -1;
}

// An unused bracket pair's first cell, -1 for none.
int PairCell() {
    for (int cell = 0; cell < kBuffer; ++cell) {
        int start = -1, end = -1;
        TokenAt(cell, &start, &end);
        if (start == cell && end - start > 1 && !std::isalpha(static_cast<unsigned char>(g_p.buffer[cell]))) return cell;
    }
    return -1;
}

void ClickCell(int cell) {
    int start = -1, end = -1;
    TokenAt(cell, &start, &end);
    Highlight(start, end);
    const std::string token = Token();
    if (std::isalpha(static_cast<unsigned char>(token[0]))) PickWord(token, GetTickCount64());
    else PickPair(token);
    Highlight(-1, -1);
    PaintLog();
    PaintHead(GetTickCount64());
}

}  // namespace

bool HackSolveStep() {
    if (g_p.stage != Stage::Playing) return false;
    const std::vector<std::string> candidates = Candidates();
    const int pair = candidates.size() > 1 ? PairCell() : -1;
    const int cell = pair >= 0 ? pair : CellOf(BestGuess(candidates));
    if (cell < 0) return false;
    ClickCell(cell);
    return true;
}

bool HackFailStep() {
    if (g_p.stage != Stage::Playing) return false;
    for (const Word& w : g_p.words) {
        if (w.removed || w.text == g_p.password) continue;
        ClickCell(w.offset);
        return true;
    }
    return false;
}

bool HackLockedDisplay() { return g_p.stage == Stage::Locked; }

void LoadHacking(const Json& block) {
    for (const auto& [name, value] : block.fields()) {
        if (name == "words") continue;
        g_settings[name] = value.isNumber() ? std::to_string(value.asInt()) : value.asString();
    }
    if (!g_words.empty() || !block["words"].size()) return;
    for (const Json& w : block["words"].items()) g_words.push_back(w.asString());
    Log("hacking: %zu dictionary words", g_words.size());
}

bool StartHack(CustomMenu& screen, int length, int difficulty, float science, bool lockedOut, unsigned letterMs) {
    g_p = Puzzle();
    g_p.screen = &screen;
    g_p.lit.assign(kBuffer, 0);
    g_p.letterMs = letterMs;
    if (lockedOut) {
        ShowLocked();
        g_p.reported = true;
        return true;
    }
    const std::vector<std::string> chosen = SelectWords(length, WordCount(difficulty, science));
    if (chosen.empty()) {
        Log("hacking: no %d-letter words to hack with", length);
        g_p.stage = Stage::Off;
        return false;
    }
    std::vector<std::string> shuffled = chosen;
    for (int i = 0; i < 4; ++i) Shuffle(shuffled);
    g_p.password = shuffled[Random(static_cast<int>(shuffled.size()))];
    g_p.length = length;
    g_p.attempts = g_p.maxAttempts = Attempts(chosen);
    g_p.address = static_cast<unsigned>(g_rng()) & 0xFFF0u;
    BuildBuffer(chosen);
    g_p.stage = Stage::Playing;
    g_p.hoverStart = g_p.hoverEnd = -1;
    PaintGrid();
    PaintBars();
    PaintLog();
    PaintHead(GetTickCount64());
    Log("hacking: %zu words of %d letters, %d attempts", g_p.words.size(), length, g_p.attempts);
    return true;
}

bool HackActive() { return g_p.stage != Stage::Off; }

void HackHover(double x, double y) {
    if (g_p.stage != Stage::Playing) return;
    const int cell = CellAt(x, y);
    int start = -1, end = -1;
    if (cell >= 0) TokenAt(cell, &start, &end);
    Highlight(start, end);
}

void HackClick(double x, double y) {
    HackHover(x, y);
    const std::string token = Token();
    if (g_p.stage != Stage::Playing || token.size() < 2) return;
    if (std::isalpha(static_cast<unsigned char>(token[0]))) PickWord(token, GetTickCount64());
    else PickPair(token);
    Highlight(-1, -1);
    PaintLog();
    PaintHead(GetTickCount64());
}

HackOutcome HackTick(std::uint64_t now) {
    if (g_p.decided != HackOutcome::Playing) return std::exchange(g_p.decided, HackOutcome::Playing);
    if (g_p.stage == Stage::Playing) PaintHead(now);
    if (g_p.stage == Stage::Granted && now - g_p.stageAt >= kAccessMs && !g_p.reported) {
        g_p.reported = true;
        return HackOutcome::Granted;
    }
    if (g_p.stage == Stage::Lockout && now - g_p.stageAt >= kLockoutMs) ShowLocked();
    return HackOutcome::Playing;
}

void EndHack() {
    if (!g_p.screen) return;
    ShowLocked();
    SetField(L::kFieldHackLocked, 0, "");
    SetField(L::kFieldHackLocked, 1, "");
    g_p.stage = Stage::Off;
}

}  // namespace tesruntime::fallout
