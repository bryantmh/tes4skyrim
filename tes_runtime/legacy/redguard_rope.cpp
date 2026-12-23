// Redguard's ropes. UESP (Redguard:First Time Players): "To start swinging,
// alternate pressing the left and right arrow keys. The more you swing, the
// farther you can jump. ... The up and down arrow keys move you up and down
// the rope ... you cannot drop from the rope this way." Here strafe left and
// right pump the swing, forward and back climb, the swing turns with the
// player, and letting go (jump, or activating the rope again) keeps the
// swing's velocity. The rope is a pendulum under Skyrim's gravity; each
// physics step the controller is given the velocity that brings the player's
// hands to its point.
// See: docs/commentary/tes4_export_redguard.md#movement

#include "redguard_rope.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>

#include "activation.h"
#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "log.h"
#include "mod_event.h"
#include "redguard_rope_anim.h"

namespace tesruntime {

namespace {

namespace mwids = mw::ids;

constexpr const char* kGrabEvent = "RGRopeGrab";
constexpr const char* kLetGoEvent = "RGRopeLetGo";

// Skyrim's Havok gravity, 9.8 m/s^2, in game units.
constexpr float kGravity = 9.8f * mwids::kHavokToGame;
// The swing's own tuning (Redguard's rope constants are not in its data):
// climbing speed; the speed each alternating
// strafe adds; the widest swing; the swing's loss per second; how fast the
// swing turns to the player's facing; the shortest hold below the top.
// The body hangs this far behind the rope, so the rope passes before the
// chest, and farther in first person (kBodyBehindFirst), clear of the camera
// (rope_clips_redguard.THIRD).
constexpr float kBodyBehind = 17.0f;
// How fast that distance changes when the view does (e-folds a second).
constexpr float kViewRate = 8.0f;
constexpr float kClimbSpeed = 100.0f;
constexpr float kPumpKick = 0.5f;
constexpr float kMaxAngle = 1.4f;
constexpr float kDamping = 0.1f;
constexpr float kTurnRate = 1.5f;
constexpr float kMinHold = 40.0f;
// A player this far from the hold point was moved by something else (a load, a script): the rope lets go.
constexpr float kLostDistance = 400.0f;
// A player this far short of the hold point was stopped by collision: the swing stops where it hit.
constexpr float kBlocked = 16.0f;
// The strafe input that counts as a press.
constexpr float kPressed = 0.5f;
constexpr float kDefaultStep = 1.0f / 60.0f;
// How fast a catch draws the hands to the rope: the share of the way left, per second (e-fold).
constexpr float kSettleRate = 20.0f;
// The climb input that plays the climbing clips.
constexpr float kClimbing = 0.1f;
// The most steps a let-go waits for the controller to reach the air state.
constexpr int kReleaseSteps = 8;

// bhkCharacterController's state fields, the same on AE 1.6.1170 and 1.7.104,
// SE 1.5.97 and VR 1.4.15 (bhkCharacterStateInAir/OnGround slot 8):
//   +0x200 the context's current state; +0x21c the state wanted next (0xb none),
//          which 0xea0350 [1.7.104 0x1065f00] makes current
//   +0x31e set when InAir lands a body that is airborne but not falling
//          (0xf01fc2; the fall distance 0xe9eec0 is fall start - z): OnGround
//          then skips its no-ground ray until the body moves away (0xf025a0)
//   OnGround's no-ground ray writes want = 2 (InAir) at 0xf027e6
constexpr std::size_t kOffControllerState = 0x200;
constexpr std::size_t kOffControllerWantState = 0x21c;
constexpr std::size_t kOffControllerLandingHold = 0x31e;
constexpr std::uint32_t kStateInAir = 2;
constexpr std::size_t kVec4Bytes = 16;

using PositionFn = void (*)(void* controller, float* out, bool applyCenterOffset);

// The rope the player holds: its top, length, the hold's distance below the
// top, the swing's angle from vertical (radians, positive toward `yaw`) and
// angular speed, the swing's direction, and the last strafe pressed.
struct Rope {
    bool held = false;
    float top[3] = {};
    float length = 0.0f;
    float hold = 0.0f;
    float angle = 0.0f;
    float speed = 0.0f;
    float yaw = 0.0f;
    int lastStrafe = 0;
    float behind = kBodyBehind;   // how far the body hangs behind the rope now
    int climb = 0;                // 1 up, -1 down, 0 still
    float settle[3] = {};         // what is left of the way from where the hands caught to the rope
    std::uint32_t ref = 0;        // the rope's reference
};

// Requests from Papyrus wait under the lock for the physics step.
struct Pending {
    bool grab = false;
    bool letGo = false;
    float leap = 0.0f;
    float top[3] = {};
    float length = 0.0f;
    std::uint32_t ref = 0;
};

std::mutex g_lock;
Pending g_pending;
Rope g_rope;  // physics step only
// A let-go's velocity (havok units). Leaving: given whole each step until the
// controller is in the air; flying: its horizontal part, until it lands.
enum class Flight { kNone, kLeaving, kFlying };
Flight g_flight = Flight::kNone;
float g_release[3] = {};
int g_releaseSteps = 0;

float Facing() {
    void* player = mw::gamecalls::PlayerRef();
    return player ? At<float>(player, ids::kOffRefRotZ) : 0.0f;
}

// How far the view the player is in hangs the body behind the rope.
float BehindForView() {
    void* player = mw::gamecalls::PlayerRef();
    if (!player) return kBodyBehind;
    return redguard::FirstPersonShown(player) ? redguard::kBodyBehindFirst : kBodyBehind;
}

// Where the hands are, from the feet: over them and `behind` before the body.
void HandsPosition(void* controller, float behind, float out[3]) {
    alignas(16) float at[4] = {};
    VCall<PositionFn>(controller, mwids::kControllerGetPositionSlot)(controller, at, true);
    const float yaw = Facing();
    out[0] = at[0] * mwids::kHavokToGame + behind * std::sin(yaw);
    out[1] = at[1] * mwids::kHavokToGame + behind * std::cos(yaw);
    out[2] = at[2] * mwids::kHavokToGame + redguard::kHandHeight;
}

float* Velocity(void* controller) { return &At<float>(controller, mwids::kOffControllerVelocity); }

// The hold point's offset from the top along the swing, and its tangent (the
// direction of a growing angle), for the rope's current angle and yaw.
void SwingFrame(const Rope& r, float point[3], float tangent[3]) {
    const float dx = std::sin(r.yaw), dy = std::cos(r.yaw);
    const float s = std::sin(r.angle), c = std::cos(r.angle);
    point[0] = r.hold * s * dx;
    point[1] = r.hold * s * dy;
    point[2] = -r.hold * c;
    tangent[0] = c * dx;
    tangent[1] = c * dy;
    tangent[2] = s;
}

// The swing angle of hands at `at` in rope `r`'s plane, and the hands' distance from its top.
float AngleAt(const Rope& r, const float at[3], float* distance) {
    const float along = (at[0] - r.top[0]) * std::sin(r.yaw) + (at[1] - r.top[1]) * std::cos(r.yaw);
    const float below = r.top[2] - at[2];
    if (distance) *distance = std::sqrt(along * along + below * below);
    return std::clamp(std::atan2(along, std::max(below, 1.0f)), -kMaxAngle, kMaxAngle);
}

// How far hands at `at` are from where they should be now: the hold point, and what is left of the catch.
float Gap(const Rope& r, const float at[3]) {
    float point[3], tangent[3];
    SwingFrame(r, point, tangent);
    float gap = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const float d = r.top[i] + point[i] + r.settle[i] - at[i];
        gap += d * d;
    }
    return std::sqrt(gap);
}

void Grab(void* controller, const Pending& p) {
    Rope r;
    r.held = true;
    r.behind = BehindForView();
    float at[3];
    HandsPosition(controller, r.behind, at);
    r.ref = p.ref;
    std::memcpy(r.top, p.top, sizeof r.top);
    r.length = std::max(p.length, kMinHold);
    r.yaw = Facing();
    float distance = 0.0f;
    r.angle = AngleAt(r, at, &distance);
    r.hold = std::clamp(distance, kMinHold, r.length);
    float point[3], tangent[3];
    SwingFrame(r, point, tangent);
    for (int i = 0; i < 3; ++i) r.settle[i] = at[i] - r.top[i] - point[i];
    const float* v = Velocity(controller);
    const float along_v = (v[0] * tangent[0] + v[1] * tangent[1] + v[2] * tangent[2]) * mwids::kHavokToGame;
    r.speed = along_v / r.hold;
    g_rope = r;
    Log("rope: grabbed the rope at (%.0f, %.0f, %.0f), %.0f long, %.0f below its top, swing %.2f rad",
        r.top[0], r.top[1], r.top[2], r.length, r.hold, r.angle);
}

// Strafe presses that alternate pump the swing; forward and back climb.
void Steer(Rope& r, float dt) {
    void* controls = mw::gamecalls::PlayerControls();
    const float strafe = controls ? At<float>(controls, mwids::kOffPlayerControlsMoveX) : 0.0f;
    const float forward = controls ? At<float>(controls, mwids::kOffPlayerControlsMoveY) : 0.0f;
    const float hold = std::clamp(r.hold - forward * kClimbSpeed * dt, kMinHold, r.length);
    r.climb = hold == r.hold ? 0 : forward > kClimbing ? 1 : forward < -kClimbing ? -1 : 0;
    r.hold = hold;
    const int press = strafe > kPressed ? 1 : strafe < -kPressed ? -1 : 0;
    if (press != 0 && press != r.lastStrafe) {
        r.speed += r.speed < 0.0f ? -kPumpKick : kPumpKick;
        r.lastStrafe = press;
        Log("rope: pumped %s at %.2f rad, %.2f rad/s", press > 0 ? "right" : "left", r.angle, r.speed);
    }
    const float turn = std::remainder(Facing() - r.yaw, 6.2831853f);
    r.yaw += std::clamp(turn, -kTurnRate * dt, kTurnRate * dt);
}

void Swing(Rope& r, float dt) {
    r.speed += (-(kGravity / r.hold) * std::sin(r.angle) - kDamping * r.speed) * dt;
    r.angle += r.speed * dt;
    if (std::fabs(r.angle) > kMaxAngle) {
        r.angle = std::copysign(kMaxAngle, r.angle);
        r.speed = 0.0f;
    }
}

// Let go: the swing's velocity stays with the player, the fall counts from
// here, and the controller is sent into the air the way OnGround's no-ground
// ray sends it. The rope fixes the fall start every step, so the engine reads
// the swing as a body that stopped falling and lands it mid-air. A leap adds
// Skyrim's jump take-off, as bhkCharacterStateJumping (0xf022b0) adds
// sqrt(2 |g| height) upward to the velocity, `leap` being that height.
void LetGo(void* controller, float z, float leap) {
    float point[3], tangent[3];
    SwingFrame(g_rope, point, tangent);
    const float speed = g_rope.speed * g_rope.hold;
    for (int i = 0; i < 3; ++i) g_release[i] = speed * tangent[i] / mwids::kHavokToGame;
    g_release[2] += std::sqrt(2.0f * kGravity * std::max(leap, 0.0f)) / mwids::kHavokToGame;
    g_flight = Flight::kLeaving;
    g_releaseSteps = kReleaseSteps;
    At<float>(controller, mwids::kOffControllerFallStart) = z;
    At<std::uint8_t>(controller, kOffControllerLandingHold) = 0;
    At<std::uint32_t>(controller, kOffControllerWantState) = kStateInAir;
    g_rope.held = false;
    Log("rope: let go at %.0f units a second, swing %.2f rad%s", speed, g_rope.angle, leap > 0.0f ? ", leaping" : "");
}

// The let-go's flight. Skyrim's air step pulls the horizontal velocity to the
// player's movement input (calculateMovement at 0xf3d670, gain from +0x230),
// so the swing's momentum is given again each step until the landing, while it
// is the faster: a leap from a still rope with Forward held carries on Skyrim's
// own air movement (UESP: at the top of the rope "hold the up arrow key and jump
// into the hallway"; given the swing's 0 it dropped back down, rg-63).
bool Release(void* controller) {
    if (g_flight == Flight::kNone) return false;
    const bool inAir = At<std::uint32_t>(controller, kOffControllerState) == kStateInAir;
    float* v = Velocity(controller);
    if (g_flight == Flight::kLeaving) {
        std::memcpy(v, g_release, sizeof g_release);
        v[3] = 0.0f;
        if (inAir) g_flight = Flight::kFlying;
        else if (--g_releaseSteps <= 0) g_flight = Flight::kNone;
        return true;
    }
    if (!inAir) {
        g_flight = Flight::kNone;
        return false;
    }
    if (v[0] * v[0] + v[1] * v[1] < g_release[0] * g_release[0] + g_release[1] * g_release[1]) {
        v[0] = g_release[0];
        v[1] = g_release[1];
    }
    return true;
}

// What the animation shows of the rope as it is after this step.
void Show(const Rope& r) {
    redguard::RopeShow show;
    show.held = r.held;
    show.ref = r.ref;
    show.angle = r.angle;
    show.speed = r.speed;
    show.length = r.length;
    show.hold = r.hold;
    show.yaw = r.yaw;
    show.climb = r.climb;
    redguard::ShowRope(show);
}

Pending TakePending() {
    std::lock_guard<std::mutex> hold(g_lock);
    Pending p = g_pending;
    g_pending = Pending{};
    return p;
}

class RopeSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName) return 0;
        const bool grab = _stricmp(event->eventName, kGrabEvent) == 0;
        if (!grab && _stricmp(event->eventName, kLetGoEvent) != 0) return 0;
        // Read before the lock: the physics step waits on it.
        const float leap = grab ? 0.0f : event->numArg * mw::gamecalls::JumpHeightScale(mw::gamecalls::PlayerRef());
        std::lock_guard<std::mutex> hold(g_lock);
        if (!grab) {
            g_pending.letGo = true;
            g_pending.leap = leap;
            return 0;
        }
        char* end = const_cast<char*>(event->strArg ? event->strArg : "");
        float values[4] = {};
        for (float& value : values) {
            value = std::strtof(end, &end);
            if (*end == '|') ++end;
        }
        g_pending = Pending{true, false, 0.0f, {values[0], values[1], values[2]}, values[3],
                            event->sender ? mw::FormIdOf(event->sender) : 0};
        return 0;
    }
};

RopeSink g_sink;

}  // namespace

namespace redguard {

bool InstallRopes(SKSEMessagingInterface* messaging) {
    return messaging && InstallRopeAnim() && AddModEventSink(messaging, &g_sink, "rope");
}

void RevertRopes() {
    std::lock_guard<std::mutex> hold(g_lock);
    g_pending = Pending{};
    g_rope = Rope{};
    g_flight = Flight::kNone;
    ForgetRope();
}

bool RopeSteer(void* controller) {
    const Pending p = TakePending();
    if (p.grab) {
        g_flight = Flight::kNone;
        Grab(controller, p);
    }
    if (!g_rope.held) return Release(controller);
    float at[3];
    HandsPosition(controller, g_rope.behind, at);
    if (p.letGo) {
        LetGo(controller, at[2] - redguard::kHandHeight, p.leap);
        Show(g_rope);
        return Release(controller);
    }
    const float gap = Gap(g_rope, at);
    if (gap > kLostDistance) {
        g_rope.held = false;
        Show(g_rope);
        Log("rope: the player was moved %.0f units off the rope -- let go", gap);
        return false;
    }
    if (gap > kBlocked) {
        g_rope.angle = AngleAt(g_rope, at, nullptr);
        g_rope.speed = 0.0f;
    }
    float dt = At<float>(controller, mwids::kOffControllerStepSeconds);
    if (!(dt > 0.0f)) dt = kDefaultStep;
    Steer(g_rope, dt);
    Swing(g_rope, dt);
    const float behind = g_rope.behind;
    g_rope.behind += (BehindForView() - behind) * (1.0f - std::exp(-kViewRate * dt));
    const float yaw = Facing();
    at[0] += (g_rope.behind - behind) * std::sin(yaw);
    at[1] += (g_rope.behind - behind) * std::cos(yaw);
    for (float& left : g_rope.settle) left *= std::exp(-kSettleRate * dt);
    float point[3], tangent[3];
    SwingFrame(g_rope, point, tangent);
    float* v = Velocity(controller);
    for (int i = 0; i < 3; ++i) {
        const float target = g_rope.top[i] + point[i] + g_rope.settle[i];
        v[i] = (target - at[i]) / dt / mwids::kHavokToGame;
    }
    v[3] = 0.0f;
    At<float>(controller, mwids::kOffControllerFallStart) = at[2] - redguard::kHandHeight;
    Show(g_rope);
    return true;
}

}  // namespace redguard
}  // namespace tesruntime
