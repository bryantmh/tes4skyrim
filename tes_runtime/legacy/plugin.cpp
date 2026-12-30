// LegacyRuntime.dll -- the SKSE plugin for everything a converted Oblivion,
// Morrowind or Fallout game needs from the engine: the shared part
// (tes/), the Fallout part (fallout/) and the Morrowind part
// (morrowind/plugin/). Each part installs only what a loaded plugin's
// sidecars ask for.
//
// It replaced TESRuntime.dll, FalloutRuntime.dll and MorrowindRuntime.dll. It
// links vendored GPL-3.0 OpenMW code, so the binary is GPL-3.0; the MIT
// sources in common/ and fallout/ stay MIT.
// See: tes_runtime/README.md#for-developers

#include <windows.h>

#include <string>
#include <type_traits>
#include <vector>

#include "addresses.h"
#include "chargen_menu.h"
#include "engine.h"
#include "karma_notice.h"
#include "log.h"
#include "menu_style.h"
#include "movement_queue.h"
#include "old_cosave.h"
#include "part.h"
#include "paths.h"
#include "peers.h"
#include "radiation.h"
#include "radio.h"
#include "radio_talk.h"
#include "settings.h"
#include "skse_abi.h"

namespace tesruntime {

namespace {

constexpr UInt32 kPluginVersion = 2;

// The id TESRuntime saved its journal records under, read back from the file
// of a save made before LegacyRuntime (old_cosave.h).
constexpr UInt32 kOldTesId = 'TES4';

// The save kMessage_PreLoadGame named: the one a co-save load reads.
std::string g_saveName;

const std::vector<const Part*>& Parts() {
    static const std::vector<const Part*> parts = {&TesPart(), &FalloutPart(), &MorrowindPart(),
                                                &ConditionPart(), &SpellmakingPart(), &LockSpellsPart(),
                                                &QuestMarkersPart(), &PlayerVoicePart(), &BattleMusicPart(),
                                                &WorldMapPart()};
    return parts;
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (!msg) return;
    if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) {
        MakeDeferredFixedStrings();
        ReadLandLooks();
    }
    if (msg->type == SKSEMessagingInterface::kMessage_PreLoadGame && msg->data) {
        g_saveName.assign(static_cast<const char*>(msg->data), msg->dataLen);
    }
    for (const Part* part : Parts()) {
        if (part->message) part->message(msg);
    }
}

bool CaptureVm(void* vm) {
    g_api.vm = vm;
    MakeDeferredFixedStrings();
    Log("papyrus: VM %p", vm);
    for (const Part* part : Parts()) {
        if (part->vm) part->vm(vm);
    }
    return true;
}

void OnSave(SKSESerializationInterface* intfc) {
    for (const Part* part : Parts()) {
        if (part->save) part->save(intfc);
    }
}

// Hands a record to the part whose type it is; which part took it, or -1.
int Route(SKSESerializationInterface* intfc, const CoSaveRecord& record) {
    for (std::size_t i = 0; i < Parts().size(); ++i) {
        const Part* part = Parts()[i];
        if (part->loadRecord && part->loadRecord(intfc, record.type, record.version, record.body)) {
            return static_cast<int>(i);
        }
    }
    Log("cosave: skipped record %08X v%u (%zu bytes)", record.type, record.version, record.body.size());
    return -1;
}

// A save made before LegacyRuntime holds the shared part's records under
// TESRuntime's id, which SKSE hands no one: they are read from the file.
// See: docs/reference/tes_runtime_fragments.md#old-co-saves
void OnLoad(SKSESerializationInterface* intfc) {
    std::vector<bool> took(Parts().size(), false);
    UInt32 type = 0, version = 0, length = 0;
    while (intfc->GetNextRecordInfo(&type, &version, &length)) {
        CoSaveRecord record{type, version, std::string(length, '\0')};
        record.body.resize(length ? intfc->ReadRecordData(record.body.data(), length) : 0);
        const int part = Route(intfc, record);
        if (part >= 0) took[part] = true;
    }
    if (!took[0]) {
        for (const CoSaveRecord& record : ReadOldCoSave(g_saveName, kOldTesId)) {
            const int part = Route(intfc, record);
            if (part >= 0) took[part] = true;
        }
    }
    for (std::size_t i = 0; i < Parts().size(); ++i) {
        if (Parts()[i]->loaded) Parts()[i]->loaded(took[i]);
    }
}

void OnRevert(SKSESerializationInterface*) {
    mw::QuietRadios();
    for (const Part* part : Parts()) {
        if (part->revert) part->revert();
    }
}

// An old runtime DLL still installed would hook what LegacyRuntime hooks, so
// LegacyRuntime stays off until it is removed and the old one keeps working.
bool OldRuntimeInstalled() {
    bool found = false;
    for (const char* old : kOldRuntimes) {
        const std::string dll = PluginsDir() + old + ".dll";
        if (GetFileAttributesA(dll.c_str()) == INVALID_FILE_ATTRIBUTES) continue;
        Log("OFF: %s is still installed; it is replaced by LegacyRuntime.dll -- delete it, or reinstall the "
            "runtime mod", dll.c_str());
        found = true;
    }
    return found;
}

void QueryInterfaces(const SKSEInterface* skse) {
    const PluginHandle handle = skse->GetPluginHandle();
    auto* msg = static_cast<SKSEMessagingInterface*>(skse->QueryInterface(kInterface_Messaging));
    if (msg) msg->RegisterListener(handle, "SKSE", OnMessage);
    auto* papyrus = static_cast<SKSEPapyrusInterface*>(skse->QueryInterface(kInterface_Papyrus));
    if (papyrus) papyrus->Register(CaptureVm);
    g_api.task = static_cast<SKSETaskInterface*>(skse->QueryInterface(kInterface_Task));
    auto* ser = static_cast<SKSESerializationInterface*>(skse->QueryInterface(kInterface_Serialization));
    if (ser) {
        ser->SetUniqueID(handle, kRuntimeCoSaveId);
        ser->SetSaveCallback(handle, OnSave);
        ser->SetLoadCallback(handle, OnLoad);
        ser->SetRevertCallback(handle, OnRevert);
    }
    Log("interfaces: messaging %s, papyrus %s, task %s, serialization %s", msg ? "ok" : "MISSING",
        papyrus ? "ok" : "MISSING", g_api.task ? "ok" : "MISSING", ser ? "ok" : "MISSING");
}

void LoadAddresses(std::uint32_t runtime) {
    if (!g_versionDb.Load(runtime)) {
        for (const Part* part : Parts()) {
            if (part->addPreAe) part->addPreAe(runtime);
        }
    }
    if (g_versionDb.loaded()) {
        Log("addresses: loaded %s (%zu entries)", g_versionDb.path().c_str(), g_versionDb.count());
    } else {
        Log("addresses: no Address Library database or pre-AE table for this runtime; "
            "falling back to signature scans only");
    }
}

}  // namespace

}  // namespace tesruntime

extern "C" {

// MUST stay a static aggregate: SKSE reads it with
// LOAD_LIBRARY_AS_IMAGE_RESOURCE and runs no initializers, so an initializer
// here lands the export in .pdata and SKSE reads unwind entries as version
// fields (project_skse_version_data_static_init).
__declspec(dllexport) SKSEPluginVersionData SKSEPlugin_Version = {
    SKSEPluginVersionData::kVersion,       // dataVersion
    tesruntime::kPluginVersion,            // pluginVersion
    "LegacyRuntime",                       // name[256]
    "TESConversion",                       // author[256]
    "",                                    // supportEmail[252]
    0,                                     // versionIndependenceEx
    SKSEPluginVersionData::kVersionIndependent_AddressLibraryPostAE |
        SKSEPluginVersionData::kVersionIndependent_Signatures |
        SKSEPluginVersionData::kVersionIndependent_StructsPost629,
    {0},                                   // compatibleVersions
    0,                                     // seVersionRequired
};

static_assert(std::is_trivially_copyable<SKSEPluginVersionData>::value,
              "SKSEPlugin_Version must stay a POD written straight into .data");

// The pre-AE discovery path: SKSE 2.0.x (runtime 1.5.97) and SKSEVR call this
// instead of reading the version struct. Both exports coexist.
__declspec(dllexport) bool SKSEPlugin_Query(const SKSEInterface* skse, PluginInfo* info) {
    info->infoVersion = PluginInfo::kInfoVersion;
    info->name = SKSEPlugin_Version.name;
    info->version = tesruntime::kPluginVersion;
    return skse && !skse->isEditor;
}

__declspec(dllexport) bool SKSEPlugin_Load(const SKSEInterface* skse) {
    using namespace tesruntime;
    SetPluginName(SKSEPlugin_Version.name);
    OpenLog();
    Log("LegacyRuntime %u loading (runtime %08X, SKSE %08X)", kPluginVersion, skse->runtimeVersion,
        skse->skseVersion);
    if (OldRuntimeInstalled()) return true;
    PartStart start;
    start.skse = skse;
    LoadAddresses(skse->runtimeVersion);
    QueryInterfaces(skse);
    start.messaging = static_cast<SKSEMessagingInterface*>(skse->QueryInterface(kInterface_Messaging));
    start.engine = ResolveEngine();
    DeferFixedStrings();
    InstallMenuStyle();
    PeerCalls().karmaNotice = ShowKarmaNotice;
    PeerCalls().karmaNoticeTick = TickKarmaNotice;
    for (const Part* part : Parts()) {
        Log("part: %s", part->name);
        part->load(start);
    }
    mw::StartRadiation(start.messaging);
    mw::StartRadio(start.messaging);
    InstallMovementQueue();
    Log("settings: MCM events %s", InstallSettingsEvents(start.messaging) ? "installed" : "NOT installed");
    Log("chargen: opening events %s", mw::InstallChargenEvents(start.messaging) ? "installed" : "NOT installed");
    return true;
}

}  // extern "C"
