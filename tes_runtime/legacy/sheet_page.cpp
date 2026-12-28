#include "sheet_page.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <map>
#include <set>

#include "condition.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "main_thread.h"
#include "radiation.h"
#include "stat_rows.h"
#include "stat_tip.h"

namespace tesruntime::mw::sheet {

namespace {

// The needle's last rads (HUDMainMenu::UpdateRadMeter).
constexpr float kMaxRads = 1000.0f;

constexpr const char* kKindNames[] = {"", "Reputation", "Factions", "Bounty"};

using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool prevent, bool silent);

// The headings the player closed, by page and name.
std::set<std::string> g_closed;

std::string Whole(float value) { return std::to_string(static_cast<int>(std::lround(value))); }

// ---------------------------------------------------- each game's own statistics ----

Kind KindOf(const StatisticRow& row) {
    if (!row.realm.empty()) return Kind::kBounty;
    return row.standing ? Kind::kReputation : Kind::kNone;
}

// A game's rows of one topic: what others think of the player, or what the game counted.
void AddStatistics(Lines& out, bool standing) {
    for (const StatisticGame& game : StatisticGames()) {
        for (const StatisticRow& row : game.rows) {
            const Kind kind = KindOf(row);
            if ((kind != Kind::kNone) != standing || row.name.empty() || row.heading) continue;
            out.push_back({kind == Kind::kBounty ? row.realm : row.name, row.value, game.title, kind});
        }
    }
}

void AddStanding(Lines& out) {
    for (const StatisticRow& karma : KarmaRows()) out.push_back({karma.name, karma.value, "", Kind::kReputation});
    AddStatistics(out, true);
    for (const FactionStanding& faction : PlayerFactions()) {
        Line line{faction.name, faction.rankName, faction.game, Kind::kFactions};
        line.tip = FactionTip(faction.def, faction.rank);
        out.push_back(std::move(line));
    }
}

void AddRecords(Lines& out) { AddStatistics(out, false); }

bool Always() { return true; }

struct Source {
    Topic topic;
    bool (*shown)();
    void (*add)(Lines& out);
};
constexpr Source kSources[] = {
    {Topic::kCondition, LimbsShown, AddLimbs},
    {Topic::kCondition, RadiationShown, AddRadiation},
    {Topic::kStanding, Always, AddStanding},
    {Topic::kStanding, ReputationsShown, AddReputations},
    {Topic::kRecords, Always, AddRecords},
    {Topic::kRadio, RadioShown, AddRadio},
};

Lines Gathered(Topic topic) {
    Lines out;
    for (const Source& source : kSources) {
        if (source.topic == topic && source.shown()) source.add(out);
    }
    return out;
}

// --------------------------------------------------------------- the headings ----

// `lines` under a heading that opens and closes on a click.
void AddGroup(Lines& page, const std::string& key, const std::string& name, const Lines& lines) {
    if (lines.empty()) return;
    const bool closed = g_closed.count(key) != 0;
    Line heading{name, closed ? "+" : "-"};
    heading.heading = true;
    heading.click = [key, closed] { closed ? static_cast<void>(g_closed.erase(key)) : static_cast<void>(g_closed.insert(key)); };
    page.push_back(std::move(heading));
    if (!closed) page.insert(page.end(), lines.begin(), lines.end());
}

// Each kind under its heading; two games' lines of one name say whose they are.
Lines ByKind(const Lines& all) {
    Lines page;
    for (const Kind kind : {Kind::kReputation, Kind::kFactions, Kind::kBounty}) {
        Lines group;
        std::map<std::string, int> named;
        for (const Line& line : all) {
            if (line.kind != kind) continue;
            group.push_back(line);
            ++named[line.name];
        }
        for (Line& line : group) {
            if (named[line.name] > 1 && !line.game.empty()) line.name += " (" + line.game + ")";
        }
        const std::string name = kKindNames[static_cast<int>(kind)];
        AddGroup(page, "standing " + name, name, group);
    }
    return page;
}

// Each game under its heading, when more than one has lines.
Lines ByGame(const Lines& all) {
    std::vector<std::string> games;
    for (const Line& line : all) {
        if (std::find(games.begin(), games.end(), line.game) == games.end()) games.push_back(line.game);
    }
    if (games.size() < 2) return all;
    Lines page;
    for (const std::string& game : games) {
        Lines group;
        std::copy_if(all.begin(), all.end(), std::back_inserter(group), [&](const Line& line) { return line.game == game; });
        AddGroup(page, "records " + game, game, group);
    }
    return page;
}

}  // namespace

Lines PageOf(Topic topic) {
    const Lines lines = Gathered(topic);
    if (topic == Topic::kStanding) return ByKind(lines);
    return topic == Topic::kRecords ? ByGame(lines) : lines;
}

bool TopicShown(Topic topic) {
    if (topic == Topic::kStanding || topic == Topic::kRecords) return !Gathered(topic).empty();
    return std::any_of(std::begin(kSources), std::end(kSources),
                       [topic](const Source& source) { return source.topic == topic && source.shown(); });
}

CarriedItem Carried(void* form) {
    void* player = gamecalls::PlayerRef();
    condition::Carried item;
    item.form = form;
    return {condition::ItemName(item), player ? condition::CountOf(player, form) : 0};
}

void UseItem(void* form) {
    PostToMainThread([form] {
        static const auto equip = gamecalls::Native<EquipFn>("Actor.EquipItem", ids::kActorEquipItem);
        void* player = gamecalls::PlayerRef();
        if (player && equip) equip(PapyrusVm(), 0, player, form, false, true);
    });
}

// --------------------------------------------------------------- the radiation ----

bool RadiationShown() { return CurrentRadiation().on; }

void AddRadiation(Lines& out) {
    const RadiationView now = CurrentRadiation();
    Line heading{"Radiation", now.sickness};
    heading.heading = true;
    out.push_back(std::move(heading));
    Line rads{"Rads", Whole(now.rads)};
    rads.meter = std::clamp(now.rads / kMaxRads, 0.0f, 1.0f);
    out.push_back(std::move(rads));
    out.push_back({"Radiation Resistance", Whole(now.resistance) + "%"});
    if (now.exposure > 0.0f) out.push_back({"Exposure", "+" + Whole(now.exposure) + " a second"});
    if (now.healthCut > 0.0f) out.push_back({"Health", "-" + Whole(now.healthCut)});
    for (void* form : gamecalls::RadiationMedicines()) {
        const CarriedItem held = Carried(form);
        if (held.count <= 0) continue;
        Line medicine{held.name, std::to_string(held.count)};
        medicine.click = [form] { UseItem(form); };
        out.push_back(std::move(medicine));
    }
}

}  // namespace tesruntime::mw::sheet
