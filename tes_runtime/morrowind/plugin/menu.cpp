#include "menu.h"

#include <windows.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "addresses.h"
#include "ids.h"
#include "log.h"

namespace tesruntime::mw {

// The name it registers under. New, so it collides with nothing: the engine's
// own dialogue menu is "Dialogue Menu", with a space.
CustomMenu& DialogueMenu() {
    static CustomMenu menu("MorrowindDialogueMenu", "morrowind_dialogue");
    return menu;
}

bool InstallMenu() { return DialogueMenu().Install(); }
void OpenMenu() { DialogueMenu().Open(); }
void CloseMenu() { DialogueMenu().Close(); }

void SetMenuText(const char* variable, const char* text) {
    DialogueMenu().SetText(variable, text);
}

void SetMenuNumber(const char* path, double value) {
    DialogueMenu().SetNumber(path, value);
}

bool GetMenuNumber(const char* path, double* out) {
    return DialogueMenu().GetNumber(path, out);
}

bool InvokeMenuNumber(const char* path, const double* args, std::size_t count,
                      double* result) {
    return DialogueMenu().InvokeNumber(path, args, count, result);
}

void SetMenuInput(const MenuInput& input) { DialogueMenu().SetInput(input); }
bool MenuInstalled() { return DialogueMenu().Installed(); }
const char* MenuName() { return DialogueMenu().Name(); }

namespace {

// What Windows calls DirectInput scan code `scan`, as the player's keyboard labels it.
std::string KeyboardKeyName(std::uint32_t scan) {
    char name[64] = {0};
    const LONG key = static_cast<LONG>((scan & 0x7F) << 16 | (scan & 0x80 ? 1u << 24 : 0u));
    return GetKeyNameTextA(key, name, sizeof(name)) > 0 ? name : "None";
}

std::string MouseButtonName(std::uint32_t button) {
    static const char* kNames[] = {"Left Mouse Button", "Right Mouse Button", "Middle Mouse Button"};
    return button < 3 ? kNames[button] : "Mouse Button " + std::to_string(button + 1);
}

}  // namespace

std::string BoundKeyName(const char* userEvent) {
    void** slot = ControlMapSlot();
    void* map = slot ? *slot : nullptr;
    char* context = map ? At<char*>(map, ids::kOffControlMapGameplay) : nullptr;
    for (std::size_t device = 0; context && device < 2; ++device) {
        char* array = context + device * ids::kControlArraySize;
        char* entries = At<char*>(array, 0);
        const auto count = At<std::uint32_t>(array, ids::kOffControlArrayCount);
        for (std::uint32_t i = 0; entries && i < count; ++i) {
            char* entry = entries + std::size_t{i} * ids::kControlMappingSize;
            const char* name = At<const char*>(entry, 0);
            const auto key = At<std::uint32_t>(entry, ids::kOffControlMappingKey);
            if (!name || _stricmp(name, userEvent) != 0 || key == ids::kControlUnbound) continue;
            return device == 0 ? KeyboardKeyName(key) : MouseButtonName(key);
        }
    }
    return "None";
}


namespace {

// How long a requested menu may take to open before it is given up on, so
// one the engine refuses cannot hold the scripts forever.
constexpr ULONGLONG kOpeningPatienceMs = 5000;

std::mutex g_openingMutex;
// Each menu asked to open and not yet open, with the tick count it was asked at.
std::map<std::string, ULONGLONG> g_opening;

// How long a held menu waits for the move's loading screen to show, and how
// long it may wait in all.
constexpr ULONGLONG kLoadShowMs = 1000;
constexpr ULONGLONG kHoldLimitMs = 20000;
constexpr const char* kLoadingMenu = "Loading Menu";

std::mutex g_holdMutex;
// When the player's move was asked for (0: none in flight), whether its
// loading screen has shown, and the menus waiting for it to land.
ULONGLONG g_holdSince = 0;
bool g_loadShown = false;
std::vector<CustomMenu*> g_held;

bool HoldOpen(CustomMenu* menu) {
    const std::lock_guard<std::mutex> lock(g_holdMutex);
    if (!g_holdSince) return false;
    if (std::find(g_held.begin(), g_held.end(), menu) == g_held.end()) g_held.push_back(menu);
    return true;
}

// Every window's open passes here: one asked during a player's move waits for
// it to land, and a pausing one counts as opening until the engine shows it.
bool GateOpen(CustomMenu* menu) {
    if (HoldOpen(menu)) {
        Log("menu: '%s' waits for the player's move to land", menu->Name());
        return true;
    }
    if (!menu->IsOverlay() && menu != &DialogueMenu()) NoteMenuOpening(menu->Name());
    return false;
}

const bool kGateSet = (SetMenuOpenGate(&GateOpen), true);

}  // namespace

void HoldMenusForPlayerMove() {
    if (!EngineMenusQueryable()) return;
    const std::lock_guard<std::mutex> lock(g_holdMutex);
    g_holdSince = GetTickCount64();
    g_loadShown = false;
}

bool PlayerMovePending() {
    const std::lock_guard<std::mutex> lock(g_holdMutex);
    return g_holdSince != 0;
}

void ReleaseHeldMenus() {
    std::vector<CustomMenu*> ready;
    bool shown = false;
    {
        const std::lock_guard<std::mutex> lock(g_holdMutex);
        if (!g_holdSince) return;
        const bool loading = EngineMenuOpen(kLoadingMenu);
        g_loadShown = g_loadShown || loading;
        const ULONGLONG waited = GetTickCount64() - g_holdSince;
        if ((loading || (!g_loadShown && waited < kLoadShowMs)) && waited < kHoldLimitMs) return;
        shown = g_loadShown;
        g_holdSince = 0;
        ready.swap(g_held);
    }
    if (ready.empty()) return;
    Log("menu: the player's move landed (loading screen %s) -- opening %zu held menu(s)",
        shown ? "shown" : "never shown", ready.size());
    for (CustomMenu* menu : ready) menu->Open();
}

void NoteMenuOpening(const char* name) {
    if (!EngineMenusQueryable()) return;
    const std::lock_guard<std::mutex> lock(g_openingMutex);
    g_opening[name] = GetTickCount64();
}

void ForgetOpenedMenus() {
    const std::lock_guard<std::mutex> lock(g_openingMutex);
    const ULONGLONG now = GetTickCount64();
    for (auto it = g_opening.begin(); it != g_opening.end();) {
        const bool done = EngineMenuOpen(it->first.c_str()) ||
                          now - it->second > kOpeningPatienceMs;
        it = done ? g_opening.erase(it) : std::next(it);
    }
}

bool MenuOpening() {
    ForgetOpenedMenus();
    {
        const std::lock_guard<std::mutex> lock(g_holdMutex);
        if (!g_held.empty()) return true;
    }
    const std::lock_guard<std::mutex> lock(g_openingMutex);
    return !g_opening.empty();
}

}  // namespace tesruntime::mw
