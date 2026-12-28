#include "redguard_rope_anim.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <mutex>

#include "addresses.h"
#include "camera_frame.h"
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
constexpr const char* kGrab = "RGRopeGrab";
constexpr const char* kHang = "RGRopeHang";
constexpr const char* kClimbUp = "RGRopeClimbUp";
constexpr const char* kClimbDown = "RGRopeClimbDown";
constexpr const char* kRelease = "RGRopeRelease";
constexpr const char* kStop = "RGRopeStop";
constexpr const char* kKickVar = "fRGRopeKick";

// Each pose is a blend over the rope's lean, by a variable of its own.
struct PoseLean {
    const char* event;
    const char* variable;
};
constexpr PoseLean kPoses[] = {{kHang, "fRGRopeLeanHang"}, {kClimbUp, "fRGRopeLeanUp"}, {kClimbDown, "fRGRopeLeanDown"},
                               {kGrab, "fRGRopeLeanGrab"}, {kRelease, "fRGRopeLeanRelease"}};
constexpr std::size_t kPoseCount = std::size(kPoses);
// The leans and kicks a clip is made for (rope_clips_redguard.py LEANS, KICKS).
constexpr float kLeans[] = {-1.4f, -0.95f, -0.47f, 0.0f, 0.47f, 0.95f, 1.4f};
constexpr float kKicks[] = {-1.0f, 0.0f, 1.0f};
// A pose begins on one clip alone, and leans as the rope does once its neighbor has been read from disk.
constexpr float kClipLoads = 0.08f;
constexpr float kLeanEases = 0.2f;

constexpr std::uint32_t kPlayerId = 0x14;
constexpr int kTickMs = 8;
constexpr float kMaxFrame = 0.1f;
// The swing speed (units a second) at which the legs are thrown all the way,
// and how fast they follow it (e-folds a second).
constexpr float kFullKick = 330.0f;
constexpr float kKickRate = 7.0f;
// A climb that stops goes on playing this long, so a tapped key does not flicker it.
constexpr float kClimbHold = 0.15f;
// How long taking hold plays before the hang (rope_clips_redguard.py GRAB_SECONDS), and letting go before the pose the
// engine wants of him then.
constexpr float kGrabSeconds = 0.45f;
constexpr float kReleaseSeconds = 0.2f;
constexpr float kGravity = 9.8f * mw::ids::kHavokToGame;
// A rope let go swings on, losing this share of its speed a second, until it is this still.
constexpr float kLooseDamping = 0.8f;
constexpr float kStill = 0.01f;
// NiAVObject's local transform, a row-major 3x3 acting on column vectors, the place and the scale; and its world rotation
// and scale.
constexpr std::size_t kLocalRotate = 0x48;
constexpr std::size_t kLocalTranslate = 0x6c;
constexpr std::size_t kLocalScale = 0x78;
constexpr std::size_t kWorldRotate = 0x7c;
constexpr std::size_t kWorldScale = 0xac;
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
float g_lean = 0.0f;
// The clip each pose began on, the hang's kick likewise, and the seconds since.
float g_leanFrom[kPoseCount] = {};
float g_kickFrom = 0.0f;
float g_poseSince[kPoseCount] = {};
int g_climb = 0;             // the climb playing, and how long it still does once it stopped
float g_climbLeft = 0.0f;
float g_grabLeft = 0.0f;     // seconds taking hold, or letting go, still plays
float g_releaseLeft = 0.0f;
float g_tilt[2] = {};        // how far over the rope hung when it was caught (UpOf's x and y)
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

// Which way a rope swung to `angle` toward `yaw` runs up: a positive angle carries its end toward `yaw`.
void UpOf(float yaw, float angle, float up[3]) {
    up[0] = -std::sin(angle) * std::sin(yaw);
    up[1] = -std::sin(angle) * std::cos(yaw);
    up[2] = std::cos(angle);
}

// The rotation that brings an upright rope to run up along `up`, without a twist of its own.
void TurnTo(const float up[3], float turn[9]) {
    const float x = up[0], y = up[1], z = up[2], k = 1.0f / (1.0f + z);
    const float out[9] = {1.0f - x * x * k, -x * y * k, x, -x * y * k, 1.0f - y * y * k, y, -x, -y, z};
    std::memcpy(turn, out, sizeof out);
}

// Turns the rope's model about its top to run up along `up`.
void TurnRope(const RopeShow& r, const float up[3]) {
    void* node = RopeModel(r);
    if (!node) return;
    TurnTo(up, &At<float>(node, kLocalRotate));
    UpdateNode(node);
}

void TurnRope(const RopeShow& r, float angle) {
    float up[3];
    UpOf(r.yaw, angle, up);
    TurnRope(r, up);
}

bool HasChild(void* node, void* child) {
    bool found = false;
    ForEachChild(node, [&](void* c) { found |= c == child; });
    return found;
}

// Hides (`hide`) or shows the rope's shapes at the hands, and the others the opposite way: each is an equal share of the
// rope's length, from the top down (redguard_movement.py rope_model).
void ShapesAtHands(void* rope, const RopeShow& r, bool hide) {
    float count = 0.0f, i = 0.0f;
    ForEachChild(rope, [&](void*) { ++count; });
    ForEachChild(rope, [&](void* shape) {
        const float from = i++ / count * r.length, to = i / count * r.length;
        const bool away = to < r.hold - kHandRopeReach || from > r.hold + kHandRopeReach;
        SetNodeHidden(shape, away != hide);
    });
}

// The copy in the hands goes, and the world's rope is drawn whole again.
void DropHandRope(void* player) {
    if (!g_handRopeRef) return;
    void* model = player ? VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true) : nullptr;
    if (model && g_handRope && HasChild(model, g_handRope)) DetachNode(model, g_handRope);
    RopeShow r;
    r.ref = g_handRopeRef;
    if (void* rope = RopeModel(r)) ForEachChild(rope, [](void* shape) { SetNodeHidden(shape, false); });
    g_handRope = nullptr;
    g_handRopeRef = 0;
}

// Where the hands of the clips hold on, `ahead` of `model`, in the world.
void GripOf(void* model, float ahead, float grip[3]) {
    const float* turn = &At<float>(model, kWorldRotate);
    const float* stands = &At<float>(model, kWorldTranslate);
    const float scale = At<float>(model, kWorldScale);
    for (int i = 0; i < 3; ++i) grip[i] = stands[i] + scale * (turn[3 * i + 1] * ahead + turn[3 * i + 2] * kHandHeight);
}

// The engine sorts the first-person model by a depth of its own, before everything in the world, so the world's rope is
// always drawn behind the fingers. The part in the hands is a copy that belongs to that model, in the same place, and
// the world's rope leaves that part out.
void HoldHandRope(void* player, void* model, const RopeShow& r, const float up[3], const float grip[3], float length) {
    if (!model || g_handRopeRef != r.ref || !HasChild(model, g_handRope)) DropHandRope(player);
    void* rope = model ? RopeModel(r) : nullptr;
    if (!rope) return;
    if (!g_handRope) {
        g_handRope = CloneNode(rope);
        if (!g_handRope) return;
        g_handRopeRef = r.ref;
        AttachNode(model, g_handRope);
    }
    ShapesAtHands(g_handRope, r, false);
    ShapesAtHands(rope, r, true);
    float turn[9];
    TurnTo(up, turn);
    const float* facing = &At<float>(model, kWorldRotate);
    const float* stands = &At<float>(model, kWorldTranslate);
    const float scale = At<float>(model, kWorldScale);
    float* local = &At<float>(g_handRope, kLocalRotate);
    float* place = &At<float>(g_handRope, kLocalTranslate);
    for (int row = 0; row < 3; ++row) {
        place[row] = 0.0f;
        for (int col = 0; col < 3; ++col) {
            local[row * 3 + col] = facing[row] * turn[col] + facing[3 + row] * turn[3 + col] + facing[6 + row] * turn[6 + col];
            place[row] += facing[3 * col + row] * (grip[col] + up[col] * length - stands[col]) / scale;
        }
    }
    At<float>(g_handRope, kLocalScale) = 1.0f / scale;
    UpdateNode(g_handRope);
}

// The held rope runs from its top through his hands where they are drawn this frame. Turned to the swing's own angle it
// stood where he was a frame ago, up to a rope's width beside them.
// See: docs/commentary/tes4_export_redguard.md#rope-animation
void HoldRope(void* player, const RopeShow& r) {
    void* first = FirstPersonShown(player);
    void* model = first ? first : VCall<void* (*)(void*)>(player, kVtGet3D)(player);
    if (!model) return;
    float grip[3], up[3], length = 0.0f;
    GripOf(model, first ? kBodyBehindFirst : kBodyBehind, grip);
    for (int i = 0; i < 3; ++i) {
        up[i] = r.top[i] - grip[i];
        length += up[i] * up[i];
    }
    length = std::max(std::sqrt(length), 1.0f);
    for (float& v : up) v /= length;
    TurnRope(r, up);
    HoldHandRope(player, first, r, up, grip, length);
}

// The rope while his hands still come to it: from how it hung to how he will hold it.
void MeetRope(void* player, const RopeShow& r) {
    DropHandRope(player);
    float up[3];
    UpOf(r.yaw, r.angle, up);
    for (int i = 0; i < 2; ++i) up[i] += (g_tilt[i] - up[i]) * r.settle;
    up[2] = std::sqrt(std::max(1.0f - up[0] * up[0] - up[1] * up[1], 0.0f));
    TurnRope(r, up);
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

template <std::size_t N>
float Nearest(const float (&clips)[N], float value) {
    return *std::min_element(std::begin(clips), std::end(clips),
                             [&](float a, float b) { return std::fabs(a - value) < std::fabs(b - value); });
}

// From the clip a pose began on to `value`, `since` seconds in.
float EaseOff(float from, float value, float since) {
    const float t = std::clamp((since - kClipLoads) / kLeanEases, 0.0f, 1.0f);
    return from + (value - from) * t * t * (3.0f - 2.0f * t);
}

// Skyrim reads a clip as the blend first wants it, and until then shows the others alone: a pose begun between two clips
// showed the wrong one for some frames. See: docs/commentary/tes4_export_redguard.md#rope-animation
void WriteLeans(void* player) {
    for (std::size_t i = 0; i < kPoseCount; ++i) {
        SetActorGraphFloat(player, kPoses[i].variable, EaseOff(g_leanFrom[i], g_lean, g_poseSince[i]));
    }
    SetActorGraphFloat(player, kKickVar, EaseOff(g_kickFrom, g_kick, g_poseSince[0]));
}

void BeginPose(void* player, const char* event) {
    for (std::size_t i = 0; i < kPoseCount; ++i) {
        if (kPoses[i].event != event) continue;
        g_leanFrom[i] = Nearest(kLeans, g_lean);
        g_poseSince[i] = 0.0f;
        if (i == 0) g_kickFrom = Nearest(kKicks, g_kick);
    }
    WriteLeans(player);
}

// Sends the event of what the player does now, once the graph has taken it.
void Play(void* player, const char* event) {
    if (g_playing == event) return;
    BeginPose(player, event);
    if (mw::Hooks().sendAnimEvent && mw::Hooks().sendAnimEvent(kPlayerId, event)) {
        g_playing = event;
        Log("rope: animation %s", event);
    }
}

// The event of taking hold, of the climb under way, or of hanging still.
const char* Pose(int climb, float dt) {
    g_grabLeft -= dt;
    if (g_grabLeft > 0.0f) return kGrab;
    g_climbLeft = climb ? kClimbHold : g_climbLeft - dt;
    if (climb || g_climbLeft <= 0.0f) g_climb = climb;
    return g_climb > 0 ? kClimbUp : g_climb < 0 ? kClimbDown : kHang;
}

void Hold(void* player, const RopeShow& show, float dt) {
    if (!g_rope.held) {
        g_kick = 0.0f;
        g_climb = 0;
        g_grabLeft = kGrabSeconds;
        g_releaseLeft = 0.0f;
        float up[3];
        UpOf(g_rope.yaw, g_rope.ref == show.ref ? g_rope.angle : 0.0f, up);
        std::copy_n(up, 2, g_tilt);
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
    g_lean = show.angle * along;
    for (float& since : g_poseSince) since += dt;
    WriteLeans(player);
    Play(player, Pose(show.climb, dt));
}

void LetGo(void* player) {
    g_rope.held = false;
    DropHandRope(player);
    if (!g_playing) return;
    Play(player, kRelease);
    g_releaseLeft = kReleaseSeconds;
}

// The hands off the rope, the engine's own pose takes over.
void FinishRelease(void* player, float dt) {
    if (g_releaseLeft <= 0.0f || (g_releaseLeft -= dt) > 0.0f) return;
    Play(player, kStop);
    g_playing = nullptr;
}

// Once his model stands where this frame draws it.
void Frame(void* player) {
    if (!player || !g_rope.held) return;
    if (g_rope.settle > 0.0f) MeetRope(player, g_rope);
    else HoldRope(player, g_rope);
}

void Tick() {
    RopeShow show;
    {
        std::lock_guard<std::mutex> hold(g_lock);
        show = g_show;
    }
    if (!show.held && !g_rope.ref && !g_redraw && g_releaseLeft <= 0.0f) return;
    const float dt = SecondsSince(&g_last, kMaxFrame);
    void* player = PlayerRef();
    if (!player) return;
    if (show.held) {
        Hold(player, show, dt);
        return;
    }
    if (g_rope.held) LetGo(player);
    FinishRelease(player, dt);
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
    return ResolveGraphSetters() && ResolveNodeUpdate() && ResolveNodeClone() && AddCameraFrame(Frame) &&
           StartMainThreadTick(kTickMs, Tick);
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
    g_releaseLeft = 0.0f;
}

}  // namespace tesruntime::redguard
