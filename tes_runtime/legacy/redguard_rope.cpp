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
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <vector>

#include "activation.h"
#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "game_calls_internal.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "mod_event.h"
#include "redguard_bounce.h"
#include "redguard_rope_anim.h"
#include "redguard_rope_prompt.h"

namespace tesruntime {

namespace {

namespace mwids = mw::ids;

constexpr const char* kGrabEvent = "RGRopeGrab";
constexpr const char* kActivateEvent = "RGRopeActivate";
constexpr const char* kNamedEvent = "RGRopesNamed";
constexpr const char* kNearEvent = "RGRopeNear";
constexpr const char* kFarEvent = "RGRopeFar";
constexpr const char* kClearEvent = "RGRopeClear";
constexpr const char* kThrowEvent = "RGThrow";
constexpr const char* kTellEvent = "RGRopeTell";
// A fall this deep catches the ropes it passes.
constexpr float kLeastFall = 100.0f;

// Skyrim's Havok gravity, 9.8 m/s^2, in game units.
constexpr float kGravity = 9.8f * mwids::kHavokToGame;
// The swing's own tuning (Redguard's rope constants are not in its data):
// climbing speed; the speed each alternating
// strafe adds; the widest swing; the swing's loss per second; how fast the
// swing turns to the player's facing; the shortest hold below the top.
// The body hangs this far behind the rope, so the rope passes before the
// chest, and farther in first person (kBodyBehindFirst), clear of the camera
// (rope_clips_redguard.THIRD).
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
// A player this far short of the hold point, past what the swing itself moves in a step, was stopped by collision: the
// swing stops where it hit. Without the step's share a fast swing at a long frame counted as a hit and died.
constexpr float kBlocked = 16.0f;
// The strafe input that counts as a press.
constexpr float kPressed = 0.5f;
constexpr float kDefaultStep = 1.0f / 60.0f;
// The seconds a catch takes to bring the hands to the rope, from rest to rest (rope_clips_redguard.py closes the hands then).
constexpr float kSettleSeconds = 0.35f;
// How far from a rope's line the hands catch it, and how far past its end they still close on it. Reach forgives the
// timing of a leap, not the lack of a swing: the ropes to leap between stand 483 to 638 apart.
constexpr float kReach = 100.0f;
// Who only falls past a rope aims at nothing: he takes the one he falls along, not one an arm's length off.
constexpr float kFallReach = 50.0f;
constexpr float kEndReach = 24.0f;
// Hands this near the line take hold without waiting to come nearer.
constexpr float kAtRope = 24.0f;
// Hands that sink this many times faster than they move across come no nearer to a rope worth waiting for.
constexpr float kPlunge = 4.0f;
// Seconds on the ground after which a flight is over: a jump takes some to leave it, and feet that brush a ledge's edge
// on the way stand on it for a step.
constexpr float kTakeOff = 0.5f;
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
//   +0x244 seconds in the air: past 1.0 s, InAir lands a body less than 0.1 m
//          below the top of its flight (0xf01f94)
constexpr std::size_t kOffControllerState = 0x200;
constexpr std::size_t kOffControllerWantState = 0x21c;
constexpr std::size_t kOffControllerLandingHold = 0x31e;
constexpr std::size_t kOffControllerAirSeconds = 0x244;
constexpr std::uint32_t kStateInAir = 2;
constexpr std::size_t kVec4Bytes = 16;

// JumpHandler::ProcessButton(this, ButtonEvent*, PlayerControlsData*), the Jump key while the player has control: slot 4
// on SE 1.5.97 (0x7090a0) and 1.6.1170 (0x79f380); 1.7.104 (0x7b3150) and VR 1.4.15 (0x730f60) have two more virtuals
// ahead (slot 6). VR's slot 4 (0x7310b0) is ProcessThumbstick, by which the right stick pushed up jumps: |x| (+0x28)
// under 0.25 and y (+0x2c) over 0.85.
constexpr const char* kJumpHandler = ".?AUJumpHandler@@";
// The Activate key's, laid out alike.
constexpr const char* kActivateHandler = ".?AUActivateHandler@@";
// Milliseconds after which a press of Activate no step has seen is forgotten.
constexpr std::uint64_t kPressLasts = 300;
constexpr std::size_t kProcessButtonSlot = 4;
constexpr std::size_t kProcessButtonSlotLate = 6;
constexpr std::size_t kProcessStickSlotVr = 4;
constexpr std::uint32_t kRuntime17 = 0x01070000u;
constexpr std::size_t kOffStickX = 0x28;
constexpr std::size_t kOffStickY = 0x2c;
constexpr float kStickAside = 0.25f;
constexpr float kStickUp = 0.85f;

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
    float behind = redguard::kBodyBehind;   // how far the body hangs behind the rope now
    int climb = 0;                // 1 up, -1 down, 0 still
    float settle[3] = {};         // the way from the rope to where the hands caught it
    float settling = 0.0f;        // seconds since then
    std::uint32_t ref = 0;        // the rope's reference
    float leap = 0.0f;            // how high a jump off it goes
};

// A rope that can be caught: its reference, top and length, and how high Skyrim's jump goes.
struct Hung {
    std::uint32_t ref = 0;
    float top[3] = {};
    float length = 0.0f;
    float leap = 0.0f;
    int round = 0;  // the round of naming it was last named in
};

// Requests wait under the lock for the physics step: take hold of `rope`, or of the one within reach (`activate`),
// either letting go when it is held; let go, leaping `leap` times the usual height; the player jumped off the ground;
// thrown up this high, going `push` meanwhile (TMRgSoup's BounceObject).
struct Pending {
    bool grab = false;
    bool activate = false;
    std::uint64_t activated = 0;  // when, in milliseconds
    bool letGo = false;
    bool jumped = false;
    float leap = 0.0f;
    float thrown = 0.0f;
    float push[2] = {};
    Hung rope;
};

// A flight that catches ropes: a jump or a let-go, until the landing. `left` is the rope let go of, which this flight
// does not catch again; `ground` the seconds it was on the ground.
struct Seek {
    bool on = false;
    float ground = 0.0f;
    std::uint32_t left = 0;
    float reach = kReach;
    float hands[3] = {};
};

std::mutex g_lock;
using ProcessButtonFn = void (*)(void* handler, void* button, void* data);
ProcessButtonFn g_activateButton = nullptr;  // the Activate key's own handler; null where the key is not hooked

Pending g_pending;
std::vector<Hung> g_ropes;  // the ropes TMRgMove named, under the lock
int g_round = 0;            // the round of naming, under the lock
int g_naming = 0;           // rounds begun and not ended: a loading screen closing begins one within another
bool g_begun = false;       // a round began since the player last came through a door, under the lock
bool g_named = false;       // that round ended, and every other, under the lock
// Whether the player hangs on a rope, for the Jump key's thread.
std::atomic<bool> g_hanging{false};
// The global the scripts read whether the player hangs from (TMRgSoup's OnRope).
std::atomic<void*> g_told{nullptr};

void Tell(bool held) {
    if (void* global = g_told) At<float>(global, mwids::kOffGlobalValue) = held ? 1.0f : 0.0f;
}
Rope g_rope;  // physics step only
Seek g_seek;  // physics step only
// The player's fall, counted here: the controller's own fall start follows him down after a door out of a rope.
struct Fall {
    float feet[3] = {};
    float top = 0.0f;
    bool moved = false;  // put elsewhere since the last step, as by a door
};
Fall g_fall;  // physics step only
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
    if (!player) return redguard::kBodyBehind;
    return redguard::FirstPersonShown(player) ? redguard::kBodyBehindFirst : redguard::kBodyBehind;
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

// The share of the way to the rope a catch has left: 1 at the catch, 0 once he hangs on it.
float SettleLeft(const Rope& r) {
    const float t = std::min(r.settling / kSettleSeconds, 1.0f);
    return 1.0f - t * t * (3.0f - 2.0f * t);
}

// How far hands at `at` are from where they should be now: the hold point, and what is left of the catch.
float Gap(const Rope& r, const float at[3]) {
    float point[3], tangent[3];
    SwingFrame(r, point, tangent);
    float gap = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const float d = r.top[i] + point[i] + r.settle[i] * SettleLeft(r) - at[i];
        gap += d * d;
    }
    return std::sqrt(gap);
}

void Grab(void* controller, const Hung& p) {
    Rope r;
    r.held = true;
    r.behind = BehindForView();
    float at[3];
    HandsPosition(controller, r.behind, at);
    r.ref = p.ref;
    std::memcpy(r.top, p.top, sizeof r.top);
    r.length = std::max(p.length, kMinHold);
    r.leap = p.leap;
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
    // A longer pendulum turns slower: the angular momentum stays, and a slide down a swinging rope gives no speed.
    r.speed *= (r.hold / hold) * (r.hold / hold);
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

// Sends the player into the air with g_release, the way OnGround's no-ground
// ray does; the fall counts from `z`, here. `leap` adds Skyrim's jump take-off,
// as bhkCharacterStateJumping (0xf022b0) adds sqrt(2 |g| height) upward to the
// velocity, `leap` being that height.
void Fly(void* controller, float z, float leap) {
    g_release[2] += std::sqrt(2.0f * kGravity * std::max(leap, 0.0f)) / mwids::kHavokToGame;
    g_flight = Flight::kLeaving;
    g_releaseSteps = kReleaseSteps;
    At<float>(controller, mwids::kOffControllerFallStart) = z;
    At<std::uint8_t>(controller, kOffControllerLandingHold) = 0;
    At<std::uint32_t>(controller, kOffControllerWantState) = kStateInAir;
}

// Let go: the swing's velocity stays with the player. The rope fixes the fall
// start every step, so the engine reads the swing as a body that stopped
// falling and lands it mid-air.
void LetGo(void* controller, float z, float leap) {
    float point[3], tangent[3];
    SwingFrame(g_rope, point, tangent);
    const float speed = g_rope.speed * g_rope.hold;
    for (int i = 0; i < 3; ++i) g_release[i] = speed * tangent[i] / mwids::kHavokToGame;
    Fly(controller, z, leap);
    g_rope.held = false;
    Log("rope: let go at %.0f units a second, swing %.2f rad%s", speed, g_rope.angle, leap > 0.0f ? ", leaping" : "");
}

// Thrown as he falls onto something, InAir has already made his landing and OnGround drops the rise: he leaves the
// ground again, with the rise he has a step on.
bool LeaveAgain(void* controller) {
    if (--g_releaseSteps <= 0) return false;
    const float dt = At<float>(controller, mwids::kOffControllerStepSeconds);
    g_release[2] = Velocity(controller)[2] - kGravity * dt / mwids::kHavokToGame;
    std::memcpy(Velocity(controller), g_release, sizeof g_release);
    At<std::uint32_t>(controller, kOffControllerWantState) = kStateInAir;
    g_flight = Flight::kLeaving;
    return true;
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
    // The seconds on the rope and in the rise are no time spent failing to fall: counted, a leap landed mid-air.
    if (g_flight == Flight::kLeaving || v[2] > 0.0f) At<float>(controller, kOffControllerAirSeconds) = 0.0f;
    if (g_flight == Flight::kLeaving) {
        std::memcpy(v, g_release, sizeof g_release);
        v[3] = 0.0f;
        if (inAir) g_flight = Flight::kFlying;
        else if (--g_releaseSteps <= 0) g_flight = Flight::kNone;
        return true;
    }
    if (!inAir) {
        g_flight = Flight::kNone;
        return v[2] > 0.0f && LeaveAgain(controller);
    }
    if (v[0] * v[0] + v[1] * v[1] < g_release[0] * g_release[0] + g_release[1] * g_release[1]) {
        v[0] = g_release[0];
        v[1] = g_release[1];
    }
    return true;
}

// What the animation shows of the rope as it is after this step.
void Show(const Rope& r) {
    if (g_hanging.exchange(r.held) != r.held) Tell(r.held);
    redguard::TellRopePrompt(r.held ? redguard::RopePrompt::kHeld : redguard::RopePrompt::kNone);
    redguard::RopeShow show;
    show.held = r.held;
    show.ref = r.ref;
    show.angle = r.angle;
    show.speed = r.speed;
    show.length = r.length;
    show.hold = r.hold;
    show.yaw = r.yaw;
    show.climb = r.climb;
    show.settle = SettleLeft(r);
    std::memcpy(show.top, r.top, sizeof show.top);
    redguard::ShowRope(show);
}

// The hands straight over the feet: what the distance to a rope's line is measured from.
void Reaching(void* controller, float out[3]) { HandsPosition(controller, 0.0f, out); }

// Whether the hands' path from `from` to `to` came within `reach` of rope `r`'s line, between its top and end; `passed`
// when they come no nearer after it, plunge beside it, or are under its end a step on (a leap that sinks past it on the
// way in).
bool Within(const Hung& r, const float from[3], const float to[3], float reach, bool* passed) {
    const float dx = to[0] - from[0], dy = to[1] - from[1];
    const float length2 = dx * dx + dy * dy;
    const float along = length2 > 0.0f ? ((r.top[0] - from[0]) * dx + (r.top[1] - from[1]) * dy) / length2 : 1.0f;
    const float t = std::clamp(along, 0.0f, 1.0f);
    const float away = std::hypot(r.top[0] - from[0] - t * dx, r.top[1] - from[1] - t * dy);
    const float hands = from[2] + t * (to[2] - from[2]);
    const float lowest = r.top[2] - r.length - kEndReach;
    const bool plunge = from[2] - to[2] > kPlunge * std::sqrt(length2);
    *passed = along <= 1.0f || away <= kAtRope || plunge || 2.0f * to[2] - from[2] < lowest;
    return away <= reach && hands <= r.top[2] && hands >= lowest;
}

// The rope the hands' path from `from` to `to` catches, but not `left`; `now` also takes one they still come nearer to.
bool Caught(const float from[3], const float to[3], std::uint32_t left, float reach, bool now, Hung* out) {
    std::lock_guard<std::mutex> hold(g_lock);
    for (const Hung& r : g_ropes) {
        bool passed = false;
        if (r.ref == left || !Within(r, from, to, reach, &passed) || !(passed || now)) continue;
        *out = r;
        return true;
    }
    return false;
}

void StartSeek(void* controller, std::uint32_t left, float reach = kReach) {
    g_seek = Seek{};
    g_seek.reach = reach;
    g_seek.on = true;
    g_seek.left = left;
    Reaching(controller, g_seek.hands);
}

// Counts the fall as of this step: from its highest point, from here on the ground or just moved here. A flight that
// catches ropes ends with a move: the line from the old place to the new crossed a rope outside the door (r323).
void TrackFall(void* controller) {
    constexpr float kDoor = 500.0f;
    float feet[3];
    HandsPosition(controller, 0.0f, feet);
    feet[2] -= redguard::kHandHeight;
    g_fall.moved = std::hypot(feet[0] - g_fall.feet[0], feet[1] - g_fall.feet[1]) > kDoor;
    const bool inAir = At<std::uint32_t>(controller, kOffControllerState) == kStateInAir;
    g_fall.top = inAir && !g_fall.moved ? std::max(g_fall.top, feet[2]) : feet[2];
    if (g_fall.moved) g_seek.on = false;
    std::memcpy(g_fall.feet, feet, sizeof feet);
}

float Fallen() { return g_fall.top - g_fall.feet[2]; }

// A fall of kLeastFall catches ropes too, as a jump does (Cyrus drops into the Goblin Caverns onto one).
void SeekInFall(void* controller) {
    if (!g_seek.on && Fallen() >= kLeastFall) StartSeek(controller, 0, kFallReach);
}

// One step of a flight that catches ropes; true with the rope caught.
bool SeekRope(void* controller, float dt, Hung* rope) {
    if (!g_seek.on) return false;
    float from[3];
    std::memcpy(from, g_seek.hands, sizeof from);
    Reaching(controller, g_seek.hands);
    if (At<std::uint32_t>(controller, kOffControllerState) != kStateInAir) {
        g_seek.on = (g_seek.ground += dt) <= kTakeOff;
        return false;
    }
    return Caught(from, g_seek.hands, g_seek.left, g_seek.reach, false, rope);
}

// Throws a player who is on no rope `height` up, and by `push` (x, y) until he is there.
void Throw(void* controller, float height, const float* push) {
    float at[3];
    HandsPosition(controller, 0.0f, at);
    const float rise = std::sqrt(2.0f * height / kGravity);
    for (int i = 0; i < 2; ++i) g_release[i] = push[i] / rise / mwids::kHavokToGame;
    g_release[2] = 0.0f;
    Fly(controller, at[2] - redguard::kHandHeight, height);
    Log("throw: %.0f up, %.0f on", height, std::hypot(push[0], push[1]));
}

// Throws a player who falls onto a bouncing object, before he touches it.
void ThrowOffBouncer(void* controller, float dt) {
    if (At<std::uint32_t>(controller, kOffControllerState) != kStateInAir) return;
    const float* feet = g_fall.feet;
    const float sink = Velocity(controller)[2] * mwids::kHavokToGame * dt;
    redguard::Bounce bounce;
    if (sink >= 0.0f || !redguard::BounceAt(feet, feet[2] + sink, Fallen(), &bounce)) return;
    const float push[2] = {bounce.on * std::sin(Facing()), bounce.on * std::cos(Facing())};
    Throw(controller, bounce.height, push);
}

// Come through a door into the air (the hole over the Goblin Caverns), the player is held once he has fallen
// kLeastFall, until a rope he can hold is named (TMRgMove's scripts take a moment after a load), all of the place's
// are, or kMostWait passed: seconds of steps, but none faster than the clock the scripts run by. True when the step's
// velocity was written.
bool WaitForRope(void* controller, float dt) {
    constexpr float kMostWait = 6.0f;
    static float waited = -1.0f, ground = 0.0f;
    static std::chrono::steady_clock::time_point last;
    const auto now = std::chrono::steady_clock::now();
    const float passed = std::min(dt, std::chrono::duration<float>(now - last).count());
    last = now;
    std::lock_guard<std::mutex> hold(g_lock);
    if (g_fall.moved) {
        waited = ground = 0.0f;
        g_begun = g_named = false;
    }
    if (waited < 0.0f || g_round == 0) return false;
    waited += passed;
    // Off a rope outside, he still counts as standing for a step or two.
    const std::uint32_t state = At<std::uint32_t>(controller, kOffControllerState);
    ground = state == kStateInAir ? 0.0f : ground + dt;
    if (ground > kTakeOff || g_named || waited > kMostWait) {
        Log("rope: through a door, done waiting for a rope after %.2f s: state %u, %s, %d known", waited, state,
            g_named ? "all named" : "not all named", static_cast<int>(g_ropes.size()));
        waited = -1.0f;
        return false;
    }
    // Seconds spent on the rope outside or held here are no time spent failing to fall: counted, he lands mid-air.
    At<float>(controller, kOffControllerAirSeconds) = 0.0f;
    if (Fallen() < kLeastFall) return false;
    std::memset(Velocity(controller), 0, 4 * sizeof(float));
    return true;
}

// Takes hold of what Papyrus asked for or a flight caught; false when there is nothing.
bool TakeHold(void* controller, const Pending& p, float dt) {
    if (p.jumped) StartSeek(controller, 0);
    Hung rope = p.rope;
    float hands[3];
    Reaching(controller, hands);
    SeekInFall(controller);
    if (!p.grab && !(p.activate && Caught(hands, hands, 0, kReach, true, &rope)) && !SeekRope(controller, dt, &rope)) return false;
    g_flight = Flight::kNone;
    g_seek.on = false;
    Grab(controller, rope);
    return true;
}

// Tells the key hints whether Activate would take hold of a rope, for a player who stands.
void PromptNear(void* controller) {
    Hung rope;
    float hands[3];
    Reaching(controller, hands);
    const bool stands = At<std::uint32_t>(controller, kOffControllerState) != kStateInAir;
    const bool near = stands && Caught(hands, hands, 0, kReach, true, &rope);
    redguard::TellRopePrompt(near ? redguard::RopePrompt::kNear : redguard::RopePrompt::kNone);
}

std::uint64_t NowMs() {
    using namespace std::chrono;
    return static_cast<std::uint64_t>(duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count());
}

void PressActivate() {
    g_pending.activate = true;
    g_pending.activated = NowMs();
}

Pending TakePending() {
    std::lock_guard<std::mutex> hold(g_lock);
    Pending p = g_pending;
    g_pending = Pending{};
    if (NowMs() - p.activated > kPressLasts) p.activate = false;
    return p;
}

// "x|y|z|length", a rope's top and how far it hangs (a throw: how far on, x|y), with the height of a jump as the
// number.
Hung RopeOf(const ModEvent* event) {
    Hung rope;
    char* end = const_cast<char*>(event->strArg ? event->strArg : "");
    float values[4] = {};
    for (float& value : values) {
        value = std::strtof(end, &end);
        if (*end == '|') ++end;
    }
    std::memcpy(rope.top, values, sizeof rope.top);
    rope.length = values[3];
    rope.leap = event->numArg;
    rope.ref = event->sender ? mw::FormIdOf(event->sender) : 0;
    return rope;
}

// The ropes to catch: one more or one less. Called under the lock.
void Know(const Hung& rope, bool near) {
    g_ropes.erase(std::remove_if(g_ropes.begin(), g_ropes.end(), [&](const Hung& r) { return r.ref == rope.ref; }),
                  g_ropes.end());
    if (near) g_ropes.push_back(rope);
    if (near) g_ropes.back().round = g_round;
}

class RopeSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName) return 0;
        const auto is = [event](const char* name) { return _stricmp(event->eventName, name) == 0; };
        const Hung rope = RopeOf(event);
        std::lock_guard<std::mutex> hold(g_lock);
        if (redguard::NameBouncer(event, g_round)) return 0;
        if (is(kGrabEvent)) {
            g_pending.grab = true;
            g_pending.rope = rope;
        } else if (is(kActivateEvent)) {
            if (!g_activateButton) PressActivate();
        } else if (is(kThrowEvent)) {
            g_pending.thrown = rope.leap;
            std::copy_n(rope.top, 2, g_pending.push);
        } else if (is(kClearEvent)) {
            ++g_round;
            ++g_naming;
            g_begun = true;
            if (event->numArg == 0.0f) return 0;
            g_ropes.clear();
            redguard::KeepBouncers(g_round);
        } else if (is(kTellEvent)) {
            g_told = event->sender;
            Tell(g_hanging);
        } else if (is(kNamedEvent)) {
            // Until the last round ends all the place's known are kept, for him to fall onto; then those it did not name go.
            g_naming = std::max(0, g_naming - 1);
            if (g_naming > 0) return 0;
            g_named = g_begun;
            if (const std::size_t gone = std::erase_if(g_ropes, [](const Hung& r) { return r.round != g_round; })) {
                Log("rope: %d no longer named", static_cast<int>(gone));
            }
            redguard::KeepBouncers(g_round);
        } else if (is(kNearEvent) || is(kFarEvent)) {
            Know(rope, is(kNearEvent));
            if (rope.ref) redguard::ForgetBouncer(rope.ref);
        }
        return 0;
    }
};

RopeSink g_sink;

ProcessButtonFn g_jumpButton = nullptr;
ProcessButtonFn g_jumpStick = nullptr;

void LeapOff() {
    const float leap = mw::gamecalls::JumpHeightScale(mw::gamecalls::PlayerRef());
    std::lock_guard<std::mutex> hold(g_lock);
    g_pending.letGo = true;
    g_pending.leap = leap;
}

bool JustPressed(void* button) {
    const std::size_t value = redguard::ButtonValueOffset();
    return At<float>(button, value) != 0.0f && At<float>(button, value + sizeof(float)) == 0.0f;
}

// The Activate key takes hold of the rope in reach, or lets go of it, at once: passed on by a script it came up to
// seconds late while many scripts ran. It goes on to Skyrim too.
void ActivateButton(void* handler, void* button, void* data) {
    if (JustPressed(button)) {
        std::lock_guard<std::mutex> hold(g_lock);
        if (!g_ropes.empty() || g_hanging) PressActivate();
    }
    g_activateButton(handler, button, data);
}

// The Jump key: on a rope its press leaps off, at once (passed on by a script it came frames late, the swing past its
// best point); anywhere else it is Skyrim's.
void JumpButton(void* handler, void* button, void* data) {
    if (!g_hanging) return g_jumpButton(handler, button, data);
    if (JustPressed(button)) LeapOff();
}

// VR's stick that jumps does the same.
void JumpStick(void* handler, void* stick, void* data) {
    if (!g_hanging) return g_jumpStick(handler, stick, data);
    if (std::fabs(At<float>(stick, kOffStickX)) < kStickAside && At<float>(stick, kOffStickY) > kStickUp) LeapOff();
}

std::size_t ButtonSlot() {
    return g_versionDb.runtime() >= kRuntime17 || IsVr() ? kProcessButtonSlotLate : kProcessButtonSlot;
}

// VR activates by handlers of its hand controllers' own: there TMRgMove's word counts.
void HookActivateKey() {
    void** vtable = IsVr() ? nullptr : reinterpret_cast<void**>(VtableNamed(kActivateHandler));
    if (!vtable) return;
    g_activateButton = reinterpret_cast<ProcessButtonFn>(vtable[ButtonSlot()]);
    if (!PatchVtableSlot(vtable, ButtonSlot(), reinterpret_cast<void*>(&ActivateButton), "ActivateHandler::ProcessButton")) {
        g_activateButton = nullptr;
    }
}

bool HookJumpKey() {
    void** vtable = reinterpret_cast<void**>(VtableNamed(kJumpHandler));
    const std::size_t slot = ButtonSlot();
    HookActivateKey();
    if (!vtable) return false;
    if (!redguard::InstallRopePrompt(vtable)) Log("rope: no key hints -- JumpHandler::CanProcess was not hooked");
    if (IsVr()) {
        g_jumpStick = reinterpret_cast<ProcessButtonFn>(vtable[kProcessStickSlotVr]);
        PatchVtableSlot(vtable, kProcessStickSlotVr, reinterpret_cast<void*>(&JumpStick), "JumpHandler::ProcessThumbstick");
    }
    g_jumpButton = reinterpret_cast<ProcessButtonFn>(vtable[slot]);
    return PatchVtableSlot(vtable, slot, reinterpret_cast<void*>(&JumpButton), "JumpHandler::ProcessButton") != nullptr;
}

}  // namespace

namespace redguard {

bool InstallRopes(SKSEMessagingInterface* messaging) {
    return messaging && InstallRopeAnim() && HookJumpKey() && AddModEventSink(messaging, &g_sink, "rope");
}

void RevertRopes() {
    std::lock_guard<std::mutex> hold(g_lock);
    g_pending = Pending{};
    g_ropes.clear();
    g_naming = 0;
    redguard::KeepBouncers(-1);
    g_hanging = false;
    g_told = nullptr;
    g_seek = Seek{};
    g_fall = Fall{};
    g_rope = Rope{};
    g_flight = Flight::kNone;
    ForgetRope();
}

void PlayerJumped() {
    std::lock_guard<std::mutex> hold(g_lock);
    if (g_ropes.empty()) return;
    g_pending.jumped = true;
    Log("rope: jumped, %d ropes to catch", static_cast<int>(g_ropes.size()));
}

bool RopeSteer(void* controller) {
    const Pending p = TakePending();
    float dt = At<float>(controller, mwids::kOffControllerStepSeconds);
    if (!(dt > 0.0f)) dt = kDefaultStep;
    const bool wasHeld = g_rope.held;
    TrackFall(controller);
    if (!wasHeld && p.thrown > 0.0f) Throw(controller, p.thrown, p.push);
    else if (!wasHeld) ThrowOffBouncer(controller, dt);
    if (!wasHeld && !TakeHold(controller, p, dt)) {
        PromptNear(controller);
        return WaitForRope(controller, dt) || Release(controller);
    }
    float at[3];
    HandsPosition(controller, g_rope.behind, at);
    if (wasHeld && (p.letGo || p.activate || (p.grab && p.rope.ref == g_rope.ref))) {
        LetGo(controller, at[2] - redguard::kHandHeight, p.leap * g_rope.leap);
        StartSeek(controller, g_rope.ref);
        Show(g_rope);
        return Release(controller);
    }
    const float gap = Gap(g_rope, at);
    if (gap > kLostDistance) {
        g_rope.held = false;
        Show(g_rope);
        Log("rope: the player was moved %.0f units off the rope -- let go", gap);
        return WaitForRope(controller, dt);
    }
    if (gap > kBlocked + std::fabs(g_rope.speed) * g_rope.hold * dt) {
        g_rope.angle = AngleAt(g_rope, at, nullptr);
        g_rope.speed = 0.0f;
    }
    Steer(g_rope, dt);
    Swing(g_rope, dt);
    const float behind = g_rope.behind;
    g_rope.behind += (BehindForView() - behind) * (1.0f - std::exp(-kViewRate * dt));
    const float yaw = Facing();
    at[0] += (g_rope.behind - behind) * std::sin(yaw);
    at[1] += (g_rope.behind - behind) * std::cos(yaw);
    g_rope.settling += dt;
    float point[3], tangent[3];
    SwingFrame(g_rope, point, tangent);
    float* v = Velocity(controller);
    for (int i = 0; i < 3; ++i) {
        const float target = g_rope.top[i] + point[i] + g_rope.settle[i] * SettleLeft(g_rope);
        v[i] = (target - at[i]) / dt / mwids::kHavokToGame;
    }
    v[3] = 0.0f;
    At<float>(controller, mwids::kOffControllerFallStart) = at[2] - redguard::kHandHeight;
    Show(g_rope);
    return true;
}

}  // namespace redguard
}  // namespace tesruntime
