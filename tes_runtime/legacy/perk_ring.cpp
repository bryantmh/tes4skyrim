#include "perk_ring.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <string>

#include "addresses.h"
#include "custom_menu.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime::mw {

namespace {

// StatsMenu: its movie, whether a tree is entered, the tree in front, and what each tree's picture does (0x10 apart).
constexpr std::size_t kMovie = 0x10, kEntered = 0x1b8, kInFront = 0x1c0, kPicture = 0xa0;
constexpr int kStays = 0, kFadesOut = 2;
constexpr int kSkyrimTrees = 18;
constexpr float kDegrees = -57.29578f;

// The movie's class of the names, whose SetAngle knows eighteen of them only; the names; and their function kept.
constexpr const char* kNamesClass = "_global.AnimatedSkillText.prototype";
constexpr const char* kSetAngle = "SetAngle";
constexpr const char* kKept = "LegacySetAngle";
constexpr const char* kName = "_root.StatsMenuBaseInstance.AnimatingSkillTextInstance.SkillText";

// The names' places, by the number of trees and the width of the screen.
constexpr double kMiddle = 640, kLeastSpace = 140, kLeastMiddleSpace = 90, kMiddleShare = 0.75, kEdge = 0.1;
constexpr double kFrontScale = 75, kFrontBar = 30;

// Custom Skills Framework, when a player has it for other mods: it patches the turning speed itself.
constexpr const char* kFramework = "CustomSkills.dll";

using TurnFn = void (*)(void* menu, float by);
using InFrontFn = void (*)(void* menu);
using AngleFn = float (*)(void* menu);
using CardFn = void (*)(void* menu);
using SoundFn = void (*)(const char* name);

TurnFn g_turn = nullptr;
InFrontFn g_inFront = nullptr;
AngleFn g_angle = nullptr;
CardFn g_card = nullptr;
SoundFn g_sound = nullptr;
float* g_slowness = nullptr;
int g_trees = 0;

// ------------------------------------------------------------- the names

// Where name `index` is from the one in front, the short way round.
int Offset(int index, int front, double past) {
    const double half = g_trees / 2.0;
    int offset = index - front;
    if (offset - past > half + kEdge) offset -= g_trees;
    else if (offset - past <= -half + kEdge) offset += g_trees;
    return offset;
}

double Place(int offset, double space, double middleSpace) {
    return kMiddle + offset * space + (offset > 0 ? middleSpace : offset < 0 ? -middleSpace : 0);
}

void PlaceNames(void* view, double degrees) {
    const double at = degrees * g_trees / 360.0;
    const int front = static_cast<int>(std::floor(at));
    const double past = at - front;
    const double space = std::max(kLeastSpace, kMiddle / (g_trees / 2.0 + kMiddleShare));
    const double middleSpace = std::max(kLeastMiddleSpace, space * kMiddleShare);
    for (int i = 0; i < kSkyrimTrees; ++i) {
        const std::string name = kName + std::to_string(i);
        MovieSetNumber(view, (name + "._visible").c_str(), i < g_trees ? 1 : 0);
        if (i >= g_trees) continue;
        const int offset = Offset(i, front, past);
        const double from = Place(offset - 1, space, middleSpace), to = Place(offset, space, middleSpace);
        const double share = offset == 0 ? 1.0 - past : offset == 1 ? past : 0.0;
        MovieSetNumber(view, (name + "._x").c_str(), from + (to - from) * (1.0 - past));
        MovieSetNumber(view, (name + "._xscale").c_str(), 100 + share * kFrontScale);
        MovieSetNumber(view, (name + "._yscale").c_str(), 100 + share * kFrontScale);
        MovieSetNumber(view, (name + ".ShortBar._yscale").c_str(), 100 - share * kFrontBar);
    }
}

class SetAngle : public GFxFunctionHandler {
public:
    SetAngle() { refCount = 1 << 30; }
    void Invoke(GFxFunctionArgs* args) override {
        if (g_trees) PlaceNames(args->movie, MovieArgNumber(args, 0, 0.0));
    }
};
SetAngle g_setAngle;

// ------------------------------------------------------------- the turning

// The engine divides by its slowness, set for trees 20 degrees apart. One tree does not turn, and its picture does
// not fade for a turn.
void Turn(void* menu, float by) {
    if (!g_trees) return g_turn(menu, by);
    int& picture = At<int>(menu, kPicture);
    if (g_trees == 1 && picture == kFadesOut && At<int>(menu, kEntered) == 0) picture = kStays;
    if (void* view = At<void*>(menu, kMovie)) MovieWrapMethod(view, kNamesClass, kSetAngle, kKept, &g_setAngle);
    const float kept = *g_slowness;
    if (!SkillsFrameworkLoaded()) *g_slowness = kept * static_cast<float>(g_trees) / kSkyrimTrees;
    g_turn(menu, g_trees > 1 ? by : 0.0f);
    *g_slowness = kept;
}

void InFront(void* menu) {
    if (!g_trees) return g_inFront(menu);
    const float turned = std::fmod(std::fmod(g_angle(menu) * kDegrees, 360.0f) + 360.0f, 360.0f);
    const int tree = static_cast<int>(turned * static_cast<float>(g_trees) / 360.0f + 0.5f) % g_trees;
    if (tree == At<int>(menu, kInFront)) return;
    const bool inRing = At<int>(menu, kEntered) == 0;
    if (inRing) g_sound("UIMenuFocus");
    At<int>(menu, kInFront) = tree;
    if (inRing) g_card(menu);
}

}  // namespace

bool SkillsFrameworkLoaded() { return GetModuleHandleA(kFramework) != nullptr; }

bool InstallPerkRing() {
    g_turn = reinterpret_cast<TurnFn>(Resolve("StatsMenu::RotateSkills", ids::kPerksTurn, nullptr));
    g_inFront = reinterpret_cast<InFrontFn>(Resolve("StatsMenu::UpdateCurrentSkill", ids::kPerksInFront, nullptr));
    g_angle = reinterpret_cast<AngleFn>(Resolve("StatsMenu's angle", ids::kPerksAngle, nullptr));
    g_card = reinterpret_cast<CardFn>(Resolve("StatsMenu description card", ids::kPerksDescriptionCard, nullptr));
    g_sound = reinterpret_cast<SoundFn>(Resolve("PlayUISound", ids::kPlayMenuSound, nullptr));
    g_slowness = reinterpret_cast<float*>(Resolve("StatsMenu's slowness", ids::kPerksTurnSlowness, nullptr));
    if (!g_turn || !g_inFront || !g_angle || !g_card || !g_sound || !g_slowness) return false;
    return PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_turn), reinterpret_cast<void*>(&Turn), "the ring's turn") > 0 &&
           PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_inFront), reinterpret_cast<void*>(&InFront),
                         "the tree in front") > 0;
}

void SetPerkRing(int trees) { g_trees = trees; }

}  // namespace tesruntime::mw
