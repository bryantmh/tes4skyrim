// Address Library stable IDs and engine layouts for everything TESRuntime
// touches: jails, journal stage text, the crafting bench and the alchemy
// apparatus. The shared engine services' ids are in
// common/engine_ids.h.
//
// Each id was found in 1.6.1170, the Steam build the user plays, and checked
// against every shipped versionlib (tools/validate/stable_id_check.py). Nothing
// here is a raw RVA.

#pragma once

#include <cstddef>
#include <cstdint>

namespace tesruntime::ids {

// ---------------------------------------------------------------------------
// Jails (docs/commentary/tes_runtime_crime.md#nearest-jail)
// ---------------------------------------------------------------------------

// Papyrus natives, each found at its registration in 1.6.1170: the lea of the
// callback beside the lea of its name (ObjectReference ones store it at
// [rsi+0x50] after the name). Game.GetPlayer is shared with the Morrowind
// runtime's table. GetPositionX/Y are shared: common/engine_ids.h.
constexpr std::uint64_t kGetPlayer = 55469;
constexpr std::uint64_t kRefGetParentCell = 56632;
// Actor.GetRace (0x9f5340).
constexpr std::uint64_t kActorGetRace = 54930;
constexpr std::uint64_t kRefGetWorldSpace = 56636;
constexpr std::uint64_t kRefIsDisabled = 56639;
constexpr std::uint64_t kCellIsInterior = 56056;

// TESObjectREFR's IAnimationGraphManagerHolder vtable (1.6.1170 0x17ae6c8, the fourth of the class's four);
// slot 18 is GetGraphVariableBool (0x54c620). (anim_playing.cpp)
constexpr std::uint64_t kRefGraphHolderVtable = 190265;

// TESFaction crime data: TESObjectREFR* jail marker, follower wait marker,
// stolen-goods container and player-inventory container. TESFaction::Load
// (0x3ac9c0) stores the JAIL/WAIT/STOL/PLCN FormIDs there and InitItem
// (0x3ad2e0, vtable 0x17e1fc0 slot 19) resolves each to a reference.
constexpr std::size_t kFactionJail = 0x60;
constexpr std::size_t kFactionWait = 0x68;
constexpr std::size_t kFactionStolen = 0x70;
constexpr std::size_t kFactionInventory = 0x78;

// PlayerCharacter's vtable (engine_ids.h kPlayerVtable). Slot 186 is ServeTime
// (0x747740, id 40657; Game.ServeTime tail-calls it and nothing calls it
// directly): its first call fades out and sets kServeFadePending, its second
// passes the days and hands back the player-inventory chest. Slot 187 is
// PayCrimeGold(faction, goToJail, removeStolen) (0x747a10). kPlayerJailFaction
// is the faction whose jail holds the player. Both fields are 1.6.x offsets:
// read them through PlayerField (0x728 and 0xbed on 1.7.104).
constexpr std::size_t kVtServeTime = 186;
constexpr std::size_t kVtPayCrimeGold = 187;
constexpr std::size_t kPlayerJailFaction = 0x720;
constexpr std::size_t kPlayerServeFlags = 0xbe5;
constexpr std::uint8_t kServeFadePending = 0x10;

// ---------------------------------------------------------------------------
// Journal stage text. Everything below was read off the journal's objective
// builder (0x98a6a0 on 1.6.1170, 0x92b5f0 on 1.6.659 -- same offsets in both).
// See: docs/commentary/tes_runtime_journal.md#journal-stage-text
// ---------------------------------------------------------------------------

// The PlayerCharacter singleton POINTER (0x31874f8), read, never called.
constexpr std::uint64_t kPlayerSingleton = 403521;

// The player's objective array: every objective ever shown, oldest first, 16
// bytes each -- BGSQuestObjective* at +0, instance id at +8, state at +0xc.
// The journal walks it newest first. 1.6.x offsets: read them through
// PlayerField (0x590 and 0x5a0 on 1.7.104, in the same builder there, 0x9a1e00).
constexpr std::size_t kOffPlayerObjectives = 0x588;
constexpr std::size_t kOffPlayerObjectiveCount = 0x598;
constexpr std::size_t kShownObjectiveSize = 0x10;
constexpr std::size_t kOffShownInstance = 0x8;
constexpr std::size_t kOffShownState = 0xc;

// BGSQuestObjective: owning TESQuest* at +8, its authored index at +0x1c, and
// flags at +0x20, whose bit 0 is ORed With Previous.
constexpr std::size_t kOffObjectiveQuest = 0x8;
constexpr std::size_t kOffObjectiveIndex = 0x1c;
constexpr std::size_t kOffObjectiveFlags = 0x20;
constexpr std::uint8_t kObjectiveFlagOr = 0x1;

// TESForm's FormID at +0x14 and type at +0x1a; type 0x4d is QUST.
constexpr std::size_t kOffFormId = 0x14;
constexpr std::size_t kOffFormType = 0x1A;
constexpr std::uint8_t kFormTypeQuest = 0x4d;

// TESQuest: DNAM quest type at +0xdf (6 is Miscellaneous), and an array of
// per-instance records at +0x38 with its count at +0x48.
constexpr std::size_t kOffQuestType = 0xdf;
constexpr std::uint8_t kQuestTypeMisc = 6;
constexpr std::size_t kOffQuestInstances = 0x38;
constexpr std::size_t kOffQuestInstanceCount = 0x48;

// A per-instance record: its instance id at +0, and the CURRENT journal text
// as the stage index at +0x38 and which of that stage's log entries at +0x3a.
// The engine overwrites the pair at every stage that has a log entry.
constexpr std::size_t kOffInstanceStage = 0x38;
constexpr std::size_t kOffInstanceLogEntry = 0x3a;
constexpr std::size_t kInstanceRecordSize = 0x40;

// LookupFormByID(formId) -> TESForm* (0x1e01a0).
constexpr std::uint64_t kLookupFormById = 14617;

// The journal description builder (0x392ab0): (record, quest, BSString* out).
// Reads ONLY the record's instance id, stage and log entry, fetches that
// stage's text (0x3d1c70) and fills in alias names (0x392c80).
constexpr std::uint64_t kQuestInstanceText = 23896;

// The MenuManager singleton POINTER (0x20f6a00 on 1.6.1170), read, never
// called.
//
// 🛑 0xfa32f0 next door is the CONSTRUCTOR, not a getter: it takes placement
// memory in rcx. Calling it with no argument corrupts the manager.
// See: docs/commentary/morrowind_runtime.md#menu-registration
constexpr std::uint64_t kMenuManagerSingleton = 400327;

// MenuManager's open menus: IMenu* array at +0x110, count at +0x120 (read in
// 0xfa3e95 on 1.6.1170 and 0xf16d05 on 1.6.659). A menu's movie view is at
// IMenu+0x10.
constexpr std::size_t kOffMenuStack = 0x110;
constexpr std::size_t kOffMenuStackCount = 0x120;
constexpr std::size_t kOffMenuView = 0x10;

// GFxValue::ObjectInterface::SetMember(this, obj, name, value, isDisplayObj)
// (0xfae210) and ReleaseManaged(this, value, data) (0xfac750).
constexpr std::uint64_t kGfxSetMember = 82292;
constexpr std::uint64_t kGfxReleaseManaged = 82270;

// GFxMovieView slots, as INDICES (not byte offsets): CreateString(value,
// text), CreateObject(value, className, args, count), CreateFunction(value,
// handler, refcon), SetVariable (0x10 -> [vt+0x80]) and GetVariable (0x11 ->
// [vt+0x88]).
constexpr std::size_t kMovieViewCreateStringSlot = 0x0b;
constexpr std::size_t kMovieViewCreateObjectSlot = 0x0d;
constexpr std::size_t kMovieViewCreateFunctionSlot = 0x0f;
constexpr std::size_t kMovieViewSetVariableSlot = 0x10;
constexpr std::size_t kMovieViewGetVariableSlot = 0x11;
constexpr std::size_t kMovieViewInvokeSlot = 0x16;
// GFxValue::ObjectInterface::Invoke(iface, object, result, name, args, count, isDisplayObject): a method called on
// that object (fallout/ids.h kGfxInvoke). The view's Invoke by path does not bind `this` to the path's owner.
constexpr std::uint64_t kGfxObjectInvoke = 82256;

// GFxValue type at +8: masked, 3 is a number; bit 6 marks a value the movie
// owns and must be released.
constexpr std::uint32_t kGfxValueTypeMask = 0x8f;
constexpr std::uint32_t kGfxValueNumber = 3;
// An unmanaged C string (SKSE GFxValue::kType_String).
constexpr std::uint32_t kGfxValueString = 4;
constexpr std::uint32_t kGfxValueManaged = 0x40;
// A movie clip or other display object (SKSE GFxValue::kType_DisplayObject): SetMember must be told so.
constexpr std::uint32_t kGfxValueDisplayObject = 8;

// What asset_convert/ui/journal_patch.py sets on a patched movie's root, and
// where the runtime puts the object carrying its functions.
constexpr const char* kJournalPatchMarker = "_root.TESRT_Patched";
constexpr const char* kJournalFunctionsPath = "_root.TESRT_Runtime";

// DEPRECATED, to be removed: the same pair in a movie patched before the
// runtime split, when MorrowindRuntime served it.
constexpr const char* kLegacyJournalPatchMarker = "_root.MWRT_Patched";
constexpr const char* kLegacyJournalFunctionsPath = "_root.MWRT_Runtime";


// ---------------------------------------------------------------------------
// Alchemy apparatus and the crafting bench
// ---------------------------------------------------------------------------
// Every id below was read off 1.6.1170 and translated to 1.6.659, where the
// same code and offsets were confirmed.
// See: docs/commentary/tes_runtime_alchemy.md#alchemy-apparatus

// InventoryMenu's vtable (0x18f9998) and its slot 1, Accept (0x92d2a0): the
// call that registers the movie's callbacks, each through the processor's
// slot 1 as (processor, name, callback).
constexpr std::uint64_t kInventoryMenuVtable = 215494;
constexpr std::uint64_t kInventoryMenuAccept = 51850;
constexpr std::size_t kAcceptSlot = 0x8;

// The `ItemSelect` callback Accept registers (0x92d970). Its FxDelegate args
// hold the menu at +0x18; the menu holds its ItemList at +0x48.
constexpr std::uint64_t kInventoryItemSelect = 51856;
constexpr std::size_t kOffDelegateArgsHandler = 0x18;
// Its values (+0x28) and their count (+0x30): ItemSelect's one is the hand, 0 the right (id 23608's slot, 13F42) and
// 1 the left (23607's, 13F43); none is a plain activate. A GFxValue's type is masked 0x8f there, a number being 3.
constexpr std::size_t kOffDelegateArgsValues = 0x28;
constexpr std::size_t kOffDelegateArgsCount = 0x30;
constexpr double kSelectLeftHand = 1.0;
constexpr std::uint32_t kGfxTypeMask = 0x8f;
constexpr std::uint32_t kGfxTypeNumber = 3;

// void SendInventoryUpdate(TESObjectREFR* owner, TESBoundObject* item) (0x976a80): the message the engine posts to
// the open item menu after an equip (called from the equip manager, 38929). An item updates that item's row; none
// rebuilds the list (InventoryMenu::ProcessMessage 51848, message 8, 0x92cf79).
constexpr std::uint64_t kInventoryUpdate = 52849;
constexpr std::size_t kOffInventoryItemList = 0x48;
// VR's InventoryMenu fields sit 0x28 higher: its ItemSelect (0x8bb9c0) tests +0xa8 where AE tests +0x80, and the
// item handler it jumps to (0x8bd650) loads the ItemList from +0x70. SE 1.5.97 reads +0x48 as AE does.
constexpr std::size_t kVrOffInventoryItemList = 0x70;

// The `CloseTweenMenu` callback Accept registers (0x92d920), which the
// inventory's own full exit calls: TweenMenu stays OPEN, hidden, under an
// inventory it opened, and this posts it kMessage_Close and marks the
// inventory at +0x81. Takes the same FxDelegate args as ItemSelect.
constexpr std::uint64_t kInventoryCloseTween = 51855;

// ItemList::GetSelectedItem (0x8ef5d0): the highlighted entry, whose first
// field is the item's form.
constexpr std::uint64_t kItemListSelected = 51018;

// Actor.IsInCombat (0x9f54a0), found at its registration beside "IsInCombat".
constexpr std::uint64_t kActorIsInCombat = 54945;

// CraftingMenu's vtable (0x18f50c8) and slot 4, ProcessMessage (0x900200).
// On kMessage_Open it reads the player's furniture, switches on the bench
// type at base+0xe0, and for 5 (Alchemy) allocates 0x1a0 bytes and calls the
// AlchemyMenu constructor (0x903120) with (this+0x10 movie, furniture base).
// It stores the sub-menu at +0x30, calls 0x96fe40(0xf6), registers the
// sub-menu with the FxDelegate at +0x28 (0xfbe870) and calls its slot 2.
// Bench types 3 and 4 (Enchanting, Enchant Experiment) share one case: 0x220
// bytes, the EnchantConstructMenu constructor (0x904f90; 0x8a6ee0 on 1.6.659)
// with the same arguments, help id 0xf3.
constexpr std::uint64_t kCraftingMenuVtable = 215111;
constexpr std::uint64_t kCraftingMenuProcessMessage = 51200;
constexpr std::size_t kProcessMessageSlot = 0x20;
constexpr std::uint64_t kAlchemyMenuCtor = 51239;
constexpr std::uint64_t kEnchantMenuCtor = 51242;
constexpr std::uint64_t kCraftingHelpId = 52692;
constexpr std::uint32_t kAlchemyHelp = 0xf6;
constexpr std::uint32_t kEnchantHelp = 0xf3;
constexpr std::size_t kEnchantMenuSize = 0x220;
constexpr std::uint64_t kDelegateAddHandler = 82638;
constexpr std::size_t kAlchemyMenuSize = 0x1a0;
constexpr std::size_t kOffCraftingMovie = 0x10;
constexpr std::size_t kOffCraftingDelegate = 0x28;
constexpr std::size_t kOffCraftingSubMenu = 0x30;
constexpr std::size_t kSubMenuShowSlot = 2;
// VR's ProcessMessage (0x88e0c0 on 1.4.15) builds the same sub-menus with the same sizes, movie, delegate and show
// slot, but keeps the sub-menu at +0x50 and passes help ids 0xfa (Enchanting) and 0xfd (Alchemy). SE 1.5.97's
// (0x862c80) matches AE.
constexpr std::size_t kVrOffCraftingSubMenu = 0x50;
constexpr std::uint32_t kVrAlchemyHelp = 0xfd;
constexpr std::uint32_t kVrEnchantHelp = 0xfa;

// AlchemyMenu's vtable (0x18f5858) and slot 5 (0x90d010), its user-event
// handler, handed a BSFixedString*. The name at UserEvents+0x300 -- what
// CraftButtonPress sends, and the craft key -- starts a brew (0x909a30).
// The UserEvents singleton POINTER is 0x315cc30.
constexpr std::uint64_t kAlchemyMenuVtable = 215210;
constexpr std::uint64_t kAlchemyMenuUserEvent = 51377;
constexpr std::size_t kUserEventSlot = 0x28;
constexpr std::uint64_t kUserEventsSingleton = 402638;

// EnchantConstructMenu's vtable (0x18f5650) and slot 5 (0x90d2d0), its user-event handler. The craft event asks
// sEnchantItem when an item (+0x170), a soul gem (+0x178) and enchantments (array +0x180, count +0x190) are chosen
// on a page other than 0, Disenchant (+0x20c). Yes runs 0x90a7e0: an item entry's kind (+0xc) is 1 for a weapon and
// 4 for armor, the effects are the array of EffectItem at +0x1b8, and the last step is the player's AdvanceSkill.
// The same offsets on 1.5.97 (0x86ee80), VR (0x89a410) and 1.7.104 (0x923350).
constexpr std::uint64_t kEnchantMenuVtable = 215180;
constexpr std::uint64_t kEnchantMenuUserEvent = 51379;
constexpr std::size_t kOffEnchantItem = 0x170;
constexpr std::size_t kOffEnchantSoul = 0x178;
constexpr std::size_t kOffEnchantChosen = 0x190;
constexpr std::size_t kOffEnchantEffects = 0x1b8;
constexpr std::size_t kOffEnchantPage = 0x20c;
constexpr std::size_t kOffEnchantItemKind = 0xc;
constexpr std::uint32_t kEnchantItemArmor = 4;
constexpr std::size_t kOffArrayCount = 0x10;

// The test runner's `press` (harness only; AE ids, as tools/live/attack_button.py): the input event source
// POINTER, whose sinks (PlayerControls, MenuControls, SKSE's) are a BSTArray at +0 (data) with its count at
// +0x10; each sink's ProcessEvent is vtable slot 1, (sink, InputEvent* const*, source). A ButtonEvent: device
// +0x8, type +0xC (0 button), next +0x10, user event +0x18 (BSFixedString), id code +0x20, value +0x28, held
// seconds +0x2c; its vtable is found by RTTI name.
// See: docs/commentary/headless_testing.md#attack-button
constexpr std::uint64_t kInputEventSource = 402776;
// Forward held is Auto-Move on: the input sink zeroes the movement axes each frame and a held key sends its event
// every frame, but the runner ticks every 33 ms (a rope climbed 6 units in 8 s, rg-62). The PlayerControls
// singleton POINTER (400864) and PlayerControlsData.autoMove (+0x48; see morrowind/plugin/ids.h).
constexpr std::uint64_t kPlayerControlsSingleton = 400864;
constexpr std::size_t kOffPlayerControlsAutoMove = 0x48;
constexpr std::size_t kOffSinkCount = 0x10;
constexpr std::size_t kProcessEventSlot = 1;
constexpr std::size_t kOffUserEventCraft = 0x300;

// Vanilla CraftingAlchemyWorkbench (Skyrim.esm 000BAD0C), WBDT 05 10: bench
// Alchemy, skill Alchemy. The furniture base the alchemy sub-menu is built on.
constexpr std::uint32_t kAlchemyWorkbench = 0x000BAD0C;

// Vanilla CraftingEnchantingWorkbench (Skyrim.esm 000BAD0D), WBDT 03 17: bench
// Enchanting, skill Enchanting.
constexpr std::uint32_t kEnchantingWorkbench = 0x000BAD0D;

// AlchemyMenu::ModEffectivenessFunctor's vtable (0x18f5840) and its slot 1
// (0x906e90), which sets each effect's final magnitude and duration: entry
// point 66 and the skill factor, then Effect::SetMagnitude / SetDuration.
constexpr std::uint64_t kEffectivenessVtable = 215208;
constexpr std::uint64_t kEffectivenessApply = 51289;
constexpr std::size_t kEffectivenessSlot = 0x8;

// Effect accessors (0x143310, 0x143330, 0x1433d0, 0x1433f0). The getters read
// 0 and the setters refuse when the effect has No Magnitude / No Duration;
// the setters then recompute the effect's cost.
constexpr std::uint64_t kEffectGetMagnitude = 11007;
constexpr std::uint64_t kEffectSetMagnitude = 11008;
constexpr std::uint64_t kEffectGetDuration = 11011;
constexpr std::uint64_t kEffectSetDuration = 11012;

// Effect+0x10 is its EffectSetting; that holds DATA.Flags at +0x68 and the
// float base cost at +0x6c, which the cost recompute (0x143660) reads.
constexpr std::size_t kOffEffectSetting = 0x10;
constexpr std::size_t kOffEffectFlags = 0x68;
constexpr std::size_t kOffEffectBaseCost = 0x6c;

// The registered menu names the apparatus closes and opens.
constexpr const char* kInventoryMenuName = "InventoryMenu";
// The other menus SkyUI draws item lists in (item_icons.cpp).
constexpr const char* kContainerMenuName = "ContainerMenu";
constexpr const char* kBarterMenuName = "BarterMenu";
constexpr const char* kGiftMenuName = "GiftMenu";
constexpr const char* kCraftingMenuName = "Crafting Menu";

// Debug.Notification(string) (0xa07340), global, the callback stored beside
// "Notification": the same shape as Debug.MessageBox one id before it. What
// OpenMW's buttonless messageBox is.
constexpr std::uint64_t kDebugNotification = 55377;

// The Scaleform allocator singleton POINTER (0x3292490) and its Alloc slot,
// Alloc(this, size, 0), through which the engine allocates and FREES menus.
constexpr std::uint64_t kScaleformAllocator = 412058;
constexpr std::size_t kScaleformAllocSlot = 0x50;

constexpr const char* kSkyrimMaster = "Skyrim.esm";

// UIMessage::type sits at +8. ProcessMessage returns 0 when it consumed the
// message.
constexpr std::size_t kMessageTypeOffset = 0x8;
constexpr std::uint32_t kResultHandled = 0;

// ObjectReference.GetItemCount, found at its registration in 1.6.1170.
constexpr std::uint64_t kRefGetItemCount = 56173;

// ActorValue 16 is Alchemy (Health is 24, engine.h kActorValueHealth).
constexpr int kActorValueAlchemy = 16;

// ---------------------------------------------------------------------------
// Headless quest cases (test_game.cpp,
// docs/commentary/headless_testing.md#tes4-quest-cases). Read off 1.6.1170 and
// checked on 1.6.659.
// ---------------------------------------------------------------------------

// ObjectReference.Activate(akActivator, abDefaultProcessingOnly),
// ObjectReference.AddItem(akItem, count, silent) and Is3DLoaded(), the
// callbacks registered beside their names (the Morrowind runtime's ids.h).
constexpr std::uint64_t kRefActivate = 56139;
constexpr std::uint64_t kRefAddItem = 56145;
// The Inventory Menu's equip (1.6.1170): ActorEquipManager::EquipObject (38894, 0x6c9820; this = the singleton
// 400636) takes (actor, item, ExtraDataList*, count, slot, queue, force, sounds, applyNow). The menu passes the
// stack's ExtraDataList, whose unique ID routes the equip event to the item's own script; Papyrus Actor.EquipItem
// passes none (r9 = 0 at 0x9e7f4e), so an inventory item's OnEquipped never runs from it. The player's stacks:
// ExtraDataList::GetInventoryChanges (11717) on ref+0x70 (kOffRefExtraList), entries listed at +0, each {form +0, ExtraDataLists +8}.
// See: docs/commentary/headless_testing.md#equip-is-the-inventory-menus
constexpr std::uint64_t kEquipManagerSingleton = 400636;
constexpr std::uint64_t kEquipObject = 38894;
constexpr std::uint64_t kExtraListInventoryChanges = 11717;
constexpr std::size_t kOffEntryObject = 0x0;
constexpr std::size_t kOffEntryExtraLists = 0x8;
constexpr std::uint64_t kRefIs3DLoaded = 56188;
// What the console's SetPos calls (1.6.1170 0x349cc1): QueueTask(queue, opcode, ref, axis char, value) at 0x654bb0,
// the queue being the pointer at 0x31993a0.
// See: docs/commentary/headless_testing.md#a-follow-move-is-a-setpos-outdoors
constexpr std::uint64_t kQueueTask = 36893;
constexpr std::uint64_t kTaskQueueSingleton = 403759;
constexpr std::uint32_t kTaskSetPos = 0x1007;

// The process lists (1.6.1170 0x767ba0, 0x76e5c0, 0x69cac0) and their two locks: the pending list's at 0x319c2a8, the
// arrays' at 0x319c2b0. Test runs only.
// See: docs/commentary/headless_testing.md#process-list-deadlock
constexpr std::uint64_t kListsAddActor = 41290;
constexpr std::uint64_t kListsQueueActor = 41343;
constexpr std::uint64_t kActorProcessSetUp = 37972;
constexpr std::uint64_t kListsPendingLock = 404440;
constexpr std::uint64_t kListsArrayLock = 404442;

// MenuManager::IsMenuOpen(manager, BSFixedString*) (0xfa37b0).
constexpr std::uint64_t kMenuManagerIsMenuOpen = 82074;

// MenuManager: the count of open menus that pause the game at +0x160, and the
// registered-menu table: capacity at +0x134, 0x20-byte entries at +0x150,
// each the interned name at +0, the IMenu* at +8 and the chain link at +0x18
// (the Morrowind runtime's EngineMenuObject). IMenu flags at +0x1c, bit 0
// pauses the game.
constexpr std::size_t kOffMenuNumPauseGame = 0x160;
constexpr std::size_t kOffMenuTableCapacity = 0x134;
constexpr std::size_t kOffMenuTableEntries = 0x150;
constexpr std::size_t kMenuTableEntrySize = 0x20;
constexpr std::size_t kOffMenuEntryMenu = 0x8;
constexpr std::size_t kOffMenuEntryNext = 0x18;
constexpr std::size_t kOffMenuFlags = 0x1c;
constexpr std::uint32_t kMenuPausesGame = 0x1;

// The MenuTopicManager singleton POINTER (0x3137778, 0x2f93598 on 1.6.659).
// Its listed topics: a node list at +0x20 (item at +0, next at +8), whose
// first node is skipped when the byte at +0xb7 is set -- the walk
// SelectTopic (0x5dfa50) makes to turn a clicked index into a topic. Each
// item starts with its text: a char* at +0 and a u16 length at +8 (0xffff
// means NUL-terminated), what PopulateDialogueList (0x914de0) hands the movie.
constexpr std::uint64_t kMenuTopicManager = 401099;
constexpr std::size_t kOffTopicList = 0x20;
constexpr std::size_t kOffTopicSkipFirst = 0xb7;
// Whom the open conversation is with: the speaker's reference handle at +0x68. A handle's low 20 bits are
// the reference's handle index, which the reference keeps above the 11 count bits of its u32 at +0x28
// (measured live: speaker 0x00110AD7, that actor's +0x28 = 0x0856BC04).
constexpr std::size_t kOffTopicSpeaker = 0x68;
// The line whose choices the manager lists next, as its choice-list builder (35287: 0x5e1830 on 1.6.1170,
// 0x594010 on 1.6.659) finds it: the item a node at +0x18 points to, else the item at +0x38. An item names its
// INFO at +0x30, valid while its byte +0x10 is set and +0x48 is clear. The INFO's choices come from the lookup
// 25659 (0x3ed950: TESTopicInfo* -> its choice-topic list, null without one).
constexpr std::size_t kOffTopicSelectedNode = 0x18;
constexpr std::size_t kOffTopicFallbackItem = 0x38;
constexpr std::size_t kOffItemHasInfo = 0x10;
constexpr std::size_t kOffItemInfo = 0x30;
constexpr std::size_t kOffItemNoChoices = 0x48;
constexpr std::uint64_t kInfoChoices = 25659;
// The in-dialogue idle countdown on an actor's AIProcess (actor +0xF8, +0xF0 before AE: ActorField): 39301 reads
// it, 39302 adds to it (1.6.1170 0x6e0a00 / 0x6e0a20, both on process +0x10 -> +0x340). The engine fills it from
// fAIInDialogueModewithPlayerTimer when a conversation starts (0x66085e) and on each new topic (0x67a307), and
// the conversation ends when it runs out.
constexpr std::size_t kOffActorProcess = 0xf8;
// AIProcess::middleHigh, and the handle of the furniture the actor uses in it (0x7127c0; +0x208 on SE, VR, 1.7 too).
constexpr std::size_t kOffProcessMiddleHigh = 0x8;
constexpr std::size_t kOffOccupiedFurniture = 0x208;
constexpr std::uint64_t kDialogueIdleLeft = 39301;
constexpr std::uint64_t kDialogueIdleAdd = 39302;
constexpr std::uint32_t kHandleIndexMask = 0xfffff;
constexpr std::size_t kOffRefHandleCount = 0x28;
constexpr int kHandleIndexShift = 11;

// An actor's sit/sleep state: bits 14..17 of its u32 at +0xC8 (measured live, equal to GetSitting). TESNPC::Activate
// (1.6.1170 0x3b9846) swallows a player's activation while it is anything but 0 (standing), 3 (sitting) or
// 7 (sleeping): an NPC sitting down or getting up ignores the click.
constexpr std::size_t kOffActorState1 = 0xc8;
constexpr int kSitStateShift = 14;
constexpr std::uint32_t kSitStateMask = 0xf;

// The Dialogue Menu's movie callbacks, registered beside 'TopicClicked' and
// 'CloseMenu' (0x914690): TopicClicked (0x914880) takes one number, the
// clicked index, and selects it; CloseMenu (0x914980) is the player leaving.
// MessageBoxMenu's buttonPress (0x94bbe0) takes the button index. Each is
// called with FxDelegateArgs: the handler (the menu) at +0x18, the GFxValue
// array at +0x28 and its count at +0x30. A GFxValue is 0x18 bytes, its type
// at +8 (3 is a number) and the double at +0x10.
// The engine's queue of message boxes waiting to show (the open one is last): a BSTArray of MessageBoxData*
// with its u32 count at +0x10, read by buttonPress (0x8ecc88 on 1.6.659). A box keeps its body BSString at
// +0x10 and its button BSTArray's u32 size at +0x30 (measured live: Blade1Script's notice, 1 button "OK").
constexpr std::uint64_t kMessageBoxQueue = 406362;
constexpr std::size_t kOffQueueCount = 0x10;
constexpr std::size_t kOffBoxBody = 0x10;
constexpr std::size_t kOffBoxButtonCount = 0x30;
constexpr std::uint64_t kDialogueTopicClicked = 51509;
constexpr std::uint64_t kDialogueCloseMenu = 51511;
// The player's own voice (legacy/player_voice.cpp). TopicClicked calls SelectTopic, then 35283 (0x5e0f10) to start what
// the node at +0x18 selected; 'SkipText' (0x914840) calls 35290 (0x5e1ba0), both under the lock at manager +0x40.
// The end of a line queues the menu's list message (0x9770c0, told whether the manager's +0x30 names a response); its
// ProcessMessage (0x9142b0) answers with one call to 0x914de0, which has the movie list the topics anew and take a pick.
// A sound file is played as 0x551ba0 does: its BSResource::ID made from the path (0xd0f4c0), a handle built from that
// (0xcb0ff0) on the audio manager (0xcb0490), then Play (0xcaf450), Stop (0xcaf520) or a category (0xcaf610).
constexpr std::uint64_t kDialogueSkipText = 51508;
constexpr std::uint64_t kDialogueProcessMessage = 51506;
constexpr std::uint64_t kDialogueListTopics = 51515;
constexpr std::uint64_t kDialogueQueueList = 52857;
constexpr std::size_t kOffTopicLastInfo = 0x30;
constexpr std::uint64_t kStartTopic = 35283;
constexpr std::uint64_t kSkipResponse = 35290;
constexpr std::uint64_t kResourceIdFromPath = 69971;
constexpr std::uint64_t kAudioManager = 67652;
constexpr std::uint64_t kBuildSoundFromFile = 67664;
constexpr std::uint64_t kSoundHandlePlay = 67616;
constexpr std::uint64_t kSoundHandleStop = 67619;
constexpr std::uint64_t kSoundHandleCategory = 67623;
// What a voice with a place in the world sets on its handle (0x67b52c): the output model (0xcaf660, a BGSSoundOutput at
// +0x20) and the position (0xcaf840); its volume (0xcaf6d0); its length in ms, 0 until the file is open (0xcaf810); and
// where in it to start, in ms (0xcafac0, message 0x2d, held back until the file is open).
constexpr std::uint64_t kSoundHandleModel = 67624;
constexpr std::uint64_t kSoundHandleVolume = 67626;
constexpr std::uint64_t kSoundHandleDuration = 67630;
constexpr std::uint64_t kSoundHandlePosition = 67631;
constexpr std::uint64_t kSoundHandleSeek = 67638;
constexpr std::uint64_t kMessageBoxButtonPress = 52279;
constexpr std::size_t kOffFxHandler = 0x18;
constexpr std::size_t kOffFxArgs = 0x28;
constexpr std::size_t kOffFxArgCount = 0x30;
constexpr std::size_t kGfxValueSize = 0x18;
constexpr std::size_t kOffGfxType = 0x8;
constexpr std::size_t kOffGfxNumber = 0x10;
constexpr std::uint32_t kGfxNumber = 3;

constexpr const char* kDialogueMenuName = "Dialogue Menu";
// The vanilla Dialogue Menu movie's cancel method: what Tab, Escape and its Exit button call.
constexpr const char* kDialogueCancelPath = "_root.DialogueMenu_mc.onCancelPress";
constexpr const char* kMessageBoxMenuName = "MessageBoxMenu";
constexpr const char* kLoadingMenuName = "Loading Menu";
constexpr const char* kTutorialMenuName = "Tutorial Menu";
// `rest` (legacy/test_game.cpp), as the Morrowind runtime's ids.h: the Sleep/Wait menu toggle (0x95e0d0;
// `sleeping` false is the Wait key's call), then the hours slider and OK the menu's own movie reads.
constexpr std::uint64_t kToggleSleepWaitMenu = 52490;
constexpr const char* kSleepWaitMenuName = "Sleep/Wait Menu";
constexpr const char* kSleepHoursPath = "_root.SleepWaitMenu_mc.HoursSlider.value";
constexpr const char* kSleepOkPath = "_root.SleepWaitMenu_mc.onOKPress";

// SubtitleManager::AddSubtitle(manager, TESObjectREFR* speaker, const char*
// text, bool force) (0x96cb00, 0x90d8c0 on 1.6.659): where every spoken line
// starts showing -- conversation, bark, scene or Say. Six `call` sites, no
// jump or stored pointer to it. It skips the player and every line while
// bGeneralSubtitles and bDialogueSubtitles are both off.
constexpr std::uint64_t kAddSubtitle = 52626;

// The path request Actor.PathToReference makes (0x696dd0, 0x63cae0 on
// 1.6.659): int (Actor*, TESObjectREFR* target, float speed 0-1), -1 when no
// path starts. The native registers its Papyrus stack to resume when the path
// ends; called directly, nothing waits on it.
constexpr std::uint64_t kActorPathTo = 37893;

// Game.SetPlayerAIDriven(bool) and Game.ForceThirdPerson(), so the player
// follows a path; ObjectReference.PlaceAtMe and Delete for the point a walk
// to `x y z` aims at, an XMarker (Skyrim.esm 0x3B). The Morrowind runtime's
// ids.h.
constexpr std::uint64_t kGameSetPlayerAIDriven = 55577;
constexpr std::uint64_t kGameForceThirdPerson = 55565;
constexpr std::uint64_t kRefPlaceAtMe = 56203;
constexpr std::uint64_t kRefDelete = 56154;
// ObjectReference.MoveTo(target, xOffset, yOffset, zOffset, matchRotation): `approach`.
constexpr std::uint64_t kRefMoveTo = 56199;
// Actor.StartSneaking(): `sneak`. It acts only for the player (the console's SetForceSneak flag sneaks an NPC,
// never the player). Registration callback RVA 0x9eb800 on 1.6.1170 (papyrus_native_locate.py StartSneaking).
constexpr std::uint64_t kActorCombatState = 54679;
constexpr std::uint64_t kActorCurrentPackage = 54681;
constexpr std::uint64_t kActorStartSneaking = 54778;
constexpr std::uint32_t kXMarker = 0x3B;

// SetNoRumors (no_rumors.cpp), as the engine's own script command does it (1.6.1170 0x3585a0): when the value
// equals the base's ACBS No Rumors bit (TESNPC +0x38, bit 0x2000), 11808 (0x164060) removes the reference's
// ExtraHasNoRumors from its extra list at +0x70, else 11807 (0x163f70) sets it; then TESForm::AddChange (slot 10)
// marks 0x80000000 so the save keeps it. GetNoRumors (0x661480) reads the extra first, else that bit.
constexpr std::uint64_t kSetHasNoRumors = 11807;
constexpr std::uint64_t kRemoveHasNoRumors = 11808;
constexpr std::size_t kOffRefBaseForm = 0x40;
constexpr std::size_t kOffRefExtraList = 0x70;
constexpr std::size_t kOffActorBaseFlags = 0x38;
constexpr std::uint32_t kActorBaseNoRumors = 0x2000;
constexpr std::size_t kVtAddChange = 10;
constexpr std::uint32_t kChangeNoRumors = 0x80000000;

// ---------------------------------------------------------------------------
// Low-process movement queue (legacy/movement_queue.cpp,
// docs/commentary/tes_runtime_movement_queue.md#pool-overflow-deadlock)
// ---------------------------------------------------------------------------

// ProcessLists::QueueMovementUpdate(lists, Actor*) (1.6.1170 0x768db0): takes a node from the 1024-node pool
// (PoolPop 41507 on kMovementPool), stores the actor's handle (37476) in it and pushes it on kMovementQueue
// (QueuePush 41497); with the pool empty it runs the actor's MovementControllerNPC drain (41717 on *37792)
// inline. Called (`call rel32`) by the low-process actor updates 37347 (+0x4dc) and 37351 (+0xfa).
constexpr std::uint64_t kQueueMovementUpdate = 41298;
constexpr std::uint64_t kMovementPoolPop = 41507;
constexpr std::uint64_t kMovementQueuePush = 41497;
constexpr std::uint64_t kMovementPool = 404452;
constexpr std::uint64_t kMovementQueue = 404447;
constexpr std::uint64_t kActorGetHandle = 37476;
constexpr std::uint64_t kActorMovementController = 37792;
constexpr std::uint64_t kMovementControllerDrain = 41717;
// ProcessLists::UpdateNonHighActors (0x768ed0): runs the low-list helper jobs, then drains kMovementQueue on the
// main thread with no lock held. Called (`call rel32`) by 40445 (+0x3de) and 40485 (+0x141).
constexpr std::uint64_t kUpdateNonHighActors = 41301;
// The per-frame job table's "Low messages" entry (0x2011bd0: the job 0x6d2c30, then its name): the job that tail-calls
// 41297 to drain kMovementQueue on a worker thread once the "Update low list helper" jobs are done. Measured live: 41297
// runs about 60 times a second, every frame, while 41301 is the path the table's jobs do not take.
constexpr std::uint64_t kLowMessagesJob = 380536;

// ---------------------------------------------------------------------------
// Open and Lock spells (legacy/lock_spells.cpp)
// ---------------------------------------------------------------------------

// The table of one function per effect archetype that says whether an effect may land on a target (1.6.1170
// 0x3169ad0, called by 0x5c30c0 with {MagicTarget*, ...}), and its Lock (0x5bb380) and Open (0x5caf40) rows. Both pass
// the constants 0x1d and 0x1c to 0x2dd500, which tests for 0x3d..0x46, so both refuse every target.
constexpr std::uint64_t kArchetypeChecks = 402940;
constexpr std::uint64_t kLockCheck = 34396;
constexpr std::uint64_t kOpenCheck = 34723;

}  // namespace tesruntime::ids
