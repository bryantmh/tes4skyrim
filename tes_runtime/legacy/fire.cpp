#include "fire.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstring>
#include <memory>
#include <string>
#include <mutex>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "addresses.h"
#include "attack_loop.h"
#include "condition.h"
#include "engine.h"
#include "engine_ids.h"
#include "gun_bash.h"
#include "gun_casing.h"
#include "gun_scope.h"
#include "gun_script.h"
#include "gun_jam.h"
#include "gun_npc_aim.h"
#include "gun_npc_fire.h"
#include "gun_pair.h"
#include "gun_pair_ammo.h"
#include "gun_pitch.h"
#include "gun_spread.h"
#include "guns.h"
#include "hook.h"
#include "hud.h"
#include "parts.h"
#include "ids.h"
#include "log.h"
#include "paths.h"
#include "peers.h"
#include "ref_handle.h"
#include "settings.h"
#include "shot_ray.h"
#include "thrown.h"
#include "held_collision.h"
#include "zoom.h"

namespace tesruntime {

namespace {

// Actor layout the shot reads.
constexpr std::size_t kAnimSinkOffset = 0x30;     // BSTEventSink<BSAnimationGraphEvent>
constexpr std::size_t kGraphHolderOffset = 0x38;  // IAnimationGraphManagerHolder
constexpr std::size_t kActorProcess = 0xf8;       // AIProcess*
constexpr std::size_t kVtGetCurrentAmmo = 0x4f0 / 8;
constexpr std::size_t kVtGetCurrentAmmoVr = kVtGetCurrentAmmo + 1;  // VR inserts a slot before it
constexpr std::size_t kVtUseAmmo = 0x690 / 8;
constexpr std::size_t kVtUseAmmoVr = 0x6a0 / 8;
constexpr std::size_t kVtNotifyGraph = 1;
constexpr std::size_t kVtRemoveItem = 0x2b0 / 8;  // TESObjectREFR::RemoveItem
constexpr std::int32_t kRemoveReasonRemove = 0;

// NiNode's child array: its data pointer, then the u16 count of used slots.
constexpr std::size_t kNodeName = 0x10;            // NiObjectNET::name (BSFixedString)
constexpr std::size_t kWeaponSpeed = 0x170;        // TESObjectWEAP's DNAM speed, what the engine writes to weaponSpeedMult
constexpr std::size_t kNodeParent = 0x30;          // NiAVObject::parent
constexpr std::size_t kEventTag = 0;              // BSAnimationGraphEvent::tag; holder at +8, payload +0x10
constexpr std::size_t kActionActor = 8;           // ActorActionData::actor
constexpr std::size_t kActionForm = 0x18;         // ActorActionData::action (BGSAction*)
constexpr std::size_t kActionEditorId = 0x20;     // BGSAction::formEditorID (BSFixedString)
constexpr unsigned long kEquipSettleMs = 1500;    // one swap per actor per interval
constexpr int kEventNotifyContinue = 0;
constexpr std::size_t kActorFlags = 0xc8;         // ActorState flags on 1.6.x (ActorField); attack state in bits 28-31
constexpr unsigned kAttackStateShift = 28;
constexpr std::uint32_t kAttackStateBowDrawn = 10;
constexpr std::uint32_t kAttackStateBowReleasing = 11;
constexpr std::uint32_t kAttackStateBowReleased = 12;  // what the engine's arrowRelease handler sets
constexpr const char* kDrawHoldVar = "iGunDrawHold";
constexpr unsigned long kDrawWaitMs = 2000;  // UseWeapon's wait for bowDrawn after its press (0x48b741)

using FireFn = void (*)(void* weapon, void* shooter, void* ammo, void* poison, void* node);
using EquippedFn = void* (*)(void* process, bool left);
using ProcessEventFn = int (*)(void* sink, void* evn, void* src);
using NotifyGraphFn = bool (*)(void* holder, void* eventName);
using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool a, bool b);
using CountFn = int (*)(void* vm, std::uint32_t stack, void* ref, void* form);
using RemoveItemFn = std::uint32_t* (*)(void* ref, std::uint32_t* dropped, void* item, std::int32_t count,
                                        std::int32_t reason, void* extra, void* moveTo, const float* at,
                                        const float* angle);
using ActionFn = std::int64_t (*)(void* a, void* action, std::int64_t c, std::int64_t d);
using ObjectByNameFn = void* (*)(void* root, void** name, bool recurse);
using FiringNodeFn = void* (*)(void* process, void** holder);
using ActionIdleFn = bool (*)(void* idles, void* action);
using SetFiringNodeFn = void (*)(void* process, void* node);
using LaunchFn = std::uint32_t* (*)(std::uint32_t* out, void* launchData);

// A resolved gun: its form, the rounds it loads, its own projectile, its no-ammo sound and its traits.
struct Gun {
    void* form = nullptr;
    std::vector<void*> ammo;
    void* projectile = nullptr;
    std::unique_ptr<FixedString> dry;
    GunTraits traits;
};

// The event as the engine hands it to a sink.
struct GraphEvent {
    void* tag;
    void* holder;
    void* payload;
};

FireFn         g_fire = nullptr;
EquippedFn     g_equipped = nullptr;
EquipFn        g_equip = nullptr;
EquipFn        g_unequip = nullptr;
// Every converted gun's rounds: converted as bolts, so a vanilla crossbow would load them too.
std::unordered_set<void*> g_rounds;
// Actors whose attack press has fired and is not yet released or ended: the engine
// repeats ActionRightAttack while the button is held, and a press fires once.
std::unordered_set<void*> g_held;
std::mutex g_heldLock;
// A draw-hold actor's press: the tick it was armed, and whether its shot has been let go.
struct HeldDraw {
    unsigned long since;
    bool released;
};
// By draw-hold actor (under g_heldLock).
std::unordered_map<void*, HeldDraw> g_draws;
CountFn        g_count = nullptr;
ActionFn       g_origAction = nullptr;
ObjectByNameFn g_objectByName = nullptr;
FiringNodeFn   g_origFiringNode = nullptr;
FiringNodeFn   g_origBowNockNode = nullptr;
LaunchFn       g_origLaunch = nullptr;
SetFiringNodeFn g_setFiringNode = nullptr;
ActionIdleFn   g_origActionIdle = nullptr;
// The handle of the projectile launched while a flying round is being fired; 0 otherwise.
bool           g_catchLaunch = false;
std::uint32_t  g_caught = 0;
// The cone (radians) the shot being fired leaves in; 0 when none (gun_spread.h).
float          g_shotSpread = 0.0f;
ProcessEventFn g_origProcessEvent[2] = {nullptr, nullptr};
void**         g_player = nullptr;
std::unique_ptr<FixedString> g_shotTag, g_drawTag, g_equipTag, g_soundPlay, g_reloadEvent,
    g_jamEvent, g_jamEndTag, g_fireEvent, g_releaseEvent, g_drawCancelEvent, g_reloadEndTag, g_fireEndTag, g_attackEndTag,
    g_projectileNode, g_partProjectileNode, g_weaponNode, g_shieldNode, g_attachTag, g_loadedRoundNode, g_sheatheTag, g_ejectTag;
// An actor's one magazine (New Vegas's process ammo entry): the gun it was loaded for and the
// shots since that gun's last reload, the graph's iGunShots and the HUD magazine.
// See: docs/commentary/tes_runtime_guns.md#magazine
struct Magazine {
    const void* gun = nullptr;
    int shots = 0;
};
std::unordered_map<void*, Magazine> g_magazines;

// What one hand of the actor is filed under: the actor itself for the right hand.
void* HandKey(void* actor, bool left) { return static_cast<char*>(actor) + (left ? 1 : 0); }

// Shots spent from the magazine of `gun` in that hand: none for a gun newly in hand, which comes loaded.
int Shots(void* actor, const Gun& gun, bool left = false) {
    const Magazine& magazine = g_magazines[HandKey(actor, left)];
    return magazine.gun == gun.form ? magazine.shots : 0;
}

// The actions a gun holder never hands the engine: the attack press and
// release become the graph's own fire events, the rest is dropped.
constexpr const char* kFireAction = "ActionRightAttack";
constexpr int kHudTickMs = 100;
constexpr const char* kFireReleaseAction = "ActionRightRelease";
constexpr const char* kInterruptAction = "ActionRightInterrupt";
constexpr const char* kSheatheAction = "ActionSheath";
constexpr const char* kForceEquipAction = "ActionForceEquip";
constexpr const char* kMoveStartAction = "ActionMoveStart";
constexpr const char* kDroppedActions[] = {
    "ActionRightInterrupt", "ActionRightPowerAttack", "ActionLeftAttack",
    "ActionLeftRelease", "ActionLeftInterrupt", "ActionLeftPowerAttack",
    "ActionDualAttack", "ActionDualRelease", "ActionDualPowerAttack"};
std::unordered_map<void*, Gun> g_guns;
std::unordered_map<void*, unsigned long> g_lastEquip;
unsigned long g_lastLog = 0;

bool Throttled() {
    const unsigned long now = GetTickCount();
    if (now - g_lastLog < 1000) return true;
    g_lastLog = now;
    return false;
}

// What the actor `process` runs holds in one hand, or null.
void* ProcessHeld(void* process, bool left) {
    void* entry = process ? g_equipped(process, left) : nullptr;
    return entry ? At<void*>(entry, 0) : nullptr;
}

// The weapon in one hand (the right by default) of the actor `process` runs, or null.
void* ProcessWeapon(void* process, bool left = false) {
    void* form = ProcessHeld(process, left);
    if (!form || At<std::uint8_t>(form, kFormType) != kFormTypeWeapon) return nullptr;
    return form;
}

void* EquippedWeapon(void* actor, bool left = false) {
    return ProcessWeapon(At<void*>(actor, ActorField(kActorProcess)), left);
}

// The gun in one hand (the right by default), or null when that hand holds none.
const Gun* GunOf(void* actor, void** weapon, bool left = false) {
    *weapon = EquippedWeapon(actor, left);
    if (!*weapon) return nullptr;
    auto it = g_guns.find(*weapon);
    return it == g_guns.end() ? nullptr : &it->second;
}

bool Contains(const std::vector<void*>& list, void* form) {
    for (void* f : list) {
        if (f == form) return true;
    }
    return false;
}

// A round the gun loads: the current ammo when listed, else the first
// listed round the actor carries, equipped silently (once per settle
// interval: the equip lands on a later frame and raises reloadStart).
// Null when the actor carries none; a wrong round stays in hand so the
// engine's attack button keeps working and the dry fire answers it.
// A thrown weapon's round is its own hidden one, while the actor has the weapon.
void* FindRound(void* actor, const Gun& gun) {
    if (gun.traits.thrown) return !gun.ammo.empty() && g_count(g_api.vm, 0, actor, gun.form) > 0 ? gun.ammo[0] : nullptr;
    void* current = CurrentAmmo(actor);
    if (gun.ammo.empty() || (current && Contains(gun.ammo, current))) return current;
    for (void* ammo : gun.ammo) {
        if (g_count(g_api.vm, 0, actor, ammo) <= 0) continue;
        const unsigned long now = GetTickCount();
        auto last = g_lastEquip.find(actor);
        if (last == g_lastEquip.end() || now - last->second >= kEquipSettleMs) {
            g_lastEquip[actor] = now;
            g_equip(g_api.vm, 0, actor, ammo, false, true);
            Log("fire: %p loaded %p (had %p)", actor, ammo, current);
        }
        return ammo;
    }
    return nullptr;
}

// The round for the gun in one hand: the left gun of a pair has its own beside the equipped one.
void* RoundFor(void* actor, const Gun& gun, bool left) {
    return left ? LeftRound(actor, gun.ammo) : FindRound(actor, gun);
}

// Hands the engine an event as if the actor's graph had raised it.
void RaiseEngineEvent(void* actor, const FixedString& name, void* payload = nullptr) {
    GraphEvent evn{name.ptr, actor, payload};
    const int which = (g_player && actor == *g_player) ? 1 : 0;
    g_origProcessEvent[which](static_cast<char*>(actor) + kAnimSinkOffset, &evn, nullptr);
}

// The gun's no-ammo sound at the actor.
void DryFire(void* actor, const Gun& gun) {
    if (gun.dry) RaiseEngineEvent(actor, *g_soundPlay, gun.dry->ptr);
    if (gun.traits.hopper && g_player && actor == *g_player) RaiseOnReload(actor);
    if (!Throttled()) Log("fire: %p dry fire", actor);
}

// A gun that loads nothing (a detonator): the press plays its shot and runs its script, and no round leaves.
// See: docs/commentary/tes_runtime_guns.md#on-fire
bool FiresNothing(const Gun& gun) {
    return !gun.traits.thrown && gun.ammo.empty();
}

bool IsPlayer(void* actor) {
    return g_player && actor == *g_player;
}

int Carried(void* actor, void* item) { return item ? g_count(g_api.vm, 0, actor, item) : 0; }

// New Vegas's "loaded/reserve": the reserve is the carried rounds no gun in hand has loaded.
std::string MagazineText(int loaded, int reserve) { return std::to_string(loaded) + "/" + std::to_string(reserve); }

// The player's counters: a thrown weapon holds the one it throws (its AmmoUse), a gun its magazine.
// A pair's guns have one each, and share the reserve when they take the same round.
void ShowMagazine(void* actor, const Gun& gun) {
    if (!IsPlayer(actor)) return;
    void* item = gun.traits.thrown ? gun.form : CurrentAmmo(actor);
    const int carried = Carried(actor, item);
    const int loaded = (std::min)(gun.traits.thrown ? 1 : gun.traits.clipSize - Shots(actor, gun), carried);
    void* weapon = nullptr;
    const Gun* left = HoldsPair(actor) ? GunOf(actor, &weapon, true) : nullptr;
    if (!left) return HudSetMagazines(MagazineText(loaded, carried - loaded));
    void* leftItem = LeftRound(actor, left->ammo);
    const int leftCarried = leftItem == item ? carried - loaded : Carried(actor, leftItem);
    const int leftLoaded = (std::min)(left->traits.clipSize - Shots(actor, *left, true), leftCarried);
    const int leftReserve = leftCarried - leftLoaded;
    HudSetMagazines(MagazineText(loaded, leftItem == item ? leftReserve : carried - loaded),
                    MagazineText(leftLoaded, leftReserve));
}

// What hangs under the player's WEAPON bone on one skeleton: "hidden"/"shown", then
// each attached model's name and hidden bit. Diagnostic for the invisible-gun reports.
std::string HandModel(void* root) {
    void* node = root ? g_objectByName(root, const_cast<void**>(&g_weaponNode->ptr), true) : nullptr;
    if (!node) return "none";
    std::string out = NodeHidden(node) ? "hidden" : "shown";
    void** kids = NodeChildren(node);
    const std::uint16_t count = NodeChildCount(node);
    for (std::uint16_t i = 0; kids && i < count; ++i) {
        void* kid = kids[i];
        const char* name = kid ? At<const char*>(kid, kNodeName) : nullptr;
        if (!kid) continue;
        out += std::string(" ") + (name ? name : "?") + (NodeHidden(kid) ? "(hidden)" : "");
    }
    return out;
}

// Logs the player's hand models whenever they change while a gun is held.
void NoteHandModel(void* player) {
    static std::string last;
    const std::string now = "3rd " + HandModel(VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, false)) +
                            " | 1st " + HandModel(VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true));
    if (now == last) return;
    last = now;
    Log("hand: %s", now.c_str());
}

// New Vegas re-reads its ammo counter every frame (HUDMainMenu::UpdateAmmoHUD,
// 0x007721c0), so ammo picked up or dropped shows at once.
void LowerStaleDraws();

void HudTick() {
    LowerStaleDraws();
    NpcAimTick();
    void* player = g_player ? *g_player : nullptr;
    void* weapon = nullptr;
    if (player) {
        KeepPair(player);
        KeepPairAmmo(player);
    }
    const Gun* gun = player ? GunOf(player, &weapon) : nullptr;
    if (gun) {
        ShowMagazine(player, *gun);
        NoteHandModel(player);
    } else if (player) {
        HudSetMagazines("");
    }
}

// The magazine the graph reloads by, on every graph of the actor: the emptier of a pair's.
void PublishMagazine(void* actor) {
    const bool pair = HoldsPair(actor);
    void* weapon = nullptr;
    const Gun* gun = GunOf(actor, &weapon);
    int shots = gun ? Shots(actor, *gun) : 0;
    const Gun* left = pair ? GunOf(actor, &weapon, true) : nullptr;
    if (left && Shots(actor, *left, true) * gun->traits.clipSize > shots * left->traits.clipSize) {
        shots = Shots(actor, *left, true);
        gun = left;
    }
    SetActorGraphInt(actor, "iGunShots", shots);
    if (pair) SetActorGraphInt(actor, "iGunClipSize", gun->traits.clipSize);
}

// The magazine count of the gun in one hand, for the graph and the HUD.
void SetShots(void* actor, const Gun& gun, int shots, bool left = false) {
    g_magazines[HandKey(actor, left)] = {gun.form, shots};
    PublishMagazine(actor);
    void* weapon = nullptr;
    if (const Gun* right = GunOf(actor, &weapon)) ShowMagazine(actor, *right);
}

void ShowNode(void* actor, const FixedString& name, bool show);
void ViewNodes(void* actor, const FixedString& name, void* (&out)[2]);
void ShowHeld(void* actor, bool show);

// Projectile::LaunchData::projectileBase, BGSProjectile's type bits (data.flags & 0x7f0000) and their Beam
// value, and the LaunchData byte that makes Launch create a beam rather than re-aim a live one of the same
// projectile and shooter; the same in SE 1.5.97 (0x74b170), AE 1.6.1170 (0x7e46c0) and VR (0x776440).
// See: docs/commentary/tes_runtime_guns.md#beam-reuse
constexpr std::size_t kLaunchProjectile = 0x20;
constexpr std::size_t kProjectileTypeFlags = 0x80;
constexpr std::uint32_t kProjectileTypeMask = 0x7f0000;
constexpr std::uint32_t kProjectileTypeBeam = 0x40000;
// Missiles and beams: the types New Vegas checks for a muzzle that is already past its target.
constexpr std::uint32_t kProjectileTypesStraight = 0x10000 | kProjectileTypeBeam;
constexpr std::size_t kLaunchNewBeam = 0x9f;
// True for the length of a gun's Fire call.
bool g_firingGun = false;
// False while the gun fired is aimed down its scope: its rounds keep the barrel's line.
bool g_turnShot = false;

// Takes `count` of an item, on the main thread.
void TakeRounds(void* actor, void* item, int count) {
    std::uint32_t dropped = 0;
    VCall<RemoveItemFn>(actor, kVtRemoveItem)(actor, &dropped, item, count, kRemoveReasonRemove, nullptr, nullptr,
                                              nullptr, nullptr);
}

// Weapon.Fire launches the round it is given but spends the equipped one (Actor::UseAmmo). The guns of a pair may
// take different rounds, and only one kind can be equipped: while the other gun fires, its own round is spent.
// See: docs/commentary/tes_runtime_guns.md#pair-rounds
using UseAmmoFn = int (*)(void* actor, int count);
using GodModeFn = bool (*)();
UseAmmoFn g_origUseAmmo = nullptr;
GodModeFn g_godMode = nullptr;
thread_local void* t_firedRound = nullptr;

int UseAmmoHook(void* player, int count) {
    if (!t_firedRound || g_godMode()) return g_origUseAmmo(player, count);
    TakeRounds(player, t_firedRound, count);
    return g_count(g_api.vm, 0, player, t_firedRound);
}

// Only the player holds a pair, so only the player's slot is hooked.
bool InstallPairRounds() {
    const std::uintptr_t vtable = Resolve("PlayerCharacter vtable", ids::kPlayerVtable, nullptr);
    g_godMode = reinterpret_cast<GodModeFn>(Resolve("god mode", ids::kIsGodMode, nullptr));
    if (!vtable || !g_godMode) return false;
    void** slots = reinterpret_cast<void**>(vtable);
    const std::size_t slot = IsVr() ? kVtUseAmmoVr : kVtUseAmmo;
    g_origUseAmmo = reinterpret_cast<UseAmmoFn>(slots[slot]);
    return PatchVtableSlot(slots, slot, reinterpret_cast<void*>(&UseAmmoHook), "player's UseAmmo") != nullptr;
}

// Every Projectile::Launch; a gun's shot turns to the crosshair, rolls its spread, gives a beam a beam of its own, and the
// handle is noted while a flying round is fired.
std::uint32_t* LaunchHook(std::uint32_t* out, void* launchData) {
    void* base = At<void*>(launchData, kLaunchProjectile);
    if (g_firingGun && base &&
        (At<std::uint32_t>(base, kProjectileTypeFlags) & kProjectileTypeMask) == kProjectileTypeBeam) {
        At<std::uint8_t>(launchData, kLaunchNewBeam) = 1;
    }
    const bool straight = g_firingGun && base && (At<std::uint32_t>(base, kProjectileTypeFlags) & kProjectileTypesStraight);
    if (!straight || !StartAtEyeWhenBlocked(launchData)) {
        if (straight && g_turnShot) TurnToReticle(launchData);
        ApplyGunSpread(launchData, g_shotSpread);
    }
    std::uint32_t* result = g_origLaunch(out, launchData);
    if (g_catchLaunch && out) g_caught = *out;
    return result;
}

// TESAmmo::settings.projectile (SKSE64 GameObjects.h, 0x110 in SE, AE and VR alike).
constexpr std::size_t kAmmoProjectile = 0x110;
// One shot at a time: the ammo's projectile is the gun's for the length of the Fire call.
std::mutex g_fireLock;
// True while the left gun of a pair is the one being fired.
bool g_firingLeft = false;

// Fires the gun with its own projectile (New Vegas names it on the weapon; rounds such as
// the Microfusion Cell feed laser and plasma guns alike) put on the ammo for the length of
// the call, which launches it; a flying round is then handed to Havok and gets its fuse (thrown.h).
// See: docs/commentary/tes_runtime_guns.md#gun-projectile
void FireRound(void* weapon, void* actor, void* round, const Gun& gun, bool left) {
    std::lock_guard<std::mutex> firing(g_fireLock);
    g_firingLeft = left;
    // The engine keeps the firing node it found first; each gun of a pair has its own.
    if (g_setFiringNode && HoldsPair(actor)) g_setFiringNode(At<void*>(actor, ActorField(kActorProcess)), nullptr);
    g_caught = 0;
    g_catchLaunch = gun.traits.flight;
    void*& launched = At<void*>(round, kAmmoProjectile);
    void* const loaded = launched;
    if (gun.projectile) launched = gun.projectile;
    g_shotSpread = condition::AmmoOf(round).spread(GunSpreadRadians(actor, weapon, IsPlayer(actor)));
    t_firedRound = HoldsPair(actor) && round != CurrentAmmo(actor) ? round : nullptr;
    g_turnShot = IsPlayer(actor) && !(ZoomAimed() && HasGunScope(weapon));
    g_firingGun = true;
    g_fire(weapon, actor, round, nullptr, nullptr);
    g_firingGun = false;
    t_firedRound = nullptr;
    g_firingLeft = false;
    launched = loaded;
    g_catchLaunch = false;
    g_shotSpread = 0.0f;
    if (!g_caught) return;
    Log("fire: thrown round %08X", g_caught);
    ReleaseThrownRound(g_caught, gun.traits.fuse);
}

// The round leaves once this step's pose is on the skeleton: the graph raises the shot while it is still working the
// pose out, and a step longer than the clip's fire key (0.02 s) would fire from where the gun was carried.
// See: docs/commentary/tes_runtime_guns.md#shot-pose
struct ShotTask : TaskDelegate {
    std::uint32_t actorId;
    void* weapon;
    void* round;
    const Gun& gun;
    bool left;
    ShotTask(void* a, void* w, void* r, const Gun& g, bool l)
        : actorId(At<std::uint32_t>(a, kFormID)), weapon(w), round(r), gun(g), left(l) {}
    void Run() override {
        if (void* actor = g_api.lookupForm(actorId)) FireRound(weapon, actor, round, gun, left);
    }
    void Dispose() override { delete this; }
};

// One thrown weapon leaves the thrower's inventory, on the main thread, and the
// rest stay in hand as New Vegas keeps them: RemoveItem with no extra-data list
// takes an unworn copy, where the Papyrus RemoveItem worker hands it the worn one
// (0xa45225..0xa452b7) and so unequips. The hand stays hidden until the throw
// clip's Attach key (TES4GunAttach) or a draw.
struct SpendTask : TaskDelegate {
    void* actor;
    void* weapon;
    SpendTask(void* a, void* w) : actor(a), weapon(w) {}
    void Run() override {
        TakeRounds(actor, weapon, 1);
        void* held = nullptr;
        if (const Gun* gun = GunOf(actor, &held)) ShowMagazine(actor, *gun);
    }
    void Dispose() override { delete this; }
};

// The rounds a shot spends past the one the engine takes; none when it took none (god mode).
struct ExtraRoundsTask : TaskDelegate {
    void* actor;
    void* round;
    int count;
    int before;  // the rounds carried as the shot was fired
    ExtraRoundsTask(void* a, void* r, int n, int b) : actor(a), round(r), count(n), before(b) {}
    void Run() override {
        const int carried = g_count(g_api.vm, 0, actor, round);
        const int left = (std::min)(count, carried);
        if (left > 0 && carried < before) TakeRounds(actor, round, left);
    }
    void Dispose() override { delete this; }
};

// The engine's arrowRelease handler is skipped for a gun (it would launch a second
// round), so its one other effect is done here for a graph that walks the bow
// handshake (attack state "releasing"): the state becomes "bow released", the
// state a UseWeapon package counts a shot by.
// See: docs/commentary/tes_runtime_guns.md#released-state
void ReportReleased(void* actor) {
    auto& flags = At<std::uint32_t>(actor, ActorField(kActorFlags));
    if ((flags >> kAttackStateShift) != kAttackStateBowReleasing) return;
    flags = (flags & ~(0xFu << kAttackStateShift)) | (kAttackStateBowReleased << kAttackStateShift);
}

// One hand's shot; nothing when that hand holds no gun. A thrown weapon spends one of itself.
// See: docs/commentary/tes_runtime_guns.md#thrown
void ShootHand(void* actor, bool left) {
    void* weapon = nullptr;
    const Gun* gun = GunOf(actor, &weapon, left);
    if (!gun) return;
    if (FiresNothing(*gun)) {
        RaiseOnFire(actor, left);
        return;
    }
    void* round = RoundFor(actor, *gun, left);
    if (!round) {
        StopAttackLoop(actor);
        DryFire(actor, *gun);
        return;
    }
    void* bones[2];
    ViewNodes(actor, left ? *g_shieldNode : *g_weaponNode, bones);
    MatchHeldBodies(bones[0]);
    const int spent = (std::max)(1, gun->traits.ammoUse);
    const int carried = spent > 1 && IsPlayer(actor) ? g_count(g_api.vm, 0, actor, round) : 0;
    RunOnMainThread(new ShotTask(actor, weapon, round, *gun, left));
    ReportReleased(actor);
    if (!IsPlayer(actor)) NpcShotNote(actor);
    if (!Throttled()) Log("fire: %p %s %p", actor, gun->traits.thrown ? "threw" : "fired", weapon);
    if (gun->traits.thrown) {
        ShowHeld(actor, false);
        RunOnMainThread(new SpendTask(actor, weapon));
        return;
    }
    if (carried) RunOnMainThread(new ExtraRoundsTask(actor, round, spent - 1, carried));
    SetShots(actor, *gun, Shots(actor, *gun, left) + spent, left);
    if (gun->traits.automatic) EjectCasing(actor, gun->traits.casing, left);
    if (PeerCalls().gunShot) PeerCalls().gunShot(actor, weapon, left);
    RaiseOnFire(actor, left);
    PrepareReload(actor, weapon, !gun->traits.noReloadJam && !HoldsPair(actor));
}

// The shot of every hand it is for: false when the actor holds no gun (the event is the engine's).
bool OnShot(void* actor) {
    void* weapon = nullptr;
    if (!GunOf(actor, &weapon)) return false;
    const int hands = FiringHands(actor);
    if (hands & kRightHand) ShootHand(actor, false);
    if (hands & kLeftHand) ShootHand(actor, true);
    return true;
}

// The clip's Eject key: an automatic has thrown its casing at the shot.
void OnEject(void* actor) {
    const int hands = FiringHands(actor);
    for (const bool left : {false, true}) {
        void* weapon = nullptr;
        const Gun* gun = hands & (left ? kLeftHand : kRightHand) ? GunOf(actor, &weapon, left) : nullptr;
        if (gun && !gun->traits.automatic) EjectCasing(actor, gun->traits.casing, left);
    }
}

bool SendToGraph(void* actor, const FixedString& name);

// Readies a press: false, with the dry fire, when no round is there.
// iGunAuto holds an automatic weapon's fire only while the button is down.
// See: docs/commentary/tes_runtime_guns.md#held-fire
bool Arm(void* actor, const Gun& gun) {
    if (!FiresNothing(gun) && !RoundFor(actor, gun, FiringHands(actor) == kLeftHand)) {
        DryFire(actor, gun);
        return false;
    }
    SetActorGraphInt(actor, "iGunAuto", gun.traits.automatic ? 1 : 0);
    if (gun.traits.automatic) StartAttackLoop(actor, gun.form);
    return true;
}

// The press: the fire event when a round is there, the dry fire otherwise.
void Press(void* actor, const Gun& gun) {
    if (!Arm(actor, gun)) return;
    if (!IsPlayer(actor)) {
        NpcAimNote(actor);
        NpcFireNote(actor, gun.traits);
    }
    const bool jams = !gun.traits.thrown && !HoldsPair(actor) && JamsOnPull(actor, gun.form);
    if (jams) StopAttackLoop(actor);
    SendToGraph(actor, jams ? *g_jamEvent : *g_fireEvent);
    if (!IsPlayer(actor)) return;
    ZoomNoteFiring(true);
    GunPitchNoteAction(true);
}

// An actor without a gun cannot hold a gun round (converted as a bolt, so a vanilla
// crossbow would load it): it is unequipped silently. True when one was.
// See: docs/commentary/tes_runtime_guns.md#ammo-natives
bool RefuseGunRound(void* actor) {
    void* round = CurrentAmmo(actor);
    if (!round || !g_unequip || !g_rounds.count(round)) return false;
    g_unequip(g_api.vm, 0, actor, round, false, true);
    Log("fire: %p holds no gun; gun round %p unequipped", actor, round);
    return true;
}

int AttackState(void* actor) {
    return static_cast<int>(At<std::uint32_t>(actor, ActorField(kActorFlags)) >> kAttackStateShift);
}

// Marks one hand's press held (true when it was not: the press fires) or released.
// See: docs/commentary/tes_runtime_guns.md#one-press
bool Hold(void* actor, bool down, bool left = false) {
    std::lock_guard<std::mutex> hold(g_heldLock);
    void* key = HandKey(actor, left);
    return down ? g_held.insert(key).second : (g_held.erase(key), false);
}

bool Held(void* actor, bool left) {
    std::lock_guard<std::mutex> hold(g_heldLock);
    return g_held.count(HandKey(actor, left)) > 0;
}

// The graph values of a pair: the class of the hands that fire, the firing gun's attack and rate.
// See: docs/commentary/tes_runtime_guns.md#pair
void AimPair(void* actor, int hands) {
    SetFiringHands(actor, hands);
    void* right = EquippedWeapon(actor);
    ApplyGunHand(actor, right);
    SetActorGraphFloat(actor, "weaponSpeedMult", At<float>(hands == kLeftHand ? EquippedWeapon(actor, true) : right, kWeaponSpeed));
    PublishMagazine(actor);
}

// One trigger of a pair. An automatic pulled while the other one is firing joins it.
void PullPair(void* actor, bool left, bool down) {
    void* weapon = nullptr;
    const Gun* gun = GunOf(actor, &weapon, left);
    const Gun* other = GunOf(actor, &weapon, !left);
    if (!gun || !other || (down && !Hold(actor, true, left))) return;
    if (!down) Hold(actor, false, left);
    const bool both = Held(actor, !left) && gun->traits.automatic && other->traits.automatic;
    const int hand = left ? kLeftHand : kRightHand;
    if (down) {
        AimPair(actor, both ? kBothHands : hand);
        Press(actor, *gun);
    } else if (both) {
        AimPair(actor, kBothHands & ~hand);
    } else if (FiringHands(actor) == hand) {
        SetActorGraphInt(actor, "iGunAuto", 0);
        StopAttackLoop(actor);
    }
}

// An attack action of an actor with a pistol in each hand: each button is its own hand's trigger.
bool PairAction(void* actor, const char* name) {
    const auto is = [name](const char* other) { return std::strcmp(name, other) == 0; };
    const bool dual = is("ActionDualAttack") || is("ActionDualRelease");
    const bool right = dual || is(kFireAction) || is(kFireReleaseAction);
    const bool left = dual || is("ActionLeftAttack") || is("ActionLeftRelease");
    const bool down = is("ActionDualAttack") || is(kFireAction) || is("ActionLeftAttack");
    if (right) PullPair(actor, false, down);
    if (left) PullPair(actor, true, down);
    return right || left;
}

// Whether the draw-hold actor's shot was let go since its press.
bool Released(void* actor) {
    std::lock_guard<std::mutex> hold(g_heldLock);
    const auto draw = g_draws.find(actor);
    return draw != g_draws.end() && draw->second.released;
}

// A graph declaring iGunDrawHold (a creature's) holds a shot at bowDrawn until
// attackRelease, as a bow does. The engine's own IDLE leaves send the press's
// TES4GunFire and the release's attackRelease, so both go on to the engine once a
// round is there (a second send is refused, and the action with it); an interrupt
// at bowDrawn shoots, as on a loaded crossbow. The held pose cannot walk, so a
// sheathe or a move start lowers it unfired, unless its shot was let go: the state
// still reads bowDrawn when the AI moves on in the same frame. -1 for any other action.
// See: docs/commentary/tes_runtime_guns.md#draw-hold
std::int64_t DrawHoldAction(void* a, void* action, std::int64_t c, std::int64_t d, const Gun& gun) {
    void* actor = At<void*>(action, kActionActor);
    const char* name = At<const char*>(At<void*>(action, kActionForm), kActionEditorId);
    if (std::strcmp(name, kFireAction) == 0) {
        if (!Arm(actor, gun)) return 0;
        {
            std::lock_guard<std::mutex> hold(g_heldLock);
            g_draws[actor] = {GetTickCount(), false};
        }
        return g_origAction(a, action, c, d);
    }
    if (std::strcmp(name, kFireReleaseAction) == 0) return g_origAction(a, action, c, d);
    const bool drawn = static_cast<std::uint32_t>(AttackState(actor)) == kAttackStateBowDrawn;
    if (std::strcmp(name, kInterruptAction) != 0) {
        const bool movesOn = std::strcmp(name, kSheatheAction) == 0 || std::strcmp(name, kMoveStartAction) == 0;
        if (drawn && movesOn && !Released(actor)) SendToGraph(actor, *g_drawCancelEvent);
        return -1;
    }
    if (!drawn) return 0;
    {
        std::lock_guard<std::mutex> hold(g_heldLock);
        const auto draw = g_draws.find(actor);
        if (draw != g_draws.end()) draw->second.released = true;
    }
    SendToGraph(actor, *g_releaseEvent);
    return 1;
}

// On the main thread: a draw still held past the engine's own draw wait belongs to
// an AI that has moved on (a UseWeapon ended, combat took over), and neither will
// press again until it is lowered; it is lowered unfired.
// See: docs/commentary/tes_runtime_guns.md#draw-hold
void LowerStaleDraws() {
    std::vector<void*> stale;
    {
        std::lock_guard<std::mutex> hold(g_heldLock);
        const unsigned long now = GetTickCount();
        for (auto it = g_draws.begin(); it != g_draws.end();) {
            if (now - it->second.since < kDrawWaitMs) {
                ++it;
                continue;
            }
            stale.push_back(it->first);
            it = g_draws.erase(it);
        }
    }
    for (void* actor : stale) {
        if (static_cast<std::uint32_t>(AttackState(actor)) == kAttackStateBowDrawn) {
            SendToGraph(actor, *g_drawCancelEvent);
        }
    }
}

// A creature whose graph takes a gun's draw and release (iGunDrawHold).
bool HoldsDraws(void* actor) { return !IsPlayer(actor) && SetActorGraphInt(actor, kDrawHoldVar, 1) > 0; }

// The walk of an action's idle tree. For a weapon changed while drawn, also in the moment the hands are empty, a gun
// is a one-handed weapon to it: the crossbow it otherwise answers falls to the magic stance. For the bash key the
// hand beside a pistol is the crossbow's other one: empty, it punches.
// See: docs/commentary/tes_runtime_guns.md#force-equip
// See: docs/commentary/tes_runtime_guns.md#gun-bash
bool ActionIdleHook(void* idles, void* action) {
    void* actor = At<void*>(action, kActionActor);
    void* form = At<void*>(action, kActionForm);
    const char* name = form ? At<const char*>(form, kActionEditorId) : nullptr;
    const bool changes = actor && name && std::strcmp(name, kForceEquipAction) == 0 && !HoldsDraws(actor);
    AnswerItemTypes(changes ? ItemTypes::kOneHanded : BashKeyActs() ? ItemTypes::kBothHands : ItemTypes::kOwn);
    const bool found = g_origActionIdle(idles, action);
    AnswerItemTypes(ItemTypes::kOwn);
    return found;
}

// The engine's PerformAction. A gun holder's attack press becomes the
// graph's TES4GunFire (or the dry fire), the release clears iGunAuto; the interrupt, the off-hand (bash/block) and the
// power attacks are dropped. None of them reaches the engine; only a draw-hold
// graph reports attack states for a gun. Every action of a gun holder first
// writes the gun's hand type (the draw included), which the engine never does.
std::int64_t ActionHook(void* a, void* action, std::int64_t c, std::int64_t d) {
    void* actor = action ? At<void*>(action, kActionActor) : nullptr;
    void* form = actor ? At<void*>(action, kActionForm) : nullptr;
    const char* name = form ? At<const char*>(form, kActionEditorId) : nullptr;
    void* weapon = nullptr;
    const Gun* gun = actor ? GunOf(actor, &weapon) : nullptr;
    if (!gun && name && std::strcmp(name, kFireAction) == 0 && RefuseGunRound(actor)) return 0;
    // The last grenade may leave the hand before its button comes up.
    if (!gun && name && std::strcmp(name, kFireReleaseAction) == 0) Hold(actor, false);
    if (!gun || !name) return g_origAction(a, action, c, d);
    ApplyGunHand(actor, weapon);
    if (IsPlayer(actor)) Log("trace: action %s attackState %d", name, AttackState(actor));
    if (!BashKeyActs() && HoldsPair(actor) && PairAction(actor, name)) return 0;
    const std::int64_t held = HoldsDraws(actor)
                                  ? DrawHoldAction(a, action, c, d, *gun) : -1;
    if (held >= 0) return held;
    if (std::strcmp(name, kFireAction) == 0) {
        if (Hold(actor, true)) Press(actor, *gun);
        return 0;
    }
    if (std::strcmp(name, kFireReleaseAction) == 0) {
        Hold(actor, false);
        SetActorGraphInt(actor, "iGunAuto", 0);
        StopAttackLoop(actor);
        return 0;
    }
    for (const char* dropped : kDroppedActions) {
        if (std::strcmp(name, dropped) == 0 && !BashKeyActs()) return 0;
    }
    return g_origAction(a, action, c, d);
}

// Every graph event of the player while a gun is in hand.
void NoteTag(void* actor, void* tag) {
    void* weapon = nullptr;
    if (!IsPlayer(actor) || !GunOf(actor, &weapon)) return;
    Log("trace: event '%s' attackState %d", static_cast<const char*>(tag), AttackState(actor));
}

// The actor's node `name` on the third- and on the first-person skeleton (null where absent).
void ViewNodes(void* actor, const FixedString& name, void* (&out)[2]) {
    for (int first = 0; first < 2; ++first) {
        void* root = VCall<void* (*)(void*, bool)>(actor, kVtGet3DFirstPerson)(actor, first != 0);
        out[first] = root ? g_objectByName(root, const_cast<void**>(&name.ptr), true) : nullptr;
    }
}

// Shows or culls the actor's node `name` on both the third- and the
// first-person skeleton.
void ShowNode(void* actor, const FixedString& name, bool show) {
    void* nodes[2];
    ViewNodes(actor, name, nodes);
    for (void* node : nodes) {
        if (node) SetNodeHidden(node, !show);
    }
}

// Shows or culls the model in the actor's hand on both skeletons: the WEAPON
// node's children, since the engine clears WEAPON's own flag every frame.
// See: docs/commentary/tes_runtime_guns.md#spend
void ShowHeld(void* actor, bool show) {
    void* nodes[2];
    ViewNodes(actor, *g_weaponNode, nodes);
    for (void* node : nodes) ShowChildren(node, show);
}

// The loaded round on the gun model (`##NifRound`) shows while the gun has a round, as New Vegas
// and Skyrim's own weapon attach decide it; the attach runs before the runtime equips the round.
// See: docs/commentary/tes_runtime_guns.md#loaded-round
void ShowLoadedRound(void* actor, const Gun& gun) {
    ShowNode(actor, *g_loadedRoundNode, FindRound(actor, gun) != nullptr);
}

void OnDraw(void* actor) {
    void* weapon = nullptr;
    const Gun* gun = GunOf(actor, &weapon);
    if (gun) {
        ApplyGunHand(actor, weapon);
        ShowLoadedRound(actor, *gun);
        SetShots(actor, *gun, Shots(actor, *gun));
        return;
    }
    if (IsPlayer(actor)) HudSetMagazines("");
    RefuseGunRound(actor);
}

// A finished reload: every magazine in hand is full again.
void OnReloadEnd(void* actor) {
    void* weapon = nullptr;
    if (const Gun* left = HoldsPair(actor) ? GunOf(actor, &weapon, true) : nullptr) SetShots(actor, *left, 0, true);
    const Gun* gun = GunOf(actor, &weapon);
    if (!gun) return;
    SetShots(actor, *gun, 0);
    ShowLoadedRound(actor, *gun);
}

// The ammo check a frame after the engine's reloadStart (ammo equipped):
// a wrong round leaves the hand at once, so the engine's own no-ammo
// refusal covers the attack button.
struct EquipCheckTask : TaskDelegate {
    void* actor;
    explicit EquipCheckTask(void* a) : actor(a) {}
    void Run() override { OnDraw(actor); }
    void Dispose() override { delete this; }
};

// The engine's crossbow firing node ("NPC R MagicNode [RMag]"), except
// under a gun: the gun mesh's ProjectileNode, else its animated part
// "##ProjectileNode" (TESObjectWEAP::GetFireNode, @fnv 0x00525700), so the
// shot, the muzzle flash and the aim start at the barrel. No vanilla weapon
// mesh has either node.
// See docs/commentary/tes_runtime_guns.md#firing-node
// A gun holder's WEAPON node when nothing hangs on it: an embedded gun (a
// creature's laser) has no model, and the converter put that node at the
// height and on the line Skyrim aims from. Null for a held gun.
// See docs/commentary/tes_runtime_guns.md#embedded-gun-node
void* EmptyNock(void* process, void** holder) {
    if (!g_guns.count(ProcessWeapon(process))) return nullptr;
    void* nock = g_origBowNockNode(process, holder);
    void* asNode = nock ? VCall<void* (*)(void*)>(nock, kVtAsNode)(nock) : nullptr;
    return (asNode && NodeChildCount(asNode) == 0) ? nock : nullptr;
}

// The left gun of the player's pair: under SHIELD on the skeleton (body or first-person arms) that the right
// one's `model` hangs on.
void* LeftModel(void* model) {
    void* player = *g_player;
    void* shields[2];
    ViewNodes(player, *g_shieldNode, shields);
    void* arms = VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true);
    for (void* node = model; node; node = At<void*>(node, kNodeParent)) {
        if (node == arms) return shields[1];
    }
    return shields[0];
}

// Whether the left gun of the player's pair is the one `process` is asked about: the gun being fired, else the
// last one pulled, since the muzzle flash is hung a moment after its shot; of two firing together, each in turn.
bool LeftFires(void* process) {
    if (g_firingGun) return g_firingLeft;
    void* player = *g_player;
    if (!player || At<void*>(player, ActorField(kActorProcess)) != process) return false;
    const int hands = FiringHands(player);
    static std::atomic<unsigned> turn{0};
    return hands == kBothHands ? (++turn & 1) != 0 : hands == kLeftHand;
}

void* FiringNodeHook(void* process, void** holder) {
    void* node = g_origFiringNode(process, holder);
    void* loaded = (node && holder) ? *holder : nullptr;
    void* root = loaded ? At<void*>(loaded, 8) : nullptr;
    if (root && LeftFires(process)) root = LeftModel(root);
    void* barrel = root ? g_objectByName(root, &g_projectileNode->ptr, true) : nullptr;
    if (root && !barrel) barrel = g_objectByName(root, &g_partProjectileNode->ptr, true);
    if (!barrel && g_origBowNockNode) barrel = EmptyNock(process, holder);
    return barrel ? barrel : node;
}

// The engine's bow nock node ("WEAPON", where a bow's arrow hangs), except under a
// held gun: a gun is a crossbow and hangs on WEAPON itself, so it answers with the
// gun's firing node. With an arrow as the current ammo, the arrow detach empties
// this node, and WEAPON emptied took the gun out of the hand until a re-equip.
// UseWeapon's aim check also starts here, so an empty one (an embedded gun) stands.
// See docs/commentary/tes_runtime_guns.md#arrow-detach
void* BowNockNodeHook(void* process, void** holder) {
    if (!g_guns.count(ProcessWeapon(process))) return g_origBowNockNode(process, holder);
    if (void* nock = EmptyNock(process, holder)) return nock;
    return FiringNodeHook(process, holder);
}

// A drawn weapon's tread starts once the engine's draw has moved the model into the hand.
// See: docs/commentary/asset_convert_falloutnv.md#treads
struct TreadTask : TaskDelegate {
    void* actor;
    explicit TreadTask(void* a) : actor(a) {}
    void Run() override { PlayTreadSequence(actor, true); }
    void Dispose() override { delete this; }
};

// The hands whose gun parts a clip's part event moves: of a pair's attack, those that fire.
int PartHands(void* actor, void* tag) {
    if (!HoldsPair(actor)) return kRightHand;
    return std::strstr(static_cast<const char*>(tag), "attack") ? FiringHands(actor) : kBothHands;
}

int ProcessEventHook(int which, void* sink, void* evn, void* src) {
    if (evn && sink) {
        void* tag = At<void*>(evn, kEventTag);
        void* actor = static_cast<char*>(sink) - kAnimSinkOffset;
        void* weapon = nullptr;
        if (tag) NoteTag(actor, tag);
        if (tag && GunOf(actor, &weapon)) PlayPartSequence(actor, tag, PartHands(actor, tag));
        if (tag == g_sheatheTag->ptr) PlayTreadSequence(actor, false);
        if (tag == g_shotTag->ptr && OnShot(actor)) return kEventNotifyContinue;
        if (tag == g_drawTag->ptr) OnDraw(actor);
        if (tag == g_reloadEndTag->ptr) OnReloadEnd(actor);
        if (tag == g_jamEndTag->ptr) EndJam(actor);
        if (tag == g_ejectTag->ptr) OnEject(actor);
        if (tag == g_attachTag->ptr || tag == g_drawTag->ptr) ShowHeld(actor, true);
        if (tag == g_attackEndTag->ptr) {
            Hold(actor, false);
            Hold(actor, false, true);
            StopAttackLoop(actor);
        }
        if (IsPlayer(actor) && (tag == g_fireEndTag->ptr || tag == g_attackEndTag->ptr ||
                                (tag == g_reloadEndTag->ptr && !JamFollows(actor)))) {
            ZoomNoteFiring(false);
            ZoomNoteReloading(false);
            GunPitchNoteAction(false);
        }
        if (tag == g_equipTag->ptr) {
            if (IsPlayer(actor)) {
                GunPitchNoteAction(true);
                ZoomNoteReloading(true);
            }
            RunOnMainThread(new EquipCheckTask(actor));
        }
    }
    if (evn && sink && At<void*>(evn, kEventTag) == g_drawTag->ptr) {
        RunOnMainThread(new TreadTask(static_cast<char*>(sink) - kAnimSinkOffset));
    }
    return g_origProcessEvent[which](sink, evn, src);
}

int CharacterProcessEvent(void* sink, void* evn, void* src) {
    return ProcessEventHook(0, sink, evn, src);
}

int PlayerProcessEvent(void* sink, void* evn, void* src) {
    return ProcessEventHook(1, sink, evn, src);
}

bool PatchSlot(int which, std::uint64_t id, const char* name, void* replacement) {
    auto* vt = reinterpret_cast<void**>(Resolve(name, id, nullptr));
    g_origProcessEvent[which] =
        reinterpret_cast<ProcessEventFn>(PatchVtableSlot(vt, 1, replacement, name));
    return g_origProcessEvent[which] != nullptr;
}

void* PlayerWithGun() {
    void* player = g_player ? *g_player : nullptr;
    void* weapon = nullptr;
    return (player && GunOf(player, &weapon)) ? player : nullptr;
}

bool SendToGraph(void* actor, const FixedString& name) {
    void* holder = static_cast<char*>(actor) + kGraphHolderOffset;
    void* p = name.ptr;
    return VCall<NotifyGraphFn>(holder, kVtNotifyGraph)(holder, &p);
}

// Sends TES4GunReloadRequest to the player's graph (the root enters the
// reload state on it; the fire machine takes it mid-burst); the dry fire
// when no round can be loaded.
struct ReloadTask : TaskDelegate {
    void Run() override {
        void* player = PlayerWithGun();
        if (!player) return;
        void* weapon = nullptr;
        const Gun* gun = GunOf(player, &weapon);
        if (gun->traits.hopper) {
            RaiseOnReload(player);
        } else if (!FindRound(player, *gun)) {
            DryFire(player, *gun);
        } else if (SendToGraph(player, *g_reloadEvent)) {
            GunPitchNoteAction(true);
            ZoomNoteReloading(true);
        }
    }
    void Dispose() override { delete this; }
};

// The zoom key's edge, then one blend frame per poll, on the main thread.
struct ZoomTask : TaskDelegate {
    bool zoomed, edge;
    ZoomTask(bool z, bool e) : zoomed(z), edge(e) {}
    void Run() override {
        if (edge) ZoomSet(zoomed && !HoldsPair(*g_player));
        if (ZoomActive()) ZoomTick();
    }
    void Dispose() override { delete this; }
};

// The bash key's edge, on the main thread; a menu takes the press, never the release.
struct BashTask : TaskDelegate {
    bool down;
    explicit BashTask(bool d) : down(d) {}
    void Run() override {
        const auto paused = PeerCalls().gamePaused;
        void* player = down ? PlayerWithGun() : *g_player;
        if (player && !(down && paused && paused())) BashKeyChanged(player, down);
    }
    void Dispose() override { delete this; }
};

// The [Guns] keys (settings.h), as the MCM sets them.
std::atomic<int> g_reloadKey{kGunsReloadKey.fallback};
std::atomic<int> g_zoomKey{kGunsZoomKey.fallback};
std::atomic<int> g_bashKey{kGunsBashKey.fallback};

DWORD WINAPI KeyThread(LPVOID) {
    bool reloadDown = false, zoomDown = false, bashDown = false;
    for (;;) {
        Sleep(16);
        const bool r = GameKeyDown(g_reloadKey);
        if (r && !reloadDown) RunOnMainThread(new ReloadTask());
        reloadDown = r;
        const bool z = GameKeyDown(g_zoomKey);
        if (z != zoomDown || ZoomActive()) RunOnMainThread(new ZoomTask(z, z != zoomDown));
        zoomDown = z;
        const bool b = GameKeyDown(g_bashKey);
        if (b != bashDown) RunOnMainThread(new BashTask(b));
        bashDown = b;
    }
}

}  // namespace

void* PlayerGunProjectile() {
    void* weapon = nullptr;
    const Gun* gun = g_player && *g_player ? GunOf(*g_player, &weapon) : nullptr;
    return gun ? gun->projectile : nullptr;
}

bool InstallFire() {
    const std::uintptr_t fire = Resolve("TESObjectWEAP::Fire", ids::kWeaponFire, nullptr);
    const std::uintptr_t equipped = Resolve("AIProcess::GetEquippedObject", ids::kProcessEquipped, nullptr);
    const std::uintptr_t equip = Resolve("Actor.EquipItem", ids::kEquipItemNative, nullptr);
    const std::uintptr_t count = Resolve("ObjectReference.GetItemCount", ids::kGetItemCountNative, nullptr);
    const std::uintptr_t launch = Resolve("Projectile::Launch", ids::kProjectileLaunch, nullptr);
    const std::uintptr_t action = Resolve("Actor::PerformAction", ids::kPerformAction, nullptr);
    const std::uintptr_t byName = Resolve("NiAVObject::GetObjectByName", ids::kObjectByName, nullptr);
    const std::uintptr_t firingNode = Resolve("CrossbowFiringNode", ids::kCrossbowFiringNode, nullptr);
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    const bool zoom = InstallZoom();
    if (!fire || !equipped || !equip || !count || !action || !byName || !g_player || !zoom) {
        Log("fire: an address is unresolved; guns will not fire");
        return false;
    }
    g_fire = reinterpret_cast<FireFn>(fire);
    g_equipped = reinterpret_cast<EquippedFn>(equipped);
    g_equip = reinterpret_cast<EquipFn>(equip);
    g_unequip = reinterpret_cast<EquipFn>(Resolve("Actor.UnequipItem", ids::kUnequipItemNative, nullptr));
    g_count = reinterpret_cast<CountFn>(count);
    g_origAction = reinterpret_cast<ActionFn>(action);
    g_objectByName = reinterpret_cast<ObjectByNameFn>(byName);
    g_loadedRoundNode.reset(new FixedString("##NifRound"));
    g_weaponNode.reset(new FixedString("WEAPON"));
    g_shieldNode.reset(new FixedString("SHIELD"));
    g_attachTag.reset(new FixedString("TES4GunAttach"));
    g_ejectTag.reset(new FixedString("TES4GunEject"));
    g_shotTag.reset(new FixedString("arrowRelease"));
    g_drawTag.reset(new FixedString("weaponDraw"));
    g_sheatheTag.reset(new FixedString("weaponSheathe"));
    g_equipTag.reset(new FixedString("reloadStart"));
    g_soundPlay.reset(new FixedString("SoundPlay"));
    g_reloadEvent.reset(new FixedString("TES4GunReloadRequest"));
    g_jamEvent.reset(new FixedString("TES4GunJam"));
    g_jamEndTag.reset(new FixedString("TES4GunJamEnd"));
    g_fireEvent.reset(new FixedString("TES4GunFire"));
    g_reloadEndTag.reset(new FixedString("TES4GunReloadEnd"));
    g_fireEndTag.reset(new FixedString("TES4GunFireEnd"));
    g_attackEndTag.reset(new FixedString("TES4GunAttackEnd"));
    g_releaseEvent.reset(new FixedString("attackRelease"));
    g_drawCancelEvent.reset(new FixedString("returnToDefault"));
    if (!PatchSlot(0, ids::kCharacterAnimSinkVtable, "Character anim sink vtable",
                   reinterpret_cast<void*>(&CharacterProcessEvent)) ||
        !PatchSlot(1, ids::kPlayerAnimSinkVtable, "PlayerCharacter anim sink vtable",
                   reinterpret_cast<void*>(&PlayerProcessEvent))) {
        return false;
    }
    if (PatchAllCalls(action, reinterpret_cast<void*>(&ActionHook), "PerformAction") <= 0) return false;
    g_origLaunch = reinterpret_cast<LaunchFn>(launch);
    if (!launch || PatchAllCalls(launch, reinterpret_cast<void*>(&LaunchHook), "Projectile::Launch") <= 0) {
        g_origLaunch = nullptr;
        Log("fire: Projectile::Launch not hooked; grenades explode on contact");
    }
    g_projectileNode.reset(new FixedString("ProjectileNode"));
    g_partProjectileNode.reset(new FixedString("##ProjectileNode"));
    g_origFiringNode = reinterpret_cast<FiringNodeFn>(firingNode);
    if (!firingNode ||
        PatchAllCalls(firingNode, reinterpret_cast<void*>(&FiringNodeHook), "CrossbowFiringNode") <= 0) {
        Log("fire: firing node not patched; shots start at the hand");
    }
    g_origActionIdle = reinterpret_cast<ActionIdleFn>(Resolve("Action idle walk", ids::kActionIdle, nullptr));
    if (g_origActionIdle) {
        PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_origActionIdle), reinterpret_cast<void*>(&ActionIdleHook),
                      "Action idle walk");
    }
    g_setFiringNode = reinterpret_cast<SetFiringNodeFn>(Resolve("SetFiringNode", ids::kSetFiringNode, nullptr));
    const std::uintptr_t nockNode = Resolve("BowNockNode", ids::kBowNockNode, nullptr);
    g_origBowNockNode = reinterpret_cast<FiringNodeFn>(nockNode);
    if (!nockNode || PatchAllCalls(nockNode, reinterpret_cast<void*>(&BowNockNodeHook), "BowNockNode") <= 0) {
        Log("fire: bow nock node not patched; an arrow detach can empty a gun holder's hand");
    }
    if (!InstallHud() || !StartMainThreadTick(kHudTickMs, HudTick)) Log("fire: HUD magazine counter not installed");
    if (!InstallPairRounds()) Log("fire: UseAmmo not hooked; a pair with two kinds of round spends the equipped one");
    if (!InstallParts()) Log("fire: gun part sequences not installed");
    WatchSetting(kGunsReloadKey, [](int key) { g_reloadKey = key; });
    WatchSetting(kGunsZoomKey, [](int key) { g_zoomKey = key; });
    WatchSetting(kGunsBashKey, [](int key) { g_bashKey = key; });
    InstallGunBash();
    InstallGunCasings();
    CreateThread(nullptr, 0, KeyThread, nullptr, 0, nullptr);
    Log("fire: shot hook installed; reload key 0x%02x, zoom key 0x%02x, bash key 0x%02x", g_reloadKey.load(),
        g_zoomKey.load(), g_bashKey.load());
    return true;
}

bool IsPlayerActor(void* actor) { return IsPlayer(actor); }

bool IsGunRound(void* form) { return form && g_rounds.count(form) > 0; }

const std::vector<void*>* HeldRounds(void* actor, bool left) {
    void* weapon = nullptr;
    const Gun* gun = actor ? GunOf(actor, &weapon, left) : nullptr;
    return gun ? &gun->ammo : nullptr;
}

int CarriedRounds(void* actor, void* round) { return Carried(actor, round); }

void* Player() { return g_player ? *g_player : nullptr; }

void* CurrentAmmo(void* actor) {
    return VCall<void* (*)(void*)>(actor, IsVr() ? kVtGetCurrentAmmoVr : kVtGetCurrentAmmo)(actor);
}

void* HeldForm(void* actor, bool left) { return ProcessHeld(At<void*>(actor, ActorField(kActorProcess)), left); }

void EquipForm(void* actor, void* form) { g_equip(g_api.vm, 0, actor, form, false, true); }

void UnequipForm(void* actor, void* form) {
    if (g_unequip) g_unequip(g_api.vm, 0, actor, form, false, true);
}

void ShowChildren(void* node, bool show) {
    void** children = node ? NodeChildren(node) : nullptr;
    const std::uint16_t used = node ? NodeChildCount(node) : 0;
    for (std::uint16_t i = 0; children && i < used; ++i) {
        if (children[i]) SetNodeHidden(children[i], !show);
    }
}

void* PlayerGun() {
    void* weapon = nullptr;
    return g_player && *g_player && GunOf(*g_player, &weapon) ? weapon : nullptr;
}

float PlayerGunSightFov() {
    void* weapon = nullptr;
    const Gun* gun = g_player && *g_player ? GunOf(*g_player, &weapon) : nullptr;
    return gun ? gun->traits.sightFov : 0.0f;
}

const GunTraits* HeldGun(void* actor) {
    void* weapon = nullptr;
    const Gun* gun = actor ? GunOf(actor, &weapon) : nullptr;
    return gun ? &gun->traits : nullptr;
}

const GunTraits* TraitsOf(void* weapon) {
    const auto it = g_guns.find(weapon);
    return it == g_guns.end() ? nullptr : &it->second.traits;
}

void RegisterGunAmmo(void* weapon, std::vector<void*> ammo, void* projectile, const GunTraits& traits) {
    Gun& gun = g_guns[weapon];
    gun.form = weapon;
    gun.projectile = projectile;
    gun.traits = traits;
    gun.ammo = std::move(ammo);
    g_rounds.insert(gun.ammo.begin(), gun.ammo.end());
    if (!traits.drySound.empty()) gun.dry.reset(new FixedString(traits.drySound.c_str()));
}

}  // namespace tesruntime
