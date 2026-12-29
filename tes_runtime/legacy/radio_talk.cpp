#include "radio_talk.h"

#include <algorithm>
#include <chrono>
#include <cctype>
#include <cmath>
#include <cstring>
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
#include "mod_event.h"
#include "player_sound.h"
#include "scope.h"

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
// The topic a script started a station on and nobody has heard yet, each by `<plugin>|<station id>|<topic>`.
constexpr const char* kStartedOwner = "radio|started";
constexpr const char* kStartEvent = "LegacyRuntimeRadioStart";
constexpr const char* kVoiceFolder = "/TES4RadioVoice/";
// Fallout starts a line this long after the one before it, and stops a radio this far past its sound's reach.
constexpr unsigned kGapMs = 50;
constexpr float kPastReach = 1.1f;
// A recording that has no length this long after it started does not exist.
constexpr unsigned kNoSoundMs = 3000;
// How long a station with nothing to say is left before it is asked again.
constexpr unsigned kNothingMs = 1000;

// The static over a weak signal: its loop is one file played again as it ends, each time a little over the last.
struct Hiss {
    SoundHandle now, before;
    Clock::time_point began;
    bool playing = false;
    bool overlaps = false;
};
// How long two plays of the static overlap, each at half its power; and how it grows with the signal lost (FNV 0x008331c0).
constexpr unsigned kOverlapMs = 250;
constexpr float kHalfPower = 0.70710678f;
constexpr float kStaticCurve = 0.75f;

// One station's talk with itself: the line said now, the sounds it is heard from and the static over each.
struct Talk {
    void* info = nullptr;
    const RadioLine* line = nullptr;
    std::size_t response = 0;
    Clock::time_point began;
    unsigned length = 0;
    Clock::time_point heardSince;
    std::map<std::uint32_t, SoundHandle> sounds;
    std::map<std::uint32_t, Hiss> statics;
    int percent = 100;
};

// The sound of the player's own radio, beside those of the world's by reference id.
constexpr std::uint32_t kOwnRadio = 0;

std::map<std::pair<int, int>, Talk> g_talks;
// The activators used since the last look, by reference id.
std::mutex g_switchLock;
std::vector<std::uint32_t> g_activated;
// The stations scripts started since the last look, by reference id, and the topic of each in lowercase.
std::vector<std::pair<std::uint32_t, std::string>> g_started;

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
        const FormRef topic{station.hello.plugin, links[at]};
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

std::string StartKey(const RadioStation& station, const std::string& topic) { return RadioKey(station.ref) + '|' + topic; }

// Puts each station a script started on the air, to say the topic as soon as somebody listens (FNV 0x00835be0).
void TakeStarts() {
    std::vector<std::pair<std::uint32_t, std::string>> started;
    {
        std::lock_guard<std::mutex> held(g_switchLock);
        started.swap(g_started);
    }
    for (const auto& [id, topic] : started) {
        for (const auto& [layer, radio] : Radios()) {
            for (const auto& [number, station] : radio.stations) {
                void* const ref = station.starts.count(topic) ? gamecalls::Form(&station.ref) : nullptr;
                if (!ref || FormIdOf(ref) != id) continue;
                float* onAir = Hooks().globalSlot ? Hooks().globalSlot(station.onAir.plugin, station.onAir.formId) : nullptr;
                if (onAir) *onAir = 1.0f;
                for (const auto& [name, form] : station.starts) {
                    State().SetVar(kStartedOwner, StartKey(station, name), name == topic ? 1.0f : 0.0f);
                }
                Log("radio: a script starts %s on %s", station.name.c_str(), topic.c_str());
            }
        }
    }
}

// Breaks off for the topic a script started the station on, if one waits.
void SayStarted(const Radio& radio, const RadioStation& station, Talk& talk) {
    for (const auto& [name, topic] : station.starts) {
        const std::string key = StartKey(station, name);
        if (!State().HasVar(kStartedOwner, key) || State().Var(kStartedOwner, key) == 0.0f) continue;
        State().SetVar(kStartedOwner, key, 0.0f);
        Silence(talk);
        talk.info = nullptr;
        talk.line = nullptr;
        Say(radio, station, topic, talk);
        return;
    }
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
    return "sound/voice/" + station.hello.plugin + kVoiceFolder + talk.line->files + '_' + std::to_string(said.number) +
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

void EndHiss(Hiss& hiss) {
    if (hiss.overlaps) StopRecording(&hiss.before);
    if (hiss.playing) StopRecording(&hiss.now);
}

// Keeps the static `file` going at `volume`, from `place` or in the player's ears.
void KeepHiss(Hiss& hiss, const std::string& file, const SoundPlace* place, float volume) {
    const unsigned length = hiss.playing ? SoundLength(&hiss.now) : 0;
    if (hiss.overlaps && Since(hiss.began) > kOverlapMs) {
        StopRecording(&hiss.before);
        hiss.overlaps = false;
    }
    if (!hiss.playing || (length && Since(hiss.began) + kOverlapMs >= length)) {
        hiss.before = hiss.now;
        hiss.overlaps = hiss.playing;
        hiss.playing = true;
        hiss.began = Clock::now();
        PlayRadioRecording(&hiss.now, file, place, hiss.overlaps ? volume * kHalfPower : volume, 0);
    }
    const float each = hiss.overlaps ? volume * kHalfPower : volume;
    SetSoundVolume(&hiss.now, each);
    if (hiss.overlaps) SetSoundVolume(&hiss.before, each);
}

// The radio naming the static of layer `layer`'s game, or null.
const Radio* StaticOf(int layer) {
    for (const auto& [other, radio] : Radios()) {
        if (!radio.staticFile.empty() && LayersRelated(layer, other)) return &radio;
    }
    return nullptr;
}

// Lays static over the station by what its signal lacks, on the player's radio (`own`) and on each in `near`. One tuned
// to that has said all it had is static alone (FalloutRadio::PipboyUpdate).
void Static(int layer, Talk& talk, const RadioSignal& signal, bool own, bool ended,
            const std::map<std::uint32_t, SoundPlace>& near) {
    const Radio* named = StaticOf(layer);
    const float weak = std::pow(static_cast<float>(100 - signal.percent) / 100.0f, kStaticCurve);
    const float alone = ended ? std::max(weak, kOwnRadioVolume * static_cast<float>(signal.percent) / 100.0f) : weak;
    for (auto it = talk.statics.begin(); it != talk.statics.end();) {
        const bool wanted = it->first == kOwnRadio ? own && alone > 0.0f : weak > 0.0f && near.count(it->first) != 0;
        if (!wanted) EndHiss(it->second);
        it = wanted ? std::next(it) : talk.statics.erase(it);
    }
    if (!named) return;
    if (own && alone > 0.0f) KeepHiss(talk.statics[kOwnRadio], named->staticFile, nullptr, alone * named->staticVolume);
    for (const auto& [ref, place] : near) {
        if (weak > 0.0f) KeepHiss(talk.statics[ref], named->staticFile, &place, weak * named->staticVolume);
    }
}

// How loud a station of `percent` signal is: on the world radio at `place`, or on the player's own.
float Loudness(const SoundPlace* place, int percent) {
    return (place ? place->volume : kOwnRadioVolume) * static_cast<float>(percent) / 100.0f;
}

// Starts and stops the line's sounds so that the player's radio and every world radio in `near` say it together, as loud
// as the signal is strong.
void Sound(const RadioStation& station, Talk& talk, int percent, bool own, const std::map<std::uint32_t, SoundPlace>& near) {
    for (auto it = talk.sounds.begin(); it != talk.sounds.end();) {
        const bool wanted = it->first == kOwnRadio ? own : near.count(it->first) != 0;
        if (!wanted) StopRecording(&it->second);
        it = wanted ? std::next(it) : talk.sounds.erase(it);
    }
    if (percent != talk.percent) {
        for (auto& [ref, sound] : talk.sounds) {
            SetSoundVolume(&sound, Loudness(ref == kOwnRadio ? nullptr : &near.at(ref), percent));
        }
        talk.percent = percent;
    }
    if (!talk.line) return;
    const auto start = [&](std::uint32_t ref, const SoundPlace* place) {
        if (talk.sounds.count(ref)) return;
        if (talk.sounds.empty()) talk.heardSince = Clock::now();
        PlayRadioRecording(&talk.sounds[ref], RecordingPath(station, talk, place != nullptr), place, Loudness(place, percent),
                           Since(talk.began));
    };
    if (own) start(kOwnRadio, nullptr);
    for (const auto& [ref, place] : near) start(ref, &place);
}

class StartSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender || _stricmp(event->eventName, kStartEvent) != 0) return 0;
        std::string topic = event->strArg ? event->strArg : "";
        std::transform(topic.begin(), topic.end(), topic.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        std::lock_guard<std::mutex> held(g_switchLock);
        g_started.emplace_back(FormIdOf(event->sender), std::move(topic));
        return 0;
    }
};

StartSink g_startSink;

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

void TalkOnRadios(const RadioListener& player, const std::function<RadioSignal(int layer, int number)>& signalOf) {
    if (!Calls().ok) return;
    TakeSwitches();
    TakeStarts();
    for (const auto& [layer, radio] : Radios()) {
        const float* tuned = Hooks().globalSlot ? Hooks().globalSlot(radio.tuned.plugin, radio.tuned.formId) : nullptr;
        for (const auto& [number, station] : radio.stations) {
            const RadioSignal signal = signalOf(layer, number);
            const bool tunedTo = signal.percent > 0 && tuned && *tuned == static_cast<float>(number);
            const bool own = tunedTo && signal.onAir;
            const auto near = signal.percent > 0 && signal.onAir ? NearRadios(station, player) : std::map<std::uint32_t, SoundPlace>{};
            Talk& talk = g_talks[{layer, number}];
            // One taken off the air forgets its talk (FNV 0x008359e0); one nobody listens to stands still (0x00834260).
            if (!signal.onAir && signal.percent > 0) talk.info = nullptr, talk.line = nullptr;
            if (own || !near.empty()) {
                SayStarted(radio, station, talk);
                Advance(radio, station, talk);
            }
            Sound(station, talk, signal.percent, own, near);
            Static(layer, talk, signal, tunedTo, !signal.onAir && !station.endless, near);
        }
    }
}

void QuietRadios() {
    for (auto& [station, talk] : g_talks) {
        Silence(talk);
        for (auto& [ref, hiss] : talk.statics) EndHiss(hiss);
    }
    g_talks.clear();
}

void HearRadioScripts(SKSEMessagingInterface* messaging) { AddModEventSink(messaging, &g_startSink, "radio"); }

void NoteActivated(void* ref) {
    if (Radios().empty()) return;
    std::lock_guard<std::mutex> held(g_switchLock);
    g_activated.push_back(FormIdOf(ref));
}

}  // namespace tesruntime::mw
