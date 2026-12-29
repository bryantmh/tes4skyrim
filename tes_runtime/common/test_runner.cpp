// Runs test cases a step per tick; see test_runner.h.

#include "test_runner.h"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <set>

#include "log.h"

namespace tesruntime::test {

namespace {

using Kind = TestStep::Kind;

// How long `talk` waits for the conversation to open, and the settle an
// action gets when no `wait` follows it.
constexpr int kTalkTicks = 90;
constexpr int kSettleTicks = 2;
// The beat a player takes between closing a conversation and moving off, in GAME milliseconds (a move two
// frames after `bye` drags the speaker along through the doors); never fewer than kByeFloorTicks ticks. Counted in
// ticks (1/30 s of real time) it lasted 25 game seconds at test speed, and a fleeing thief got away (n59).
// See: docs/audits/headless_quest_runs.md#raven-rock-open
// See: docs/commentary/headless_testing.md#a-move-lands-at-its-spot
constexpr int kByeBeatGameMs = 1000;
constexpr int kByeFloorTicks = 3;
const std::string kByeIfNot = "if not ";
// The text of a wait counted in game milliseconds rather than ticks.
constexpr const char* kBeat = "beat";
// How long `rest` lets a sleep's aftermath (a wake-up, an attacker) land, or a
// bed's menu open, before it activates the bed again.
constexpr int kRestSettleTicks = 30;
// Tries in a row the game may refuse a rest (an enemy nearby) before `rest` fails.
constexpr int kRestRefusals = 10;
// `persuade <kind> until <condition>`: the word that splits it, and how many
// attempts the player makes before the case fails.
constexpr const char* kUntilWord = " until ";
constexpr int kPersuadeTries = 30;
// How long a menu other than the conversation may hold a step that needs the
// world before the case fails naming it, rather than the run hanging.
constexpr int kHeldTicks = 300;
// Moves one `approach` may post before the case fails: a passing one lands on
// its first, and an unbounded retry held a run for 47 minutes.
constexpr int kApproachMoves = 10;
// How long a box holds a step before a game's dismissNotice clicks its only button: a box the case
// itself expects is answered by its next step well before then.
constexpr int kNoticeTicks = 30;
// How long `ask` waits for its topic: a several-line answer plays in real time before the next topics list.
constexpr int kAskTicks = 900;
// The farthest from a door's ORIGIN a player can use it. The reach itself is the
// INI's fActivatePickLength (180), but an origin can sit deep in the wall: the
// player stands 259 from Ald Daedroth's at the rock face; plus a `walk`'s arrival slack (128), as
// a walk to a door's own landing may stop that short (Trun Telur's inner gate: landing 472 away).
constexpr float kDoorReach = 512.0f + 128.0f;
// The Sleep/Wait menu may hold that many times longer: a 24-hour sleep at 1x.
constexpr int kSleepHeldFactor = 20;
constexpr const char* kSleepWaitMenu = "Sleep/Wait Menu";
// How long a `walk` may take: room for crossing a region on foot.
constexpr int kWalkTicks = 9000;
// The world settles this long after a load before the first case, as no
// player acts in the first instant: a load door activated sooner is ignored.
constexpr int kStartTicks = 60;
// A harness request whose answer has not come back yet.
constexpr int kPending = -2;
// `follow`: how far the NPC may get ahead before the player is moved up, how
// far apart the trail's points are, how many it keeps, and how far behind the
// NPC the player is put -- on a spot the NPC itself stood on, so on the ground.
constexpr float kFollowSlack = 150.0f;
constexpr float kTrailStep = 40.0f;
constexpr float kFell = 150.0f;  // a player this far under the trail fell through its floor
// Closer than this, a followed NPC is walking into the player (`fillTrail` games only).
constexpr float kInTheWay = 32.0f;
// A followed NPC standing this many ticks with the player close is waiting for the player to clear its path
// (Skyrim's pathing does, Escort and Travel alike); the player then steps back this far along its trail.
constexpr int kBlockedTicks = 60;
constexpr float kStepBack = 150.0f;
// A followed NPC jostled within this many units stands still.
constexpr float kJostled = 16.0f;
// After this many step-backs that did not get it going, the player walks off as far as its trail goes, stays there
// kAwayTicks and comes back, which starts an escort over.
// See: docs/commentary/headless_testing.md#a-stopped-escort-is-left-and-met-again
constexpr int kStepBacks = 3;
constexpr int kAwayTicks = 120;
// A trail that never leaves the NPC (a cell just entered) gives no way off: the player then backs off this far in a
// straight line, walls or not, for so few ticks that they fall nowhere.
// See: docs/commentary/headless_testing.md#a-walk-off-without-a-trail
constexpr float kOffLine = 300.0f;
constexpr int kOffLineTicks = 15;
// Ticks a player who stepped aside or back stays put, unless the NPC gets kHoldLead x slack (+ kStepBack) ahead: put
// straight back on a trail point at the NPC's feet (SE02 Jayred at the foot of a climb; FO3 Fawkes at a stair top,
// fo3 m9_2), the player landed in its way again every tick and the NPC never walked on.
constexpr int kAsideHoldTicks = 45;
// Ticks a player who stepped back waits for the NPC to walk off (FO3 Fawkes restarted only after the hold above).
constexpr int kBackHoldTicks = 600;
constexpr float kHoldLead = 3.0f;
constexpr float kCloseLead = 1.5f;
constexpr std::size_t kTrailPoints = 24;
constexpr float kFollowBehind = 120.0f;
// Ticks (one second) a dialogue step waits for a posted conversation to open.
constexpr int kTalkWaitTicks = 30;
// Times a case talks again to an NPC whose conversation was cut off.
constexpr int kRetalks = 3;
// Ticks a MessageBox must have been up before a `button` press.
constexpr int kBoxSettleTicks = 2;
// Ticks a `button` step waits, after its press, for that box to close before it ends.
constexpr int kBoxGoneTicks = 30;
// Ticks between a `punch` step's swings: room for one unarmed attack to land.
constexpr int kPunchTicks = 45;
// Game milliseconds between a `strike` step's swings.
constexpr int kStrikeGameMs = 1500;
// The least game time a runner tick stands for (0.8 s at 25x; a fraction of it on a machine short of time).
constexpr unsigned kTickGameMs = 500;
// Times one `walk` may put its player back on the navmesh after a slide off it.
constexpr int kWalkRescues = 3;
// Times one `walk` whose player never left its starting spot is issued again, and how far counts as leaving
// (wide: the player can settle ~40 off a Position before the walk is issued).
constexpr int kWalkRestarts = 3;
constexpr float kWalkStarted = 128.0f;

enum class Mode { kUnknown, kOff, kActive, kFinished };

struct Spot {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};

TestBackend g_game;
Mode g_mode = Mode::kUnknown;
std::vector<TestCase> g_cases;
std::size_t g_next = 0;
int g_startTicks = kStartTicks;
long long g_tick = 0;
bool g_stopOnFail = false;
// The harness writes to `<results>.ack` how many result lines it has handled:
// a checkpoint saved after a passing case, a console line run, a judge
// answered. The runner waits for its own count after any of them.
bool g_checkpoints = false;
// `<envPrefix>CAPTURES`: the harness takes the pictures of `shot` and `clip`. Without it they pass at once: an ack takes
// seconds, in which a player on a moving floor stood still until a blade came (gem_second_ring, 2026-12-25).
bool g_captures = false;
// `<envPrefix>SHOT_AT` = "<case><TAB><step>": the harness captures the game when that case's step count reaches
// <step> (the count a failure reported), so a proof's after shows the moment its before did.
std::string g_shotCase;
std::size_t g_shotStep = 0;
std::string g_resultsPath;
int g_written = 0;
int g_awaitedAck = 0;
int g_passed = 0;
int g_failed = 0;
std::ofstream g_out;

// The case in progress.
struct Progress {
    bool started = false;
    std::size_t step = 0;
    int ticksLeft = -1;        // a wait, talk, walk or in-game until under way; -1 when none is
    unsigned beatFrom = 0;     // the game clock when a `beat` wait began
    long long deadline = -1;   // the tick a harness-judged until or a hear gives up at; -1 when none is
    unsigned gameFrom = 0;     // the game clock when that wait began
    bool asked = false;        // a harness request for this step is out
    std::map<std::size_t, int> tries;  // by the step of an `again`: the times it has sent the case back
    int heldTicks = 0;         // ticks a menu has held a step that needs the world
    int loadTicks = 0;         // ticks a talk or activate has waited for its target's 3D
    int approachMoves = 0;     // moves one `approach` has posted without landing in reach
    int talkClicks = 0;        // clicks one `talk` has made that opened nothing
    std::size_t talkHeard = 0;  // the first line begun since the first of those clicks
    int byeTicks = 0;          // ticks one `talk` has asked another speaker's conversation to close
    int retalks = 0;           // times the case went back to a `talk` whose conversation was cut off
    bool expectsHeld = true;
    std::string error;
    std::string expects;
    std::string said;
    std::size_t heardStart = 0;  // the first line begun since the case started
    std::size_t heardSeen = 0;   // the lines a `hear` has looked at for a scene that goes on
    std::string follow;          // the NPC `follow` keeps the player behind, or empty
    bool followSetPos = false;   // `follow <npc> <distance> setpos`: the player is moved without a teleport
    bool followClose = false;    // `follow <npc> <distance> close`: a step aside ends as soon as the NPC walks on
    float followGap = 0.0f;      // `follow <npc> <distance>`: how far behind it the player trails; 0 = the game's
    std::deque<Spot> trail;      // where that NPC has stood, oldest first
    Spot followStill;            // where the followed NPC stood when it last moved
    Spot followReset;            // where a still leader's AI was last reset
    int followStillTicks = 0;    // ticks it has stood there
    int followHoldTicks = 0;     // ticks the player stays where a step aside put them
    int followBacks = 0;         // step-backs since the followed NPC last moved
    Spot followFrom;             // where the trail began: a place the followed NPC could walk from
    bool leaderLost = false;     // no step back got the followed NPC going: ask whether it is off the navmesh
    bool leaderAsked = false;    // the harness has been asked
    int followAwayTicks = 0;     // ticks the player still stays away from an NPC no step back got going
    int talkWait = 0;            // ticks a dialogue step has waited for the menu to open
    int boxUp = 0;               // ticks a `button` step has seen its MessageBox open
    bool defend = false;         // the player kills whatever attacks it
    bool dies = false;           // the quest itself kills the player and revives it: its death is no failure
    std::string ally;            // `defend <ally>`: and whatever attacks this actor
    bool wasFar = false;         // `board`: the spot has been out of reach since the step began
    int hops = 0;                // 1 while the Jump of a stuck `steer` is down, 2 once it is let go; then one more a way round
    int sprintTap = 0;           // ticks left of a sprinting steer's key tap
    std::vector<Spot> round;     // the way round what a stuck `steer` stands against, still to go
    Spot roundFrom;
    int punches = 0;             // punches the current `punch` step has thrown
    int rests = 0;               // sleeps the current `rest` step has taken
    int restTries = 0;           // tries since its last sleep that opened no Sleep/Wait menu
    bool asleep = false;         // a sleep was ordered and its Sleep/Wait menu is still open
    int rescues = 0;             // times the current `walk` put its slid-off player back on the navmesh
    bool rescueAsked = false;    // the harness has been asked where to put it
    int restarts = 0;            // times the current `walk` was issued again because it never started
    Spot walkFrom;               // where the player stood when the current `walk` was issued
};

Progress g_case;

// Every line begun this run, and the first one no `hear` has taken yet: a
// line begun while an earlier case still ran (a force-greet its last stage
// started) is still there for the next case's `hear`.
std::vector<SpokenLine> g_heard;
std::size_t g_heardFrom = 0;

bool Talking() { return g_game.talking && g_game.talking(); }

// A conversation is open with someone other than `npc` (never, on a backend that cannot tell).
bool TalkingToOther(const std::string& npc) { return Talking() && g_game.talkingWith && !g_game.talkingWith(npc); }
bool MenuStillOpening() { return g_game.menuOpening && g_game.menuOpening(); }
bool MoveLanding() { return g_game.moveLanding && g_game.moveLanding(); }

std::string Env(const std::string& name) {
    char buf[1024];
    const DWORD n = GetEnvironmentVariableA(name.c_str(), buf, sizeof(buf));
    return n && n < sizeof(buf) ? std::string(buf, n) : std::string();
}

std::string Trim(const std::string& text) {
    const auto first = text.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) return "";
    return text.substr(first, text.find_last_not_of(" \t\r\n") - first + 1);
}

std::string Lower(std::string text) {
    std::transform(text.begin(), text.end(), text.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return text;
}

std::string Json(const std::string& text) {
    std::string out = "\"";
    for (const char c : text) {
        if (c == '"' || c == '\\') out += '\\';
        if (c == '\n') {
            out += "\\n";
        } else if (static_cast<unsigned char>(c) < 0x20) {
            char escaped[8];
            std::snprintf(escaped, sizeof(escaped), "\\u%04x", static_cast<unsigned char>(c));
            out += c == '\r' ? "" : escaped;
        } else {
            out += c;
        }
    }
    return out + "\"";
}

std::string JsonList(const std::vector<std::string>& items) {
    std::string list;
    for (const std::string& item : items) list += (list.empty() ? "" : ",") + Json(item);
    return "[" + list + "]";
}

std::string Joined(const std::vector<std::string>& items) {
    std::string text;
    for (const std::string& item : items) text += (text.empty() ? "" : "; ") + item;
    return text;
}

void WriteLine(const std::string& line) {
    g_out << line << "\n";
    g_out.flush();
    ++g_written;
}

// `<verdict> <left>` from the harness's answer file; -1 and null when unreadable.
int ReadAnswer(std::string* left) {
    std::ifstream in(g_resultsPath + ".answer");
    int verdict = -1;
    std::string rest;
    if (!(in >> verdict)) verdict = -1;
    std::getline(in, rest);
    *left = Trim(rest).empty() ? "null" : Trim(rest);
    return verdict;
}

// Hands `request` to the harness the first time, then returns its answer the
// next time the step runs (the tick waits for the ack in between).
int AskHarness(const std::string& request, std::string* left) {
    if (!g_case.asked) {
        WriteLine(request);
        g_awaitedAck = g_written;
        g_case.asked = true;
        return kPending;
    }
    g_case.asked = false;
    return ReadAnswer(left);
}

// The player's place against `player.GetPos <axis> <|> <n>`, or several of them joined by ` && `: 1 or 0, -1 for any other
// condition; `left` gets the last place read. Read here, for the harness's answer takes seconds on a busy machine, and a
// player on a moving floor is carried into a blade meanwhile, or a teleporter's pad sends him back (2026-12-24, 12-25).
int PlaceHolds(const std::string& condition, std::string* left = nullptr) {
    char axis = 0, sign = 0;
    float bound = 0.0f;
    int read = 0;
    const std::size_t joint = condition.find(" && ");
    const std::string one = condition.substr(0, joint);
    if (!g_game.position ||
        sscanf_s(one.c_str(), "player.GetPos %c %c %f %n", &axis, 1u, &sign, 1u, &bound, &read) != 3 ||
        static_cast<std::size_t>(read) != one.size() || axis < 'x' || axis > 'z' || (sign != '<' && sign != '>')) {
        return -1;
    }
    const float at = g_game.position("player", axis - 'x');
    if (left) *left = std::to_string(at);
    const int holds = sign == '<' ? at < bound : at > bound;
    if (joint == std::string::npos) return holds;
    const int rest = PlaceHolds(condition.substr(joint + 4), left);
    return rest < 0 ? -1 : holds && rest;
}

// 1 when `condition` holds, 0 when it does not, -1 when it did not evaluate,
// kPending while the harness evaluates it. `left` (optional) gets the left side.
int Judge(const std::string& actor, const std::string& condition, std::string* left) {
    if (g_game.judge) return g_game.judge(actor, condition, left);
    const int there = PlaceHolds(condition, left);
    if (there >= 0) return there;
    std::string answer;
    const int verdict =
        AskHarness("{\"judge\":" + Json(condition) + ",\"actor\":" + Json(actor) + "}", &answer);
    if (left) *left = answer;
    return verdict;
}

void Record(const std::string& condition, int verdict, const std::string& left) {
    g_case.expectsHeld = g_case.expectsHeld && verdict == 1;
    const std::string actual = verdict == 1 ? "" : ",\"left\":" + left;
    g_case.expects += std::string(g_case.expects.empty() ? "" : ",") + "{\"expect\":" +
                      Json(condition) + ",\"result\":" + std::to_string(verdict) + actual + "}";
}

// True once the expect is judged and recorded.
bool Expect(const std::string& actor, const std::string& condition) {
    std::string left = "null";
    const int verdict = Judge(actor, condition, &left);
    if (verdict == kPending) return false;
    Record(condition, verdict, left);
    return true;
}

// Records a condition a step waited on: judged again in game (as an expect),
// or from the harness's last answer.
void Settle(const std::string& actor, const std::string& condition, int verdict, const std::string& left) {
    if (g_game.judge) {
        Expect(actor, condition);
    } else {
        Record(condition, verdict, left);
    }
}

// True once the body ran (or failed, which the case records).
bool Ran(const std::string& actor, const std::string& source) {
    if (g_game.run) {
        if (!g_game.run(actor, source)) g_case.error = "the script did not compile or run";
        return true;
    }
    std::string detail;
    const int ok = AskHarness("{\"run\":" + Json(source) + ",\"actor\":" + Json(actor) + "}", &detail);
    if (ok == kPending) return false;
    if (ok != 1) g_case.error = "the script did not run: " + detail;
    return true;
}

void Said() {
    if (g_game.lastText) g_case.said += (g_case.said.empty() ? "" : ",") + Json(g_game.lastText());
}

// Counts down a wait; true on the tick it ends.
bool Waited(int ticks) {
    if (g_case.ticksLeft < 0) g_case.ticksLeft = ticks;
    if (g_case.ticksLeft-- > 0) return false;
    g_case.ticksLeft = -1;
    return true;
}

// A wait of `ms` game milliseconds and at least kByeFloorTicks ticks; ticks alone without a game clock.
bool BeatWaited(int ms) {
    const unsigned now = g_game.gameMs ? g_game.gameMs() : 0;
    if (!now) return Waited(ms * 30 / 1000);
    if (g_case.ticksLeft < 0) {
        g_case.ticksLeft = kByeFloorTicks;
        g_case.beatFrom = now;
    }
    if (g_case.ticksLeft > 0) --g_case.ticksLeft;
    if (g_case.ticksLeft > 0 || now - g_case.beatFrom < static_cast<unsigned>(ms)) return false;
    g_case.ticksLeft = -1;
    return true;
}

// The failure for a reference that never became usable, saying where it is.
std::string NeverLoaded(const std::string& id) {
    const std::string where = g_game.whereIs ? g_game.whereIs(id) : "";
    return "'" + id + "' never loaded" + (where.empty() ? "" : " -- " + where);
}

// The player activating `id`, once it is in the world: no player clicks what
// has not loaded, and an activation posted while its cell still loads can
// deadlock on the reference's extra data. True when done or failed.
bool Activated(const std::string& id) {
    if (!g_game.activate) {
        g_case.error = "no activate hook";
        return true;
    }
    // A load door activated while the player's own move is landing goes nowhere.
    if (MoveLanding()) return false;
    // A player uses a door from beside it; one used from afar teleports past the
    // follower, which the door then carries in mid-route.
    const float door = g_game.doorDistance ? g_game.doorDistance(id) : -1.0f;
    const std::string who = door > kDoorReach && g_game.followerNames ? g_game.followerNames() : "";
    if (!who.empty()) {
        g_case.error = "'" + id + "' used from " + std::to_string(static_cast<int>(door)) +
                       " units with a follower along (" + who + "); walk to it";
        return true;
    }
    if (g_game.activate(id)) {
        g_case.loadTicks = 0;
        return true;
    }
    if (++g_case.loadTicks <= kHeldTicks) return false;
    g_case.error = NeverLoaded(id);
    return true;
}

// `place x y z [heading]`: the player stands there at once, looking on as before without a heading (degrees). Three
// `setpos` commands land a frame apart: half moved, he falls through the floor or is held as one falling.
void Place(const std::string& text) {
    float x = 0.0f, y = 0.0f, z = 0.0f, heading = 0.0f;
    const int read = sscanf_s(text.c_str(), "%f %f %f %f", &x, &y, &z, &heading);
    if (read < 3 || !g_game.placeHere || !g_game.position) {
        g_case.error = read < 3 ? "place: x y z [heading] wanted" : "no place hook";
        return;
    }
    constexpr float kDegrees = 180.0f / 3.14159265f;
    g_game.placeHere("player", x, y, z, read > 3 ? heading : g_game.position("player", 3) * kDegrees);
}

// `approach`: once `npc` resolves, the player is put in front of it if out of
// reach, and the step ends when the move has landed. True when done or failed.
// A conversation already open with `npc`, or opening, is left alone: moving the player then closes it, and a
// say-once force-greet is spent unheard. One left open with someone else gets its Goodbye first.
bool Approached(const std::string& npc) {
    if (!g_game.approach) {
        g_case.error = "no approach hook";
        return true;
    }
    if (MoveLanding()) return false;
    if (TalkingToOther(npc)) {
        // A conversation the walk itself started (a trigger's force greet) is where the step ends; one open before
        // it gets its Goodbye, and fails the step held kHeldTicks (a line's choices wait for an answer).
        if (g_case.approachMoves > 0) {
            g_case.approachMoves = 0;
            return true;
        }
        if (++g_case.byeTicks > kHeldTicks) {
            g_case.byeTicks = 0;
            g_case.error = "approach " + npc + ": a conversation with someone else stays open (choices waiting?)";
            return true;
        }
        if (g_game.bye) g_game.bye();
        return false;
    }
    g_case.byeTicks = 0;
    if (Talking() || MenuStillOpening()) return true;
    const int moved = g_game.approach(npc);
    if (moved > 0) {
        if (++g_case.approachMoves <= kApproachMoves) return false;
        g_case.error = "approach: the player never came within reach of " + npc;
        return true;
    }
    if (moved == 0) {
        g_case.loadTicks = 0;
        g_case.approachMoves = 0;
        return true;
    }
    if (++g_case.loadTicks <= kHeldTicks) return false;
    g_case.error = NeverLoaded(npc);
    return true;
}

// An NPC that answered with a goodbye line alone opens no menu: once no click is left, its line is the conversation
// (SE04's Thadon, "The triumphant champion returns!").
bool AnsweredSince(std::size_t from, const std::string& npc) {
    for (std::size_t i = from; i < g_heard.size(); ++i) {
        if (Lower(g_heard[i].speaker) == Lower(npc)) return true;
    }
    return false;
}

// Activates `npc` as the player does, then waits for the conversation; true when done. A conversation already
// open with `npc` (a force-greet) is taken as is: activating its speaker mid-greeting left later clicks
// unanswered. One left open with someone else gets its Goodbye first, as the player clicks it, and fails the
// step when it stays open kHeldTicks (a held line's choices). A game with
// `talkClicks` clicks again when a click opened nothing (the engine swallows some, 60a: Martin at Cloud Ruler).
// A talk that may end itself (endsItself) needs no menu.
bool Talked(const std::string& npc, bool endsItself) {
    if (g_case.ticksLeft < 0 && TalkingToOther(npc)) {
        if (++g_case.byeTicks > kHeldTicks) {
            g_case.byeTicks = 0;
            g_case.error = "talk " + npc + ": a conversation with someone else stays open (choices waiting?)";
            return true;
        }
        if (g_game.bye) g_game.bye();
        return false;
    }
    g_case.byeTicks = 0;
    if (g_case.ticksLeft < 0 && !Talking()) {
        if (!Activated(npc)) return false;
        if (!g_case.error.empty()) return true;
        if (g_case.talkClicks == 0) g_case.talkHeard = g_heard.size();
        g_case.ticksLeft = kTalkTicks;
        return false;
    }
    if (Talking()) {
        g_case.ticksLeft = -1;
        g_case.talkClicks = 0;
        Said();
        return true;
    }
    if (--g_case.ticksLeft > 0) return false;
    g_case.ticksLeft = -1;
    // See: docs/commentary/headless_testing.md#a-leader-held-by-a-long-step
    if (g_game.freeLeader) g_game.freeLeader(npc);
    if (g_case.talkClicks++ < g_game.talkClicks) {
        Log("test: a click on %s opened nothing; the player clicks again", npc.c_str());
        return false;
    }
    g_case.talkClicks = 0;
    if (!endsItself && !AnsweredSince(g_case.talkHeard, npc)) g_case.error = "talk " + npc + ": no conversation opened";
    return true;
}

// Starts the wait of a harness-judged until or a hear, once.
void StartDeadline(int ticks) {
    if (g_case.deadline >= 0) return;
    g_case.deadline = g_tick + ticks;
    g_case.gameFrom = g_game.gameMs ? g_game.gameMs() : 0;
}

// Whether that wait of `ticks` still runs: a machine short of time gives a tick a fraction of its usual game time, so
// the wait also lasts kTickGameMs of game a tick, but no more than kSlowest times its ticks (a paused game).
bool BeforeDeadline(int ticks) {
    constexpr int kSlowest = 6;
    if (g_tick < g_case.deadline) return true;
    const unsigned game = g_game.gameMs ? g_game.gameMs() : 0;
    const bool slow = game && game - g_case.gameFrom < static_cast<unsigned>(ticks) * kTickGameMs;
    return slow && g_tick < g_case.deadline + static_cast<long long>(ticks) * (kSlowest - 1);
}

// Waits for `step`'s condition to hold, up to its tick budget; true when done.
// A miss records the condition, with its left side, as a failed expect. A
// player move still landing would let it judge the old position. A harness
// judge spans ticks, so its budget runs on the tick count.
bool Until(const TestCase& test, const TestStep& step) {
    if (MoveLanding()) return false;
    if (g_case.ticksLeft < 0) g_case.ticksLeft = step.number;
    StartDeadline(step.number);
    // See: docs/commentary/headless_testing.md#an-npc-under-the-terrain
    if (g_game.raiseSunk && !step.ref.empty()) g_game.raiseSunk(step.ref);
    std::string left = "null";
    const int verdict = Judge(test.actor, step.text, g_game.judge ? nullptr : &left);
    if (verdict == kPending) return false;
    const bool held = verdict == 1;
    const bool timeLeft = g_game.judge ? --g_case.ticksLeft > 0 : BeforeDeadline(step.number);
    if (!held && timeLeft) return false;
    g_case.ticksLeft = -1;
    g_case.deadline = -1;
    Settle(test.actor, step.text, verdict, left);
    if (!held) g_case.error = "until: not true within " + std::to_string(step.number) + " ticks";
    return true;
}

// Waits for `done` to come true, up to `ticks`; true once it did or the case
// failed with `failure`.
bool Retried(bool done, const std::string& failure, int ticks = kHeldTicks) {
    if (done) {
        g_case.ticksLeft = -1;
        return true;
    }
    if (g_case.ticksLeft < 0) g_case.ticksLeft = ticks;
    if (--g_case.ticksLeft > 0) return false;
    g_case.ticksLeft = -1;
    g_case.error = failure;
    return true;
}

// Whether the engine's menu `name` is open; true when the game cannot say.
bool MenuUp(const std::string& name) { return !g_game.menuOpen || g_game.menuOpen(name); }

// Whether the game reports menu `name` open; false when it cannot say.
bool MenuReported(const char* name) { return g_game.menuOpen && g_game.menuOpen(name); }

// The steps that answer a menu other than the conversation, each waiting for
// its menu to come up first: a MessageBox button, a chargen pick, a sleep, a close.
bool Answered(const TestStep& step) {
    if (step.kind == Kind::kButton) {
        if (!g_game.pressButton) return Retried(false, "no button hook");
        // Pressed, it ends once that box has gone (or after kBoxGoneTicks), so the next `button` cannot
        // press a box that is still closing: the runtime's class quiz raises its next box at once.
        if (g_case.boxUp < 0) {
            const bool gone = !MenuReported("MessageBoxMenu") || ++g_case.boxUp >= 0;
            if (gone) g_case.boxUp = 0;
            return gone;
        }
        // Pressed only once the box has been up for kBoxSettleTicks: a click in its opening frame is lost.
        const bool up = MenuUp("MessageBoxMenu") && ++g_case.boxUp > kBoxSettleTicks;
        if (!up) return Retried(false, "no MessageBox opened");
        g_game.pressButton(step.number);
        g_case.boxUp = -kBoxGoneTicks;
        g_case.ticksLeft = -1;
        return false;
    }
    if (step.kind == Kind::kPick) {
        return Retried(g_game.menuPick && g_game.menuPick(step.text),
                       "no open class, birthsign, level-up or terminal menu takes '" + step.text + "'");
    }
    if (step.kind == Kind::kSleep) {
        const bool up = g_game.sleepFor && MenuUp(kSleepWaitMenu);
        if (up) g_game.sleepFor(step.number);
        return Retried(up, "the Sleep/Wait menu never opened");
    }
    const bool up = g_game.closeMenu && MenuUp(step.text);
    if (up) g_game.closeMenu(step.text);
    return Retried(up, "menu '" + step.text + "' never opened");
}

// The menus a held game is reported with, so a failure names what held it.
constexpr const char* kHoldingMenus[] = {
    "MessageBoxMenu", "Tutorial Menu", "Loading Menu", "Sleep/Wait Menu", "Dialogue Menu",
    "Journal Menu", "Console", "Tween Menu", "MorrowindDialogueMenu", "MorrowindClassMenu",
    "MorrowindBirthMenu", "MorrowindRaceMenu", "MorrowindListMenu", "RaceSex Menu", "Book Menu",
    "ContainerMenu", "InventoryMenu", "LevelUp Menu", "StatsMenu", "Lockpicking Menu"};

// "a menu holds the game" plus the open ones among kHoldingMenus.
std::string HeldMenuError() {
    std::string open;
    for (const char* name : kHoldingMenus) {
        if (MenuReported(name)) open += (open.empty() ? "" : ", ") + std::string(name);
    }
    return "a menu holds the game (" + (open.empty() ? std::string("none of the known menus") : open) + ")";
}

// Ends a `rest`: records its condition and names why it stopped short.
void RestEnded(const TestCase& test, const std::string& condition, int verdict, const std::string& left,
               int sleeps) {
    Settle(test.actor, condition, verdict, left);
    if (g_case.restTries > kRestRefusals) {
        g_case.error = "rest: the game refused the player's rest " + std::to_string(kRestRefusals) +
                       " times in a row";
    } else if (verdict != 1) {
        g_case.error = "rest: not true after " + std::to_string(sleeps) + " sleeps";
    }
    g_case.rests = 0;
    g_case.restTries = 0;
    g_case.asleep = false;
    g_case.ticksLeft = -1;
}

// `rest <max>[x<hours>] <bed> <condition>`: the player sleeps `hours` (1) in
// the bed, up to `max` times, until the condition holds -- as a player sleeps
// until something happens. Each sleep counts once, when its menu closes. A
// message box between sleeps (a wake-up notice) is dismissed. A bed of `-`
// waits on the spot instead, as the Wait key does. The condition may come true
// just as the bed is used again: that menu is closed before the step ends.
bool Rested(const TestCase& test, const TestStep& step) {
    const std::size_t count = step.text.find(' ');
    const std::size_t times = step.text.find('x');
    const int hours = times < count ? std::max(1, std::atoi(step.text.c_str() + times + 1)) : 1;
    const std::string after = Trim(step.text.substr(std::min(step.text.size(), count)));
    const std::size_t gap = after.find(' ');
    const std::string bed = after.substr(0, gap);
    const std::string condition = Trim(after.substr(std::min(after.size(), gap)));
    if (MoveLanding() || Talking()) return false;
    std::string left = "null";
    const int verdict = Judge(test.actor, condition, g_game.judge ? nullptr : &left);
    if (verdict == kPending) return false;
    if (MenuReported("MessageBoxMenu") && g_game.pressButton) {
        g_game.pressButton(0);
        return false;
    }
    const bool menu = MenuReported(kSleepWaitMenu);
    if (!menu) g_case.asleep = false;
    if (g_case.asleep) g_case.ticksLeft = kRestSettleTicks + 1;
    const bool settled = --g_case.ticksLeft <= 0;
    if (verdict == 1 && !g_case.asleep && g_game.closeMenu && (menu || (g_case.restTries > 0 && !settled))) {
        if (menu) g_game.closeMenu(kSleepWaitMenu);
        return false;
    }
    if (verdict == 1 || g_case.restTries > kRestRefusals || (settled && g_case.rests >= step.number)) {
        RestEnded(test, condition, verdict, left, step.number);
        return true;
    }
    if (!settled) return false;
    g_case.ticksLeft = kRestSettleTicks;
    if (menu && g_game.sleepFor) {
        g_game.sleepFor(hours);
        g_case.asleep = true;
        ++g_case.rests;
        g_case.restTries = 0;
        return false;
    }
    ++g_case.restTries;
    if (bed == "-") {
        if (g_game.wait) g_game.wait();
    } else if (g_game.activate) {
        g_game.activate(bed);
    }
    return false;
}

// `persuade <kind> until <condition>`: the player keeps persuading, as a player
// keeps bribing until the speaker comes round, up to kPersuadeTries. Judged in
// game only: the tries run within one tick.
void PersuadedUntil(const TestCase& test, const TestStep& step) {
    const std::size_t at = step.text.find(kUntilWord);
    const std::string kind = Trim(step.text.substr(0, at));
    const std::string condition = Trim(step.text.substr(at + std::strlen(kUntilWord)));
    if (!g_game.judge) {
        g_case.error = "persuade " + kind + " until: needs an in-game judge";
        return;
    }
    for (int tries = 0; Judge(test.actor, condition, nullptr) != 1; ++tries) {
        if (!Talking() || tries >= kPersuadeTries || !g_game.persuade || !g_game.persuade(kind)) {
            Expect(test.actor, condition);
            g_case.error = "persuade " + kind + ": not true after " + std::to_string(tries) + " tries";
            return;
        }
        Said();
    }
    Expect(test.actor, condition);
}

// Whether `step` is a Goodbye that needs no open conversation: `bye if open`, or `bye if not <npc>`, which also
// leaves a conversation with `npc` open.
bool ByeIfAny(const TestStep& step) {
    return step.kind == Kind::kBye && (step.text == "if open" || step.text.rfind(kByeIfNot, 0) == 0);
}

// `bye if open` closes a greeting the fight may or may not have forced, `bye if not <npc>` one that is not that
// NPC's; `bye locked` is a Goodbye the game must refuse while a choice is pending.
void Click(const TestStep& step) {
    const auto listed = [](std::vector<std::string> (*list)()) {
        return list ? Joined(list()) : std::string("(not readable)");
    };
    if (!Talking()) {
        if (!ByeIfAny(step)) g_case.error = "no conversation is open";
    } else if (ByeIfAny(step) && step.text != "if open" && !TalkingToOther(step.text.substr(kByeIfNot.size()))) {
        return;
    } else if (step.kind == Kind::kBye && step.text == "locked") {
        if (g_game.bye && g_game.bye()) g_case.error = "Goodbye was not locked: the conversation was left";
    } else if (step.kind == Kind::kChoose && !(g_game.choose && g_game.choose(step.number))) {
        g_case.error = "no choice " + std::to_string(step.number) + "; pending: " + listed(g_game.choices);
    } else if (step.kind == Kind::kPersuade && !(g_game.persuade && g_game.persuade(step.text))) {
        g_case.error = "cannot persuade with '" + step.text + "' (unknown, locked or unpaid)";
    } else {
        Said();
    }
}

// A Goodbye, pressed again while the game refuses it, as a player does: a Goodbye line lists no choice of its own but
// can hold the exit until its conversation closes by itself. True once the player is out, or the case failed.
bool Left(const TestStep& step) {
    if (!Talking() || step.text == "locked" || (ByeIfAny(step) && step.text != "if open")) {
        Click(step);
        return true;
    }
    const std::string pending = g_game.choices ? Joined(g_game.choices()) : "(not readable)";
    const bool left = g_game.bye && g_game.bye();
    const bool done = Retried(left, "Goodbye is locked by a pending choice; pending: " + pending);
    if (left) Said();
    return done;
}

// `ask`: waits, as a player does, for the topic to be listed (Skyrim lists a
// line's new topics only once its whole answer is spoken), up to kAskTicks.
bool Asked(const TestStep& step) {
    if (!Talking()) {
        Click(step);
        return true;
    }
    const bool asked = g_game.ask && g_game.ask(step.text);
    const std::string listed = asked || !g_game.topics ? "(not readable)" : Joined(g_game.topics());
    const bool done = Retried(asked, "topic '" + step.text + "' not listed; listed: " + listed, kAskTicks);
    if (asked) Said();
    return done;
}

// `unlisted`: the open conversation does not list the topic (its whole text, any case), as a player sees it.
bool Unlisted(const TestStep& step) {
    if (!Talking() || !g_game.topics) {
        g_case.error = "unlisted: no conversation is open, or its topics are not readable";
        return true;
    }
    const std::vector<std::string> listed = g_game.topics();
    for (const std::string& text : listed) {
        if (Lower(text) == Lower(step.text)) {
            g_case.error = "topic '" + step.text + "' is listed: " + Joined(listed);
            break;
        }
    }
    return true;
}

// Takes the case back to the `talk` that opened the conversation cut off before this step, as a player hit while
// talking talks again; false when a step other than the talk's own stands between, or after kRetalks times.
// See: docs/commentary/headless_testing.md#a-cut-conversation-is-opened-again
bool TalkAgain(const TestCase& test) {
    std::size_t at = g_case.step;
    while (at > 0) {
        const Kind kind = test.steps[--at].kind;
        if (kind == Kind::kTalk) {
            if (g_case.retalks++ >= kRetalks) return false;
            Log("test: the conversation was cut off -- the player talks to %s again", test.steps[at].text.c_str());
            g_case.step = at;
            g_case.ticksLeft = -1;
            g_case.talkClicks = 0;
            return true;
        }
        if (kind != Kind::kAsk && kind != Kind::kWait) return false;
    }
    return false;
}

// The conversation's steps: each first waits for a posted conversation to open.
bool Conversed(const TestCase& test, const TestStep& step) {
    // A greeting posts its menu, which opens a frame or more later, and
    // one held for the player's move is already open in TES3 terms.
    if (!Talking() && (MenuStillOpening() || ++g_case.talkWait < kTalkWaitTicks)) return false;
    g_case.talkWait = 0;
    if (step.kind == Kind::kAsk && !Talking() && TalkAgain(test)) return false;
    if (step.kind == Kind::kAsk) return Asked(step);
    if (step.kind == Kind::kUnlisted) return Unlisted(step);
    if (step.kind == Kind::kBye) return Left(step);
    if (step.kind == Kind::kPersuade && step.text.find(kUntilWord) != std::string::npos) {
        PersuadedUntil(test, step);
    } else {
        Click(step);
    }
    return true;
}

// `strike <n> <npc>`: the player swings the weapon in hand at the NPC n times, one swing per kStrikeGameMs of the
// game's clock, so a blow can land inside a short window of a fight at any test speed.
bool Struck(const TestStep& step) {
    if (g_case.punches > 0 && !BeatWaited(kStrikeGameMs)) return false;
    if (!Talking() && g_case.punches < step.number) {
        if (g_game.strike && g_game.strike(step.text)) {
            ++g_case.punches;
            return false;
        }
        g_case.error = "strike: the player cannot strike " + step.text;
    }
    g_case.punches = 0;
    return true;
}

// `punch <n> <npc>`: the player throws up to n bare-fisted punches at the NPC,
// a real attack the engine lands. A greeting that opens ends it, as with `walk`.
bool Punched(const TestStep& step) {
    const bool done = Talking() || g_case.punches >= step.number;
    if (!done && g_case.ticksLeft > 0) {
        --g_case.ticksLeft;
        return false;
    }
    if (!done && !(g_game.punch && g_game.punch(step.text))) {
        g_case.error = "punch: the player cannot punch " + step.text;
    } else if (!done) {
        ++g_case.punches;
        g_case.ticksLeft = kPunchTicks;
        return false;
    }
    g_case.punches = 0;
    g_case.ticksLeft = -1;
    return true;
}

// `press`'s controls down by the step's `tick` (from 1): one written `Jump@3` goes down on the third, while the
// others stay held (a run's jump: a step of its own would let go of Forward between, rg-135). One written with a
// position (`Jump@x<-9690`, `Forward@009D4A5D.x>45`) is the game's to send when the player or that object passes it,
// and goes as written.
std::string DueControls(const std::string& controls, int tick) {
    std::string due;
    for (std::size_t at = 0; at <= controls.size();) {
        const std::size_t plus = std::min(controls.find('+', at), controls.size());
        const std::string control = controls.substr(at, plus - at);
        const std::size_t mark = control.find('@');
        const bool timed = mark != std::string::npos && std::isdigit(static_cast<unsigned char>(control[mark + 1])) &&
                           control.find_first_of("<>", mark) == std::string::npos;
        if (!timed) {
            due += (due.empty() ? "" : "+") + control;
        } else if (std::atoi(control.c_str() + mark + 1) <= tick) {
            due += (due.empty() ? "" : "+") + control.substr(0, mark);
        }
        at = plus + 1;
    }
    return due;
}

// Whether a held control's next tick counts: kTickGameMs of game went by since the last that did (right after a load a
// tick was 0.13 s of game, and Forward was let go halfway through a leap).
bool HoldTickDue(bool first) {
    const unsigned now = g_game.gameMs ? g_game.gameMs() : 0;
    if (!first && now && now - g_case.beatFrom < kTickGameMs) return false;
    g_case.beatFrom = now;
    return true;
}

// Ticks a `press` waits for the player to pass the position a control is due at.
constexpr int kPressWaitTicks = 900;
// The same in a try that an `again` after it judges: what never came (a block that did not rise) is a missed try.
constexpr int kTryWaitTicks = 150;

// Whether step `at` stands between an `attempt` and the `again` that goes back to it.
bool InTry(const TestCase& test, std::size_t at) {
    std::size_t from = at, to = at;
    while (from > 0 && test.steps[from].kind != Kind::kAttempt) --from;
    while (to < test.steps.size() && test.steps[to].kind != Kind::kAgain && test.steps[to].kind != Kind::kAttempt) ++to;
    return test.steps[from].kind == Kind::kAttempt && to < test.steps.size() && test.steps[to].kind == Kind::kAgain;
}

// `press <ticks> <control>[+<control>[@<tick>]...]`: the controls held down that many ticks, then let go. With a
// control due at a position the ticks count from there, however long a loaded machine takes to bring the player to it.
bool Pressed(const TestCase& test, const TestStep& step) {
    const bool first = g_case.ticksLeft < 0;
    if (first) g_case.ticksLeft = step.number;
    const int tick = step.number - g_case.ticksLeft + 1;
    const bool due = HoldTickDue(first);
    const bool down = g_case.ticksLeft > 0 || !due;
    if (due) --g_case.ticksLeft;
    const std::string controls = DueControls(step.text, down ? tick : std::numeric_limits<int>::max());
    if (down && controls.empty()) return false;
    if (!g_game.press || !g_game.press(controls, down)) {
        g_case.error = g_game.press ? "press: no control " + controls : "no press hook";
    } else if (down && g_game.pressWaits && g_game.pressWaits()) {
        if (due) ++g_case.ticksLeft;
        const bool judged = InTry(test, g_case.step);
        if (++g_case.loadTicks <= (judged ? kTryWaitTicks : kPressWaitTicks)) return false;
        g_game.press(controls, false);
        if (!judged) g_case.error = "press: the player never passed the position of " + controls;
    } else if (down) {
        return false;
    }
    g_case.loadTicks = 0;
    g_case.ticksLeft = -1;
    return true;
}

// Menus whose opening ends a silence as a line does, for the harness's `quiet`;
// whether each was open at the last tick.
const char* const kSilenceEnders[] = {"MessageBoxMenu", "MorrowindClassMenu", "MorrowindBirthMenu"};
bool g_enderOpen[std::size(kSilenceEnders)] = {};

// Each silence-ending menu that opened since the last tick goes to the results with its time.
void NoteMenusOpened(const TestCase& test) {
    if (!g_game.menuOpen) return;
    for (std::size_t i = 0; i < std::size(kSilenceEnders); ++i) {
        const bool open = g_game.menuOpen(kSilenceEnders[i]);
        if (open && !g_enderOpen[i]) {
            const unsigned game = g_game.gameMs ? g_game.gameMs() : 0;
            WriteLine("{\"menu\":" + Json(kSilenceEnders[i]) + ",\"ms\":" + std::to_string(GetTickCount64()) +
                      ",\"game\":" + std::to_string(game) + ",\"tick\":" + std::to_string(g_tick) +
                      ",\"during\":" + Json(test.name) + "}");
        }
        g_enderOpen[i] = open;
    }
}

// The lines begun since the last tick: each goes to the results now, so the
// run shows when it was spoken, and joins the case for `hear` and its line.
void Listen(const TestCase& test) {
    NoteMenusOpened(test);
    if (!g_game.spoken) return;
    for (const SpokenLine& line : g_game.spoken()) {
        const std::string spoke = "{\"speaker\":" + Json(line.speaker) + ",\"text\":" + Json(line.text);
        WriteLine(spoke + ",\"ms\":" + std::to_string(line.ms) + ",\"game\":" + std::to_string(line.game) +
                  ",\"tick\":" + std::to_string(g_tick) + ",\"during\":" + Json(test.name) + "}");
        g_case.said += (g_case.said.empty() ? "" : ",") + spoke + "}";
        g_heard.push_back(line);
    }
}

// Whether a line the case has not heard yet was begun since the last look: the scene a `hear` waits in goes on.
bool SceneGoesOn() {
    bool fresh = false;
    for (std::size_t i = std::max(g_case.heardSeen, g_case.heardStart); i < g_heard.size() && !fresh; ++i) {
        const auto same = [i](const SpokenLine& line) { return line.text == g_heard[i].text; };
        fresh = std::none_of(g_heard.begin() + g_case.heardStart, g_heard.begin() + i, same);
    }
    g_case.heardSeen = g_heard.size();
    return fresh;
}

// `hear <ticks> <speaker | any> [text]`: waits for the speaker to begin a line
// containing the text; true when heard or timed out.
bool Heard(const TestStep& step) {
    const std::string speaker = Lower(step.text.substr(0, step.text.find(' ')));
    const std::size_t space = step.text.find(' ');
    const std::string want = Lower(space == std::string::npos ? "" : Trim(step.text.substr(space)));
    if (SceneGoesOn()) g_case.deadline = -1;
    StartDeadline(step.number);
    for (std::size_t i = g_heardFrom; i < g_heard.size(); ++i) {
        const SpokenLine& line = g_heard[i];
        if ((speaker == "any" || Lower(line.speaker) == speaker) &&
            Lower(line.text).find(want) != std::string::npos) {
            g_heardFrom = i + 1;
            g_case.deadline = -1;
            return true;
        }
    }
    if (BeforeDeadline(step.number)) {
        if (speaker != "any" && g_case.follow.empty() && g_game.lookRound) g_game.lookRound(speaker);
        return false;
    }
    g_case.deadline = -1;
    std::vector<std::string> lines;
    for (std::size_t i = g_case.heardStart; i < g_heard.size(); ++i) {
        lines.push_back(g_heard[i].speaker + ": " + g_heard[i].text);
    }
    g_case.error = "hear: " + speaker + " never said '" + want + "'; heard: " +
                   (lines.empty() ? std::string("nothing") : Joined(lines));
    return true;
}

// `said <text>` / `unsaid <text>`: fails the case unless (when) a line said in it so far, greetings included,
// contains the text.
bool SaidCheck(const TestStep& step) {
    const std::string want = Lower(Trim(step.text));
    const bool found = Lower(g_case.said).find(want) != std::string::npos;
    if (found != (step.kind == Kind::kSaid)) {
        g_case.error = (found ? "unsaid: '" : "said: never '") + want + (found ? "' was said" : "'");
    }
    return true;
}

// Asks the harness whether `walker` stands off the navmesh, and where to put it on its way to `to`.
void AskMesh(const std::string& walker, const Spot& to) {
    const bool inside = g_game.inInterior && g_game.inInterior() && g_game.cell;
    char line[160];
    std::snprintf(line, sizeof(line), "{\"onmesh\":[%g,%g,%g],\"to\":[%g,%g,%g],\"cell\":", g_game.position(walker, 0),
                  g_game.position(walker, 1), g_game.position(walker, 2), to.x, to.y, to.z);
    WriteLine(line + Json(inside ? g_game.cell() : "") + "}");
    g_awaitedAck = g_written;
}

// The spot the harness answered; false for 'none', a walker that stands on the mesh.
bool MeshAnswer(Spot* on) {
    std::ifstream in(g_resultsPath + ".answer");
    return static_cast<bool>(in >> on->x >> on->y >> on->z);
}

// A `walk` whose player stalled off the navmesh -- slid down a slope past the mesh's edge, where the
// engine's Travel never moves it again -- is put back on the mesh a little further along its route
// (the harness picks the point from the built ESM; it answers 'none' when the player stands on the mesh,
// so a stall on the mesh still fails). True while that is under way; the walk is issued again after.
// See: docs/commentary/headless_testing.md#quest-runs
bool RescuedSlide(float x, float y, float z) {
    if (g_case.rescueAsked) {
        g_case.rescueAsked = false;
        Spot on;
        if (!MeshAnswer(&on)) {
            g_case.rescues = kWalkRescues;
            return false;
        }
        Log("test: the player slid off the navmesh -- put back on it at (%g, %g, %g)", on.x, on.y, on.z);
        if (g_game.walkStop) g_game.walkStop();
        g_game.placeHere("player", on.x, on.y, on.z, 0.0f);
        ++g_case.rescues;
        g_case.ticksLeft = -1;
        return true;
    }
    if (g_case.rescues >= kWalkRescues || !g_game.walkStalled || !g_game.walkStalled() || !g_game.position ||
        !g_game.placeHere) {
        return false;
    }
    AskMesh("player", Spot{x, y, z});
    g_case.rescueAsked = true;
    return true;
}

// A followed NPC no step back got going, thrown off the navmesh by a long step, is put back on it, on the way to
// where its trail began. True on the tick that asks: no step may ask the harness anything beside it.
// See: docs/commentary/headless_testing.md#a-leader-off-the-navmesh
bool AsksForLeader() {
    if (g_case.leaderAsked) {
        g_case.leaderAsked = g_case.leaderLost = false;
        Spot on;
        if (!MeshAnswer(&on) || g_case.follow.empty()) return false;
        Log("follow: %s is off the navmesh -- put back on it at (%g, %g, %g)", g_case.follow.c_str(), on.x, on.y, on.z);
        g_game.placeHere(g_case.follow, on.x, on.y, on.z, 0.0f);
        return false;
    }
    if (!g_case.leaderLost || g_case.asked || g_case.follow.empty()) return false;
    AskMesh(g_case.follow, g_case.followFrom);
    g_case.leaderAsked = true;
    return true;
}

// A `walk` whose travel package never moved the player from where it was issued is the test framework's
// failure, not the game's (the engine sometimes leaves a just-filled Travel standing): it is issued again,
// up to kWalkRestarts times. True when it was.
bool RestartedWalk() {
    if (g_case.restarts >= kWalkRestarts || !g_game.walkStalled || !g_game.walkStalled() || !g_game.position) {
        return false;
    }
    const float px = g_game.position("player", 0), py = g_game.position("player", 1);
    if (std::hypot(px - g_case.walkFrom.x, py - g_case.walkFrom.y) > kWalkStarted) return false;
    Log("test: the walk never started (player still at %g, %g) -- issuing it again", px, py);
    if (g_game.walkStop) g_game.walkStop();
    ++g_case.restarts;
    g_case.ticksLeft = -1;
    return true;
}

// Ends a walk: true, with its retries forgotten and, unless it arrived, the player stopped.
bool WalkEnded(bool arrived) {
    g_case.ticksLeft = -1;
    g_case.rescues = 0;
    g_case.restarts = 0;
    if (!arrived && g_game.walkStop) g_game.walkStop();
    return true;
}

// Hands on the points after a steer's first, as in `steer x y z; x y z; x y z`: the player runs through them all
// without a stop. False when one of them does not read.
bool SteerOn(const std::string& text) {
    for (std::size_t at = text.find(';'); at != std::string::npos; at = text.find(';', at + 1)) {
        Spot next;
        if (!g_game.steerThen || sscanf_s(text.c_str() + at + 1, "%f %f %f", &next.x, &next.y, &next.z) != 3) {
            return false;
        }
        g_game.steerThen(next.x, next.y, next.z);
    }
    return true;
}

// Issues the walk or steer `step` names; false when the backend cannot take it.
bool IssueWalk(const TestStep& step, bool steer, const Spot& to, bool point, const char* pace) {
    if (steer) {
        if (!g_game.steer || !point) return false;
        g_game.steer(to.x, to.y, to.z, std::strcmp(pace, "walk") == 0);
        if (!SteerOn(step.text)) return false;
    } else if (point && g_game.walk) {
        g_game.walk(to.x, to.y, to.z);
    } else if (g_game.walkTo) {
        g_game.walkTo(step.text);
    } else {
        return false;
    }
    if (g_game.position) g_case.walkFrom = {g_game.position("player", 0), g_game.position("player", 1), 0.0f};
    g_case.ticksLeft = kWalkTicks;
    return true;
}

// Sends a player still stuck after the jump back out and past what is in the way, on one side and then the other.
bool WayRound(const Spot& to) {
    constexpr float kOut = 150.0f;
    constexpr float kAside = 250.0f;
    if (g_case.hops < 2 || g_case.hops > 3 || !g_game.position) return false;
    const float x = g_game.position("player", 0), y = g_game.position("player", 1), z = g_game.position("player", 2);
    const float apart = (std::max)(std::hypot(to.x - x, to.y - y), 1.0f);
    const float ahead[2] = {(to.x - x) / apart, (to.y - y) / apart};
    if (g_case.hops == 2) g_case.roundFrom = {x - kOut * ahead[0], y - kOut * ahead[1], z};
    const float side = g_case.hops == 2 ? kAside : -kAside;
    const Spot& out = g_case.roundFrom;
    g_case.round = {out, {out.x + side * ahead[1], out.y - side * ahead[0], z}, to};
    ++g_case.hops;
    Log("test: still stuck; the player goes round by (%g, %g)", g_case.round[1].x, g_case.round[1].y);
    return true;
}

// Whether a way round is still being gone: each leg ends where it leads, or where it stops him.
bool GoingRound(bool stuck) {
    if (g_case.round.empty()) return false;
    if (stuck || g_game.walkDone()) {
        const Spot next = g_case.round.front();
        g_case.round.erase(g_case.round.begin());
        g_game.steer(next.x, next.y, next.z, false);
    }
    return true;
}

// Whether a door has taken the steered player: he is a cell farther from `to` than where he set out.
// See: docs/commentary/headless_testing.md#steering-aims-every-frame
bool TakenByDoor(const Spot& to) {
    constexpr float kCell = 4096.0f;
    if (!g_game.position) return false;
    const float left = std::hypot(to.x - g_game.position("player", 0), to.y - g_game.position("player", 1));
    return left > std::hypot(to.x - g_case.walkFrom.x, to.y - g_case.walkFrom.y) + kCell;
}

// `walk x y z` (or, where the backend walks to references, `walk <ref>`): the
// player walks there, as a player would, so what follows or watches the player
// sees a walk and not a jump. A greeting that opens on the way ends it there,
// as a player stops to talk. `steer x y z` goes there at the controls instead,
// straight over open water; `steer x y z walk` at a walk, as a player edges
// along a narrow ledge; `steer x y z sprint` taps the sprint key on the way. A steered player who is stuck tries once more with a jump, as over rubble, then goes round.
bool Walked(const TestStep& step) {
    Spot to;
    char pace[8] = {};
    const bool steer = step.kind == Kind::kSteer;
    const bool point = sscanf_s(step.text.c_str(), "%f %f %f %7s", &to.x, &to.y, &to.z, pace,
                                static_cast<unsigned>(sizeof(pace))) >= 3;
    if (g_case.ticksLeft < 0) {
        // A walk issued while a door's move is landing starts from the old cell's spot.
        if (MoveLanding()) return false;
        if (!g_game.walkDone || !IssueWalk(step, steer, to, point, pace)) {
            g_case.error = "walk needs x y z and the walk hooks";
            return true;
        }
        g_case.hops = 0;
        g_case.sprintTap = std::strncmp(pace, "sprint", 6) == 0 ? 2 : 0;
        return false;
    }
    if (g_case.hops == 1) {
        ++g_case.hops;
        g_game.press("Jump", false);
    }
    if (g_case.sprintTap && g_game.press) g_game.press("Sprint", --g_case.sprintTap == 1);
    if (steer && TakenByDoor(to)) return WalkEnded(false);
    const bool stuck = g_game.walkStuck && g_game.walkStuck();
    if (GoingRound(stuck)) return false;
    if (g_game.walkDone()) return WalkEnded(true);
    if (Talking()) return WalkEnded(false);
    if (!steer && (RestartedWalk() || (point && RescuedSlide(to.x, to.y, to.z)))) return false;
    if (--g_case.ticksLeft > 0 && !stuck) return false;
    const bool chained = step.text.find(';') != std::string::npos;
    if (stuck && !chained && g_case.hops == 0 && IssueWalk(step, steer, to, point, pace) && g_game.press &&
        g_game.press("Jump", true)) {
        Log("test: stuck short of %s; the player jumps on", step.text.c_str());
        g_case.hops = 1;
        return false;
    }
    if (stuck && steer && !chained && WayRound(to)) return !GoingRound(true);
    WalkEnded(false);
    g_case.error = (stuck ? "steer: the player is stuck short of " : "walk: the player never reached ") +
                   step.text + (g_game.whereIs ? " -- the player " + g_game.whereIs("player") : "");
    return true;
}

// Where a player rounding `pillar` steers next to get it between them and `foe`, `distance` from its middle: the far
// side itself once at most kRoundStep off it, else that far on round the pillar, the shorter way. False at the far side.
bool RoundPillar(const std::string& pillar, const std::string& foe, float distance, Spot* next) {
    constexpr float kPi = 3.14159265f;
    constexpr float kRoundStep = kPi / 3.0f;
    constexpr float kThere = kPi / 8.0f;
    const float x = g_game.position(pillar, 0);
    const float y = g_game.position(pillar, 1);
    const auto bearing = [&](const std::string& ref) {
        return std::atan2(g_game.position(ref, 1) - y, g_game.position(ref, 0) - x);
    };
    const float at = bearing("player");
    const float off = std::remainder(bearing(foe) + kPi - at, 2.0f * kPi);
    const float to = at + std::clamp(off, -kRoundStep, kRoundStep);
    *next = {x + distance * std::cos(to), y + distance * std::sin(to), g_game.position("player", 2)};
    return std::fabs(off) > kThere;
}

// `cover <pillar> <foe> <distance>`: the player runs round the pillar until it stands between them and the foe, for at
// most kCoverTicks, as the foe comes round after them.
bool Covered(const TestStep& step) {
    constexpr int kCoverTicks = 40;
    char pillar[32] = {};
    char foe[32] = {};
    float distance = 0.0f;
    if (!g_game.steer || !g_game.walkDone || !g_game.walkStop || !g_game.position ||
        sscanf_s(step.text.c_str(), "%31s %31s %f", pillar, static_cast<unsigned>(sizeof(pillar)), foe,
                 static_cast<unsigned>(sizeof(foe)), &distance) != 3) {
        g_case.error = "cover needs <pillar> <foe> <distance> and the steer hooks";
        return true;
    }
    if (g_case.ticksLeft < 0) g_case.ticksLeft = kCoverTicks;
    Spot next;
    if (!RoundPillar(pillar, foe, distance, &next) || --g_case.ticksLeft <= 0) return WalkEnded(false);
    g_game.steer(next.x, next.y, next.z, false);
    return false;
}

// Where the spot (x, y) of a moving object, in the object's own frame, is now, at the player's height.
Spot SpotOn(const std::string& ref, float x, float y) {
    const float turn = g_game.position(ref, 3), c = std::cos(turn), s = std::sin(turn);
    return {g_game.position(ref, 0) + x * c + y * s, g_game.position(ref, 1) - x * s + y * c, g_game.position("player", 2)};
}

// `ride <ticks> <ref> <x> <y> <condition>`: the player keeps to that spot of a moving object, tick by tick, until the
// condition holds: between two walls that move over a floor turning the other way. In a try, a rider left kLostRide
// behind (a wall that turned late jumped over them) has missed it.
bool Ridden(const TestCase& test, const TestStep& step) {
    char ref[32] = {};
    float x = 0.0f, y = 0.0f;
    int read = 0;
    if (!g_game.steer || !g_game.walkStop || !g_game.position ||
        sscanf_s(step.text.c_str(), "%31s %f %f %n", ref, static_cast<unsigned>(sizeof(ref)), &x, &y, &read) != 3) {
        g_case.error = "ride needs <ticks> <ref> <x> <y> <condition> and the steer hooks";
        return true;
    }
    TestStep until = step;
    until.text = step.text.substr(read);
    const int there = PlaceHolds(until.text);
    if (there == 0) {
        if (g_case.ticksLeft < 0) g_case.ticksLeft = step.number;
        if (--g_case.ticksLeft <= 0) g_case.error = "ride: not true within " + std::to_string(step.number) + " ticks";
    }
    if (there == 1 || !g_case.error.empty()) g_case.ticksLeft = -1;
    if (there < 0 ? Until(test, until) : g_case.ticksLeft < 0) {
        g_game.walkStop();
        return true;
    }
    constexpr float kLostRide = 250.0f;
    const Spot to = SpotOn(ref, x, y);
    if (std::hypot(to.x - g_game.position("player", 0), to.y - g_game.position("player", 1)) > kLostRide &&
        InTry(test, g_case.step)) {
        Log("test: left behind on the ride");
        g_case.ticksLeft = -1;
        g_game.walkStop();
        return true;
    }
    Log("test: riding at (%.0f, %.0f, %.0f), the spot at (%.0f, %.0f)", g_game.position("player", 0),
        g_game.position("player", 1), to.z, to.x, to.y);
    g_game.steer(to.x, to.y, to.z, false);
    return false;
}

// `board <ref> <x> <y> <reach> [<near>]`: the player goes to the spot (x, y) of a moving object, in the object's own
// frame, coming after it as it moves, until within `reach` of it, for at most kBoardTicks; with `near` they first wait,
// for at most kNearTicks, until it comes that near: one that is near at the start may be on its way off, and goes by.
bool Boarded(const TestStep& step) {
    constexpr int kBoardTicks = 40;
    constexpr int kNearTicks = 900;
    char ref[32] = {};
    float x = 0.0f, y = 0.0f, reach = 0.0f, near_ = 0.0f;
    if (!g_game.steer || !g_game.walkStop || !g_game.position ||
        sscanf_s(step.text.c_str(), "%31s %f %f %f %f", ref, static_cast<unsigned>(sizeof(ref)), &x, &y, &reach,
                 &near_) < 4) {
        g_case.error = "board needs <ref> <x> <y> <reach> [<near>] and the steer hooks";
        return true;
    }
    if (g_case.ticksLeft < 0) g_case.ticksLeft = near_ > 0.0f ? kBoardTicks + kNearTicks : kBoardTicks;
    const Spot to = SpotOn(ref, x, y);
    const float off = std::hypot(to.x - g_game.position("player", 0), to.y - g_game.position("player", 1));
    if (g_case.ticksLeft > kBoardTicks) {
        --g_case.ticksLeft;
        if (off > near_) g_case.wasFar = true;
        if (off > near_ || !g_case.wasFar) return false;
        g_case.wasFar = false;
        g_case.ticksLeft = kBoardTicks;
    }
    if (off <= reach || --g_case.ticksLeft <= 0) {
        Log("test: %.0f from the spot at (%.0f, %.0f)", off, to.x, to.y);
        return WalkEnded(false);
    }
    g_game.steer(to.x, to.y, to.z, false);
    return false;
}

// `again <times> <condition>`: unless the condition holds, the case goes back to its last
// `steer`, or to an `attempt` before it, at most `times` times: a player who misses a jump goes back and jumps again.
bool TriedAgain(const TestCase& test, const TestStep& step) {
    const int verdict = Judge(test.actor, step.text, nullptr);
    if (verdict == kPending) return false;
    if (verdict == 1) return true;
    const auto last = [&](Kind kind) {
        std::size_t at = g_case.step;
        while (at > 0 && test.steps[at].kind != kind) --at;
        return test.steps[at].kind == kind ? at : g_case.step;
    };
    const std::size_t attempt = last(Kind::kAttempt);
    const std::size_t back = attempt < g_case.step ? attempt : last(Kind::kSteer);
    if (back == g_case.step || ++g_case.tries[g_case.step] > step.number) {
        g_case.error = "again: still not true: " + step.text;
        return true;
    }
    Log("test: try %d missed: back to step %zu", g_case.tries[g_case.step], back + 1);
    g_case.step = back;
    return false;
}

// `pace <speed>`: the --fast speed from here on; 0 is the default.
void SetPace(float speed) {
    if (g_game.setPace) {
        g_game.setPace(speed);
    } else if (speed > 0.0f) {
        g_case.error = "no pace hook";
    }
}

// A case's speed from its start: its leading `pace` step's, else the default (0), so a
// window the case before opened at that speed is never run at the default in between.
float LeadingPace(const TestCase& test) {
    const bool leads = !test.steps.empty() && test.steps.front().kind == Kind::kPace;
    return leads ? std::strtof(test.steps.front().text.c_str(), nullptr) : 0.0f;
}

// `console <command>`: the harness runs a Skyrim console command -- one that
// does a player's action faster -- and the case goes on once it has.
void Console(const std::string& command) {
    WriteLine("{\"console\":" + Json(command) + "}");
    g_awaitedAck = g_written;
}

// `shot <name> [look <ref> ...]` / `clip <name> <seconds> [look ...]`, and the SHOT_AT moment: the harness
// captures the game for a proof (only when the run has `--proof`), and the case goes on once it has.
void Capture(const TestCase& test, const std::string& kind, const std::string& what) {
    WriteLine("{\"capture\":" + Json(kind) + ",\"what\":" + Json(what) + ",\"in\":" + Json(test.name) +
              ",\"step\":" + std::to_string(g_case.step) + "}");
    g_awaitedAck = g_written;
}

// Whether the step just done brings the case to the SHOT_AT moment: the step count a failure reported.
bool AtShotStep(const TestCase& test) {
    return !g_shotCase.empty() && test.name == g_shotCase &&
           g_case.step == (std::max)(std::size_t{1}, (std::min)(g_shotStep, test.steps.size()));
}

// Takes the trailing ` <word>` off `text`; whether it was there.
bool TakeLastWord(std::string* text, const std::string& word) {
    const std::string tail = " " + word;
    if (text->size() <= tail.size() || text->compare(text->size() - tail.size(), tail.size(), tail) != 0) return false;
    text->resize(text->size() - tail.size());
    return true;
}

// `follow`, `defend` and `dies` switch on for the rest of the case; false when the game cannot do them.
bool Switched(const TestStep& step) {
    if (step.kind == Kind::kDies) {
        g_case.dies = true;
        return true;
    }
    if (step.kind == Kind::kDefend) {
        g_case.defend = true;
        g_case.ally = step.text;
        if (!g_game.killPlayerAttackers) g_case.error = "no defend hook";
        if (!step.text.empty() && !g_game.killAttackersOf) g_case.error = "no defend-an-ally hook";
        return true;
    }
    // `follow <npc> <distance> [setpos | close]`: a trailing number is how far back the player keeps.
    std::string text = step.text;
    g_case.followSetPos = TakeLastWord(&text, "setpos");
    g_case.followClose = TakeLastWord(&text, "close");
    const std::size_t space = text.find_last_of(' ');
    char* end = nullptr;
    const float gap = space == std::string::npos ? 0.0f : std::strtof(text.c_str() + space + 1, &end);
    const bool hasGap = gap > 0.0f && end && *end == 0;
    g_case.follow = hasGap ? text.substr(0, space) : text;
    g_case.followGap = hasGap ? gap : 0.0f;
    g_case.trail.clear();
    if (!step.text.empty() && !(g_game.position && g_game.distance && g_game.placeHere)) {
        g_case.error = "no follow hooks";
    }
    return true;
}

// Whether the talk at this step may end itself, its greeting a Goodbye line begun before the click: the case
// follows it with `bye if open`, and its next judge decides.
bool TalkMayEndItself(const TestCase& test) {
    const std::size_t next = g_case.step + 1;
    return next < test.steps.size() && test.steps[next].kind == Kind::kBye && test.steps[next].text == "if open";
}

// Does `step`; true once it is finished.
bool Advance(const TestCase& test, const TestStep& step) {
    switch (step.kind) {
        case Kind::kWait:
            return step.text == kBeat ? BeatWaited(step.number) : Waited(step.number);
        case Kind::kTalk:
            return Talked(step.text, TalkMayEndItself(test));
        case Kind::kExpect:
            return Expect(test.actor, step.text);
        case Kind::kRun:
            return Ran(test.actor, step.text);
        case Kind::kRest:
            return Rested(test, step);
        case Kind::kUntil:
            return Until(test, step);
        case Kind::kActivate:
            return Activated(step.text);
        case Kind::kTake:
            if (!g_game.take) g_case.error = "no take hook";
            if (g_game.take) g_game.take(step.text);
            return true;
        case Kind::kConsole:
            Console(step.text);
            return true;
        case Kind::kShot:
        case Kind::kClip:
            if (g_captures) Capture(test, step.kind == Kind::kShot ? "shot" : "clip", step.text);
            return true;
        case Kind::kWalk:
        case Kind::kSteer:
            return Walked(step);
        case Kind::kPunch:
            return Punched(step);
        case Kind::kStrike:
            return Struck(step);
        case Kind::kFollow:
        case Kind::kDefend:
        case Kind::kDies:
            return Switched(step);
        case Kind::kApproach:
            return Approached(step.text);
        case Kind::kPace:
            SetPace(std::strtof(step.text.c_str(), nullptr));
            return true;
        case Kind::kPress:
            return Pressed(test, step);
        case Kind::kCover:
            return Covered(step);
        case Kind::kRide:
            return Ridden(test, step);
        case Kind::kBoard:
            return Boarded(step);
        case Kind::kAgain:
            return TriedAgain(test, step);
        case Kind::kAttempt:
            return true;
        case Kind::kEquip:
            if (g_game.equip) g_game.equip(step.text);
            else g_case.error = "no equip hook";
            return true;
        case Kind::kPlace:
            Place(step.text);
            return true;
        case Kind::kSneak:
            if (g_game.sneak) g_game.sneak();
            else g_case.error = "no sneak hook";
            return true;
        case Kind::kHear:
            return Heard(step);
        case Kind::kUnsaid:
        case Kind::kSaid:
            return SaidCheck(step);
        case Kind::kButton:
        case Kind::kPick:
        case Kind::kClose:
        case Kind::kSleep:
            return Answered(step);
        default:
            return Conversed(test, step);
    }
}

float Apart(const Spot& a, const Spot& b) { return std::hypot(a.x - b.x, a.y - b.y); }

// Keeps the player on the followed NPC's trail, as a player walking behind it
// does: an `until` alone stands still while an escort walks off. Not Position,
// which sends an indoor player to the exterior; nor SetPos, which, repeated
// every tick on the player, never lands.
// A `fillTrail` game (off for every other game, whose follow is unchanged): at a fast pace the NPC
// covers several steps between two looks, so its way between them is filled in and a point just
// behind it always exists. A longer jump is a door: the trail starts again.
void FillTrail(std::deque<Spot>& trail, const Spot& at) {
    if (!trail.empty() && Apart(trail.back(), at) >= kTrailStep * kTrailPoints) trail.clear();
    while (!trail.empty() && Apart(trail.back(), at) >= 2.0f * kTrailStep) {
        const Spot from = trail.back();
        const float part = kTrailStep / Apart(from, at);
        trail.push_back({from.x + (at.x - from.x) * part, from.y + (at.y - from.y) * part,
                         from.z + (at.z - from.z) * part});
    }
}

// A `fillTrail` game: a leader that sank into a stair for one long step stands on its tread again at the next, so
// the trail's points where it now stands are raised to it; a storey apart (kFell) is another floor.
// See: docs/commentary/headless_testing.md#a-follower-under-the-floor
void RaiseTrail(std::deque<Spot>& trail, const Spot& at) {
    for (Spot& point : trail) {
        if (Apart(point, at) < kTrailStep && point.z < at.z && at.z - point.z < kFell) point.z = at.z;
    }
}

// A `fillTrail` game: an NPC that turned round and walked back onto the player (closer than kInTheWay) has the
// player on its way; the spot is then the way it just came, up to `slack` behind it, as a player steps aside (60b:
// Baurus stood 8 from the player for minutes, and walked on at once when the player moved). Always ground it stood
// on: a point worked out from its heading was in mid-air over the Gardens chasm, and Jayred followed the player down.
// See: docs/commentary/headless_testing.md#a-follower-steps-aside-on-the-trail
bool StepAside(const std::deque<Spot>& trail, const Spot& at, float gap, float slack, Spot* out) {
    if (!g_game.fillTrail || gap >= kInTheWay || trail.size() < 2) return false;
    const Spot& from = trail[trail.size() - 2];
    if (Apart(from, at) < 1.0f) return false;
    const Spot* behind = nullptr;
    for (auto it = trail.rbegin(); it != trail.rend(); ++it) {
        const float along = (it->x - at.x) * (from.x - at.x) + (it->y - at.y) * (from.y - at.y);
        if (Apart(*it, at) < 1.0f) continue;
        if (along <= 0.0f) break;
        behind = &*it;
        if (Apart(*it, at) >= slack) break;
    }
    if (!behind || Apart(*behind, at) <= gap) return false;
    *out = *behind;
    return true;
}

// A `fillTrail` game: the followed NPC has stood kBlockedTicks with the player within twice `slack` -- the
// player is on its path (60a sewer stair top: Baurus stood 3600 ticks, and walked on the moment the player
// was put behind him; with the player's collision off he still waited). The spot is kStepBack back along
// its trail, the way it came, as a player clears the way -- and on the far side of the NPC from the player: a
// trail that looped (SE02 Jayred circling a climb) has its newest far point ahead of him, on his way again.
// A case's own follow distance is the least step back: Liberty Prime's pathing radius is 164, so a player put
// kStepBack behind him stood inside it and held him for good (fo3 m11_16 .. m11_25). With no trail that far
// back (he had not moved since the player was put beside him, m11_26), the player backs off along their own line.
bool StepBack(const std::deque<Spot>& trail, const Spot& at, float gap, float slack, Spot* out) {
    const auto offLine = [&at](const Spot& me, float by) {
        const float from = (std::max)(Apart(me, at), 1.0f);
        return Spot{at.x + (me.x - at.x) / from * by, at.y + (me.y - at.y) / from * by, at.z};
    };
    if (!g_game.fillTrail) return false;
    if (Apart(g_case.followStill, at) >= kJostled) {
        g_case.followStill = at;
        g_case.followStillTicks = 0;
        g_case.followBacks = 0;
        return false;
    }
    if (++g_case.followStillTicks < kBlockedTicks || gap >= 2.0f * slack || trail.empty()) return false;
    g_case.followStillTicks = 0;
    const Spot me{g_game.position("player", 0), g_game.position("player", 1), 0.0f};
    if (++g_case.followBacks > kStepBacks) {
        const bool leaves = Apart(trail.front(), at) >= kStepBack;
        g_case.followBacks = 0;
        g_case.leaderLost = true;
        g_case.followAwayTicks = leaves ? kAwayTicks : kOffLineTicks;
        *out = leaves ? trail.front() : offLine(me, kOffLine);
        return true;
    }
    const float least = (std::max)(kStepBack, g_case.followGap);
    const Spot* back = nullptr;
    const Spot* away = nullptr;
    for (auto it = trail.rbegin(); it != trail.rend(); ++it) {
        if (Apart(*it, at) < least) continue;
        if (!back) back = &*it;
        if ((it->x - at.x) * (me.x - at.x) + (it->y - at.y) * (me.y - at.y) < 0.0f) {
            away = &*it;
            break;
        }
    }
    if (!back && g_case.followGap > 0.0f) {
        *out = offLine(me, least);
        return true;
    }
    *out = away ? *away : back ? *back : trail.front();
    return Apart(*out, at) >= kInTheWay;
}

// Puts the player on `spot` facing the followed NPC at `at`.
// See: docs/commentary/headless_testing.md#a-follow-move-is-a-setpos-outdoors
void MovePlayerTo(const Spot& spot, const Spot& at) {
    const float zRot = std::atan2(at.x - spot.x, at.y - spot.y) * 57.29578f;
    if (g_case.followSetPos && g_game.nudge && g_game.nudge(spot.x, spot.y, spot.z, zRot)) return;
    g_game.placeHere("player", spot.x, spot.y, spot.z, zRot);
}

void Console(const std::string& command);

// See: docs/commentary/headless_testing.md#a-leader-held-by-a-long-step
void KeepFollowing() {
    if (g_case.follow.empty() || !g_game.position || !g_game.distance || !g_game.placeHere) return;
    const std::string& npc = g_case.follow;
    const Spot at{g_game.position(npc, 0), g_game.position(npc, 1), g_game.position(npc, 2)};
    std::deque<Spot>& trail = g_case.trail;
    const float gap = g_game.distance("player", npc);
    const float gameSlack = g_game.followSlack > 0.0f ? g_game.followSlack : kFollowSlack;
    const float slack = g_case.followGap > 0.0f ? g_case.followGap : gameSlack;
    Spot aside;
    if (g_game.fillTrail) {
        FillTrail(trail, at);
        RaiseTrail(trail, at);
    }
    if (trail.empty()) g_case.followFrom = at;
    if (trail.empty() || Apart(trail.back(), at) >= kTrailStep) trail.push_back(at);
    while (trail.size() > kTrailPoints) trail.pop_front();
    if (g_case.followAwayTicks > 0) {
        --g_case.followAwayTicks;
        return;
    }
    if (StepAside(trail, at, gap, slack, &aside)) {
        Log("follow: %s walked onto the player (%g) -- the player steps behind it", npc.c_str(), gap);
        MovePlayerTo(aside, at);
        g_case.followHoldTicks = kAsideHoldTicks;
        return;
    }
    if (StepBack(trail, at, gap, slack, &aside)) {
        if (g_game.onPath && Apart(g_case.followReset, at) >= kJostled && g_game.onPath(npc)) {
            g_case.followReset = at;
            Log("follow: %s stands still on a path the engine still follows -- its AI is reset", npc.c_str());
            Console(npc + ".resetai");
            return;
        }
        if (g_game.freeLeader && g_game.freeLeader(npc)) return;
        Log("follow: %s has stood still with the player %g from it -- the player %s", npc.c_str(), gap,
            g_case.followAwayTicks > 0 ? "walks off and comes back" : "steps back out of its way");
        MovePlayerTo(aside, at);
        g_case.followHoldTicks = g_case.followAwayTicks == kOffLineTicks ? 0 : kBackHoldTicks;
        return;
    }
    const float gameBehind = g_game.followBehind > 0.0f ? g_game.followBehind : kFollowBehind;
    const float behind = g_case.followGap > 0.0f ? g_case.followGap : gameBehind;
    // See: docs/commentary/headless_testing.md#a-follower-on-a-short-leash
    const float lead = g_case.followClose ? kCloseLead * slack : kHoldLead * slack + kStepBack;
    if (g_case.followHoldTicks > 0 && gap < lead) {
        --g_case.followHoldTicks;
        return;
    }
    g_case.followHoldTicks = 0;
    if (gap <= slack || gap == std::numeric_limits<float>::max()) return;
    const Spot* spot = &trail.front();
    for (const Spot& point : trail) {
        if (Apart(point, at) >= behind) spot = &point;
    }
    // Already there: a move every tick would hold every `until` (MoveLanding) forever.
    const Spot me{g_game.position("player", 0), g_game.position("player", 1), 0.0f};
    // A `fillTrail` game: with no trail behind the NPC yet (it has not moved since a door), the only point is
    // the NPC itself, and a player put there lands beside it, in its way (55b). The player closes in along
    // its own line to the NPC instead, staying on the side it came from.
    Spot closer;
    if (g_game.fillTrail && Apart(*spot, at) < behind) {
        const float part = slack / (std::max)(Apart(me, at), slack);
        closer = {at.x + (me.x - at.x) * part, at.y + (me.y - at.y) * part, at.z};
        spot = &closer;
    }
    const bool fell = g_game.fillTrail && spot->z - g_game.position("player", 2) >= kFell;
    if (Apart(me, *spot) < kTrailStep && !fell) return;
    Log("follow: the player moves to (%g, %g, %g), %g behind %s", spot->x, spot->y, spot->z, gap, npc.c_str());
    MovePlayerTo(*spot, at);
}

bool IsAction(Kind kind) {
    return kind != Kind::kWait && kind != Kind::kExpect && kind != Kind::kUntil && kind != Kind::kHear &&
           kind != Kind::kUnsaid && kind != Kind::kSaid && kind != Kind::kUnlisted && kind != Kind::kShot &&
           kind != Kind::kClip && kind != Kind::kAgain && kind != Kind::kAttempt &&
           kind != Kind::kBoard && kind != Kind::kRide;
}

void Report(const TestCase& test) {
    const bool ok = g_case.error.empty() && g_case.expectsHeld;
    ok ? ++g_passed : ++g_failed;
    std::string line = "{\"case\":" + Json(test.name) + ",\"ok\":" + (ok ? "true" : "false");
    if (!g_case.error.empty()) line += ",\"error\":" + Json(g_case.error);
    if (!ok) line += ",\"step\":" + std::to_string(g_case.step);
    line += ",\"expects\":[" + g_case.expects + "],\"said\":[" + g_case.said + "]";
    if (g_game.newIssues) line += ",\"unported\":" + JsonList(g_game.newIssues());
    WriteLine(line + "}");
    Log("test: %s  %s%s%s", ok ? "PASS" : "FAIL", test.name.c_str(), g_case.error.empty() ? "" : " -- ",
        g_case.error.c_str());
}

// Reads the case file once; whether the runner has work to do.
bool Active() {
    if (g_mode == Mode::kUnknown) {
        const std::string prefix = g_game.envPrefix;
        const std::string casesPath = Env(prefix + "CASES");
        g_mode = Mode::kOff;
        if (casesPath.empty()) return false;
        std::ifstream in(casesPath);
        g_cases = ParseTestCases(in);
        g_resultsPath = Env(prefix + "RESULTS");
        g_out.open(g_resultsPath, std::ios::out | std::ios::trunc);
        if (!in.is_open() || !g_out) {
            Log("test: cannot read %s or write the results file", casesPath.c_str());
            return false;
        }
        g_stopOnFail = !Env(prefix + "STOP_ON_FAIL").empty();
        g_checkpoints = !Env(prefix + "CHECKPOINTS").empty();
        g_captures = !Env(prefix + "CAPTURES").empty();
        const std::string shotAt = Env(prefix + "SHOT_AT");
        const std::size_t tab = shotAt.find('\t');
        g_shotCase = shotAt.substr(0, tab);
        g_shotStep = tab == std::string::npos ? 0 : std::strtoul(shotAt.c_str() + tab + 1, nullptr, 10);
        if (g_game.start) g_game.start();
        Log("test: %zu case(s) from %s", g_cases.size(), casesPath.c_str());
        g_mode = Mode::kActive;
    }
    return g_mode == Mode::kActive;
}

void Finish() {
    std::string line = "{\"done\":true,\"passed\":" + std::to_string(g_passed) + ",\"failed\":" +
                       std::to_string(g_failed) + ",\"skipped\":" + std::to_string(g_cases.size() - g_next);
    if (g_game.realCommands) {
        const std::vector<std::string> uncovered = UncoveredCommands(g_cases, g_game.realCommands());
        WriteLine(line + ",\"uncovered\":" + JsonList(uncovered) + "}");
        Log("test: done, %d passed, %d failed, %zu real command(s) no case names", g_passed, g_failed,
            uncovered.size());
    } else {
        WriteLine(line + "}");
        Log("test: done, %d passed, %d failed", g_passed, g_failed);
    }
    g_out.close();
    g_mode = Mode::kFinished;
}

// Whether the harness has handled every line the runner waits on.
bool Acknowledged() {
    std::ifstream in(g_resultsPath + ".ack");
    int done = 0;
    return in >> done && done >= g_awaitedAck;
}

// A leg of a route: a walk or steer, or the Goodbye that closes a greeting met on the way.
bool OnRoute(const TestStep& step) {
    return step.kind == Kind::kWalk || step.kind == Kind::kSteer ||
           ByeIfAny(step);
}

// A held game ends a route there, as a player stops to read a message; true when it did.
bool RouteCut(const TestCase& test) {
    if (!OnRoute(test.steps[g_case.step])) return false;
    if (g_case.ticksLeft >= 0 && g_game.walkStop) g_game.walkStop();
    g_case.ticksLeft = -1;
    while (g_case.step < test.steps.size() && OnRoute(test.steps[g_case.step])) ++g_case.step;
    return true;
}

// Whether `step` must wait for the world while a menu holds the game; an `until`
// already true does not (its verdict and left side go to `verdict`/`left`). A `run`
// whose harness request is out has run already: only its answer is left to read,
// and a menu its own command opened (`setlevel` -> the level-up dialog) must not
// hold it; nor may a menu a `press` opened keep its key down. Only a game without an in-game `run` hook asks the harness.
bool WaitsOnMenu(const TestCase& test, const TestStep& step, int* verdict, std::string* left) {
    const bool sent = step.kind == Kind::kRun && g_case.asked;
    const bool needsWorld = (step.kind == Kind::kRun && !sent) || step.kind == Kind::kActivate ||
                            step.kind == Kind::kUntil ||
                            step.kind == Kind::kWalk || step.kind == Kind::kSteer || step.kind == Kind::kTalk ||
                            (step.kind == Kind::kPress && g_case.ticksLeft < 0);
    if (!needsWorld) return false;
    if (step.kind == Kind::kUntil) *verdict = Judge(test.actor, step.text, g_game.judge ? nullptr : left);
    return *verdict != 1;
}

std::atomic<bool> g_playerDied{false};

// Steps the case on: after an action it yields the tick, so the game sees it.
void RunSteps(const TestCase& test, bool held) {
    while (g_case.step < test.steps.size() && g_case.error.empty()) {
        const TestStep& step = test.steps[g_case.step];
        if (held && !Talking() && RouteCut(test)) continue;
        int verdict = -1;
        std::string left = "null";
        if (held && !Talking() && WaitsOnMenu(test, step, &verdict, &left)) {
            if (g_case.heldTicks >= kNoticeTicks && g_game.dismissNotice && g_game.dismissNotice()) {
                g_case.heldTicks = 0;
                return;
            }
            // A sleep runs its hours in real time at 1x, far past what any other menu may hold.
            const int limit = MenuUp(kSleepWaitMenu) ? kHeldTicks * kSleepHeldFactor : kHeldTicks;
            if (++g_case.heldTicks > limit) g_case.error = HeldMenuError();
            return;
        }
        g_case.heldTicks = 0;
        if (verdict == 1 && !g_game.judge) {
            g_case.deadline = -1;
            g_case.ticksLeft = -1;
            Record(step.text, 1, left);
        } else if (!Advance(test, step)) {
            return;
        }
        Log("test: tick %lld game %u ms step %zu done: %.60s", g_tick, g_game.gameMs ? g_game.gameMs() : 0, g_case.step + 1,
            step.text.c_str());
        ++g_case.step;
        if (AtShotStep(test)) Capture(test, "shot", "at_step");
        if (IsAction(step.kind) || g_awaitedAck) return;
    }
}

// The start of case `test`: fresh progress, and its leading speed.
void StartCase(const TestCase& test) {
    g_case = Progress{};
    g_case.started = true;
    g_case.heardStart = g_heard.size();
    if (g_game.newIssues) g_game.newIssues();
    SetPace(LeadingPace(test));
}

}  // namespace

void SetTestBackend(const TestBackend& backend) { g_game = backend; }

void ResetTestRunner() {
    if (g_out.is_open()) g_out.close();
    g_mode = Mode::kUnknown;
    g_cases.clear();
    g_next = 0;
    g_startTicks = kStartTicks;
    g_tick = 0;
    g_written = g_awaitedAck = g_passed = g_failed = 0;
    g_case = Progress{};
    g_heard.clear();
    g_heardFrom = 0;
}

bool TestCasesRequested(const char* prefix) { return !Env(std::string(prefix) + "CASES").empty(); }

const std::vector<std::string>& TestStepNames() {
    static const std::vector<std::string> kNames = {
        "run",  "wait",  "expect", "talk", "ask",     "choose",   "bye",   "button",   "activate",
        "until", "pick", "close",  "take", "console", "persuade", "sleep", "walk",     "follow",
        "defend", "punch", "rest", "steer", "approach", "pace", "hear", "unsaid", "said", "unlisted", "sneak",
        "press", "equip", "shot", "clip", "strike", "again", "attempt", "cover", "board", "ride", "place", "dies"};
    return kNames;
}

std::vector<TestCase> ParseTestCases(std::istream& in) {
    const std::vector<std::string>& kinds = TestStepNames();
    std::set<std::string> directives(kinds.begin(), kinds.end());
    directives.insert({"case", "end"});
    std::vector<TestCase> cases;
    TestStep* body = nullptr;
    std::string line;
    while (std::getline(in, line)) {
        const std::string text = Trim(line);
        const std::string word = Lower(text.substr(0, text.find_first_of(" \t")));
        const std::string rest = Trim(text.substr(word.size()));
        if (text.empty() || text[0] == '#') continue;
        if (body && !directives.count(word)) {
            body->text += text + "\n";
            continue;
        }
        body = nullptr;
        if (word == "case") cases.push_back(TestCase{rest});
        if (cases.empty() || word == "case" || word == "end") continue;
        TestCase& test = cases.back();
        if (word == "actor") {
            test.actor = rest;
            continue;
        }
        const auto at = std::find(kinds.begin(), kinds.end(), word);
        if (at == kinds.end()) {
            // A script line after a step opens its own body rather than vanishing.
            test.steps.push_back(TestStep{Kind::kRun, text + "\n", 0});
            body = &test.steps.back();
            continue;
        }
        TestStep step{static_cast<Kind>(at - kinds.begin()), rest, std::max(0, std::atoi(rest.c_str()))};
        if (word == "until" || word == "punch" || word == "strike" || word == "hear" || word == "press" ||
            word == "again" || word == "ride") {
            step.text = Trim(rest.substr(std::min(rest.size(), rest.find(' '))));
        }
        if (word == "until" && !step.text.empty() && step.text[0] == '@') {
            const std::size_t end = std::min(step.text.size(), step.text.find(' '));
            step.ref = step.text.substr(1, end - 1);
            step.text = Trim(step.text.substr(end));
        }
        const bool quoted = rest.size() > 1 && rest.front() == '"' && rest.back() == '"';
        if (quoted && word != "run" && word != "expect") step.text = rest.substr(1, rest.size() - 2);
        test.steps.push_back(step);
        if (word == "run") body = &test.steps.back();
    }
    for (TestCase& test : cases) {
        for (std::size_t i = test.steps.size(); i-- > 0;) {
            const bool waits = i + 1 < test.steps.size() && test.steps[i + 1].kind == Kind::kWait;
            if (IsAction(test.steps[i].kind) && !waits) {
                const bool bye = test.steps[i].kind == Kind::kBye;
                test.steps.insert(test.steps.begin() + i + 1, bye ? TestStep{Kind::kWait, kBeat, kByeBeatGameMs}
                                                                  : TestStep{Kind::kWait, "", kSettleTicks});
            }
        }
    }
    return cases;
}

std::vector<std::string> UncoveredCommands(const std::vector<TestCase>& cases,
                                           const std::vector<std::string>& real) {
    std::set<std::string> named;
    for (const TestCase& test : cases) {
        std::string text;
        for (const TestStep& step : test.steps) {
            if (step.kind == Kind::kRun || step.kind == Kind::kExpect || step.kind == Kind::kUntil) {
                text += step.text + "\n";
            }
        }
        std::string word;
        for (const char c : Lower(text) + "\n") {
            if (std::isalnum(static_cast<unsigned char>(c)) || c == '_') {
                word += c;
            } else if (!word.empty()) {
                named.insert(word);
                word.clear();
            }
        }
    }
    std::vector<std::string> uncovered;
    for (const std::string& name : real) {
        if (!named.count(name)) uncovered.push_back(name);
    }
    return uncovered;
}

// Logs the open kHoldingMenus each time that set changes, with the tick, so a run shows when a menu came or went.
void NoteMenus() {
    static std::string s_open;
    std::string open;
    for (const char* name : kHoldingMenus) {
        if (MenuReported(name)) open += (open.empty() ? "" : ", ") + std::string(name);
    }
    if (open == s_open) return;
    s_open = open;
    Log("test: tick %d menus open: %s", g_tick, open.empty() ? "none" : open.c_str());
}

void TickTestRunner() {
    if (!Active() || (g_game.inWorld && !g_game.inWorld()) || g_startTicks-- > 0) return;
    ++g_tick;
    NoteMenus();
    if (g_next >= g_cases.size()) {
        Finish();
        return;
    }
    const TestCase& test = g_cases[g_next];
    Listen(test);
    if (g_awaitedAck && !Acknowledged()) return;
    g_awaitedAck = 0;
    if (!g_case.started) {
        g_playerDied = false;
        StartCase(test);
    }
    if (g_playerDied.exchange(false) && !g_case.dies) g_case.error = "the player died";
    const bool held = g_game.held && g_game.held();
    // A player defending itself, or walking behind a guide, kills its attackers.
    if (!held && !Talking() && (g_case.defend || !g_case.follow.empty()) && g_game.killPlayerAttackers) {
        if (!g_case.ally.empty() && g_game.killAttackersOf) {
            g_game.killAttackersOf(g_case.ally);
        } else {
            g_game.killPlayerAttackers();
        }
    }
    if (!held && !Talking()) KeepFollowing();
    if (AsksForLeader()) return;
    RunSteps(test, held);
    if (g_case.step < test.steps.size() && g_case.error.empty()) return;
    Report(test);
    ++g_next;
    const bool failed = !g_case.error.empty() || !g_case.expectsHeld;
    g_case = Progress{};
    if (failed && g_stopOnFail) Finish();
    if (!failed && g_checkpoints) g_awaitedAck = g_written;
}

void NotePlayerDied() { g_playerDied = true; }

}  // namespace tesruntime::test
