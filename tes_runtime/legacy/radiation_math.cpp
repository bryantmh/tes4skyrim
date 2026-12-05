#include "radiation.h"

#include <algorithm>
#include <cmath>

namespace tesruntime::mw {

float SourceExposure(float level, float radius, float distance) {
    if (radius <= 0.0f) return 0.0f;
    return level * std::clamp((radius - distance) / radius, 0.0f, 1.0f);
}

float ResistanceMultiplier(float resist, float maxResist) {
    return 1.0f - std::clamp(resist, 0.0f, maxResist) / 100.0f;
}

float RadsGained(float exposure, float accumulation, float decay, float seconds) {
    if (exposure == 0.0f) return 0.0f;
    return (exposure * accumulation - std::fabs(decay)) * seconds;
}

int StageFor(float rads, const float* thresholds, std::size_t count) {
    int stage = -1;
    for (std::size_t i = 0; i < count; ++i) {
        if (rads >= thresholds[i]) stage = static_cast<int>(i);
    }
    return stage;
}

float CombinedPenaltyPercent(float maxPermanent, float survivalPercent, float radPenalty) {
    const float survival = std::clamp(survivalPercent, 0.0f, 100.0f) / 100.0f;
    const float full = maxPermanent + radPenalty;
    return full > 0.0f ? std::clamp(100.0f * (1.0f - maxPermanent * (1.0f - survival) / full), 0.0f, 100.0f) : 0.0f;
}

}  // namespace tesruntime::mw
