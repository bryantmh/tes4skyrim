// See test_voices.h.

#include "test_voices.h"

#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "log.h"
#include "ref_handle.h"

namespace tesruntime {

namespace {

using VoiceLengthFn = std::uint32_t (*)(const std::int32_t* handle);

constexpr std::uint64_t kProcessLists = 400315;
constexpr std::size_t kOffHighActorHandles = 0x30;
constexpr std::size_t kOffHighActorCount = 0x40;
// BSSoundHandle's length in milliseconds, 0 once its sound has ended.
constexpr std::uint64_t kSoundHandleLength = 67630;
// The audio thread's manager, its listener and the listener's place; the farthest a camera is from the player.
constexpr std::uint64_t kAudioThread = 410109;
constexpr std::size_t kOffListener = 0x10;
constexpr std::size_t kOffListenerPlace = 0x8;
constexpr float kListenerReach = 1000.0f;
// The audio manager, its thread and in that the real milliseconds it sleeps between two rounds: 33, which is 1 on the test clock.
constexpr std::uint64_t kAudioManager = 410108;
constexpr std::size_t kOffAudioWorker = 0xf8;
constexpr std::size_t kOffRoundMs = 0x64;
constexpr std::uint32_t kEngineRoundMs = 33;
constexpr std::uint32_t kTestRoundMs = 1;
// The audio manager's table of the sounds it holds: slots, entries, and one entry's sound id, sound and next entry.
constexpr std::size_t kOffSoundSlots = 0x34;
constexpr std::size_t kOffSoundEntries = 0x50;
struct SoundEntry {
    std::int32_t id;
    std::uint32_t pad;
    const void* sound;
    const void* next;
};
constexpr std::uint32_t kMostSoundSlots = 1u << 16;
// A sound's flags: let go once it has played out, and a loop, which never does.
constexpr std::size_t kOffSoundFlags = 0x50;
constexpr std::uint32_t kOneShot = 0x10, kLoops = 0x800;
// How often the held sounds are looked through, in real time, and the game time a sound gets beyond its length.
constexpr std::uint64_t kSweepMs = 500;
constexpr unsigned kOverdueMs = 2000;
// Actor: its flags, in them "sound done" and "voice file done" (both set: the engine lets it speak again), the
// countdown of the line it is speaking (-1: none), the state of its say (-1: none) and its process.
constexpr std::size_t kOffActorFlags = 0xe8;
constexpr std::uint32_t kVoiceDone = 0x180;
constexpr std::size_t kOffVoiceTimer = 0x110;
constexpr std::size_t kOffSayState = 0x278;
constexpr std::size_t kOffProcess = 0xf8;
constexpr std::size_t kOffFormId = 0x14;
// The process's high part, and in it the sound handle of the actor's voice.
constexpr std::size_t kOffHighProcess = 0x10;
constexpr std::size_t kOffVoiceHandle = 0x2fc;
// The high part's dialogue item: set while a line is being spoken or read from disk, none after a cut.
constexpr std::size_t kOffDialogueItem = 0x360;
// The high part's text of the response being spoken, which the subtitle is made from (1.6.1170 RVA 0x6e1480).
constexpr std::size_t kOffSpokenText = 0x218;

template <typename T>
T Field(const void* object, std::size_t offset) {
    return *reinterpret_cast<const T*>(static_cast<const std::uint8_t*>(object) + offset);
}

void* const* g_lists = nullptr;
VoiceLengthFn g_length = nullptr;
void* const* g_audio = nullptr;
void* const* g_manager = nullptr;
// A stopped sound is gone within frames, but one cut while its file was still being read (its real-time start spans
// several game seconds here) neither starts nor ends: its speaker is let go this long after the stop.
constexpr unsigned kStopMs = 1000;
// When each cut line's sound was first seen going on, by sound id.
std::unordered_map<std::int32_t, unsigned> g_cutAt;
std::unordered_set<std::int32_t> g_stopped;
// When each sound still held was first seen, by sound id.
std::unordered_map<std::int32_t, unsigned> g_heldSince;
// When an actor's next response was due to start on the game clock, whether one is counting down, and the one noted last.
struct Speech {
    unsigned due;
    bool counting;
    std::string noted;
};
std::unordered_map<std::uint32_t, Speech> g_speeches;
// The lines set up on a speaker since they were last taken.
std::vector<BegunLine> g_begun;
// What a start takes a player at the longest measured (0.31 s), and the shortest countdown left to a response.
constexpr unsigned kStartMs = 310;
constexpr float kLeastTimer = 0.1f;
// What a response's countdown has left when its voice has played out: it starts at the voice's length and this.
constexpr float kAfterVoice = 0.5f;

// The actors in high process, each held for the length of the call.
template <typename Fn>
void EachHighActor(Fn&& fn) {
    const void* lists = g_lists ? *g_lists : nullptr;
    const auto* handles = lists ? Field<const std::uint32_t*>(lists, kOffHighActorHandles) : nullptr;
    const std::uint32_t count = handles ? Field<std::uint32_t>(lists, kOffHighActorCount) : 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        void* actor = RefFromHandle(handles[i]);
        if (!actor) continue;
        fn(actor);
        ReleaseRef(actor);
    }
}

const void* HighProcessOf(const void* actor) {
    const auto* process = Field<const std::uint8_t*>(actor, kOffProcess);
    return process ? Field<const void*>(process, kOffHighProcess) : nullptr;
}

void ResolveVoices() {
    static bool tried = false;
    if (tried) return;
    tried = true;
    g_lists = reinterpret_cast<void* const*>(Resolve("ProcessLists singleton", kProcessLists, nullptr));
    g_audio = reinterpret_cast<void* const*>(Resolve("audio thread", kAudioThread, nullptr));
    g_manager = reinterpret_cast<void* const*>(Resolve("audio manager", kAudioManager, nullptr));
    g_length = reinterpret_cast<VoiceLengthFn>(Resolve("sound handle length", kSoundHandleLength, nullptr));
}

// The sound of a line `actor` no longer speaks although the engine still waits for the audio; -1 when there is none.
std::int32_t CutVoice(const void* actor, std::uint32_t* length) {
    if ((Field<std::uint32_t>(actor, kOffActorFlags) & kVoiceDone) == kVoiceDone) return -1;
    if (Field<float>(actor, kOffVoiceTimer) >= 0.0f || Field<std::int8_t>(actor, kOffSayState) != -1) return -1;
    const auto* high = static_cast<const std::uint8_t*>(HighProcessOf(actor));
    if (!high || Field<const void*>(high, kOffDialogueItem)) return -1;
    const auto* handle = reinterpret_cast<const std::int32_t*>(high + kOffVoiceHandle);
    *length = *handle == -1 ? 0 : g_length(handle);
    return *length ? *handle : -1;
}

// Copies `size` bytes the audio thread may be changing or freeing; false when they cannot be read.
bool Copied(const void* from, void* to, std::size_t size) {
    return ReadProcessMemory(GetCurrentProcess(), from, to, size, nullptr) != 0;
}

// The one-shot sounds the audio manager holds, by id.
std::vector<std::int32_t> OneShotsHeld() {
    std::vector<std::int32_t> held;
    const void* manager = g_manager ? *g_manager : nullptr;
    const std::uint32_t slots = manager ? Field<std::uint32_t>(manager, kOffSoundSlots) : 0;
    if (!slots || slots > kMostSoundSlots) return held;
    std::vector<SoundEntry> entries(slots);
    if (!Copied(Field<const void*>(manager, kOffSoundEntries), entries.data(), slots * sizeof(SoundEntry))) return held;
    for (const SoundEntry& entry : entries) {
        std::uint32_t flags = 0;
        if (!entry.next || !entry.sound) continue;
        if (!Copied(static_cast<const std::uint8_t*>(entry.sound) + kOffSoundFlags, &flags, sizeof(flags))) continue;
        if ((flags & kOneShot) && !(flags & kLoops)) held.push_back(entry.id);
    }
    return held;
}

// Ends the voice of a response whose countdown says it has played out: XAudio may play it late or not at all.
void EndPlayedVoice(const void* high, float timer) {
    const auto* handle = reinterpret_cast<const std::int32_t*>(static_cast<const std::uint8_t*>(high) + kOffVoiceHandle);
    if (timer < 0.0f || timer > kAfterVoice || *handle == -1 || !g_length || !g_length(handle)) return;
    if (g_stopped.insert(*handle).second) StopSoundInstance(*handle);
}

// Marks `actor`'s voice done, as the engine does when a line's sound ends.
void LetSpeak(void* actor) {
    At<std::uint32_t>(actor, kOffActorFlags) |= kVoiceDone;
    Log("test: %08X can speak again after a line cut before it began", Field<std::uint32_t>(actor, kOffFormId));
}

}  // namespace

void StartVoicesOnGameTime(unsigned gameMs) {
    ResolveVoices();
    std::unordered_map<std::uint32_t, Speech> going;
    EachHighActor([&](void* actor) {
        const void* high = HighProcessOf(actor);
        if (!high || !Field<const void*>(high, kOffDialogueItem)) return;
        const auto id = Field<std::uint32_t>(actor, kOffFormId);
        const auto known = g_speeches.find(id);
        Speech speech = known == g_speeches.end() ? Speech{gameMs, false, {}} : known->second;
        float& timer = At<float>(actor, kOffVoiceTimer);
        if (timer >= 0.0f && !speech.counting) {
            const unsigned due = speech.due + kStartMs;
            if (gameMs > due) timer = std::max(kLeastTimer, timer - (gameMs - due) / 1000.0f);
            speech.due = gameMs + static_cast<unsigned>(timer * 1000.0f);
        }
        speech.counting = timer >= 0.0f;
        EndPlayedVoice(high, timer);
        const char* text = Field<const char*>(high, kOffSpokenText);
        if (text && *text && speech.noted != text) {
            speech.noted = text;
            g_begun.push_back({id, text});
        }
        going.emplace(id, speech);
    });
    g_speeches.swap(going);
}

void EndCutVoices(unsigned gameMs) {
    ResolveVoices();
    if (!g_length) return;
    std::unordered_map<std::int32_t, unsigned> still;
    EachHighActor([&](void* actor) {
        std::uint32_t length = 0;
        const std::int32_t sound = CutVoice(actor, &length);
        const auto seen = g_cutAt.find(sound);
        const unsigned since = seen == g_cutAt.end() ? gameMs : seen->second;
        if (sound != -1) {
            still.emplace(sound, since);
            if (gameMs - since >= length && g_stopped.insert(sound).second) {
                Log("test: the cut line of %08X ends after %u ms", Field<std::uint32_t>(actor, kOffFormId), length);
                StopSoundInstance(sound);
            }
            if (gameMs - since >= length + kStopMs) LetSpeak(actor);
        }
    });
    g_cutAt.swap(still);
}

void EndOverdueSounds(unsigned gameMs) {
    static std::uint64_t swept = 0;
    ResolveVoices();
    if (!g_length || GetTickCount64() - swept < kSweepMs) return;
    swept = GetTickCount64();
    std::unordered_map<std::int32_t, unsigned> still;
    for (const std::int32_t id : OneShotsHeld()) {
        const auto seen = g_heldSince.find(id);
        const unsigned since = seen == g_heldSince.end() || seen->second > gameMs ? gameMs : seen->second;
        const std::uint32_t length = g_length(&id);
        if (length && gameMs - since > length + kOverdueMs) {
            StopSoundInstance(id);
        } else {
            still.emplace(id, since);
        }
    }
    g_heldSince.swap(still);
}

void EachLineOnLips(const std::function<void(void* actor, const std::string& text)>& fn) {
    ResolveVoices();
    EachHighActor([&](void* actor) {
        const void* high = HighProcessOf(actor);
        if (!high || !Field<const void*>(high, kOffDialogueItem)) return;
        const char* text = Field<const char*>(high, kOffSpokenText);
        if (text && *text) fn(actor, text);
    });
}

std::vector<BegunLine> TakeBegunLines() { return std::exchange(g_begun, {}); }

void QuickenAudio() {
    ResolveVoices();
    void* manager = g_manager ? *g_manager : nullptr;
    void* worker = manager ? At<void*>(manager, kOffAudioWorker) : nullptr;
    if (!worker || At<std::uint32_t>(worker, kOffRoundMs) != kEngineRoundMs) return;
    At<std::uint32_t>(worker, kOffRoundMs) = kTestRoundMs;
    Log("test: the audio thread's rounds come every %u ms instead of %u", kTestRoundMs, kEngineRoundMs);
}

void KeepListenerAt(const float* player) {
    ResolveVoices();
    void* audio = g_audio ? *g_audio : nullptr;
    void* listener = audio ? At<void*>(audio, kOffListener) : nullptr;
    if (!listener) return;
    float* place = &At<float>(listener, kOffListenerPlace);
    if (std::hypot(place[0] - player[0], place[1] - player[1], place[2] - player[2]) < kListenerReach) return;
    std::copy(player, player + 3, place);
}

}  // namespace tesruntime
