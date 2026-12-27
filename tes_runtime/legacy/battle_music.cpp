// Whose battle music a fight plays. The engine takes it from one default
// object, so the last game loaded would replace every other's and Skyrim's
// own. This rewrites the track list of each battle music type, Skyrim's
// included, so any of them plays the same: every game's tracks in turn, or,
// with the setting on, only those of the game whose land the player is in.
// See: docs/commentary/tes_runtime_battle_music.md

#include <windows.h>

#include <atomic>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "json.h"
#include "log.h"
#include "part.h"
#include "settings.h"
#include "spellmaking_forms.h"

namespace tesruntime {

namespace {

// Skyrim's MUSCombat.
constexpr std::uint32_t kSkyrimCombat = 0x0003418E;

// The BSIMusicType inside a music type, and in it: the flags, the current
// track's number, the shuffled order's count, the track list (a BSTArray) and
// the status. The same on every build.
constexpr std::size_t kMusic = 0x20;
constexpr std::size_t kFlags = 0x08;
constexpr std::size_t kTrack = 0x14;
constexpr std::size_t kOrderCount = 0x28;
constexpr std::size_t kTracks = 0x30;
constexpr std::size_t kStatus = 0x48;
// Its fight is over, and the music manager has yet to let go of it.
constexpr std::uint32_t kEnding = 0x10;
constexpr std::uint32_t kNotStarted = 0;
constexpr std::uint32_t kFinished = 4;
// BSIMusicType's reset: with no order left it makes and shuffles a new one.
constexpr std::size_t kVtReset = 6;

constexpr int kTickMs = 500;

struct TrackList {
    void** data;
    std::uint32_t capacity;
    std::uint32_t pad;
    std::uint32_t count;
};

using Tracks = std::vector<void*>;

// One battle music type, the tracks it was loaded with, and the list it has now.
struct Battle {
    std::uint8_t* music;
    Tracks own;
    const Tracks* playing = nullptr;
};

std::vector<std::unique_ptr<Battle>> g_battles;
std::unordered_map<std::string, const Battle*> g_byPlugin;
Tracks g_every;
std::atomic<bool> g_byLand{false};
bool g_engine = false;

std::string Lower(std::string text) {
    CharLowerBuffA(text.data(), static_cast<DWORD>(text.size()));
    return text;
}

// The battle music of `form`, read once however many plugins name it.
const Battle* AddBattle(void* form) {
    std::uint8_t* music = static_cast<std::uint8_t*>(form) + kMusic;
    for (const auto& known : g_battles) {
        if (known->music == music) return known.get();
    }
    const TrackList& list = At<TrackList>(music, kTracks);
    auto battle = std::make_unique<Battle>();
    battle->music = music;
    battle->own.assign(list.data, list.data + list.count);
    g_every.insert(g_every.end(), battle->own.begin(), battle->own.end());
    g_battles.push_back(std::move(battle));
    return g_battles.back().get();
}

void ReadSidecar(const std::string& name, const Json& doc) {
    const std::string& plugin = doc["plugin"].asString();
    if (!PluginLoaded(plugin)) return;
    void* form = FormFromRef(doc["battle"].asString());
    if (!form) {
        Log("battle music: %s names no loaded music type", name.c_str());
        return;
    }
    g_byPlugin[Lower(plugin)] = AddBattle(form);
}

// The tracks a fight here plays.
const Tracks& Wanted() {
    if (!g_byLand) return g_every;
    void* player = mw::gamecalls::PlayerCell() ? mw::gamecalls::PlayerRef() : nullptr;
    void* place = player ? mw::gamecalls::PlaceOf(player) : nullptr;
    const auto land = g_byPlugin.find(place ? Lower(spellmaking::FileOf(place)) : std::string());
    return land == g_byPlugin.end() ? g_battles.front()->own : land->second->own;
}

// Gives `battle` the list `tracks`, unless the music manager still has it in use: then the next tick tries again.
void Give(Battle& battle, const Tracks& tracks) {
    const std::uint32_t status = At<std::uint32_t>(battle.music, kStatus);
    if (battle.playing == &tracks || (status != kNotStarted && status != kFinished)) return;
    if (At<std::uint32_t>(battle.music, kFlags) & kEnding) return;
    battle.playing = &tracks;
    TrackList& list = At<TrackList>(battle.music, kTracks);
    list.data = const_cast<void**>(tracks.data());
    list.capacity = list.count = static_cast<std::uint32_t>(tracks.size());
    At<std::uint32_t>(battle.music, kTrack) = 0;
    At<std::uint32_t>(battle.music, kOrderCount) = 0;
    VCall<void (*)(void*)>(battle.music, kVtReset)(battle.music);
}

void Tick() {
    const Tracks& tracks = Wanted();
    for (const auto& battle : g_battles) Give(*battle, tracks);
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (!g_engine || msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    void* skyrim = g_api.lookupForm(kSkyrimCombat);
    if (!skyrim) return;
    AddBattle(skyrim);
    ForEachSidecar("battlemusic.json", ReadSidecar);
    if (g_battles.size() < 2) return;
    WatchSetting(kBattleMusicByLand, [](int on) {
        g_byLand = on != 0;
        Log("battle music: %s", on ? "each game's in its own lands" : "every game's in turn");
    });
    Log("battle music: %zu tracks of %zu games%s", g_every.size(), g_battles.size(),
        StartMainThreadTick(kTickMs, Tick) ? "" : "; no task interface, only the last game's plays");
}

}  // namespace

const Part& BattleMusicPart() {
    static const Part part = [] {
        Part p;
        p.name = "Battle music";
        p.load = [](const PartStart& start) { g_engine = start.engine; };
        p.message = OnMessage;
        return p;
    }();
    return part;
}

}  // namespace tesruntime
