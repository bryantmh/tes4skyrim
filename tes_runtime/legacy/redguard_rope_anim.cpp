#include "redguard_rope_anim.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <mutex>

#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "game_calls_internal.h"
#include "guns.h"
#include "ids.h"
#include "log.h"
#include "sever_limb.h"

namespace tesruntime::redguard {

namespace {

using mw::gamecalls::PlayerRef;

// rope_graph_redguard.py's events and variables.
constexpr const char* kHang = "RGRopeHang";
constexpr const char* kClimbUp = "RGRopeClimbUp";
constexpr const char* kClimbDown = "RGRopeClimbDown";
constexpr const char* kStop = "RGRopeStop";
constexpr const char* kLeanVar = "fRGRopeLean";
constexpr const char* kKickVar = "fRGRopeKick";

constexpr std::uint32_t kPlayerId = 0x14;
constexpr int kTickMs = 8;
constexpr float kMaxFrame = 0.1f;
// The swing speed (units a second) at which the legs are thrown all the way,
// and how fast they follow it (e-folds a second).
constexpr float kFullKick = 330.0f;
constexpr float kKickRate = 7.0f;
// A climb that stops goes on playing this long, so a tapped key does not flicker it.
constexpr float kClimbHold = 0.15f;
constexpr float kGravity = 9.8f * mw::ids::kHavokToGame;
// A rope let go swings on, losing this share of its speed a second, until it is this still.
constexpr float kLooseDamping = 0.8f;
constexpr float kStill = 0.01f;
// NiAVObject's local transform: a row-major 3x3 acting on column vectors, then the place; and its world rotation.
constexpr std::size_t kLocalRotate = 0x48;
constexpr std::size_t kLocalTranslate = 0x6c;
constexpr std::size_t kWorldRotate = 0x7c;
// The rope drawn in the first-person hands reaches this far either side of the grip.
constexpr float kHandRopeReach = 28.0f;
// Actor's draw/sheathe virtual (bool draw): Actor.DrawWeapon jumps to it with
// true, [vtable+0x530] on 1.6.1170, 1.7.104 and 1.5.97, [vtable+0x540] on VR.
constexpr std::size_t kSlotDrawWeapon = 0xa6;
constexpr std::size_t kSlotDrawWeaponVr = 0xa8;

// Actor's BSTEventSink<BSAnimationGraphEvent> (+0x30 on every build), whose
// slot 1 takes each event the actor's graph raises.
constexpr std::size_t kAnimSink = 0x30;
constexpr std::size_t kSlotProcessEvent = 1;
// ActorState's second word on 1.6.x (ActorField): the weapon state in bits 5-7, 5 sheathing.
constexpr std::size_t kActorState2 = 0xcc;
constexpr std::uint32_t kWeaponStateShift = 5;
constexpr std::uint32_t kWeaponStateMask = 7u << kWeaponStateShift;
constexpr std::uint32_t kSheathing = 5u << kWeaponStateShift;
// How long the engine has to begin a sheathe by itself.
constexpr float kSheatheWait = 0.1f;

// BSAnimationGraphEvent: BSFixedString tag, the graph's holder, BSFixedString payload.
struct GraphEvent {
    void* tag;
    void* holder;
    void* payload;
};

using WeaponDrawnFn = bool (*)(void* vm, std::uint32_t stack, void* actor);

WeaponDrawnFn g_weaponDrawn = nullptr;

std::mutex g_lock;
RopeShow g_show;  // written by the physics step

// Main thread only.
RopeShow g_rope;             // the rope drawn swinging: held, or let go and settling
const char* g_playing = nullptr;
float g_kick = 0.0f;
int g_climb = 0;             // the climb playing, and how long it still does once it stopped
float g_climbLeft = 0.0f;
float g_stowing = 0.0f;      // seconds left for the engine to begin the sheathe it was asked for; 0 none is due
bool g_redraw = false;       // a weapon was put away for the rope: drawn again on landing
void* g_handRope = nullptr;  // the copy of the held rope in the first-person hands, and whose copy it is
std::uint32_t g_handRopeRef = 0;
long long g_last = 0;

void DrawWeapon(void* player, bool draw) {
    VCall<void (*)(void*, bool)>(player, IsVr() ? kSlotDrawWeaponVr : kSlotDrawWeapon)(player, draw);
}

// A sheathe ends when the graph raises weaponSheathe, which moves the weapon
// out of the hand. The rope's pose has no sheathe clip, so it is raised here;
// and a jump's pose does not begin one, so a catch in the air begins it here.
void FinishStowing(void* player, float dt) {
    if (g_stowing <= 0.0f) return;
    g_stowing -= dt;
    std::uint32_t& state = At<std::uint32_t>(player, ActorField(kActorState2));
    if ((state & kWeaponStateMask) != kSheathing) {
        if (g_stowing > 0.0f) return;
        state = (state & ~kWeaponStateMask) | kSheathing;
    }
    g_stowing = 0.0f;
    FixedString tag("weaponSheathe"), none("");
    GraphEvent event{tag.ptr, player, none.ptr};
    VCall<int (*)(void*, const void*, void*)>(static_cast<char*>(player) + kAnimSink, kSlotProcessEvent)(
        static_cast<char*>(player) + kAnimSink, &event, nullptr);
}

void* RopeModel(const RopeShow& r) {
    void* ref = r.ref ? mw::gamecalls::RefByRuntimeId(r.ref) : nullptr;
    return ref ? VCall<void* (*)(void*)>(ref, kVtGet3D)(ref) : nullptr;
}

// The rotation of a rope swung to `angle` toward `yaw`, about the axis across
// the swing (dy, -dx, 0): a positive angle carries the rope's end toward `yaw`.
void SwingTurn(float yaw, float angle, float turn[9]) {
    const float ax = std::cos(yaw), ay = -std::sin(yaw);
    const float s = std::sin(angle), c = std::cos(angle), t = 1.0f - c;
    const float out[9] = {t * ax * ax + c, t * ax * ay, s * ay,
                          t * ax * ay, t * ay * ay + c, -s * ax,
                          -s * ay, s * ax, c};
    std::memcpy(turn, out, sizeof out);
}

// Turns the rope's model about its top to the swing's angle.
void TurnRope(const RopeShow& r, float angle) {
    void* node = RopeModel(r);
    if (!node) return;
    SwingTurn(r.yaw, angle, &At<float>(node, kLocalRotate));
    UpdateNode(node);
}

bool HasChild(void* node, void* child) {
    bool found = false;
    ForEachChild(node, [&](void* c) { found |= c == child; });
    return found;
}

void DropHandRope(void* player) {
    void* model = player && g_handRope ? VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true) : nullptr;
    if (model && HasChild(model, g_handRope)) DetachNode(model, g_handRope);
    g_handRope = nullptr;
    g_handRopeRef = 0;
}

// Shows the copy's shapes at the hands only: each is an equal share of the
// rope's length, from the top down (redguard_movement.py rope_model).
void ShowShapesAtHands(const RopeShow& r) {
    float count = 0.0f, i = 0.0f;
    ForEachChild(g_handRope, [&](void*) { ++count; });
    ForEachChild(g_handRope, [&](void* shape) {
        const float from = i++ / count * r.length, to = i / count * r.length;
        SetNodeHidden(shape, to < r.hold - kHandRopeReach || from > r.hold + kHandRopeReach);
    });
}

// The engine sorts the first-person model by a depth of its own, before
// everything in the world, so the world's rope is always drawn behind the
// fingers. The part in the hands is a copy that belongs to that model, placed
// where the clips' hands are.
void HoldHandRope(void* player, const RopeShow& r) {
    void* model = FirstPersonShown(player);
    if (!model || g_handRopeRef != r.ref || !HasChild(model, g_handRope)) DropHandRope(player);
    if (!model) return;
    if (!g_handRope) {
        void* rope = RopeModel(r);
        g_handRope = rope ? CloneNode(rope) : nullptr;
        if (!g_handRope) return;
        g_handRopeRef = r.ref;
        AttachNode(model, g_handRope);
    }
    float turn[9];
    SwingTurn(r.yaw, r.angle, turn);
    const float* facing = &At<float>(model, kWorldRotate);
    float* local = &At<float>(g_handRope, kLocalRotate);
    float* place = &At<float>(g_handRope, kLocalTranslate);
    const float grip[3] = {0.0f, kBodyBehindFirst, kHandHeight};
    for (int row = 0; row < 3; ++row) {
        for (int col = 0; col < 3; ++col) {
            local[row * 3 + col] = facing[row] * turn[col] + facing[3 + row] * turn[3 + col] + facing[6 + row] * turn[6 + col];
        }
        place[row] = grip[row] + local[row * 3 + 2] * r.hold;
    }
    ShowShapesAtHands(r);
    UpdateNode(g_handRope);
}

// A rope let go: a pendulum of its own until it hangs still.
void SwingLoose(float dt) {
    if (!g_rope.ref) return;
    g_rope.speed += (-(kGravity / std::max(g_rope.hold, 40.0f)) * std::sin(g_rope.angle) -
                     kLooseDamping * g_rope.speed) * dt;
    g_rope.angle += g_rope.speed * dt;
    const bool still = std::fabs(g_rope.angle) < kStill && std::fabs(g_rope.speed) < kStill;
    TurnRope(g_rope, still ? 0.0f : g_rope.angle);
    if (still) g_rope = RopeShow{};
}

// Sends the event of what the player does now, once the graph has taken it.
void Play(const char* event) {
    if (g_playing == event) return;
    if (mw::Hooks().sendAnimEvent && mw::Hooks().sendAnimEvent(kPlayerId, event)) {
        g_playing = event;
        Log("rope: animation %s", event);
    }
}

// The event of the climb under way, or of hanging still.
const char* Pose(int climb, float dt) {
    g_climbLeft = climb ? kClimbHold : g_climbLeft - dt;
    if (climb || g_climbLeft <= 0.0f) g_climb = climb;
    return g_climb > 0 ? kClimbUp : g_climb < 0 ? kClimbDown : kHang;
}

void Hold(void* player, const RopeShow& show, float dt) {
    if (!g_rope.held) {
        g_kick = 0.0f;
        g_climb = 0;
        if (g_weaponDrawn && g_weaponDrawn(mw::PapyrusVm(), 0, player)) {
            g_redraw = true;
            g_stowing = kSheatheWait;
            DrawWeapon(player, false);
        }
    }
    FinishStowing(player, dt);
    if (g_rope.ref && g_rope.ref != show.ref) TurnRope(g_rope, 0.0f);
    g_rope = show;
    const float along = std::cos(At<float>(player, ids::kOffRefRotZ) - show.yaw);
    const float kick = std::clamp(show.speed * show.hold / kFullKick, -1.0f, 1.0f) * along;
    g_kick += (kick - g_kick) * (1.0f - std::exp(-kKickRate * dt));
    SetActorGraphFloat(player, kLeanVar, show.angle * along);
    SetActorGraphFloat(player, kKickVar, g_kick);
    Play(Pose(show.climb, dt));
    TurnRope(show, show.angle);
    HoldHandRope(player, show);
}

void LetGo(void* player) {
    g_rope.held = false;
    DropHandRope(player);
    if (g_playing) Play(kStop);
    g_playing = nullptr;
}

void Tick() {
    RopeShow show;
    {
        std::lock_guard<std::mutex> hold(g_lock);
        show = g_show;
    }
    if (!show.held && !g_rope.ref && !g_redraw) return;
    const float dt = SecondsSince(&g_last, kMaxFrame);
    void* player = PlayerRef();
    if (!player) return;
    if (show.held) {
        Hold(player, show, dt);
        return;
    }
    if (g_rope.held) LetGo(player);
    SwingLoose(dt);
    if (g_redraw && mw::Hooks().onFloor && mw::Hooks().onFloor(kPlayerId)) {
        g_redraw = false;
        DrawWeapon(player, true);
    }
}

}  // namespace

void* FirstPersonShown(void* player) {
    void* shown = VCall<void* (*)(void*)>(player, kVtGet3D)(player);
    void* first = VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true);
    return shown == first ? first : nullptr;
}

bool InstallRopeAnim() {
    g_weaponDrawn = mw::gamecalls::Native<WeaponDrawnFn>("Actor.IsWeaponDrawn", mw::ids::kActorWeaponDrawn);
    return ResolveGraphSetters() && ResolveNodeUpdate() && ResolveNodeClone() && StartMainThreadTick(kTickMs, Tick);
}

void ShowRope(const RopeShow& show) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_show = show;
}

void ForgetRope() {
    std::lock_guard<std::mutex> hold(g_lock);
    g_show = RopeShow{};
    g_rope = RopeShow{};
    DropHandRope(PlayerRef());
    g_playing = nullptr;
    g_redraw = false;
    g_stowing = 0.0f;
}

}  // namespace tesruntime::redguard
