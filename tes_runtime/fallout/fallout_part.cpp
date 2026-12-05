// LegacyRuntime's Fallout 3 / New Vegas part.
//
// Gun routing (guns.cpp): FO3/FNV guns get hand type 13 and the iGun* graph
// variables the patched humanoid graphs branch on, and the shot, reload key,
// ammo restriction, iron sights and gun parts ride on it (fire.cpp, zoom.cpp,
// parts.cpp). Terminals (terminal.cpp) and the Pip-Boy's armor (pipboy.cpp)
// read their own sidecars.
//
// Limb severing (sever.cpp) is compiled but DORMANT: it has never worked in
// game, so nothing here installs its hooks or its co-save.
// See: docs/commentary/asset_convert_falloutnv.md#dismemberment

#include <iterator>

#include "addresses.h"
#include "guns.h"
#include "ids_pre_ae.h"
#include "log.h"
#include "part.h"
#include "peers.h"
#include "pipboy.h"
#include "terminal.h"

namespace tesruntime {

namespace {

bool g_gunsInstalled = false;
bool g_sleevesInstalled = false;
SKSEMessagingInterface* g_messaging = nullptr;

void AddPreAe(std::uint32_t runtime) {
    g_versionDb.LoadPreAe(runtime, pre_ae::kTables, std::size(pre_ae::kTables));
}

void Load(const PartStart& start) {
    g_messaging = start.messaging;
    g_gunsInstalled = start.engine && InstallGuns();
    g_sleevesInstalled = start.engine && InstallPipBoySleeves();
    fallout::LoadTerminals();
    PeerCalls().pickTerminal = fallout::TestPick;
    Log("hooks: gun routing %s, Pip-Boy sleeves %s", g_gunsInstalled ? "installed" : "NOT installed",
        g_sleevesInstalled ? "installed" : "NOT installed");
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    if (g_gunsInstalled) ResolveGunForms();
    if (g_sleevesInstalled) ResolvePipBoyForms();
    Log("hooks: terminal screen %s",
        fallout::InstallTerminals(g_messaging) ? "installed" : "NOT installed");
}

}  // namespace

const Part& FalloutPart() {
    static const Part part = [] {
        Part p;
        p.name = "Fallout";
        p.addPreAe = AddPreAe;
        p.load = Load;
        p.message = OnMessage;
        return p;
    }();
    return part;
}

}  // namespace tesruntime
