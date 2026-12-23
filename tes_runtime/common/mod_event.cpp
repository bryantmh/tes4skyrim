#include "mod_event.h"

#include "addresses.h"
#include "engine_ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using AddEventSinkFn = void (*)(void* dispatcher, void* sink);

}  // namespace

bool AddSkseEventSink(SKSEMessagingInterface* messaging, UInt32 id, void* sink, const char* who) {
    void* dispatcher = messaging ? messaging->GetEventDispatcher(id) : nullptr;
    auto add = reinterpret_cast<AddEventSinkFn>(
        Resolve("BSTEventSource::AddEventSink", ids::kAddEventSink, nullptr));
    if (!dispatcher || !add) {
        Log("%s: SKSE event dispatcher %u %p, AddEventSink %p -- not installed", who, id,
            dispatcher, reinterpret_cast<void*>(add));
        return false;
    }
    add(dispatcher, sink);
    return true;
}

bool AddModEventSink(SKSEMessagingInterface* messaging, ModEventSink* sink,
                     const char* who) {
    return AddSkseEventSink(messaging, SKSEMessagingInterface::kDispatcher_ModEvent, sink, who);
}

}  // namespace tesruntime
