#include "redguard_look.h"

#include <cstdint>
#include <cstring>

#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "mod_event.h"

namespace tesruntime::redguard {

namespace {

namespace ids = mw::ids;

constexpr const char* kTintsEvent = "RGWearTints";
constexpr const char* kRaceEvent = "RGOwnRace";
constexpr const char* kRebuildEvent = "RGRebuild";

using WearTintsFn = void (*)(void* player, void* preset);
using RebuildFn = void (*)(void* player, bool firstPersonToo);
WearTintsFn g_wearTints = nullptr;
RebuildFn g_rebuild = nullptr;

void SetOwnRace(void* player, void* race) { At<void*>(player, PlayerField(ids::kOffPlayerOwnRace)) = race; }
void Rebuild(void* player, void*) { g_rebuild(player, true); }

// Calls `fn` with the player and the form that sent the event, on the main thread.
class LookTask : public TaskDelegate {
public:
    LookTask(void (*fn)(void*, void*), void* sender) : fn_(fn), sender_(sender) {}
    void Run() override {
        if (void* player = mw::gamecalls::PlayerRef()) fn_(player, sender_);
    }
    void Dispose() override { delete this; }

private:
    void (*fn_)(void*, void*);
    void* sender_;
};

class LookSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender) return 0;
        if (_stricmp(event->eventName, kTintsEvent) == 0) RunOnMainThread(new LookTask(g_wearTints, event->sender));
        if (_stricmp(event->eventName, kRaceEvent) == 0) RunOnMainThread(new LookTask(SetOwnRace, event->sender));
        if (_stricmp(event->eventName, kRebuildEvent) == 0) RunOnMainThread(new LookTask(Rebuild, event->sender));
        return 0;
    }
};

LookSink g_sink;

}  // namespace

bool InstallLook(SKSEMessagingInterface* messaging) {
    g_wearTints = reinterpret_cast<WearTintsFn>(
        Resolve("PlayerCharacter tints from a preset", ids::kPlayerWearTints, nullptr));
    g_rebuild = reinterpret_cast<RebuildFn>(Resolve("PlayerCharacter rebuild", ids::kPlayerRebuild, nullptr));
    return g_wearTints && g_rebuild && AddModEventSink(messaging, &g_sink, "redguard look");
}

}  // namespace tesruntime::redguard
