#include "mines.h"

#include <windows.h>

#include <cstdint>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "peers.h"
#include "ref_handle.h"

namespace tesruntime {

namespace {

using CheckFn = bool (*)(void* projectile);
using ActorQueryFn = bool (*)(void* vm, std::uint32_t stack, void* actor);
using ReactionFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* actor, void* other);

// FIGHT_REACTION values IsFightReactionAllowed (0x009c3930) accepts: Neutral, Enemy.
constexpr std::int32_t kReactionNeutral = 0;
constexpr std::int32_t kReactionEnemy = 1;

// The plugin's mine game settings (fMinesDelayMin, fMineExteriorRadiusMult,
// iProjectileMineShooterCanTrigger); `loaded` once a sidecar gave them.
struct MineSettings {
    bool loaded = false;
    float delay = 0.0f;
    float exteriorRadiusMult = 1.0f;
    bool shooterCanTrigger = false;
};

MineSettings g_settings;
// Skyrim's countdown before an explosion, for one that comes at once.
constexpr float kAtOnce = 0.01f;

struct PendingMine {
    std::uint32_t local;
    std::string file;
    bool detonated;
};

// Mine projectiles -> whether only a detonator sets them off (New Vegas's Detonates flag).
std::unordered_map<void*, bool> g_mines;
// Rounds lying armed, by their FormID, and those of them a detonator has been pressed for.
std::unordered_map<void*, std::uint32_t> g_watched;
std::unordered_set<std::uint32_t> g_pressed;
std::vector<PendingMine> g_pendingMines;
CheckFn g_origCheck = nullptr;
ActorQueryFn g_isDead = nullptr, g_isChild = nullptr, g_isFlying = nullptr, g_isGhost = nullptr;
ActorQueryFn g_isInterior = nullptr;
ReactionFn g_reaction = nullptr;
void** g_processLists = nullptr;
void** g_player = nullptr;

float DistanceSquared(void* a, void* b) {
    float sum = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const float d = At<float>(a, ids::kOffRefPosition + 4 * i) - At<float>(b, ids::kOffRefPosition + 4 * i);
        sum += d * d;
    }
    return sum;
}

// IsFightReactionAllowed (0x009c3930) and the loop's skips: a living actor
// that does not fly, is not child-sized or a ghost, and that the shooter (none:
// Neutral) is Neutral or Enemy to; the shooter itself only when the game allows.
bool Eligible(void* actor, void* shooter) {
    void* vm = g_api.vm;
    if (actor == shooter && !g_settings.shooterCanTrigger) return false;
    if (g_isDead(vm, 0, actor) || g_isFlying(vm, 0, actor) || g_isChild(vm, 0, actor) || g_isGhost(vm, 0, actor)) {
        return false;
    }
    const std::int32_t reaction = shooter ? g_reaction(vm, 0, shooter, actor) : kReactionNeutral;
    return reaction == kReactionNeutral || reaction == kReactionEnemy;
}

// The first eligible actor within `radiusSq` of the round: the high-process
// actors, then the player, whom Light Step keeps from setting off any but their own.
void* FindTrigger(void* round, float radiusSq, void* shooter) {
    void* lists = g_processLists ? *g_processLists : nullptr;
    const auto* handles = lists ? At<std::uint32_t*>(lists, ids::kOffHighActorHandles) : nullptr;
    const std::uint32_t count = handles ? At<std::uint32_t>(lists, ids::kOffHighActorCount) : 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        void* actor = RefFromHandle(handles[i]);
        if (!actor) continue;
        const bool hit = DistanceSquared(actor, round) < radiusSq && Eligible(actor, shooter);
        ReleaseRef(actor);
        if (hit) return actor;
    }
    void* player = g_player ? *g_player : nullptr;
    if (player != shooter && PerkHeld("lightstep")) return nullptr;
    return player && DistanceSquared(player, round) < radiusSq && Eligible(player, shooter) ? player : nullptr;
}

// The countdown a trigger starts: fMinesDelayMin, plus the round's timer times
// the actor's Explosives over 100 for a character (the 0x009c39e0 tail).
float Countdown(void* actor, float timer) {
    const auto level = PeerCalls().customSkillLevel;
    float explosives = 0.0f;
    if (level && level(actor, "explosives", &explosives)) return g_settings.delay + timer * explosives / 100.0f;
    return g_settings.delay;
}

void SetOff(void* round, float countdown) {
    g_watched.erase(round);
    At<float>(round, ActorField(ids::kOffProjectileCountdown)) = countdown;
}

// A charge waits for its detonator, whoever stands on it (Projectile::CheckExplosion, 0x009c3190).
bool ChargePressed(void* round) {
    const std::uint32_t id = At<std::uint32_t>(round, kFormID);
    g_watched[round] = id;
    if (!g_pressed.erase(id)) return false;
    SetOff(round, kAtOnce);
    Log("mines: charge %08X set off by its detonator", id);
    return true;
}

// Skyrim's proximity check, replaced for a converted mine's round.
bool CheckHook(void* round) {
    void* base = round ? At<void*>(round, ids::kOffRefBase) : nullptr;
    const auto mine = g_mines.find(base);
    if (mine == g_mines.end()) return g_origCheck(round);
    if (mine->second) return ChargePressed(round);
    if (!g_settings.loaded) return g_origCheck(round);
    float radius = At<float>(base, ids::kOffProjectileProximity);
    void* cell = At<void*>(round, ids::kOffRefCell);
    if (cell && !g_isInterior(g_api.vm, 0, cell)) radius *= g_settings.exteriorRadiusMult;
    void* shooter = RefFromHandle(At<std::uint32_t>(round, ActorField(ids::kOffProjectileShooter)));
    if (g_watched.emplace(round, At<std::uint32_t>(round, kFormID)).second) {
        Log("mines: watching %p, radius %.0f, shooter %p", round, radius, shooter);
    }
    void* actor = FindTrigger(round, radius * radius, shooter);
    if (shooter) ReleaseRef(shooter);
    if (!actor) return false;
    const float countdown = Countdown(actor, At<float>(base, ids::kOffProjectileTimer));
    SetOff(round, countdown);
    Log("mines: %p triggered by %p; explodes in %.2f s", round, actor, countdown);
    return true;
}

template <typename Fn>
Fn Native(const char* name, std::uint64_t id) {
    return reinterpret_cast<Fn>(Resolve(name, id, nullptr));
}

}  // namespace

void LoadMineSidecar(const Json& block) {
    if (!block.isObject()) return;
    for (const Json& p : block["projectiles"].items()) {
        const auto local = static_cast<std::uint32_t>(std::strtoul(p["id"].asString().c_str(), nullptr, 16));
        g_pendingMines.push_back({local, p["file"].asString(), p["detonated"].asNumber() > 0.0});
    }
    if (g_settings.loaded || !block["fMinesDelayMin"].isNumber()) return;
    g_settings.loaded = true;
    g_settings.delay = static_cast<float>(block["fMinesDelayMin"].asNumber());
    g_settings.exteriorRadiusMult = static_cast<float>(block["fMineExteriorRadiusMult"].asNumber(1.0));
    g_settings.shooterCanTrigger = block["iProjectileMineShooterCanTrigger"].asNumber() > 0.0;
}

void ResolveMines() {
    for (const PendingMine& p : g_pendingMines) {
        if (void* form = FormFromFile(p.local, p.file)) g_mines[form] = p.detonated;
    }
    Log("mines: %zu of %zu mine projectiles resolved", g_mines.size(), g_pendingMines.size());
}

void DetonateCharges(void* shooter) {
    int pressed = 0;
    for (auto it = g_watched.begin(); it != g_watched.end();) {
        void* const round = it->first;
        if (g_api.lookupForm(it->second) != round) {
            it = g_watched.erase(it);
            continue;
        }
        const auto mine = g_mines.find(At<void*>(round, ids::kOffRefBase));
        void* owner = RefFromHandle(At<std::uint32_t>(round, ActorField(ids::kOffProjectileShooter)));
        if (mine != g_mines.end() && mine->second && owner == shooter && g_pressed.insert(it->second).second) ++pressed;
        if (owner) ReleaseRef(owner);
        ++it;
    }
    Log("mines: %p pressed a detonator: %d charges", shooter, pressed);
}

bool InstallMines() {
    const std::uintptr_t check = Resolve("Projectile proximity check", ids::kProjectileProximityCheck, nullptr);
    g_isDead = Native<ActorQueryFn>("Actor.IsDead", ids::kActorIsDeadNative);
    g_isChild = Native<ActorQueryFn>("Actor.IsChild", ids::kActorIsChildNative);
    g_isFlying = Native<ActorQueryFn>("Actor.IsFlying", ids::kActorIsFlyingNative);
    g_isGhost = Native<ActorQueryFn>("Actor.IsGhost", ids::kActorIsGhostNative);
    g_isInterior = Native<ActorQueryFn>("Cell.IsInterior", ids::kCellIsInteriorNative);
    g_reaction = Native<ReactionFn>("Actor.GetFactionReaction", ids::kActorFactionReactionNative);
    g_processLists = reinterpret_cast<void**>(Resolve("ProcessLists singleton", ids::kProcessListsSingleton, nullptr));
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    if (!check || !g_isDead || !g_isChild || !g_isFlying || !g_isGhost || !g_isInterior || !g_reaction ||
        !g_processLists || !g_player) {
        Log("mines: an address is unresolved; mines keep Skyrim's rune trigger");
        return false;
    }
    g_origCheck = reinterpret_cast<CheckFn>(check);
    return PatchAllCalls(check, reinterpret_cast<void*>(&CheckHook), "Projectile proximity check") > 0;
}

}  // namespace tesruntime
