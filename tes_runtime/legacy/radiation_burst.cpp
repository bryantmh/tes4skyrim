#include "radiation_burst.h"

#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <vector>

#include "activation.h"
#include "dialogue_state.h"
#include "log.h"
#include "mod_event.h"
#include "radiation.h"

namespace tesruntime::mw {

namespace {

constexpr const char* kBurstEvent = "TES4RadiationBurst";

struct Burst {
    std::uint32_t ref = 0;
    float level = 0.0f, dissipation = 0.0f, radius = 0.0f, age = 0.0f;
};

std::mutex g_lock;
std::vector<Burst> g_bursts;

// Records the sender of each burst event: "level|dissipation|radius". Papyrus thread.
class BurstSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender || !event->strArg ||
            _stricmp(event->eventName, kBurstEvent) != 0) {
            return 0;
        }
        Burst burst;
        char* end = nullptr;
        burst.level = std::strtof(event->strArg, &end);
        burst.dissipation = end && *end == '|' ? std::strtof(end + 1, &end) : 0.0f;
        burst.radius = end && *end == '|' ? std::strtof(end + 1, &end) : 0.0f;
        burst.ref = FormIdOf(event->sender);
        if (burst.level <= 0.0f || burst.dissipation <= 0.0f || burst.radius <= 0.0f || !burst.ref) return 0;
        std::lock_guard<std::mutex> hold(g_lock);
        g_bursts.push_back(burst);
        Log("radiation: a burst at %08X, %.0f rads over %.0f units for %.0f s", burst.ref, burst.level, burst.radius,
            burst.dissipation);
        return 0;
    }
};

BurstSink g_sink;

}  // namespace

bool InstallRadiationBursts(SKSEMessagingInterface* messaging) {
    return AddModEventSink(messaging, &g_sink, "radiation burst");
}

float BurstExposure(const float player[3], float seconds) {
    std::lock_guard<std::mutex> hold(g_lock);
    float best = 0.0f;
    for (auto it = g_bursts.begin(); it != g_bursts.end();) {
        it->age += seconds;
        float at[6] = {};
        if (it->age >= it->dissipation) {
            it = g_bursts.erase(it);
            continue;
        }
        if (Hooks().refPose && Hooks().refPose(it->ref, at)) {
            const float level = it->level * (1.0f - it->age / it->dissipation);
            const float dx = at[0] - player[0], dy = at[1] - player[1], dz = at[2] - player[2];
            const float exposure = SourceExposure(level, it->radius, std::sqrt(dx * dx + dy * dy + dz * dz));
            if (exposure > best) best = exposure;
        }
        ++it;
    }
    return best;
}

}  // namespace tesruntime::mw
