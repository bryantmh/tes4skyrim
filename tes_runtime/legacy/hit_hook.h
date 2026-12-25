// The engine's Actor::ApplyHit, hooked once for every feature that needs a hit
// as it lands: limb severing goes around it, weapon condition listens before it.
// A hit the engine only queues for the main thread reaches neither; the queued
// call comes back through the hook.
// See: docs/commentary/tes_runtime_condition.md#damage-and-price-hooks

#pragma once

#include <cstddef>

namespace tesruntime {

// HitData, the offsets more than one feature reads.
constexpr std::size_t kHitAggressor = 0x18;    // handle
constexpr std::size_t kHitAttackData = 0x28;   // BGSAttackData*
constexpr std::size_t kHitWeapon = 0x30;       // TESObjectWEAP*
constexpr std::size_t kHitTotalDamage = 0x50;  // float: the health the hit takes off (measured: health drops by it)
constexpr std::size_t kHitBlocked = 0x5c;      // float: the share of the blow a block kept off
constexpr std::size_t kHitResisted = 0x60;     // float: the damage armor kept off

using ApplyHitFn = void (*)(void* actor, void* hitData);

// Hooks ApplyHit; safe to call again. False, logged, when it does not resolve.
bool InstallHitHook();

// Called with every hit just before it lands, on the thread applying it.
void ListenForHits(void (*listener)(void* actor, void* hitData));

// Stands in for ApplyHit and calls `apply` itself. One per process.
void GoAroundHits(void (*around)(void* actor, void* hitData, ApplyHitFn apply));

}  // namespace tesruntime
