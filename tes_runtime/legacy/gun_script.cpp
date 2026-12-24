#include "gun_script.h"

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <string>
#include <utility>

#include "addresses.h"
#include "condition.h"
#include "engine.h"
#include "fire.h"
#include "ids.h"
#include "log.h"
#include "mines.h"
#include "mod_event.h"
#include "shot_ray.h"

namespace tesruntime {

namespace {

// IVirtualMachine's QueueEvent (skse64 PapyrusVM.h), and the VM's handle of an inventory item: bit 48, the item's
// id in bits 32-47, its owner's FormID below (HandlePolicy::GetHandle, 0x9a1d40 on 1.6.1170).
constexpr std::size_t kVtQueueEvent = 0x24;
constexpr std::uint64_t kInventoryItem = 1ull << 48;

constexpr std::size_t kCameraRoot = 0x20;   // TESCamera::cameraRoot
constexpr std::size_t kWorldRotate = 0x7c;  // NiAVObject world rotation, row-major
constexpr float kLongestReach = 50000.0f;   // PlaceAtReticle's own limit (0x005df040)

// BSGeometry's effect shader property (VR's NiAVObject is larger), a shader property's material, an effect
// material's source texture (its CopyMembers, 0x14e9cf0), NiObject's reference count and its deleting slot.
constexpr std::size_t kGeometryEffect = 0x128;
constexpr std::size_t kGeometryEffectVr = 0x150;
constexpr std::size_t kShaderMaterial = 0x78;
constexpr std::size_t kSourceTexture = 0x58;
constexpr std::size_t kRefCount = 0x08;
constexpr std::size_t kVtDeleteThis = 1;

// An event with no arguments, as skse64's IFunctionArguments.
struct NoArguments {
    virtual ~NoArguments() = default;
    virtual bool Copy(void*) { return true; }
};

using QueueEventFn = void (*)(void* vm, std::uint64_t handle, void* const* name, NoArguments* args);
using LoadTextureFn = void (*)(const char* path, bool demand, void** texture, bool heightMap);
using Get3DFn = void* (*)(void* ref, bool firstPerson);
using ObjectByNameFn = void* (*)(void* object, void* const* name);
using AsGeometryFn = void* (*)(void* object);
using DeleteThisFn = void (*)(void* object);
using GetModelFn = const char* (*)(void* model);
using SetModelFn = void (*)(void* model, const char* path);

// The TESModel of a MISC and of a PROJ (both a bound object with a name before it), and its accessors.
constexpr std::size_t kFormModel = 0x40;
constexpr std::size_t kVtGetModel = 4;
constexpr std::size_t kVtSetModel = 5;

LoadTextureFn g_loadTexture = nullptr;

void** g_camera = nullptr;

// Where the screen's center meets the world within `reach`, as PlaceAtReticle (FalloutNV.exe 0x005df040) finds it:
// a projectile's ray from the camera that passes the player.
bool ReticlePoint(float reach, float* out) {
    void* camera = g_camera ? *g_camera : nullptr;
    void* root = camera ? At<void*>(camera, kCameraRoot) : nullptr;
    if (!root) return false;
    float from[3], step[3], fraction = 1.0f;
    reach = (std::min)(reach, kLongestReach);
    for (int i = 0; i < 3; ++i) {
        from[i] = At<float>(root, kWorldTranslate + 4 * i);
        step[i] = At<float>(root, kWorldRotate + 4 * (3 * i + 1)) * reach;
    }
    if (!ShotRay(from, step, &fraction)) return false;
    for (int i = 0; i < 3; ++i) out[i] = from[i] + step[i] * fraction;
    return true;
}

// Writes the point under the reticle into `marker`'s own position, for the script that placed it to read back; on
// a miss it stays where it is.
void AimMarker(void* marker, float reach) {
    float point[3] = {};
    const bool hit = ReticlePoint(reach, point);
    if (hit) std::memcpy(&At<float>(marker, ids::kOffRefPosition), point, sizeof(point));
    Log("guns: reticle within %.0f: %s (%.0f, %.0f, %.0f)", reach, hit ? "hit" : "nothing", point[0], point[1],
        point[2]);
}

void ReleaseTexture(void* texture) {
    if (texture && InterlockedDecrement(&At<long>(texture, kRefCount)) == 0) {
        VCall<DeleteThisFn>(texture, kVtDeleteThis)(texture);
    }
}

// Puts the texture at `path` on the effect-shaded shape `name` of the reference's 3D, in both views. The model's
// own material changes, as New Vegas's does (SwapTexture, 0x005cf860).
void SwapTexture(void* ref, const std::string& name, const std::string& path) {
    void* texture = nullptr;
    if (g_loadTexture) g_loadTexture(path.c_str(), true, &texture, false);
    const FixedString shape(name.c_str());
    int swapped = 0;
    for (const bool firstPerson : {false, true}) {
        void* root = texture ? VCall<Get3DFn>(ref, kVtGet3DFirstPerson)(ref, firstPerson) : nullptr;
        void* found = root ? VCall<ObjectByNameFn>(root, IsVr() ? kVtGetObjectByNameVr : kVtGetObjectByName)(
                                 root, &shape.ptr) : nullptr;
        void* geometry = found ? VCall<AsGeometryFn>(found, kVtAsGeometry)(found) : nullptr;
        void* shader = geometry ? At<void*>(geometry, IsVr() ? kGeometryEffectVr : kGeometryEffect) : nullptr;
        void* material = shader ? At<void*>(shader, kShaderMaterial) : nullptr;
        if (!material) continue;
        InterlockedIncrement(&At<long>(texture, kRefCount));
        ReleaseTexture(std::exchange(At<void*>(material, kSourceTexture), texture));
        ++swapped;
    }
    ReleaseTexture(texture);
    Log("guns: texture %s on %s: %d of 2 views", path.c_str(), name.c_str(), swapped);
}

// `spec` is "<shape>|<texture path>", the path with forward slashes: a Papyrus literal keeps a doubled backslash.
struct SwapTextureTask : TaskDelegate {
    std::uint32_t refId;
    std::string spec;
    SwapTextureTask(void* ref, const char* s) : refId(At<std::uint32_t>(ref, kFormID)), spec(s ? s : "") {
        std::replace(spec.begin(), spec.end(), '/', '\\');
    }
    void Run() override {
        const std::size_t bar = spec.find('|');
        void* ref = g_api.lookupForm(refId);
        if (ref && bar != std::string::npos) SwapTexture(ref, spec.substr(0, bar), spec.substr(bar + 1));
    }
    void Dispose() override { delete this; }
};

// Gives the held gun's projectile the model of `item`, for the rounds still to be fired.
struct ShotModelTask : TaskDelegate {
    std::uint32_t itemId;
    explicit ShotModelTask(void* item) : itemId(At<std::uint32_t>(item, kFormID)) {}
    void Run() override {
        void* item = g_api.lookupForm(itemId);
        void* shot = item ? PlayerGunProjectile() : nullptr;
        if (!shot) return;
        void* from = static_cast<char*>(item) + kFormModel;
        void* to = static_cast<char*>(shot) + kFormModel;
        const char* path = VCall<GetModelFn>(from, kVtGetModel)(from);
        VCall<SetModelFn>(to, kVtSetModel)(to, path);
        Log("guns: the next round is %s", path);
    }
    void Dispose() override { delete this; }
};

struct DetonateTask : TaskDelegate {
    std::uint32_t shooterId;
    explicit DetonateTask(void* s) : shooterId(At<std::uint32_t>(s, kFormID)) {}
    void Run() override {
        if (void* shooter = g_api.lookupForm(shooterId)) DetonateCharges(shooter);
    }
    void Dispose() override { delete this; }
};

class CommandSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender) return 0;
        if (_stricmp(event->eventName, "LegacyRuntimeDetonate") == 0) RunOnMainThread(new DetonateTask(event->sender));
        if (_stricmp(event->eventName, "LegacyRuntimeShotModel") == 0) RunOnMainThread(new ShotModelTask(event->sender));
        if (_stricmp(event->eventName, "LegacyRuntimeReticle") == 0) AimMarker(event->sender, event->numArg);
        if (_stricmp(event->eventName, "LegacyRuntimeSwapTexture") == 0) {
            RunOnMainThread(new SwapTextureTask(event->sender, event->strArg));
        }
        return 0;
    }
};

CommandSink g_sink;

}  // namespace

void InstallGunScripts(SKSEMessagingInterface* messaging) {
    g_loadTexture = reinterpret_cast<LoadTextureFn>(Resolve("BSShaderManager::GetTexture", ids::kLoadTexture, nullptr));
    g_camera = reinterpret_cast<void**>(Resolve("PlayerCamera singleton", ids::kPlayerCamera, nullptr));
    AddModEventSink(messaging, &g_sink, "gun scripts");
}

// Raises event `name` (no arguments) on the script of the item in one hand of `actor`.
static void RaiseOnHeld(void* actor, bool left, const FixedString& name) {
    std::uint32_t owner = 0;
    std::uint16_t id = 0;
    if (!g_api.vm || !condition::HeldIdentity(actor, left, &owner, &id)) return;
    NoArguments none;
    void* const* const event = &name.ptr;
    const std::uint64_t handle = kInventoryItem | static_cast<std::uint64_t>(id) << 32 | owner;
    VCall<QueueEventFn>(g_api.vm, kVtQueueEvent)(g_api.vm, handle, event, &none);
}

void RaiseOnFire(void* actor, bool left) {
    static const FixedString* const name = new FixedString("OnTES4Fire");
    RaiseOnHeld(actor, left, *name);
}

void RaiseOnReload(void* actor) {
    static const FixedString* const name = new FixedString("OnTES4Reload");
    RaiseOnHeld(actor, false, *name);
}

}  // namespace tesruntime
