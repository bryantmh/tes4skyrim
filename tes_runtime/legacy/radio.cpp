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
#include "script_tables.h"
#include "sheet_page.h"

namespace tesruntime::mw {

namespace {

constexpr int kTickMs = 100;
// Reach is looked at once a second.
constexpr int kTicksPerLook = 10;
constexpr std::uint32_t kPlayerId = 0x14;
// The stations the player found, in the dialogue state, each by `<plugin>|<reference id>`.
constexpr const char* kFoundOwner = "radio|found";
// sRadioStationDiscovered, built into both Fallouts.
constexpr const char* kFoundText = " signal found.";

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

bool InReach(const RadioStation& station, const Place& player) {
    if (station.everywhere) return true;
    for (const FormRef& cell : station.cells) {
        if (Is(cell, player.cell)) return true;
    }
    if (!Is(station.world, player.world)) return false;
    if (station.radius <= 0.0f) return true;
    const float x = player.at[0] - station.place[0];
    const float y = player.at[1] - station.place[1];
    const float z = player.at[2] - station.place[2];
    return std::sqrt(x * x + y * y + z * z) < station.radius;
}

// Broadcasting, enabled and in reach (GetRadioStationsInRangeOfRef, FNV 0x004ff1a0).
bool Heard(const RadioStation& station, const Place& player) {
    static const auto disabled = gamecalls::Native<IsDisabledFn>("ObjectReference.IsDisabled", ids::kRefIsDisabled);
    const float* onAir = Slot(station.onAir);
    void* ref = gamecalls::Form(&station.ref);
    return onAir && *onAir != 0.0f && ref && disabled && !disabled(PapyrusVm(), 0, ref) && InReach(station, player);
}

// Notes a station heard for the first time, telling the player unless `quiet`.
void Find(const Radio& radio, const RadioStation& station, bool quiet) {
    State().SetVar(kFoundOwner, FoundKey(station), 1.0f);
    Log("radio: found %s", station.name.c_str());
    if (quiet) return;
    if (Hooks().notify) Hooks().notify(station.name + kFoundText);
    if (!radio.foundSound.plugin.empty() && Hooks().playSoundForm) {
        Hooks().playSoundForm(radio.foundSound.plugin, radio.foundSound.formId);
    }
}

// The station tuned to is silent out of reach and heard again within it.
void FollowTuned(const Radio& radio, int number, bool heard) {
    float* tuned = Slot(radio.tuned);
    if (!tuned || std::fabs(*tuned) != static_cast<float>(number)) return;
    *tuned = static_cast<float>(heard ? number : -number);
    if (float* last = Slot(radio.last)) *last = static_cast<float>(number);
}

void Look(const Place& player) {
    // FalloutRadio's first look at the stations tells nothing (FNV 0x00833d00).
    const bool first = State().VarNames(kFoundOwner).empty();
    std::vector<Listed> listed;
    g_reaching.clear();
    for (const auto& [layer, radio] : Radios()) {
        for (const auto& [number, station] : radio.stations) {
            const bool heard = Heard(station, player);
            if (heard) g_reaching.insert({layer, number});
            if (station.hidden) continue;
            const bool known = State().HasVar(kFoundOwner, FoundKey(station));
            if (heard && !known) Find(radio, station, first);
            FollowTuned(radio, number, heard);
            if (heard || known) listed.push_back({layer, number, station.name, heard});
        }
    }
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
    if (ticks++ % kTicksPerLook == 0) Look(player);
    const RadioListener listener{gamecalls::PlaceOf(gamecalls::PlayerRef()), {player.at[0], player.at[1], player.at[2]}};
    TalkOnRadios(listener, [](int layer, int number) { return g_reaching.count({layer, number}) != 0; });
}

// Tunes to a station, or turns the radio off when it is the one heard; one game's radio plays at a time.
void Toggle(int layer, int number) {
    for (const auto& [at, radio] : Radios()) {
        float* tuned = Slot(radio.tuned);
        if (tuned) *tuned = at == layer && *tuned != static_cast<float>(number) ? static_cast<float>(number) : 0.0f;
    }
}

}  // namespace

void StartRadio() {
    if (!StartMainThreadTick(kTickMs, Tick)) Log("radio: no task interface, no station is found");
}

namespace sheet {

bool RadioShown() { return !Radios().empty(); }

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
