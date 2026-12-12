// Runtime address resolution.
//
// Two independent mechanisms, tried in order:
//   1. Address Library (versionlib-<ver>.bin) stable ID -> RVA. Authoritative
//      and already deployed in this install for 1.6.1170.
//   2. Signature scan of .text. Survives a game update that ships before a new
//      versionlib does.
//
// Nothing here hardcodes an RVA. A wrong address in a plugin does not fail
// loudly -- it reads plausible garbage, which is the worst outcome for a tool
// whose entire job is to be trusted about what the engine decided.

#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "version_db.h"

namespace bridge {

// The Address Library reader and the pre-AE tables, shared with the runtimes
// (tes_runtime/common/version_db.h).
using tesruntime::ModuleBase;
using tesruntime::TextRange;
using tesruntime::VersionDb;

// Byte-pattern scanner over the main module's .text.
// Pattern syntax: "48 8B 05 ?? ?? ?? ?? 48 85 C0"
std::uintptr_t ScanSignature(const char* pattern);

// Every match, up to maxMatches. For patterns that occur once per call site
// (e.g. an inlined check repeated across many handlers), where the point is a
// CONSENSUS over the operands rather than a single address.
std::vector<std::uintptr_t> ScanSignatureAll(const char* pattern,
                                             std::size_t maxMatches);

// Resolves an Address Library stable id against the loaded database. Exposed
// so a probe can name engine functions by id from Python, without the plugin
// needing a hardcoded entry for every address someone wants to look at.
std::uintptr_t ResolveStableId(std::uint64_t id);

// Resolve by stable ID, falling back to a signature. Returns 0 if both fail;
// callers must treat 0 as "capability unavailable" and report E_UNSUPPORTED
// rather than calling through it.
std::uintptr_t Resolve(const char* debugName,
                       std::uint64_t stableId,
                       const char* signature = nullptr);

// Everything the bridge calls into. Populated once at DataLoaded.
struct GameAddresses {
    // Console command execution. We drive the console's own executor, which
    // builds the compiler/buffer/script internally, so the plugin never has to
    // match a ScriptBuffer layout.
    std::uintptr_t consoleExecute    = 0;   // id 21954
    std::uintptr_t compileAndRun     = 0;   // id 21964 (inner step; unused by default)

    // Script object construction.
    std::uintptr_t consolePrint      = 0;   // id 51105 (output capture)
    std::uintptr_t papyrusLoggerVtable = 0;  // id 216736 (VM output capture)
    std::uintptr_t scriptVtable      = 0;   // id 191694
    std::uintptr_t scriptCtor        = 0;   // id 21874 (1170: signature only)
    std::uintptr_t scriptSetText     = 0;   // id 21883
    std::uintptr_t scriptDtor        = 0;
    std::uintptr_t memAlloc          = 0;   // id 68115
    std::uintptr_t memoryManager     = 0;   // id 400188, MemAlloc's `this`

    // Form lookup.
    std::uintptr_t lookupFormByID    = 0;

    // Asset caches, for hot reload.
    std::uintptr_t modelDb           = 0;

    bool Init(std::uint32_t runtimeVersion);

    // Which optional capabilities resolved. Reported by the `capabilities`
    // command so the client can degrade gracefully instead of guessing.
    std::vector<std::string> missing;
};

extern GameAddresses g_addr;
extern VersionDb     g_versionDb;

}  // namespace bridge
