// A Skyrim IMenu of our own, showing its own SWF.
//
// Each registers under a NEW name with MenuManager::Register and loads its
// own Interface/<movie>.swf. No vanilla menu, movie or record is touched,
// which is what keeps Skyrim's own menus working.
//
// This layer knows the MOVIE: fields, properties, mouse events. What the
// fields say and what a click means belongs to the window's owner, which
// registers itself through MenuInput. MorrowindRuntime's windows and
// FalloutRuntime's terminal both build on it.
// See: docs/commentary/morrowind_runtime.md#menu-registration

#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <string>

#include "skse_abi.h"

namespace tesruntime {

// What the mouse did, in STAGE pixels, and when the movie came and went.
// Every pointer may be null. `release` is the left button coming up; `key` a
// key going down: Scaleform's key code (Windows' virtual key), the character
// the event carries (0 when none) and its modifier bits (0x01 Shift).
// `typed` is a character typed, as UTF-32: a menu that takes it has the
// game's text input raised while it is open.
struct MenuInput {
    void (*hover)(double x, double y) = nullptr;
    void (*click)(double x, double y) = nullptr;
    void (*release)() = nullptr;
    void (*key)(std::uint32_t code, char ascii, std::uint8_t mods) = nullptr;
    void (*typed)(std::uint32_t character) = nullptr;
    void (*wheel)(double x, double y, double delta) = nullptr;
    void (*cancel)() = nullptr;
    bool (*pressed)(const char* event) = nullptr;    // any other menu control, by user event; true when taken
    void (*opened)() = nullptr;
    void (*closed)() = nullptr;
    void (*tick)() = nullptr;
    void (*draw)() = nullptr;    // as the menu is about to be drawn, over everything beneath it
};

struct EngineMenu;

// One window: its registered name, its movie, and what it has been told.
class CustomMenu {
public:
    // `name` is what it registers under; `movie` is passed to LoadMovie
    // WITHOUT an extension, which the callee formats through
    // "Interface/%s.swf". An `overlay` sits over an engine menu without
    // pausing, taking input or holding anything back from the menu beneath.
    // See: docs/commentary/morrowind_runtime.md#perks-button
    CustomMenu(const char* name, const char* movie, bool overlay = false);

    // Registers the menu. False when an engine entry point is missing, in
    // which case NOTHING is hooked and the game behaves as without it.
    bool Install();

    // Opens or closes it by posting a UIMessage, the way the engine opens its
    // own. Safe before Install, where both are no-ops.
    void Open();
    void Close();

    // Writes one of the movie's dynamic text fields by its VARIABLE path. Held
    // and replayed when the menu next opens, so text set before the open lands.
    // See: docs/commentary/morrowind_runtime.md#dynamic-text
    void SetText(const char* variable, const char* text);

    // Sets or reads a NUMBER property on the live movie -- a field's textColor
    // or scroll. Not replayed: the owner re-applies these from `opened`.
    void SetNumber(const char* path, double value);
    bool GetNumber(const char* path, double* out);

    // Reads a text property of the live movie, e.g. a field's `.text`. False
    // when the movie or the path is absent.
    bool GetText(const char* path, std::string* out);

    // Calls a method on the live movie with numeric arguments, e.g. a field's
    // getCharIndexAtPoint. False when the movie is absent or the call failed.
    bool InvokeNumber(const char* path, const double* args, std::size_t count,
                      double* result);

    void SetInput(const MenuInput& input) { mInput = input; }

    // The depth its next open takes on the engine's stack; 0 is the build's own.
    void SetDepth(std::uint8_t depth) { mDepth = depth; }

    // The part of the stage on screen, as GetVisibleFrameRect reports it:
    // left, top, right, bottom. False when the movie is absent.
    bool VisibleFrame(float* rect);

    // True once Register accepted it, and while it is between its open and
    // close messages.
    bool Installed() const { return mInstalled; }
    bool IsOpen() const { return mOpen; }
    bool IsOverlay() const { return mOverlay; }

    // The name it registered under, for UI.OpenMenu from Papyrus or the console.
    const char* Name() const { return mName; }

    // The engine's calls into the menu, routed by the object it created.
    void* Create();
    void OnOpen(EngineMenu* menu);
    void OnClose();
    std::uint32_t OnScaleformEvent(EngineMenu* menu, char* data);
    std::uint32_t OnUserEvent(char* data);
    void OnFrame(EngineMenu* menu);
    void OnDraw() { if (mInput.draw) mInput.draw(); }

private:
    bool LoadView(EngineMenu* menu);
    void* LiveView() const;
    void ApplyText(const char* variable, const char* text);
    bool MousePosition(double* x, double* y);
    void PushScreenScale();

    const char* mName;
    const char* mMovie;
    bool mOverlay;
    std::uint8_t mDepth = 0;
    bool mInstalled = false;
    bool mOpen = false;
    // Its movie failed to load; it will not open again this session.
    bool mFailed = false;
    // It raised the game's text input when it opened, to lower at close.
    bool mTextInput = false;
    MenuInput mInput;
    // The engine's object while the movie is live, and the one this session
    // created, reused across opens.
    EngineMenu* mLive = nullptr;
    EngineMenu* mKept = nullptr;
    // Every movie loaded for it, by file, and the one it shows. Kept for the
    // session: releasing a movie crashes inside its teardown.
    // See: docs/commentary/morrowind_runtime.md#menu-variants
    std::map<std::string, void*> mViews;
    std::string mShown;
    // What the fields should say, kept so a menu created later still gets it.
    std::map<std::string, std::string> mPending;
    // Where the cursor last was, in stage pixels, for events that carry none.
    double mLastX = 0, mLastY = 0;
};

// A runtime's say over every Open: true when it took the open over (to post
// it later), false to let it post now. One per process, set before any Open.
using MenuOpenGate = bool (*)(CustomMenu* menu);
void SetMenuOpenGate(MenuOpenGate gate);

// The file a menu's `movie` opens from, asked at every open; `movie` itself
// without one. One per process, set before any Open.
using MovieVariant = std::string (*)(const char* movie);
void SetMovieVariant(MovieVariant variant);

// Whether the engine's menu `name` is open. False before any Install, or
// where MenuManager::IsMenuOpen does not resolve.
bool EngineMenuOpen(const char* name);

// Whether this build can answer EngineMenuOpen.
bool EngineMenusQueryable();

// The engine's menu `name` (its IMenu) and that menu's movie, both null
// unless the menu exists. Read on the game's thread while it is open.
void* EngineMenuObject(const char* name, void** view);

// A text variable of any movie, the engine's own included. MovieGetText is
// false when the variable is missing or not a string.
bool MovieGetText(void* view, const char* path, std::string* out);
void MovieSetText(void* view, const char* path, const char* text);
void MovieSetNumber(void* view, const char* path, double number);
// A number variable of any movie; false when it is missing or not a number.
bool MovieGetNumber(void* view, const char* path, double* out);
// Plays any movie `seconds` on at once.
void MovieAdvance(void* view, float seconds);
// Whether a variable of any movie is true; false when it is missing or not a bool.
bool MovieIsTrue(void* view, const char* path);
// Puts a new, empty object or array at `path`, which may be an index of an array.
enum class MovieObject { kObject, kArray };
void MovieCreate(void* view, const char* path, MovieObject what);
// Calls the ActionScript function at `path` with up to four numbers. With a
// `result`, true only when the call answered a number; without, when it ran.
bool MovieInvoke(void* view, const char* path, const double* args, std::size_t count,
                 double* result);
// Calls `method` on the object at `object` with `this` bound to it (a class
// method needs that), up to four numbers; true when it ran.
bool MovieInvokeMethod(void* view, const char* object, const char* method, const double* args,
                       std::size_t count);
// The same with texts, which ActionScript reads as numbers where it wants one.
bool MovieInvokeTexts(void* view, const char* object, const char* method, const char* const* args, std::size_t count);
// Puts `handler` in place of the method `method` of the object at `object`, keeping the
// movie's own as `keep` on the same object (MovieInvokeMethod calls it). True once it is
// in place; false when the object has no such method. Safe to call again: a wrapped
// method is left alone.
bool MovieWrapMethod(void* view, const char* object, const char* method, const char* keep,
                     GFxFunctionHandler* handler);
// The number, or the bool as 0 or 1, in argument `index` of a native call; `fallback` otherwise.
double MovieArgNumber(const GFxFunctionArgs* args, std::uint32_t index, double fallback);

// How many OPEN menus pause the game, ours included. 0 before any Install.
// See: docs/commentary/morrowind_runtime.md#the-tick-stops-while-the-game-is-paused
std::uint32_t PausingMenuCount();

// The ControlMap singleton slot, for a runtime that reads its bindings; null
// before any Install.
void** ControlMapSlot();

// Whether a menu takes typed text now (SkyUI's search box, our own name field), so a letter is no hotkey.
bool TextInputRaised();

}  // namespace tesruntime
