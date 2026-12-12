#include "addresses.h"

#include <windows.h>

#include <cstdlib>
#include <cstring>
#include <utility>
#include <vector>

#include "log.h"

namespace tesruntime {

VersionDb g_versionDb;

std::size_t PlayerField(std::size_t offset16) {
    constexpr std::uint32_t kRuntime17 = 0x01070000u;
    constexpr std::uint32_t kRuntimeAe = 0x01060000u;
    constexpr std::size_t kShift = 8;
    // VR's PlayerCharacter has no single shift: each field the runtimes read, as VR's own code reads it.
    constexpr std::pair<std::size_t, std::size_t> kVrFields[] = {
        {0x588, 0xb70}, {0x598, 0xb80}, {0x720, 0xd10}, {0xbe5, 0x12d5}};
    const std::uint32_t runtime = g_versionDb.runtime();
    if (runtime >= kRuntime17) return offset16 + kShift;
    if (runtime >= kRuntimeAe) return offset16;
    if (!IsVr()) return offset16 - kShift;
    for (const auto& field : kVrFields) {
        if (field.first == offset16) return field.second;
    }
    return 0;
}

std::size_t PlayerSlot(std::size_t slot16) {
    constexpr std::size_t kVrExtraSlots = 2;
    return IsVr() ? slot16 + kVrExtraSlots : slot16;
}

std::size_t ActorField(std::size_t offset16) {
    constexpr std::size_t kRefGrowth = 8;
    return IsPreAe() ? offset16 - kRefGrowth : offset16;
}

bool IsPreAe() {
    constexpr std::uint32_t kRuntimeAe = 0x01060000u;
    return g_versionDb.runtime() < kRuntimeAe;
}

// SKSEVR 2.0.12 reports 1.4.15 as 010400F1: the low nibble is not compared.
bool IsVr() {
    constexpr std::uint32_t kRuntimeVr = 0x010400F0u;
    return (g_versionDb.runtime() & ~0xFu) == kRuntimeVr;
}


// ------------------------------------------------------------- signatures ----

namespace {

std::uintptr_t ScanOne(const char* pattern, const char* stop) {
    std::vector<int> bytes;  // -1 == wildcard
    for (const char* p = pattern; p < stop && *p;) {
        if (*p == ' ') { ++p; continue; }
        if (*p == '?') { bytes.push_back(-1); while (*p == '?') ++p; continue; }
        bytes.push_back(static_cast<int>(std::strtoul(p, nullptr, 16)));
        while (p < stop && *p && *p != ' ') ++p;
    }
    if (bytes.empty()) return 0;
    std::uintptr_t begin = 0, end = 0;
    if (!TextRange(begin, end)) return 0;
    const size_t n = bytes.size();
    for (std::uintptr_t a = begin; a + n <= end; ++a) {
        const auto* m = reinterpret_cast<const std::uint8_t*>(a);
        bool hit = true;
        for (size_t i = 0; i < n; ++i) {
            if (bytes[i] >= 0 && m[i] != static_cast<std::uint8_t>(bytes[i])) { hit = false; break; }
        }
        if (hit) return a;
    }
    return 0;
}

}  // namespace

std::uintptr_t ScanSignature(const char* pattern) {
    for (const char* p = pattern; p && *p;) {
        const char* bar = std::strchr(p, '|');
        const char* stop = bar ? bar : p + std::strlen(p);
        if (const std::uintptr_t a = ScanOne(p, stop)) return a;
        p = bar ? bar + 1 : stop;
    }
    return 0;
}

std::uintptr_t Resolve(const char* debugName, std::uint64_t stableId,
                       const char* signature) {
    std::uintptr_t a = 0;
    if (stableId && g_versionDb.loaded()) a = g_versionDb.Get(stableId);
    const char* how = "versionlib";
    if (!a && signature) { a = ScanSignature(signature); how = "signature"; }
    if (!a) Log("addresses: UNRESOLVED %s (id %llu)", debugName,
                static_cast<unsigned long long>(stableId));
    else Log("addresses: %s = %p (%s)", debugName,
             reinterpret_cast<void*>(a), how);
    return a;
}

void* SwapVtableSlot(const char* debugName, std::uintptr_t vtable,
                     std::size_t slotOffset, std::uintptr_t expected,
                     void* replacement) {
    if (!vtable || !expected) {
        Log("addresses: %s -- address unresolved, NOT hooked", debugName);
        return nullptr;
    }
    auto* slot = reinterpret_cast<void**>(vtable + slotOffset);
    if (*slot != reinterpret_cast<void*>(expected)) {
        Log("addresses: %s slot holds %p, expected %p -- REFUSING", debugName,
            *slot, reinterpret_cast<void*>(expected));
        return nullptr;
    }
    DWORD old = 0;
    if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old)) {
        Log("addresses: %s -- could not unprotect, NOT hooked", debugName);
        return nullptr;
    }
    void* original = *slot;
    *slot = replacement;
    VirtualProtect(slot, sizeof(void*), old, &old);
    return original;
}

}  // namespace tesruntime
