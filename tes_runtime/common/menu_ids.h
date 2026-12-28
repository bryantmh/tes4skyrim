// Address Library ids and engine layouts for a menu of our own: registering it,
// loading its movie, and reading what the player does in it (custom_menu.cpp).
//
// Derived from the running Steam build (1.6.1170) and inverted through its
// Address Library, as MorrowindRuntime's ids.h, where they were found.
// See: docs/commentary/morrowind_runtime.md#menu-registration

#pragma once

#include <cstddef>
#include <cstdint>

namespace tesruntime::ids {

// The MenuManager singleton POINTER (0x20f6a00 on 1.6.1170), read, never
// called.
//
// 🛑 0xfa32f0 next door is the CONSTRUCTOR, not a getter: it takes placement
// memory in rcx. Calling it with no argument corrupts the manager and the
// game dies reading [r9] at 0xfa40cc. A registration site tests the pointer
// first and only constructs when it is null, which by our DataLoaded it never
// is.
// See: docs/commentary/morrowind_runtime.md#menu-registration
constexpr std::uint64_t kMenuManagerSingleton = 400327;

// MenuManager::numPauseGame: how many OPEN menus carry IMenu flag 0x1, so
// nonzero is the engine's own "the game is paused". 75 sites read it as
// `cmp dword ptr [rax+0x160], 0` and branch past their work.
// See: docs/commentary/morrowind_runtime.md#the-tick-stops-while-the-game-is-paused
constexpr std::size_t kOffMenuNumPauseGame = 0x160;

// MenuManager::IsMenuOpen(this, BSFixedString* name) (0xfa37b0 on 1.6.1170,
// SKSE's own address for it): looks the interned name up in the menu table at
// +0x128 and tests flag 0x40, which the engine sets while a menu is on the stack.
// SE 1.5.97 (0xebe150) and VR (0xf1a3b0) inline the lookup but test the same.
// See: docs/reference/address_library_formats.md#hand-proven
constexpr std::uint64_t kMenuManagerIsMenuOpen = 82074;

// That menu table, walked to reach a menu's own object: capacity at +0x134,
// entries at +0x150, each 0x20 bytes holding the interned name at +0, the
// IMenu at +8 and the chain link at +0x18, null in an empty slot. The same on
// all three builds' IsMenuOpen.
constexpr std::size_t kOffMenuTableCapacity = 0x134;
constexpr std::size_t kOffMenuTableEntries = 0x150;
constexpr std::size_t kMenuTableEntrySize = 0x20;
constexpr std::size_t kOffMenuEntryMenu = 0x8;
constexpr std::size_t kOffMenuEntryNext = 0x18;

// GFxValue's ObjectInterface::ReleaseManaged(iface, value, data) (0xfac750,
// skse64's ReleaseManaged_Internal), what the engine calls on every value the
// movie owns once it is done with it -- a string read back from a movie is one.
constexpr std::uint64_t kGfxReleaseManaged = 82270;
// GFxValue ObjectInterface::Invoke(iface, object, result, name, args, count,
// isDisplayObject): calls a method with `this` bound to its object, which the
// view's Invoke by path does not do.
constexpr std::uint64_t kGfxObjectInvoke = 82256;

// MenuManager::Register(this, const char* name, IMenu* (*creator)())
// (0xfa5480). Found as the jmp target shared by 10 distinct menu-name call
// sites; identical to the RVA SKSE hardcodes.
constexpr std::uint64_t kMenuManagerRegister = 82086;

// GFxLoader::LoadMovie(this, IMenu* menu, GFxMovieView** viewOut,
//                      const char* name, int scaleMode, float bgAlpha)
// (0xfb0110). `name` carries NO extension: the callee formats it through
// "Interface/%s.swf". 61 call sites, one per vanilla menu.
constexpr std::uint64_t kGFxLoaderLoadMovie = 82325;

// The GFxLoader singleton POINTER, not a getter (0x35f11c8): menu ctors load
// it with a plain mov from .data.
constexpr std::uint64_t kGFxLoaderSingleton = 402775;

// bool MovieFileExists(const char* path) (0xfb49a0): LoadMovie's own check,
// through the engine's resource locator, before it tries "Interface/%s.swf"
// and then "Interface/Exported/%s.gfx".
constexpr std::uint64_t kMovieFileExists = 82411;

// Scaleform's state bag (the GFx loader proper), at +8 in that singleton.
// Vtable slot 2 is SetState(type, state), slot 3 GetStateAddRef(type); type 4
// is the log. Layout from skse64 ScaleformState.h, whose bEnableGFXLog logger
// is installed the same way.
constexpr std::size_t kOffLoaderStateBag = 0x8;
constexpr std::size_t kStateBagSetStateSlot = 2;
constexpr std::size_t kStateBagGetStateSlot = 3;
constexpr std::uint32_t kGfxStateLog = 4;

// The Scaleform allocator singleton POINTER (0x3292490). Menus are allocated
// through it, at vtable slot 0x50: Alloc(this, size, 0).
//
// 🛑 The engine FREES a menu through this same allocator, so a menu from
// HeapAlloc is a crash at close, not at open.
constexpr std::uint64_t kScaleformAllocator = 412058;

// The Alloc slot in that allocator's vtable.
constexpr std::size_t kScaleformAllocSlot = 0x50;

// GFxMovieView::ScaleModeType for LoadMovie. Vanilla menus pass kNoBorder
// (3), which fills the viewport and CROPS whatever the aspect ratio does not
// fit: on a 3440x1440 display the 1280x720 stage scaled by 2.69 to the width
// and lost 247 px top and bottom -- measured as a 1580 px wide window running
// off the bottom of the screen. kShowAll fits the whole stage, aspect kept.
constexpr int kScaleModeShowAll = 1;
// VR draws a menu into a square view that its plane then widens, so each of its own menus fits the stage exactly.
constexpr int kScaleModeExactFit = 2;

// UIMessage::type values, read off the base IMenu::ProcessMessage (0xf21bd0
// on 1.6.659): it forwards ONLY type 6, whose data is a BSUIScaleformData
// holding the GFxEvent* at +0x10, to the movie's HandleEvent. Type 7 is a
// user event whose BSUIMessageData carries the event name ("Cancel") at
// +0x18.
constexpr std::uint32_t kMessageScaleformEvent = 6;
constexpr std::uint32_t kMessageUserEvent = 7;
constexpr std::size_t kMessageTypeOffset = 0x8;
constexpr std::size_t kMessageDataOffset = 0x10;
constexpr std::size_t kScaleformEventOffset = 0x10;
constexpr std::size_t kUserEventNameOffset = 0x18;

// What ProcessMessage returns: 0 consumed the message, 2 passes it on. The
// base returns 0 after HandleEvent and 2 for everything else.
constexpr std::uint32_t kResultHandled = 0;
constexpr std::uint32_t kResultPassOn = 2;

// GFxEvent::type, at +0. A GFxMouseEvent continues with x and y as floats at
// +4 and +8, then the button at +0x10. Types 1, 2, 3, 5 and 6 (move, down,
// up, key down, key up) were seen in game.
constexpr std::uint32_t kEventMouseMove = 1;
constexpr std::uint32_t kEventMouseDown = 2;
constexpr std::uint32_t kEventMouseUp = 3;
constexpr std::size_t kMouseEventXOffset = 0x4;
constexpr std::size_t kMouseEventButtonOffset = 0x10;
// A GFxKeyEvent (type 5 down) holds the key code (Windows' virtual key) at
// +4, the ASCII character at +8 and the modifier bits at +0x10 (CommonLibSSE
// GFxKeyEvent, sizeof 0x14).
constexpr std::uint32_t kEventKeyDown = 5;
constexpr std::size_t kKeyEventCodeOffset = 0x4;
constexpr std::size_t kKeyEventAsciiOffset = 0x8;
constexpr std::size_t kKeyEventModsOffset = 0x10;
// A GFxCharEvent (type 13, Scaleform's numbering, which types 1-6 above
// follow) holds the typed character, case and all, as a UTF-32 code at +4.
// Skyrim sends it only while text input is allowed.
constexpr std::uint32_t kEventChar = 13;
constexpr std::size_t kCharEventCodeOffset = 0x4;

// The ControlMap (SKSE's InputManager) singleton POINTER (0x30fda10 on
// 1.6.1170), and ControlMap::AllowTextInput(this, bool) (0xcd5910): a counter
// byte at +0x128 that it raises or lowers; while it is above 0 the game sends
// menus character events. Read off the function on 1.6.1170, where a menu
// closing calls it with false.
constexpr std::uint64_t kControlMapSingleton = 400863;
constexpr std::uint64_t kControlMapAllowTextInput = 68552;
constexpr std::size_t kOffControlMapTextInput = 0x128;
constexpr std::size_t kSeOffControlMapTextInput = 0x120;
constexpr std::size_t kVrOffControlMapTextInput = 0x140;

// GFxValue::SetString(this, const char*) (0x8c8830), which types a GFxValue as
// a string before SetVariable copies it into the movie. A GFxValue is 0x18
// bytes with its type at +8 and its data at +0x10.
constexpr std::uint64_t kGfxSetString = 51740;

// GFxMovieView vtable INDICES (skse64 ScaleformMovie.h), each confirmed
// against a byte offset the engine's own menus use:
//   SetVariable  0x10 -> [vt+0x80],  IMenu::NextFrame writes "CurrentTime"
//   GetVariable  0x11 -> [vt+0x88]
//   Invoke       0x17 -> [vt+0xb8]   (this, name, result, args, count); MSVC
//                lays overloads out in reverse, so 0x16 is the `fmt, ...` one
//   Advance      0x25 -> [vt+0x128], IMenu::NextFrame(this, dt, 2)
//   Render       0x26 -> [vt+0x130], MessageBoxMenu::Render's tail-jump
//   HandleEvent  0x2d -> [vt+0x168], IMenu::ProcessMessage's forward
//
// 🛑 These are INDICES. The first build added 0x10 to the vtable as a BYTE
// offset, which is slot 2 -- an unrelated getter -- so SetVariable never ran
// and every field stayed empty with nothing in the log to say so.
// CreateFunction 0x0f (view, out value, GFxFunctionHandler*, refCon): a native function as a movie value.
constexpr std::size_t kMovieViewCreateObjectSlot = 0x0d;
constexpr std::size_t kMovieViewCreateArraySlot = 0x0e;
constexpr std::size_t kMovieViewCreateFunctionSlot = 0x0f;
constexpr std::size_t kMovieViewSetVariableSlot = 0x10;
constexpr std::size_t kMovieViewGetVariableSlot = 0x11;
constexpr std::size_t kMovieViewInvokeSlot = 0x17;
constexpr std::size_t kMovieViewAdvanceSlot = 0x25;
// GetVisibleFrameRect 0x1F (skse64 ScaleformMovie.h, after Get/SetViewScaleMode
// and Get/SetViewAlignment at 0x1B-0x1E): the part of the stage on screen as
// left, top, right, bottom floats, returned through a hidden pointer.
constexpr std::size_t kMovieViewVisibleRectSlot = 0x1F;
constexpr std::size_t kMovieViewRenderSlot = 0x26;
constexpr std::size_t kMovieViewHandleEventSlot = 0x2d;

// GFxValue: 0x18 bytes, type at +8 (3 number, 4 string; bit 6 marks a value
// the movie owns), data at +0x10.
constexpr std::size_t kGfxValueSize = 0x18;
constexpr std::size_t kGfxValueTypeOffset = 0x8;
constexpr std::size_t kGfxValueDataOffset = 0x10;
constexpr std::uint32_t kGfxValueTypeMask = 0x8f;
constexpr std::uint32_t kGfxValueBool = 2;
constexpr std::uint32_t kGfxValueNumber = 3;
// A string's data is its `const char*`, or a pointer to one when managed.
constexpr std::uint32_t kGfxValueString = 4;
constexpr std::uint32_t kGfxValueObject = 6;
constexpr std::uint32_t kGfxValueDisplayObject = 8;
constexpr std::uint32_t kGfxValueManaged = 0x40;

}  // namespace tesruntime::ids
