#include "radio_talk.h"

#include <chrono>
#include <cmath>
#include <map>
#include <mutex>
#include <random>
#include <utility>

#include "addresses.h"
#include "dialogue_state.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "player_sound.h"

namespace tesruntime::mw {

namespace {

using Clock = std::chrono::steady_clock;

// TESTopic's line picker, by quest, conditions, Random and Say Once; and the call a line's scripts run from.
using PickLineFn = void* (*)(void* topic, bool* unsettled, void* speaker, void* target, bool random, void* player,
                             void* said);
using LineEventFn = void (*)(void* info, int end, const std::uint32_t* speaker, bool atOnce);
using HandleFn = void* (*)(std::uint32_t* out, void* ref);

// Which world radios the player switched, in the dialogue state, each by `<plugin>|<reference id>`.
constexpr const char* kSwitchedOwner = "radio|switched";
constexpr const char* kVoiceFolder = "/TES4RadioVoice/";
// Fallout starts a line this long after the one before it, and stops a radio this far past its sound's reach.
constexpr unsigned kGapMs = 50;
constexpr float kPastReach = 1.1f;
// A recording that has no length this long after it started does not exist.
constexpr unsigned kNoSoundMs = 3000;
// How long a station with nothing to say is left before it is asked again.
constexpr unsigned kNothingMs = 1000;

// One station's talk with itself: the line said now and the sounds it is heard from.
struct Talk {
    void* info = nullptr;
    const RadioLine* line = nullptr;
    std::size_t response = 0;
    Clock::time_point began;
    unsigned length = 0;
    Clock::time_point heardSince;
    std::map<std::uint32_t, SoundHandle> sounds;
};

// The sound of the player's own radio, beside those of the world's by reference id.
constexpr std::uint32_t kOwnRadio = 0;

std::map<std::pair<int, int>, Talk> g_talks;
// The activators used since the last look, by reference id.
std::mutex g_switchLock;
std::vector<std::uint32_t> g_activated;

struct Engine {
    PickLineFn pick = nullptr;
    LineEventFn event = nullptr;
    HandleFn handle = nullptr;
    bool ok = false;
};

const Engine& Calls() {
    static const Engine engine = [] {
        Engine out;
        out.pick = gamecalls::Native<PickLineFn>("TESTopic line picker", ids::kPickTopicLine);
        out.event = gamecalls::Native<LineEventFn>("TESTopicInfo event", ids::kTopicInfoEvent);
        out.handle = gamecalls::Native<HandleFn>("BSPointerHandle", ids::kHandleOfRef);
        out.ok = out.pick && out.event && out.handle && BindPlacedSound();
        if (!out.ok) Log("radio: an engine call is missing, the radio is off");
        return out;
    }();
    return engine;
}

unsigned Since(Clock::time_point from) {
    return static_cast<unsigned>(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - from).count());
}

std::string RadioKey(const FormRef& ref) { return ref.plugin + '|' + std::to_string(ref.formId & 0x00FFFFFF); }

// The runtime id of a world radio on `station`, 0 when its plugin is not loaded. Most share the station's plugin, whose
// place in the load order is read off the station: a reference in an unloaded cell is no form yet.
std::uint32_t RadioId(const RadioStation& station, const WorldRadio& radio) {
    void* form = gamecalls::Form(radio.ref.plugin == station.ref.plugin ? &station.ref : &radio.ref);
    if (!form) return 0;
    return (FormIdOf(form) & 0xFF000000) | (radio.ref.formId & 0x00FFFFFF);
}

// A station's world radios by runtime id.
const std::map<std::uint32_t, const WorldRadio*>& RadiosOf(const RadioStation& station) {
    static std::map<const RadioStation*, std::map<std::uint32_t, const WorldRadio*>> known;
    auto& out = known[&station];
    if (out.empty()) {
        for (const WorldRadio& radio : station.radios) {
            if (const std::uint32_t id = RadioId(station, radio)) out.emplace(id, &radio);
        }
    }
    return out;
}

bool SwitchedOn(const WorldRadio& radio) {
    const std::string key = RadioKey(radio.ref);
    return State().HasVar(kSwitchedOwner, key) ? State().Var(kSwitchedOwner, key) != 0.0f : radio.startsOn;
}

void Silence(Talk& talk) {
    for (auto& [ref, sound] : talk.sounds) StopRecording(&sound);
    talk.sounds.clear();
}

void Announce(const Talk& talk, const RadioStation& station, bool end) {
    void* speaker = gamecalls::Form(&station.ref);
    std::uint32_t handle = 0;
    if (!talk.info || !speaker) return;
    Calls().handle(&handle, speaker);
    Calls().event(talk.info, end ? 1 : 0, &handle, false);
}

// Says a line of `topic`, when one passes.
bool Say(const Radio& radio, const RadioStation& station, const FormRef& topic, Talk& talk) {
    void* form = gamecalls::Form(&topic);
    void* speaker = gamecalls::Form(&station.ref);
    bool unsettled = false;
    void* info = form && speaker
                     ? Calls().pick(form, &unsettled, speaker, gamecalls::PlayerRef(), true, nullptr, nullptr)
                     : nullptr;
    const auto line = info ? radio.lines.find(FormIdOf(info) & 0x00FFFFFF) : radio.lines.end();
    if (line == radio.lines.end()) return false;
    talk.info = info;
    talk.line = &line->second;
    talk.response = 0;
    talk.length = 0;
    talk.began = Clock::now();
    Announce(talk, station, false);
    Log("radio: %s says %06X", station.name.c_str(), line->first);
    return true;
}

// One of the topics the last line links to, at random among those with a line that passes; with none, a station on
// continuous broadcast starts over and any other goes off the air (FNV 0x00834260).
void SayNext(const Radio& radio, const RadioStation& station, Talk& talk) {
    static std::mt19937 random(std::random_device{}());
    std::vector<std::uint32_t> links = talk.line ? talk.line->next : std::vector<std::uint32_t>{};
    const bool spoke = talk.line != nullptr;
    Announce(talk, station, true);
    talk.info = nullptr;
    talk.line = nullptr;
    talk.began = Clock::now();
    while (!links.empty()) {
        const std::size_t at = std::uniform_int_distribution<std::size_t>(0, links.size() - 1)(random);
        const FormRef topic{station.ref.plugin, links[at]};
        links.erase(links.begin() + static_cast<std::ptrdiff_t>(at));
        if (Say(radio, station, topic, talk)) return;
    }
    if (spoke && !station.endless) {
        float* onAir = Hooks().globalSlot ? Hooks().globalSlot(station.onAir.plugin, station.onAir.formId) : nullptr;
        if (onAir) *onAir = 0.0f;
        return;
    }
    Say(radio, station, station.hello, talk);
}

// Goes on to the next recording or line once this one is over.
void Advance(const Radio& radio, const RadioStation& station, Talk& talk) {
    if (!talk.line) {
        if (talk.began == Clock::time_point{} || Since(talk.began) > kNothingMs) SayNext(radio, station, talk);
        return;
    }
    for (const auto& [ref, sound] : talk.sounds) {
        if (!talk.length) talk.length = SoundLength(&sound);
    }
    if (!talk.length && !talk.sounds.empty() && Since(talk.heardSince) > kNoSoundMs) {
        Log("radio: no recording %s", talk.line->files.c_str());
        talk.length = 1;
    }
    if (!talk.length || Since(talk.began) < talk.length + kGapMs) return;
    Silence(talk);
    if (talk.response + 1 >= talk.line->responses.size()) {
        SayNext(radio, station, talk);
        return;
    }
    ++talk.response;
    talk.length = 0;
    talk.began = Clock::now();
}

std::string RecordingPath(const RadioStation& station, const Talk& talk, bool inWorld) {
    const RadioRecording& said = talk.line->responses[talk.response];
    return "sound/voice/" + station.ref.plugin + kVoiceFolder + talk.line->files + '_' + std::to_string(said.number) +
           (inWorld && said.song ? "_mono.xwm" : ".xwm");
}

// The world radios on `station` near enough to be heard, by reference id: where each stands.
std::map<std::uint32_t, SoundPlace> NearRadios(const RadioStation& station, const RadioListener& player) {
    std::map<std::uint32_t, SoundPlace> out;
    void* model = station.radios.empty() ? nullptr : gamecalls::Form(&station.speakerModel);
    if (!model) return out;
    for (const auto& [id, radio] : RadiosOf(station)) {
        void* ref = gamecalls::RefByRuntimeId(id);
        float at[6] = {};
        if (!ref || !gamecalls::Has3D(ref) || !SwitchedOn(*radio) || gamecalls::PlaceOf(ref) != player.place ||
            !Hooks().refPose(id, at)) {
            continue;
        }
        const float apart = std::hypot(at[0] - player.at[0], at[1] - player.at[1], at[2] - player.at[2]);
        if (apart < station.speakerReach * kPastReach) out[id] = {model, {at[0], at[1], at[2]}, station.speakerVolume};
    }
    return out;
}

// Starts and stops the line's sounds so that the player's radio and every world radio in `near` say it together.
void Sound(const RadioStation& station, Talk& talk, bool own, const std::map<std::uint32_t, SoundPlace>& near) {
    for (auto it = talk.sounds.begin(); it != talk.sounds.end();) {
        const bool wanted = it->first == kOwnRadio ? own : near.count(it->first) != 0;
        if (!wanted) StopRecording(&it->second);
        it = wanted ? std::next(it) : talk.sounds.erase(it);
    }
    if (!talk.line) return;
    const auto start = [&](std::uint32_t ref, const SoundPlace* place) {
        if (talk.sounds.count(ref)) return;
        if (talk.sounds.empty()) talk.heardSince = Clock::now();
        PlayRadioRecording(&talk.sounds[ref], RecordingPath(station, talk, place != nullptr), place, Since(talk.began));
    };
    if (own) start(kOwnRadio, nullptr);
    for (const auto& [ref, place] : near) start(ref, &place);
}

// Each use of a world radio switches it on or off.
void TakeSwitches() {
    std::vector<std::uint32_t> activated;
    {
        std::lock_guard<std::mutex> held(g_switchLock);
        activated.swap(g_activated);
    }
    for (const std::uint32_t id : activated) {
        for (const auto& [layer, radio] : Radios()) {
            for (const auto& [number, station] : radio.stations) {
                const auto placed = RadiosOf(station).find(id);
                if (placed == RadiosOf(station).end()) continue;
                const bool on = !SwitchedOn(*placed->second);
                State().SetVar(kSwitchedOwner, RadioKey(placed->second->ref), on ? 1.0f : 0.0f);
                Log("radio: %08X on %s is switched %s", id, station.name.c_str(), on ? "on" : "off");
                break;
            }
        }
    }
}

}  // namespace

void TalkOnRadios(const RadioListener& player, const std::function<bool(int layer, int number)>& reaches) {
    if (!Calls().ok) return;
    TakeSwitches();
    for (const auto& [layer, radio] : Radios()) {
        const float* tuned = Hooks().globalSlot ? Hooks().globalSlot(radio.tuned.plugin, radio.tuned.formId) : nullptr;
        for (const auto& [number, station] : radio.stations) {
            const bool reached = reaches(layer, number);
            const bool own = reached && tuned && *tuned == static_cast<float>(number);
            const auto near = reached ? NearRadios(station, player) : std::map<std::uint32_t, SoundPlace>{};
            Talk& talk = g_talks[{layer, number}];
            // A station nobody listens to stands still (FNV 0x00834260).
            if (own || !near.empty()) Advance(radio, station, talk);
            Sound(station, talk, own, near);
        }
    }
}

void QuietRadios() {
    for (auto& [station, talk] : g_talks) Silence(talk);
    g_talks.clear();
}

void NoteActivated(void* ref) {
    if (Radios().empty()) return;
    std::lock_guard<std::mutex> held(g_switchLock);
    g_activated.push_back(FormIdOf(ref));
}

}  // namespace tesruntime::mw
