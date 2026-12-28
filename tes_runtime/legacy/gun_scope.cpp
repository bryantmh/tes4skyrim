#include "gun_scope.h"

#include <unordered_map>

#include "custom_menu.h"
#include "engine.h"
#include "log.h"

namespace tesruntime {

namespace {

constexpr const char* kMenuName = "TES4GunScope";
constexpr const char* kHostMovie = "fallout_scope";
// The host movie loads whatever movie this variable names.
constexpr const char* kMovieVariable = "_root.scopeMovie";

std::unordered_map<void*, std::string> g_scopes;
void* g_shown = nullptr;
void* g_hiddenRoot = nullptr;

CustomMenu& Overlay() {
    static CustomMenu menu(kMenuName, kHostMovie, true);
    return menu;
}

}  // namespace

void RegisterGunScope(void* weapon, const std::string& movie) {
    g_scopes[weapon] = movie;
}

bool HasGunScope(void* weapon) {
    return g_scopes.count(weapon) != 0;
}

bool InstallGunScope() {
    if (g_scopes.empty()) return true;
    const bool ok = Overlay().Install();
    Log("scope: overlay for %zu scoped guns %s", g_scopes.size(), ok ? "installed" : "NOT installed");
    return ok;
}

void GunScopeShow(void* player, void* weapon) {
    const auto it = weapon ? g_scopes.find(weapon) : g_scopes.end();
    void* want = it == g_scopes.end() ? nullptr : weapon;
    if (want == g_shown) return;
    g_shown = want;
    if (g_hiddenRoot) SetNodeHidden(g_hiddenRoot, false);
    g_hiddenRoot = nullptr;
    if (!want) {
        Overlay().Close();
        Log("scope: down");
        return;
    }
    const std::string movie = it->second;
    PostToUiTask([movie] { Overlay().SetText(kMovieVariable, movie.c_str()); });
    Overlay().Open();
    g_hiddenRoot = player ? VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true) : nullptr;
    if (g_hiddenRoot) SetNodeHidden(g_hiddenRoot, true);
    Log("scope: up, %s", movie.c_str());
}

}  // namespace tesruntime
