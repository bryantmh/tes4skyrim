#include "perks_button.h"

#include <windows.h>
#include <Xinput.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <iterator>
#include <string>

#include "activation.h"
#include "addresses.h"
#include "engine.h"
#include "held_screen.h"
#include "hero_menu.h"
#include "ids.h"
#include "log.h"
#include "menu.h"
#include "menu_widgets.h"
#include "stats_layout.h"
#include "vr_perk_hints.h"

namespace tesruntime::mw {

namespace {

namespace sl = stats_layout;

constexpr const char* kOpenLabel = "CHARACTER";
constexpr const char* kMoreLabel = "MORE PERKS";
constexpr const char* kSkillsLabel = "SKILLS";
constexpr const char* kBackLabel = "BACK TO PERKS";
constexpr const char* kBackToHeroLabel = "BACK";
constexpr unsigned kHoverColor = 0xffffff;
constexpr double kTwips = 20;

// The controller's ways in: Y and X, which Skyrim's controlmap.txt leaves alone in
// the perks menu, read through XInput as the game reads its own gamepad. The key
// caps show them while a controller is connected.
// See: docs/commentary/morrowind_runtime.md#controller
constexpr const char* kXInputDlls[] = {"xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"};

using XInputGetStateFn = DWORD(WINAPI*)(DWORD, XINPUT_STATE*);
using CanProcessFn = bool (*)(void* handler, void* event);

CanProcessFn g_perksCanProcess = nullptr;

// One hint: its clip, its keys, its label, and what the player does with it. More Perks' own key
// is M, read here; the sheet's is read by its own tick.
struct Hint {
    std::string clip;
    const char* label;
    WORD pad;
    const char* padLabel;
    Rect at;
    bool visible = false;
    bool back = false;
    bool hover = false;
    bool padHeld = false;
    bool clicked = false;
};

Hint g_sheet{"_root.Button", kOpenLabel, XINPUT_GAMEPAD_Y, "Y", {0, 0, sl::kButtonW, sl::kButtonH}};
Hint g_more{"_root.More", kMoreLabel, XINPUT_GAMEPAD_X, "X", {0, 0, sl::kMoreButtonW, sl::kButtonH}};
Hint* const kHints[] = {&g_sheet, &g_more};

constexpr int kMoreKey = 'M';
bool g_moreKeyHeld = false;

bool g_shown = false;
bool g_hintPressed = false;
bool g_overHero = false;
bool g_placeLogged = false;
std::atomic<int> g_hotkey{0};
bool g_padConnected = false;

CustomMenu& Menu() {
    static CustomMenu menu("MorrowindPerksButton", "morrowind_perks_button", true);
    return menu;
}

// The hotkey's own character, or its code when it has none.
std::string KeyLabel(int hotkey) {
    const UINT ch = MapVirtualKeyA(static_cast<UINT>(hotkey), MAPVK_VK_TO_CHAR) & 0x7fff;
    return ch ? std::string(1, static_cast<char>(ch)) : std::to_string(hotkey);
}

const char* LabelOf(const Hint& hint) {
    if (!hint.back) return hint.label;
    if (&hint == &g_more) return kSkillsLabel;
    return g_overHero ? kBackToHeroLabel : kBackLabel;
}

// VR's perks menu carries the hints in its own bar (vr_perk_hints), so this flat movie shows none over it.
void PushLook(const Hint& hint) {
    const bool drawn = hint.visible && (g_overHero || !IsVr());
    const std::string key = KeyLabel(&hint == &g_more ? kMoreKey : g_hotkey.load());
    Menu().SetText((hint.clip + ".Key.text").c_str(), g_padConnected ? hint.padLabel : key.c_str());
    Menu().SetText((hint.clip + ".Label.text").c_str(), LabelOf(hint));
    Menu().SetNumber((hint.clip + ".Label.textColor").c_str(), hint.hover ? kHoverColor : sl::kButtonGray);
    Menu().SetNumber((hint.clip + ".Glow._visible").c_str(), hint.hover ? 1 : 0);
    Menu().SetNumber((hint.clip + ".Glow._width").c_str(), hint.at.w);
    Menu().SetNumber((hint.clip + "._visible").c_str(), drawn ? 1 : 0);
}

void PushLooks() {
    for (const Hint* hint : kHints) PushLook(*hint);
}

// The screen's left, right and bottom edges in stage pixels. Show-all scaling fits
// one side of the stage exactly, which tells whether the engine reported
// pixels or twips.
bool VisibleStage(double* left, double* right, double* bottom) {
    float rect[4] = {};
    if (!Menu().VisibleFrame(rect)) return false;
    for (double unit : {1.0, kTwips}) {
        const double w = (rect[2] - rect[0]) / unit;
        const double h = (rect[3] - rect[1]) / unit;
        if (std::abs(w - sl::kStageW) < 1 || std::abs(h - sl::kStageH) < 1) {
            *left = rect[0] / unit;
            *right = rect[2] / unit;
            *bottom = rect[3] / unit;
            return true;
        }
    }
    Log("perks button: visible frame (%.1f, %.1f, %.1f, %.1f) fits no stage side -- "
        "using the stage's corner", rect[0], rect[1], rect[2], rect[3]);
    return false;
}

// Into the screen's bottom corners, centered in the perks menu's bar.
void Place() {
    double left = 0, right = sl::kStageW, bottom = sl::kStageH;
    const bool visible = VisibleStage(&left, &right, &bottom);
    g_sheet.at.x = static_cast<int>(std::lround(left)) + sl::kButtonMargin;
    g_more.at.w = g_more.back ? sl::kSkillsButtonW : sl::kMoreButtonW;
    g_more.at.x = static_cast<int>(std::lround(right)) - sl::kButtonMargin - g_more.at.w;
    for (Hint* hint : kHints) {
        hint->at.y = static_cast<int>(std::lround(bottom)) - (sl::kPerksBarH + sl::kButtonH) / 2;
        Menu().SetNumber((hint->clip + "._x").c_str(), hint->at.x);
        Menu().SetNumber((hint->clip + "._y").c_str(), hint->at.y);
    }
    if (g_placeLogged) return;
    g_placeLogged = true;
    Log("perks button: at stage (%d, %d), more perks at (%d, %d)%s", g_sheet.at.x, g_sheet.at.y, g_more.at.x,
        g_more.at.y, visible ? "" : ", frame unknown");
}

// Whether a point is a hint's. SKILLS, the shorter word, also answers where MORE PERKS stood, so a second click on the
// same spot never misses it and reaches the perks.
bool Holds(const Hint& hint, double x, double y) {
    Rect at = hint.at;
    if (&hint == &g_more) {
        at.x += at.w - sl::kMoreButtonW;
        at.w = sl::kMoreButtonW;
    }
    return hint.visible && at.Contains(x, y);
}

void OnHover(double x, double y) {
    for (Hint* hint : kHints) {
        const bool over = Holds(*hint, x, y);
        if (over == hint->hover) continue;
        hint->hover = over;
        PushLook(*hint);
    }
}

void OnClick(double x, double y) {
    for (Hint* hint : kHints) {
        if (Holds(*hint, x, y)) hint->clicked = true;
    }
}

void OnOpened() {
    for (Hint* hint : kHints) hint->hover = false;
    Place();
    PushLooks();
}

// XInputGetState from the first XInput the system has; null without one.
XInputGetStateFn XInputCall() {
    static const XInputGetStateFn get = [] {
        for (const char* dll : kXInputDlls) {
            if (HMODULE module = LoadLibraryA(dll)) {
                return reinterpret_cast<XInputGetStateFn>(GetProcAddress(module, "XInputGetState"));
            }
        }
        return XInputGetStateFn{};
    }();
    return get;
}

// Every controller slot: whether any is connected, and whether any holds a hint's
// button. A press taken on the first read after the hints show (`fresh`)
// is ignored, so a held Y does not open the sheet as the perks menu opens.
void PollPad(bool fresh) {
    const XInputGetStateFn get = XInputCall();
    bool connected = false;
    WORD buttons = 0;
    for (DWORD pad = 0; get && pad < XUSER_MAX_COUNT; ++pad) {
        XINPUT_STATE state{};
        if (get(pad, &state) != ERROR_SUCCESS) continue;
        connected = true;
        buttons |= state.Gamepad.wButtons;
    }
    for (Hint* hint : kHints) {
        const bool held = (buttons & hint->pad) != 0;
        if (held && !hint->padHeld && !fresh && hint->visible) hint->clicked = true;
        hint->padHeld = held;
    }
    if (connected == g_padConnected) return;
    g_padConnected = connected;
    PushLooks();
}

// More Perks' own key, taken like the pad's buttons.
void PollMoreKey(bool fresh) {
    const bool held = GameKeyDown(kMoreKey);
    if (held && !g_moreKeyHeld && !fresh && g_more.visible) g_more.clicked = true;
    g_moreKeyHeld = held;
}

// The hint the cursor is on, from the movie's own mouse position, or null.
const Hint* UnderCursor() {
    double x = 0, y = 0;
    if (!Menu().GetNumber("_root._xmouse", &x) || !Menu().GetNumber("_root._ymouse", &y)) return nullptr;
    const auto found = std::find_if(std::begin(kHints), std::end(kHints), [x, y](const Hint* hint) { return Holds(*hint, x, y); });
    return found == std::end(kHints) ? nullptr : *found;
}

// Takes a VR controller's press on the perks menu when it is one of the hints'.
bool TakenInVr(void* event) {
    const VrPress press = VrPressOf(event);
    Hint& hint = press == VrPress::More ? g_more : g_sheet;
    if (press == VrPress::None || !hint.visible) return false;
    hint.clicked = true;
    return true;
}

bool MouseButton(void* event) {
    return At<std::uint32_t>(event, ids::kOffInputDevice) == ids::kDeviceMouse &&
           At<std::uint32_t>(event, ids::kOffInputType) == ids::kInputButton;
}

// Whether a mouse button went down on a hint of ours. That press stays the hint's until it is let go, though the hint
// may have changed its width or place under the cursor by then.
bool PressIsHints(void* event) {
    if (At<float>(event, ids::kOffButtonValue) > 0.0f && At<float>(event, ids::kOffButtonHeld) <= 0.0f) {
        g_hintPressed = UnderCursor() != nullptr;
    }
    return g_hintPressed;
}

// The perks menu's own input gate: it refuses the presses that are ours, so a click on a hint does what the hint says
// and nothing else.
bool PerksCanProcess(void* handler, void* event) {
    if (g_shown && event && IsVr() && TakenInVr(event)) return false;
    if (g_shown && event && MouseButton(event) && PressIsHints(event)) return false;
    return g_perksCanProcess(handler, event);
}

bool GatePerksInput() {
    const char* what = "StatsMenu MenuEventHandler::CanProcess";
    g_perksCanProcess = reinterpret_cast<CanProcessFn>(SwapVtableSlot(
        what, Resolve(what, ids::kPerksHandlerVtable, nullptr), ids::kCanProcessSlot,
        Resolve(what, ids::kPerksCanProcess, nullptr), reinterpret_cast<void*>(&PerksCanProcess)));
    return g_perksCanProcess != nullptr;
}

}  // namespace

bool InstallPerksButton() {
    if (EngineMenusQueryable() && !GatePerksInput()) {
        Log("perks button: the perks menu's input gate did not swap -- a click on the "
            "button also reaches the perks");
    }
    MenuInput input;
    input.hover = OnHover;
    input.click = OnClick;
    input.opened = OnOpened;
    input.draw = DrawHeldScreen;
    Menu().SetInput(input);
    return Menu().Install();
}

void SetPerksButtonKey(int hotkey) { g_hotkey = hotkey; }

bool PerksMenuOpen() { return EngineMenuOpen(ids::kPerksMenu); }

// Whether a hint shows, and whether it leads back; pushed when either changed.
static void SetHint(Hint* hint, bool visible, bool back) {
    if (hint->visible == visible && hint->back == back) return;
    hint->visible = visible;
    hint->back = back;
    hint->hover = hint->hover && visible;
    Place();
    PushLook(*hint);
}

// A press counts only while no message box waits for its answer.
static bool Taken(Hint* hint) {
    const bool clicked = hint->clicked && hint->visible && !EngineMenuOpen(ids::kMessageBoxMenu);
    hint->clicked = false;
    return clicked;
}

PerksClicks TickPerksButtons(const PerksWindows& windows) {
    const bool hero = HeroMenuOpen();
    const bool sheet = windows.sheet;
    const bool more = windows.more && !windows.sheetOpen && !hero;
    const bool perks = PerksMenuOpen() || HeldScreenShows();
    const bool show = (sheet || more || windows.trees) && Menu().Installed() && (hero || perks);
    const bool fresh = show && !g_shown;
    if (show != g_shown) {
        g_shown = show;
        g_overHero = hero;
        for (Hint* hint : kHints) hint->clicked = false;
        if (show) {
            Menu().Open();
        } else {
            Menu().Close();
        }
    }
    SetHint(&g_sheet, show && sheet, windows.sheetOpen);
    SetHint(&g_more, show && (more || (windows.trees && !windows.sheetOpen)), windows.trees);
    if (IsVr() && show) {
        ShowVrPerkHints(g_sheet.visible ? LabelOf(g_sheet) : nullptr, g_more.visible ? LabelOf(g_more) : nullptr);
    }
    if (show) {
        PollPad(fresh);
        PollMoreKey(fresh);
    }
    return {Taken(&g_sheet), Taken(&g_more)};
}

}  // namespace tesruntime::mw
