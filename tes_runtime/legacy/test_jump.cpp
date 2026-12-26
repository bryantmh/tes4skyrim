// See test_jump.h.

#include "test_jump.h"

#include <cmath>
#include <cstddef>
#include <cstdint>

#include "addresses.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

float FrameStepMs() {
    static const std::uintptr_t timer = Resolve("frame timer", mw::ids::kFrameTimer, nullptr);
    return timer ? *reinterpret_cast<const float*>(timer + mw::ids::kOffFrameStep) : 0.0f;
}

void JumpHighAsInPlay() {
    constexpr float kGravity = 9.8f * mw::ids::kHavokToGame;
    static float* const setting = mw::gamecalls::GameSettingFloat("fJumpHeightMin");
    static const float authored = setting ? *setting : 0.0f;
    if (!setting) return;
    using GetScaleFn = float (*)(void* ref);
    static const auto getScale = reinterpret_cast<GetScaleFn>(
        Resolve("TESObjectREFR::GetScale", mw::ids::kRefScaleFloat, nullptr));
    void* const player = mw::gamecalls::PlayerRef();
    const float half = FrameStepMs() / 2000.0f;
    // Each step takes its gravity off before it moves: a rise of `height` loses half a step of its take-off speed.
    // The engine multiplies the setting by the body's scale too.
    const float height = authored * mw::gamecalls::JumpHeightScale(player) * (getScale ? getScale(player) : 1.0f);
    const float speed = kGravity * (half + std::sqrt(half * half + 2.0f * height / kGravity));
    *setting = authored * speed * speed / (2.0f * kGravity * height);
    Log("test: a jump of %.0f at a step of %.0f ms is asked as %.0f", height, half * 2000.0f,
        speed * speed / (2.0f * kGravity));
}

}  // namespace tesruntime
