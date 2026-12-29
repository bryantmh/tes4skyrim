#include "chargen_menu.h"

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <iterator>
#include <mutex>
#include <string>
#include <vector>

#include "actor_stats.h"
#include "attribute_screen.h"
#include "chargen_layout.h"
#include "chargen_tables.h"
#include "conversation.h"
#include "conversation_modal.h"
#include "dialogue_state.h"
#include "ids.h"
#include "leveling.h"
#include "levelup_menu.h"
#include "log.h"
#include "main_thread.h"
#include "menu.h"
#include "menu_widgets.h"
#include "mod_event.h"
#include "script_tables.h"
#include "settings.h"
#include "stat_tip.h"
#include "sheet_layout.h"
#include "stats_layout.h"
#include "ui_message.h"

namespace tesruntime::mw {

namespace {

namespace cl = chargen_layout;

constexpr int kClassKind = 1;
constexpr int kSignKind = 2;
constexpr int kAttributesKind = 3;
constexpr const char* kPlayer = "player";
constexpr int kFavoredCount = 2;
// The SKIL table's rows, by TES3 skill index (a TES4 game stages its own under them).
constexpr int kSkillCount = 27;

// The choice global's value for a pick the asking plugin has no entry of.
constexpr float kNotListed = -1.0f;

// The class picture a specialization falls back on, and its GMST name.
constexpr const char* kSpecImages[] = {"warrior", "mage", "thief"};
constexpr const char* kSpecGmst[][2] = {{"sSpecializationCombat", "Combat"},
                                        {"sSpecializationMagic", "Magic"},
                                        {"sSpecializationStealth", "Stealth"}};

// The keys that edit a custom class's name (Scaleform's key codes, which are
// Windows' virtual keys), and the shift bit a key event carries. Letters come
// from the character events the raised text input sends, capitals and all;
// the key's own letter stands in only until the first such event arrives.
constexpr std::uint32_t kKeyBackspace = 8;
constexpr std::uint32_t kKeyEnter = 13;
constexpr std::uint32_t kKeySpace = 32;
constexpr std::uint32_t kKeyMinus = 189;
constexpr std::uint32_t kKeyQuote = 222;
constexpr std::uint8_t kShiftHeld = 0x01;
constexpr char32_t kFirstPrintable = 0x20;
constexpr char32_t kDelete = 0x7f;
constexpr char32_t kLastLatin1 = 0xff;

// The class name must fit beside its label in the stats window's info box.
constexpr double kNameGap = 8;

constexpr Rect kClassOk{cl::kClassOkX, cl::kClassOkY, cl::kClassOkW, cl::kClassOkH};
constexpr Rect kSignOk{cl::kBirthOkX, cl::kBirthOkY, cl::kBirthOkW, cl::kBirthOkH};

CustomMenu& ClassMenu() {
    static CustomMenu menu("MorrowindClassMenu", "morrowind_class");
    return menu;
}

CustomMenu& SignMenu() {
    static CustomMenu menu("MorrowindBirthMenu", "morrowind_birth");
    return menu;
}

std::string Path(const std::string& name, const char* property) {
    return "_root." + name + property;
}

ListPane g_classes{{cl::kClassListViewX, cl::kClassListViewY, cl::kClassListViewW,
                    cl::kClassListViewH},
                   {cl::kClassListScrollX, cl::kClassListScrollY, cl::kClassListScrollW,
                    cl::kClassListScrollH}, cl::kRowH, cl::kListRows};
ListPane g_signs{{cl::kBirthListViewX, cl::kBirthListViewY, cl::kBirthListViewW,
                  cl::kBirthListViewH},
                 {cl::kBirthListScrollX, cl::kBirthListScrollY, cl::kBirthListScrollW,
                  cl::kBirthListScrollH}, cl::kRowH, cl::kListRows};

// What was asked for: the menu, and the TES4 plugin whose script asked (null
// for a TES3 script or the console). `open` once the menu has been posted open;
// `ownSigns` when the script offers its game's own signs.
struct Asked {
    int kind = 0;
    const ChargenTable* table = nullptr;
    bool open = false;
    const std::vector<SignRow>* ownSigns = nullptr;
};
Asked g_asked;

// Ticks a menu posted open may take to come up (about three seconds), and
// how many it has taken.
constexpr int kOpenTicks = 90;
int g_waitTicks = 0;

// A custom class's name and favored attributes, and what is hovered. Whether
// a character event has arrived this session, so keys stop typing letters.
std::string g_customName;
// The class choice's "create a class": the list opens on the custom class.
bool g_openCustom = false;
std::vector<int> g_picks;
int g_hoverPick = -1;
bool g_hoverOk = false;
bool g_charEvents = false;
std::string g_shownSign;
// The effect icons on the spell list's lines now, `Icon<row>_<key>`.
std::vector<std::string> g_shownIcons;

// ------------------------------------------------------------- the class menu

const std::vector<ClassRow>& Classes() { return MenuClasses(); }

bool CustomChosen() { return g_classes.chosen == static_cast<int>(Classes().size()); }

std::string CustomName() { return GmstText("sCustomClassName", "Custom Class"); }

const ClassRow* ChosenRow() {
    const int index = g_classes.chosen;
    if (index < 0 || CustomChosen()) return nullptr;
    return &Classes()[static_cast<std::size_t>(index)];
}

// How many skills `attribute` governs in each specialization.
std::vector<int> GovernedBySpecialization(int attribute) {
    std::vector<int> counts(kSpecializationCount, 0);
    for (int skill = 0; skill < kSkillCount; ++skill) {
        const SkillDef* def = FindSkill(skill);
        if (def && def->attribute == attribute && def->specialization >= 0 &&
            def->specialization < kSpecializationCount) {
            ++counts[static_cast<std::size_t>(def->specialization)];
        }
    }
    return counts;
}

// A custom class's specialization, from its favored attributes: the one most
// of the skills they govern belong to; a tie goes to the first pick's, then to
// the earlier specialization.
int CustomSpecialization() {
    std::vector<int> total(kSpecializationCount, 0);
    std::vector<int> first(kSpecializationCount, 0);
    for (std::size_t i = 0; i < g_picks.size(); ++i) {
        const std::vector<int> counts = GovernedBySpecialization(g_picks[i]);
        for (int s = 0; s < kSpecializationCount; ++s) total[s] += counts[s];
        if (i == 0) first = counts;
    }
    int best = 0;
    for (int s = 1; s < kSpecializationCount; ++s) {
        if (total[s] > total[best] || (total[s] == total[best] && first[s] > first[best])) best = s;
    }
    return best;
}

int Specialization() {
    if (CustomChosen()) return CustomSpecialization();
    const ClassRow* row = ChosenRow();
    return row ? std::clamp(row->specialization, 0, kSpecializationCount - 1) : -1;
}

int Favored(int slot) {
    if (CustomChosen()) {
        return slot < static_cast<int>(g_picks.size()) ? g_picks[static_cast<std::size_t>(slot)]
                                                       : -1;
    }
    const ClassRow* row = ChosenRow();
    return row ? row->favored[slot] : -1;
}

bool ClassReady() {
    if (g_classes.chosen < 0) return false;
    return !CustomChosen() ||
           (static_cast<int>(g_picks.size()) == kFavoredCount && !g_customName.empty());
}

// The level-up picture of the class's name, else its specialization's.
std::string ClassImage() {
    std::string key;
    const ClassRow* row = ChosenRow();
    for (char c : row ? row->name : std::string()) {
        if (std::isalnum(static_cast<unsigned char>(c))) {
            key.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(c))));
        }
    }
    for (const char* image : stats_layout::kClassImages) {
        if (key == image) return key;
    }
    const int spec = Specialization();
    return spec >= 0 ? kSpecImages[spec] : "";
}

Rect PickRect(int attribute) {
    return {cl::kPick0X + (attribute / cl::kPickPerColumn) * cl::kPickColumnStep,
            cl::kPick0Y + (attribute % cl::kPickPerColumn) * cl::kRowH, cl::kPick0W,
            cl::kPick0H};
}

void SetClassText(const std::string& field, const std::string& text) {
    ClassMenu().SetText(Path(field, ".text").c_str(), text.c_str());
}

// A custom class: its name in the edit box with the caret, as OpenMW's
// CreateClassDialog labels it, and the attributes to pick.
void PushCustom(bool custom) {
    SetClassText("NameLabel", custom ? GmstText("sName", "Name") : "");
    SetClassText("NameText", custom ? g_customName + "_" : "");
    ClassMenu().SetNumber("_root.NameBox._visible", custom ? 1 : 0);
    SetClassText("PickHeader", custom ? GmstText("sChooseClassMenu2", "Favorite Attributes:")
                                      : "");
    for (int a = 0; a < kAttributeCount; ++a) {
        const std::string pick = "Pick" + std::to_string(a);
        SetClassText(pick, custom ? AttributeName(a) : "");
        const bool picked = std::find(g_picks.begin(), g_picks.end(), a) != g_picks.end();
        unsigned color = a == g_hoverPick ? Colors().normalOver : Colors().normal;
        if (picked) color = Colors().normalPressed;
        ClassMenu().SetNumber(Path(pick, ".textColor").c_str(), color);
    }
}

void PushClass() {
    std::vector<std::string> names;
    for (const ClassRow& row : Classes()) names.push_back(row.name);
    names.push_back(CustomName());
    g_classes.count = static_cast<int>(names.size());
    g_classes.Push(ClassMenu(), names);
    const bool custom = CustomChosen();
    const int spec = Specialization();
    SetClassText("SpecHeader", GmstText("sChooseClassMenu1", "Specialization:"));
    SetClassText("SpecName", spec >= 0 ? GmstText(kSpecGmst[spec][0], kSpecGmst[spec][1]) : "");
    SetClassText("FavHeader", GmstText("sChooseClassMenu2", "Favorite Attributes:"));
    for (int slot = 0; slot < kFavoredCount; ++slot) {
        const int a = Favored(slot);
        SetClassText("Fav" + std::to_string(slot), a >= 0 && a < kAttributeCount ? AttributeName(a) : "");
    }
    const ClassRow* row = ChosenRow();
    SetClassText("Description", row ? row->description : "");
    PushCustom(custom);
    const std::string image = ClassImage();
    for (const char* name : stats_layout::kClassImages) {
        ClassMenu().SetNumber(Path(std::string("Class_") + name, "._visible").c_str(),
                              image == name ? 1 : 0);
    }
    SetClassText("OkCaption", GmstText("sOK", "OK"));
    unsigned ok = g_hoverOk ? Colors().normalOver : Colors().normal;
    if (!ClassReady()) ok = Colors().disabled;
    ClassMenu().SetNumber("_root.OkCaption.textColor", ok);
}

// LevelupDialog's coins, for two: a picked attribute is taken back; with both
// picked, the last moves to the new one.
void Pick(int attribute) {
    const auto found = std::find(g_picks.begin(), g_picks.end(), attribute);
    if (found != g_picks.end()) {
        g_picks.erase(found);
    } else if (static_cast<int>(g_picks.size()) == kFavoredCount) {
        g_picks.back() = attribute;
    } else {
        g_picks.push_back(attribute);
    }
}

// The character a key types into the name before any character event has
// come: the event's own when it carries one, else the key's letter (a capital
// with Shift), digit or mark. 0 for a key that types nothing.
char TypedChar(std::uint32_t code, char ascii, std::uint8_t mods) {
    if (ascii >= ' ' && ascii <= '~') return ascii;
    if (code >= 'A' && code <= 'Z') {
        return static_cast<char>((mods & kShiftHeld) ? code : std::tolower(static_cast<int>(code)));
    }
    if (code >= '0' && code <= '9') return static_cast<char>(code);
    if (code == kKeySpace) return ' ';
    if (code == kKeyMinus) return '-';
    if (code == kKeyQuote) return '\'';
    return 0;
}

// A Latin-1 character as UTF-8, the encoding the movie's text takes.
std::string Utf8(char32_t c) {
    if (c < 0x80) return std::string(1, static_cast<char>(c));
    return {static_cast<char>(0xc0 | (c >> 6)), static_cast<char>(0x80 | (c & 0x3f))};
}

// Adds `piece` to the custom name while the name still fits beside its label
// in the stats window; a leading space is not taken.
void AppendToName(const std::string& piece) {
    const double room = sheet_layout::kInfoRowW - 2 * sheet_layout::kTextX - TextWidth(GmstText("sClass", "Class")) - kNameGap;
    if ((piece == " " && g_customName.empty()) || TextWidth(g_customName + piece) > room) return;
    g_customName += piece;
}

// Removes the name's last character, a UTF-8 sequence whole.
void EraseFromName() {
    while (!g_customName.empty()) {
        const unsigned char last = static_cast<unsigned char>(g_customName.back());
        g_customName.pop_back();
        if ((last & 0xc0) != 0x80) return;
    }
}

// ------------------------------------------------------------- the birthsign menu

const std::vector<SignRow>& Signs() { return g_asked.ownSigns ? *g_asked.ownSigns : MenuSigns(); }

void ShowSignImage(const std::string& image) {
    if (image == g_shownSign) return;
    if (!g_shownSign.empty()) {
        SignMenu().SetNumber(Path("Sign_" + g_shownSign, "._x").c_str(),
                             cl::kBirthImageX - cl::kOffstage);
    }
    if (!image.empty()) {
        SignMenu().SetNumber(Path("Sign_" + image, "._x").c_str(), cl::kBirthImageX);
    }
    g_shownSign = image;
}

// The sign's spell list as OpenMW's BirthDialog lays it out: headers in the
// header color, spell names, and each effect indented past its icon.
void PushSpellLines(const SignRow* row) {
    for (const std::string& icon : g_shownIcons) {
        SignMenu().SetNumber(Path(icon, "._x").c_str(), cl::kBirthLine0X - cl::kOffstage);
    }
    g_shownIcons.clear();
    for (int r = 0; r < cl::kBirthLines; ++r) {
        const SignLine* line = row && r < static_cast<int>(row->lines.size()) ? &row->lines[r]
                                                                               : nullptr;
        const std::string field = "Line" + std::to_string(r);
        const bool effect = line && line->kind == 'e';
        SignMenu().SetText(Path(field, ".text").c_str(), line ? line->text.c_str() : "");
        SignMenu().SetNumber(Path(field, "._x").c_str(),
                             cl::kBirthLine0X + (effect ? cl::kIconIndent : 0));
        SignMenu().SetNumber(Path(field, ".textColor").c_str(),
                             line && line->kind == 'h' ? Colors().header : Colors().normal);
        if (!effect || line->icon.empty()) continue;
        g_shownIcons.push_back("Icon" + std::to_string(r) + "_" + line->icon);
        SignMenu().SetNumber(Path(g_shownIcons.back(), "._x").c_str(),
                             cl::kBirthLine0X + cl::kIconLeft);
    }
}

void PushSign() {
    std::vector<std::string> names;
    for (const SignRow& row : Signs()) names.push_back(row.name);
    g_signs.count = static_cast<int>(names.size());
    g_signs.Push(SignMenu(), names);
    const SignRow* row = g_signs.chosen >= 0 ? &Signs()[static_cast<std::size_t>(g_signs.chosen)]
                                             : nullptr;
    PushSpellLines(row);
    ShowSignImage(row ? row->image : std::string());
    SignMenu().SetText("_root.OkCaption.text", GmstText("sOK", "OK").c_str());
    unsigned ok = g_hoverOk ? Colors().normalOver : Colors().normal;
    if (g_signs.chosen < 0) ok = Colors().disabled;
    SignMenu().SetNumber("_root.OkCaption.textColor", ok);
}

// ------------------------------------------------------------- finishing

float* Slot(const FormRef& ref) {
    return ref.plugin.empty() || !Hooks().globalSlot ? nullptr
                                                    : Hooks().globalSlot(ref.plugin, ref.formId);
}

// The note that the character's class or birthsign was picked for `plugin`.
std::string AnsweredKey(int kind, const std::string& plugin) {
    return (kind == kClassKind ? "class for " : "sign for ") + plugin;
}

// Answers the asking TES4 script with its own index of `name` + 1, or
// kNotListed when its plugin has no such entry; then the request clears.
void Answer(const FormRef& choice, const std::vector<std::string>& names, const std::string& name) {
    if (!g_asked.table) return;
    NoteChargen(AnsweredKey(g_asked.kind, g_asked.table->plugin));
    const int index = IndexOfName(names, name);
    if (float* slot = Slot(choice)) *slot = index >= 0 ? static_cast<float>(index + 1) : kNotListed;
    if (float* slot = Slot(g_asked.table->request)) *slot = 0.0f;
}

void FinishClass() {
    const std::string name = CustomChosen() ? g_customName : ChosenRow()->name;
    ChooseClass(name, Specialization(), Favored(0), Favored(1));
    if (g_asked.table) Answer(g_asked.table->classChoice, g_asked.table->classes, name);
    g_asked = {};
    ClassMenu().Close();
}

// The sign's spells are granted here for every game, and the last sign's
// taken back, as OpenMW rebuilds the player's spells from the new sign.
void SwapSpells(const SignRow* old, const SignRow& row) {
    if (!Hooks().addSpell) return;
    if (old && Hooks().removeSpell) {
        for (const std::string& id : old->spellIds) Hooks().removeSpell(kPlayer, id);
    }
    for (const std::string& id : row.spellIds) Hooks().addSpell(kPlayer, id);
}

// The asker's own index of the own sign `record`, or -1.
int OwnSignIndex(const std::string& record) {
    const std::vector<SignRow>& own = g_asked.table->ownSigns;
    for (std::size_t i = 0; i < own.size(); ++i) {
        if (own[i].record == record) return static_cast<int>(i);
    }
    return -1;
}

// The own sign picked before in this game's own menu, as its choice global says, or null.
const SignRow* PickedOwnSign() {
    const float* slot = Slot(g_asked.table->signChoice);
    const int picked = slot ? static_cast<int>(*slot) - 1 : -1;
    if (picked < 0) return nullptr;
    for (const SignRow& row : *g_asked.ownSigns) {
        if (OwnSignIndex(row.record) == picked) return &row;
    }
    return nullptr;
}

// Grants a pick of the game's own signs in place of the last such pick, and
// answers its script. The character's birthsign stays what it is.
// See: docs/commentary/morrowind_runtime.md#own-signs
void FinishOwnSign(const SignRow& row) {
    SwapSpells(PickedOwnSign(), row);
    if (float* slot = Slot(g_asked.table->signChoice)) *slot = static_cast<float>(OwnSignIndex(row.record) + 1);
    if (float* slot = Slot(g_asked.table->request)) *slot = 0.0f;
}

void FinishSharedSign(const SignRow& row) {
    SwapSpells(FindSignRow(ChosenBirthsign()), row);
    ChooseBirthsign(row.name);
    if (!g_asked.table) return;
    // A game with signs of its own keeps its choice global for those.
    Answer(g_asked.table->ownSigns.empty() ? g_asked.table->signChoice : FormRef{}, g_asked.table->signs, row.name);
}

void FinishSign() {
    const SignRow& row = Signs()[static_cast<std::size_t>(g_signs.chosen)];
    g_asked.ownSigns ? FinishOwnSign(row) : FinishSharedSign(row);
    g_asked = {};
    SignMenu().Close();
}

// ------------------------------------------------------------- the input

void OnClassClick(double x, double y) {
    const int before = g_classes.chosen;
    if (g_classes.Click(x, y)) {
        if (g_classes.chosen != before) g_picks.clear();
    } else if (kClassOk.Contains(x, y) && ClassReady()) {
        FinishClass();
        return;
    } else {
        for (int a = 0; a < kAttributeCount && CustomChosen(); ++a) {
            if (PickRect(a).Contains(x, y)) Pick(a);
        }
    }
    PushClass();
}

void OnClassHover(double x, double y) {
    g_classes.Follow(y);
    g_classes.hover = g_classes.drag.Active() ? -1 : g_classes.RowAt(x, y);
    g_hoverOk = kClassOk.Contains(x, y);
    g_hoverPick = -1;
    for (int a = 0; a < kAttributeCount && CustomChosen(); ++a) {
        if (PickRect(a).Contains(x, y)) g_hoverPick = a;
    }
    PushClass();
}

// Backspace erases from the custom class's name and Enter is OK; until a
// character event has come, a key also types its own letter.
void OnClassKey(std::uint32_t code, char ascii, std::uint8_t mods) {
    if (code == kKeyEnter) {
        if (ClassReady()) FinishClass();
        return;
    }
    if (!CustomChosen()) return;
    if (code == kKeyBackspace) {
        EraseFromName();
    } else if (const char c = g_charEvents ? 0 : TypedChar(code, ascii, mods); c) {
        AppendToName(std::string(1, c));
    }
    PushClass();
}

// A character typed into the custom class's name, as it was typed.
void OnClassTyped(std::uint32_t character) {
    if (!g_charEvents) Log("chargen: character events arrive; typing takes them");
    g_charEvents = true;
    const char32_t c = static_cast<char32_t>(character);
    if (!CustomChosen() || c < kFirstPrintable || c == kDelete || c > kLastLatin1) return;
    AppendToName(Utf8(c));
    PushClass();
}

void OnSignClick(double x, double y) {
    if (!g_signs.Click(x, y) && kSignOk.Contains(x, y) && g_signs.chosen >= 0) {
        FinishSign();
        return;
    }
    PushSign();
}

void OnSignHover(double x, double y) {
    g_signs.Follow(y);
    g_signs.hover = g_signs.drag.Active() ? -1 : g_signs.RowAt(x, y);
    g_hoverOk = kSignOk.Contains(x, y);
    PushSign();
}

// The index of the row named `name` (any case) in `rows`, or -1.
template <typename Row>
int RowNamed(const std::vector<Row>& rows, const std::string& name) {
    for (std::size_t i = 0; i < rows.size(); ++i) {
        if (_stricmp(rows[i].name.c_str(), name.c_str()) == 0) return static_cast<int>(i);
    }
    return -1;
}

// The row the asking plugin's class choice global already names (a converted
// SetClass writes it before asking, as a class quiz's result), or -1.
int SuggestedClassIndex() {
    if (!g_asked.table) return -1;
    const float* slot = Slot(g_asked.table->classChoice);
    const int named = slot ? static_cast<int>(*slot) : 0;
    const std::vector<std::string>& names = g_asked.table->classes;
    if (named < 1 || named > static_cast<int>(names.size())) return -1;
    return RowNamed(Classes(), names[named - 1]);
}

// The class the script suggests, else the class the player has now, chosen
// when the menu opens again; a name the list lacks is the custom class,
// restored whole. With none yet, the first row, as OpenMW's PickClassDialog
// starts.
int ChosenClassIndex() {
    if (g_openCustom) {
        g_openCustom = false;
        return static_cast<int>(Classes().size());
    }
    const int suggested = SuggestedClassIndex();
    if (suggested >= 0) return suggested;
    const std::string chosen = ChosenClass();
    const std::vector<ClassRow>& rows = Classes();
    const int row = RowNamed(rows, chosen);
    if (row >= 0) return row;
    if (chosen.empty()) return 0;
    g_customName = chosen;
    for (int slot = 0; slot < kFavoredCount; ++slot) {
        if (FavoredAttribute(slot) >= 0) g_picks.push_back(FavoredAttribute(slot));
    }
    return static_cast<int>(rows.size());
}

// The sign the player has now, else the first, as OpenMW's BirthDialog starts.
int ChosenSignIndex() {
    const std::vector<SignRow>& rows = Signs();
    const SignRow* own = g_asked.ownSigns ? PickedOwnSign() : nullptr;
    const int row = own ? static_cast<int>(own - rows.data()) : RowNamed(rows, ChosenBirthsign());
    return row >= 0 ? row : rows.empty() ? -1 : 0;
}

// Picks the chosen row, scrolled into view.
void ChooseOnOpen(ListPane& pane, int row) {
    pane.chosen = row;
    pane.top = std::clamp(row - cl::kListRows + 1, 0, std::max(0, row));
}

// What a menu shows when it comes up, whoever opened it.
void StartMenu(int kind) {
    g_hoverOk = false;
    g_shownSign.clear();
    g_shownIcons.clear();
    if (kind == kClassKind) {
        g_picks.clear();
        g_customName.clear();
        ChooseOnOpen(g_classes, ChosenClassIndex());
    } else {
        ChooseOnOpen(g_signs, ChosenSignIndex());
    }
}

void OpenAsked() {
    g_asked.open = true;
    StartMenu(g_asked.kind);
    if (g_asked.kind == kClassKind) {
        ClassMenu().Open();
    } else {
        SignMenu().Open();
    }
    Log("chargen: %s menu opened for %s", g_asked.kind == kClassKind ? "class" : "birthsign",
        g_asked.table ? g_asked.table->plugin.c_str() : "a TES3 script");
}

bool HasRows(int kind) {
    return kind == kClassKind ? !MenuClasses().empty() : !MenuSigns().empty();
}

// Asks for a class (4) or birthsign (5) only of a character with none, or
// whose last one was picked for the same plugin, which may offer it again.
constexpr int kOnce = 3;

// The MCM's switch for both menus, in every game.
// See: docs/commentary/morrowind_runtime.md#chargen-switch
std::atomic<bool> g_menusOn{true};

// Answers a script's class or birthsign request with no pick, as a menu's pick its plugin does not list is answered.
void AnswerSwitchedOff(int kind, bool once, const ChargenTable& table) {
    if (!once) {
        if (float* slot = Slot(kind == kClassKind ? table.classChoice : table.signChoice)) *slot = kNotListed;
    }
    *Slot(table.request) = 0.0f;
    Log("chargen: %s's %s menu skipped -- switched off", table.plugin.c_str(), kind == kClassKind ? "class" : "birthsign");
}

// Whether `table`'s game leaves the character's class or birthsign as another game gave it.
bool Settled(int kind, const ChargenTable& table) {
    const bool has = !(kind == kClassKind ? ChosenClass() : ChosenBirthsign()).empty();
    return !SheetEnabled() || (has && !ChargenNote(AnsweredKey(kind, table.plugin)));
}

// A converted script's request: 1 or 2 asks; minus that is one already taken,
// which after a load no menu is open for any more. 3 asks for the attribute
// screen, which needs no answer.
void TakeRequest() {
    for (const ChargenTable& table : ChargenTables()) {
        float* slot = Slot(table.request);
        const int value = slot ? static_cast<int>(*slot) : 0;
        const bool once = value == kClassKind + kOnce || value == kSignKind + kOnce;
        const int kind = once ? value - kOnce : std::abs(value);
        const std::vector<SignRow>* own = kind == kSignKind && !once ? OwnSigns(table) : nullptr;
        if (value > 0 && (kind == kClassKind || kind == kSignKind) && !g_menusOn && !own) {
            AnswerSwitchedOff(kind, once, table);
            continue;
        }
        if (!once && !SheetEnabled()) continue;
        if (once && Settled(kind, table)) {
            *slot = 0.0f;
            Log("chargen: %s's %s menu skipped -- the character has one, or the sheet is off", table.plugin.c_str(),
                kind == kClassKind ? "class" : "birthsign");
            continue;
        }
        if (kind == kAttributesKind) {
            *slot = 0.0f;
            Log("chargen: %s asks for the attribute screen", table.plugin.c_str());
            AskAttributeScreen();
            continue;
        }
        if (kind != kClassKind && kind != kSignKind) continue;
        const bool rows = own || HasRows(kind);
        *slot = rows ? static_cast<float>(-kind) : 0.0f;
        Log("chargen: %s asks for the %s menu%s", table.plugin.c_str(),
            kind == kClassKind ? "class" : "birthsign",
            rows ? "" : " -- the runtime's menu table has none, the script shows its own");
        if (!rows) continue;
        g_asked = {kind, &table, false, own};
        return;
    }
}

// A mod event from a game whose opening never had these menus (Nehrim, which
// has no class menu; Redguard and Skyrim, which have neither): the plugin's file name, and
// 1 for the class or 2 for the birthsign. Served in turn, once the world is
// there to open a menu over.
// See: docs/plans/character_sheet.md#redesign
constexpr const char* kIntroEvent = "LegacyRuntimeAskChargen";

struct Intro {
    std::string plugin;
    int kind;
};
std::mutex g_introLock;
std::deque<Intro> g_intros;

class IntroSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->strArg || std::strcmp(event->eventName, kIntroEvent) != 0) return 0;
        const int kind = static_cast<int>(event->numArg);
        if (kind != kClassKind && kind != kSignKind) return 0;
        const std::lock_guard<std::mutex> lock(g_introLock);
        g_intros.push_back({event->strArg, kind});
        return 0;
    }
};
IntroSink g_introSink;

// The switch's new value. Turned on in play, it asks a player who was never asked; the menus open as the MCM closes.
void SwitchMenus(int value) {
    const bool on = value != 0;
    if (g_menusOn.exchange(on) || !on) return;
    const std::lock_guard<std::mutex> lock(g_introLock);
    g_intros.push_back({"", kClassKind});
    g_intros.push_back({"", kSignKind});
}

// The table of a loaded converted game, or of Skyrim, which has no rows of its own; null for any other plugin.
const ChargenTable* TableOf(const std::string& plugin) {
    static const ChargenTable skyrim{ids::kSkyrimMaster};
    if (_stricmp(plugin.c_str(), ids::kSkyrimMaster) == 0) return &skyrim;
    for (const ChargenTable& table : ChargenTables()) {
        if (_stricmp(table.request.plugin.c_str(), plugin.c_str()) == 0) return &table;
    }
    return nullptr;
}

// Whether a player whose switch was just turned on still lacks the class or birthsign.
bool Lacks(int kind) {
    return SheetEnabled() && (kind == kClassKind ? ChosenClass() : ChosenBirthsign()).empty();
}

void TakeIntro() {
    if (Hooks().gamePaused && Hooks().gamePaused()) return;
    const std::lock_guard<std::mutex> lock(g_introLock);
    if (g_intros.empty()) return;
    const Intro intro = g_intros.front();
    g_intros.pop_front();
    const bool switched = intro.plugin.empty();
    const ChargenTable* table = switched ? nullptr : TableOf(intro.plugin);
    const bool wanted = switched ? Lacks(intro.kind) : table && !Settled(intro.kind, *table);
    const bool asks = g_menusOn && HasRows(intro.kind) && wanted;
    Log("chargen: %s %s the %s menu", switched ? "the switch" : intro.plugin.c_str(), asks ? "asks for" : "skips",
        intro.kind == kClassKind ? "class" : "birthsign");
    if (asks) g_asked = {intro.kind, table, false};
}

// ------------------------------------------------------------- the class choice

// EnableClassMenu first asks how the class is chosen (OpenMW's
// ClassChoiceDialog): answer the quiz, pick from the list, create a custom
// class, or go back to the race menu. The quiz asks its questions in turn,
// each answer order shuffled (sGenerateClassSteps), then offers the class its
// answers point to (GenerateClassResultDialog).
// See: docs/commentary/morrowind_runtime.md#class-choice
enum class Choice { kNone, kAsking, kQuiz, kResult, kRace };
enum class Way { kQuiz, kPick, kCreate, kBack };

Choice g_choice = Choice::kNone;
// The clicked button, stored by the box's callback for the next tick.
std::atomic<int> g_clicked{-1};
std::vector<Way> g_ways;
int g_quizStep = 0;
int g_quizScores[3] = {};
// The specialization behind each shown answer, and the class they point to.
int g_answerSpec[3] = {0, 1, 2};
std::string g_quizClass;
bool g_raceOpened = false;

// OpenMW's six answer orders, one rolled per question.
constexpr int kAnswerOrders[6][3] = {{0, 1, 2}, {0, 2, 1}, {1, 0, 2}, {1, 2, 0}, {2, 0, 1}, {2, 1, 0}};

void OnClick(int button) { g_clicked = button; }

// The next box, raised only once the last one has closed: a box raised while
// the last is still closing is closed in its place, and that close answers it.
std::string g_askText;
std::vector<std::string> g_askButtons;
bool g_askPending = false;

void Ask(Choice next, const std::string& text, const std::vector<std::string>& buttons) {
    g_choice = next;
    g_askText = text;
    g_askButtons = buttons;
    g_askPending = true;
}

void RaisePending() {
    if (!g_askPending || EngineMenuOpen(ids::kMessageBoxMenu)) return;
    g_askPending = false;
    Log("chargen: asks '%.40s' with %zu button(s)", g_askText.c_str(), g_askButtons.size());
    Hooks().choiceBox(g_askText, g_askButtons, OnClick);
}

void AskHowToChoose() {
    g_ways.clear();
    std::vector<std::string> buttons;
    const auto offer = [&buttons](Way way, const char* gmst, const char* fallback) {
        g_ways.push_back(way);
        buttons.push_back(GmstText(gmst, fallback));
    };
    if (!MenuQuiz().empty()) offer(Way::kQuiz, "sClassChoiceMenu1", "Answer his questions");
    offer(Way::kPick, "sClassChoiceMenu2", "Pick from the class list");
    offer(Way::kCreate, "sClassChoiceMenu3", "Create a custom class");
    if (Hooks().showRaceMenu) offer(Way::kBack, "sBack", "Back");
    Ask(Choice::kAsking, "", buttons);
}

// The widest line of an answer button, in characters: Skyrim's box sets its
// buttons side by side, and Morrowind's longest answers run off the screen.
constexpr std::size_t kAnswerLine = 34;

// `text` broken into lines of at most kAnswerLine characters at spaces.
std::string Wrapped(const std::string& text) {
    std::string out;
    std::size_t line = 0;
    std::size_t at = 0;
    while (at < text.size()) {
        const std::size_t space = text.find(' ', at);
        const std::string word = text.substr(at, space == std::string::npos ? std::string::npos : space - at);
        if (line && line + 1 + word.size() > kAnswerLine) {
            out += '\n';
            line = 0;
        } else if (line) {
            out += ' ';
            ++line;
        }
        out += word;
        line += word.size();
        at = space == std::string::npos ? text.size() : space + 1;
    }
    return out;
}

void AskQuestion() {
    const QuizRow& row = MenuQuiz()[g_quizStep];
    const int* order = kAnswerOrders[std::rand() % 6];
    std::vector<std::string> buttons;
    for (int i = 0; i < 3; ++i) {
        g_answerSpec[i] = order[i];
        buttons.push_back(Wrapped(row.answers[order[i]]));
    }
    if (Hooks().say && !row.sound.empty()) Hooks().say("", row.sound, "");
    Ask(Choice::kQuiz, row.question, buttons);
}

// The class the answers point to, OpenMW's showClassQuestionDialog verbatim.
std::string QuizClass(int combat, int magic, int stealth) {
    if (combat > 7) return "Warrior";
    if (magic > 7) return "Mage";
    if (stealth > 7) return "Thief";
    switch (combat) {
        case 4: return "Rogue";
        case 5: return stealth == 3 ? "Scout" : "Archer";
        case 6: return stealth == 1 ? "Barbarian" : stealth == 3 ? "Crusader" : "Knight";
        case 7: return "Warrior";
        default: break;
    }
    switch (magic) {
        case 4: return "Spellsword";
        case 5: return "Witchhunter";
        case 6: return combat == 2 ? "Sorcerer" : combat == 3 ? "Healer" : "Battlemage";
        case 7: return "Mage";
        default: break;
    }
    switch (stealth) {
        case 3: return magic == 3 ? "Bard" : "Warrior";
        case 5: return magic == 3 ? "Monk" : "Pilgrim";
        case 6: return magic == 1 ? "Agent" : magic == 3 ? "Assassin" : "Acrobat";
        case 7: return "Thief";
        default: return "Warrior";
    }
}

void AskResult() {
    g_quizClass = QuizClass(g_quizScores[0], g_quizScores[1], g_quizScores[2]);
    Log("chargen: the quiz points to %s (%d combat, %d magic, %d stealth)", g_quizClass.c_str(),
        g_quizScores[0], g_quizScores[1], g_quizScores[2]);
    Ask(Choice::kResult,
        GmstText("sMessageQuestionAnswer1", "Your personality and past reflect a:") + "\n\n" + g_quizClass,
        {GmstText("sMessageQuestionAnswer2", "Accept this Class"),
         GmstText("sMessageQuestionAnswer3", "Choose Another Class")});
}

// The list, as EnableClassMenu opened it before the choice; on the custom class for "create".
void OpenClassList(bool custom) {
    g_choice = Choice::kNone;
    g_openCustom = custom;
    g_asked = {kClassKind, nullptr, false};
    NoteMenuOpening(ClassMenu().Name());
}

void ChooseWay(int button) {
    switch (button >= 0 && button < static_cast<int>(g_ways.size()) ? g_ways[button] : Way::kPick) {
        case Way::kQuiz:
            g_quizStep = 0;
            std::fill(std::begin(g_quizScores), std::end(g_quizScores), 0);
            AskQuestion();
            break;
        case Way::kPick: OpenClassList(false); break;
        case Way::kCreate: OpenClassList(true); break;
        case Way::kBack:
            g_choice = Choice::kRace;
            g_raceOpened = false;
            Hooks().showRaceMenu();
            break;
    }
}

void AnswerQuestion(int button) {
    if (button < 0 || button > 2) {
        AskHowToChoose();
        return;
    }
    ++g_quizScores[g_answerSpec[button]];
    if (++g_quizStep < static_cast<int>(MenuQuiz().size())) {
        AskQuestion();
    } else {
        AskResult();
    }
}

// OpenMW sets the quiz's class on both buttons; "choose another" then asks again.
void AnswerResult(int button) {
    const ClassRow* row = FindClassRow(g_quizClass);
    if (row) ChooseClass(row->name, row->specialization, row->favored[0], row->favored[1]);
    if (!row) Log("chargen: the class list has no %s -- the list opens instead", g_quizClass.c_str());
    if (!row) {
        OpenClassList(false);
    } else if (button == 0) {
        g_choice = Choice::kNone;
    } else {
        AskHowToChoose();
    }
}

// Game thread: acts on a click, or asks again once the race menu "back" opened has closed.
void TickChoice() {
    const int clicked = g_clicked.exchange(-1);
    const Choice asked = g_choice;
    if (clicked >= 0) Log("chargen: button %d answers step %d", clicked, static_cast<int>(asked));
    if (clicked >= 0 && asked == Choice::kAsking) ChooseWay(clicked);
    if (clicked >= 0 && asked == Choice::kQuiz) AnswerQuestion(clicked);
    if (clicked >= 0 && asked == Choice::kResult) AnswerResult(clicked);
    RaisePending();
    if (clicked >= 0 || g_choice != Choice::kRace) return;
    const bool open = EngineMenuOpen(ids::kRaceSexMenu);
    g_raceOpened = g_raceOpened || open;
    if (g_raceOpened && !open) AskHowToChoose();
}

void RequestFromScript(int kind) {
    if (g_asked.kind || g_choice != Choice::kNone || !SheetEnabled() || !g_menusOn) return;
    if (!HasRows(kind)) {
        Log("chargen: the runtime's menu table lists no %s", kind == kClassKind ? "class" : "birthsign");
        return;
    }
    if (kind == kClassKind && Hooks().choiceBox) {
        AskHowToChoose();
        return;
    }
    g_asked = {kind, nullptr, false};
    NoteMenuOpening(kind == kClassKind ? ClassMenu().Name() : SignMenu().Name());
}

// A menu posted open that never came up (its movie failed to load): the
// request is declined, so a TES4 script shows its own pages instead.
void Decline() {
    Log("chargen: the %s menu did not open -- declined",
        g_asked.kind == kClassKind ? "class" : "birthsign");
    if (g_asked.table) {
        const FormRef& choice = g_asked.kind == kClassKind ? g_asked.table->classChoice
                                                            : g_asked.table->signChoice;
        if (float* slot = Slot(choice)) *slot = 0.0f;
        if (float* slot = Slot(g_asked.table->request)) *slot = 0.0f;
    }
    g_asked = {};
}

// A menu opened from the console (`showmenu`) starts as a script's would.
void Opened(int kind) {
    if (!g_asked.open) {
        g_asked = {kind, nullptr, true};
        StartMenu(kind);
    }
    PickColors(kind == kClassKind ? ClassMenu() : SignMenu());
    kind == kClassKind ? PushClass() : PushSign();
}

// The row named `name` in the open menu, then OK; false when nothing takes it.
bool PickNow(const std::string& name) {
    if (ListModalPick(name) || PickLevelUp(name) || PickAttributeScreen(name)) return true;
    if (ClassMenu().IsOpen() && RowNamed(Classes(), name) >= 0) {
        g_classes.chosen = RowNamed(Classes(), name);
        g_picks.clear();
        FinishClass();
        return true;
    }
    if (SignMenu().IsOpen() && RowNamed(Signs(), name) >= 0) {
        g_signs.chosen = RowNamed(Signs(), name);
        FinishSign();
        return true;
    }
    return false;
}

// A headless run's pick, made at UI time: the runner ticks on a thread that can
// run while the menu is drawn. False while no class, birthsign, level-up,
// attribute screen or list modal is open; a name the open menu lacks is logged
// when the pick lands.
// See: docs/commentary/morrowind_runtime.md#movies-are-touched-at-ui-time
bool PickNamed(const std::string& name) {
    if (!ListModalOpen() && !LevelUpOpen() && !AttributeScreenOpen() && !ClassMenu().IsOpen() &&
        !SignMenu().IsOpen()) {
        return false;
    }
    Log("chargen: pick '%s' queued", name.c_str());
    return PostToUiThread([name]() {
        Log("chargen: pick '%s' %s", name.c_str(), PickNow(name) ? "made" : "-- nothing in the open menu has that name");
    });
}

}  // namespace

std::string TitleCase(const std::string& name) {
    std::string out = name;
    bool start = true;
    for (char& c : out) {
        if (start) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        start = c == ' ' || c == '-';
    }
    return out;
}

bool InstallChargenMenus() {
    MenuInput classInput;
    classInput.click = OnClassClick;
    classInput.hover = OnClassHover;
    classInput.release = []() { g_classes.drag.End(); };
    classInput.key = OnClassKey;
    classInput.typed = OnClassTyped;
    classInput.wheel = [](double x, double y, double delta) {
        g_classes.Wheel(x, y, delta);
        PushClass();
    };
    classInput.opened = []() { Opened(kClassKind); };
    classInput.closed = []() {
        g_classes.drag.End();
        g_asked = {};
    };
    ClassMenu().SetInput(classInput);
    MenuInput signInput;
    signInput.click = OnSignClick;
    signInput.hover = OnSignHover;
    signInput.release = []() { g_signs.drag.End(); };
    signInput.wheel = [](double x, double y, double delta) {
        g_signs.Wheel(x, y, delta);
        PushSign();
    };
    signInput.opened = []() { Opened(kSignKind); };
    signInput.closed = []() {
        g_signs.drag.End();
        g_asked = {};
    };
    SignMenu().SetInput(signInput);
    const bool installed = ClassMenu().Install() && SignMenu().Install() && InstallAttributeScreen();
    if (installed) Hooks().showChargenMenu = RequestFromScript;
    if (installed) Hooks().menuPick = PickNamed;
    Hooks().menuOpen = [](const std::string& name) { return EngineMenuOpen(name.c_str()); };
    Hooks().boundKeyName = BoundKeyName;
    Hooks().closeMenu = [](const std::string& name) { CloseMenuNamed(name.c_str()); };
    Log("chargen: class and birthsign menus %s; %zu class(es), %zu sign(s), %zu plugin(s) asking",
        installed ? "ok" : "FAILED", MenuClasses().size(), MenuSigns().size(),
        ChargenTables().size());
    return installed;
}

bool TickChargen() {
    if (g_choice != Choice::kNone) {
        TickChoice();
        return true;
    }
    if (ChargenMenuOpen()) {
        g_waitTicks = 0;
        return true;
    }
    if (!g_asked.kind) TakeRequest();
    if (!g_asked.kind) TakeIntro();
    if (TickAttributeScreen()) return true;
    if (!g_asked.kind) return false;
    if (g_asked.open) {
        if (++g_waitTicks > kOpenTicks) Decline();
        return true;
    }
    if (!Hooks().playerInWorld || !Hooks().playerInWorld()) return true;
    if (Hooks().gamePaused && Hooks().gamePaused()) {
        CloseMenuNamed(ids::kVanillaDialogueMenu);
        return true;
    }
    if (!ConversationOpen()) OpenAsked();
    return true;
}

bool InstallChargenEvents(SKSEMessagingInterface* messaging) {
    WatchSetting(kChargenMenus, SwitchMenus);
    return AddModEventSink(messaging, &g_introSink, "chargen");
}

bool ChargenMenuOpen() {
    return ClassMenu().IsOpen() || SignMenu().IsOpen() || AttributeScreenOpen() || g_choice != Choice::kNone;
}

}  // namespace tesruntime::mw
