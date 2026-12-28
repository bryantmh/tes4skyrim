// LegacyRuntime's Fallout 3 / New Vegas part.
//
// Gun routing (guns.cpp): FO3/FNV guns get hand type 13 and the iGun* graph
// variables the patched humanoid graphs branch on, and the shot, reload key,
// ammo restriction, iron sights and gun parts ride on it (fire.cpp, zoom.cpp,
// parts.cpp). Terminals (terminal.cpp) and the Pip-Boy's armor (pipboy.cpp)
// read their own sidecars. Limb severing (sever.cpp) takes parts off any
// actor a Fallout weapon kills and keeps them off in the co-save.
// See: docs/commentary/asset_convert_falloutnv.md#dismemberment

#include <iterator>

#include "addresses.h"
#include "engine.h"
#include "gun_script.h"
#include "guns.h"
#include "ids_pre_ae.h"
#include "json.h"
#include "limbs.h"
#include "log.h"
#include "part.h"
#include "peers.h"
#include "gun_pair_ammo.h"
#include "pipboy.h"
#include "settings.h"
#include "sever.h"
#include "shot_ray.h"
#include "sleeping_items.h"
#include "terminal.h"

namespace tesruntime {

namespace {

bool g_gunsInstalled = false;
bool g_sleevesInstalled = false;
bool g_severInstalled = false;
bool g_itemsInstalled = false;
SKSEMessagingInterface* g_messaging = nullptr;

void AddPreAe(std::uint32_t runtime) {
    g_versionDb.LoadPreAe(runtime, pre_ae::kTables, std::size(pre_ae::kTables));
}

void Load(const PartStart& start) {
    g_messaging = start.messaging;
    g_gunsInstalled = start.engine && InstallGuns();
    g_sleevesInstalled = start.engine && InstallPipBoySleeves();
    g_severInstalled = start.engine && InstallSevering();
    g_itemsInstalled = start.engine && FalloutInstalled() && InstallSleepingItems();
    fallout::LoadTerminals();
    PeerCalls().pickTerminal = fallout::TestPick;
    Log("hooks: gun routing %s, Pip-Boy sleeves %s, limb severing %s, loose items asleep one by one %s",
        g_gunsInstalled ? "installed" : "NOT installed", g_sleevesInstalled ? "installed" : "NOT installed",
        g_severInstalled ? "installed" : "NOT installed", g_itemsInstalled ? "installed" : "NOT installed");
}

void SeverLoaded(bool) {
    if (g_severInstalled) SeverReapplyAll();
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    if (g_gunsInstalled) {
        ResolveGunForms();
        InstallShotRay();
        InstallGunScripts(g_messaging);
        InstallPairAmmo();
    }
    if (g_sleevesInstalled) ResolvePipBoyForms();
    if (g_severInstalled) {
        ResolveSeverForms();
        limbs::Install();
    }
    Log("hooks: terminal screen %s",
        fallout::InstallTerminals(g_messaging) ? "installed" : "NOT installed");
}

}  // namespace

// Only a converted Fallout game ships body parts.
int FalloutInstalled() {
    static bool found = false;
    static const bool read = [] {
        ForEachSidecar("bodyparts.json", [](const std::string&, const Json&) { found = true; });
        return true;
    }();
    return read && found;
}

const Part& FalloutPart() {
    static const Part part = [] {
        Part p;
        p.name = "Fallout";
        p.addPreAe = AddPreAe;
        p.load = Load;
        p.message = OnMessage;
        p.save = [](SKSESerializationInterface* intfc) {
            SeverSave(intfc);
            PairAmmoSave(intfc);
        };
        p.loadRecord = [](SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                          const std::string& body) {
            return PairAmmoLoadRecord(intfc, type, body) || SeverLoadRecord(intfc, type, version, body);
        };
        p.loaded = [](bool success) {
            SeverLoaded(success);
            limbs::Loaded();
        };
        p.revert = [] {
            SeverRevert();
            limbs::Forget();
            PairAmmoRevert();
        };
        return p;
    }();
    return part;
}

}  // namespace tesruntime
