#include "attack_loop.h"

#include <cstddef>
#include <cstdint>
#include <mutex>
#include <unordered_map>

#include "engine.h"

namespace tesruntime {

namespace {

// TESObjectWEAP::attackLoopSound (SKSE64 GameObjects.h; the block whose
// embeddedNode at 0x210 the embedded-weapon code reads).
constexpr std::size_t kWeapAttackLoopSound = 0x1d0;

std::mutex g_lock;
std::unordered_map<void*, std::int32_t> g_playing;

// Stops one playback instance on the main thread.
struct StopTask : TaskDelegate {
    std::int32_t instance;
    explicit StopTask(std::int32_t i) : instance(i) {}
    void Run() override { StopSoundInstance(instance); }
    void Dispose() override { delete this; }
};

}  // namespace

void StartAttackLoop(void* actor, void* weapon) {
    void* sound = weapon ? At<void*>(weapon, kWeapAttackLoopSound) : nullptr;
    if (!sound) return;
    {
        std::lock_guard<std::mutex> held(g_lock);
        if (g_playing.count(actor)) return;
    }
    const std::int32_t instance = PlaySoundForm(sound, actor);
    if (!instance) return;
    std::lock_guard<std::mutex> held(g_lock);
    g_playing[actor] = instance;
}

void StopAttackLoop(void* actor) {
    std::int32_t instance = 0;
    {
        std::lock_guard<std::mutex> held(g_lock);
        auto it = g_playing.find(actor);
        if (it == g_playing.end()) return;
        instance = it->second;
        g_playing.erase(it);
    }
    RunOnMainThread(new StopTask(instance));
}

}  // namespace tesruntime
