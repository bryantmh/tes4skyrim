// LegacyRuntime's Morrowind part: Morrowind's dialogue, topics, journal and
// scripts in Skyrim, and the character sheet, custom skills and karma it
// still holds for the other converted games.
// See: docs/commentary/morrowind_runtime.md#licensing

#include <iterator>
#include <string>

#include "activation.h"
#include "actor_stats.h"
#include "addresses.h"
#include "conversation.h"
#include "conversation_modal.h"
#include "cosave.h"
#include "custom_skills.h"
#include "dialogue_state.h"
#include "game_calls.h"
#include "game_calls_internal.h"
#include "journal_stats.h"
#include "ids_pre_ae.h"
#include "log.h"
#include "main_thread.h"
#include "menu.h"
#include "npc_anim.h"
#include "object_tick.h"
#include "part.h"
#include "paths.h"
#include "player_openers.h"
#include "peers.h"
#include "perk_calls.h"
#include "perk_powers.h"
#include "past_follower.h"
#include "player_strike.h"
#include "redguard_look.h"
#include "redguard_motion.h"
#include "redguard_rope.h"
#include "script_tables.h"
#include "skyrim_persuasion.h"
#include "stats_sheet.h"
#include "store.h"
#include "topic_events.h"
#include "movie_skip.h"
#include "traps.h"

namespace tesruntime::mw {

namespace {

SKSEMessagingInterface* g_messaging = nullptr;

// The sidecars are only readable once the engine knows its own data path, so
// the store loads on kMessage_DataLoaded rather than at plugin load.
void OnDataLoaded() {
    SetSidecarLoadedCheck(SidecarPluginLoaded);
    const StoreStats stats = LoadStore();
    Log("store: %zu topics, %zu responses, %zu scripts from %zu sidecar(s)",
        stats.topics, stats.infos, stats.scripts, stats.files);
    if (!stats.files) {
        Log("store: no sidecar found -- no Morrowind dialogue will be offered, "
            "and every activation falls through to vanilla");
    }
    const std::size_t actors = LoadActorIndex();
    Log("activation: %zu actor(s) indexed", actors);
    LoadNpcAnims(SidecarDir());
    // After the actor index, which is what resolves each plugin's live slot.
    BindInstances();
    // The MenuManager singleton only exists once the game is up, so the menu
    // registers here rather than at plugin load.
    Log("menu: install %s", InstallMenu() ? "ok" : "FAILED");
    Log("menu: list modal install %s", InstallListModal() ? "ok" : "FAILED");
    InstallConversation();
    Log("topic: TES4 AddTopic listener %s",
        InstallTopicEvents(g_messaging) ? "ok" : "FAILED");
    Log("persuasion: Skyrim-dialogue listener %s",
        InstallSkyrimPersuasion(g_messaging) ? "ok" : "FAILED");
    InstallGameCalls();
    Log("rope: Redguard ropes %s", redguard::InstallRopes(g_messaging) ? "listening" : "NOT listening");
    Log("redguard motion: %s", redguard::InstallMotion(g_messaging) ? "listening" : "NOT listening");
    Log("redguard look: %s", redguard::InstallLook(g_messaging) ? "listening" : "NOT listening");
    Log("movies: hold to skip %s", InstallMovieSkip() ? "ready" : "MISSING; a movie plays to its end");
    LoadOpeners();
    InstallActivation();
    InstallTraps(g_messaging);
    // Only a converted game with attributes -- one whose sidecar staged its
    // skills, Morrowind or TES4 -- has attributes to show or raise; a Fallout
    // game's custom skills need the sheet too.
    Log("sheet: %zu skill row(s) staged, custom skills %s", SkillCount(),
        AnyCustomSkillDefined() ? "defined" : "none");
    if (SkillCount() || AnyCustomSkillDefined()) InstallCharacterSheet();
    InstallJournalStats();
    StartObjectTick();
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type == SKSEMessagingInterface::kMessage_NewGame) {
        RevertState();
    } else if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded) {
        OnDataLoaded();
    }
}

// SKSE hands the Papyrus VM over before kMessage_DataLoaded, which is what
// lets the actor index resolve each plugin's live load-order position.
void CaptureVm(void* vm) { SetPapyrusVm(vm); }

void AddPreAe(std::uint32_t runtime) {
    g_versionDb.LoadPreAe(runtime, pre_ae::kTables, std::size(pre_ae::kTables));
}

// A use of custom skill `skill`: the experience is the engine game setting
// `setting`'s value (Skyrim's own for the nearest action, e.g.
// fSkillUsageLockPickHard for a hard hack). Paid on the game thread.
// See: docs/commentary/tes_runtime_custom_skills.md#design
bool CustomSkillUse(const char* skill, const char* setting) {
    CustomSkill custom;
    if (!skill || !setting || !CustomSkillByKey(skill, &custom)) return false;
    const std::string name = setting;
    return RunOnGameThread([custom, name]() {
        const auto gameFloat = Hooks().gameFloat;
        UseCustomSkill(custom, gameFloat ? gameFloat(name.c_str(), 0.0f) : 0.0f);
    });
}

// What the other parts call here (peers.h), each read from Hooks() when
// called, since the hooks install on kMessage_DataLoaded.
void FillPeers() {
    Peers& peers = PeerCalls();
    Hooks().playerPress = [](const std::string& controls, bool down) {
        const auto press = PeerCalls().press;
        return press && press(controls.c_str(), down);
    };
    peers.pickMenu = [](const char* name) {
        const auto pick = Hooks().menuPick;
        return name && pick && pick(name);
    };
    peers.customSkillUse = CustomSkillUse;
    peers.customSkillLevel = [](void* actor, const char* skill, float* out) {
        return actor && skill && out && gamecalls::ActorCustomSkill(actor, skill, out);
    };
    peers.falloutForm = [](std::uint32_t form) { return gamecalls::IsFalloutForm(form); };
    peers.perkHeld = [](const char* star) { return PerkRanksHeld(star); };
    peers.playerAttribute = [](int index, float* out) {
        if (!SheetEnabled()) return false;
        *out = ActorAttribute("player", index);
        return true;
    };
    peers.combatTarget = gamecalls::CombatTargetOf;
    peers.reevaluate = gamecalls::ReevaluatePackage;
    peers.gamePaused = [] {
        const auto paused = Hooks().gamePaused;
        return paused && paused();
    };
    peers.gameMs = [] {
        const auto clock = Hooks().frameClockMs;
        return clock ? clock() : 0u;
    };
    peers.steer = [](float x, float y, float z, bool walking) { Hooks().playerSteer(x, y, z, walking); };
    peers.steerThen = [](float x, float y, float z) { Hooks().playerSteerThen(x, y, z); };
    peers.steerDone = [] { return Hooks().playerWalkDone(); };
    peers.steerStuck = [] { return Hooks().playerWalkStuck(); };
    peers.steerStop = [] { Hooks().playerWalkStop(); };
    peers.setPace = [](float speed) {
        const auto pace = Hooks().setPaceTarget;
        if (pace) pace(speed);
        return pace != nullptr;
    };
    peers.killPlayerAttackers = [](std::uint32_t ally) {
        const auto kill = Hooks().killAttackersOf;
        if (kill) kill(ally);
        return kill != nullptr;
    };
    peers.strike = [](const char* target) {
        return target && gamecalls::PlayerStrike(target);
    };
    peers.punch = [](const char* target) {
        const auto punch = Hooks().playerPunch;
        return target && punch && punch(target);
    };
    peers.pastFollower = gamecalls::PlayerPastFollower;
    peers.position = [](std::uint32_t ref, int axis) {
        const auto position = Hooks().testPosition;
        return position ? position(ref, axis) : 0.0f;
    };
    peers.distance = [](std::uint32_t from, std::uint32_t to) {
        const auto distance = Hooks().testDistance;
        return distance ? distance(from, to) : 0.0f;
    };
    peers.placeHere = [](std::uint32_t ref, float x, float y, float z, float zRot) {
        const auto place = Hooks().testPlaceHere;
        if (place) place(ref, x, y, z, zRot);
    };
}

void Load(const PartStart& start) {
    g_messaging = start.messaging;
    auto* task = static_cast<SKSETaskInterface*>(start.skse->QueryInterface(kInterface_Task));
    SetTaskInterface(task);
    FillPeers();
    Log("morrowind: task interface %s", task ? "ok" : "MISSING");
}

}  // namespace

}  // namespace tesruntime::mw

namespace tesruntime {

const Part& MorrowindPart() {
    static const Part part = [] {
        Part p;
        p.name = "Morrowind";
        p.addPreAe = mw::AddPreAe;
        p.load = mw::Load;
        p.message = mw::OnMessage;
        p.vm = mw::CaptureVm;
        p.save = [](SKSESerializationInterface* intfc) {
            mw::SaveState(intfc);
            redguard::SaveMotion(intfc);
        };
        p.loadRecord = [](SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                          const std::string& body) {
            return redguard::LoadMotionRecord(intfc, type, version, body) ||
                   mw::LoadStateRecord(intfc, type, version, body);
        };
        p.loaded = [](bool found) {
            mw::FinishStateLoad(found);
            mw::gamecalls::ForgetDetected();
            mw::gamecalls::ForgetUsedItems();
        };
        p.revert = [] {
            mw::RevertState();
            redguard::RevertRopes();
            redguard::RevertMotion();
        };
        return p;
    }();
    return part;
}

}  // namespace tesruntime
