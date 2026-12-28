// Address Library stable IDs for everything FalloutRuntime touches: gun
// routing, the shot, the HUD counter, iron sights, gun parts and the dormant
// limb severing. The shared engine services' ids are in common/engine_ids.h.
//
// Every ID was derived by locating the target in the GOG/AE 1.6.659 build
// (the only non-DRM-packed copy, so the only one that disassembles
// statically) and inverting its RVA through versionlib-1-6-659-0.bin; each
// was then checked to exist in versionlib-1-6-1170-0.bin, the Steam build
// the user plays. Nothing here is a raw RVA.
//
// The facts each ID rests on are recorded in
// docs/commentary/asset_convert_falloutnv.md (#gun-graph, #dismemberment)
// and docs/commentary/tes_runtime_guns.md.

#pragma once

#include <cstddef>
#include <cstdint>

namespace tesruntime::ids {

// ---------------------------------------------------------------------------
// Gun routing (docs/commentary/asset_convert_falloutnv.md#gun-graph)
// ---------------------------------------------------------------------------

// int GetHandAnimType(TESForm*) (0x1927d0): the weapon anim type, 9 for a
// spell, 10 shield, 11 torch, anim type + 3 (12) for a crossbow. Every
// caller is patched so a gun WEAP answers 13, except the two below.
constexpr std::uint64_t kHandAnimType = 14220;

// The two callers that must keep seeing the vanilla type (12): the
// GetEquippedItemType script/condition function (0x2f5220, call at +0x5b)
// that the attack IDLE tree conditions on, and the Papyrus
// Actor.GetEquippedItemType native (0x989a60, call at +0x35).
// (docs/commentary/asset_convert_falloutnv.md#attack-event-idle-tree)
constexpr std::uint64_t kEquippedItemTypeCondition = 21677;
constexpr std::uint64_t kEquippedItemTypeNative = 54685;
constexpr std::size_t kEquippedItemTypeSpan = 0x100;

// bool BShkbAnimationGraph::SetVariableInt(graph, const BSFixedString&, int)
// (0xb2b770): the ONE routine that writes iRightHandType into a graph.
constexpr std::uint64_t kGraphSetVariableInt = 63609;
constexpr std::uint64_t kGraphSetVariableFloat = 63608;  // (graph, name, float) beside it

// The interned animation string table getter (0x110480): iLeftHandType at
// +0x388, iRightHandType at +0x390 (constructor 0x1dfc20, id 15908).
constexpr std::uint64_t kAnimStringTable = 11437;

// ---------------------------------------------------------------------------
// Gun fire (docs/commentary/tes_runtime_guns.md#the-shot)
// ---------------------------------------------------------------------------

// void TESObjectWEAP::Fire(weapon, TESObjectREFR* shooter, TESAmmo* ammo,
// AlchemyItem* poison, NiAVObject* nockedArrow) (0x2470b0): the launch the
// engine's ArrowReleaseHandler (0x75ee20, id 42859) makes after its
// weapon-type and attack-state checks. A null ammo reads the shooter's
// current ammo.
constexpr std::uint64_t kWeaponFire = 18102;
// bool IsGodMode() (0x737910): the byte `tgm` sets; the player's UseAmmo (vtable +0x690, VR +0x6a0) asks it first.
constexpr std::uint64_t kIsGodMode = 40501;

// InventoryEntryData* AIProcess::GetEquippedObject(process, bool left)
// (0x6b37f0): the entry whose first qword is the equipped form.
constexpr std::uint64_t kProcessEquipped = 39806;

// The BSTEventSink<BSAnimationGraphEvent> vtables of Character (0x1750180)
// and PlayerCharacter (0x17565e8), the subobject at +0x30 of the actor;
// slot 1 is Actor::ProcessEvent (0x645160, id 37997), shared by both. Every
// clip trigger and annotation the actor's graph raises passes through it.
constexpr std::uint64_t kCharacterAnimSinkVtable = 207890;
constexpr std::uint64_t kPlayerAnimSinkVtable = 208044;

// PlayerCharacter* singleton (0x2fbbb58).
constexpr std::uint64_t kPlayerSingleton = 403521;

// Papyrus natives, called the way the VM calls them (vm, stack, self, ...):
// Actor.EquipItem(form, preventRemoval, silent) (0x989160),
// ObjectReference.GetItemCount(form) -> int (0x9ce530),
// each read off its registration site's function pointer
// (docs/commentary/tes_runtime_guns.md#ammo-restriction).
constexpr std::uint64_t kEquipItemNative = 54661;
// Actor.UnequipItem(form, preventEquip, silent), the same shape.
constexpr std::uint64_t kUnequipItemNative = 54774;
// Actor.UnequipSpell(spell, casting source), the function its registration binds (0x9f0bb7 on 1.6.1170).
constexpr std::uint64_t kUnequipSpellNative = 54669;
// The combat AI's ranged-weapon item factory, and TESForm -> its BGSEquipSlot, which it files the item under.
constexpr std::uint64_t kCombatRangedItem = 44890;
constexpr std::uint64_t kEquipSlotOf = 14219;

// ActorEquipManager::EquipObject(manager, actor, item, ExtraDataList*, count, slot, queue, force, sounds, applyNow)
// (0x6c9820) and the manager's singleton pointer: the one equip that names a hand (gun_pair_ammo.cpp).
constexpr std::uint64_t kPairEquipObject = 38894;
constexpr std::uint64_t kPairEquipManager = 400636;
// That item's vtable, and the slot that rates it for a CombatController.
constexpr std::uint64_t kCombatRangedItemVtable = 210299;
constexpr std::size_t kCombatItemScoreSlot = 0x0c;
// The least and greatest distance the item is used at, read off its projectile (0x855ad0 on 1.6.1170).
constexpr std::uint64_t kCombatWeaponRange = 47332;
// The chance an NPC's ranged attack rolls (0x8dd860 on 1.6.1170), and the combat style's Offensive it reads.
constexpr std::uint64_t kRangedAttackChance = 50700;
constexpr std::uint64_t kCombatOffensive = 50637;
constexpr std::uint64_t kGetItemCountNative = 56173;
// Projectile::Launch(handle* out, LaunchData&) (0x7e46c0 on 1.6.1170), the call
// TESObjectWEAP::Fire makes at +0xe60. An alt-trigger projectile counts its float
// at +0x1a8 down each update and explodes at 0 (0x7ed986); the float there is
// the "not counting" sentinel until something arms it.
// See: docs/commentary/tes_runtime_guns.md#thrown
constexpr std::uint64_t kProjectileLaunch = 44108;
constexpr std::size_t kOffProjectileCountdown = 0x1a8;
constexpr std::size_t kOffProjectileBeep = 0x1ac;
// A thrown round's flight (docs/commentary/tes_runtime_guns.md#flight): Skyrim's
// GrenadeProjectile never moves itself, so its 3D gets the sequence the engine runs
// when an arrow drops (0x7df504..0x7df5af): 77867 (3D, true, true), SetMotionType
// 77866 (3D, 1 dynamic, true, true, true), 77875 (3D, true, true, false) and
// SetLinearVelocity 26008 (3D, game-unit velocity, true), after TESObjectREFR::InitHavok
// 19718 puts the body in the cell's world; the round's velocity sits at +0x104.
constexpr std::uint64_t kRefInitHavok = 19718;
constexpr std::uint64_t kNodeHavokFlag = 77867;
constexpr std::uint64_t kNodeSetMotionType = 77866;
constexpr std::uint64_t kNodeHavokEnable = 77875;
constexpr std::uint64_t kNodeSetLinearVelocity = 26008;
constexpr std::size_t kOffProjectileVelocity = 0x104;
constexpr std::uint32_t kMotionDynamic = 1;
// The mine trigger (docs/commentary/tes_runtime_guns.md#mines): the proximity
// check (0x7edef0) the projectile update calls, which arms +0x1a8 on an actor in
// range; BGSProjectile proximity (+0xa4) and timer (+0xa8); the round's shooter
// handle (+0x128); the ProcessLists singleton, high actor handles at +0x30, count +0x40.
constexpr std::uint64_t kProjectileProximityCheck = 44217;
constexpr std::size_t kOffProjectileProximity = 0xa4;
constexpr std::size_t kOffProjectileTimer = 0xa8;
constexpr std::size_t kOffProjectileShooter = 0x128;
// A beam's fade (docs/commentary/tes_runtime_guns.md#beams): BeamProjectile's vtable
// (0x18bf090 on 1.6.1170); its slot 192 (0x7cba10), run once the 3D loads, sets the
// fade flag (bit 5 of +0x1d4) only for a spell (+0x160) cast fire-and-forget.
constexpr std::uint64_t kBeamProjectileVtable = 209914;
constexpr std::size_t kBeamOnLoadedSlot = 192;
constexpr std::size_t kBeamOnLoadedSlotVr = 193;  // VR inserts a slot before it (0x75ed50)
constexpr std::size_t kOffProjectileFlags = 0x1d4;
constexpr std::uint32_t kProjectileFading = 0x20;
constexpr std::size_t kOffProjectileSpell = 0x160;
constexpr std::uint64_t kProcessListsSingleton = 400315;
constexpr std::size_t kOffHighActorHandles = 0x30;
constexpr std::size_t kOffHighActorCount = 0x40;
// Papyrus natives the trigger calls as (vm, stack, self, ...): Actor.IsDead,
// GetFactionReaction(other) -> 0 Neutral 1 Enemy 2 Ally 3 Friend, IsChild,
// IsFlying, IsGhost, Cell.IsInterior.
constexpr std::uint64_t kActorIsDeadNative = 54705;
constexpr std::uint64_t kActorFactionReactionNative = 54687;
constexpr std::uint64_t kActorIsChildNative = 54936;
constexpr std::uint64_t kActorIsFlyingNative = 54940;
constexpr std::uint64_t kActorIsGhostNative = 54942;
constexpr std::uint64_t kCellIsInteriorNative = 56056;
// Actor.IsSneaking and Actor.IsRunning, the same (vm, stack, self) shape: the
// gun spread's crouch and run terms.
constexpr std::uint64_t kActorIsSneakingNative = 54953;
constexpr std::uint64_t kActorIsRunningNative = 54952;
// The FNV gun spread formula Skyrim compiles and never calls (0x418a20 on
// 1.6.1170; every fGunSpread* setting), and the skill read it makes at +0x70
// (0x43fd00, (avOwner, av)). Projectile::LaunchData's yaw and pitch, which
// TESObjectWEAP::Fire stores at +0x48/+0x4c before its Launch call (0x287a84).
// See: docs/commentary/tes_runtime_guns.md#spread
constexpr std::uint64_t kGunSpreadFormula = 26440;
constexpr std::uint64_t kWeaponSkillValue = 27284;
constexpr std::size_t kOffLaunchYaw = 0x48;
constexpr std::size_t kOffLaunchPitch = 0x4c;
// TESObjectREFR position triple and parent cell.
constexpr std::size_t kOffRefPosition = 0x54;
constexpr std::size_t kOffRefCell = 0x60;

// The camera FOV path the console `fov` command takes (0x32ed80):
// PlayerCamera singleton (0x2f59608), the render camera state pointer
// (0x2fbbb20) handed to SetFOV(state, fov, force, camera, bool)
// (0x13e0110), the projection recompute (0x13b6080) and the two cached
// defaults it writes (0x1e94260 world, 0x1e94278 first person).
// (docs/commentary/tes_runtime_guns.md#own-the-click)
constexpr std::uint64_t kPlayerCamera = 400802;
constexpr std::uint64_t kRenderCameraState = 403513;
constexpr std::uint64_t kRenderSetFov = 106461;
constexpr std::uint64_t kFovRecompute = 105655;
constexpr std::uint64_t kCachedWorldFov = 388785;
constexpr std::uint64_t kCachedFirstFov = 388788;
// VR's `fov` handler (22949; VR 0x328930) writes PlayerCamera +0x158/+0x15c and, after storing each cached
// default (the value of the fDefaultWorldFOV / fDefault1stPersonFOV:Display settings, 8 into each), hands the
// setting to the setting-changed dispatcher (VR 0xd70210) with the calls at +0x140 and +0x154.
constexpr std::uint64_t kFovCommand = 22949;
constexpr std::size_t kVrFovNotifyWorldCall = 0x140;
constexpr std::size_t kVrFovNotifyFirstCall = 0x154;
constexpr std::size_t kOffSettingValue = 8;
// PlayerCamera::Update (0x8e29a0, four callers): its TESCamera::Update call
// (0x8e2b46) is where a camera mod rewrites the FOV each frame, so the zoom
// writes its own after the whole update (docs/commentary/tes_runtime_guns.md#zoom-camera-mods).
constexpr std::uint64_t kPlayerCameraUpdate = 50784;

// Actor::PerformAction (0x674eb0): resolves a BGSAction (ActorActionData:
// actor +8, BGSAction* +0x18 whose formEditorID sits at +0x20) through the
// idle tree, sends the event to the graph and applies the attack state
// (its callee 0x675460, id 39004). All five call sites are patched
// (docs/commentary/tes_runtime_guns.md#own-the-click).
constexpr std::uint64_t kPerformAction = 39002;

// bool FindActionIdle(manager, ActorActionData*) (0x65cd10 on 1.6.1170): walks the action's idle tree for the event
// to send, after kPerformAction's step (docs/commentary/tes_runtime_guns.md#force-equip).
constexpr std::uint64_t kActionIdle = 37147;

// bool PerformDefaultAction(Actor*, int defaultObject) (0x5b40b0 on 1.6.1170): builds the
// TESActionData for the action at that row of the default object table and runs it.
constexpr std::uint64_t kPerformDefaultAction = 34202;

// BSTempEffectDebris(this, TESObjectCELL*, float lifetime, const char* model, TESObjectREFR* source,
// NiPoint3* position, NiMatrix3* rotation, NiPoint3* linear, NiPoint3* angular, float scale, bool cached,
// bool counted) (0x4a2ea0 on 1.6.1170): a loose physics body that registers itself and fades out.
constexpr std::uint64_t kDebrisCtor = 30026;

// NiAVObject* GetObjectByName(NiAVObject* root, const BSFixedString&, bool)
// (0xd8bc20), the node lookup Actor::ProcessEvent itself uses
// (docs/commentary/tes_runtime_guns.md#quiver).
constexpr std::uint64_t kObjectByName = 76207;

// NiAVObject* CrossbowFiringNode(AIProcess*, holder** 3D) (0x70eb00): the
// "NPC R MagicNode [RMag]" a crossbow-type weapon fires from; its 11
// callers (Fire, aim, combat) are patched to a gun's ProjectileNode
// (docs/commentary/tes_runtime_guns.md#firing-node).
constexpr std::uint64_t kCrossbowFiringNode = 39834;
// void SetFiringNode(AIProcess*, NiAVObject*) (0x70e810): the node Actor::GetFireNode keeps once found; null
// makes it look again (docs/commentary/tes_runtime_guns.md#pair).
constexpr std::uint64_t kSetFiringNode = 39826;

// NiAVObject* BowNockNode(AIProcess*, holder** 3D) (0x70e8c0): the "WEAPON"
// node a bow's arrow is nocked in, which the arrow detach (38541) empties
// when the current ammo is an arrow; under a gun it is the gun's firing node
// (docs/commentary/tes_runtime_guns.md#arrow-detach).
constexpr std::uint64_t kBowNockNode = 39828;

// Gun parts play their in-mesh sequence through common/gamebryo_sequence.*,
// whose ids are in common/engine_ids.h
// (docs/commentary/asset_convert_falloutnv.md#gun-parts).

// The HUD ammo counter (docs/commentary/tes_runtime_guns.md#hud):
// HUDMenu::ProcessMessage (0x8bed60) invokes "ShowArrowCount" (the string
// at 0x17a1c70) through GFxMovieView::Invoke (0xf1ee90) with three
// GFxValues, the text one set with GFxValue::SetString (0x8c8830).
constexpr std::uint64_t kHudProcessMessage = 51612;
constexpr std::uint64_t kShowArrowCountName = 215397;
constexpr std::uint64_t kGfxInvoke = 82256;
constexpr std::uint64_t kGfxSetString = 51740;

// ---------------------------------------------------------------------------
// Limb severing (docs/commentary/asset_convert_falloutnv.md#dismemberment)
// ---------------------------------------------------------------------------

// void Actor::ApplyHit(Actor*, HitData*) (0x65d8c0): every melee and
// projectile hit lands here (8 callers, all patched).
constexpr std::uint64_t kApplyHit = 38586;
// bool ShouldQueue3DTask() (0x6d1ee0): true on a thread that must hand 3D work
// to the main thread; Actor::ApplyHit then queues the hit (0x655390) and returns,
// and the queued task calls ApplyHit again with a copy.
constexpr std::uint64_t kShouldQueue3DTask = 39033;

// void ReapplyDismemberment(Actor*) (0x62be90): the engine re-applies its
// ExtraDismemberedLimbs when an actor's 3D loads; both callers patched.
constexpr std::uint64_t kReapplyDismember = 37644;

// The severed-limb drop (legacy/sever_limb.cpp), each call as the engine's own
// dismember (id 37640, AE 0x685200; FNV Actor::DismemberLimb) makes it on its
// cloned limb. AE addresses:
//   NiObject* NiObject::Clone(NiObject*) (0xd17e90), its own cloning process
//   void Actor::FillBoneArray(Actor*, NiNode* limb, bool recursing) (0x684960)
//   bool Actor::IsSkinnedToLimb(Actor*, NiAVObject* geometry, NiNode* limb) (0x684840)
//   MemoryManager* GetSingleton() (0x11bba0), void* Allocate(mm, size, align, aligned) (0xcc40c0)
//   NiNode::NiNode(void* memory, u16 capacity) (0xd1cf40), NiObjectNET::SetName(obj, BSFixedString*) (0xd26280)
//   NiAVObject::Update(obj, NiUpdateData*) (0xd1bf70)
//   bhkWorld* TESObjectCELL::GetbhkWorld(cell) (0x2b8d30)
//   TESHavokUtilities::AddVelocity(obj, NiPoint3* game units, bool set) (0x3fdc20; kNodeSetLinearVelocity sets)
//   collision object of (0x3fe6e0), its rigid body (0x2f3b90), the body reset (0xe94850)
//   collision enable (0xea5980), the call with (obj, 0x20, true) (0xe8d740), kNodeSetMotionType (obj, 1 dynamic, ...)
//   on the body's limb children: remove (child, 1, 1) (0xe87150), disable (child, 1, 1, 1) (0xe879e0)
constexpr std::uint64_t kNiObjectClone = 70187;
constexpr std::uint64_t kFillLimbBones = 37635;
constexpr std::uint64_t kSkinnedToLimb = 37634;
constexpr std::uint64_t kMemoryManager = 11141;
constexpr std::uint64_t kMemoryAllocate = 68115;
constexpr std::uint64_t kNiNodeCtor = 70287;
constexpr std::uint64_t kNiSetName = 70507;
constexpr std::uint64_t kNiUpdate = 70251;
constexpr std::uint64_t kCellHavokWorld = 18995;
constexpr std::uint64_t kCollisionObjectOf = 26022;
constexpr std::uint64_t kRigidBodyOf = 20014;
constexpr std::uint64_t kRigidBodyReset = 78105;
constexpr std::uint64_t kCollisionEnable = 78383;
constexpr std::uint64_t kLimbHavokSetup = 78000;
constexpr std::uint64_t kHavokRemove = 77864;
// BSModelDB::Demand(path, entry**, args) (0xe03c00): loads "meshes\<path>" into the model database;
// 0 on success, the entry's NiNode at +0x28. Borrowed gore caps (sever_limb.cpp).
constexpr std::uint64_t kModelDemand = 75781;

// BGSBodyPartData* GetBodyPartData(Actor*) (0x604e00): the race's GNAM, or
// the default, exactly as the hit code resolves it.
constexpr std::uint64_t kActorBodyPartData = 37181;

// NiObject* NiRTTI cast(const NiRTTI*, NiObject*) (0x1d1440) and the
// BSDismemberSkinInstance NiRTTI object (0x30a84e0), the pair the engine's
// partition-visibility routine (0x62b680, id 37641) uses.
constexpr std::uint64_t kRttiCast = 15619;
constexpr std::uint64_t kDismemberSkinRtti = 410521;

// The ObjectReference Papyrus natives the limb drop uses (native callback
// pointers read off their registrations at 0x9d600c / 0x9d75bb / 0x9d33ef):
//   PlaceAtMe(VM*, stack, TESObjectREFR* self, TESForm*, int count, bool persist, bool disabled)
//   SetPosition(VM*, stack, TESObjectREFR* self, float x, float y, float z)
//   ApplyHavokImpulse(VM*, stack, TESObjectREFR* self, float x, y, z, float magnitude)
constexpr std::uint64_t kPlaceAtMe = 56203;
constexpr std::uint64_t kSetPosition = 56234;
constexpr std::uint64_t kApplyHavokImpulse = 56147;

// The gore effects (registered at 0xa361f7 / 0xa352fa in 1.6.1170):
//   SetScale(VM*, stack, TESObjectREFR* self, float scale)
//   PlayImpactEffect(VM*, stack, TESObjectREFR* self, BGSImpactDataSet*, BSFixedString* node,
//                    float pickX, float pickY, float pickZ, float pickLength, bool applyNodeRotation,
//                    bool useNodeLocalRotation)
constexpr std::uint64_t kSetScale = 56240;
constexpr std::uint64_t kPlayImpactEffect = 56208;
constexpr std::uint64_t kSpawnParticle = 30071;
// float ObjectReference.GetMass(VM*, stack, TESObjectREFR* self) (0xa2d290): the 3D's havok mass.
constexpr std::uint64_t kGetMass = 56176;

// ---------------------------------------------------------------------------
// The terminal screen (terminal.cpp)
// ---------------------------------------------------------------------------

// TESCondition::IsTrue(this, TESObjectREFR* subject, TESObjectREFR* target)
// (0x49f8f0 on 1.6.1170). Message.Show's native (0xa01620) walks the message's
// button list from +0x50 (BSSimpleList nodes {item, next}) and calls this on
// each button's conditions at +8 with the player as subject.
// See: docs/commentary/tes_runtime_terminals.md#conditions
constexpr std::uint64_t kConditionIsTrue = 29888;
constexpr std::size_t kOffMessageButtons = 0x50;
constexpr std::size_t kOffButtonConditions = 0x8;

// TESObjectREFR's base object.
constexpr std::size_t kOffRefBase = 0x40;

// A locked terminal's crosshair text (terminal_lock.cpp,
// docs/commentary/tes_runtime_terminals.md#lock-on-the-hud). Slot 76 of a base
// form's vtable is bool GetActivateText(base, TESObjectREFR*, BSString&):
// the activator's (0x274b60 on 1.6.1170) reads no lock; the door's (0x27e0d0)
// never uses its `this` and words a locked placement as "Unlock", its name and
// the lock level (sLockLevelName*), the same shape on 1.5.97 and VR.
constexpr std::uint64_t kActivatorVtable = 189485;
constexpr std::uint64_t kActivatorActivateText = 17703;
constexpr std::uint64_t kDoorVtable = 189666;
constexpr std::uint64_t kDoorActivateText = 17923;
constexpr std::size_t kActivateTextSlot = 76 * sizeof(void*);

// REFR_LOCK* TESObjectREFR::GetLock(ref) (0x2fad60): the placement's own lock,
// whose flags byte at +0x10 has 0x01 while locked (the door's text tests it).
constexpr std::uint64_t kRefGetLock = 20223;
constexpr std::size_t kOffLockFlags = 0x10;
constexpr std::uint8_t kLockLocked = 0x01;

// ---------------------------------------------------------------------------
// Pip-Boy sleeves (pipboy.cpp, docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves)
// ---------------------------------------------------------------------------

// void Biped::Update(Biped*, float, bool) (0x213580 on 1.6.1170): walks the 42
// entries, attaches each worn model and refreshes its partitions (the call
// to 0x218120 at +0x1ea passes the entry's model at entry +0x20). Two
// callers (0x3be272, 0x3be46d), both patched.
constexpr std::uint64_t kBipedUpdate = 15678;

// void Biped::PlaceAddon(Biped*, TESObjectARMO*, TESObjectARMA*, TESModel*,
// BGSTextureSet* skin) (0x213210 on 1.6.1170): files one armature into the
// entries of its slots. An ARMO claiming a slot itself evicts another ARMO there;
// an armature overwrites an ARMO-filed entry whatever its priority. One caller
// (0x277791), patched. (docs/commentary/asset_convert_falloutnv.md#worn-item-wins)
constexpr std::uint64_t kBipedPlaceAddon = 15677;

// Biped::AttachObject(Biped*, NiAVObject* model, part, int slot) (0x2166c0):
// a queued model load's completion (0x18d290, id 13001) attaches each of the
// 42 slots whose file has loaded through it. One caller, patched.
constexpr std::uint64_t kBipedAttachObject = 15701;

// Biped::AttachAmmo(Biped*, TESForm* ammo) (0x2154a0): files the equipped ammo in the last
// entry (41) and attaches its model. Four callers, all patched.
constexpr std::uint64_t kBipedAttachAmmo = 15688;

// ---------------------------------------------------------------------------
// Gun scripts (gun_script.cpp, docs/commentary/tes_runtime_guns.md#on-fire)
// ---------------------------------------------------------------------------

// void bhkWorld::AddEntities(bhkWorld*, hkpEntity** entities, std::uint32_t count) (0xe8a3f0), which adds a batch asleep
// through hkpWorld::addEntityBatch(hkpWorld*, hkpEntity* const*, int count, int activation) (0xb38130), and
// void hkpWorldOperationUtil::splitSimulationIsland(hkpWorld*, hkpSimulationIsland*) (0xb43ea0).
constexpr std::uint64_t kWorldAddEntities = 77930;
constexpr std::uint64_t kAddEntityBatch = 61306;
constexpr std::uint64_t kSplitIsland = 61513;

// std::uint32_t* Actor::GetCollisionFilterInfo(actor, std::uint32_t* out) (0x67e120): the character controller's.
constexpr std::uint64_t kActorCollisionFilter = 37560;
// void BSShaderManager::GetTexture(const char* path, bool demand, NiPointer<NiTexture>* out, bool heightMap)
// (0x1480030), which skse64's NiTextures.h calls LoadTexture.
constexpr std::uint64_t kLoadTexture = 105640;

}  // namespace tesruntime::ids
