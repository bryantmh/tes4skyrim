// The engine services more than one plugin uses, resolved once.
//
// Every entry point is an Address Library ID (engine_ids.h); nothing here is a
// raw RVA. Papyrus natives are called the way the VM calls them: the VM pointer
// the SKSE Papyrus interface hands over, a stack id of 0, then the script
// arguments. Forms are resolved by (plugin-local FormID, file name) through
// the engine's own load order (the Game.GetFormFromFile native), so the
// sidecars never assume a load position.

#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <set>
#include <string>

#include "addresses.h"
#include "skse_abi.h"

namespace tesruntime {

// TESForm layout the plugins read.
constexpr std::size_t kFormFlags = 0x10;
constexpr std::uint32_t kFormFlagScripted = 1u << 22;
constexpr std::size_t kFormID = 0x14;
constexpr std::size_t kFormType = 0x1a;
constexpr std::uint8_t kFormTypeWeapon = 0x29;
constexpr std::uint8_t kFormTypeReference = 0x3d;
constexpr std::uint8_t kFormTypeActor = 0x3e;

// TESObjectREFR / Actor layout the plugins read.
constexpr std::size_t kActorValueOwner = 0xb8;
constexpr std::size_t kVtGet3D = 0x70;             // Get3D(): the 3D of the current camera
constexpr std::size_t kVtGet3DFirstPerson = 0x6f;  // Get3D(bool firstPerson)
constexpr std::size_t kVtGetObjectByName = 0x2a;
constexpr std::size_t kVtGetObjectByNameVr = 0x2b;  // VR inserts a slot before it
constexpr int kActorValueHealth = 0x18;

// NiAVObject / NiNode layout. The world translate is +0xa0 on every build.
constexpr std::size_t kVtAsNode = 3;
constexpr std::size_t kVtAsGeometry = 9;
constexpr std::size_t kWorldTranslate = 0xa0;

// An NiRefObject's count: held, it outlives whatever else lets go of it; the last release deletes it.
void HoldObject(void* object);
void ReleaseObject(void* object);

// A NiNode's children array and their count (+0x118/+0x122 on SE/AE, +0x140/+0x14a on VR).
void** NodeChildren(void* node);
std::uint16_t NodeChildCount(void* node);

// Calls `visit` on each child of `object` when it is a node.
template <class Visit>
void ForEachChild(void* object, Visit visit) {
    using AsNodeFn = void* (*)(void*);
    void* node = object ? VCall<AsNodeFn>(object, kVtAsNode)(object) : nullptr;
    void** children = node ? NodeChildren(node) : nullptr;
    const std::uint16_t count = node ? NodeChildCount(node) : 0;
    for (std::uint16_t i = 0; children && i < count; ++i) {
        if (children[i]) visit(children[i]);
    }
}

using FixedStringCtorFn = void* (*)(void* self, const char* text);
using FixedStringDtorFn = void (*)(void* self);
using GetFormFromFileFn = void* (*)(void* vm, std::uint32_t stack, void* tag,
                                    std::int32_t formID, void* fileName);
using LookupFormFn = void* (*)(std::uint32_t formID);
using LookupModFn = void* (*)(void* dataHandler, const char* name);
// Sound.Play (a member: the SNDR is `self`) and the global Sound.StopInstance.
using SoundPlayFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* sound, void* source);
using SoundStopFn = void (*)(void* vm, std::uint32_t stack, void* tag, std::int32_t instance);

// A BSFixedString built and torn down by the engine's own constructor and
// destructor, so the interned pool is never touched by hand.
struct FixedString {
    void* ptr = nullptr;
    explicit FixedString(const char* text);
    ~FixedString();
    FixedString(const FixedString&) = delete;
    FixedString& operator=(const FixedString&) = delete;
};

// SE and VR have no string table while SKSE loads plugins, and making a string there crashes the load. Between
// these two calls -- the start of the load and the Papyrus VM's arrival -- a FixedString holds null and waits.
// See: docs/commentary/morrowind_runtime.md#strings-at-load
void DeferFixedStrings();
void MakeDeferredFixedStrings();

struct EngineApi {
    FixedStringCtorFn fixedStringCtor = nullptr;
    FixedStringDtorFn fixedStringDtor = nullptr;
    GetFormFromFileFn getFormFromFile = nullptr;
    LookupFormFn      lookupForm = nullptr;
    void**            dataHandler = nullptr;
    LookupModFn       lookupMod = nullptr;
    SoundPlayFn       soundPlay = nullptr;
    SoundStopFn       soundStop = nullptr;
    void*             vm = nullptr;
    SKSETaskInterface* task = nullptr;
};

extern EngineApi g_api;

// Resolves the shared entry points; false when the fixed-string pair or the
// form lookup is missing, in which case nothing that needs forms installs.
bool ResolveEngine();

// Whether plugin `file` is in the running load order, asked the engine's way
// without the Papyrus error a miss costs; true while the engine cannot be asked.
bool PluginLoaded(const std::string& file);

// The form (`local`, `file`) names in the running load order, or null; a
// plugin that is not loaded is never asked about.
void* FormFromFile(std::uint32_t local, const std::string& file);

// The same for a sidecar's "File.esm:LLLLLL".
void* FormFromRef(const std::string& ref);

// Plays SNDR `sound` from `source`: the playback instance, 0 when it did not
// start. Main thread.
std::int32_t PlaySoundForm(void* sound, void* source);

// Stops a playback instance PlaySoundForm returned; 0 is ignored.
void StopSoundInstance(std::int32_t instance);

// A ref's world translate as three floats (false when it has no 3D).
bool RefPosition(void* ref, float* out);

// Seconds since `*last` (a QueryPerformanceCounter tick, 0 = never), at most
// `cap`; `*last` becomes now. 0 on the first call.
float SecondsSince(long long* last, float cap);

// A NiAVObject's hidden bit (flags at +0xf4 on SE/AE, +0x10c on VR's larger NiAVObject).
bool NodeHidden(void* node);
void SetNodeHidden(void* node, bool hidden);

// Whether a 3D has faded in fully, and drawing one whole from the next frame on with no fade-in.
// See: docs/commentary/morrowind_runtime.md#a-cell-border-resets-the-fade
bool NodeFadedIn(void* node);
void SkipFadeIn(void* node);

// A BSGeometry's shader property, and where that keeps its material.
void* GeometryEffect(void* geometry);
constexpr std::size_t kShaderMaterial = 0x78;

// Every *.<suffix> sidecar under SidecarDir(), then (DEPRECATED) each one
// only an old runtime's folder holds, parsed (unreadable ones are logged and
// skipped). `suffix` is e.g. "guns.json".
// See: docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths
void ForEachSidecar(const char* suffix,
                    void (*visit)(const std::string& name, const class Json& doc));

// The same, for one folder (trailing separator required). A name `seen`
// holds is skipped, and every one read is added to it; with `movedTo`, each
// one read is logged as deprecated.
void ForEachSidecarIn(const std::string& dir, const char* suffix,
                      void (*visit)(const std::string& name, const class Json& doc),
                      std::set<std::string>* seen = nullptr, const std::string& movedTo = "");

// Drops a heap TaskDelegate onto the game's main-thread task queue.
void RunOnMainThread(TaskDelegate* task);

// Queues `fn` for the UI's next message processing (SKSE AddUITask), the only
// time a menu's movie may be read or written: an AddTask task can run on a job
// thread while the menus are drawn. False, and `fn` dropped, without one.
bool PostToUiTask(std::function<void()> fn);

// Whether virtual key `vk` is down while this game's window has the keyboard: the key state is the whole desktop's.
bool GameKeyDown(int vk);

// Runs `fn` on the game's main thread every `ms` milliseconds, paused or not,
// through g_api.task (main_tick.h). False, and nothing started, without a task
// interface.
bool StartMainThreadTick(int ms, void (*fn)());

}  // namespace tesruntime
