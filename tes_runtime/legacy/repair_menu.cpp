// Morrowind's repair window: the worn weapons with their condition bars, for a
// tool from the inventory, the repair key, or a seller's service.
// The rows are read and the repairs done on the game thread; the movie is
// written at UI time.
// See: docs/commentary/tes_runtime_condition.md#repair-window

#include <windows.h>

#include <algorithm>
#include <cstring>
#include <mutex>

#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"
#include "inventory_use.h"
#include "log.h"
#include "main_thread.h"
#include "menu.h"
#include "menu_widgets.h"
#include "mod_event.h"
#include "repair.h"
#include "repair_layout.h"
#include "script_tables.h"
#include "settings.h"
#include "ui_message.h"

namespace tesruntime::repair {

namespace {

namespace rl = mw::repair_layout;
using mw::Colors;
using mw::GmstText;
using mw::PostToMainThread;
using mw::PostToUiThread;
using mw::gamecalls::PlayerRef;

constexpr const char* kEvent = "LegacyRuntimeRepair";
constexpr const char* kInventoryMenu = "InventoryMenu";
constexpr const char* kTweenMenu = "TweenMenu";
constexpr int kKeyTickMs = 30;

constexpr mw::Rect kOk{rl::kOkX, rl::kOkY, rl::kOkW, rl::kOkH};

using CombatFn = bool (*)(void* vm, std::uint32_t stack, void* actor);

CombatFn g_inCombat = nullptr;
int g_key = 0;
bool g_keyWasDown = false;
bool g_installed = false;
bool g_hoverOk = false;

// The session and its rows, written on the game thread and shown at UI time.
std::mutex g_lock;
Session g_session;
std::vector<Row> g_rows;

mw::ListPane g_list{{rl::kListViewX, rl::kListViewY, rl::kListViewW, rl::kListViewH},
                    {rl::kListScrollX, rl::kListScrollY, rl::kListScrollW, rl::kListScrollH},
                    rl::kRowH,
                    rl::kListRows};

CustomMenu& Menu() {
    static CustomMenu menu("LegacyRepairMenu", "morrowind_repair");
    return menu;
}

std::string Field(const char* name, int row, const char* property) {
    return std::string("_root.") + name + std::to_string(row) + property;
}

void SetText(const std::string& path, const std::string& text) { Menu().SetText(path.c_str(), text.c_str()); }
void SetNumber(const std::string& path, double value) { Menu().SetNumber(path.c_str(), value); }

// `name` cut to what its column holds.
std::string Fitted(std::string name) {
    if (mw::TextWidth(name) <= rl::kNameW) return name;
    while (!name.empty() && mw::TextWidth(name + "...") > rl::kNameW) name.pop_back();
    return name + "...";
}

void PushRow(int r, const Row* row) {
    const bool shown = row != nullptr;
    SetNumber(Field("Bar", r, "._visible"), shown ? 1 : 0);
    SetNumber(Field("BarCover", r, "._visible"), shown ? 1 : 0);
    SetText(Field("Points", r, ".text"), "");
    SetText(Field("Means", r, ".text"), shown ? row->means : "");
    if (!shown) return;
    const double fill = rl::kBarFillW * static_cast<double>(row->item.condition);
    SetNumber(Field("BarCover", r, "._x"), rl::kBarFillX + fill);
    SetNumber(Field("BarCover", r, "._width"), rl::kBarFillW - fill);
    const int health = static_cast<int>(row->item.kind->weapon.health);
    SetText(Field("Points", r, ".text"),
            std::to_string(static_cast<int>(row->item.condition * health + 0.5f)) + "/" + std::to_string(health));
    SetNumber(Field("Means", r, ".textColor"), row->ready ? Colors().normal : Colors().disabled);
}

void Push() {
    std::lock_guard<std::mutex> lock(g_lock);
    const bool seller = g_session.seller != 0;
    SetText("_root.Title.text", seller ? GmstText("sServiceRepairTitle", "Repair") : GmstText("sRepair", "Repair"));
    SetText("_root.Question.text", g_rows.empty() ? "Nothing needs repair."
                                                  : GmstText("sRepairServiceTitle", "Which item do you want to repair?"));
    std::vector<std::string> names;
    for (const Row& row : g_rows) names.push_back(Fitted(row.name));
    g_list.count = static_cast<int>(names.size());
    g_list.Scroll(0);
    g_list.Push(Menu(), names);
    for (int r = 0; r < rl::kListRows; ++r) {
        const int index = g_list.top + r;
        PushRow(r, index < g_list.count ? &g_rows[static_cast<std::size_t>(index)] : nullptr);
    }
    const bool hovered = g_list.hover >= 0 && g_list.hover < g_list.count;
    SetText("_root.Footer.text",
            Footer(g_session, hovered ? &g_rows[static_cast<std::size_t>(g_list.hover)] : nullptr));
    SetText("_root.OkCaption.text", GmstText("sOK", "OK"));
    SetNumber("_root.OkCaption.textColor", g_hoverOk ? Colors().normalOver : Colors().normal);
}

// Game thread: reads the rows again, then shows them.
void Refresh() {
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_rows = Rows(g_session);
    }
    PostToUiThread(Push);
}

void Repair(int index) {
    PostToMainThread([index] {
        Row row;
        Session session;
        {
            std::lock_guard<std::mutex> lock(g_lock);
            if (index < 0 || index >= static_cast<int>(g_rows.size())) return;
            row = g_rows[static_cast<std::size_t>(index)];
            session = g_session;
        }
        Do(session, row);
        Refresh();
    });
}

void OnClick(double x, double y) {
    if (kOk.Contains(x, y)) {
        Menu().Close();
        return;
    }
    const int row = g_list.RowAt(x, y);
    if (row >= 0) {
        Repair(row);
    } else if (g_list.Click(x, y)) {
        Push();
    }
}

void OnHover(double x, double y) {
    const int hover = g_list.RowAt(x, y);
    const bool ok = kOk.Contains(x, y);
    const int top = g_list.top;
    g_list.Follow(y);
    if (hover == g_list.hover && ok == g_hoverOk && top == g_list.top) return;
    g_list.hover = hover;
    g_hoverOk = ok;
    Push();
}

MenuInput Input() {
    MenuInput input;
    input.click = OnClick;
    input.hover = OnHover;
    input.release = [] { g_list.drag.End(); };
    input.wheel = [](double x, double y, double delta) {
        g_list.Wheel(x, y, delta);
        Push();
    };
    input.cancel = [] { Menu().Close(); };
    input.opened = [] {
        mw::PickColors(Menu());
        g_list.hover = g_list.chosen = -1;
        g_list.top = 0;
        Push();
    };
    return input;
}

// The player's own repairs, refused in a fight as each game refuses them. Game thread.
void OpenOwn() {
    if (g_inCombat && PlayerRef() && g_inCombat(g_api.vm, 0, PlayerRef())) {
        mw::gamecalls::Notify(GmstText("sInventoryMessage2", "You cannot repair items when enemies are nearby."));
        return;
    }
    CloseMenuNamed(kInventoryMenu);
    CloseMenuNamed(kTweenMenu);
    Open({});
}

// A repair tool clicked in the inventory.
bool UseTool(void* form) {
    if (!condition::ToolOf(form)) return false;
    LeaveInventory();
    PostToMainThread(OpenOwn);
    return true;
}

void OnKeyTick() {
    const bool down = condition::Enabled() && g_key && GameKeyDown(g_key);
    const bool pressed = down && !g_keyWasDown;
    g_keyWasDown = down;
    if (pressed && EngineMenuOpen(kInventoryMenu) && !TextInputRaised()) OpenOwn();
}

// Papyrus: a seller's line ended. The sender is the seller, the number the skill sold (-1: the seller's own).
class RepairSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender || _stricmp(event->eventName, kEvent) != 0) return 0;
        const std::uint32_t seller = mw::FormIdOf(event->sender);
        const float skill = event->numArg;
        PostToMainThread([=] {
            Open({seller, skill >= 0.0f ? skill : SellerSkill(mw::gamecalls::RefByRuntimeId(seller))});
        });
        return 0;
    }
};

RepairSink g_sink;

}  // namespace

bool InstallMenu(SKSEMessagingInterface* messaging) {
    g_inCombat = reinterpret_cast<CombatFn>(Resolve("Actor.IsInCombat", mw::ids::kActorIsInCombat, nullptr));
    Menu().SetInput(Input());
    g_installed = Menu().Install();
    const bool tools = OnInventoryUse(UseTool);
    const bool events = AddModEventSink(messaging, &g_sink, "repair");
    WatchSetting(kConditionRepairKey, [](int key) { g_key = key; });
    const bool keys = StartMainThreadTick(kKeyTickMs, OnKeyTick);
    static const auto pick = mw::Hooks().menuPick;
    mw::Hooks().menuPick = [](const std::string& name) { return Pick(name) || (pick && pick(name)); };
    Log("repair: window %s, tools %s, sellers %s, key %s", g_installed ? "installed" : "NOT installed",
        tools ? "hooked" : "NOT hooked", events ? "heard" : "NOT heard", keys ? "watched" : "NOT watched");
    return g_installed;
}

// Game thread.
void Open(const Session& session) {
    if (!g_installed || !condition::Enabled()) return;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_session = session;
        g_rows = Rows(session);
        Log("repair: opens for %08X (skill %.0f) with %zu row(s)", session.seller, session.skill, g_rows.size());
    }
    Menu().Open();
}

// Clicks the first ready row whose weapon or means is `name`, or OK. For the test runner.
bool Pick(const std::string& name) {
    if (!Menu().IsOpen()) return false;
    if (_stricmp(name.c_str(), GmstText("sOK", "OK").c_str()) == 0) {
        Menu().Close();
        return true;
    }
    std::lock_guard<std::mutex> lock(g_lock);
    const auto named = std::find_if(g_rows.begin(), g_rows.end(), [&name](const Row& row) {
        return row.ready && (row.name.rfind(name, 0) == 0 || row.means == name);
    });
    if (named == g_rows.end()) return false;
    Repair(static_cast<int>(named - g_rows.begin()));
    return true;
}

}  // namespace tesruntime::repair
