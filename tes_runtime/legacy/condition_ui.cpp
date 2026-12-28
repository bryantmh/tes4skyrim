#include "condition_ui.h"

#include <cmath>
#include <string>

#include "condition.h"
#include "engine.h"
#include "gun_pair_ammo.h"
#include "log.h"
#include "menu_ids.h"
#include "movie.h"

namespace tesruntime::condition {

namespace {

// The row member the script movie's column reads (asset_convert/ui/item_icons.py CONDITION_MEMBER).
constexpr const char* kMember = "TESRT_condition";

// SkyUI's item list row class: its menus show the column, any other menu the name.
constexpr const char* kSkyUiRowClass = "_global.InventoryListEntry";

constexpr const char* kSkse = "_global.skse";

// The player's own inventory, by its movie: its rows are built before the menu counts as open.
constexpr const char* kInventoryClass = "_global.InventoryMenu";

void OnRow(void* view, GFxValue* row, void* entry) {
    void* form = entry ? At<void*>(entry, 0) : nullptr;
    const int hands = MovieDefined(view, kInventoryClass) ? PairRoundState(form) : -1;
    if (hands >= 0) {
        GFxValue state = MovieNumber(hands);
        SetMovieMember(row, "equipState", &state);
    }
    if (!KindOf(form)) return;
    const int percent = static_cast<int>(std::lround(EntryCondition(entry) * 100.0f));
    GFxValue number = MovieNumber(percent);
    SetMovieMember(row, kMember, &number);
    if (MovieDefined(view, kSkyUiRowClass) || percent >= 100) return;
    const std::string name = EntryName(entry) + " (" + std::to_string(percent) + "%)";
    GFxValue text = MovieString(name.c_str());
    SetMovieMember(row, "text", &text);
}

// SKSE extends the rows of every menu once one movie asks: SkyUI's do, Skyrim's own never.
void AskForRows(void* view) {
    GFxValue skse;
    if (!MovieDefined(view, kSkse) || !GetMovieVariable(view, kSkse, &skse)) return;
    GFxValue on;
    on.type = ids::kGfxValueBool;
    reinterpret_cast<bool&>(on.data) = true;
    InvokeMember(&skse, "ExtendData", &on, 1);
    ReleaseValue(&skse);
}

}  // namespace

bool InstallItemMenus(const SKSEInterface* skse) {
    auto* scaleform = static_cast<SKSEScaleformInterface*>(skse->QueryInterface(kInterface_Scaleform));
    if (!scaleform) return false;
    scaleform->RegisterForInventory(OnRow);
    return true;
}

void AskForItemRows() {
    PostToUiTask([] { ForEachOpenMovie(AskForRows); });
}

}  // namespace tesruntime::condition
