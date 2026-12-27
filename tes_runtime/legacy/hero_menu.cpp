#include "hero_menu.h"

#include <cstddef>
#include <cstdint>
#include <cstring>

#include "addresses.h"
#include "hook.h"
#include "menu.h"
#include "redguard_rope_prompt.h"

namespace tesruntime::mw {

namespace {

constexpr const char* kCustomMenu = "CustomMenu";
constexpr const char* kHeroClip = "_root.heromenu_mc._x";

// MenuControls' ProcessEvent slot and an InputEvent's fields, the same on every build.
using InputFn = std::int32_t (*)(void* controls, void* const* events, void* source);
constexpr std::size_t kProcessEvent = 1;
constexpr std::size_t kOffEventType = 0xc, kOffEventNext = 0x10, kOffUserEvent = 0x18;
constexpr const char* kClosingControls[] = {"Cancel", "Quick Stats"};

InputFn g_input = nullptr;
bool (*g_covered)() = nullptr;
void (*g_close)() = nullptr;

bool Closes(const char* control) {
    for (const char* name : kClosingControls) {
        if (control && _stricmp(control, name) == 0) return true;
    }
    return false;
}

// Whether `events` holds a button of the closing controls going down.
bool ClosingPress(void* const* events) {
    for (void* event = events ? *events : nullptr; event; event = At<void*>(event, kOffEventNext)) {
        if (At<std::uint32_t>(event, kOffEventType) != 0) continue;
        if (!Closes(At<const char*>(event, kOffUserEvent))) continue;
        const std::size_t value = redguard::ButtonValueOffset();
        if (At<float>(event, value) > 0.0f && At<float>(event, value + sizeof(float)) == 0.0f) return true;
    }
    return false;
}

std::int32_t InputHook(void* controls, void* const* events, void* source) {
    if (g_covered() && HeroMenuOpen() && ClosingPress(events)) {
        g_close();
        return 0;
    }
    return g_input(controls, events, source);
}

}  // namespace

bool HeroMenuOpen() {
    void* view = nullptr;
    double x = 0;
    return EngineMenuOpen(kCustomMenu) && EngineMenuObject(kCustomMenu, &view) && view &&
           MovieGetNumber(view, kHeroClip, &x);
}

void GuardHeroMenu(bool (*covered)(), void (*close)()) {
    static bool tried = false;
    if (tried) return;
    tried = true;
    void** vtable = reinterpret_cast<void**>(VtableNamed(".?AVMenuControls@@"));
    if (!vtable) return;
    g_covered = covered;
    g_close = close;
    g_input = reinterpret_cast<InputFn>(vtable[kProcessEvent]);
    PatchVtableSlot(vtable, kProcessEvent, reinterpret_cast<void*>(&InputHook), "MenuControls input (Hero Menu)");
}

}  // namespace tesruntime::mw
