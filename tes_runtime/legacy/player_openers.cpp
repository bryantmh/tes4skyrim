#include "player_openers.h"

#include <windows.h>

#include <cstdint>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <vector>

#include "engine.h"
#include "game_calls.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "player_remarks.h"
#include "player_sound.h"
#include "settings.h"

namespace tesruntime::mw {

namespace {

using RefTestFn = bool (*)(void* vm, std::uint32_t stack, void* ref);
using ActivateFn = bool (*)(void* vm, std::uint32_t stack, void* ref, void* activator, bool defaultOnly);

constexpr int kTickMs = 33;
// The silence between his line and the answer, as in a conversation.
constexpr unsigned kPauseMs = 150;
constexpr std::uint32_t kPluginMask = 0xff000000;

struct Line {
    Recording recording;
    std::string text;
};

// What he says to one person, a line each time in turn.
struct Openers {
    std::vector<Line> lines;
    std::size_t next = 0;
};

// The person he is addressing, by the reference's FormID (0 nobody), and when they answer. Main thread only.
struct Address {
    SoundHandle sound;
    std::uint32_t ref = 0;
    ULONGLONG ends = 0;
};

// By the person's base FormID.
std::unordered_map<std::uint32_t, Openers> g_openers;
Address g_address;
// The person is being used for their answer.
bool g_answering = false;
RefTestFn g_isSneaking = nullptr;
RefTestFn g_inCombat = nullptr;
ActivateFn g_activate = nullptr;

void ReadSidecar(const std::string& name, const Json& doc) {
    const std::string plugin = doc["source"].asString();
    if (!PluginLoaded(plugin)) return;
    for (const auto& [id, said] : doc["openers"].fields()) {
        void* person = tesruntime::FormFromFile(std::strtoul(id.c_str(), nullptr, 16) & ~kPluginMask, plugin);
        const std::vector<Json>& files = said["files"].items();
        const std::vector<Json>& texts = said["texts"].items();
        if (!person || files.empty() || files.size() != texts.size()) continue;
        Openers& openers = g_openers[FormIdOf(person)];
        for (std::size_t i = 0; i < files.size(); ++i) {
            const std::string file = files[i].asString();
            openers.lines.push_back({PlayerRecording(plugin, file, doc["lengths"][file].asU32()), texts[i].asString()});
        }
    }
    Log("player openers: %zu person(s) after %s", g_openers.size(), name.c_str());
}

// The person addressed is used again, and answers. One who is gone does not.
void Tick() {
    if (!g_address.ref || GetTickCount64() < g_address.ends) return;
    void* ref = gamecalls::RefByRuntimeId(g_address.ref);
    g_address.ref = 0;
    if (!ref || !gamecalls::Has3D(ref)) return;
    g_answering = true;
    g_activate(PapyrusVm(), 0, ref, gamecalls::PlayerRef(), false);
    g_answering = false;
}

// He speaks to somebody alive who is not fighting, and not while he picks their pocket.
bool Addresses(void* base, void* ref, void* player) {
    return HeroIsHimself(FormIdOf(base) & kPluginMask) && !gamecalls::IsDead(ref) &&
           !g_isSneaking(PapyrusVm(), 0, player) && !g_inCombat(PapyrusVm(), 0, ref);
}

}  // namespace

void LoadOpeners() {
    ForEachSidecar("playervoice.json", ReadSidecar);
    if (g_openers.empty()) return;
    g_isSneaking = gamecalls::Native<RefTestFn>("Actor.IsSneaking", ids::kActorIsSneaking);
    g_inCombat = gamecalls::Native<RefTestFn>("Actor.IsInCombat", ids::kActorIsInCombat);
    g_activate = gamecalls::Native<ActivateFn>("ObjectReference.Activate", ids::kRefActivate);
    if (g_isSneaking && g_inCombat && g_activate && BindPlayerSound() && StartMainThreadTick(kTickMs, Tick)) return;
    Log("player openers: NOT installed -- people answer at once");
    g_openers.clear();
}

bool AnyOpeners() { return !g_openers.empty(); }

bool OpenerTakesActivation(void* base, void* ref, void* activator) {
    if (g_openers.empty() || g_answering || !activator || activator != gamecalls::PlayerRef()) return false;
    const bool again = g_address.ref && g_address.ref == FormIdOf(ref);
    if (g_address.ref) StopRecording(&g_address.sound);
    g_address.ref = 0;
    const auto found = again ? g_openers.end() : g_openers.find(FormIdOf(base));
    if (found == g_openers.end() || !Addresses(base, ref, activator)) return false;
    Openers& openers = found->second;
    const Line& line = openers.lines[openers.next++ % openers.lines.size()];
    gamecalls::Notify(line.text);
    if (!SettingValue(kPlayerVoice)) return false;
    HushRemarks();
    PlayRecording(&g_address.sound, line.recording);
    g_address.ref = FormIdOf(ref);
    g_address.ends = GetTickCount64() + line.recording.ms + kPauseMs;
    Log("player opener: %s (%u ms) to %08X", line.recording.path.c_str(), line.recording.ms, g_address.ref);
    return true;
}

}  // namespace tesruntime::mw
