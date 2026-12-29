// Fallout's radio on the character sheet: which stations reach the player, which
// were found, and which one is tuned to. radio_talk.cpp plays it.
// See: docs/commentary/tes5_import_radio_falloutnv.md

#include "radio.h"

#include <algorithm>
#include <cmath>
#include <mutex>
#include <set>
#include <utility>

#include "dialogue_state.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "radio_talk.h"
#include "scope.h"
#include "script_tables.h"
#include "sheet_page.h"
#include "spellmaking_forms.h"

namespace tesruntime::mw {

namespace {

constexpr int kTickMs = 100;
// Reach is looked at once a second.
constexpr int kTicksPerLook = 10;
constexpr std::uint32_t kPlayerId = 0x14;
// The broadcast type of a station heard everywhere (SetRadioBroadcastType).
constexpr float kReachEverywhere = 1.0f;
// The stations the player found, in the dialogue state, each by `<plugin>|<reference id>`.
constexpr const char* kFoundOwner = "radio|found";
// The same for the stations heard everywhere. Saves made before 2026-12-28 hold those under kFoundOwner, found in
// whatever game the player was.
constexpr const char* kFoundEverywhereOwner = "radio|found everywhere";
// sRadioStationDiscovered, built into both Fallouts.
constexpr const char* kFoundText = " signal found.";
// sRadioSignalLost, the same.
constexpr const char* kLostText = " signal lost.";

using IsDisabledFn = bool (*)(void* vm, std::uint32_t stack, void* ref);

// One found station, as the page lists it.
struct Listed {
    int layer = 0;
    int number = 0;
    std::string name;
    bool heard = false;
};

struct Place {
    void* cell = nullptr;
    void* world = nullptr;
    float at[6] = {};
    // The sidecar of the game this is a place of, or -1.
    int layer = -1;
};

std::mutex g_lock;
std::vector<Listed> g_listed;
// The stations that reach the player, by sidecar and number.
std::set<std::pair<int, int>> g_reaching;

float* Slot(const FormRef& global) {
    return Hooks().globalSlot ? Hooks().globalSlot(global.plugin, global.formId) : nullptr;
}

bool Is(const FormRef& ref, void* form) { return form && !ref.plugin.empty() && gamecalls::Form(&ref) == form; }

std::string FoundKey(const RadioStation& station) {
    return station.ref.plugin + '|' + std::to_string(station.ref.formId & 0x00FFFFFF);
}

const char* FoundOwner(const RadioStation& station) {
    return station.everywhere ? kFoundEverywhereOwner : kFoundOwner;
}

float Apart(const float* a, const float* b) { return std::hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); }

// The signal `apart` from a station with a radius: whole, then falling to nothing over the radius's outer share
// (FalloutRadio::UpdateStations, FNV 0x00833d00).
int SignalAt(const RadioStation& station, float apart) {
    const float share = apart / station.radius;
    const float whole = 1.0f - station.staticShare;
    if (share >= 1.0f) return 0;
    if (share <= whole) return 100;
    return std::max(1, 100 - static_cast<int>((share - whole) / station.staticShare * 100.0f));
}

// The same in the station's interior `cell`: by the shortest way through the doors, whole where no way was measured.
int SignalInside(const RadioStation& station, std::size_t cell, const Place& player) {
    const auto ways = station.ways.find(cell);
    if (ways == station.ways.end()) return 100;
    float apart = station.radius;
    for (const RadioWay& way : ways->second) apart = std::min(apart, way.walked + Apart(way.at, player.at));
    return SignalAt(station, apart);
}

// How well a station comes in by its own reach or a moved one's, 0 out of it. Everywhere is everywhere in the station's
// own game, its DLCs and the plugins built on it.
int SignalOf(int layer, const RadioStation& station, bool everywhere, const Place& player) {
    if (everywhere) return player.layer >= 0 && LayersRelated(layer, player.layer) ? 100 : 0;
    if (player.world) {
        if (!Is(station.world, player.world)) return 0;
        return station.radius <= 0.0f ? 100 : SignalAt(station, Apart(station.place, player.at));
    }
    for (std::size_t i = 0; i < station.cells.size(); ++i) {
        if (Is(station.cells[i], player.cell)) return SignalInside(station, i, player);
    }
    return 0;
}

// How well a station comes in where a plugin's scripts last put it, or where it was authored.
// See: docs/commentary/tes5_import_radio_falloutnv.md#moved-stations
int Signal(int layer, const RadioStation& station, const Place& player) {
    const std::string key = FoundKey(station);
    for (const auto& [other, radio] : Radios()) {
        for (const auto& [number, moved] : radio.moved) {
            const float* reach = Slot(moved.reach);
            if (!reach || *reach < 0.0f || FoundKey(moved.station) != key) continue;
            return SignalOf(layer, moved.station, *reach == kReachEverywhere, player);
        }
    }
    return SignalOf(layer, station, station.everywhere, player);
}

bool OnAir(const RadioStation& station) {
    const float* onAir = Slot(station.onAir);
    return onAir && *onAir != 0.0f;
}

// Enabled and in reach (GetRadioStationsInRangeOfRef, FNV 0x004ff1a0).
bool Reaches(int layer, const RadioStation& station, const Place& player) {
    static const auto disabled = gamecalls::Native<IsDisabledFn>("ObjectReference.IsDisabled", ids::kRefIsDisabled);
    void* ref = gamecalls::Form(&station.ref);
    return ref && disabled && !disabled(PapyrusVm(), 0, ref) && Signal(layer, station, player) > 0;
}

// Plays a game's own `sound`: a DLC, whose sidecar names none, plays its master's.
void PlayOwn(int layer, FormRef Radio::*sound) {
    const FormRef* found = &(Radios().at(layer).*sound);
    for (const auto& [other, radio] : Radios()) {
        if (found->plugin.empty() && LayersRelated(layer, other)) found = &(radio.*sound);
    }
    if (!found->plugin.empty() && Hooks().playSoundForm) Hooks().playSoundForm(found->plugin, found->formId);
}

// Notes a station heard for the first time, telling the player unless `quiet`.
void Find(int layer, const RadioStation& station, bool quiet) {
    State().SetVar(FoundOwner(station), FoundKey(station), 1.0f);
    Log("radio: found %s", station.name.c_str());
    if (quiet) return;
    if (Hooks().notify) Hooks().notify(station.name + kFoundText);
    PlayOwn(layer, &Radio::foundSound);
}

// The station tuned to is lost out of reach and heard again within it, and the player is told of both
// (FalloutRadio::PipboyUpdate, FNV 0x008331c0).
void FollowTuned(int layer, const Radio& radio, int number, const RadioStation& station, bool reached) {
    float* tuned = Slot(radio.tuned);
    if (!tuned || std::fabs(*tuned) != static_cast<float>(number)) return;
    if ((*tuned > 0.0f) != reached) {
        Log("radio: %s is %s", station.name.c_str(), reached ? "back" : "lost");
        if (Hooks().notify) Hooks().notify(station.name + (reached ? kFoundText : kLostText));
        PlayOwn(layer, reached ? &Radio::foundSound : &Radio::lostSound);
    }
    *tuned = static_cast<float>(reached ? number : -number);
    if (float* last = Slot(radio.last)) *last = static_cast<float>(number);
}

// Tells the scripts that ask about a station whether it is the one listened to.
void TellListened() {
    std::string tuned;
    for (const auto& [layer, radio] : Radios()) {
        const float* number = Slot(radio.tuned);
        const auto station = radio.stations.find(number ? static_cast<int>(*number) : 0);
        if (station != radio.stations.end()) tuned = FoundKey(station->second);
    }
    for (const auto& [layer, radio] : Radios()) {
        for (const auto& [number, moved] : radio.moved) {
            if (float* listened = Slot(moved.listened)) *listened = FoundKey(moved.station) == tuned ? 1.0f : 0.0f;
        }
    }
}

void Look(const Place& player) {
    // FalloutRadio's first look at the stations tells nothing (FNV 0x00833d00).
    const bool first = State().VarNames(kFoundOwner).empty() && State().VarNames(kFoundEverywhereOwner).empty();
    std::vector<Listed> listed;
    g_reaching.clear();
    for (const auto& [layer, radio] : Radios()) {
        for (const auto& [number, station] : radio.stations) {
            const bool reached = Reaches(layer, station, player);
            const bool heard = reached && OnAir(station);
            if (reached) g_reaching.insert({layer, number});
            if (station.hidden) continue;
            const std::string key = FoundKey(station);
            const bool known = State().HasVar(FoundOwner(station), key);
            if (heard && !known) Find(layer, station, first || State().HasVar(kFoundOwner, key));
            FollowTuned(layer, radio, number, station, reached);
            if (heard || known) listed.push_back({layer, number, station.name, heard});
        }
    }
    TellListened();
    std::stable_sort(listed.begin(), listed.end(), [](const Listed& a, const Listed& b) { return a.name < b.name; });
    std::lock_guard<std::mutex> held(g_lock);
    g_listed.swap(listed);
}

void Tick() {
    static int ticks = 0;
    if (Radios().empty() || !Hooks().refPose) return;
    Place player;
    player.cell = gamecalls::PlayerCell();
    if (!player.cell || !Hooks().refPose(kPlayerId, player.at)) return;
    player.world = gamecalls::PlayerInInterior() ? nullptr : gamecalls::WorldSpaceOf(gamecalls::PlayerRef());
    void* const place = gamecalls::PlaceOf(gamecalls::PlayerRef());
    player.layer = place ? LayerOfFile(spellmaking::FileOf(place)) : -1;
    if (ticks++ % kTicksPerLook == 0) Look(player);
    const RadioListener listener{place, {player.at[0], player.at[1], player.at[2]}};
    TalkOnRadios(listener, [&player](int layer, int number) -> RadioSignal {
        if (!g_reaching.count({layer, number})) return {};
        const RadioStation& station = Radios().at(layer).stations.at(number);
        return {Signal(layer, station, player), OnAir(station)};
    });
}

// Tunes to a station, or turns the radio off when it is the one heard, with the click of the Pip-Boy's list; one
// game's radio plays at a time.
void Toggle(int layer, int number) {
    PlayOwn(layer, &Radio::clickSound);
    for (const auto& [at, radio] : Radios()) {
        float* tuned = Slot(radio.tuned);
        if (tuned) *tuned = at == layer && *tuned != static_cast<float>(number) ? static_cast<float>(number) : 0.0f;
    }
}

}  // namespace

void StartRadio(SKSEMessagingInterface* messaging) {
    HearRadioScripts(messaging);
    if (!StartMainThreadTick(kTickMs, Tick)) Log("radio: no task interface, no station is found");
}

namespace sheet {

bool RadioShown() { return !Radios().empty(); }

bool RadioPlays() {
    return std::any_of(Radios().begin(), Radios().end(), [](const auto& entry) {
        const float* tuned = Slot(entry.second.tuned);
        return tuned && *tuned > 0.0f;
    });
}

// The stations found, the one tuned to marked, one out of reach faint; a click tunes to one or turns it off.
void AddRadio(Lines& out) {
    std::lock_guard<std::mutex> held(g_lock);
    for (const Listed& station : g_listed) {
        const auto radio = Radios().find(station.layer);
        const float* tuned = radio == Radios().end() ? nullptr : Slot(radio->second.tuned);
        Line line{station.name};
        line.lit = tuned && std::fabs(*tuned) == static_cast<float>(station.number);
        line.faint = !station.heard;
        if (station.heard) line.click = [layer = station.layer, number = station.number] { Toggle(layer, number); };
        out.push_back(std::move(line));
    }
}

}  // namespace sheet

}  // namespace tesruntime::mw
