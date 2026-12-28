#include "journal_stats.h"

#include <algorithm>
#include <cctype>
#include <string>
#include <vector>

#include "actor_stats.h"
#include "custom_menu.h"
#include "custom_skills.h"
#include "leveling.h"
#include "log.h"
#include "main_thread.h"
#include "main_tick.h"
#include "menu.h"
#include "script_tables.h"
#include "stat_rows.h"
#include "stat_tip.h"

namespace tesruntime::mw {

namespace {

using ::tesruntime::MovieCreate;
using ::tesruntime::MovieGetNumber;
using ::tesruntime::MovieInvokeMethod;
using ::tesruntime::MovieObject;

constexpr const char* kJournalMenu = "Journal Menu";
constexpr int kTickMs = 50;
// How long a title may stay untranslated before the rows go in regardless.
constexpr int kTranslateTicks = 10;

// quest_journal.swf's StatsPage (SkyUI's source, the vanilla movie and Enderal's agree):
// its category list holds one {text, stats, savedHighlight} per category, and `stats` one
// {text, value} per row. The game fills them when the page is first shown.
const std::string kPage = "_root.QuestJournalFader.Menu_mc.StatsFader.Page_mc";
const std::string kCategories = kPage + ".CategoryList.entryList";
const std::string kOurs = kPage + ".TESRT_Statistics";
constexpr const char* kCrime = "$CRIME";
// The list's drawn slots, Entry0 on: it centers the selected one, so the first slots can be empty.
const std::string kSlot = kPage + ".CategoryList.Entry";
constexpr int kMaxSlots = 32;

// How many entries the movie's array at `path` holds; -1 where there is no array.
int Length(void* view, const std::string& path) {
    double length = 0;
    return MovieGetNumber(view, (path + ".length").c_str(), &length) ? static_cast<int>(length) : -1;
}

void AddRow(void* view, const std::string& category, const StatisticRow& row) {
    const std::string stats = category + ".stats";
    const std::string at = stats + '.' + std::to_string(Length(view, stats));
    MovieCreate(view, at.c_str(), MovieObject::kObject);
    MovieSetText(view, (at + ".text").c_str(), row.name.c_str());
    MovieSetText(view, (at + ".value").c_str(), row.value.c_str());
}

// The first category title the list draws, translated; "" while there is none.
std::string DrawnTitle(void* view) {
    for (int i = 0; i < kMaxSlots; ++i) {
        const std::string slot = kSlot + std::to_string(i);
        double index = 0;
        std::string drawn;
        if (!MovieGetNumber(view, (slot + ".itemIndex").c_str(), &index)) continue;
        if (!MovieGetText(view, (slot + ".textField.text").c_str(), &drawn) || drawn.empty()) continue;
        return drawn[0] == '$' ? "" : drawn;
    }
    return "";
}

// `title` in capitals where the movie draws its own that way.
std::string Styled(void* view, std::string title) {
    const std::string drawn = DrawnTitle(view);
    const auto lower = [](unsigned char c) { return std::islower(c) != 0; };
    if (drawn.empty() || std::any_of(drawn.begin(), drawn.end(), lower)) return title;
    std::transform(title.begin(), title.end(), title.begin(),
                   [](unsigned char c) { return static_cast<char>(c < 0x80 ? std::toupper(c) : c); });
    return title;
}

void AddCategory(void* view, const std::string& name, const std::vector<StatisticRow>& rows) {
    if (rows.empty()) return;
    const std::string title = Styled(view, name);
    const std::string at = kCategories + '.' + std::to_string(Length(view, kCategories));
    MovieCreate(view, at.c_str(), MovieObject::kObject);
    MovieSetText(view, (at + ".text").c_str(), title.c_str());
    MovieCreate(view, (at + ".stats").c_str(), MovieObject::kArray);
    MovieSetNumber(view, (at + ".savedHighlight").c_str(), 0);
    for (const StatisticRow& row : rows) AddRow(view, at, row);
}

// The movie's own Crime category, where Skyrim lists each hold's bounty; "" without one.
std::string CrimeCategory(void* view) {
    for (int i = 0; i < Length(view, kCategories); ++i) {
        const std::string at = kCategories + '.' + std::to_string(i);
        std::string text;
        if (MovieGetText(view, (at + ".text").c_str(), &text) && text == kCrime) return at;
    }
    return "";
}

// What the stats window shows of the player and Skyrim's page does not.
std::vector<StatisticRow> CharacterRows() {
    std::vector<StatisticRow> rows = IdentityRows();
    if (SheetEnabled() && SkillCount() > 0) {
        for (int i = 0; i < kAttributeCount; ++i) {
            rows.push_back({AttributeName(i), std::to_string(static_cast<int>(ActorAttribute("player", i)))});
        }
    }
    for (int i = 0; i < kCustomSkillCount; ++i) {
        const auto skill = static_cast<CustomSkill>(i);
        if (!CustomSkillActive(skill)) continue;
        rows.push_back({CustomSkillName(skill), std::to_string(static_cast<int>(CustomSkillValue(skill)))});
    }
    for (const StatisticRow& karma : KarmaRows()) rows.push_back(karma);
    return rows;
}

std::vector<StatisticRow> FactionRows() {
    std::vector<StatisticRow> rows;
    for (const FactionStanding& faction : PlayerFactions()) rows.push_back({faction.name, faction.rankName});
    return rows;
}

void AddGames(void* view) {
    const std::string crime = CrimeCategory(view);
    for (const StatisticGame& game : StatisticGames()) {
        std::vector<StatisticRow> own;
        for (const StatisticRow& row : game.rows) {
            if (row.realm.empty() || crime.empty()) {
                own.push_back(row);
            } else {
                AddRow(view, crime, {row.realm + ' ' + GmstText("sBounty", "Bounty"), row.value});
            }
        }
        AddCategory(view, game.title, own);
    }
}

// Whether the list has yet to draw a title, or still draws the "$KEY" the movie is about to translate.
bool AwaitingTranslation(void* view) {
    static int waited = 0;
    waited = !DrawnTitle(view).empty() || waited >= kTranslateTicks ? 0 : waited + 1;
    return waited > 0;
}

// Adds the rows once the open pause menu has filled its own. At UI time: it writes the movie.
void Tick() {
    if (!EngineMenuOpen(kJournalMenu)) return;
    void* view = nullptr;
    double done = 0;
    if (!EngineMenuObject(kJournalMenu, &view) || !view) return;
    if (MovieGetNumber(view, kOurs.c_str(), &done) || Length(view, kCategories + ".0.stats") <= 0) return;
    if (AwaitingTranslation(view)) return;
    MovieSetNumber(view, kOurs.c_str(), 1);
    const int before = Length(view, kCategories);
    AddCategory(view, "Character", CharacterRows());
    AddCategory(view, GmstText("sFaction", "Faction"), FactionRows());
    AddGames(view);
    MovieInvokeMethod(view, (kPage + ".CategoryList").c_str(), "InvalidateData", nullptr, 0);
    MovieInvokeMethod(view, kPage.c_str(), "onCategoryHighlight", nullptr, 0);
    Log("journal statistics: %d categories, %d of ours", Length(view, kCategories), Length(view, kCategories) - before);
}

}  // namespace

void InstallJournalStats() {
    const bool on = EngineMenusQueryable() && CanPostToMainThread() && StartTick(PostToUiThread, kTickMs, Tick);
    Log("journal statistics: %s", on ? "watching" : "NOT watching");
}

}  // namespace tesruntime::mw
