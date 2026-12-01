#include "terminal_sound.h"

#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

#include <windows.h>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"

namespace tesruntime::fallout {

namespace {

constexpr int kCount = static_cast<int>(TermSound::Count);

// Each role's sidecar name, in TermSound order.
constexpr const char* kRoles[kCount] = {"hum", "scroll", "enter", "single", "good", "bad", "off"};

struct Noted {
    std::uint32_t local = 0;
    std::string file;
};

// Every sidecar's form for each role, in load order; the first that resolves plays.
std::vector<Noted> g_noted[kCount];
void* g_forms[kCount] = {};
void** g_player = nullptr;
std::int32_t g_hum = 0;
bool g_logged[kCount] = {};

struct Queued {
    ULONGLONG at;
    TermSound sound;
};
std::vector<Queued> g_queue;

void* Player() { return g_player ? *g_player : nullptr; }

// Plays one role; the first start of each is logged with the engine's playback instance.
std::int32_t Play(TermSound sound) {
    const int i = static_cast<int>(sound);
    const std::int32_t instance = PlaySoundForm(g_forms[i], Player());
    if (!g_logged[i]) {
        g_logged[i] = true;
        Log("terminals: sound %s %s (instance %d)", kRoles[i], instance ? "started" : "did NOT start", instance);
    }
    return instance;
}

}  // namespace

void LoadTerminalSounds(const Json& block) {
    for (int i = 0; i < kCount; ++i) {
        const Json& form = block[kRoles[i]];
        if (!form.isObject()) continue;
        g_noted[i].push_back({static_cast<std::uint32_t>(std::strtoul(form["id"].asString().c_str(), nullptr, 16)),
                              form["file"].asString()});
    }
}

void ResolveTerminalSounds() {
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    int found = 0;
    for (int i = 0; i < kCount; ++i) {
        for (const Noted& n : g_noted[i]) {
            g_forms[i] = FormFromFile(n.local, n.file);
            if (g_forms[i]) break;
        }
        found += g_forms[i] != nullptr;
    }
    Log("terminals: %d of %d sounds resolved", found, kCount);
}

void PlayTerminalSound(TermSound sound) { Play(sound); }

void QueueTerminalSound(TermSound sound, unsigned delayMs) {
    if (!delayMs) {
        Play(sound);
        return;
    }
    g_queue.push_back({GetTickCount64() + delayMs, sound});
}

void PumpTerminalSounds(unsigned long long now) {
    std::vector<Queued> waiting;
    for (const Queued& q : g_queue) {
        if (q.at <= now) Play(q.sound);
        else waiting.push_back(q);
    }
    g_queue.swap(waiting);
}

void ClearQueuedTerminalSounds() { g_queue.clear(); }

void StartTerminalHum() {
    if (!g_hum) g_hum = Play(TermSound::Hum);
}

void StopTerminalHum() {
    StopSoundInstance(g_hum);
    g_hum = 0;
}

}  // namespace tesruntime::fallout
