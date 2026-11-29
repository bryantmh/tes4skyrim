#include "item_icons.h"

#include "engine.h"
#include "ids.h"
#include "log.h"
#include "movie.h"

namespace tesruntime {

namespace {

constexpr int kTickMs = 100;

// SkyUI's icon processor class: present only in SkyUI's item menus.
constexpr const char* kSkyUiClass = "_global.InventoryIconSetter";

// SkyUI's row class, defined once the menu's skyui/inventorylists.swf has loaded; the script wraps both.
constexpr const char* kSkyUiRowClass = "_global.InventoryListEntry";

// The clip the script loads into; also marks a movie already equipped.
constexpr const char* kClipName = "TESRT_ItemIcons";
constexpr const char* kClipPath = "_root.TESRT_ItemIcons";

// The script movie, relative to Interface/ (asset_convert/ui/item_icons.py SCRIPT_MOVIE).
constexpr const char* kScriptMovie = "TESRuntime/item_icons.swf";

// Above anything SkyUI places on its root.
constexpr double kClipDepth = 1048000;

const char* const kItemMenus[] = {ids::kInventoryMenuName, ids::kContainerMenuName, ids::kBarterMenuName,
                                  ids::kGiftMenuName};

bool g_resolved = false;

void Equip(void* view) {
    if (!MovieDefined(view, kSkyUiClass) || !MovieDefined(view, kSkyUiRowClass) || MovieDefined(view, kClipPath)) {
        return;
    }
    GFxValue root;
    GFxValue clip;
    GFxValue create[] = {MovieString(kClipName), MovieNumber(kClipDepth)};
    GFxValue load[] = {MovieString(kScriptMovie)};
    const bool made = GetMovieVariable(view, "_root", &root) &&
                      InvokeMember(&root, "createEmptyMovieClip", create, 2, &clip);
    const bool loaded = made && InvokeMember(&clip, "loadMovie", load, 1);
    Log("item icons: SkyUI item menu %p: clip %s, loadMovie(%s) %s", view, MovieDefined(view, kClipPath) ? "made" : "MISSING",
        kScriptMovie, loaded ? "ok" : "FAILED");
    ReleaseValue(&clip);
    ReleaseValue(&root);
}

void EquipOpenMenus() { ForEachOpenMovie(Equip); }

// Every tick, on the game thread: equip the open item menus' movies at UI time.
void Tick() {
    for (const char* name : kItemMenus) {
        if (MenuIsOpen(name)) {
            PostToUiTask(EquipOpenMenus);
            return;
        }
    }
}

}  // namespace

bool InstallItemIcons() {
    g_resolved = ResolveMovieCalls();
    Log("item icons: %s", g_resolved ? "resolved" : "NOT installed -- the movie calls did not resolve");
    return g_resolved;
}

void StartItemIconsTick() {
    if (!g_resolved) return;
    const bool started = StartMainThreadTick(kTickMs, Tick);
    Log("item icons: tick %s", started ? "started" : "NOT started -- no task interface");
}

}  // namespace tesruntime
