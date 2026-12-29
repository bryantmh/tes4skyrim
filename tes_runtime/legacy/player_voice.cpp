// The player character's recorded lines: the line a player picks is said
// aloud before the other person answers it. The Dialogue Menu's pick (its
// 'TopicClicked' callback) selects the topic, then starts it; with a recording
// of the picked response's prompt, the start waits for the recording's end, and
// until then the menu keeps the pick on screen: it is not told to list again.
// The menu's skip ('SkipText') ends the wait first, and only the next one
// reaches the answer.
// See: docs/commentary/tes_runtime_player_voice.md

#include <windows.h>

#include <atomic>
#include <cstdint>
#include <string>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "movie.h"
#include "part.h"
#include "player_remarks.h"
#include "player_sound.h"
#include "settings.h"

namespace tesruntime {

namespace {

using StartTopicFn = void (*)(void* manager, bool a, bool b);
using SkipFn = void (*)(void* manager);
using ListTopicsFn = void (*)(void* menu, bool answered);
using QueueListFn = void (*)(bool answered);
constexpr int kTickMs = 33;
// The silence between the player's line and the answer.
constexpr unsigned kPauseMs = 150;
// TESNPC's sex flags: bit 0 is female.
constexpr std::size_t kOffNpcSexFlags = 0x38;
// The manager's lock, which its own menu callbacks hold around every call.
constexpr std::size_t kOffManagerLock = 0x40;
// How far into a menu callback its one call to the manager is.
constexpr std::size_t kCallbackSize = 0x90;
// How far into the menu's ProcessMessage its one call that lists the topics is.
constexpr std::size_t kProcessMessageSize = 0x320;

void** g_manager = nullptr;
StartTopicFn g_startTopic = nullptr;
SkipFn g_skip = nullptr;
ListTopicsFn g_listTopics = nullptr;
QueueListFn g_queueList = nullptr;
bool g_installed = false;

// The recording of each response's prompt, by the response's FormID.
std::unordered_map<std::uint32_t, Recording> g_recordings;

// The line being said: its sound, the response waiting for it, and when it ends. Under the manager's lock.
struct Spoken {
    SoundHandle sound;
    void* info = nullptr;
    ULONGLONG ends = 0;
};
Spoken g_spoken;
std::atomic<bool> g_waiting{false};

void ReadSidecar(const std::string& name, const Json& doc) {
    const std::string plugin = doc["source"].asString();
    std::size_t read = 0;
    for (const auto& [local, file] : doc["lines"].fields()) {
        void* info = FormFromFile(static_cast<std::uint32_t>(std::strtoul(local.c_str(), nullptr, 16)), plugin);
        if (!info) continue;
        g_recordings[At<std::uint32_t>(info, kFormID)] =
            PlayerRecording(plugin, file.asString(), doc["lengths"][file.asString()].asU32());
        ++read;
    }
    Log("player voice: %zu line(s) of %s", read, name.c_str());
}

void* InfoOf(void* node) {
    void* item = node ? At<void*>(node, 0) : nullptr;
    return item ? At<void*>(item, ids::kOffItemInfo) : nullptr;
}

void*& Selected(void* manager) { return At<void*>(manager, ids::kOffTopicSelectedNode); }

// The recording of the selected topic's prompt, null when it has none or the setting is off.
const Recording* Picked(void* manager) {
    void* info = InfoOf(Selected(manager));
    const auto found = info ? g_recordings.find(At<std::uint32_t>(info, kFormID)) : g_recordings.end();
    return found != g_recordings.end() && SettingValue(kPlayerVoice) ? &found->second : nullptr;
}

// Ends the wait: the answer to the topic that waited starts, when the conversation still lists it.
void Answer(void* manager) {
    void* info = g_spoken.info;
    g_spoken.info = nullptr;
    g_waiting = false;
    void** node = At<void**>(manager, ids::kOffTopicList);
    while (node && InfoOf(node) != info) node = static_cast<void**>(node[1]);
    if (!node) {
        Log("player voice: the conversation has moved on");
        g_queueList(At<void*>(manager, ids::kOffTopicLastInfo) != nullptr);
        return;
    }
    Selected(manager) = node;
    g_startTopic(manager, false, false);
}

// TopicClicked's call that starts the topic it has selected.
void StartTopicHook(void* manager, bool a, bool b) {
    const Recording* line = Picked(manager);
    if (!line) {
        g_startTopic(manager, a, b);
        return;
    }
    if (g_waiting) StopRecording(&g_spoken.sound);
    PlayRecording(&g_spoken.sound, *line);
    g_spoken.info = InfoOf(Selected(manager));
    // With a topic selected, the end of a line still being said lists that topic's own follow-ups.
    Selected(manager) = nullptr;
    g_spoken.ends = GetTickCount64() + line->ms + kPauseMs;
    g_waiting = true;
    Log("player voice: %s (%u ms)", line->path.c_str(), line->ms);
}

// ProcessMessage's call that lists the topics anew and lets the player pick. The other person's last line ends while the
// player's is said, and its list would take a second pick.
void ListTopicsHook(void* menu, bool answered) {
    if (!g_waiting) g_listTopics(menu, answered);
}

// SkipText's call that cuts the response being said.
void SkipHook(void* manager) {
    if (!g_waiting) {
        g_skip(manager);
        return;
    }
    StopRecording(&g_spoken.sound);
    Answer(manager);
}

// The menu's own thread and the manager's lock, as TopicClicked has them.
void EndWait() {
    void* manager = g_manager ? *g_manager : nullptr;
    if (!manager) return;
    auto* lock = reinterpret_cast<CRITICAL_SECTION*>(static_cast<char*>(manager) + kOffManagerLock);
    EnterCriticalSection(lock);
    if (g_waiting && !MenuIsOpen(ids::kDialogueMenuName)) {
        StopRecording(&g_spoken.sound);
        g_spoken.info = nullptr;
        g_waiting = false;
    } else if (g_waiting && GetTickCount64() >= g_spoken.ends) {
        Answer(manager);
    }
    LeaveCriticalSection(lock);
}

void Tick() {
    if (g_waiting) PostToUiTask(EndWait);
}

template <typename T>
bool Bind(T& slot, const char* name, std::uint64_t id) {
    slot = reinterpret_cast<T>(Resolve(name, id, nullptr));
    return slot != nullptr;
}

// Repoints the one call `function` makes to `target` in its first `size` bytes.
bool HookCall(const char* name, std::uint64_t function, std::size_t size, void* target, void* hook) {
    const std::uintptr_t start = Resolve(name, function, nullptr);
    const std::uintptr_t call = start ? FindCallTo(start, size, reinterpret_cast<std::uintptr_t>(target)) : 0;
    return call && PatchCall(call, hook, name);
}

void Load(const PartStart& start) {
    bool ok = start.engine && ResolveMovieCalls();
    ok = Bind(g_manager, "MenuTopicManager singleton", ids::kMenuTopicManager) && ok;
    ok = Bind(g_startTopic, "MenuTopicManager start topic", ids::kStartTopic) && ok;
    ok = Bind(g_skip, "MenuTopicManager skip response", ids::kSkipResponse) && ok;
    ok = Bind(g_listTopics, "DialogueMenu list topics", ids::kDialogueListTopics) && ok;
    ok = Bind(g_queueList, "DialogueMenu queue list", ids::kDialogueQueueList) && ok;
    ok = BindPlayerSound() && ok;
    g_installed = ok &&
                  HookCall("DialogueMenu ProcessMessage", ids::kDialogueProcessMessage, kProcessMessageSize,
                           reinterpret_cast<void*>(g_listTopics), reinterpret_cast<void*>(&ListTopicsHook)) &&
                  HookCall("DialogueMenu TopicClicked", ids::kDialogueTopicClicked, kCallbackSize,
                           reinterpret_cast<void*>(g_startTopic), reinterpret_cast<void*>(&StartTopicHook)) &&
                  HookCall("DialogueMenu SkipText", ids::kDialogueSkipText, kCallbackSize,
                           reinterpret_cast<void*>(g_skip), reinterpret_cast<void*>(&SkipHook));
    InstallRemarks(start.messaging, ok);
    Log("player voice: %s", g_installed ? "hooked" : "NOT installed -- the player's lines stay silent");
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    LoadRemarks();
    if (!g_installed) return;
    ForEachSidecar("playervoice.json", ReadSidecar);
    if (!g_recordings.empty() && !StartMainThreadTick(kTickMs, Tick)) {
        Log("player voice: no task interface; the player's lines stay silent");
        g_recordings.clear();
    }
}

}  // namespace

int PlayerIsMale() {
    static void** player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    void* base = player && *player ? At<void*>(*player, ids::kOffRefBaseForm) : nullptr;
    return !base || !(At<std::uint8_t>(base, kOffNpcSexFlags) & 1);
}

const Part& PlayerVoicePart() {
    static const Part part = {"Player voice", nullptr, Load, OnMessage};
    return part;
}

}  // namespace tesruntime
