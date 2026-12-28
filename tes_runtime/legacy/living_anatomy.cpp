#include "living_anatomy.h"

#include <cstdint>
#include <cstdio>
#include <string>

#include "addresses.h"
#include "condition.h"
#include "custom_menu.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "perk_powers.h"
#include "ref_handle.h"

namespace tesruntime::mw {

namespace {

// The HUD's EnemyHealth, the same on 1.5.97, 1.6, 1.7 and VR: its movie, the last target's handle, and whether the
// next update writes the target's name. Its update is its second virtual.
constexpr std::size_t kMovie = 0x08, kTarget = 0x28, kNewTarget = 0x80;
constexpr std::size_t kUpdateSlot = 1;
constexpr const char* kClass = ".?AVEnemyHealth@@";

// The update reads the player's own target first: `mov edx, [rax + disp32]` near its start.
constexpr std::uint8_t kReadTarget[] = {0x8b, 0x90};
constexpr std::size_t kReadWithin = 0x80, kReadLength = 6;

#define ENEMY_NAME "_root.HUDMovieBaseInstance.EnemyHealth_mc.BracketsInstance.RolloverNameInstance"
constexpr const char* kName = ENEMY_NAME ".text";
constexpr const char* kLines = ENEMY_NAME ".multiline";
constexpr const char* kHeight = ENEMY_NAME "._height";
#undef ENEMY_NAME

constexpr int kHealth = 24;

using UpdateFn = void (*)(void* meter);
UpdateFn g_update = nullptr;
std::size_t g_playerTarget = 0;
// The name the engine wrote, the text written over it, and the movie made ready for a second line.
std::string g_name, g_text;
void* g_ready = nullptr;

std::size_t PlayerTargetOffset(std::uintptr_t update) {
    const auto* code = reinterpret_cast<const std::uint8_t*>(update);
    for (std::size_t i = 0; i + kReadLength < kReadWithin; ++i) {
        if (code[i] == kReadTarget[0] && code[i + 1] == kReadTarget[1]) {
            return *reinterpret_cast<const std::uint32_t*>(code + i + 2);
        }
    }
    return 0;
}

// The actor the meter is of; the caller releases it.
void* Shown(void* meter) {
    void* target = RefFromHandle(At<std::uint32_t>(gamecalls::PlayerRef(), g_playerTarget));
    return target ? target : RefFromHandle(At<std::uint32_t>(meter, kTarget));
}

// A second line needs the field to be twice as high.
void MakeRoom(void* view) {
    double height = 0.0;
    if (view == g_ready || !MovieGetNumber(view, kHeight, &height)) return;
    MovieSetNumber(view, kLines, 1.0);
    MovieSetNumber(view, kHeight, 2.0 * height);
    g_ready = view;
}

void Write(void* view, void* actor) {
    void* values = static_cast<char*>(actor) + ActorField(ids::kOffActorValueOwner);
    const float health = VCall<float (*)(void*, int)>(values, 1)(values, kHealth);
    const float threshold = condition::ShownThreshold(actor, gamecalls::EquippedWeapon(gamecalls::PlayerRef(), false));
    char line[64];
    std::snprintf(line, sizeof line, "\nHP:%d DT:%.2f", static_cast<int>(health), threshold);
    const std::string text = g_name + line;
    if (text == g_text) return;
    MakeRoom(view);
    MovieSetText(view, kName, text.c_str());
    g_text = text;
}

void UpdateHook(void* meter) {
    const bool pending = At<std::uint8_t>(meter, kNewTarget) != 0;
    g_update(meter);
    void* view = At<void*>(meter, kMovie);
    if (!view || !gamecalls::PlayerRef()) return;
    if (pending && !At<std::uint8_t>(meter, kNewTarget)) {
        g_text.clear();
        if (!MovieGetText(view, kName, &g_name)) g_name.clear();
    }
    if (g_name.empty() || !PlayerHasPower(PerkPower::LivingAnatomy)) return;
    void* actor = Shown(meter);
    if (!actor) return;
    if (gamecalls::IsActorRef(actor)) Write(view, actor);
    ReleaseRef(actor);
}

}  // namespace

void InstallLivingAnatomy() {
    const std::uintptr_t vtable = VtableNamed(kClass);
    const std::uintptr_t update = vtable ? reinterpret_cast<std::uintptr_t*>(vtable)[kUpdateSlot] : 0;
    g_playerTarget = update ? PlayerTargetOffset(update) : 0;
    if (g_playerTarget) {
        g_update = reinterpret_cast<UpdateFn>(PatchVtableSlot(reinterpret_cast<void**>(vtable), kUpdateSlot,
                                                              reinterpret_cast<void*>(&UpdateHook), "EnemyHealth update"));
    }
    Log("perks: Living Anatomy %s", g_update ? "installed" : "NOT installed");
}

}  // namespace tesruntime::mw
