// The TES4 test runner's game side; see test_game.h.

#include "test_game.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "exit_hold.h"
#include "glide.h"
#include "hook.h"
#include "ids.h"
#include "inventory_use.h"
#include "log.h"
#include "movie.h"
#include "peers.h"
#include "spin.h"
#include "test_camera.h"
#include "test_jump.h"
#include "test_list_locks.h"
#include "test_menu_clock.h"
#include "test_path_queue.h"
#include "test_runner.h"
#include "test_sunk.h"
#include "test_voices.h"
#include "ui_message.h"

namespace tesruntime {

namespace {

using GetPlayerFn = void* (*)(void* vm, std::uint32_t stack, void* tag);
using RefFormFn = void* (*)(void* vm, std::uint32_t stack, void* ref);
using RefIntFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* ref);
using RefBoolFn = bool (*)(void* vm, std::uint32_t stack, void* ref);
using ClosestRefFn = void* (*)(void* vm, std::uint32_t stack, void* tag, void* base, float x, float y, float z,
                               float radius);
using ActivateFn = void (*)(void* vm, std::uint32_t stack, void* ref, void* activator,
                            bool defaultOnly);
using AddItemFn = void (*)(void* vm, std::uint32_t stack, void* ref, void* item,
                           std::int32_t count, bool silent);
using ItemCountFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* ref, void* form);
using FxCallbackFn = void (*)(void* args);
using AddSubtitleFn = void (*)(void* manager, void* speaker, const char* text, bool force);
using PathToFn = std::int32_t (*)(void* actor, void* target, float speed);
using AiDrivenFn = void (*)(void* vm, std::uint32_t stack, void* tag, bool on);
using GlobalCallFn = void (*)(void* vm, std::uint32_t stack, void* tag);
using PlaceAtMeFn = void* (*)(void* vm, std::uint32_t stack, void* self, void* base,
                             std::int32_t count, bool forcePersist, bool initiallyDisabled);
using RefCallFn = void (*)(void* vm, std::uint32_t stack, void* ref);
using EquipObjectFn = void (*)(void* manager, void* actor, void* item, void* extraList, std::uint32_t count,
                               void* slot, bool queue, bool force, bool sounds, bool applyNow);
using ExtraListFn = void* (*)(void* list);
using MoveToFn = void (*)(void* vm, std::uint32_t stack, void* ref, void* target, float dx, float dy, float dz,
                          bool matchRotation);

// Milliseconds between the runner's steps, about 30 a real second.
constexpr int kTickMs = 33;
// Ticks between the third-person switch and the path: the Morrowind runtime
// measured a package started during the camera switch leaving the player
// standing for good (docs/commentary/morrowind_runtime.md#the-walk-step).
constexpr int kWalkSettleTicks = 30;
// How near the player counts as arrived, on the ground plane, as the
// Morrowind runtime's walk.
constexpr float kArrivedDistance = 128.0f;
// Ticks the player stands still, its path dropped by the engine, before the path is asked for again: a long frame
// step drops it on a slope. The wait doubles, up to the most, while an ask moves the player nowhere.
// See: docs/commentary/headless_testing.md#a-walk-dropped-on-a-slope
constexpr int kWalkStillTicks = 10;
constexpr int kWalkRetryTicks = 300;
// An actor's movement controller, the controller's interface of its path arbiter, and the arbiter's state (1.6.1170).
constexpr std::size_t kOffMovement = 0x150, kOffArbiter = 0xB8, kOffPathState = 0x48;
// The arbiter's request and path, the request's goal, and the path's points: array, count, size of one.
constexpr std::size_t kOffPathRequest = 0x50, kOffPath = 0x58, kOffPathGoal = 0x58, kOffPathPoints = 0x90,
                      kOffPathCount = 0xA0, kPathPointSize = 72;
constexpr std::int32_t kPathComplete = 3, kPathFollowing = 2;
// How near its goal a path ends, and how far past it a long step carries the walker.
constexpr float kAtGoal = 64.0f, kOverrunMost = 400.0f;
// The melee attack state in ActorState1: 0 none, 2 swing, 4 next attack.
// The engine's own package that takes an NPC out of the player's way: its type, where a package keeps that, where an
// actor keeps its process, and the call that names the package a process runs.
constexpr std::uint8_t kStepAsidePackage = 32;
constexpr std::size_t kOffPackageType = 0x24, kOffProcess = 0xF8;
constexpr std::uint64_t kRunningPackage = 39155;
// Game.FindClosestReferenceOfType; test-only, so no pre-AE address.
constexpr std::uint64_t kFindClosestReferenceOfType = 55458;
constexpr std::uint32_t kSwingShift = 28, kSwinging = 0xFu << kSwingShift;
constexpr std::int32_t kPathFailed = 0;
// Units the player moves in a tick that count as walking.
constexpr float kWalkMoved = 2.0f;
// A walk still within kWalkHeadway of where it was kWalkHeldTicks ago (a walker covers that in 3) is held; a follower
// in the way is stepped past, kWalkPasts times a walk at most.
// See: docs/commentary/headless_testing.md#a-follower-in-the-way
constexpr float kWalkHeadway = 1000.0f;
// The drops of its path without headway after which a walk steps on along that path, and how far.
constexpr int kWalkDrops = 6;
constexpr float kWalkStepOn = 150.0f;
constexpr int kWalkHeldTicks = 150;
constexpr int kWalkPasts = 10;
// Full speed: the player runs, as a player does.
constexpr float kWalkSpeed = 1.0f;
// `approach`, as MorrowindRuntime's: no move within talking reach; otherwise
// the player is put this far in front of the NPC. A move is given this many
// ticks to land before the next step judges the player's place.
constexpr float kTalkReach = 200.0f;
// A placement of the player this near, outdoors, is a SetPos and not a teleport.
constexpr float kNudgeReach = 1500.0f;
constexpr float kTalkStandOff = 80.0f;
// How far round the player `take <base>` looks for a dropped item.
constexpr float kPickUpReach = 500.0f;
constexpr int kMoveLandTicks = 30;

struct Calls {
    GetPlayerFn player = nullptr;
    RefFormFn parentCell = nullptr;
    RefBoolFn cellIsInterior = nullptr;
    RefBoolFn is3DLoaded = nullptr;
    ActivateFn activate = nullptr;
    AddItemFn addItem = nullptr;
    ClosestRefFn closestRef = nullptr;
    ItemCountFn itemCount = nullptr;
    void** equipManager = nullptr;
    EquipObjectFn equipObject = nullptr;
    ExtraListFn inventoryChanges = nullptr;
    void** menuManager = nullptr;
    void** taskQueue = nullptr;
    void (*queueTask)(void* queue, std::uint32_t opcode, void* ref, int axis, double value) = nullptr;
    void** topicManager = nullptr;
    FxCallbackFn topicClicked = nullptr;
    FxCallbackFn closeDialogue = nullptr;
    FxCallbackFn buttonPress = nullptr;
    AddSubtitleFn addSubtitle = nullptr;
    PathToFn pathTo = nullptr;
    AiDrivenFn aiDriven = nullptr;
    GlobalCallFn thirdPerson = nullptr;
    PlaceAtMeFn placeAtMe = nullptr;
    RefCallFn deleteRef = nullptr;
    MoveToFn moveTo = nullptr;
    RefCallFn startSneaking = nullptr;
    RefFormFn currentPackage = nullptr;
    RefIntFn combatState = nullptr;
    void* (*runningPackage)(void* process) = nullptr;
    char* boxQueue = nullptr;
    void (*toggleSleep)(bool sleeping) = nullptr;
};

Calls g_c;

// Ticks left for the player's last `approach` move to land, and the ground spot it aims at. The move has landed
// once the player stands there (at least kMinLandTicks after it was posted, no loading screen up); kMoveLandTicks
// caps the wait. A runtime tick is 1/30 s of REAL time, so a fixed 30-tick wait let 25 game seconds pass at test
// speed and a walking NPC had gone round a corner before the next step (Reman, run n58).
// See: docs/commentary/headless_testing.md#a-move-lands-at-its-spot
int g_moveLanding = 0;
float g_landAt[2] = {0.0f, 0.0f};
constexpr int kMinLandTicks = 2;
constexpr float kLandedDistance = 64.0f;

// Lines begun since the runner last read them; AddSubtitle may run off the
// main thread.
std::mutex g_spokenMutex;
std::vector<test::SpokenLine> g_spoken;

// A walk under way: where it aims, and the marker spawned for `x y z`.
struct Walk {
    void* target = nullptr;
    void* marker = nullptr;
    bool toPoint = false;
    float x = 0.0f, y = 0.0f, z = 0.0f;
    int settleTicks = 0;
    int ticks = 0;
    // Where the player was last tick, the ticks since it moved, and how many of those bring the next request.
    float last[3] = {};
    int still = 0;
    int wait = kWalkStillTicks;
    // Where the player last made headway, the ticks since, and the followers stepped past.
    float headway[2] = {};
    int held = 0;
    int past = 0;
    // The drops of the path since that headway, and the point a step further along the last path.
    int drops = 0;
    bool known = false;
    float ahead[3] = {};
};

Walk g_walk;
// Whether the walk under way is a `steer`, which the Morrowind part's controls make.
bool g_steering = false;

template <typename T>
T At(void* base, std::size_t offset) {
    return *reinterpret_cast<T*>(static_cast<char*>(base) + offset);
}

void* Player() { return g_c.player && g_api.vm ? g_c.player(g_api.vm, 0, nullptr) : nullptr; }

// The reference a step names: the harness hands over its runtime FormID in hex.
void* RefNamed(const std::string& id) {
    char* end = nullptr;
    const unsigned long formId = std::strtoul(id.c_str(), &end, 16);
    return !id.empty() && *end == '\0' && g_api.lookupForm ? g_api.lookupForm(formId) : nullptr;
}

std::string Lower(std::string text) {
    std::transform(text.begin(), text.end(), text.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return text;
}

bool MenuOpen(const std::string& name) { return MenuIsOpen(name.c_str()); }

// The open menu registered as `name`, or null.
void* MenuObject(const char* name) {
    void* manager = g_c.menuManager ? *g_c.menuManager : nullptr;
    FixedString fixed(name);
    if (!manager || !fixed.ptr) return nullptr;
    char* entries = At<char*>(manager, ids::kOffMenuTableEntries);
    const auto capacity = At<std::uint32_t>(manager, ids::kOffMenuTableCapacity);
    for (std::uint32_t i = 0; entries && i < capacity; ++i) {
        char* entry = entries + std::size_t{i} * ids::kMenuTableEntrySize;
        if (!At<void*>(entry, ids::kOffMenuEntryNext) || At<void*>(entry, 0) != fixed.ptr) continue;
        return At<void*>(entry, ids::kOffMenuEntryMenu);
    }
    return nullptr;
}

// Calls a movie callback on the open menu `name` as its movie does, with one number or none, at UI time --
// the runner ticks on a job thread that can run while that movie is drawn. False when the menu is not open;
// `then` follows the call in the same task.
// See: docs/commentary/morrowind_runtime.md#movies-are-touched-at-ui-time
bool CallMovie(FxCallbackFn callback, const char* name, const double* number, void (*then)() = nullptr) {
    if (!callback || !MenuObject(name)) return false;
    const bool numbered = number != nullptr;
    const double n = numbered ? *number : 0.0;
    return PostToUiTask([callback, name, numbered, n, then]() {
        void* menu = MenuObject(name);
        if (!menu) return;
        alignas(16) char value[ids::kGfxValueSize] = {};
        alignas(16) char args[0x40] = {};
        *reinterpret_cast<void**>(args + ids::kOffFxHandler) = menu;
        if (numbered) {
            *reinterpret_cast<std::uint32_t*>(value + ids::kOffGfxType) = ids::kGfxNumber;
            *reinterpret_cast<double*>(value + ids::kOffGfxNumber) = n;
            *reinterpret_cast<void**>(args + ids::kOffFxArgs) = value;
            *reinterpret_cast<std::uint32_t*>(args + ids::kOffFxArgCount) = 1;
        }
        callback(args);
        if (then) then();
    });
}

bool InWorld() {
    void* player = Player();
    return player && g_c.parentCell && g_c.parentCell(g_api.vm, 0, player);
}

bool Talking() {
    if (!MenuOpen(ids::kDialogueMenuName)) return false;
    RunMovieOnGameClock(MenuObject(ids::kDialogueMenuName));
    return true;
}

unsigned GameMs();

// A pausing menu other than the dialogue holds the game.
bool Held() {
    void* manager = g_c.menuManager ? *g_c.menuManager : nullptr;
    if (!manager) return false;
    std::uint32_t pausing = At<std::uint32_t>(manager, ids::kOffMenuNumPauseGame);
    void* dialogue = Talking() ? MenuObject(ids::kDialogueMenuName) : nullptr;
    if (dialogue && (At<std::uint32_t>(dialogue, ids::kOffMenuFlags) & ids::kMenuPausesGame)) {
        --pausing;
    }
    return pausing > 0;
}

// Whether the open conversation is with `id`; true when that cannot be told, so nothing is closed on a guess.
bool TalkingWith(const std::string& id) {
    void* manager = g_c.topicManager ? *g_c.topicManager : nullptr;
    void* npc = RefNamed(id);
    const std::uint32_t speaker = manager ? At<std::uint32_t>(manager, ids::kOffTopicSpeaker) : 0;
    if (!npc || !speaker) return true;
    return (speaker & ids::kHandleIndexMask) ==
           (At<std::uint32_t>(npc, ids::kOffRefHandleCount) >> ids::kHandleIndexShift);
}

// Whether the engine still holds a speaker for the player: a scene spoken at the player without a menu (Savlian's
// chapel speech) keeps one until its last line, and the engine opens no new conversation until then.
bool SomeoneSpeaking() {
    void* manager = g_c.topicManager ? *g_c.topicManager : nullptr;
    return manager && At<std::uint32_t>(manager, ids::kOffTopicSpeaker) != 0;
}

// Whether `actor` is sitting down, getting up or lying down: the engine swallows a player's activation then.
std::uint32_t SitState(void* actor) {
    return At<std::uint32_t>(actor, ids::kOffActorState1) >> ids::kSitStateShift & ids::kSitStateMask;
}

bool BetweenSeatAndFeet(void* actor) {
    const std::uint32_t state = SitState(actor);
    return state != 0 && state != 3 && state != 7;
}

int Approach(const std::string& id);
bool CanTalkFrom(void* npc, void* player, const std::string& id);
bool MoveLanding();
bool PlayerFaces(void* target);
void FacePlayerTo(void* target);

// How far off the player may look from an actor it clicks: a quarter turn either side keeps the actor in view.
constexpr float kFacingSlack = 90.0f;

// Activates `id` as the player does. Talking to an actor waits, as a player does, while someone is still speaking
// to the player (run 48a: a talk at the camp opened nothing during Savlian's chapel speech). An actor that has
// walked out of talking reach since `approach` (at test pace a wandering NPC crosses a room between two steps)
// is walked up to again first: false while it is out of reach, as the runner retries (a "walked off" answer posts
// no move, and the next try makes a fresh one: Martin hopping seats at the camp, 60a). A move is let land first:
// asked again the next tick, Approach took the unlanded front move for a missed one and put the player inside
// the ghost of Rielus, where no click opens anything (60a, mq09_first_blade). One the player has its back to is
// turned to first and clicked the next tick: the engine fades an actor behind the camera and a click on it opens
// nothing (se06_kaneh_plans: Kaneh behind the player on a fountain rim, 3 clicks; turned, it opened). The turn
// never shares the click's tick: turning the player as the conversation opens closes it. The re-approach comes
// before the 3D test: an actor
// that has gone through a door is unloaded, and the player must follow it (run 53a, Martin at Cloud Ruler). One
// sitting down or getting up is waited for, as the engine ignores the click then (run 57f: Martin seat-hopping
// at the camp). An actor whose conversation with the player is already open has nothing left to click: its own
// force greet came first (mq05_baurus_book, 11-24: Baurus greets in the checkpoint's load gap).
bool Activate(const std::string& id) {
    void* ref = RefNamed(id);
    void* player = Player();
    if (!ref || !player || !g_c.activate || !g_c.is3DLoaded) return false;
    const bool actor = At<std::uint8_t>(ref, kFormType) == kFormTypeActor;
    if (actor && Talking() && TalkingWith(id)) return true;
    if (actor && SomeoneSpeaking()) return false;
    if (actor && MoveLanding()) return false;
    if (actor && !CanTalkFrom(ref, player, id)) {
        Approach(id);
        return false;
    }
    if (actor && BetweenSeatAndFeet(ref)) return false;
    if (actor && !PlayerFaces(ref)) {
        FacePlayerTo(ref);
        return false;
    }
    if (!g_c.is3DLoaded(g_api.vm, 0, ref)) return false;
    g_c.activate(g_api.vm, 0, ref, player, false);
    return true;
}

// An item BASE names the nearest one lying within reach (a slain actor's dropped weapon): the player picks it up
// by activating it. A reference goes straight into the player's bags.
void Take(const std::string& id) {
    void* ref = RefNamed(id);
    void* player = Player();
    if (ref && player && At<std::uint8_t>(ref, kFormType) != kFormTypeReference) {
        float at[3] = {};
        RefPosition(player, at);
        void* lying = g_c.closestRef ? g_c.closestRef(g_api.vm, 0, nullptr, ref, at[0], at[1], at[2], kPickUpReach)
                                     : nullptr;
        Log("test: %s of %s", lying ? "picks up the nearest" : "no loose reference within reach", id.c_str());
        if (lying) g_c.activate(g_api.vm, 0, lying, player, false);
        return;
    }
    if (ref && player && g_c.addItem) g_c.addItem(g_api.vm, 0, player, ref, 1, false);
}

// The first ExtraDataList of `actor`'s stack of `item`, or null when the stack has none.
void* StackList(void* actor, void* item) {
    void* changes = g_c.inventoryChanges(static_cast<char*>(actor) + ids::kOffRefExtraList);
    for (auto* node = changes ? At<void**>(changes, 0) : nullptr; node; node = static_cast<void**>(node[1])) {
        if (!node[0] || At<void*>(node[0], ids::kOffEntryObject) != item) continue;
        auto* lists = At<void**>(node[0], ids::kOffEntryExtraLists);
        return lists ? lists[0] : nullptr;
    }
    return nullptr;
}

// The player equips `id` (an item base) from their own inventory as a click in the Inventory Menu does: with the
// stack's ExtraDataList, so the item's own script hears OnEquipped, and not queued (0x6ca7de passes 0): a queued
// equip of a MISC is lost. An item the player does not own is in no menu: equipping it would only empty the hand.
void Equip(const std::string& id) {
    void* item = RefNamed(id);
    void* player = Player();
    void* manager = g_c.equipManager ? *g_c.equipManager : nullptr;
    if (!item || !player || !manager || !g_c.equipObject || !g_c.inventoryChanges) {
        Log("test: equip %s NOT sent", id.c_str());
        return;
    }
    if (g_c.itemCount && g_c.itemCount(g_api.vm, 0, player, item) <= 0) {
        Log("test: equip %s NOT sent: the player has none", id.c_str());
        return;
    }
    if (UseItem(item)) {
        Log("test: %s used from the inventory", id.c_str());
        return;
    }
    void* list = StackList(player, item);
    Log("test: equip %s (stack list %s)", id.c_str(), list ? "found" : "none");
    g_c.equipObject(manager, player, item, list, 1, nullptr, false, false, true, false);
}

void PressButton(int button) {
    const double index = button;
    CallMovie(g_c.buttonPress, ids::kMessageBoxMenuName, &index);
}

// A notice holding the game: the open message box, when it has a single button, gets that button clicked, as
// a player clicks a notice's OK (Blade1Script's practice reward comes whenever the player has stood 60 s near
// the practicing Blades). A box offering a choice is left for the case to answer.
bool DismissNotice() {
    if (MenuOpen(ids::kTutorialMenuName)) {
        Log("test: Skyrim's help popup holds the game -- it is closed with Exit");
        CloseMenuNamed(ids::kTutorialMenuName);
        return true;
    }
    const std::uint32_t queued = g_c.boxQueue ? At<std::uint32_t>(g_c.boxQueue, ids::kOffQueueCount) : 0;
    if (!queued || !MenuOpen(ids::kMessageBoxMenuName)) return false;
    char* box = At<char**>(g_c.boxQueue, 0)[queued - 1];
    if (!box || At<std::uint32_t>(box, ids::kOffBoxButtonCount) != 1) return false;
    const char* body = At<const char*>(box, ids::kOffBoxBody);
    Log("test: a one-button box holds the game -- its button is clicked: %.80s", body ? body : "");
    PressButton(0);
    return true;
}

void CloseMenu(const std::string& name) { CloseMenuNamed(name.c_str()); }

// The listed topics' text, in the order a click's index counts them.
std::vector<std::string> Topics() {
    std::vector<std::string> out;
    void* manager = g_c.topicManager ? *g_c.topicManager : nullptr;
    if (!manager) return out;
    for (void** node = FirstListedTopic(manager); node; node = static_cast<void**>(node[1])) {
        const char* text = node[0] ? At<const char*>(node[0], 0) : nullptr;
        const auto length = node[0] ? At<std::uint16_t>(node[0], 8) : 0;
        out.push_back(!text ? std::string() : length == 0xffff ? std::string(text)
                                                               : std::string(text, length));
    }
    return out;
}

bool ClickTopic(int index) {
    const std::vector<std::string> listed = Topics();
    if (index < 0 || index >= static_cast<int>(listed.size())) return false;
    const double number = index;
    return CallMovie(g_c.topicClicked, ids::kDialogueMenuName, &number);
}

// The listed topic whose text is `topic` (any case), else the one topic containing it.
bool AskIn(const std::string& topic) {
    const std::vector<std::string> listed = Topics();
    const std::string want = Lower(topic);
    int contains = -1, containing = 0;
    for (std::size_t i = 0; i < listed.size(); ++i) {
        const std::string text = Lower(listed[i]);
        if (text == want) return ClickTopic(static_cast<int>(i));
        if (text.find(want) != std::string::npos) {
            contains = static_cast<int>(i);
            ++containing;
        }
    }
    return containing == 1 && ClickTopic(contains);
}

// The list a click was made in, the topic clicked, and the ticks since: Skyrim keeps showing it while the answer plays.
void** g_clickedList = nullptr;
std::vector<std::string> g_clickedTexts;
std::string g_clickedTopic;
int g_staleTicks = 0;

// Ticks an ask waits for the list it last clicked in to be replaced before clicking anyway: the topic just clicked
// again, and any other.
constexpr int kRebuildTicks = 300;
constexpr int kOtherTopicTicks = 20;

// Whether the listed topics are still the ones the last click was made in (the answer still playing).
bool ListNotRebuilt(void** head, int most) {
    if (!g_clickedList || head != g_clickedList || Topics() != g_clickedTexts) {
        if (g_clickedList) Log("test: the topic list was rebuilt %d ticks after the click", g_staleTicks);
        g_clickedList = nullptr;
        return false;
    }
    if (++g_staleTicks < most) return true;
    Log("test: the topic list was not rebuilt within %d ticks -- asking in it", most);
    g_clickedList = nullptr;
    return false;
}

// The listed topic whose text is `topic` (any case), else the one topic containing it. An ask waits out the list the
// last click was made in, as a player waits for the answer: the old list still shows it (the psych test's repeated
// "No opinion."), or shows its text on another topic (Redguard's Joto, whose words change places every round).
bool Ask(const std::string& topic) {
    void* manager = g_c.topicManager ? *g_c.topicManager : nullptr;
    void** head = manager ? FirstListedTopic(manager) : nullptr;
    if (ListNotRebuilt(head, Lower(topic) == g_clickedTopic ? kRebuildTicks : kOtherTopicTicks)) return false;
    g_clickedList = nullptr;
    std::vector<std::string> listed = Topics();
    const bool clicked = AskIn(topic);
    if (clicked) g_clickedList = head, g_clickedTexts = std::move(listed), g_clickedTopic = Lower(topic), g_staleTicks = 0;
    return clicked;
}

bool Choose(int index) { return ClickTopic(index - 1); }

// Leaves the conversation as the Tab key does: the menu's own CloseMenu callback marks the exit as the player's,
// and the hide message takes the menu down even while a choice list is showing (the callback alone waits for a
// line to end). While the choice hold keeps the player in, Tab goes to the movie's cancel method as a player's
// does, and the answer is false: Goodbye is locked by a pending choice.
bool Bye() {
    if (ExitHeld()) {
        PostToUiTask([]() {
            ForEachOpenMovie([](void* view) {
                if (MovieDefined(view, ids::kDialogueCancelPath)) InvokeMovie(view, ids::kDialogueCancelPath);
            });
        });
        return false;
    }
    return CallMovie(g_c.closeDialogue, ids::kDialogueMenuName, nullptr,
                     []() { CloseMenuNamed(ids::kDialogueMenuName); });
}

std::string HexId(void* form) {
    char hex[16];
    std::snprintf(hex, sizeof(hex), "%08X", At<std::uint32_t>(form, kFormID));
    return hex;
}

// The game clock in milliseconds, which the Morrowind part keeps for every converted game; 0 without it.
unsigned GameMs() {
    const auto clock = PeerCalls().gameMs;
    return clock ? clock() : 0;
}

// Every AddSubtitle call: the line is noted for the runner, then shown as the
// engine meant.
void AddSubtitleHook(void* manager, void* speaker, const char* text, bool force) {
    if (speaker && text && *text) {
        const std::lock_guard<std::mutex> lock(g_spokenMutex);
        g_spoken.push_back({HexId(speaker), text, GetTickCount64(), GameMs()});
    }
    g_c.addSubtitle(manager, speaker, text, force);
}

// The line set up on each speaker, and whether its subtitle came.
struct OnLips {
    std::string text;
    bool shown = false;
};
std::map<std::string, OnLips> g_onLips;

// Adds each line that began and was over since the last look, without a subtitle; `now` holds the lines on lips.
void AddPassedLines(const std::map<std::string, OnLips>& now, std::vector<test::SpokenLine>* lines) {
    for (const BegunLine& begun : TakeBegunLines()) {
        char speaker[16];
        std::snprintf(speaker, sizeof(speaker), "%08X", begun.speaker);
        const auto on = [&](const std::map<std::string, OnLips>& lips) {
            const auto found = lips.find(speaker);
            return found != lips.end() && found->second.text == begun.text;
        };
        const auto same = [&](const test::SpokenLine& said) { return said.speaker == speaker && said.text == begun.text; };
        if (on(now) || on(g_onLips) || std::any_of(lines->begin(), lines->end(), same)) continue;
        Log("test: %s's line began and was over between two looks: %s", speaker, begun.text.c_str());
        lines->push_back({speaker, begun.text, GetTickCount64(), GameMs()});
    }
}

// Adds each line that was over before its voice file was read, which the engine then shows no subtitle for,
// ahead of the lines begun since: it was on its speaker's lips at the last look.
// See: docs/commentary/headless_testing.md#a-line-over-before-its-voice-is-read
void AddLostLines(std::vector<test::SpokenLine>* lines) {
    std::map<std::string, OnLips> now;
    EachLineOnLips([&](void* actor, const std::string& text) { now[HexId(actor)] = {text, false}; });
    AddPassedLines(now, lines);
    std::vector<test::SpokenLine> lost;
    for (auto& [speaker, line] : g_onLips) {
        const auto same = [&](const test::SpokenLine& said) { return said.speaker == speaker && said.text == line.text; };
        line.shown = line.shown || std::any_of(lines->begin(), lines->end(), same);
        const auto still = now.find(speaker);
        if (still != now.end() && still->second.text == line.text) {
            still->second.shown = line.shown;
        } else if (!line.shown) {
            Log("test: %s's line was over before its voice was read: %s", speaker.c_str(), line.text.c_str());
            lost.push_back({speaker, line.text, GetTickCount64(), GameMs()});
        }
    }
    lines->insert(lines->begin(), lost.begin(), lost.end());
    for (auto& [speaker, line] : now) {
        const auto same = [&, id = speaker](const test::SpokenLine& said) { return said.speaker == id && said.text == line.text; };
        line.shown = line.shown || std::any_of(lines->begin(), lines->end(), same);
    }
    g_onLips.swap(now);
}

std::vector<test::SpokenLine> Spoken() {
    std::vector<test::SpokenLine> lines;
    {
        const std::lock_guard<std::mutex> lock(g_spokenMutex);
        lines.swap(g_spoken);
    }
    AddLostLines(&lines);
    return lines;
}

float Apart(void* a, void* b) {
    const float dx = RefPositionAxis(g_api.vm, a, 0) - RefPositionAxis(g_api.vm, b, 0);
    const float dy = RefPositionAxis(g_api.vm, a, 1) - RefPositionAxis(g_api.vm, b, 1);
    return std::sqrt(dx * dx + dy * dy);
}

// The heading, in degrees, from the player to `target`.
float BearingFromPlayer(void* target) {
    void* player = Player();
    const float dx = RefPositionAxis(g_api.vm, target, 0) - RefPositionAxis(g_api.vm, player, 0);
    const float dy = RefPositionAxis(g_api.vm, target, 1) - RefPositionAxis(g_api.vm, player, 1);
    return std::atan2(dx, dy) * kDegreesPerRadian;
}

// Turns the player to look at `target`. A player left facing away has the
// third-person camera sitting on whoever stands behind them; the engine fades
// an actor that close to the camera out, and opens no dialogue with one.
void FacePlayerTo(void* target) {
    SetRefAngle(g_api.vm, Player(), 0.0f, 0.0f, BearingFromPlayer(target));
}

// Degrees between where the player looks and `target`.
float DegreesOffView(void* target) {
    return std::fabs(std::remainder(BearingFromPlayer(target) - RefAngleDegrees(Player(), 2), 360.0f));
}

// Whether the player looks within kFacingSlack degrees of `target`.
bool PlayerFaces(void* target) { return DegreesOffView(target) <= kFacingSlack; }

// How near an actor comes before its force greet speaks (the converted ForceGreet's distance).
constexpr float kGreetReach = 350.0f;
// How far off the player's heading, and above or below their line of sight, an actor is still surely on screen.
constexpr float kInView = 30.0f, kInViewUpDown = 15.0f;

// The pitch, positive down, at which the player looks straight at `target`.
float PitchFromPlayer(void* target) {
    const float down = RefPositionAxis(g_api.vm, Player(), 2) - RefPositionAxis(g_api.vm, target, 2);
    const float dx = RefPositionAxis(g_api.vm, target, 0) - RefPositionAxis(g_api.vm, Player(), 0);
    const float dy = RefPositionAxis(g_api.vm, target, 1) - RefPositionAxis(g_api.vm, Player(), 1);
    return std::atan2(down, std::hypot(dx, dy)) * kDegreesPerRadian;
}

// Whether `target` is surely on the player's screen, walls aside.
bool InView(void* target) {
    const float off = std::remainder(PitchFromPlayer(target) - RefAngleDegrees(Player(), 0), 360.0f);
    return DegreesOffView(target) <= kInView && std::fabs(off) <= kInViewUpDown;
}
// The loaded 3D of a reference, a node's AsFadeNode slot, and a BSFadeNode's current fade (AE; the runner never
// runs on another build).
constexpr std::size_t kOffRefLoaded = 0x68;
constexpr std::size_t kOffLoadedNode = 0x68;
constexpr std::size_t kSlotAsFadeNode = 5;
constexpr std::size_t kOffCurrentFade = 0x130;

// Whether the engine has drawn `actor` fully in: the fade only grows while the actor is on screen.
bool FadedIn(void* actor) {
    void* loaded = At<void*>(actor, kOffRefLoaded);
    void* node = loaded ? At<void*>(loaded, kOffLoadedNode) : nullptr;
    if (!node) return true;
    void* fadeNode = At<void* (**)(void*)>(node, 0)[kSlotAsFadeNode](node);
    return !fadeNode || At<float>(fadeNode, kOffCurrentFade) >= 1.0f;
}

// Logs what the NPC a step watches (`follow`, `approach`, `hear`) does, each time its package or combat state changes or it
// has gone another 64 units: where it is and how far from the player.
void NoteDoing(const std::string& id, void* actor) {
    static std::string last;
    static float at[2];
    if (!actor || At<std::uint8_t>(actor, kFormType) != kFormTypeActor || actor == Player()) return;
    if (!g_c.currentPackage || !g_c.combatState) return;
    void* pack = g_c.currentPackage(g_api.vm, 0, actor);
    char doing[96];
    std::snprintf(doing, sizeof doing, "%s runs PACK %08X, combat state %d", id.c_str(), pack ? At<std::uint32_t>(pack, kFormID) : 0,
                  g_c.combatState(g_api.vm, 0, actor));
    const auto place = [](void* ref) {  // the position follows the last angle
        return reinterpret_cast<const float*>(static_cast<std::uint8_t*>(ref) + ids::kOffRefRotZ + sizeof(float));
    };
    const float x = place(actor)[0], y = place(actor)[1];
    const float* player = place(Player());
    if (last == doing && std::hypot(x - at[0], y - at[1]) < 64.0f) return;
    last = doing;
    at[0] = x;
    at[1] = y;
    Log("test: %s, at (%.0f, %.0f), %.0f from the player", doing, x, y,
        std::hypot(x - player[0], y - player[1]));
}

// `hear`: a player waiting for someone looks round when they come up. The engine holds a force greet back until
// its speaker has faded in, so one that arrives behind the camera stands there silent for good. One turn, never
// one a tick: a turn landing as the greeting opens closes it with no line.
// See: docs/commentary/headless_testing.md#hear-looks-round
void LookRound(const std::string& speaker) {
    void* actor = RefNamed(speaker);
    NoteDoing(speaker, actor);
    void* player = Player();
    if (!actor || !player || Talking() || MoveLanding() || !g_c.is3DLoaded || !g_c.is3DLoaded(g_api.vm, 0, actor)) {
        return;
    }
    if (Apart(player, actor) > kGreetReach || InView(actor) || FadedIn(actor)) return;
    Log("test: the player looks round at %s, which came up unseen", speaker.c_str());
    SetRefAngle(g_api.vm, player, PitchFromPlayer(actor), 0.0f, BearingFromPlayer(actor));
}

// `approach`: puts the player in front of `id`, wherever it stands, unless
// already within talking reach in the same cell -- as a player walks up to
// whoever they talk to -- and has them look at it. 1 when a move was posted,
// 0 when none is needed, -1 while `id` does not resolve. A second move to the same
// NPC goes onto it: its front spot can be outside its cage or over a drop (Menien, runs 59b, 59 replays).
// Whether the player stands within talking reach of `npc` in the same place. Two exterior cells count as
// one place: an NPC beside a cell border is never in the player's cell from 80 away, and the move repeated
// forever.
bool InTalkReach(void* npc, void* player) {
    if (!g_c.parentCell) return true;
    void* npcCell = g_c.parentCell(g_api.vm, 0, npc);
    void* playerCell = g_c.parentCell(g_api.vm, 0, player);
    const bool outdoors = npcCell && playerCell && g_c.cellIsInterior &&
                          !g_c.cellIsInterior(g_api.vm, 0, npcCell) && !g_c.cellIsInterior(g_api.vm, 0, playerCell);
    return (npcCell == playerCell || outdoors) && Apart(player, npc) <= kTalkReach;
}

// The NPC the last front move went to, and where it stood then: a second move to a standing NPC that stayed put
// means the front spot does not hold the player (outside a cage, over a drop: Menien, 59b), so that move goes
// onto the NPC. A walking NPC gets a front move again (Savlian leaving for the chapel, 60a). One that sat down or
// changed seats since, while the player stands where it was, got its walk-up: the step ends there and `talk`'s
// activation catches it up (Jauffre changing seats every second at test pace missed 10 moves, 60a).
// A move that brought the player into reach is forgotten, or the next talk to an NPC that stayed put would go
// straight onto it (Tate, n74: the player inside him, three clicks swallowed).
std::string g_frontTried;
float g_frontAt[2] = {0.0f, 0.0f};
constexpr float kStayedPut = 64.0f;
// Closer than this the player stands inside the NPC (a case's moveto onto it) and no click opens a
// conversation (60b: Jauffre 0.00 away, three clicks); the player steps out to the front spot, unless the
// last move put it there on purpose (`g_onto`).
constexpr float kInsideIt = 40.0f;
std::string g_onto;

// Whether the player can talk to `npc` (`id`) from where it stands: in reach and not inside it. Only a person can be
// stood inside: the engine seats a player moved to a chair in it, 0 away (tg04_hlidara_alessia).
bool CanTalkFrom(void* npc, void* player, const std::string& id) {
    const bool person = At<std::uint8_t>(npc, kFormType) == kFormTypeActor;
    return InTalkReach(npc, player) && (!person || Apart(player, npc) >= kInsideIt || g_onto == id);
}

// How far `npc`, last found at g_frontAt, has moved to `at`.
float MovedSinceFront(const float at[2]) {
    return std::hypot(at[0] - g_frontAt[0], at[1] - g_frontAt[1]);
}

int Approach(const std::string& id) {
    void* npc = RefNamed(id);
    void* player = Player();
    if (!npc || !player || !g_c.moveTo || !g_c.parentCell) return -1;
    NoteDoing(id, npc);
    if (CanTalkFrom(npc, player, id)) {
        g_frontTried.clear();
        FacePlayerTo(npc);
        return 0;
    }
    const float at[2] = {RefPositionAxis(g_api.vm, npc, 0), RefPositionAxis(g_api.vm, npc, 1)};
    const bool stayed = MovedSinceFront(at) < kStayedPut;
    const bool seated = SitState(npc) != 0;
    const float mine[2] = {RefPositionAxis(g_api.vm, player, 0), RefPositionAxis(g_api.vm, player, 1)};
    if (g_frontTried == id && !stayed && seated &&
        std::hypot(mine[0] - g_frontAt[0], mine[1] - g_frontAt[1]) <= kTalkReach) {
        g_frontTried.clear();
        Log("test: %s walked off from where the player came up to it", id.c_str());
        return 0;
    }
    const bool onto = g_frontTried == id && !seated && stayed;
    g_frontTried = onto ? std::string() : id;
    g_onto = onto ? id : std::string();
    g_frontAt[0] = at[0];
    g_frontAt[1] = at[1];
    const float heading = RefAngleDegrees(npc, 2) / kDegreesPerRadian;
    const float standOff = onto ? 0.0f : kTalkStandOff;
    g_c.moveTo(g_api.vm, 0, player, npc, std::sin(heading) * standOff, std::cos(heading) * standOff, 0.0f, false);
    g_moveLanding = kMoveLandTicks;
    g_landAt[0] = at[0] + std::sin(heading) * standOff;
    g_landAt[1] = at[1] + std::cos(heading) * standOff;
    Log("test: the player walks up to %s", id.c_str());
    return 1;
}

// Whether the player's last `approach` move may still be landing: a move into another worldspace lands only once
// its loading screen is gone, and the landing ticks count from then (run 58f: 10 moves posted during one load).
bool MoveLanding() {
    if (g_moveLanding > 0 && MenuOpen(ids::kLoadingMenuName)) return true;
    if (g_moveLanding <= 0) return false;
    void* player = Player();
    const bool posted = kMoveLandTicks - g_moveLanding < kMinLandTicks;
    if (!posted && player && std::hypot(RefPositionAxis(g_api.vm, player, 0) - g_landAt[0],
                                        RefPositionAxis(g_api.vm, player, 1) - g_landAt[1]) <= kLandedDistance) {
        g_moveLanding = 0;
        return false;
    }
    return g_moveLanding-- > 0;
}

void SetPlayerDriven(bool on) {
    if (g_c.aiDriven) g_c.aiDriven(g_api.vm, 0, nullptr, on);
}

// `where` is a reference's runtime FormID in hex, or `x y z` in the player's cell. A reference already within
// arrival distance is reached without driving the player: a force-greet that comes due while the player is
// AI-driven is dropped for good (the Emperor's amulet greeting, 60a replays: walk from 72 away).
void WalkTo(const std::string& where) {
    g_walk = Walk{};
    g_walk.toPoint = sscanf_s(where.c_str(), "%f %f %f", &g_walk.x, &g_walk.y, &g_walk.z) == 3;
    g_walk.target = g_walk.toPoint ? nullptr : RefNamed(where);
    void* player = Player();
    if (g_walk.target && player && Apart(player, g_walk.target) <= kArrivedDistance) return;
    g_walk.settleTicks = kWalkSettleTicks;
    if (g_c.thirdPerson) g_c.thirdPerson(g_api.vm, 0, nullptr);
    SetPlayerDriven(true);
}

// The point a walk to `x y z` aims at: an XMarker set down there.
void* PointMarker(void* player) {
    void* base = FormFromFile(ids::kXMarker, ids::kSkyrimMaster);
    void* marker = base && g_c.placeAtMe ? g_c.placeAtMe(g_api.vm, 0, player, base, 1, true, false)
                                         : nullptr;
    if (marker) SetRefPosition(g_api.vm, marker, g_walk.x, g_walk.y, g_walk.z);
    return marker;
}

// Asks the engine for the path.
void RequestPath(void* player) {
    if (!g_walk.target && g_walk.toPoint) g_walk.target = g_walk.marker = PointMarker(player);
    const std::int32_t request = g_walk.target && g_c.pathTo
                                     ? g_c.pathTo(player, g_walk.target, kWalkSpeed)
                                     : -1;
    Log("test: the player walks from (%g, %g)%s", RefPositionAxis(g_api.vm, player, 0),
        RefPositionAxis(g_api.vm, player, 1), request < 0 ? " -- NO path" : "");
}

void WalkStop() {
    if (g_steering) {
        g_steering = false;
        PeerCalls().steerStop();
        return;
    }
    SetPlayerDriven(false);
    if (g_walk.marker && g_c.deleteRef) g_c.deleteRef(g_api.vm, 0, g_walk.marker);
    g_walk = Walk{};
}

// The path arbiter of `actor`, or null while it is not loaded.
char* PathArbiter(void* actor) {
    void* movement = At<void*>(actor, kOffMovement);
    void* arbiter = movement ? At<void*>(movement, kOffArbiter) : nullptr;
    if (!arbiter) return nullptr;
    // The run-time type locator in front of the interface's vtable holds the interface's offset in its object.
    void* locator = At<void**>(arbiter, 0)[-1];
    return static_cast<char*>(arbiter) - At<std::int32_t>(locator, 4);
}

// Whether the engine has given the player's path up. A player held by an obstacle still has a path, and stays held.
bool PathDropped(void* player) {
    char* arbiter = PathArbiter(player);
    return arbiter && At<std::int32_t>(arbiter, kOffPathState) == kPathFailed;
}

// Whether `actor` finished a path that led to its goal and stands past it; `goal` gets the goal. A step of 90 ms
// carries a runner 200 units on, and a finished Travel never starts again.
bool Overran(void* actor, float goal[3]) {
    char* arbiter = PathArbiter(actor);
    if (!arbiter || At<std::int32_t>(arbiter, kOffPathState) != kPathComplete) return false;
    void* request = At<void*>(arbiter, kOffPathRequest);
    void* path = At<void*>(arbiter, kOffPath);
    const auto count = path ? At<std::uint32_t>(path, kOffPathCount) : 0u;
    if (!request || count == 0) return false;
    const char* last = At<const char*>(path, kOffPathPoints) + (count - 1) * kPathPointSize;
    std::memcpy(goal, static_cast<char*>(request) + kOffPathGoal, 3 * sizeof(float));
    const auto* end = reinterpret_cast<const float*>(last);
    if (std::hypot(end[0] - goal[0], end[1] - goal[1]) > kAtGoal) return false;
    const float past = std::hypot(RefPositionAxis(g_api.vm, actor, 0) - goal[0], RefPositionAxis(g_api.vm, actor, 1) - goal[1]);
    return past > kAtGoal && past < kOverrunMost;
}

bool Nudge(float x, float y, float z, float zRot);
void PlaceHere(const std::string& ref, float x, float y, float z, float zRot);

// Notes the point kWalkStepOn further along the path the walking player follows.
void NoteWalkPath() {
    void* player = g_walk.target ? Player() : nullptr;
    char* arbiter = player ? PathArbiter(player) : nullptr;
    void* path = arbiter && At<std::int32_t>(arbiter, kOffPathState) == kPathFollowing ? At<void*>(arbiter, kOffPath) : nullptr;
    const auto count = path ? At<std::uint32_t>(path, kOffPathCount) : 0u;
    float from[3];
    for (int axis = 0; axis < 3 && player; ++axis) from[axis] = RefPositionAxis(g_api.vm, player, axis);
    float left = kWalkStepOn;
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto* point = reinterpret_cast<const float*>(At<const char*>(path, kOffPathPoints) + i * kPathPointSize);
        const float apart = std::hypot(point[0] - from[0], point[1] - from[1]);
        const float share = apart > left ? left / apart : 1.0f;
        for (int axis = 0; axis < 3; ++axis) from[axis] += share * (point[axis] - from[axis]);
        if (apart > left) break;
        left -= apart;
    }
    if (!count) return;
    g_walk.known = true;
    std::copy(from, from + 3, g_walk.ahead);
}

// Moves a player whose path is dropped again and again without headway on along that path.
// See: docs/commentary/headless_testing.md#a-walk-dropped-on-a-slope
void StepOnAlongPath(void* player) {
    if (++g_walk.drops < kWalkDrops || !g_walk.known) return;
    constexpr float kAboveMesh = 16.0f;
    const float* to = g_walk.ahead;
    const float heading = std::atan2(to[0] - RefPositionAxis(g_api.vm, player, 0), to[1] - RefPositionAxis(g_api.vm, player, 1)) *
                          kDegreesPerRadian;
    Log("test: the engine dropped the walk %d times -- the player goes on to (%g, %g, %g)", g_walk.drops, to[0], to[1], to[2]);
    if (!Nudge(to[0], to[1], to[2] + kAboveMesh, heading)) PlaceHere("player", to[0], to[1], to[2] + kAboveMesh, heading);
    g_walk.known = false;
    g_walk.settleTicks = kWalkStillTicks;
}

// Asks for the path again once the player has stood still, its path dropped, for the walk's wait.
void RetryPath(void* player) {
    float at[3];
    float moved = 0.0f;
    for (int axis = 0; axis < 3; ++axis) {
        at[axis] = RefPositionAxis(g_api.vm, player, axis);
        moved = (std::max)(moved, std::fabs(at[axis] - g_walk.last[axis]));
        g_walk.last[axis] = at[axis];
    }
    if (moved > kWalkMoved) {
        g_walk.still = 0;
        g_walk.wait = kWalkStillTicks;
    } else if (!PathDropped(player)) {
        g_walk.still = 0;
    } else if (++g_walk.still >= g_walk.wait) {
        g_walk.still = 0;
        g_walk.wait = (std::min)(2 * g_walk.wait, kWalkRetryTicks);
        StepOnAlongPath(player);
        if (g_walk.settleTicks <= 0) RequestPath(player);
    }
}

// Whether a held walk was carried past the follower in its way; its path is then asked for anew.
bool PastFollower(void* player) {
    const float x = RefPositionAxis(g_api.vm, player, 0), y = RefPositionAxis(g_api.vm, player, 1);
    if (std::hypot(x - g_walk.headway[0], y - g_walk.headway[1]) > kWalkHeadway) {
        g_walk.headway[0] = x;
        g_walk.headway[1] = y;
        g_walk.held = 0;
        g_walk.drops = 0;
        return false;
    }
    const auto past = PeerCalls().pastFollower;
    if (++g_walk.held < kWalkHeldTicks || g_walk.past >= kWalkPasts || !past || !past()) return false;
    ++g_walk.past;
    g_walk.held = 0;
    g_walk.settleTicks = kWalkSettleTicks;
    return true;
}

// Whether the walk has arrived, which ends it.
bool WalkDone() {
    if (g_steering) {
        g_steering = !PeerCalls().steerDone();
        return !g_steering;
    }
    void* player = Player();
    if (!player) return false;
    if (g_walk.settleTicks > 0) {
        if (--g_walk.settleTicks == 0) RequestPath(player);
        return false;
    }
    if (g_walk.target && Apart(player, g_walk.target) <= kArrivedDistance) {
        WalkStop();
        return true;
    }
    if (PastFollower(player)) return false;
    if (++g_walk.ticks % kWalkRetryTicks == 0) RequestPath(player);
    else RetryPath(player);
    return false;
}

// `pick <name>`: a menu of another part's own -- the Morrowind part's class and birthsign menus
// (TES4_Chargen.Ask), the Fallout part's terminal screen -- is picked by that part; the first that takes it wins.
bool Pick(const std::string& name) {
    for (const auto pick : {PeerCalls().pickMenu, PeerCalls().pickTerminal}) {
        if (pick && pick(name.c_str())) return true;
    }
    return false;
}

// `steer x y z [walk]`: the player goes there at the controls, up stairs the engine's pathing knows no way on.
void Steer(float x, float y, float z, bool walking) {
    g_steering = PeerCalls().steer && PeerCalls().steerDone && PeerCalls().steerStop;
    if (g_steering) PeerCalls().steer(x, y, z, walking);
}

bool WalkStuck() { return g_steering && PeerCalls().steerStuck && PeerCalls().steerStuck(); }

// `pace <speed>`: the Morrowind part's frame governor steers every converted game, so the speed is set there.
void Pace(float speed) {
    const auto pace = PeerCalls().setPace;
    if (!pace || !pace(speed)) Log("test: no pace -- the Morrowind part's governor is off");
}

// `defend`: the Morrowind part walks the actors for every converted game and has the player kill its attackers.
// `ally` is the runtime FormID in hex of an actor the player fights beside, or empty.
void KillAttackersOf(const std::string& ally) {
    const auto kill = PeerCalls().killPlayerAttackers;
    const auto id = static_cast<std::uint32_t>(std::strtoul(ally.c_str(), nullptr, 16));
    if (!kill || !kill(id)) Log("test: no defend -- the Morrowind part is off");
}

void KillPlayerAttackers() { KillAttackersOf(""); }

// `strike`: the player's attack on `npc` with the weapon in hand.
bool Strike(const std::string& npc) {
    const auto strike = PeerCalls().strike;
    return strike && strike(npc.c_str());
}

// `punch`: the Morrowind part's bare-fisted attack on `npc` (a runtime FormID in hex), the same for every game.
bool Punch(const std::string& npc) {
    const auto punch = PeerCalls().punch;
    if (punch && punch(npc.c_str())) return true;
    Log("test: no punch -- the Morrowind part is off or %s is not an actor", npc.c_str());
    return false;
}

// `sneak`: the player crouches through Skyrim's own Actor.StartSneaking, as a player who eavesdrops does.
void Sneak() {
    void* player = Player();
    if (player && g_c.startSneaking) g_c.startSneaking(g_api.vm, 0, player);
    else Log("test: no sneak -- Actor.StartSneaking did not resolve");
}

// `press`'s controls: controlmap user event, its keyboard scan code or mouse button, and the device (1 the mouse).
struct Control {
    const char* event;
    std::uint32_t key;
    std::uint32_t device = 0;
};
constexpr std::uint32_t kJumpKey = 0x39;
constexpr Control kControls[] = {{"Forward", 0x11}, {"Back", 0x1F}, {"Strafe Left", 0x1E},
                                 {"Strafe Right", 0x20}, {"Jump", kJumpKey}, {"Ready Weapon", 0x13},
                                 {"Right Attack/Block", 0, 1}, {"Quick Inventory", 0x17},
                                 {"Sprint", 0x38}, {"Item Zoom", 0x2E}};

// A ButtonEvent as the engine lays one out (ids::kInputEventSource).
struct ButtonEvent {
    std::uintptr_t vtable;
    std::uint32_t device;
    std::uint32_t type;
    void* next;
    void* userEvent;
    std::uint32_t idCode;
    std::uint32_t pad;
    float value;
    float held;
};
// When each control held by the running `press` went down.
std::map<std::string, ULONGLONG> g_pressedAt;

// One control's event, down or let go, held `held` seconds, handed to every sink of the input event source.
bool SendControl(const std::string& control, bool down, float held) {
    static const std::uintptr_t vtable = VtableNamed(".?AVButtonEvent@@");
    static const auto* source = reinterpret_cast<void* const*>(Resolve("input event source", ids::kInputEventSource,
                                                                 nullptr));
    const auto* known = std::find_if(std::begin(kControls), std::end(kControls),
                                     [&](const Control& c) { return Lower(c.event) == Lower(control); });
    if (known == std::end(kControls) || !vtable || !source || !*source) {
        Log("test: no press of '%s' (control %s, ButtonEvent vtable %s, input source %s)", control.c_str(),
            known == std::end(kControls) ? "unknown" : "known", vtable ? "found" : "NOT found",
            source && *source ? "found" : "NOT found");
        return false;
    }
    // Each control's event and name live for the run, as the engine's own do: a sink may keep the event to read
    // later (a jump sent from the stack never jumped, rg-56; Forward, read at once, moved).
    static ButtonEvent events[std::size(kControls)];
    static ButtonEvent* cells[std::size(kControls)];
    static FixedString* names[std::size(kControls)];
    const std::size_t k = known - std::begin(kControls);
    if (!names[k]) names[k] = new FixedString(known->event);
    events[k] = ButtonEvent{vtable, known->device, 0, nullptr, names[k]->ptr, known->key, 0, down ? 1.0f : 0.0f, held};
    cells[k] = &events[k];
    if (down && held == 0.0f && known->key == kJumpKey) JumpHighAsInPlay();
    void* const from = *source;
    void** sinks = At<void**>(from, 0);
    const std::uint32_t count = At<std::uint32_t>(from, ids::kOffSinkCount);
    using ProcessFn = std::int32_t (*)(void* sink, ButtonEvent* const* event, void* source);
    for (std::uint32_t i = 0; sinks && i < count; ++i) {
        if (sinks[i]) At<ProcessFn*>(sinks[i], 0)[ids::kProcessEventSlot](sinks[i], &cells[k], from);
    }
    return true;
}

std::uint8_t* PlayerControls() {
    static const auto* controls = reinterpret_cast<void* const*>(Resolve("PlayerControls", ids::kPlayerControlsSingleton,
                                                                   nullptr));
    return controls && *controls ? static_cast<std::uint8_t*>(*controls) : nullptr;
}

// Forward held as Auto-Move (ids::kOffPlayerControlsAutoMove): every frame moves forward, not only those a tick
// lands in. False when PlayerControls does not resolve.
bool HoldForward(bool down) {
    std::uint8_t* controls = PlayerControls();
    if (!controls) return false;
    controls[ids::kOffPlayerControlsAutoMove] = down ? 1 : 0;
    return true;
}

// The movement axes held by strafe (x: -1 left, 1 right) and Back (y: -1); 0 none. Written right after the player's
// controls took each frame's input, as a held key's own event is: the sink zeroes the axes first, and a write from a
// timer between frames was zeroed before the physics step read it (2 of 16 pumps of a rope seen, 2026-12-23).
float g_held[2] = {};
// PlayerControls' movement axes (mw::ids::kOffPlayerControlsMoveX and MoveY, whose header cannot sit beside tes/ids.h).
constexpr std::size_t kOffPlayerControlsMove = 0x24;

using ProcessInputFn = std::int32_t (*)(void* controls, void* const* events, void* source);
ProcessInputFn g_processInput = nullptr;

std::int32_t ProcessInputHook(void* controls, void* const* events, void* source) {
    const std::int32_t result = g_processInput(controls, events, source);
    float* move = reinterpret_cast<float*>(static_cast<std::uint8_t*>(controls) + kOffPlayerControlsMove);
    for (int axis = 0; axis < 2; ++axis) {
        if (g_held[axis] != 0.0f) move[axis] = g_held[axis];
    }
    return result;
}

// Puts ProcessInputHook on the player's controls, once.
void HookInput() {
    std::uint8_t* controls = g_processInput ? nullptr : PlayerControls();
    if (!controls) return;
    // The original first: the game may process input the moment the slot is patched.
    void** const vtable = At<void**>(controls, 0);
    g_processInput = reinterpret_cast<ProcessInputFn>(vtable[ids::kProcessEventSlot]);
    PatchVtableSlot(vtable, ids::kProcessEventSlot, reinterpret_cast<void*>(&ProcessInputHook), "PlayerControls input");
}

// Each millisecond (about each frame of a --fast game): a control `press` sends the first frame the player's position
// passes a value (`Jump@x<-9690`), as a runner tick (about 0.8 s of game) is too coarse for a jump at a ledge's end
// (rg-146); with `/300` only a crossing at 300 units a second or more, so a swing is pumped until it is fast enough.
// The speed is over the last kSpeedFrames positions (none before all are read): the clock is read up to a frame off its position, and one frame's
// way read a swing of 249 as over 300 (r244), one of 295 as over 420 (r290).
constexpr int kSpeedFrames = 4;
struct Trigger {
    const void* ref = nullptr;  // the object whose position counts (`Forward@009D4A5D.x>-20`); none: the player's
    int axis = -1;
    bool below = true;
    float value = 0.0f;
    float speed = 0.0f;
    bool sent = false;
    float last[kSpeedFrames] = {};  // the positions before this frame's, newest first, and the game times they were read at (0: none yet)
    std::uint64_t lastMs[kSpeedFrames] = {};
};
// By the control's name: the ones that go down at a position, and the movement ones held only until the player passes a
// value (`Forward!z>-175`: up a rope to that height), `sent` once it was let go.
std::map<std::string, Trigger> g_triggers;
std::map<std::string, Trigger> g_stops;

// `Pump`: strafe left and right in turn, as a player swings on a rope (Redguard), changing sides every kPumpMs of game,
// until the control armed beside it goes down.
constexpr std::uint64_t kPumpMs = 1200;
bool g_pump = false;

// Whether the armed control goes down now: the player came past the value since the last frame, fast enough. With
// `startsPast`, also when the player starts past it: a walk that stopped a step further on spoils no run-up.
bool Crossed(Trigger& t, float at, bool startsPast) {
    const std::uint64_t now = GameMs();
    if (at == t.last[0] && t.lastMs[0]) return false;
    const bool shortOf = t.lastMs[0] ? (t.below ? t.last[0] >= t.value : t.last[0] <= t.value) : startsPast;
    const bool past = t.below ? at < t.value : at > t.value;
    constexpr int kOldest = kSpeedFrames - 1;
    const bool timed = t.lastMs[kOldest] && now > t.lastMs[kOldest];
    const float speed = timed ? std::fabs(at - t.last[kOldest]) * 1000.0f / static_cast<float>(now - t.lastMs[kOldest]) : 0.0f;
    std::copy_backward(t.last, t.last + kOldest, t.last + kSpeedFrames);
    std::copy_backward(t.lastMs, t.lastMs + kOldest, t.lastMs + kSpeedFrames);
    t.last[0] = at;
    t.lastMs[0] = now;
    return shortOf && past && speed >= t.speed;
}

// The position of `ref` (the player with none) on `axis` (0 x, 1 y, 2 z).
bool PlaceOf(const void* ref, int axis, float* at) {
    auto* placed = static_cast<const std::uint8_t*>(ref ? ref : Player());
    if (placed) *at = *reinterpret_cast<const float*>(placed + ids::kOffRefRotZ + 4 + 4 * axis);
    return placed != nullptr;
}

// Moves a control: movement by its axis (Forward by Auto-Move), and any other than Forward by its own event too.
bool Move(const std::string& control, bool down, float held) {
    const std::string name = Lower(control);
    if (name == "forward") return HoldForward(down);
    const bool back = name == "back";
    if (back || name == "strafe left" || name == "strafe right") {
        HookInput();
        g_held[back] = !down ? 0.0f : name == "strafe right" ? 1.0f : -1.0f;
    }
    return SendControl(control, down, held);
}

// Lets each control held until a position go once it is down and the player is past it.
void StopTick() {
    for (auto& [name, stop] : g_stops) {
        float at = 0.0f;
        const auto armed = g_triggers.find(name);
        if (stop.sent || (armed != g_triggers.end() && !armed->second.sent) || !PlaceOf(stop.ref, stop.axis, &at)) continue;
        if (stop.below ? at >= stop.value : at <= stop.value) continue;
        stop.sent = true;
        Move(name, false, 0.0f);
        Log("test: letting go of %s at %.0f", name.c_str(), at);
    }
}

// The glides tick 30 times a real second, 0.8 s of game time apart at 25x: here once per tick's worth of game time,
// and with them the silence after a line that was cut short.
// See: docs/commentary/headless_testing.md#glides-tick-on-game-time
void GlideOnGameTime() {
    static unsigned last = 0;
    if (GameMs() - last < static_cast<unsigned>(kTickMs)) return;
    last = GameMs();
    TickSpins();
    NoteWalkPath();
    if (void* player = Player()) {
        const float at[3] = {RefPositionAxis(g_api.vm, player, 0), RefPositionAxis(g_api.vm, player, 1),
                             RefPositionAxis(g_api.vm, player, 2)};
        KeepListenerAt(at);
    }
    QuickenAudio();
    StartVoicesOnGameTime(last);
    if (!Talking()) EndCutVoices(last);
    EndOverdueSounds(last);
}

// Logs the way of the player under a `press`, a point each kTraceMs of game, with the game step a frame makes.
void TraceFlight() {
    constexpr std::uint64_t kTraceMs = 150;
    static std::uint64_t last = 0;
    float at[3] = {};
    if (g_pressedAt.empty() || GameMs() - last < kTraceMs) return;
    last = GameMs();
    for (int axis = 0; axis < 3; ++axis) PlaceOf(nullptr, axis, &at[axis]);
    Log("test: at (%.0f, %.0f, %.0f) step %.0f ms", at[0], at[1], at[2], FrameStepMs());
    for (const auto& [name, trigger] : g_triggers) {
        float to[3] = {};
        if (!trigger.ref) continue;
        for (int axis = 0; axis < 3; ++axis) PlaceOf(trigger.ref, axis, &to[axis]);
        Log("test: from what %s waited for: (%.0f, %.0f, %.0f)", name.c_str(), at[0] - to[0], at[1] - to[1], at[2] - to[2]);
    }
}

void HeldTick() {
    WatchSunk();
    GlideOnGameTime();
    TraceFlight();
    StopTick();
    if (g_pump) g_held[0] = GameMs() / kPumpMs % 2 ? 1.0f : -1.0f;
    for (auto& [name, trigger] : g_triggers) {
        float at = 0.0f;
        if (trigger.sent || !PlaceOf(trigger.ref, trigger.axis, &at) || !Crossed(trigger, at, !trigger.ref && !trigger.speed)) continue;
        trigger.sent = true;
        if (g_pump) g_held[0] = 0.0f;
        g_pump = false;
        g_pressedAt.emplace(name, GetTickCount64());
        Log("test: pressing %s at %.0f", name.c_str(), at);
        Move(name, true, 0.0f);
    }
}

// Arms `name@[<ref>.]<x|y|z><'<'|'>'><value>[/<speed>]` (or `name!...`) for HeldTick in `triggers`, once per press;
// false when the condition does not parse.
bool Arm(std::map<std::string, Trigger>& triggers, const std::string& name, const std::string& written) {
    const std::size_t dot = written.find_first_not_of("0123456789abcdefABCDEF");
    const bool other = dot != std::string::npos && dot > 0 && written[dot] == '.';
    const std::string condition = other ? written.substr(dot + 1) : written;
    const void* ref = other ? RefNamed(written.substr(0, dot)) : nullptr;
    if (other && !ref) return false;
    const std::size_t axis = std::string("xyz").find(condition.empty() ? ' ' : condition[0]);
    if (axis == std::string::npos || condition.size() < 3 || (condition[1] != '<' && condition[1] != '>')) return false;
    if (triggers.count(name)) return true;
    Log("test: %s armed for %s", name.c_str(), condition.c_str());
    char* end = nullptr;
    Trigger& trigger = triggers[name];
    trigger.ref = ref;
    trigger.axis = static_cast<int>(axis);
    trigger.below = condition[1] == '<';
    trigger.value = std::strtof(condition.c_str() + 2, &end);
    trigger.speed = *end == '/' ? std::strtof(end + 1, nullptr) : 0.0f;
    return true;
}

// `press <ticks> <control>[+<control>...]`: each control down (held since it went down) or let go, as keys held
// together (Forward+Jump: a jump steered forward; the runner adds a delayed control mid-step, as a run's jump; a
// control written with a position goes down when the player passes it). False when one is not in kControls.
bool Press(const std::string& controls, bool down) {
    const ULONGLONG now = GetTickCount64();
    if (!down) Log("test: letting go of %s", controls.c_str());
    bool known = true;
    for (std::size_t at = 0; at <= controls.size();) {
        const std::size_t plus = (std::min)(controls.find('+', at), controls.size());
        std::string control = controls.substr(at, plus - at);
        at = plus + 1;
        // `Forward@z>-470!x<-5325` goes down past the first position and is let go past the second.
        const std::size_t stop = control.find('!');
        const std::string until = stop == std::string::npos ? "" : control.substr(stop + 1);
        if (stop != std::string::npos) control.resize(stop);
        const std::size_t mark = control.find('@');
        const std::string name = control.substr(0, mark);
        if (!until.empty() && down) known = Arm(g_stops, name, until) && known;
        const auto limit = g_stops.find(name);
        const bool stopped = limit != g_stops.end() && limit->second.sent;
        if (!down) g_stops.erase(name);
        if (mark != std::string::npos) {
            const std::string condition = control.substr(mark + 1);
            control.resize(mark);
            if (down) {
                known = Arm(g_triggers, control, condition) && known;
                continue;
            }
            const auto armed = g_triggers.find(name);
            const bool sent = armed != g_triggers.end() && armed->second.sent;
            g_triggers.erase(name);
            if (!sent) continue;
        }
        if (down && stopped) continue;
        if (down && g_pressedAt.emplace(control, now).second) Log("test: pressing %s", control.c_str());
        // Read before sending: the first send's vtable scan outlasted a 15.6 ms clock tick, so its first event
        // went out held, which jumps nothing (a jump is a press held 0 s; 1 run in 3 never jumped, rg-70).
        const auto went = g_pressedAt.find(control);
        const float held = went == g_pressedAt.end() ? 0.0f : (now - went->second) / 1000.0f;
        if (Lower(control) == "pump") {
            HookInput();
            g_pump = down && std::none_of(g_triggers.begin(), g_triggers.end(), [](const auto& t) { return t.second.sent; });
            if (!down) g_held[0] = 0.0f;
            continue;
        }
        known = Move(control, down, held) && known;
    }
    if (!down) g_pressedAt.clear();
    return known;
}

// Whether the armed control has not gone down yet.
bool PressWaits() {
    return std::any_of(g_triggers.begin(), g_triggers.end(), [](const auto& t) { return !t.second.sent; });
}

// A step's reference for the Morrowind part: its runtime FormID, 0 for the player.
std::uint32_t RuntimeId(const std::string& id) {
    return Lower(id) == "player" ? 0 : static_cast<std::uint32_t>(std::strtoul(id.c_str(), nullptr, 16));
}

// `follow`: the Morrowind part's own position, distance and placement calls, as its cases use.
float Position(const std::string& ref, int axis) {
    if (axis == 0) NoteDoing(ref, RefNamed(ref));
    if (axis == 3) {
        const auto* placed = static_cast<const std::uint8_t*>(RefNamed(ref));
        return placed ? *reinterpret_cast<const float*>(placed + ids::kOffRefRotZ) : 0.0f;
    }
    const auto position = PeerCalls().position;
    return position ? position(RuntimeId(ref), axis) : 0.0f;
}

float Distance(const std::string& from, const std::string& to) {
    const auto distance = PeerCalls().distance;
    return distance ? distance(RuntimeId(from), RuntimeId(to)) : 0.0f;
}

// The player's short move outdoors: the console's SetPos, one task per axis. False when the spot is a real teleport's.
// See: docs/commentary/headless_testing.md#a-follow-move-is-a-setpos-outdoors
bool Nudge(float x, float y, float z, float zRot) {
    void* player = Player();
    void* cell = player && g_c.parentCell ? g_c.parentCell(g_api.vm, 0, player) : nullptr;
    void* queue = g_c.taskQueue ? *g_c.taskQueue : nullptr;
    if (!cell || !queue || !g_c.queueTask || !g_c.cellIsInterior || g_c.cellIsInterior(g_api.vm, 0, cell)) return false;
    if (std::hypot(x - Position("player", 0), y - Position("player", 1)) > kNudgeReach) return false;
    g_c.queueTask(queue, ids::kTaskSetPos, player, 'X', x);
    g_c.queueTask(queue, ids::kTaskSetPos, player, 'Y', y);
    g_c.queueTask(queue, ids::kTaskSetPos, player, 'Z', z);
    SetRefAngle(g_api.vm, player, 0.0f, 0.0f, zRot);
    return true;
}

void PlaceHere(const std::string& ref, float x, float y, float z, float zRot) {
    const auto place = PeerCalls().placeHere;
    if (place) place(RuntimeId(ref), x, y, z, zRot);
}

// Puts an NPC who stands still just under the terrain back onto it; false when it does not stand so.
// See: docs/commentary/headless_testing.md#an-npc-under-the-terrain
bool RaiseSunk(const std::string& id) {
    void* actor = RefNamed(id);
    float at[3];
    if (!actor || At<std::uint8_t>(actor, kFormType) != kFormTypeActor || !SunkUnder(actor, at)) return false;
    Log("test: %s stands under the terrain -- back onto it, at (%g, %g, %g)", id.c_str(), at[0], at[1], at[2]);
    PlaceHere(id, at[0], at[1], at[2], 0.0f);
    return true;
}

// Undoes what a long step did to a leader who stands still: a swing whose end was lost (it holds the actor in combat
// with nobody for good) is over, a step out of the player's way that ran past its end ends, and a runner past its goal
// goes back onto it. False: nothing of the kind holds it, or it fights.
// See: docs/commentary/headless_testing.md#a-leader-held-by-a-long-step
bool FreeLeader(const std::string& id) {
    void* actor = RefNamed(id);
    if (!actor || At<std::uint8_t>(actor, kFormType) != kFormTypeActor) return false;
    auto& state = *reinterpret_cast<std::uint32_t*>(static_cast<char*>(actor) + ids::kOffActorState1);
    const auto combatTarget = PeerCalls().combatTarget;
    if (!combatTarget || combatTarget(actor)) return false;
    if (state & kSwinging) {
        Log("follow: %s is held in swing %u with nobody to fight -- the swing is over", id.c_str(), state >> kSwingShift);
        state &= ~kSwinging;
        return true;
    }
    void* process = At<void*>(actor, kOffProcess);
    void* package = process && g_c.runningPackage ? g_c.runningPackage(process) : nullptr;
    if (package && At<std::uint8_t>(package, kOffPackageType) == kStepAsidePackage && PeerCalls().reevaluate) {
        Log("follow: %s never ends its step out of the player's way -- its package is picked again", id.c_str());
        PeerCalls().reevaluate(actor);
        return true;
    }
    float goal[3];
    if (!Overran(actor, goal)) return false;
    Log("follow: %s ran past its goal -- back onto (%g, %g, %g)", id.c_str(), goal[0], goal[1], goal[2]);
    PlaceHere(id, goal[0], goal[1], goal[2], 0.0f);
    return true;
}

// See: docs/commentary/headless_testing.md#a-leader-held-by-a-long-step
bool OnPath(const std::string& id) {
    void* actor = RefNamed(id);
    const auto combatTarget = PeerCalls().combatTarget;
    if (!actor || At<std::uint8_t>(actor, kFormType) != kFormTypeActor || !combatTarget || combatTarget(actor)) return false;
    char* arbiter = PathArbiter(actor);
    return arbiter && At<std::int32_t>(arbiter, kOffPathState) == kPathFollowing;
}

void HookSubtitles() {
    const std::uintptr_t add = Resolve("SubtitleManager::AddSubtitle", ids::kAddSubtitle, nullptr);
    g_c.addSubtitle = reinterpret_cast<AddSubtitleFn>(add);
    const int patched = add ? PatchAllCalls(add, reinterpret_cast<void*>(&AddSubtitleHook),
                                            "SubtitleManager::AddSubtitle")
                            : 0;
    Log("test: spoken lines %s (%d call site(s))", patched ? "heard" : "NOT heard", patched);
}

template <typename T>
void Bind(T& slot, const char* name, std::uint64_t id) {
    slot = reinterpret_cast<T>(Resolve(name, id, nullptr));
}

bool ResolveCalls() {
    Bind(g_c.player, "Game.GetPlayer", ids::kGetPlayer);
    Bind(g_c.parentCell, "ObjectReference.GetParentCell", ids::kRefGetParentCell);
    Bind(g_c.cellIsInterior, "Cell.IsInterior", ids::kCellIsInterior);
    Bind(g_c.is3DLoaded, "ObjectReference.Is3DLoaded", ids::kRefIs3DLoaded);
    Bind(g_c.activate, "ObjectReference.Activate", ids::kRefActivate);
    Bind(g_c.addItem, "ObjectReference.AddItem", ids::kRefAddItem);
    Bind(g_c.closestRef, "Game.FindClosestReferenceOfType", kFindClosestReferenceOfType);
    Bind(g_c.itemCount, "ObjectReference.GetItemCount", ids::kRefGetItemCount);
    Bind(g_c.equipManager, "ActorEquipManager singleton", ids::kEquipManagerSingleton);
    Bind(g_c.equipObject, "ActorEquipManager::EquipObject", ids::kEquipObject);
    Bind(g_c.inventoryChanges, "ExtraDataList::GetInventoryChanges", ids::kExtraListInventoryChanges);
    Bind(g_c.menuManager, "MenuManager singleton", ids::kMenuManagerSingleton);
    Bind(g_c.taskQueue, "task queue singleton", ids::kTaskQueueSingleton);
    Bind(g_c.queueTask, "QueueTask", ids::kQueueTask);
    Bind(g_c.topicManager, "MenuTopicManager singleton", ids::kMenuTopicManager);
    Bind(g_c.topicClicked, "DialogueMenu TopicClicked", ids::kDialogueTopicClicked);
    Bind(g_c.closeDialogue, "DialogueMenu CloseMenu", ids::kDialogueCloseMenu);
    Bind(g_c.buttonPress, "MessageBoxMenu buttonPress", ids::kMessageBoxButtonPress);
    Bind(g_c.pathTo, "Actor path request", ids::kActorPathTo);
    Bind(g_c.aiDriven, "Game.SetPlayerAIDriven", ids::kGameSetPlayerAIDriven);
    Bind(g_c.thirdPerson, "Game.ForceThirdPerson", ids::kGameForceThirdPerson);
    Bind(g_c.placeAtMe, "ObjectReference.PlaceAtMe", ids::kRefPlaceAtMe);
    Bind(g_c.deleteRef, "ObjectReference.Delete", ids::kRefDelete);
    Bind(g_c.moveTo, "ObjectReference.MoveTo", ids::kRefMoveTo);
    Bind(g_c.startSneaking, "Actor.StartSneaking", ids::kActorStartSneaking);
    Bind(g_c.currentPackage, "Actor.GetCurrentPackage", ids::kActorCurrentPackage);
    Bind(g_c.runningPackage, "AIProcess running package", kRunningPackage);
    Bind(g_c.combatState, "Actor.GetCombatState", ids::kActorCombatState);
    Bind(g_c.boxQueue, "message box queue", ids::kMessageBoxQueue);
    Bind(g_c.toggleSleep, "SleepWaitMenu toggle", ids::kToggleSleepWaitMenu);
    return g_c.player && g_c.parentCell && ResolveMovieCalls() && g_c.menuManager && ResolveGlide();
}

// The Wait key's own call: opens the Sleep/Wait menu to wait on the spot.
void Wait() {
    if (g_c.toggleSleep) PostToUiTask([]() { g_c.toggleSleep(false); });
}

// The hours the next SleepFor sets; read on the UI thread by a non-capturing visitor.
int g_sleepHours = 1;

// Sets the open Sleep/Wait menu's hours and presses its OK, as the player does.
void SleepFor(int hours) {
    g_sleepHours = hours;
    PostToUiTask([]() {
        ForEachOpenMovie([](void* view) {
            if (!MovieDefined(view, ids::kSleepOkPath)) return;
            GFxValue value = MovieNumber(g_sleepHours);
            SetMovieVariable(view, ids::kSleepHoursPath, &value);
            InvokeMovie(view, ids::kSleepOkPath);
        });
    });
}

}  // namespace

void InstallTestRunner() {
    PeerCalls().press = [](const char* controls, bool down) { return Press(controls, down); };
    if (!test::TestCasesRequested()) return;
    if (!ResolveCalls()) {
        Log("test: the runner's engine calls did not resolve; no cases run");
        return;
    }
    test::TestBackend game;
    game.inWorld = InWorld;
    game.held = Held;
    game.menuOpen = MenuOpen;
    game.activate = Activate;
    game.wait = Wait;
    game.sleepFor = SleepFor;
    game.take = Take;
    game.equip = Equip;
    game.pressButton = PressButton;
    game.closeMenu = CloseMenu;
    game.talking = Talking;
    game.topics = Topics;
    game.ask = Ask;
    game.choose = Choose;
    game.choices = Topics;
    game.bye = Bye;
    game.menuPick = Pick;
    game.setPace = Pace;
    game.sneak = Sneak;
    game.press = Press;
    game.pressWaits = PressWaits;
    game.killPlayerAttackers = KillPlayerAttackers;
    game.punch = Punch;
    game.strike = Strike;
    game.killAttackersOf = KillAttackersOf;
    game.walkTo = WalkTo;
    game.approach = Approach;
    game.lookRound = LookRound;
    game.position = Position;
    game.distance = Distance;
    game.placeHere = PlaceHere;
    game.nudge = Nudge;
    game.freeLeader = FreeLeader;
    game.raiseSunk = RaiseSunk;
    game.onPath = OnPath;
    game.talkingWith = TalkingWith;
    game.dismissNotice = DismissNotice;
    game.talkClicks = 2;
    game.fillTrail = true;
    // A converted escort that has stopped walks on only with the player inside about 85 (measured); the
    // runner rests the player up to one trail step (40) short of its spot, so the spot is the NPC's own.
    game.followSlack = 60.0f;
    game.followBehind = 1.0f;
    game.moveLanding = MoveLanding;
    game.walkDone = WalkDone;
    game.steer = Steer;
    game.steerThen = [](float x, float y, float z) {
        if (g_steering && PeerCalls().steerThen) PeerCalls().steerThen(x, y, z);
    };
    game.walkStuck = WalkStuck;
    game.walkStop = WalkStop;
    game.spoken = Spoken;
    game.gameMs = GameMs;
    HookSubtitles();
    InstallListLockGuard();
    InstallPathQueueLimit();
    InstallPathJobGuard();
    KeepActorsUnfaded();
    test::SetTestBackend(game);
    const bool ticking = StartMainThreadTick(kTickMs, test::TickTestRunner) && StartMainThreadTick(1, HeldTick);
    Log("test: runner %s", ticking ? "ticking" : "NOT started (no task interface)");
}

}  // namespace tesruntime
