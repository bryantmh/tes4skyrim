// The engine side of Redguard's moves and turns; the sums are in
// redguard_motion_math.cpp.
//
// Skyrim's angles alone cannot carry a turn on: two triples give one
// orientation, and only Redguard's own angles say which way a pitch goes on.
// So every object a script has moved keeps its Redguard angles here, in the
// co-save too.
// See: docs/commentary/tes4_export_redguard.md#moves-and-turns

#include "redguard_motion.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "engine.h"
#include "glide.h"
#include "log.h"
#include "mod_event.h"
#include "peers.h"
#include "redguard_motion_math.h"

namespace tesruntime::redguard {

namespace {

constexpr const char* kEvent = "RGMotion";
// Once a frame: Skyrim ends a turn in the frame it is asked for, so a slower tick shows as steps.
// See: docs/commentary/tes4_export_redguard.md#every-frame
constexpr int kTickMs = 1;
// A tick aims this far ahead at least and at most: the time to the next one.
constexpr double kShortestAim = 1.0 / 240.0;
constexpr double kLongestAim = 1.0;
// An idle object this far from where its last task left it was put there by something else.
constexpr float kMovedAway = 1.0f;
// Requests of one run arrive within this long.
constexpr double kRunLasts = 1.0;
// A script's chained request this late starts its chain's clock anew.
constexpr double kChainLate = 1.0;

// Fastened to a boat, the player goes with it (PlayerOffsettask).
constexpr std::uint32_t kPlayerFormId = 0x14;

constexpr std::uint32_t kRecord = 'RGMO';
constexpr std::uint32_t kLinksRecord = 'RGMS';
constexpr std::uint32_t kRunsRecord = 'RGMC';
// 1 held no wait before a task.
constexpr std::uint32_t kRecordVersion = 2;
constexpr std::uint32_t kRunsVersion = 1;
// 1 held authored links only: the master's place and angles in place of `rest` and `turns`.
constexpr std::uint32_t kLinksVersion = 2;

// What an event asks, its first number; the names are TMRgSoup.psc's.
enum Op { kOpMove, kOpMoveOwnAxis, kOpTurnBy, kOpTurnTo, kOpReset, kOpSetAngle, kOpStop, kOpMoveTo, kOpPlaced,
          kOpLink, kOpFasten, kOpLetGo, kOpFastenAtStart };

// "<op> <seconds> <a> <b> <c> <start x> <start y> <start z> <run> <wait>": Redguard's start angles, which run of the
// script sent it, and how long after that run's first request it starts (chained strokes are sent ahead). A link, sent by the slave: "9 <master's FormID> <its place> <its angles> 0 <the slave's place> <its
// angles>", both as authored. Fastened by a script (Offset), the same numbers: "10 ..." from where both stand now, "12 ..."
// from where both started; let go: "11".
struct Request {
    std::uint32_t formId = 0;
    int op = 0;
    double seconds = 0.0;
    double value[3] = {0.0, 0.0, 0.0};
    Angles start;
    int run = 0;
    double at = 0.0;
    double ownPlace[3] = {0.0, 0.0, 0.0};
    Angles ownAngles;
};

// The first request of a script's run: its later ones count from it, though they arrive frames later.
struct Run {
    int number = 0;
    double at = 0.0;
};

struct Body {
    Motion motion;
    Motion base;                       // `motion` as the last request left it, at `baseDone`
    double baseDone = 0.0;
    Run run;                           // whose request that was
    double near[3] = {0.0, 0.0, 0.0};  // the Skyrim angles last aimed at
    double until = 0.0;                // when the last glide arrives
    double done = 0.0;                 // the time `motion` stands at
    bool dirty = false;                // its tasks changed since the last glide
    bool active = false;
    bool turned = false;               // set to angles, not glided there
    int stepped = 0;                   // the last tick that stepped it
    bool moved = false;                // whether that tick moved it
};

// A slave goes and turns with its master, a fastened object only goes; its own Body stays as if the master had never
// left `rest`.
// See: docs/commentary/tes4_export_redguard.md#slaves
struct Link {
    std::uint32_t master = 0;
    Frame rest;
    bool turns = true;
};

class MotionSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void* dispatcher) override;
};

MotionSink g_sink;
// Papyrus threads take only g_lock: an engine call made under g_bodiesLock may
// wait for the VM those threads hold.
std::mutex g_lock;
std::vector<Request> g_pending;
std::unordered_map<std::uint32_t, Run> g_runs;
std::mutex g_bodiesLock;
std::unordered_map<std::uint32_t, Body> g_bodies;
std::unordered_map<std::uint32_t, Link> g_links;  // by slave
std::unordered_set<std::uint32_t> g_masters;
int g_ticks = 0;
double g_lastTick = 0.0;

// The game's own clock, so a fast test run moves things at its own pace.
double Now() {
    const auto clock = PeerCalls().gameMs;
    return clock ? clock() / 1000.0 : 0.0;
}

void* LiveRef(std::uint32_t formId) {
    void* form = g_api.lookupForm ? g_api.lookupForm(formId) : nullptr;
    const bool live = form && (formId == kPlayerFormId || At<std::uint8_t>(form, kFormType) == kFormTypeReference);
    return live ? form : nullptr;
}

void ReadPlace(void* ref, Body& body) {
    for (int i = 0; i < kPoseAxes; ++i) body.motion.at[i] = RefPositionAxis(g_api.vm, ref, i);
}

// An idle object something else has moved goes on from where it stands.
void FollowPlace(void* ref, Body& body, double now) {
    if (g_links.count(At<std::uint32_t>(ref, kFormID)) || !body.motion.tasks.empty() || now < body.until + kLongestAim) return;
    for (int i = 0; i < kPoseAxes; ++i) {
        if (std::fabs(RefPositionAxis(g_api.vm, ref, i) - body.motion.at[i]) > kMovedAway) {
            ReadPlace(ref, body);
            return;
        }
    }
}

Body& BodyOf(void* ref, const Request& req) {
    auto [it, fresh] = g_bodies.try_emplace(req.formId);
    Body& body = it->second;
    if (fresh) {
        ReadPlace(ref, body);
        body.motion.angles = req.start;
        for (int i = 0; i < kPoseAxes; ++i) body.near[i] = RefAngleDegrees(ref, i);
    }
    return body;
}

void AddTask(Body& body, const Request& req, TaskKind kind, int axis, const double amount[3]) {
    Task task;
    task.kind = kind;
    task.axis = axis;
    std::copy(amount, amount + 3, task.amount);
    // From where the last glide was already aimed, still over on time.
    task.start = (std::max)(req.at, body.done);
    task.seconds = (std::max)(req.at + req.seconds - task.start, 0.001);
    body.motion.tasks.push_back(task);
}

// The angle on `axis` when a request sent ahead starts.
double AngleAt(const Body& body, int axis, double at) {
    Motion ahead = body.motion;
    Advance(ahead, body.done, at);
    return ahead.angles.at[axis];
}

// A stroke sent ahead joins those before it, which go on.
void AddAhead(Body& body, const Request& req) {
    const int axis = std::clamp(static_cast<int>(req.value[0]), 0, 2);
    double amount[3] = {req.value[1], 0.0, 0.0};
    if (req.op == kOpMove) {
        AddTask(body, req, TaskKind::kMove, 0, req.value);
    } else if (req.op == kOpMoveOwnAxis) {
        AddTask(body, req, TaskKind::kMoveOwnAxis, axis, amount);
    } else {
        if (req.op == kOpTurnTo) amount[0] = WayTo(AngleAt(body, axis, req.at), req.value[1]);
        AddTask(body, req, TaskKind::kTurn, axis, amount);
    }
    body.dirty = body.active = true;
}

void DropTurns(Body& body, int axis) {
    auto& tasks = body.motion.tasks;
    tasks.erase(std::remove_if(tasks.begin(), tasks.end(),
                               [axis](const Task& t) { return t.kind == TaskKind::kTurn && t.axis == axis; }),
                tasks.end());
}

// A move to a point ends there, so it takes over from the moves still running.
void MoveTo(Body& body, const Request& req) {
    auto& tasks = body.motion.tasks;
    tasks.erase(std::remove_if(tasks.begin(), tasks.end(), [](const Task& t) { return t.kind != TaskKind::kTurn; }),
                tasks.end());
    double way[3];
    for (int i = 0; i < 3; ++i) way[i] = req.value[i] - body.motion.at[i];
    AddTask(body, req, TaskKind::kMove, 0, way);
}

// The body of `formId`, made at an authored place when nothing has moved it yet.
Body& BodyAt(std::uint32_t formId, void* ref, const double at[3], const Angles& angles) {
    auto [it, fresh] = g_bodies.try_emplace(formId);
    if (fresh) {
        std::copy(at, at + 3, it->second.motion.at);
        it->second.motion.angles = angles;
        for (int i = 0; i < kPoseAxes; ++i) it->second.near[i] = RefAngleDegrees(ref, i);
    }
    return it->second;
}

void AddLink(const Request& req) {
    const auto master = static_cast<std::uint32_t>(static_cast<std::int64_t>(req.seconds));
    void* ref = LiveRef(req.formId);
    void* lead = LiveRef(master);
    if (!ref || !lead || !g_links.try_emplace(req.formId).second) return;
    Link& link = g_links[req.formId];
    link.master = master;
    link.rest = FrameOf(req.value, req.start);
    g_masters.insert(master);
    BodyAt(master, lead, req.value, req.start);
    Body& own = BodyAt(req.formId, ref, req.ownPlace, req.ownAngles);
    // A master already gone takes its slave along at once.
    own.active = own.dirty = true;
}

// Where an object stands in the world: with its master, and that one's, wherever they have gone.
Frame WorldOf(std::uint32_t formId, const Body& body) {
    const Frame own = FrameOf(body.motion.at, body.motion.angles);
    const auto link = g_links.find(formId);
    if (link == g_links.end()) return own;
    const auto master = g_bodies.find(link->second.master);
    if (master == g_bodies.end()) return own;
    Frame world = Carried(own, link->second.rest, WorldOf(master->first, master->second));
    if (!link->second.turns) std::copy(&own.rows[0][0], &own.rows[0][0] + 9, &world.rows[0][0]);
    return world;
}

// A fastened object stays where its master has taken it; the player walks on from there.
void LetGo(std::uint32_t formId) {
    const auto link = g_links.find(formId);
    const auto body = g_bodies.find(formId);
    if (link == g_links.end() || link->second.turns || body == g_bodies.end()) return;
    const Frame world = WorldOf(formId, body->second);
    std::copy(world.at, world.at + 3, body->second.motion.at);
    g_links.erase(link);
    if (formId == kPlayerFormId) g_bodies.erase(body);
}

// Where a master stood at its scene's start; a slave's own Body never leaves that place on its master's account.
Frame StartFrame(const Request& req, const Body& leader, std::uint32_t master) {
    return g_links.count(master) ? FrameOf(leader.motion.at, leader.motion.angles) : FrameOf(req.value, req.start);
}

// See: docs/commentary/tes4_export_redguard.md#offset
void Fasten(const Request& req) {
    const auto master = static_cast<std::uint32_t>(static_cast<std::int64_t>(req.seconds));
    void* ref = LiveRef(req.formId);
    void* lead = LiveRef(master);
    if (!ref || !lead) return;
    const auto held = g_links.find(req.formId);
    if (held != g_links.end() && (held->second.turns || held->second.master == master)) return;
    LetGo(req.formId);
    double placed[2][kPoseAxes];
    void* refs[2] = {lead, ref};
    for (int n = 0; n < 2; ++n) {
        for (int i = 0; i < kPoseAxes; ++i) placed[n][i] = RefPositionAxis(g_api.vm, refs[n], i);
    }
    Body& leader = BodyAt(master, lead, placed[0], req.start);
    const bool atStart = req.op == kOpFastenAtStart;
    Body& own = BodyAt(req.formId, ref, atStart ? req.ownPlace : placed[1], req.ownAngles);
    g_links[req.formId] = Link{master, atStart ? StartFrame(req, leader, master) : WorldOf(master, leader), false};
    g_masters.insert(master);
    own.active = own.dirty = true;
}

void Apply(const Request& req) {
    switch (req.op) {
    case kOpLink: AddLink(req); return;
    case kOpFasten:
    case kOpFastenAtStart: Fasten(req); return;
    case kOpLetGo: LetGo(req.formId); return;
    }
    void* ref = LiveRef(req.formId);
    if (!ref || req.op < kOpMove || req.op > kOpPlaced) return;
    Body& body = BodyOf(ref, req);
    if (req.at > g_lastTick && req.op <= kOpTurnTo) {
        AddAhead(body, req);
        return;
    }
    const double reached = body.done;
    const bool sameRun = req.run && body.run.number == req.run && body.run.at == req.at;
    if (sameRun) {
        body.motion = body.base;
        body.done = body.baseDone;
    } else if (body.motion.tasks.empty()) {
        FollowPlace(ref, body, req.at);
    } else {
        Advance(body.motion, body.done, req.at);
    }
    body.done = (std::max)(body.done, req.at);
    const int axis = std::clamp(static_cast<int>(req.value[0]), 0, 2);
    const double amount[3] = {req.value[1], 0.0, 0.0};
    double& angle = body.motion.angles.at[axis];
    switch (req.op) {
    case kOpMove: AddTask(body, req, TaskKind::kMove, 0, req.value); break;
    case kOpMoveOwnAxis: AddTask(body, req, TaskKind::kMoveOwnAxis, axis, amount); break;
    case kOpTurnBy: AddTask(body, req, TaskKind::kTurn, axis, amount); break;
    case kOpTurnTo: {
        DropTurns(body, axis);
        const double way[3] = {WayTo(angle, req.value[1]), 0.0, 0.0};
        AddTask(body, req, TaskKind::kTurn, axis, way);
        break;
    }
    case kOpReset:
        for (int i = 0; i < 3; ++i) {
            if (req.value[i] == 0.0) continue;
            DropTurns(body, i);
            body.motion.angles.at[i] = req.start.at[i];
        }
        body.turned = true;
        break;
    case kOpSetAngle:
        DropTurns(body, axis);
        angle = req.value[1];
        body.turned = true;
        break;
    case kOpStop: body.motion.tasks.clear(); break;
    case kOpMoveTo: MoveTo(body, req); break;
    case kOpPlaced: std::copy(req.value, req.value + 3, body.motion.at); break;
    }
    body.base = body.motion;
    body.baseDone = body.done;
    body.run = Run{req.run, req.at};
    if (reached > body.done) {
        Advance(body.motion, body.done, reached);
        body.done = reached;
    }
    body.dirty = body.active = true;
}

Pose PoseOf(std::uint32_t formId, Body& body) {
    Pose pose{};
    double sky[3];
    const Frame world = WorldOf(formId, body);
    SkyrimAngles(world.rows, body.near, sky);
    for (int i = 0; i < kPoseAxes; ++i) {
        body.near[i] = sky[i];
        pose.at[i] = static_cast<float>(world.at[i]);
        pose.angle[i] = static_cast<float>(sky[i]);
    }
    return pose;
}

// An object with no 3D: nothing to glide, so it is put at the end once its tasks are over. A master's slaves may be
// seen, so its own place runs `aim` ahead with theirs. Whether it moved.
bool StepUnseen(std::uint32_t formId, void* ref, Body& body, double now, double aim) {
    const double to = g_masters.count(formId) ? (std::max)(body.done, now + aim) : now;
    Advance(body.motion, body.done, to);
    body.done = to;
    if (!body.motion.tasks.empty()) return true;
    const Pose pose = PoseOf(formId, body);
    SetRefPosition(g_api.vm, ref, pose.at[0], pose.at[1], pose.at[2]);
    SetRefAngle(g_api.vm, ref, pose.angle[0], pose.angle[1], pose.angle[2]);
    body.active = body.dirty = body.turned = false;
    return true;
}

// Whether an object goes in one glide to its end: a single move under way, no master and no slaves.
bool GoesPlain(std::uint32_t formId, const Body& body) {
    return !body.motion.tasks.empty() && IsPlain(body.motion) && body.motion.tasks[0].start <= g_lastTick &&
           !g_masters.count(formId) && !g_links.count(formId);
}

// Glides `ref` to where its tasks, and its master when that moved (`led`), put it `aim` seconds from now; a plain one,
// in one glide to its end. Whether it moved.
bool StepSeen(std::uint32_t formId, void* ref, Body& body, double now, double aim, bool led) {
    if (body.turned) {
        const Pose pose = PoseOf(formId, body);
        SetRefAngle(g_api.vm, ref, pose.angle[0], pose.angle[1], pose.angle[2]);
        body.turned = false;
    }
    const bool idle = body.motion.tasks.empty();
    if (idle && !body.dirty && !led) {
        body.active = now < body.until;
        return false;
    }
    const bool plain = GoesPlain(formId, body);
    if (idle && !led) {
        aim = kShortestAim;
    } else if (plain) {
        if (!body.dirty && now < body.until) return false;
        const Task& task = body.motion.tasks[0];
        aim = (std::max)(kShortestAim, task.start + task.seconds - now);
    }
    const double to = (std::max)(body.done, now + aim);
    Motion ahead = body.motion;
    Advance(ahead, body.done, to);
    if (plain) {
        // The tasks stay until their time is up: a new one may join them on the way.
        const Motion whole = body.motion;
        body.motion = ahead;
        GlideTo(g_api.vm, ref, PoseOf(formId, body), static_cast<float>(aim));
        body.motion = whole;
    } else {
        body.motion = ahead;
        body.done = to;
        GlideTo(g_api.vm, ref, PoseOf(formId, body), static_cast<float>((std::max)(to - now, kShortestAim)));
    }
    body.until = to;
    body.dirty = false;
    return true;
}

// A plain glide's tasks end when their time is up.
void Settle(std::uint32_t formId, Body& body, double now) {
    if (!GoesPlain(formId, body)) return;
    const Task& task = body.motion.tasks[0];
    if (body.dirty || task.start + task.seconds > now) return;
    Advance(body.motion, body.done, now);
    body.done = now;
}

// Moves one object for this tick, its master before it. Whether it moved.
bool Step(std::uint32_t formId, Body& body, double now, double aim) {
    if (body.stepped == g_ticks) return body.moved;
    body.stepped = g_ticks;
    body.moved = false;
    const auto link = g_links.find(formId);
    const auto master = link == g_links.end() ? g_bodies.end() : g_bodies.find(link->second.master);
    const bool led = master != g_bodies.end() && Step(master->first, master->second, now, aim);
    if (!body.active && !led) return false;
    void* ref = LiveRef(formId);
    float here[kPoseAxes];
    if (!ref) {
        body.active = false;
    } else if (!RefPosition(ref, here)) {
        body.moved = StepUnseen(formId, ref, body, now, aim);
    } else {
        Settle(formId, body, now);
        body.moved = StepSeen(formId, ref, body, now, aim, led);
        body.active = body.active || led;
    }
    return body.moved;
}

// Every request sent so far.
void ApplyPending() {
    std::vector<Request> batch;
    {
        std::lock_guard<std::mutex> pending(g_lock);
        batch.swap(g_pending);
    }
    for (const Request& req : batch) Apply(req);
}

void Tick() {
    std::lock_guard<std::mutex> hold(g_bodiesLock);
    const double now = Now();
    const double aim = std::clamp(now - g_lastTick, kShortestAim, kLongestAim);
    if (now == g_lastTick) return;
    g_lastTick = now;
    ApplyPending();
    ++g_ticks;
    for (auto& [formId, body] : g_bodies) Step(formId, body, now, aim);
}

// On the Papyrus thread that sent it: read, and queued for the tick.
int MotionSink::ReceiveEvent(const ModEvent* event, void*) {
    if (!event || !event->eventName || !event->sender || !event->strArg) return 0;
    if (_stricmp(event->eventName, kEvent) != 0) return 0;
    double numbers[15] = {};
    char* end = const_cast<char*>(event->strArg);
    for (double& number : numbers) number = std::strtod(end, &end);
    Request req;
    req.formId = At<std::uint32_t>(event->sender, kFormID);
    req.op = static_cast<int>(numbers[0]);
    req.seconds = numbers[1];
    std::copy(numbers + 2, numbers + 5, req.value);
    std::copy(numbers + 5, numbers + 8, req.start.at);
    req.run = static_cast<int>(numbers[8]);
    std::copy(numbers + 9, numbers + 12, req.ownPlace);
    std::copy(numbers + 12, numbers + 15, req.ownAngles.at);
    req.at = Now();
    const double wait = req.op <= kOpPlaced ? numbers[9] : 0.0;
    std::lock_guard<std::mutex> hold(g_lock);
    if (req.run) {
        Run& run = g_runs[req.formId];
        const double late = req.at - (run.at + wait);
        const bool known = run.number == req.run && (wait > 0.0 ? late <= kChainLate : late <= kRunLasts && late >= 0.0);
        if (!known) run = Run{req.run, req.at - wait};
        req.at = run.at + wait;
    }
    g_pending.push_back(req);
    return 0;
}

void Put(std::vector<double>& out, const double* values, int count) { out.insert(out.end(), values, values + count); }

// A record's numbers in order; zero past its end.
struct Reader {
    const std::vector<double>& in;
    std::size_t at = 0;
    double Next() { return at < in.size() ? in[at++] : 0.0; }
    void Take(double* out, int count) {
        for (int i = 0; i < count; ++i) out[i] = Next();
    }
};

}  // namespace

bool InstallMotion(SKSEMessagingInterface* messaging) {
    return messaging && ResolveGlide() && StartMainThreadTick(kTickMs, Tick) &&
           AddModEventSink(messaging, &g_sink, "redguard motion");
}

// What is left of a task counts from the time the saved place stands at, and what no tick has taken up is saved too: each
// save lost the steps between (Vile's sigil hung 16 too high after one, out of reach).
// See: docs/commentary/tes4_export_redguard.md#saved-moves
void SaveMotion(SKSESerializationInterface* intfc) {
    std::lock_guard<std::mutex> hold(g_bodiesLock);
    ApplyPending();
    std::vector<double> out;
    for (const auto& [formId, body] : g_bodies) {
        const double head[2] = {static_cast<double>(formId), static_cast<double>(body.motion.tasks.size())};
        Put(out, head, 2);
        Put(out, body.motion.at, 3);
        Put(out, body.motion.angles.at, 3);
        Put(out, body.near, 3);
        for (const Task& task : body.motion.tasks) {
            const double left = std::clamp(task.start + task.seconds - body.done, 0.0, task.seconds);
            const double share = task.seconds > 0.0 ? left / task.seconds : 0.0;
            const double rest[7] = {static_cast<double>(task.kind), static_cast<double>(task.axis),
                                    task.amount[0] * share, task.amount[1] * share, task.amount[2] * share, left,
                                    (std::max)(0.0, task.start - body.done)};
            Put(out, rest, 7);
        }
    }
    if (!out.empty()) {
        intfc->WriteRecord(kRecord, kRecordVersion, out.data(), static_cast<UInt32>(out.size() * sizeof(double)));
    }
    out.clear();
    for (const auto& [slave, link] : g_links) {
        const double head[3] = {static_cast<double>(slave), static_cast<double>(link.master), link.turns ? 1.0 : 0.0};
        Put(out, head, 3);
        Put(out, link.rest.at, 3);
        Put(out, &link.rest.rows[0][0], 9);
    }
    if (!out.empty()) {
        intfc->WriteRecord(kLinksRecord, kLinksVersion, out.data(), static_cast<UInt32>(out.size() * sizeof(double)));
    }
    out.clear();
    std::lock_guard<std::mutex> pending(g_lock);
    for (const auto& [formId, run] : g_runs) {
        const double head[3] = {static_cast<double>(formId), static_cast<double>(run.number), run.at - Now()};
        Put(out, head, 3);
    }
    if (!out.empty()) {
        intfc->WriteRecord(kRunsRecord, kRunsVersion, out.data(), static_cast<UInt32>(out.size() * sizeof(double)));
    }
}

// When each script's run began, so strokes it chains after the load keep their time.
void LoadRuns(SKSESerializationInterface* intfc, const std::vector<double>& numbers) {
    std::lock_guard<std::mutex> pending(g_lock);
    Reader in{numbers};
    while (in.at < numbers.size()) {
        const auto saved = static_cast<std::uint32_t>(in.Next());
        Run run;
        run.number = static_cast<int>(in.Next());
        run.at = Now() + in.Next();
        std::uint32_t formId = 0;
        if (intfc->ResolveFormId(saved, &formId)) g_runs[formId] = run;
    }
}

void LoadLinks(SKSESerializationInterface* intfc, std::uint32_t version, const std::vector<double>& numbers) {
    Reader in{numbers};
    while (in.at < numbers.size()) {
        const auto slave = static_cast<std::uint32_t>(in.Next());
        Link link;
        const auto master = static_cast<std::uint32_t>(in.Next());
        if (version < kLinksVersion) {
            double at[3];
            Angles angles;
            in.Take(at, 3);
            in.Take(angles.at, 3);
            link.rest = FrameOf(at, angles);
        } else {
            link.turns = in.Next() != 0.0;
            in.Take(link.rest.at, 3);
            in.Take(&link.rest.rows[0][0], 9);
        }
        std::uint32_t formId = 0;
        if (!intfc->ResolveFormId(slave, &formId) || !intfc->ResolveFormId(master, &link.master)) continue;
        g_links[formId] = link;
        g_masters.insert(link.master);
    }
    Log("redguard motion: %zu slave(s) follow their masters", g_links.size());
}

bool LoadMotionRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                      const std::string& body) {
    if (type != kRecord && type != kLinksRecord && type != kRunsRecord) return false;
    if (version < 1 || version > (type == kRunsRecord ? kRunsVersion : type == kRecord ? kRecordVersion : kLinksVersion)) return true;
    std::vector<double> numbers(body.size() / sizeof(double));
    std::memcpy(numbers.data(), body.data(), numbers.size() * sizeof(double));
    std::lock_guard<std::mutex> hold(g_bodiesLock);
    if (type == kRunsRecord) {
        LoadRuns(intfc, numbers);
        return true;
    }
    if (type == kLinksRecord) {
        LoadLinks(intfc, version, numbers);
        return true;
    }
    const double now = Now();
    Reader in{numbers};
    while (in.at < numbers.size()) {
        const auto saved = static_cast<std::uint32_t>(in.Next());
        const int tasks = static_cast<int>(in.Next());
        Body loaded;
        in.Take(loaded.motion.at, 3);
        in.Take(loaded.motion.angles.at, 3);
        in.Take(loaded.near, 3);
        for (int i = 0; i < tasks && in.at < numbers.size(); ++i) {
            Task task;
            task.kind = static_cast<TaskKind>(std::clamp(static_cast<int>(in.Next()), 0, 2));
            task.axis = std::clamp(static_cast<int>(in.Next()), 0, 2);
            in.Take(task.amount, 3);
            task.seconds = in.Next();
            task.start = now + (version > 1 ? in.Next() : 0.0);
            loaded.motion.tasks.push_back(task);
        }
        loaded.done = now;
        loaded.active = loaded.dirty = tasks > 0;
        std::uint32_t formId = 0;
        if (intfc->ResolveFormId(saved, &formId)) g_bodies[formId] = loaded;
    }
    Log("redguard motion: %zu moved object(s) loaded", g_bodies.size());
    return true;
}

void RevertMotion() {
    {
        std::lock_guard<std::mutex> pending(g_lock);
        g_pending.clear();
        g_runs.clear();
    }
    std::lock_guard<std::mutex> hold(g_bodiesLock);
    g_bodies.clear();
    g_links.clear();
    g_masters.clear();
}

}  // namespace tesruntime::redguard
