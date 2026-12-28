// See test_menu_clock.h.

#include "test_menu_clock.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>

#include "addresses.h"
#include "hook.h"
#include "log.h"

namespace tesruntime {

namespace {

using AdvanceMovieFn = void (*)(void* menu, float seconds, std::uint32_t clockMs);

// IMenu::AdvanceMovie.
constexpr std::size_t kAdvanceMovieSlot = 5;
// The frame timer, and in it the fixed step of a frame in milliseconds (0 in normal play).
constexpr std::uint64_t kFrameTimer = 410196;
constexpr std::size_t kOffFrameStep = 0x10;

AdvanceMovieFn g_advance = nullptr;
const float* g_frameStepMs = nullptr;
bool g_tried = false;

void AdvanceByGameTime(void* menu, float seconds, std::uint32_t clockMs) {
    g_advance(menu, std::max(seconds, *g_frameStepMs / 1000.0f), clockMs);
}

}  // namespace

void RunMovieOnGameClock(void* menu) {
    if (g_tried || !menu) return;
    g_tried = true;
    const std::uintptr_t timer = Resolve("frame timer", kFrameTimer, nullptr);
    if (!timer) return;
    g_frameStepMs = reinterpret_cast<const float*>(timer + kOffFrameStep);
    void** vtable = *static_cast<void***>(menu);
    g_advance = reinterpret_cast<AdvanceMovieFn>(vtable[kAdvanceMovieSlot]);
    const bool ok = PatchVtableSlot(vtable, kAdvanceMovieSlot, reinterpret_cast<void*>(&AdvanceByGameTime),
                                    "dialogue movie advance") != nullptr;
    Log("test: the Dialogue Menu's movie %s", ok ? "runs on game time" : "keeps real time -- NOT hooked");
}

}  // namespace tesruntime
