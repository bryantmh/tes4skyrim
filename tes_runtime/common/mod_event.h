// SKSE mod events (Papyrus Form.SendModEvent) delivered to a native listener:
// how converted Papyrus hands a runtime DLL a request without a native call.
#pragma once

#include <cstdint>

#include "skse_abi.h"

namespace tesruntime {

// SKSEModCallbackEvent: BSFixedString is one pointer to the interned text.
struct ModEvent {
    const char* eventName;
    const char* strArg;
    float numArg;
    void* sender;
};

// BSTEventSink<SKSEModCallbackEvent>: slot 0 the destructor, slot 1
// ReceiveEvent(event, dispatcher) returning 0 to let the event continue.
// Runs on the Papyrus thread that sent the event.
class ModEventSink {
public:
    virtual ~ModEventSink() = default;
    virtual int ReceiveEvent(const ModEvent* event, void* dispatcher) = 0;
};

// SKSE's action event, as its PapyrusEvents.h lays it out: a weapon swung, a hand spell let go. It arrives inside
// the animation's own update.
struct ActionEvent {
    std::uint32_t type;
    void* actor;
    void* source;
    std::uint32_t slot;
};
constexpr std::uint32_t kWeaponSwing = 0, kSpellFire = 2;

// Registers `sink`, a BSTEventSink of dispatcher `id`'s event (skse_abi.h's
// kDispatcher ids). False, logged under `who`, when a part does not resolve.
bool AddSkseEventSink(SKSEMessagingInterface* messaging, UInt32 id, void* sink, const char* who);

// Registers `sink` for every mod event. False, logged under `who`, when the
// dispatcher or AddEventSink does not resolve.
bool AddModEventSink(SKSEMessagingInterface* messaging, ModEventSink* sink,
                     const char* who);

}  // namespace tesruntime
