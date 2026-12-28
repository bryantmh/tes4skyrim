#include "perk_tiles.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <vector>

#include "addresses.h"
#include "custom_menu.h"
#include "engine.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "main_tick.h"
#include "own_level_tree.h"
#include "perk_calls.h"
#include "perk_trees.h"
#include "sever.h"

namespace tesruntime::mw {

namespace {

constexpr int kTickMs = 16;
constexpr float kLongestStep = 0.1f;

// The menu's three model names, one after the other in its writable data: the sky, the star, the line.
constexpr const char* kModels[] = {"Interface/INTPerkSkydome.nif", "Interface/INTPerkStars01.nif",
                                   "Interface/INTPerkLine01.nif"};
constexpr const char* kOurStar = "Interface/LegacyPerks/star.nif";
constexpr const char* kOurLine = "Interface/LegacyPerks/line.nif";
constexpr int kSky = 0, kStar = 1, kLine = 2;

// StatsMenu: whether a tree is entered, the tree turned to, the node chosen in it, and every node (a BSTArray).
// Read by the menu's own node search, at the same places on 1.5.97, 1.6.1170 and 1.7.104 (0x8c7920, 0x967ef0,
// 0x97f250) and on VR (0x8f3b70, 0x8f38a0).
struct MenuLayout {
    std::size_t entered, tree, chosen, nodes, count;
};
constexpr MenuLayout kMenuFlat{0x1b8, 0x1c0, 0x1c8, 0x2c0, 0x2d0};
constexpr MenuLayout kMenuVr{0x240, 0x248, 0x250, 0x278, 0x288};

// StatsNode: 0 for a perk's star, the perk's number in its tree (from 1), the star's 3D and the tree's.
constexpr std::size_t kNodeKind = 0x40, kNodeNumber = 0x48, kNodeStar = 0x50, kNodeTree = 0x58;
constexpr std::uint32_t kMostNodes = 512;

constexpr std::size_t kObjectName = 0x10, kParent = 0x30, kLocalX = 0x6c, kLocalY = 0x70, kLocalHeight = 0x74, kLocalScale = 0x78;
constexpr std::size_t kLocalPlace = kLocalX, kWorldTurn = 0x7c, kWorldScale = 0xac;
constexpr std::size_t kMaterialUvOffset = 0x0c;
constexpr std::size_t kVtSetAlpha = 0x31;
constexpr int kAtlasSide = 8;

// A star stands at 5.0 + 4.84 per unit of its tree's height; from the ring of skills it is seen 1 + .165 per unit
// farther off, so a tile there is that much larger, and kRingSize times what it is inside the tree.
constexpr float kFloor = 5.0f, kPerHeight = 4.84f, kPerspective = 0.165f, kRingSize = 2.0f;
// Inside the tree the chosen tile fits between its name and its description, and the others clear their own names.
constexpr float kChosenSize = 0.49f, kChosenRaise = 0.2f, kInTreeSize = 0.74f;

constexpr float kOpenSeconds = 0.45f, kEnterSeconds = 1.0f, kFrameSeconds = 0.18f;
constexpr float kPulseSeconds = 1.4f;
// Where the menu writes skill <n>'s name, in its movie's units: the names slide as the ring turns.
constexpr const char* kNamePlace = "_root.StatsMenuBaseInstance.AnimatingSkillTextInstance.SkillText%d._x";
constexpr const char* kNamesFade = "_root.StatsMenuBaseInstance._alpha";
constexpr float kMiddle = 640.0f;
// The least the names beside the chosen one stand from it, and the glass's units to one of the movie's.
constexpr float kNextName = 230.0f, kSheetScale = 4.16f;
// The camera is still far off in this first share of the way into a tree, so the tiles keep the ring's size.
constexpr float kFlight = 0.4f;
constexpr float kSignLight = 0.55f;
// The glass as it stands round VR's ring of skills, in the world's size, and the node the player looks from there.
constexpr float kGlassSizeVr = 2.0f;
constexpr const char* kEyesVr = "StatsModel Follow";
// How much later than the root each unit of height unfolds, as a share of the tree's opening.
constexpr float kUnfoldLag = 0.13f, kLongestLag = 0.65f;

using SetAlphaFn = void (*)(void* shader, float alpha);
using SetMaterialFn = void (*)(void* shader, void* material, bool own);

struct Tile {
    void* node = nullptr;   // the StatsNode
    void* star = nullptr;
    void* size = nullptr;
    void* frame = nullptr;  // its shader
    float height = 0;
    float framed = 0;
    int links = 0;          // children of the star already looked at
    std::size_t tree = 0;   // of g_trees
};

struct Tree {
    void* point = nullptr;
    void* sign = nullptr;   // the skill's picture, beside the chosen tree
    int number = 0;
    float open = 0;
};

const char** g_models = nullptr;
SetMaterialFn g_setMaterial = nullptr;
std::string g_menu;
void* g_live = nullptr;
std::uint32_t g_seen = 0;
std::vector<Tile> g_tiles;
std::vector<Tree> g_trees;
void* g_view = nullptr;   // the menu's movie
void* g_glassShape = nullptr;
void* g_eyes = nullptr;   // in VR
void* g_glass[3] = {};    // the shaders of the glass, its shade and its scan lines
float g_lit = 0;          // how much of Unarmored's sky the glass covers
float g_openSky = 1;      // how much Unarmored is turned to
bool g_ring = true;       // whether the ring of skills turns, not the way into a tree or out of it
float g_entered = 0, g_pulse = 0;
long long g_last = 0;

// ------------------------------------------------------------- the menu's models

// The three names' place: a writable run of pointers to those very strings.
const char** FindModels() {
    const auto* image = reinterpret_cast<const char*>(GetModuleHandleW(nullptr));
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(
        image + reinterpret_cast<const IMAGE_DOS_HEADER*>(image)->e_lfanew);
    const std::size_t size = nt->OptionalHeader.SizeOfImage;
    const std::size_t length = std::strlen(kModels[0]) + 1;
    std::uintptr_t sky = 0;
    for (std::size_t i = 0; i + length < size && !sky; i += 8) {
        if (std::memcmp(image + i, kModels[0], length) == 0) sky = reinterpret_cast<std::uintptr_t>(image + i);
    }
    const IMAGE_SECTION_HEADER* section = IMAGE_FIRST_SECTION(nt);
    for (int s = 0; sky && s < nt->FileHeader.NumberOfSections; ++s, ++section) {
        if (!(section->Characteristics & IMAGE_SCN_MEM_WRITE)) continue;
        auto* at = reinterpret_cast<std::uintptr_t*>(const_cast<char*>(image) + section->VirtualAddress);
        const std::size_t words = section->Misc.VirtualSize / sizeof(*at);
        for (std::size_t i = 0; i + 2 < words; ++i) {
            if (at[i] != sky) continue;
            auto** names = reinterpret_cast<const char**>(at + i);
            if (std::strcmp(names[kStar], kModels[kStar]) == 0 && std::strcmp(names[kLine], kModels[kLine]) == 0) {
                return names;
            }
        }
    }
    return nullptr;
}

// ------------------------------------------------------------- one star

float Eased(float t) { return t * t * (3.0f - 2.0f * t); }

float Toward(float from, float to, float step) {
    return from < to ? std::min(to, from + step) : std::max(to, from - step);
}

void* ShaderNamed(void* root, const char* name) {
    void* shape = root ? FindNode(root, name) : nullptr;
    return shape ? GeometryEffect(shape) : nullptr;
}

void Light(void* shader, float alpha) {
    if (shader) VCall<SetAlphaFn>(shader, kVtSetAlpha)(shader, alpha);
}

// The tiles' frames, all alike, share one material until each has its own; only then is one lit alone.
void* OwnLight(void* shader) {
    void* material = shader ? At<void*>(shader, kShaderMaterial) : nullptr;
    if (material && g_setMaterial) g_setMaterial(shader, material, true);
    return shader;
}

std::string Numbered(const char* name, int number) {
    char text[16];
    std::snprintf(text, sizeof(text), "%s%02d", name, number);
    return text;
}

// The number a `Point<nn>` node ends in, or -1.
int TreeNumber(void* point) {
    const char* name = At<const char*>(point, kObjectName);
    constexpr const char* kPoint = "Point";
    return name && std::strncmp(name, kPoint, std::strlen(kPoint)) == 0 ? std::atoi(name + std::strlen(kPoint)) : -1;
}

// The sky's root: the nearest node above a tree's that holds the glass.
void* SkyOf(void* point) {
    void* at = point;
    while (at && !FindNode(at, "GlassLines")) at = At<void*>(at, kParent);
    return at;
}

void* NodeAbove(void* node, const char* wanted) {
    for (; node; node = At<void*>(node, kParent)) {
        const char* name = At<const char*>(node, kObjectName);
        if (name && std::strcmp(name, wanted) == 0) break;
    }
    return node;
}

std::size_t TreeOf(void* point, int number) {
    for (std::size_t i = 0; i < g_trees.size(); ++i) {
        if (g_trees[i].number == number) return i;
    }
    void* sky = SkyOf(point);
    if (sky && !g_glass[0]) {
        g_glassShape = FindNode(sky, "Glass");
        g_eyes = IsVr() ? NodeAbove(sky, kEyesVr) : nullptr;
        g_glass[0] = ShaderNamed(sky, "Glass");
        g_glass[1] = ShaderNamed(sky, "GlassShade");
        g_glass[2] = ShaderNamed(sky, "GlassLines");
    }
    g_trees.push_back({point, sky ? FindNode(sky, Numbered("Sign", number).c_str()) : nullptr, number});
    return g_trees.size() - 1;
}

// Moves the tile's picture to `cell` of the atlas, in both of the material's copies of its offset.
void ShowPicture(void* star, int cell) {
    void* shader = ShaderNamed(star, "TilePicture:0");
    void* material = shader ? At<void*>(shader, kShaderMaterial) : nullptr;
    if (!material) return;
    auto* offset = &At<float>(material, kMaterialUvOffset);
    for (int copy = 0; copy < 2; ++copy) {
        offset[copy * 2] = static_cast<float>(cell % kAtlasSide) / kAtlasSide;
        offset[copy * 2 + 1] = static_cast<float>(cell / kAtlasSide) / kAtlasSide;
    }
}

// The picture for a man or a woman, as the player is, where they differ.
int CellForPlayer(int cell) {
    for (const auto& [star, sexed] : SexedPerks()) {
        if (sexed.cells[0] == cell) return sexed.cells[PlayerIsWoman() ? 1 : 0];
    }
    return cell;
}

// VR turns its stars' far side to the player, so there a tile's layers stand in the opposite order.
void TurnLayers(void* size) {
    void* tile = FindNode(size, "Tile");
    void** layers = tile ? NodeChildren(tile) : nullptr;
    for (int i = 0; layers && i < NodeChildCount(tile); ++i) {
        if (layers[i]) At<float>(layers[i], kLocalHeight) *= -1.0f;
    }
}

// Makes a tile of a new node when it is a perk of a Fallout tree.
void Dress(void* node) {
    void* star = At<void*>(node, kNodeStar);
    void* point = At<void*>(node, kNodeTree);
    if (At<std::uint32_t>(node, kNodeKind) != 0 || !star || !point) return;
    const int number = TreeNumber(point);
    const std::vector<int>* cells = PerkCells(g_menu, number);
    const std::size_t perk = At<std::uint32_t>(node, kNodeNumber) - 1;
    void* size = cells && perk < cells->size() ? FindNode(star, "TileSize") : nullptr;
    if (!size) return;
    for (const char* part : {"Plane01", "Glow", "Glow01"}) {
        if (void* old = FindNode(star, part)) SetNodeHidden(old, true);
    }
    ShowPicture(star, CellForPlayer((*cells)[perk]));
    if (IsVr()) TurnLayers(size);
    SetNodeHidden(size, false);
    const float height = (At<float>(star, kLocalHeight) - kFloor) / kPerHeight;
    g_tiles.push_back({node, star, size, OwnLight(ShaderNamed(star, "TileFrame:0")), height, 0.0f, 0, TreeOf(point, number)});
}

// The lines a star has been given since it was last looked at become wires.
void DressLinks(Tile& tile) {
    const int count = NodeChildCount(tile.star);
    void** children = NodeChildren(tile.star);
    for (; tile.links < count; ++tile.links) {
        void* child = children[tile.links];
        void* wire = child ? FindNode(child, "Wire:0") : nullptr;
        if (!wire) continue;
        if (void* line = FindNode(child, "Plane05:0")) SetNodeHidden(line, true);
        SetNodeHidden(wire, false);
    }
}

// ------------------------------------------------------------- every frame

// How far to the right of the middle skill `number`'s name stands. VR's names stand still, each under its own tree.
float NameAside(int number) {
    if (IsVr()) return 0.0f;
    char path[96];
    std::snprintf(path, sizeof(path), kNamePlace, number);
    double x = kMiddle;
    MovieGetNumber(g_view, path, &x);
    return static_cast<float>(x) - kMiddle;
}

// 0 for a name in the middle, 1 for one as far off as the next.
float Aside(float x) { return Eased(std::min(1.0f, std::fabs(x) / kNextName)); }

float FadedIn() {
    double alpha = 100.0;
    MovieGetNumber(g_view, kNamesFade, &alpha);
    return static_cast<float>(alpha) / 100.0f;
}

// Keeps a tree's sign over its name; the one turned to has its tiles instead.
void MoveSign(const Tree& tree) {
    if (!tree.sign) return;
    const float x = NameAside(tree.number);
    At<float>(tree.sign, kLocalX) = x * kSheetScale;
    Light(GeometryEffect(tree.sign), kSignLight * Aside(x) * g_lit * FadedIn() * (1.0f - Eased(g_entered)));
}

// A tree is only its skill's sign until it is turned to, then unfolds from its root. In VR, where the player stands
// among them and looks around, every tree is open, and no sign shows on the sheet that follows the view.
void MoveTree(Tree& tree, int turnedTo, float seconds) {
    tree.open = Toward(tree.open, IsVr() || tree.number == turnedTo ? 1.0f : 0.0f, seconds / kOpenSeconds);
    SetNodeHidden(tree.point, tree.open <= 0.0f);
    MoveSign(tree);
}

void MoveTile(Tile& tile, void* chosen, float seconds) {
    DressLinks(tile);
    const float lag = std::min(kLongestLag, kUnfoldLag * tile.height);
    const float unfolded = std::clamp((g_trees[tile.tree].open - lag) / (1.0f - lag), 0.0f, 1.0f);
    const float ring = kRingSize * (1.0f + kPerspective * tile.height);
    tile.framed = Toward(tile.framed, tile.node == chosen && g_entered > 0.5f ? 1.0f : 0.0f, seconds / kFrameSeconds);
    const float inTree = kInTreeSize + (kChosenSize - kInTreeSize) * Eased(tile.framed);
    At<float>(tile.size, kLocalScale) =
        std::max(0.001f, Eased(unfolded) * (ring + (inTree - ring) * Eased(std::clamp((g_entered - kFlight) / (1.0f - kFlight), 0.0f, 1.0f))));
    At<float>(tile.size, kLocalY) = kChosenRaise * Eased(tile.framed);
    Light(tile.frame, tile.framed * (0.8f + 0.2f * std::cos(g_pulse / kPulseSeconds * 6.2831853f)));
}

// VR enters a tree by swelling the whole sky and moving it past the player, which would take the glass beyond what a
// room shows. It stays round the player at one size instead.
void HoldGlass() {
    void* sky = g_glassShape && g_eyes ? At<void*>(g_glassShape, kParent) : nullptr;
    const float scale = sky ? At<float>(sky, kWorldScale) : 0.0f;
    if (scale <= 0.0f) return;
    const auto* turn = &At<float>(sky, kWorldTurn);
    const auto* from = &At<float>(sky, kWorldTranslate);
    const auto* to = &At<float>(g_eyes, kWorldTranslate);
    auto* place = &At<float>(g_glassShape, kLocalPlace);
    for (int axis = 0; axis < 3; ++axis) {
        place[axis] = 0.0f;
        for (int i = 0; i < 3; ++i) place[axis] += turn[i * 3 + axis] * (to[i] - from[i]) / scale;
    }
    At<float>(g_glassShape, kLocalScale) = kGlassSizeVr / scale;
}

// Unarmored, the first tree where Morrowind is played, stands under an open sky, which the glass covers as the ring
// turns away from it. The names move on the way into a tree too, and in VR they stand still: there only the tree counts.
void MoveGlass() {
    const bool byName = g_ring && g_entered <= 0.0f && !IsVr();
    g_lit = PerkCells(g_menu, 0) ? 1.0f : byName ? Aside(NameAside(0)) : 1.0f - Eased(g_openSky);
    for (void* layer : g_glass) Light(layer, g_lit);
    if (IsVr()) HoldGlass();
}

void Forget() {
    std::fill(std::begin(g_glass), std::end(g_glass), nullptr);
    g_glassShape = g_eyes = nullptr;
    g_tiles.clear();
    g_trees.clear();
    g_live = nullptr;
    g_seen = 0;
    g_entered = 0;
}

// The tree of the player's own level, which stands last of Fallout's.
int OwnLevelTree() {
    int last = 1;
    while (PerkCells(g_menu, last + 1)) ++last;
    return last;
}

void Tick() {
    if (g_menu.empty()) return;
    void* menu = EngineMenuObject(ids::kPerksMenu, &g_view);
    const float seconds = SecondsSince(&g_last, kLongestStep);
    if (menu != g_live) {
        Forget();
        g_live = menu;
    }
    if (!menu) return;
    const MenuLayout& at = IsVr() ? kMenuVr : kMenuFlat;
    const std::uint32_t count = At<std::uint32_t>(menu, at.count);
    void** nodes = At<void**>(menu, at.nodes);
    if (!nodes || count > kMostNodes) return;
    for (; g_seen < count; ++g_seen) Dress(nodes[g_seen]);
    if (g_tiles.empty()) return;
    g_pulse = std::fmod(g_pulse + seconds, kPulseSeconds);
    g_entered = Toward(g_entered, At<std::uint32_t>(menu, at.entered) == 1 ? 1.0f : 0.0f, seconds / kEnterSeconds);
    g_openSky = Toward(g_openSky, At<int>(menu, at.tree) == 0 ? 1.0f : 0.0f, seconds / kOpenSeconds);
    g_ring = At<std::uint32_t>(menu, at.entered) == 0;
    MoveGlass();
    for (Tree& tree : g_trees) MoveTree(tree, At<int>(menu, at.tree), seconds);
    const int own = OwnLevelTree();
    NameOwnLevelTree(own, At<std::uint32_t>(menu, at.entered) == 1 && At<int>(menu, at.tree) == own);
    void* chosen = At<void*>(menu, at.chosen);
    for (Tile& tile : g_tiles) MoveTile(tile, chosen, seconds);
}

}  // namespace

bool InstallPerkTiles() {
    g_models = FindModels();
    g_setMaterial = reinterpret_cast<SetMaterialFn>(Resolve("SetShaderMaterial", ids::kSetShaderMaterial, nullptr));
    const bool on = g_models && CanPostToMainThread() && StartTick(PostToUiThread, kTickMs, Tick);
    if (!on) g_models = nullptr;
    Log("perks: Fallout's tiles %s", on ? "ready" : "MISSING; its trees stay stars");
    return on;
}

void UsePerkTiles(const std::string& menu) {
    if (!g_models) return;
    const bool ours = HasPerkCells(menu);
    g_models[kStar] = ours ? kOurStar : kModels[kStar];
    g_models[kLine] = ours ? kOurLine : kModels[kLine];
    g_menu = ours ? menu : std::string();
    Forget();
}

void UsePerkSky(const std::string& model) {
    static std::string kept;
    if (!g_models) return;
    kept = model;
    g_models[kSky] = kept.empty() ? kModels[kSky] : kept.c_str();
}

void ForgetPerkMenu() { Forget(); }

}  // namespace tesruntime::mw
