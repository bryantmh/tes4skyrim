#include "gun_bash.h"

#include "addresses.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

// Rows of the engine's default object table (24 bytes each, WWSP first): AALA and AALR, the
// same in SE 1.5.97, AE 1.6.1170 and VR.
constexpr int kActionLeftAttack = 45;
constexpr int kActionLeftRelease = 47;

using PerformDefaultActionFn = bool (*)(void* actor, int object);
PerformDefaultActionFn g_perform = nullptr;
bool g_acting = false;  // main thread only
bool g_down = false;

}  // namespace

bool InstallGunBash() {
    g_perform = reinterpret_cast<PerformDefaultActionFn>(
        Resolve("Actor::PerformDefaultAction", ids::kPerformDefaultAction, nullptr));
    if (!g_perform) Log("bash: the action call is unresolved; guns cannot bash");
    return g_perform != nullptr;
}

void BashKeyChanged(void* player, bool down) {
    if (!g_perform || down == g_down) return;
    g_down = down;
    g_acting = true;
    const bool done = g_perform(player, down ? kActionLeftAttack : kActionLeftRelease);
    g_acting = false;
    if (down) Log("bash: the key %s", done ? "bashes" : "is refused");
}

bool BashKeyActs() { return g_acting; }

}  // namespace tesruntime
