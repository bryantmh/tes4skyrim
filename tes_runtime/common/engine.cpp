#include "engine.h"

#include <windows.h>

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <mutex>
#include <sstream>
#include <unordered_map>
#include <utility>
#include <vector>

#include "addresses.h"
#include "engine_ids.h"
#include "json.h"
#include "log.h"
#include "main_tick.h"
#include "paths.h"

namespace tesruntime {

EngineApi g_api;

namespace {

// The strings made while the engine's table is not there yet, with their texts; null once it is.
std::vector<std::pair<FixedString*, std::string>>* g_waiting = nullptr;

}  // namespace

void DeferFixedStrings() {
    if (!g_waiting) g_waiting = new std::vector<std::pair<FixedString*, std::string>>();
}

void MakeDeferredFixedStrings() {
    if (!g_waiting) return;
    for (const auto& [string, text] : *g_waiting) g_api.fixedStringCtor(&string->ptr, text.c_str());
    Log("engine: %zu string(s) made since the load", g_waiting->size());
    delete g_waiting;
    g_waiting = nullptr;
}

FixedString::FixedString(const char* text) {
    if (g_waiting) g_waiting->emplace_back(this, text);
    else g_api.fixedStringCtor(&ptr, text);
}

FixedString::~FixedString() {
    if (ptr) g_api.fixedStringDtor(&ptr);
    if (!g_waiting) return;
    const auto mine = [this](const auto& entry) { return entry.first == this; };
    g_waiting->erase(std::remove_if(g_waiting->begin(), g_waiting->end(), mine), g_waiting->end());
}

namespace {

template <typename T>
bool Bind(T& slot, const char* name, std::uint64_t id) {
    const std::uintptr_t a = Resolve(name, id, nullptr);
    slot = reinterpret_cast<T>(a);
    return a != 0;
}

template <class Base>
class FunctionTask : public Base {
public:
    explicit FunctionTask(std::function<void()> fn) : fn_(std::move(fn)) {}
    void Run() override { fn_(); }
    void Dispose() override { delete this; }

private:
    std::function<void()> fn_;
};

bool PostToTaskInterface(std::function<void()> fn) {
    if (!g_api.task || !fn) return false;
    g_api.task->AddTask(new FunctionTask<TaskDelegate>(std::move(fn)));
    return true;
}

}  // namespace

bool PostToUiTask(std::function<void()> fn) {
    if (!g_api.task || !g_api.task->AddUITask || !fn) return false;
    g_api.task->AddUITask(new FunctionTask<UIDelegate_v1>(std::move(fn)));
    return true;
}

bool ResolveEngine() {
    bool core = true;
    core &= Bind(g_api.fixedStringCtor, "BSFixedString::ctor", ids::kFixedStringCtor);
    core &= Bind(g_api.fixedStringDtor, "BSFixedString::dtor", ids::kFixedStringDtor);
    core &= Bind(g_api.getFormFromFile, "Game.GetFormFromFile", ids::kGetFormFromFile);
    Bind(g_api.lookupForm, "LookupFormByID", ids::kLookupFormByID);
    Bind(g_api.dataHandler, "TESDataHandler singleton", ids::kDataHandler);
    Bind(g_api.lookupMod, "TESDataHandler::LookupModByName", ids::kLookupModByName);
    Bind(g_api.soundPlay, "Sound.Play", ids::kSoundPlay);
    Bind(g_api.soundStop, "Sound.StopInstance", ids::kSoundStopInstance);
    if (!core) Log("engine: fixed strings or form lookup unresolved; forms unavailable");
    return core;
}

std::int32_t PlaySoundForm(void* sound, void* source) {
    if (!g_api.soundPlay || !g_api.vm || !sound || !source) return 0;
    return g_api.soundPlay(g_api.vm, 0, sound, source);
}

void StopSoundInstance(std::int32_t instance) {
    if (instance && g_api.soundStop && g_api.vm) g_api.soundStop(g_api.vm, 0, nullptr, instance);
}

bool PluginLoaded(const std::string& file) {
    void* handler = g_api.dataHandler ? *g_api.dataHandler : nullptr;
    if (!handler || !g_api.lookupMod) return true;
    static std::mutex lock;
    static std::unordered_map<std::string, bool> known;
    const std::lock_guard<std::mutex> hold(lock);
    const auto it = known.find(file);
    if (it != known.end()) return it->second;
    void* mod = g_api.lookupMod(handler, file.c_str());
    const bool loaded = mod && At<std::uint8_t>(mod, ids::kOffFileCompileIndex) != 0xFF;
    known.emplace(file, loaded);
    return loaded;
}

void* FormFromFile(std::uint32_t local, const std::string& file) {
    if (!g_api.getFormFromFile || !g_api.vm || !PluginLoaded(file)) return nullptr;
    FixedString name(file.c_str());
    return g_api.getFormFromFile(g_api.vm, 0, nullptr, static_cast<std::int32_t>(local), &name.ptr);
}

void* FormFromRef(const std::string& ref) {
    const std::size_t colon = ref.rfind(':');
    if (colon == std::string::npos) return nullptr;
    return FormFromFile(static_cast<std::uint32_t>(std::strtoul(ref.c_str() + colon + 1, nullptr, 16)),
                        ref.substr(0, colon));
}

bool RefPosition(void* ref, float* out) {
    void* root = VCall<void* (*)(void*)>(ref, kVtGet3D)(ref);
    if (!root) return false;
    const float* t = &At<float>(root, kWorldTranslate);
    out[0] = t[0]; out[1] = t[1]; out[2] = t[2];
    return true;
}

float SecondsSince(long long* last, float cap) {
    LARGE_INTEGER now, freq;
    QueryPerformanceCounter(&now);
    QueryPerformanceFrequency(&freq);
    const float dt = *last ? static_cast<float>(now.QuadPart - *last) / static_cast<float>(freq.QuadPart) : 0.0f;
    *last = now.QuadPart;
    return dt < cap ? dt : cap;
}

namespace {

constexpr std::size_t kNodeFlagsSe = 0xf4, kNodeFlagsVr = 0x10c;
constexpr std::size_t kNodeChildren = 0x118, kNodeChildCount = 0x122;
constexpr std::size_t kChildrenVr = 0x140, kChildCountVr = 0x14a;
constexpr std::uint32_t kNodeHiddenBit = 1;
constexpr std::uint32_t kNodeFadedInBit = 0x4000;
// NiObject::AsFadeNode, and the frame a BSFadeNode was last drawn in (0x147a309 on 1.6.1170, 0x12c8b48 on VR).
constexpr std::size_t kVtAsFadeNode = 5;
constexpr std::size_t kFadeLastDrawnSe = 0x13c, kFadeLastDrawnVr = 0x164;
// The perks menu's read of its cImage shapes: 0x9652cc on 1.6.1170, and in the function of 0x8f1fd3 on VR.
constexpr std::size_t kGeometryEffectSe = 0x128, kGeometryEffectVr = 0x168;

std::uint32_t& NodeFlags(void* node) {
    return At<std::uint32_t>(node, IsVr() ? kNodeFlagsVr : kNodeFlagsSe);
}

void* AsFadeNode(void* node) {
    return node ? VCall<void* (*)(void*)>(node, kVtAsFadeNode)(node) : nullptr;
}

}  // namespace

constexpr std::size_t kObjectRefCount = 0x08;
constexpr std::size_t kVtDeleteThis = 1;

void HoldObject(void* object) { InterlockedIncrement(&At<long>(object, kObjectRefCount)); }

void ReleaseObject(void* object) {
    if (object && InterlockedDecrement(&At<long>(object, kObjectRefCount)) == 0) {
        VCall<void (*)(void*)>(object, kVtDeleteThis)(object);
    }
}

void** NodeChildren(void* node) {
    return At<void**>(node, IsVr() ? kChildrenVr : kNodeChildren);
}

std::uint16_t NodeChildCount(void* node) {
    return At<std::uint16_t>(node, IsVr() ? kChildCountVr : kNodeChildCount);
}

bool NodeHidden(void* node) {
    return (NodeFlags(node) & kNodeHiddenBit) != 0;
}

void SetNodeHidden(void* node, bool hidden) {
    std::uint32_t& flags = NodeFlags(node);
    flags = hidden ? (flags | kNodeHiddenBit) : (flags & ~kNodeHiddenBit);
}

bool NodeFadedIn(void* node) {
    void* fade = AsFadeNode(node);
    return fade && (NodeFlags(fade) & kNodeFadedInBit) != 0;
}

void SkipFadeIn(void* node) {
    // The engine skips the fade-in of a node it did not draw the frame before.
    if (void* fade = AsFadeNode(node)) At<std::int32_t>(fade, IsVr() ? kFadeLastDrawnVr : kFadeLastDrawnSe) -= 2;
}

void* GeometryEffect(void* geometry) {
    return At<void*>(geometry, IsVr() ? kGeometryEffectVr : kGeometryEffectSe);
}

void ForEachSidecar(const char* suffix,
                    void (*visit)(const std::string& name, const Json& doc)) {
    std::set<std::string> seen;
    const std::string current = SidecarDir();
    ForEachSidecarIn(current, suffix, visit, &seen);
    for (const char* old : kOldRuntimes) {
        const std::string folder = OldFolderBeside(current, old);
        if (!folder.empty()) ForEachSidecarIn(folder, suffix, visit, &seen, current);
    }
}

void ForEachSidecarIn(const std::string& dir, const char* suffix,
                      void (*visit)(const std::string& name, const Json& doc),
                      std::set<std::string>* seen, const std::string& movedTo) {
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA((dir + "*." + suffix).c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        if (seen && !seen->insert(fd.cFileName).second) continue;
        if (!movedTo.empty()) {
            Log("sidecar: DEPRECATED -- %s read from %s; rebuild that plugin to "
                "move it to %s", fd.cFileName, dir.c_str(), movedTo.c_str());
        }
        std::ifstream f(dir + fd.cFileName, std::ios::binary);
        std::stringstream ss;
        ss << f.rdbuf();
        std::string err;
        Json j = Json::Parse(ss.str(), &err);
        if (!j.isObject()) {
            Log("sidecar: %s unreadable (%s)", fd.cFileName, err.c_str());
            continue;
        }
        visit(fd.cFileName, j);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
}

void RunOnMainThread(TaskDelegate* task) {
    if (g_api.task) {
        g_api.task->AddTask(task);
    } else {
        task->Run();
        task->Dispose();
    }
}

bool StartMainThreadTick(int ms, void (*fn)()) {
    return g_api.task && StartTick(PostToTaskInterface, ms, fn);
}

bool GameKeyDown(int vk) {
    DWORD process = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &process);
    return process == GetCurrentProcessId() && (GetAsyncKeyState(vk) & 0x8000) != 0;
}

}  // namespace tesruntime
