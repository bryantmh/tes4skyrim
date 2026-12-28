// See test_path_queue.h.

#include "test_path_queue.h"

#include <cfloat>
#include <cstddef>
#include <cstdint>

#include "addresses.h"
#include "hook.h"
#include "log.h"

namespace tesruntime {

namespace {

// The function that submits a path build and the one it queues it with, which returns false for a refused one.
constexpr std::uint64_t kSubmitPath = 91394, kQueuePath = 91428;
constexpr std::size_t kSubmitScan = 0x200;
// The queue's hash map of requests: its size and how much of it is free.
constexpr std::size_t kOffSize = 0x10a4, kOffFree = 0x10a8;
// The x of a request's goal: FLT_MAX for a wanderer's, which names none.
constexpr std::size_t kOffGoal = 0x58;
// iMaxQueuedPathingRequests:Pathfinding as Skyrim ships it; the test runs raise it for everyone.
constexpr std::uint32_t kSkyrimLimit = 50;

using QueuePathFn = bool (*)(std::uint8_t* queue, std::uint8_t** request, void* out);
QueuePathFn g_queuePath = nullptr;

bool QueuePath(std::uint8_t* queue, std::uint8_t** request, void* out) {
    const auto count = [queue](std::size_t at) { return *reinterpret_cast<const std::uint32_t*>(queue + at); };
    const bool wanders = *reinterpret_cast<const float*>(*request + kOffGoal) >= FLT_MAX;
    if (wanders && count(kOffSize) - count(kOffFree) >= kSkyrimLimit) return false;
    return g_queuePath(queue, request, out);
}

}  // namespace

void InstallPathQueueLimit() {
    const std::uintptr_t submit = Resolve("submit path", kSubmitPath, nullptr);
    const std::uintptr_t target = Resolve("queue path", kQueuePath, nullptr);
    const std::uintptr_t call = submit && target ? FindCallTo(submit, kSubmitScan, target) : 0;
    g_queuePath = reinterpret_cast<QueuePathFn>(target);
    const bool ok = call && PatchCall(call, reinterpret_cast<void*>(&QueuePath), "path queue");
    Log("test: wanderers' path requests %s", ok ? "keep to Skyrim's limit" : "are not limited -- NOT hooked");
}

}  // namespace tesruntime
