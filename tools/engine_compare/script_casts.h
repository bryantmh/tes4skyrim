// Forced into every file of a script host: the world's objects are plain memory, so a cast asks the host what they are.
#pragma once
#include <windows.h>
#include <mmreg.h>
#include <dsound.h>
#include <memory>
#include <typeinfo>

class EffectSetting;
class MagicItem;
class SpellItem;
class TESGlobal;
class TESObjectREFR;
class TESQuest;

// The engine's form type number of an object, 0 when the host did not make it.
int TypeOf(const void* form);

// Whether a form of that type is a T; a class not listed here is never one.
template <class T> struct Is { static bool Type(int) { return false; } };
template <> struct Is<TESGlobal*> { static bool Type(int type) { return type == 4; } };
template <> struct Is<EffectSetting*> { static bool Type(int type) { return type == 12; } };
template <> struct Is<SpellItem*> { static bool Type(int type) { return type == 16; } };
template <> struct Is<MagicItem*> { static bool Type(int type) { return type == 15 || type == 16 || type == 25 || type == 40; } };
template <> struct Is<TESObjectREFR*> { static bool Type(int type) { return type >= 49 && type <= 51; } };
template <> struct Is<TESQuest*> { static bool Type(int type) { return type == 59; } };

template <class T, class U> T HostCast(U* form) { return Is<T>::Type(TypeOf(form)) ? (T)(void*)form : nullptr; }

#define dynamic_cast HostCast
