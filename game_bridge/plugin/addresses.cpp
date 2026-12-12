#include "addresses.h"

#include <windows.h>
#include <psapi.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>

#include "ids.h"
#include "ids_pre_ae.h"
#include "log.h"

namespace bridge {

GameAddresses g_addr;
VersionDb     g_versionDb;

// ------------------------------------------------------------- signatures ----

std::vector<std::uintptr_t> ScanSignatureAll(const char* pattern,
                                             std::size_t maxMatches) {
    std::vector<std::uintptr_t> out;
    std::vector<int> bytes;  // -1 == wildcard
    for (const char* p = pattern; *p;) {
        if (*p == ' ') { ++p; continue; }
        if (*p == '?') { bytes.push_back(-1); while (*p == '?') ++p; continue; }
        bytes.push_back(static_cast<int>(std::strtoul(p, nullptr, 16)));
        while (*p && *p != ' ') ++p;
    }
    if (bytes.empty()) return out;

    std::uintptr_t begin = 0, end = 0;
    if (!TextRange(begin, end)) return out;

    const size_t n = bytes.size();
    for (std::uintptr_t a = begin; a + n <= end; ++a) {
        const auto* m = reinterpret_cast<const std::uint8_t*>(a);
        bool hit = true;
        for (size_t i = 0; i < n; ++i) {
            if (bytes[i] >= 0 && m[i] != static_cast<std::uint8_t>(bytes[i])) { hit = false; break; }
        }
        if (hit) {
            out.push_back(a);
            if (out.size() >= maxMatches) break;
        }
    }
    return out;
}

std::uintptr_t ScanSignature(const char* pattern) {
    const auto all = ScanSignatureAll(pattern, 1);
    return all.empty() ? 0 : all.front();
}

std::uintptr_t ResolveStableId(std::uint64_t id) {
    if (!id || !g_versionDb.loaded()) return 0;
    return g_versionDb.Get(id);
}

std::uintptr_t Resolve(const char* debugName, std::uint64_t stableId, const char* signature) {
    std::uintptr_t a = 0;
    if (stableId && g_versionDb.loaded()) a = g_versionDb.Get(stableId);
    if (!a && signature) a = ScanSignature(signature);
    if (!a) g_addr.missing.emplace_back(debugName);
    return a;
}

bool GameAddresses::Init(std::uint32_t runtimeVersion) {
    missing.clear();

    if (!g_versionDb.Load(runtimeVersion) &&
        !g_versionDb.LoadPreAe(runtimeVersion, tesruntime::pre_ae::kTables, std::size(tesruntime::pre_ae::kTables))) {
        Log("addresses: no Address Library database for this runtime; "
            "falling back to signature scans only");
    } else {
        Log("addresses: loaded %s (%zu entries)",
            g_versionDb.path().c_str(), g_versionDb.count());
    }

    consoleExecute = Resolve("ConsoleExecute", ids::kConsoleExecute, ids::kSigConsoleExecute);
    compileAndRun  = Resolve("CompileAndRun",  ids::kCompileAndRun,  ids::kSigCompileAndRun);
    scriptSetText  = Resolve("Script::SetText", ids::kScriptSetText, nullptr);
    memAlloc       = Resolve("MemAlloc",       ids::kMemAlloc,       nullptr);
    memoryManager  = Resolve("MemoryManager",  ids::kMemoryManager,  nullptr);

    // Without this, a ref-targeted command silently runs against NO target --
    // it reports success and does nothing (see ids.h). That is the difference
    // between moving a quest's real reference and moving nothing at all.
    lookupFormByID = Resolve("TESForm::LookupByID", ids::kLookupFormByID, nullptr);

    // Stable ID 21874 is absent from the 1.6.1170 database, so this normally
    // resolves through its signature. Calling the real constructor is required:
    // it runs a base-class ctor and writes non-zero fields that a memset cannot
    // reproduce (see ids.h).
    scriptCtor     = Resolve("Script::ctor",   ids::kScriptCtor,     ids::kSigScriptCtor);

    // Console output capture. Not part of `core`: without it commands still
    // run, they just cannot be read back.
    consolePrint   = Resolve("Console::Print", ids::kConsolePrint, ids::kSigConsolePrint);
    papyrusLoggerVtable = Resolve("Papyrus Logger vtable", ids::kPapyrusLoggerVtable, nullptr);

    // A data address, not code -- signature scanning does not apply.
    scriptVtable   = Resolve("Script::vtable", ids::kScriptVtable,   nullptr);

    for (const auto& m : missing) Log("addresses: UNRESOLVED %s", m.c_str());

    // Console execution is the bridge's core capability. Everything else can
    // degrade to a reported E_UNSUPPORTED, but without these four the plugin
    // has nothing useful to offer, so say so loudly rather than half-loading.
    const bool core =
        consoleExecute && scriptSetText && memAlloc && memoryManager && scriptVtable && scriptCtor;
    Log("addresses: core console capability %s", core ? "OK" : "UNAVAILABLE");
    return core;
}

}  // namespace bridge
