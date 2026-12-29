// See test_path_queue.h.

#include "test_path_queue.h"

#include <windows.h>

#include <cfloat>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <vector>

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

// The path job (1.6.1170 vtable 0x1a418a8): its deleting destructor, its run (0x11d7cd0), the lock word the thread
// pool sets when it takes the job and clears once the run is over, and the count of references to the job.
constexpr std::uint64_t kPathJobVtable = 245933, kPathJobRun = 91414;
constexpr std::size_t kRunSlot = 0x10, kOffPoolLock = 0x1c, kOffJobRefs = 0x28;

using RunJobFn = void (*)(std::uint8_t* job);
using DeleteJobFn = void* (*)(std::uint8_t* job, std::uint32_t freeIt);
RunJobFn g_runJob = nullptr;
std::mutex g_doneLock;
std::vector<std::uint8_t*> g_doneJobs;

volatile LONG* JobWord(std::uint8_t* job, std::size_t at) { return reinterpret_cast<volatile LONG*>(job + at); }

// Deletes the finished jobs the pool has let go of.
void DeleteDoneJobs() {
    const std::lock_guard<std::mutex> hold(g_doneLock);
    for (std::size_t i = g_doneJobs.size(); i-- > 0;) {
        std::uint8_t* job = g_doneJobs[i];
        if (InterlockedCompareExchange(JobWord(job, kOffPoolLock), 0, 0) != 0) continue;
        g_doneJobs.erase(g_doneJobs.begin() + static_cast<std::ptrdiff_t>(i));
        (*reinterpret_cast<DeleteJobFn**>(job))[0](job, 1);
    }
}

// Runs a path job with a reference of its own, so that the job never deletes itself inside its run.
void RunJob(std::uint8_t* job) {
    DeleteDoneJobs();
    InterlockedIncrement(JobWord(job, kOffJobRefs));
    g_runJob(job);
    if (InterlockedDecrement(JobWord(job, kOffJobRefs)) != 0) return;
    const std::lock_guard<std::mutex> hold(g_doneLock);
    g_doneJobs.push_back(job);
    Log("test: a path job outlived its collector; deleted after its run");
}

}  // namespace

void InstallPathJobGuard() {
    const std::uintptr_t vtable = Resolve("path job vtable", kPathJobVtable, nullptr);
    const std::uintptr_t run = Resolve("path job run", kPathJobRun, nullptr);
    g_runJob = reinterpret_cast<RunJobFn>(run);
    const bool on = SwapVtableSlot("path job run", vtable, kRunSlot, run, reinterpret_cast<void*>(&RunJob));
    Log("test: path job guard %s", on ? "on" : "NOT on");
}

void InstallPathQueueLimit() {
    const std::uintptr_t submit = Resolve("submit path", kSubmitPath, nullptr);
    const std::uintptr_t target = Resolve("queue path", kQueuePath, nullptr);
    const std::uintptr_t call = submit && target ? FindCallTo(submit, kSubmitScan, target) : 0;
    g_queuePath = reinterpret_cast<QueuePathFn>(target);
    const bool ok = call && PatchCall(call, reinterpret_cast<void*>(&QueuePath), "path queue");
    Log("test: wanderers' path requests %s", ok ? "keep to Skyrim's limit" : "are not limited -- NOT hooked");
}

}  // namespace tesruntime
