#include "engine.h"

#include <windows.h>

#include <fstream>
#include <functional>
#include <sstream>
#include <utility>

#include "engine_ids.h"
#include "json.h"
#include "log.h"
#include "main_tick.h"
#include "paths.h"

namespace tesruntime {

EngineApi g_api;

FixedString::FixedString(const char* text) { g_api.fixedStringCtor(&ptr, text); }
FixedString::~FixedString() { g_api.fixedStringDtor(&ptr); }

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

void* FormFromFile(std::uint32_t local, const std::string& file) {
    if (!g_api.getFormFromFile || !g_api.vm) return nullptr;
    FixedString name(file.c_str());
    return g_api.getFormFromFile(g_api.vm, 0, nullptr, static_cast<std::int32_t>(local), &name.ptr);
}

bool RefPosition(void* ref, float* out) {
    void* root = VCall<void* (*)(void*)>(ref, kVtGet3D)(ref);
    if (!root) return false;
    const float* t = &At<float>(root, kWorldTranslate);
    out[0] = t[0]; out[1] = t[1]; out[2] = t[2];
    return true;
}

void ForEachSidecar(const char* suffix,
                    void (*visit)(const std::string& name, const Json& doc)) {
    ForEachSidecarIn(SidecarDir(), suffix, visit);
}

void ForEachLegacySidecar(const char* folder, const char* suffix,
                          void (*visit)(const std::string& name, const Json& doc)) {
    ForEachSidecarIn(PluginsDir() + folder + "\\", suffix, visit, SidecarDir());
}

void ForEachSidecarIn(const std::string& dir, const char* suffix,
                      void (*visit)(const std::string& name, const Json& doc),
                      const std::string& unlessIn) {
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA((dir + "*." + suffix).c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        if (!unlessIn.empty()) {
            const std::string current = unlessIn + fd.cFileName;
            if (GetFileAttributesA(current.c_str()) != INVALID_FILE_ATTRIBUTES) continue;
            Log("sidecar: DEPRECATED -- %s read from %s; rebuild that plugin to "
                "move it to %s", fd.cFileName, dir.c_str(), unlessIn.c_str());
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

}  // namespace tesruntime
