// Address Library stable IDs for the shared engine services (engine.cpp,
// glide.cpp).
//
// Derived like every other ids.h: located in the GOG/AE 1.6.659 build and
// inverted through versionlib-1-6-659-0.bin, then checked to exist in
// versionlib-1-6-1170-0.bin, the Steam build the user plays.

#pragma once

#include <cstddef>
#include <cstdint>

namespace tesruntime::ids {

// BSFixedString::BSFixedString(const char*) (0xc60ac0) / ~BSFixedString (0xc60c30).
constexpr std::uint64_t kFixedStringCtor = 69161;
constexpr std::uint64_t kFixedStringDtor = 69164;

// The Game.GetFormFromFile Papyrus native (0x9adb30):
//   TESForm* (VM*, uint32 stack, void* tag, int32 formID, const BSFixedString& file)
// resolves a plugin-local id through the running load order.
constexpr std::uint64_t kGetFormFromFile = 55465;

// What Game.GetFormFromFile asks before resolving, on 1.6.1170 (0xa0c7e0): the
// TESDataHandler singleton POINTER (0x20f6320), TESFile* LookupModByName(
// handler, const char*) (0x1b8180), then the file's compile index, 0xFF when
// not loaded (+0x478 on AE, SE 1.5.97 and VR alike). A miss on either is what
// it reports as "File ... does not exist or is not currently loaded".
// See: docs/commentary/morrowind_runtime.md#a-plugin-not-loaded-is-asked-silently
constexpr std::uint64_t kDataHandler = 400269;
constexpr std::uint64_t kLookupModByName = 13731;
constexpr std::size_t kOffFileCompileIndex = 0x478;

// TESForm* LookupFormByID(uint32) (0x1a0b70), the body of Game.GetForm.
constexpr std::uint64_t kLookupFormByID = 14617;

// The Sound script's four natives, all registered against the class string
// 'Sound' in one function at 0x9eaeb0 on 1.6.659. Each id was inverted from
// the r9 pointer beside its name string and exists in all 12 shipped
// versionlibs:
//   int  Sound.Play(ObjectReference source)              0x9eaad0  member
//   bool Sound.PlayAndWait(ObjectReference source)       0x9eabf0  member
//   void Sound.StopInstance(int instance)                0x9ead70  global
//   void Sound.SetInstanceVolume(int instance, float v)  0x9eadc0  global
//
// Play RETURNS the playback instance id, which is the only handle StopSound
// and GetSoundPlaying have; without keeping it a sound can be started and
// never stopped.
// See: docs/commentary/morrowind_runtime.md#sound-opcodes
constexpr std::uint64_t kSoundPlay = 56740;
constexpr std::uint64_t kSoundPlayAndWait = 56741;
constexpr std::uint64_t kSoundStopInstance = 56742;
constexpr std::uint64_t kSoundSetInstanceVolume = 56743;

// TESObjectREFR* LookupReferenceByHandle(uint32* handle, NiPointer<TESObjectREFR>* out)
// (0x261e40), which holds a reference on what it hands out (ref_handle.cpp).
constexpr std::uint64_t kLookupByHandle = 17201;

// UIManager::AddMessage(this, BSFixedString* menu, u32 msgId, void* data)
// (0x170730). Identified by its pool arithmetic: [rcx+0x378] is poolUsed,
// compared against 0x40 = kPoolSize, and (poolUsed + 0x1c) << 5 lands on
// messagePool at 0x380 with stride 32. Inverts to the RVA SKSE hardcodes.
constexpr std::uint64_t kUIAddMessage = 13631;

// The UIManager singleton POINTER (0x20f8950 on 1.6.1170), read, never called.
constexpr std::uint64_t kUIManagerSingleton = 400445;

// ---------------------------------------------------------------------------
// Moving a reference (glide.cpp)
// ---------------------------------------------------------------------------

// ObjectReference.GetPositionX/Y/Z (0x9ce600/610/620) and GetAngleX/Y/Z
// (0x9ce0c0/0e0/100), one instruction each: `movss xmm0,[r8+off]`, the angle
// getters then multiplying by 180/pi. They never touch rcx, so the VM pointer
// is irrelevant to them.
//
// 🛑 The ANGLE getters return DEGREES while the field holds radians, and
// SetAngle takes degrees back -- so a get/set round trip needs no conversion,
// but reading the field directly does.
constexpr std::uint64_t kRefGetPositionX = 56178;
constexpr std::uint64_t kRefGetPositionY = 56179;
constexpr std::uint64_t kRefGetPositionZ = 56180;

// 🛑 THE ANGLE GETTERS HAVE NO STABLE ID ON A CURRENT BUILD. Ids 56162-56164
// exist on 1.6.659 and are GONE on 1.6.1170 -- measured against both
// versionlibs, and the live log showed all three UNRESOLVED, which silently
// broke every rotation (Rotate, RotateWorld, PositionCell's zRot, Face).
// Each is a 3-instruction leaf the Address Library stopped covering, so the
// field is read directly instead: rotation x/y/z are floats at these offsets
// on TESObjectREFR, immediately before the position triple at +0x54.
// See: docs/commentary/morrowind_runtime.md#the-angle-getters-have-no-id
constexpr std::size_t kOffRefRotX = 0x48;
constexpr std::size_t kOffRefRotY = 0x4c;
constexpr std::size_t kOffRefRotZ = 0x50;

// ObjectReference.SetPosition(float x, y, z) (0x9d1c60) and SetAngle (0x9d12d0)
// take ALL THREE axes, so a one-axis `SetPos` reads the other two back first.
// Unlike the getters these DO use rcx, to report "Cannot move the player
// because they are dead", so they need the real VM.
constexpr std::uint64_t kRefSetPosition = 56234;
constexpr std::uint64_t kRefSetAngle = 56224;

// ObjectReference.TranslateTo(x, y, z, ax, ay, az, speed, maxRotSpeed)
// (0x9d1f70, the latent native registered beside the "TranslateTo" string at
// 0x9d760d). Angles in degrees; it glides the loaded 3D without reloading it.
constexpr std::uint64_t kRefTranslateTo = 56237;

// ---------------------------------------------------------------------------
// Event sinks
// ---------------------------------------------------------------------------

// BSTEventSource<T>::AddEventSink(this, sink) (0x5dc8c0 on 1.6.1170), the one
// copy every event type shares and the RVA SKSE 2.2.6 hardcodes as
// EventDispatcher::AddEventSink_Internal. Verified by disassembly: it takes
// the lock at +0x48, reads the "dispatching" flag at +0x50, searches the sink
// array at +0 (or the add buffer at +0x18 while dispatching) and appends.
constexpr std::uint64_t kAddEventSink = 35182;

// ---------------------------------------------------------------------------
// The player
// ---------------------------------------------------------------------------

// PlayerCharacter's primary vtable (0x18ab9c0 on 1.6.1170, 0x19296c0 on
// 1.7.104), which TESRuntime's jail and MorrowindRuntime's skill cap both swap
// slots of.
constexpr std::uint64_t kPlayerVtable = 208040;

// ---------------------------------------------------------------------------
// In-mesh sequences (gamebryo_sequence.cpp)
// ---------------------------------------------------------------------------

// The way ObjectReference.PlayGamebryoAnimation (1.6.1170 0xa2ead0) plays an
// in-mesh sequence; addresses are 1.6.1170's. The NiControllerManager vtable
// (0x19b6980) a node's first controller must carry, the BSFixedString hash
// keying the manager's name map (+0x98 buckets, +0x7c capacity, +0x88
// sentinel) and NiControllerSequence::Activate (0xd92eb0), which refuses a
// sequence whose state (+0x68) is not inactive, so a running sequence is
// first stopped by NiControllerSequence::Deactivate(seq, easeOut, transition)
// (0xd93030) (docs/commentary/morrowind_runtime.md#object-animation).
constexpr std::uint64_t kControllerManagerVtable = 237541;
constexpr std::uint64_t kFixedStringHash = 68221;
constexpr std::uint64_t kSequenceActivate = 72463;
constexpr std::uint64_t kSequenceDeactivate = 72464;

// The weapon draw/sheathe (1.6.1170 0x69f780; three callers): moves every child
// of the sheath node to the hand node, or back. The sheath name comes from
// the anim-type table at 0x283020 (three callers; crossbow -> WeaponBow), the
// hand name from 0x283190 (docs/commentary/asset_convert_falloutnv.md#holster-draw).
constexpr std::uint64_t kWeaponMoveModel = 38000;
constexpr std::uint64_t kWeaponSheathName = 18062;

}  // namespace tesruntime::ids
