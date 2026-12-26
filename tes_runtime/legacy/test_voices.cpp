// See test_voices.h.

#include "test_voices.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>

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

template <typename T>
T Field(const void* object, std::size_t offset) {
    return *reinterpret_cast<const T*>(static_cast<const std::uint8_t*>(object) + offset);
}

void* const* g_lists = nullptr;
VoiceLengthFn g_length = nullptr;
// A stopped sound is gone within frames, but one cut while its file was still being read (its real-time start spans
// several game seconds here) neither starts nor ends: its speaker is let go this long after the stop.
constexpr unsigned kStopMs = 1000;
// When each cut line's sound was first seen going on, by sound id.
std::unordered_map<std::int32_t, unsigned> g_cutAt;
std::unordered_set<std::int32_t> g_stopped;
// When an actor's next response was due to start on the game clock, and whether one is counting down.
struct Speech {
    unsigned due;
    bool counting;
};
std::unordered_map<std::uint32_t, Speech> g_speeches;
// What a start takes a player at the longest measured (0.31 s), and the shortest countdown left to a response.
constexpr unsigned kStartMs = 310;
constexpr float kLeastTimer = 0.1f;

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
        Speech speech = known == g_speeches.end() ? Speech{gameMs, false} : known->second;
        float& timer = At<float>(actor, kOffVoiceTimer);
        if (timer >= 0.0f && !speech.counting) {
            const unsigned due = speech.due + kStartMs;
            if (gameMs > due) timer = std::max(kLeastTimer, timer - (gameMs - due) / 1000.0f);
            speech.due = gameMs + static_cast<unsigned>(timer * 1000.0f);
        }
        speech.counting = timer >= 0.0f;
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

}  // namespace tesruntime
