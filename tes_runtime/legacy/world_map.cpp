// The world map inside Enderal. Enderal's ini and DLL set every map up as its
// own: a painting high over the land, seen straight from above, with every
// marker at the painting's height. A converted world is mapped as in Skyrim,
// from its land, or on a painting of its own that its `<plugin>.worldmap.json`
// describes and a global switches off. Decided each time the engine asks which
// world the map shows, which comes before it uses any of this.
// A switch between the two has the map prepared again, or its next opening has no trees and buildings.
// See: docs/commentary/enderal.md#world-map

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "menu_style.h"
#include "part.h"

namespace tesruntime {

namespace {

constexpr const char* kEnderal = "Enderal - Forgotten Stories.esm";

// Where the ini settings' list starts in their collection; a node is {Setting*, next}, a Setting's value is at
// +0x08 and its name at +0x10. A text setting's name starts with 's', or with 'S' once the value is the engine's to
// free.
constexpr std::size_t kSettingList = 0x118;
constexpr std::size_t kSettingValue = 0x08;
constexpr std::size_t kSettingName = 0x10;

// A world's own map camera (MNAM: lowest and highest view, first pitch) and the height its map offset (ONAM) adds.
constexpr std::size_t kWorldCamera = 0x198;
constexpr std::size_t kWorldMapHeight = 0x1b0;

struct Camera {
    float lowest, highest, pitch;
};

union Value {
    std::uint32_t number;
    float real;
    const char* text;
};

// A map setting Enderal changes: Skyrim's value of it, read from the exe, and the one this game started with.
struct MapSetting {
    const char* name;
    Value skyrim;
    void* setting = nullptr;
    Value enderal{};
    const char* enderalName = nullptr;
};

Value Number(std::uint32_t v) { Value out{}; out.number = v; return out; }
Value Real(float v) { Value out{}; out.real = v; return out; }
Value Text(const char* v) { Value out{}; out.text = v; return out; }

MapSetting g_settings[] = {
    {"uLockedObjectMapLOD:MapMenu", Number(16)},
    {"uLockedTerrainLOD:MapMenu", Number(32)},
    {"sWorldMapOverlayNormalTexture:MapMenu", Text("Data\\Textures\\Terrain\\WorldMapOverlay_n.dds")},
    {"sWorldMapOverlayNormalSnowTexture:MapMenu", Text("Data\\Textures\\Terrain\\WorldMapOverlaySnow_n.dds")},
    {"fWorldMapDepthBlurScale:MapMenu", Real(0.3f)},
    {"fMapWorldMaxPanSpeed:MapMenu", Real(75000.0f)},
    {"fMapWorldCursorMoveArea:MapMenu", Real(0.9f)},
    {"fMapWorldYawRange:MapMenu", Real(80.0f)},
    {"fMapWorldMinPitch:MapMenu", Real(15.0f)},
    {"fMapWorldMaxPitch:MapMenu", Real(75.0f)},
    {"fMapTransitionSpeed:MapMenu", Real(0.75f)},
};

// A converted world with a painting: the global that is not 0 while its land is shown instead, the painting's
// height and camera, and what the world's record has.
struct Painting {
    void* world;
    void* landInstead;
    float height;
    Camera camera;
    float ownHeight;
    Camera ownCamera;
};

enum class Map { kUnset, kEnderals, kPainting, kLand };

using MapWorldFn = void* (*)();
using ProjectFn = bool (*)(float* camera, void* port, float* point, float* x, float* y, float* z, float tolerance);
using CopyLodSettingsFn = void (*)();
using PrepareMapFn = void (*)();

constexpr int kTickMs = 250;

MapWorldFn g_mapWorld = nullptr;
ProjectFn g_project = nullptr;
ProjectFn g_projectFlat = nullptr;
CopyLodSettingsFn g_copyLodSettings = nullptr;
PrepareMapFn g_prepareMap = nullptr;
PrepareMapFn g_forgetMap = nullptr;

std::vector<Painting> g_paintings;
Map g_shown = Map::kUnset;
void* g_shownWorld = nullptr;
bool g_engine = false;

// Sets Skyrim's value of a setting, or Enderal's. Skyrim's texts are not the engine's to free, so their settings carry
// the plain name meanwhile.
void Write(const MapSetting& row, bool skyrim) {
    const Value& value = skyrim ? row.skyrim : row.enderal;
    if (row.name[0] == 's') {
        At<const char*>(row.setting, kSettingValue) = value.text;
        At<const char*>(row.setting, kSettingName) = skyrim ? row.name : row.enderalName;
    } else {
        At<std::uint32_t>(row.setting, kSettingValue) = value.number;
    }
}

// Finds each setting and keeps the value Enderal gave it. False when one is missing.
bool ReadSettings(std::uintptr_t collection) {
    void* owner = collection ? *reinterpret_cast<void**>(collection) : nullptr;
    if (!owner) return false;
    for (void** node = &At<void*>(owner, kSettingList); node; node = static_cast<void**>(node[1])) {
        const char* name = node[0] ? At<const char*>(node[0], kSettingName) : nullptr;
        for (MapSetting& row : g_settings) {
            if (!name || _stricmp(name, row.name) != 0) continue;
            row.setting = node[0];
            row.enderalName = name;
            row.enderal.text = At<const char*>(node[0], kSettingValue);
        }
    }
    for (const MapSetting& row : g_settings) {
        if (!row.setting) {
            Log("world map: the game has no setting %s", row.name);
            return false;
        }
    }
    return true;
}

Map MapOf(void* world) {
    for (const Painting& row : g_paintings) {
        if (row.world == world) return At<float>(row.landInstead, mw::ids::kOffGlobalValue) != 0.0f ? Map::kLand : Map::kPainting;
    }
    return ConvertedLand(world) ? Map::kLand : Map::kEnderals;
}

void Show(Map map) {
    g_shown = map;
    for (const MapSetting& row : g_settings) Write(row, map == Map::kLand);
    for (const Painting& row : g_paintings) {
        At<Camera>(row.world, kWorldCamera) = map == Map::kPainting ? row.camera : row.ownCamera;
        At<float>(row.world, kWorldMapHeight) = map == Map::kPainting ? row.height : row.ownHeight;
    }
    g_copyLodSettings();
    Log("world map: %s", map == Map::kLand ? "Skyrim's, from the land" : map == Map::kPainting ? "the world's painting"
                                                                                              : "Enderal's");
}

void* MapWorldHook() {
    void* world = g_mapWorld();
    const Map map = world ? MapOf(world) : g_shown;
    if (map != g_shown) Show(map);
    if (world) g_shownWorld = world;
    return world;
}

// Once the menu has switched the painting and the land, has the engine load the new one's tiles, which it does by itself
// only as a world loads. It asks for the map's world on the way, so the settings are the new map's by then.
void Tick() {
    if (!g_shownWorld || g_mapWorld() != g_shownWorld || MapOf(g_shownWorld) == g_shown) return;
    g_forgetMap();
    g_prepareMap();
}

// A marker's place on the screen. What stood here before is Enderal's, which puts the marker at the painting's height.
bool ProjectHook(float* camera, void* port, float* point, float* x, float* y, float* z, float tolerance) {
    return (g_shown == Map::kLand ? g_project : g_projectFlat)(camera, port, point, x, y, z, tolerance);
}

// Takes over the one call where the engine places a marker, from Enderal's DLL. VR's map places its markers another
// way, which that DLL leaves alone.
bool PatchMarkers() {
    if (IsVr()) return true;
    const std::uintptr_t markers = Resolve("map markers' update", mw::ids::kMapMarkersUpdate, nullptr);
    if (!markers) return false;
    const std::uintptr_t site = markers + (IsPreAe() ? mw::ids::kMapMarkersProjectSe : mw::ids::kMapMarkersProject);
    g_projectFlat = reinterpret_cast<ProjectFn>(CallTargetAt(site));
    return g_projectFlat && PatchCall(site, reinterpret_cast<void*>(&ProjectHook), "a map marker's place");
}

void ReadPainting(const std::string& name, const Json& doc) {
    void* world = FormFromRef(doc["world"].asString());
    void* global = FormFromRef(doc["land_global"].asString());
    if (!world || !global) {
        Log("world map: %s names no loaded world and global", name.c_str());
        return;
    }
    const float height = static_cast<float>(doc["height"].asNumber());
    const Camera camera{static_cast<float>(doc["lowest"].asNumber()), static_cast<float>(doc["highest"].asNumber()),
                        static_cast<float>(doc["pitch"].asNumber())};
    g_paintings.push_back({world, global, height, camera, At<float>(world, kWorldMapHeight),
                           At<Camera>(world, kWorldCamera)});
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type != SKSEMessagingInterface::kMessage_DataLoaded || !g_engine || !PluginLoaded(kEnderal)) return;
    g_mapWorld = reinterpret_cast<MapWorldFn>(Resolve("the map's world", mw::ids::kMapWorld, nullptr));
    g_project = reinterpret_cast<ProjectFn>(Resolve("NiCamera::WorldPtToScreenPt3", mw::ids::kWorldPtToScreen, nullptr));
    g_copyLodSettings = reinterpret_cast<CopyLodSettingsFn>(
        Resolve("terrain LOD settings copy", mw::ids::kCopyLodSettings, nullptr));
    g_prepareMap = reinterpret_cast<PrepareMapFn>(Resolve("the map's preparation", mw::ids::kPrepareMap, nullptr));
    g_forgetMap = reinterpret_cast<PrepareMapFn>(Resolve("the map's release", mw::ids::kForgetMap, nullptr));
    if (!g_mapWorld || !g_project || !g_copyLodSettings || !g_prepareMap || !g_forgetMap ||
        !ReadSettings(Resolve("ini settings", mw::ids::kIniSettings, nullptr))) {
        return;
    }
    if (!PatchMarkers()) {
        Log("world map: no call where the markers are placed; every map stays Enderal's");
        return;
    }
    ForEachSidecar("worldmap.json", ReadPainting);
    PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_mapWorld), reinterpret_cast<void*>(&MapWorldHook),
                  "the map's world");
    Log("world map: %zu painting(s)%s", g_paintings.size(),
        g_paintings.empty() || StartMainThreadTick(kTickMs, Tick) ? "" : "; no task interface, a switch shows bare land once");
}

}  // namespace

const Part& WorldMapPart() {
    static const Part part = [] {
        Part p;
        p.name = "World map";
        p.load = [](const PartStart& start) { g_engine = start.engine; };
        p.message = OnMessage;
        return p;
    }();
    return part;
}

}  // namespace tesruntime
