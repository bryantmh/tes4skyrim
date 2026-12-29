// Runtime address resolution: Address Library stable ID first, signature
// scan second, and 0 (capability unavailable) when both fail. Nothing here
// hardcodes an RVA. The database itself is version_db.h, shared with game_bridge.

#pragma once

#include <cstddef>
#include <cstdint>

#include "version_db.h"

namespace tesruntime {

// Pattern syntax: "48 8B 05 ?? ?? ?? ?? 48 85 C0". First match in .text.
std::uintptr_t ScanSignature(const char* pattern);

// Stable ID, then signature. 0 when neither resolves; the caller must treat
// that as "do not hook".
std::uintptr_t Resolve(const char* debugName, std::uint64_t stableId,
                       const char* signature);

// The vtable of the class whose MSVC RTTI name is `rtti` (".?AVButtonEvent@@")
// in the game exe, found through its type descriptor and complete object
// locator: the same on every exe build. 0 when absent.
std::uintptr_t VtableNamed(const char* rtti);

// Swaps the virtual at byte `slotOffset` of `vtable` for `replacement`, when
// that slot holds `expected`. Returns the function it held, or null when
// either address is 0 or the slot holds anything else -- nothing is written.
//
// 🛑 A slot holding the wrong function is REFUSED: writing it would hand the
// engine our function for some unrelated virtual, which fails in a way no log
// would explain. A vtable steals no bytes, so no prologue hazard arises.
void* SwapVtableSlot(const char* debugName, std::uintptr_t vtable,
                     std::size_t slotOffset, std::uintptr_t expected,
                     void* replacement);

// A PlayerCharacter field's offset on the running build, given its offset on
// 1.6.x. 1.7 put 8 more bytes ahead of every PlayerCharacter field the
// runtimes read (0x588 through 0xbe5): the same engine functions read them 8
// later on 1.7.104, while Actor's own fields (0xb8, 0xc8, 0xcc, 0xf8) stay put.
// SE 1.5.97 reads each 8 earlier. VR has no single shift, so only the fields
// proven there resolve (the objective array and count, the jail faction, his
// own race, the serve flags); any other field is 0 on VR.
// See: docs/commentary/tes_runtime_journal.md#player-fields-move-on-17
// See: docs/reference/address_library_formats.md#pre-ae-tables
std::size_t PlayerField(std::size_t offset16);

// A PlayerCharacter virtual's slot on the running build, given its 1.6.x
// slot: VR has two more ahead of ServeTime (186 -> 188), PayCrimeGold (187)
// and AdvanceSkill (247), read off the code that calls each.
std::size_t PlayerSlot(std::size_t slot16);

// An Actor field's offset on the running build, given its offset on 1.6.x.
// AE grew TESObjectREFR from 0x98 to 0xA0 bytes, so on the pre-AE builds
// (SE 1.5.97, VR 1.4.15) every Actor field past it sits 8 lower: the Actor's
// MagicTarget is at 0xa0 on 1.6.1170 and 0x98 on both, read off
// Actor.HasMagicEffect (`lea rcx,[r8+0xa0]` / `[r8+0x98]`).
// See: docs/reference/address_library_formats.md#pre-ae-tables
std::size_t ActorField(std::size_t offset16);

// Whether the running build is Skyrim VR 1.4.15.
bool IsVr();

// Whether the running build predates AE: SE 1.5.97 or VR 1.4.15.
bool IsPreAe();

// Virtual call by INDEX into an engine object's vtable.
template <typename Fn>
Fn VCall(void* object, std::size_t slot) {
    void** vtable = *reinterpret_cast<void***>(object);
    return reinterpret_cast<Fn>(vtable[slot]);
}

// The field of type T at byte `offset` into an engine object.
template <typename T>
T& At(void* base, std::size_t offset) {
    return *reinterpret_cast<T*>(static_cast<char*>(base) + offset);
}

extern VersionDb g_versionDb;

}  // namespace tesruntime
