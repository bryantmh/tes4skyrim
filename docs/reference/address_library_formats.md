# Address Library database formats

**Code:** `tes_runtime/common/version_db.cpp` (the reader every runtime and
`game_bridge` compile), `tes_runtime/common/addresses.cpp`,
`game_bridge/plugin/addresses.cpp`,
`tools/disasm/address_lib.py`.

The Address Library maps SKSE **stable ids** to per-build RVAs, so one id table
serves every Skyrim build. Three on-disk formats exist, and the format number is
the first `i32` of the file. All are little-endian.

| Build | Filename | Format | Body |
|---|---|---|---|
| SE 1.5.x | `version-1-5-97-0.bin` | 1 | delta-coded |
| SE/AE 1.6.x | `versionlib-1-6-<build>-0.bin` | 2 | delta-coded |
| AE 1.7.x | `versionlib-1-7-<build>-0.bin` | 5 | flat `u32[]` |
| VR 1.4.15 | `version-1-4-15-0.csv` | CSV | `id,hex-rva` |

**The filename stem differs by era**: 1.5.x ships as `version-`, 1.6+ as
`versionlib-`. A loader that only tries `versionlib-` silently finds no database
on 1.5.97. The trailing number is the storefront (`0` Bethesda/Steam, `1` GOG,
`2` Epic), not a patch level; try the exact one, then fall back to `-0`.

## Formats 1 and 2 — delta-coded

Identical layout; format 1 is simply the older stamp. Header:

| Offset | Field |
|---|---|
| 0 | format (`1` or `2`) |
| 4 | version quad, 4 × `i32` |
| 20 | name length `i32`, then that many bytes (`"SkyrimSE.exe"`) |
| +0 | pointer size `i32` (8) |
| +4 | entry count `i32` |

Each entry is one control byte, low nibble for the id, high nibble for the
offset, both decoded against the previous entry's value:

| Kind | Meaning | Kind | Meaning |
|---|---|---|---|
| 0 | absolute `u64` | 4 | prev + `u16` |
| 1 | prev + 1 | 5 | prev − `u16` |
| 2 | prev + `u8` | 6 | absolute `u16` |
| 3 | prev − `u8` | 7 | absolute `u32` |

Kinds 6 and 7 are `u16`/`u32`. **Reading them as `u64` desyncs the whole
stream**, because every entry is delta-coded against the last.

Bit 3 of the high nibble (`0x80` in the control byte) is the pointer-size flag:
the *previous* offset is divided by `ptrSize` before the delta and the result
multiplied back after. It is not a plain "scale the delta" — that yields wrong
RVAs for the absolute kinds 0/6/7.

## Format 5 — flat array

1.7.x dropped delta coding entirely. The header also changed: the
length-prefixed name became a **fixed 64-byte NUL-padded field**, followed by
pointer size, a `u32` pad and the count.

| Offset | Field |
|---|---|
| 0 | format (`5`) |
| 4 | version quad, 4 × `i32` |
| 20 | name, fixed 64 bytes NUL-padded |
| 84 | pointer size `i32` (8) |
| 88 | pad `i32` (0) |
| 92 | count `u32` |
| 96 | `u32[count]` of RVAs, **indexed by stable id** |

So `rva = array[id]`, and `0` means the build does not cover that id. Id 0 and
an unmapped id are indistinguishable; both are treated as absent.

**Integrity check:** `filesize - 96 == count * 4` exactly. The delta formats'
equivalent is that the stream consumes the file to the last byte. Both are
mandatory — a partial parse yields plausible-but-wrong addresses, which are then
called as function pointers.

Measured (2026-09-20):

| Database | Format | Count |
|---|---|---|
| `version-1-5-97-0.bin` | 1 | 778,674 |
| `versionlib-1-6-659-0.bin` | 2 | 416,102 |
| `versionlib-1-6-1179-0.bin` | 2 | 428,510 |
| `versionlib-1-7-104-0.bin` | 5 | 565,759 (435,162 non-zero) |

## <a id="vr"></a>VR is not usable as an id source

VR 1.4.15 ships a CSV, and the ids we need are not in it. Measured against the
VR Address Library (Nexus 58101, 0.267.0): **14,284 ids**, versus 435,162 for
AE 1.7.104 — about 3% of the space.

Of `MorrowindRuntime`'s 91 ids and `TESRuntime`'s 44, **zero** appear in the VR
database. The gap is structural rather than incidental: the Papyrus-native
bands are almost entirely absent (`54000-55000`: 7 of 986; `55000-56000`: 24 of
998; `56000-57000`: 16 of 983), and those natives are nearly everything the
Morrowind runtime calls.

The VR ids that *do* exist share SE/AE numbering — 9,420 of 14,284 also appear
in the AE database — so a lookup looks valid while resolving nothing we need.
VR therefore resolves by **signature only**, as `CreatureRuntime`'s `ids.h` does with
`|`-separated prologue alternates.

## <a id="pre-ae-tables"></a>Pre-AE builds get a generated table

SE 1.5.97 and VR 1.4.15 are both frozen: neither will ship another exe. So
rather than translating ids at runtime, `tools/disasm/pre_ae_map.py` finds,
once, each AE id's function or global in each build and writes
`ids_pre_ae.h` beside the plugin's `ids.h`. On exactly one of those runtimes,
`VersionDb::LoadPreAe` loads that build's rows keyed by **AE id**, so no call
site changes. An id the tool could not prove is simply absent, which leaves
its feature unresolved and off, never pointed at a wrong function.

How a row is proven (1.6.1170 → 1.5.97, then 1.5.97 → VR):
- **papyrus:** the callback the native's own registration block hands the
  VM: the one code address loaded between the call before the name's `lea`
  and the constructor call after it (`lea r9, cb; lea r8, class; lea rdx,
  name; call`), else the one stored to the native's `+0x50` right after that
  call. Taking the code address *nearest* the name instead picked a
  neighbor's callback in SE, e.g. TranslateTo's `0x997f90`; it is `0x997a50`.
- **string:** a string literal only that function references, found in both
  builds.
- **vtable:** the RTTI class the vtable's object locator names, at the same
  locator offset.
- **bytes:** the function's first 16–28 bytes, with every 4-byte displacement
  and immediate masked, occur exactly once in each build.
- **slot:** the same slot of the vtable matched by its class.
- **vtref:** for a constructor or destructor, the other build's function
  referencing the matched vtable, picked by best similarity with a clear
  margin.
- **strsite:** the call or jump that follows the same string load, agreed by
  at least three sites (this finds `MenuManager::Register`).
- **caller:** the same call position in an already-matched caller that makes
  the same number of calls.
- **data:** a global at the same reference position in matched functions,
  agreed by up to three.

Every function match must also pass a shape check: size within 1.6×, and a
similar call count. A native's own registration is exempt: it names the
callback exactly, and AE inlines more into some natives (`Actor.IsEquipped`,
`StartCombat`, `SetRelationshipRank` fail the shape check against SE). Anchors that disagree drop the id. The report adds a
mnemonic similarity score as a second check.

**Only checked ids ship.** A matched id is only safe if every struct offset
used beside it is also right on that build, and offsets are not ids. So the
header holds just the ids the plugin's `pre_ae_ids.txt` lists, the ones whose
paths were checked per build. MorrowindRuntime's list covers the character
sheet, the perks menu's button and skill colors, the attribute globals, the
skill cap and attribute magic, with
`Actor.Get/SetFactionRank` (54686, 54750) for a TES4 NPC's attributes. The
two natives were matched by masked body bytes at similarity 1.00 (and
GetFactionRank by its registration string too); SetFactionRank's
registration was then read in both exes, and its callback is the address
matched (SE `0x94c9c0`, VR `0x986c30`). TESRuntime's list covers every Oblivion feature: GameMode
spin, SetNoRumors, IsAnimPlaying, jails, the journal's stage text, the
dialogue choice hold, the crafting bench, the alchemy apparatus and item
icons. Spin, SetNoRumors and IsAnimPlaying use Papyrus natives, the mod-event sink, and
fields each read the same way by a vanilla function in all three builds
(`GetAngleX`/`GetAngleZ`, `Is3DLoaded`, `GetAnimationVariableBool`,
`PlayGamebryoAnimation`, the IsAnimPlaying and SetNoRumors commands). Because
every part shares one table, those rows also switch on Morrowind's
PlayGroup and glides, which read only those same fields. TESRuntime's jails
add the player's ServeTime and PayCrimeGold slots and two player fields,
which `PlayerSlot` and `PlayerField` translate per build.

Every Papyrus native whose registration block proves it in both builds is
listed: a native is called as (vm, stack, self, args) on every build, so the
native itself needs no offset check, only the path beside it. Engine
functions are listed when their AE, SE and VR bodies read the same fields
and the path that calls them is checked, or is still gated by an unlisted id.
What those checks found:

| What | AE 1.6.1170 | SE 1.5.97 | VR 1.4.15 |
|---|---|---|---|
| Actor fields past `TESObjectREFR` (MagicTarget, actor state) | `0xa0`, `0xc0` | `-8` | `-8` (`ActorField`) |
| MagicTarget active-effect list slot, list at `+0x58` | slot 7, the list is its first `{effect, next}` node | same | slot 7, but a `BSLocklessSimpleList` other threads change: walked only through the visitor MagicTarget::HasMagicEffect (`0x557380`) calls at `+0x56` (`0x5440a0`), which holds each node while its std::function (slot 2, given the node) runs |
| ActiveEffect item `+0x48`, magnitude `+0x78`, flags `+0x7c`; item's base `+0x10` | — | same | same |
| TESGlobal value | `+0x34` | same | same |
| TESObjectREFR angle; base form; extra list; graph holder (slot 18 GetGraphVariableBool) | `+0x48..+0x50`; `+0x40`; `+0x70`; `+0x38` | same | same |
| TESObjectREFR Get3D slot; TESForm AddChange slot | `0x70`; 10 | same | same |
| NiControllerManager sequences, count; name map capacity, sentinel, buckets; NiObjectNET controllers | `+0x50`, `+0x5a`; `+0x7c`, `+0x88`, `+0x98`; `+0x18` | same | same |
| NiControllerSequence state, offset, owner | `+0x68`, `+0x6c`, `+0x60` | same | same |
| TESNPC sex flag | `+0x38` | same | same |
| MenuManager pause count | `+0x160` | same | same |
| IMenu base size; view, context, flags, depth at `+0x10/18/1c/20` | `0x30` | same | `0x40`: also sets `+0x30 = -1`, `+0x34 = 1`; MessageBox context 0xb, flags 0x40013 |
| IMenu virtuals | 9 | 9 | 11 (slots 9 and 10 added; ours are no-ops) |
| IMenu `ProcessMessage` / `NextFrame` / `Render` offsets (UIMessage, movie view slots) | — | same | same |
| `PlayerCharacter::AdvanceSkill` slot, and PlayerSkills | 247, `+0x9b8` | 247, `+0x9b0` | **249**, `+0x10b0` (the hook finds the slot and reads the load) |
| `PlayerCharacter` ServeTime, PayCrimeGold slots (`PlayerSlot`) | 186, 187 | same | **188, 189** (Game.ServeTime calls `[vt+0x5e0]`) |
| Player objective array, count; jail faction; serve flags, bit `0x10` (`PlayerField`; his own race too: `0xb40`, SE `0xb38`, VR `0x1230`) | `0x588`, `0x598`; `0x720`; `0xbe5` | `0x580`, `0x590`; `0x718`; `0xbdd` | `0xb70`, `0xb80`; `0xd10`; `0x12d5` (the objective builder's array helpers, ServeTime, PayCrimeGold) |
| TESFaction jail, wait, stolen-goods, inventory markers | `+0x60..+0x78` | same | same (TESFaction::InitItem) |
| Actor state (sit state), scale; quest current stage | `+0xc8`, `+0x98`; `+0x228` | `-8` (`ActorField`); same | `-8`; same (GetSitState, GetScale, GetCurrentStageID) |
| GetWeaponDamage's weapon skill, and its call of the skill value getter (owner, av) | `+0x190` | same | same |
| TrainingMenu skill | `+0x40` | `+0x40` | `+0x50` |
| CraftingMenu sub-menu; help ids Enchanting, Alchemy (ProcessMessage) | `+0x30`; `0xf3`, `0xf6` | same | `+0x50`; `0xfa`, `0xfd` (sizes, movie `+0x10`, delegate `+0x28`, show slot 2 the same) |
| InventoryMenu ItemList (the item handler ItemSelect jumps to) | `+0x48` | same | `+0x70` (its fields sit `0x28` higher: ItemSelect tests `+0xa8`, not `+0x80`) |
| Actor ActorValueOwner; AIProcess | `+0xb8`; `+0xf8` | `-8` (`ActorField`) | `-8` (GetActorValue, GetCurrentPackage, IsAlerted) |
| ActorValueOwner GetActorValue, GetBaseActorValue slots | 1, 3 | same | same (Character's ActorValueOwner vtable: SE `0x620d60`/`0x620f30` and VR `0x629b10`/`0x629ce0` have the same bodies; AE `0x6b2230`/`0x6b2470`) |
| UserEvents craft event (AlchemyMenu slot 5); Effect setting, flags, base cost | `+0x300`; `+0x10`, `+0x68`, `+0x6c` | same | same |
| MenuManager open-menu stack, count; IMenu flags | `+0x110`, `+0x120`; `+0x1c` | same | same (SE's MenuManager code walks it, testing each entry's `+0x1c`) |
| TESQuest type, instances, count; record stage, entry; objective quest, index, flags | `+0xdf`, `+0x38`, `+0x48`; `+0x38`, `+0x3a`; `+8`, `+0x1c`, `+0x20` | same | same (objective builder, instance walk, IsObjectiveDisplayed) |
| MenuTopicManager list, skip, selected node, fallback item, speaker; item has-info, INFO, no-choices | `+0x20`, `+0xb7`, `+0x18`, `+0x38`, `+0x68`; `+0x10`, `+0x30`, `+0x48` | same | same (SelectTopic, the choice-list builder; AIProcess `+0x10` → `+0x340`) |
| Debug.MessageBox's call of ShowMessageBox: kind, 5th argument | 4, `0xa` | same | 4, **`0xb`** |
| AdvanceSkill's ShowHUDMessage type (skill increased) | 20 | same | **23** |
| TESObjectREFR scale (u16, GetScale) | `+0x98` | `+0x90` | `+0x90` (`ActorField`) |
| ExtraDataList presence bits; lock | `+0x10`; `+0x18` | `+0x8`; `+0x10` | same as SE (the untyped lookup on SE and VR does not lock; its callers take `+0x10` with `BSReadWriteLock::LockForRead`/`UnlockRead`, as the typed lock getter SE `0x112fb0` / VR `0x123590` does) |
| IOManager task state; manager events | `+0xc`; `+0x40` | same | same (the cancel's switch) |
| Projectile fields (shooter, spell, flags, velocity, countdown, beep) | `+0x128`, `+0x160`, `+0x1d4`, `+0x104`, `+0x1a8`, `+0x1ac` | `-8` (`ActorField`) | `-8` (the proximity check, the beam's on-loaded slot) |
| BeamProjectile on-loaded slot; Character current-ammo slot | 192; 158 | same | **193; 159** (VR inserts a slot before each) |
| NiNode children, count; NiAVObject flags; world translate | `+0x118`, `+0x122`; `+0xf4`; `+0xa0` | same | `+0x140`, `+0x14a`; `+0x10c`; `+0xa0` (`NodeChildren`, `NodeHidden`; one VR function tests `+0x10c` and reads `+0xa0` on the same node) |
| BSAnimationGraphManager (process `+8`, then `+0x1a8`): graphs size, local bit, data | `+0x50`, bit 31 of `+0x40`, `+0x48` | same | same (SE `0x1f9be0`, VR `0x20b520`) |
| PlayerCamera world, first-person FOV (SetCameraFOV handler) | `+0x13c`, `+0x140` | same | `+0x158`, `+0x15c`; then each cached default's setting goes to the setting-changed dispatch (VR `0xd70210`), read off the handler's calls at `+0x140`/`+0x154` |
| NiAVObject GetObjectByName slot; local scale | 42; `+0x78` | same | **43** (VR inserts a slot before it; same body, children `+0x140`/`+0x14a`); `+0x78` (local, world and previous-world transforms at the same offsets: NiNode's update copies `+0x7c..+0xac` to `+0xb0..` on SE and VR alike) |
| BSGeometry skin; BSDismemberSkinInstance partition count, array, summary | `+0x130`; `+0x88`, `+0x90`, `+0x98` | same | `+0x170`; `+0x68`, `+0x70`, `+0x78` (the partition walk, AE 37641 / SE `0x5f2da0` / VR `0x5fb4e0`, and its setter SE `0x1cdd40` / VR `0x1de820`) |
| HitData aggressor, then the `+0x30` read (ApplyHit) | `+0x18`, `+0x30` | same | same, in the same order |
| HitData share blocked, damage armor kept off (HitData setup SE 42832, its armor step) | `+0x5c`, `+0x60` (step `0x7dbd20`) | same (`0x743510`) | same (`0x76e110`) |
| ActorMagicCaster current spell, actor (CheckCast, slot 10) | `+0x28`, `+0xb8` | same | same |
| Hit armor experience: call of the armor roll helper; points | inlined | `+0x351`; `[rsp+0x94]` | same (helper SE `0x623fc0`, VR `0x62cd70`: 12 Light, 11 Heavy, -1 uncovered) |
| StatsMenu MenuEventHandler base | `+0x30` | same | `+0x58` (VR's StatsMenu is a WorldSpaceMenu with two more event-sink bases) |
| Scaleform state-bag log | used | not checked; skipped | not checked; skipped |

### <a id="hand-proven"></a>Rows proven by hand

`pre_ae_map.HAND_PROVEN` holds the few rows that no anchor reaches. Each
row was read out of the disassembly:

| Id | SE 1.5.97 | VR 1.4.15 | Proof |
|---|---|---|---|
| `kMoviePlay` (90291) | (mapped) | `0x10ff870` | The one call `Game.PlayBink` makes between its two VM calls, in all three builds |
| `kMovieTurn` (90259) | `0x10a1210` | `0x10fdec0` | The call `kMoviePlay`'s loop repeats (AE `0x1195830`, SE `0x10a0e40`, VR `0x10fdb40`): it asks the player's slot 13 first, then advances the Bink frame |
| `kMovieDraw` (90279) | `0x10a2370` | `0x10fefa0` | In `kMovieTurn`, the call on the player's `+8` after slot 11 is asked and before the frame is ended unless `+0x24` is 2, in all three; the same first instructions |
| `kPerksAngle` (52533) | `0x8c5920` | not used | The first call, at `+0x17`, of the matched function that finds the tree in front (AE `0x9683a0`, SE `0x8c7e50`), with the menu in `rcx`; also called by the matched turn (AE `+0x2a1`, SE `+0x263`) |
| `kPlayMenuSound` (52939) | `0x8da860` | `0x90b1d0` | SE: the call after `lea rcx, "UIMenuFocus"` in the function that finds the tree in front of the perks menu (AE `+0x171`, SE `+0x170`). VR: the one function in the menu code with the same 27 instructions: the descriptor by EditorID, else the form of that name when its type is `0x6d` (SOUN), played through the audio manager |
| `kPerksTurnSlowness` (377230) | `0x1de7420` | not used | The float 0.5 that the matched turn (AE `0x965ff0`, SE `0x8c5b60`) divides 1.0 by, as `divss` at AE `+0x7d`, SE `+0x85` |
| `kTrainingMenuTrain` (52667) | `0x8ce8e0` | `0x8fb9c0` | It is the 4th call of its caller (52662, proven by vtable slot) in all three builds. On SE and VR it runs the same steps as AE's `0x96e710`: the session limit (player `+0x930` SE, `+0x1030` VR), the trainer's maximum, the gold check, taking the gold, then incrementing the menu's skill. The skill is at `+0x40` on SE and at `+0x50` on VR, where IMenu is 0x10 longer. AE compiles it differently, so the shape check alone rejects it |
| `kMenuManagerRegister` (82086) | `0xebf9c0` | `0xf1be20` | The jump that follows a menu-name string load (`MessageBoxMenu`, `Console`, `TweenMenu`, …) lands on one function in each build, at 14 of 14 such sites. On AE that function is `0xfa5480`, which `ids.h` records |
| `kControlMapAllowTextInput` (68552) | `0xc11f30` | `0xc4e8d0` | The one match in each build for AE's body (`0xcd5910`: raise or lower the byte at `rcx+0x128`) with the offset left free: SE `+0x120` (its SE id 67252 agrees), VR `+0x140`. Too small for the shape match |
| `kControlMapSingleton` (400863) | `0x2ec5bd0` | `0x2f8aaa0` | The global loaded into `rcx` before the calls to that function: 18 of its call sites on SE (SE id 514705 agrees), 20 on VR |
| `kMenuManagerIsMenuOpen` (82074) | `0xebe150` | `0xf1a3b0` | The sleep/wait toggle (AE `0x95e0d0`) calls it with the menu manager singleton in `rcx` and an interned menu name in `rdx`; the same instructions before it, `mov dword [rdi], 0x46` onward, occur twice in each build. SE and VR inline the menu-table lookup that AE calls (`0xfa7020`), with the same layout (entries `+0x150`, capacity `+0x134`), then test `byte [menu+0x1c], 0x40` as AE does |
| `kActorRestoreModifier` (38468) | `0x621120` | `0x629ed0` | The one call of the virtual RestoreActorValue's thunk (AE `0x6b2770`): `add rcx,-0xb8` (SE and VR `-0xb0`), a null source on the stack, then the call. The thunk's bytes occur once in each build. Same body in all three: the modifier slot of Health, Magicka, Stamina or value `0x23` picked by the value's number, any other looked up |
| `kGfxReleaseManaged` (82270) | `0xecb0e0` | `0xf27c30` | The perks menu's skill fill (AE `0x962450`, SE `0x8c20c0`) releases each value it overwrites: AE calls `0xfac750` 19 times and SE `0xecb0e0` 18, both as `rcx=[v]`, `rdx=v`, `r8=[v+0x10]`, and the two bodies are the same 155 bytes but for displacements. Its add-ref partner is called 7 times in each. VR: the matched AlchemyMenu user-event handler (AE `0x90d010`, SE `0x86ebb0`, VR `0x89a140`) makes that call at the same step with the same arguments, to `0xf27c30`, a body the same length as SE's; the objective builder's helper (SE `0x8eb320`, VR `0x91ff90`) agrees |
| `kCraftingHelpId` (52692) | `0x8cfea0` | `0x8fcf60` | The call after `mov ecx, <help id>` in each case of the matched CraftingMenu::ProcessMessage (SE `0x862c80`, VR `0x88e0c0`), as AE's `0x900638` calls `0x96fe40`. Same body in all three: a binary search of the help table for the id. VR's ids are `0xfa`/`0xfd` where AE and SE pass `0xf3`/`0xf6` |
| `kInventoryItemSelect` (51856) | (mapped) | `0x8bb9c0` | The callback the matched InventoryMenu::Accept (VR `0x8bb2a0`) registers beside `"ItemSelect"`, the 7th of the same ten registrations in all three builds. Same body as AE's `0x92d970` but for the menu field (`+0xa8` for `+0x80`) |
| `kInventoryUpdate` (52849) | `0x8d5710` | `0x903370` | The one function that posts UI message 8 to the name at UI strings `+0xd0` with 22 callers (AE `0x976a80`, 25). Owner in `rcx`, item in `rdx`, stored at the message data's `+0x10` and `+0x18`, in all three |
| `kIsGodMode` (40501) | (mapped) | `0x6c38a0` | The call the player's `UseAmmo` makes before it returns 100 (AE slot `+0x690` `0x763fe0`, SE `+0x690` `0x6cfb80`, VR `+0x6a0` `0x6f6570`) |
| `kQuestInstanceText` (23896) | `0x33a7c0` | `0x34a080` | The one caller in each build of the stage-text fetch (matched by bytes: SE `0x378f10`, VR `0x3888c0`) taking (record, quest, BSString*): it reads the record's stage `+0x38`, entry `+0x3a` and instance `+0`, then fills alias names. The instance walk (SE `0x378ea0`, VR `0x388850`, same instructions as AE's `0x3d1c00`) calls it. AE builds the alias context inline, so the shape match rejects it |
| `kSequenceActivate` (72463) | `0xcc7cb0` | `0xd0e800` | `NiControllerSequence::Activate`, the function just before the matched Deactivate (SE `0xcc7df0`, VR `0xd0e940`) as AE's `0xd92eb0` is before `0xd93030`. Same body in all three: it refuses unless the state at `+0x68` is 0, clears the time sync at `+0x80` and takes the 6th argument for it, stores the weight (4th) at `+0x30`, and reads ease-in from the 5th |
| `kSetHasNoRumors` (11807) | `0x1195a0` | `0x129b80` | The one function besides a constructor that references the `ExtraHasNoRumors` vtable (SE `0x152c660`, VR `0x15a39b0`): look up extra type `0x4d`, store the bool at its `+0x10`, otherwise allocate `0x18` bytes and add it. Its one caller is the SetNoRumors command (AE `0x3585a0`, SE `0x301bc0`, VR `0x3130c0`). SE and VR take the list's lock at `+0x10`, AE at `+0x18`; the caller only hands over the list |
| `kRemoveHasNoRumors` (11808) | `0x1196e0` | `0x129cc0` | The other call in that command, on the branch where the value already matches the base's flag (AE calls `0x164060` there). The command is the same instruction for instruction in all three: reference base at `+0x40`, extra list at `+0x70`, base flags at `+0x38` bit `0x2000`, then `AddChange` through `[vt+0x50]` with `0x80000000` |
| `kActorIsRunningNative` (54952) | `0x9584f0` | `0x992460` | Read off the `Actor.IsRunning` registration in each build (`tools.disasm.pre_ae_fields --native`). The body is a two-instruction thunk (`mov rcx, r8; jmp Actor::IsRunning`), too small for the shape match; it sits just before `Actor.IsSneaking` (SE `0x958500`, VR `0x992470`) as AE's `0x9f5510` sits before `0x9f5520`. Its one field read moves from `0x150` to `0x148`, the pre-AE Actor shift |
| `kBipedPlaceAddon` (15677) | `0x1c6c50` | `0x1d70b0` | The function holding the addon slot test that `pipboy.cpp` finds by bytes (SE `0x1c6e7e`, VR `0x1d732c`), ending just before `kBipedUpdate` as AE's `0x213210` ends before `0x213580`. Same body in all three: the 32-slot loop over the ARMO's `+0x1b0` slots, the `0x66` (armature) priority test, entries of `0x78` writing the item at `-8`, the armature, the model (4th argument) at `+0x10` and the skin (5th) at `+0x18`. Its one caller in each (SE `0x227222`, VR `0x238552`, AE `0x277791`) passes the same five arguments |
| `kWeaponSheathName` (18062) | `0x231a60` | `0x242dd0` | The call after `movsx ecx, byte [r14+0x19d]` in the mapped weapon draw/sheathe (`kWeaponMoveModel`: SE `0x60b8a4`, VR `0x614494`, AE `0x69f874`). Same body in all three: the anim type in `ecx`, `cmp ebx, 0xa`, then a pointer to that type's slot of a static `BSFixedString` table (SE `0x2ec5c00`), the slot after it otherwise. AE first fills the table inline and SE/VR through a call, so the shape match rejects it |
| `kQuestEnsureStarted` (25003) | `0x370910` | `0x3802b0` | The call the console's setstage and `Quest.Start` make after testing the quest's running flag `+0xdc` beside its event scope `+0xe0`, at two sites in each build, with the same arguments |
| `kQuestObjectiveSetState` (23933) | `0x33c010` | `0x34b8d0` | The one call `Quest.SetObjectiveDisplayed`, `SetObjectiveCompleted` and `SetObjectiveFailed` each make, in each build (it tests the quest's running flag `+0xdc` first); it writes the objective state at `+0x1f`, the field `IsObjectiveDisplayed` reads |
| `kRefRemoveForm` (56647) | `0x9af710` | `0x9ea240` | The call `RemoveItemFunctor`'s run function makes in each build, with the same seven arguments (as `kRefAddForm` from `AddItemFunctor`); the reference's RemoveItem is vtable `+0x2b0` in every build |
| `kToggleSleepWaitMenu` (52490) | `0x8bde30` | `0x8ead70` | The call after `kPlayerCanSleepHere` in the bed's activation, in each build |
| `kActorDrinkPotion` (38746) | (mapped) | `0x639d50` | `Character` vtable slot 273 on VR, where AE and SE have it at 271 (VR's two extra slots) |
| `kGameSettings` (400782) | `0x2ec58b0` | `0x2f8a780` | AE's getter (`0x144450`) returns `[0x30fd6f0]`; SE and VR inline that load at the same callers. The settings map at `+0x118` is read alike |
| `kVmHitProcess`, `kVmSleepStartProcess`, `kVmSleepStopProcess` (53974, 53994, 53995) | `0x9271e0`, `0x929580`, `0x9296b0` | `0x961c30`, `0x963fd0`, `0x964100` | Slot 1 of each mapped sink vtable, which loads its event's name (`OnHit`, `OnSleepStart`, `OnSleepStop`; the sleep ones through a helper on SE and VR) |
| `kActorFollowUpdate` (39639) | `0x661be0` | `0x66af30` | The follow procedure's update calls it inside the same scan window as AE; the follow spacing's two callers place their call at `+0x6ee` and `+0x58f` in every build |
| `kInventorySetUniqueId`, `kExtraListGetUniqueId` (16147, 12030) | `0x1ecc60`, `0x125270` | `0x1fd7d0`, `0x135850` | The one call the pick-up (16052) makes behind its two form-flag tests (`shr 0x16`, `+0x21e` on both), and that function's first call, the 0x87-byte getter that asks for extra type `0x9f` |
| `kWorldPtToScreen` (70639) | `0xc66530` | `0xcac090` | SE: the call at `+0x22f` of the mapped marker update (`0x8e6140`), where AE's `0x986360` calls it at `+0x21f`. VR: the only function with the same first 20 bytes as SE's, the same length (64 bytes); the calls in the shared UI code sit at the same offsets (`+0x57c`, `+0x116`, `+0x290`, `+0x11e`) |
| `kPrepareMap` (53142) | `0x8e8270` | `0x91af50` | The only function on each build that calls both `kMapWorld` and a caller of `kCopyLodSettings`, as AE's `0x9883c0` does; it reads a flag byte first and sets it to 1 at the end |
| `kForgetMap` (53141) | `0x8e8230` | `0x91af10` | The only code that writes 0 to that same flag byte: the function right before `kPrepareMap`, with one caller, the same instructions as AE's `0x988380` |
| `kExtraListHealth`, `kExtraListHealthPerc` (11703, 12002) | `0x113740`, `0x123a20` | `0x123d20`, `0x134000` | The getter of extra type `0x25` with default -1, called twice by the mapped entry health (`+0x17`, `+0x24`); the call before the multiply in the reference setup (`+0x1c6`; AE `+0x1cd`) |
| `kEntryName` (16018) | `0x1d73c0` | `0x1e7f60` | The same body: display name, `HasType(0x25)`, the health getter at `+0x6b` (AE `+0x66`), then the two results compared |
| `kActorGetCharController` (37258) | `0x5d2190` | `0x5da750` | The thunk each flight simulate calls: the actor's process (`+0xf0` on SE and VR, `ActorField`), then its controller at `+0x250` |
| `kUpdateNonHighActors` (41301) | `0x6d46d0` | `0x6fb570` | The function holding the one lea of the string `UpdateNonHighActors : Update low list helper 1` in each build (AE `0x768f8c` in `0x768ed0`). Same prologue in all three: `mov esi, r9d`, `movzx r14d, r8b`, `movaps xmm7, xmm1`, the lists in `rcx`, then the helper jobs. SE and VR do not drain the movement queue inside it, as AE does after the helpers |
| `kLowMessagesJob` (380536) | `0x1dee4c0` | `0x1eab610` | The per-frame job table's slot whose name pointer (the next qword) is the string `Low messages` (`temp/better_cities/prove_low_jobs.py`). The job it holds (SE `0x640560`, VR `0x649870`) tail-jumps to the queue drain (SE `0x6d4530`, VR `0x6fb3d0`), which references the mapped `kMovementQueue`; on AE the same walk lands on the id's own slot `0x2011bd0`, job `0x6d2c30`, drain `0x768cc0` (41297). Only the pointer is swapped |
| `kExtraListInventoryChanges`, `kExtraListSoulLevel`, `kExtraListCount` (11717, 11707, 11704) | `0x113e20`, `0x113900`, `0x1137b0` | `0x124400`, `0x123ee0`, `0x123d90` | The typed getters for types `0x15`, `0x9c` and `0x24`, picked among the getters by their return type; each locks the list itself (`+0x10` on SE and VR, `+0x18` on AE) and returns the data's `+0x10` |
| `kDescriptionGet` (14552) | `0x190480` | `0x1a01b0` | The call the inventory's book open makes right before `OpenBookMenu` (AE `0x8f1400`, SE `0x8582e0`, VR `0x882580`), with the same arguments in every build: (book `+0xa8`, out, 0, `'DESC'`) |
| `kIoManagerPump` (75686) | `0xd2bb80` | `0xd73e20` | The call in the IOManager cancel's switch case for task states 2-4 (`lea rcx, [manager+0x40]`, `lea rdx, [local]`), the same jump table in all three builds; SE and VR bodies are the same, AE's frame differs |
| `kHandAnimType` (14220) | `0x186ef0` | `0x196c20` | The call both GetEquippedItemType functions make (condition AE `+0x5b`, SE `+0x5f`; native `+0x35` on every build), inside the 0x100 span the hook keeps vanilla for |
| `kStringFormat` (11043) | `0xf9e60` | `0x10a410` | Both calls in the container's GetActivateText (AE `0x27c8b5`/`0x27c941`, SE `0x22bb35`/`0x22bbc1`, VR `0x23ce85`/`0x23cf11`), passing `%s\n%s` and `%s\n%s%s` |
| `kRefIsAnOwner` (20210) | `0x2a6ee0` | `0x2b8650` | The call between two GetOwner calls and TrespassAlarm(player, ref, owner, -1), with `mov r8b, 1; xor r9d, r9d` (AE `0x67555f`, SE `0x5e37bf`, VR `0x5ebe5f`) |
| `kUpdateCrosshairs` (40621) | `0x6b0570` | `0x6d31c0` | The only function with its prologue, the `0x46` memory context at TLS `0x768` and the picked handle's lookup; one caller in each build, the player's update (AE `0x733874`, SE `0x69f15a`, VR `0x6bf834`). VR reads the pick of the hand in use |
| `kGraphSetVariableInt`, `kGraphSetVariableFloat` (63609, 63608) | `0xaf7190`, `0xaf7250` | `0xb31f70`, `0xb32030` | The same instructions as AE's (`mov ebp, r8d` / `movaps xmm6, xmm2`, graph `+0x208`, `+0x200`, the hash walk). AE carries two identical copies of the int/float/bool triple; SE and VR one, in the second copy's order |
| `kCachedWorldFov`, `kCachedFirstFov` (388785, 388788) | `0x1e06f00`, `0x1e06f18` | `0x1ec6d40`, `0x1ec6d58` | The two floats the console's SetCameraFOV handler (SE `0x317420`, VR `0x328930`) stores after writing PlayerCamera's FOVs: the values (`+8`) of the `fDefaultWorldFOV:Display` and `fDefault1stPersonFOV:Display` settings in both builds (each setting's name pointer at `+0x10`) |
| `kPerksHandlerVtable`, `kPerksCanProcess` (215975, 52518) | (mapped) | `0x1741c68`, `0x8ed870` | StatsMenu's vtable whose RTTI locator names `MenuEventHandler` as the base at its offset (SE `+0x30`, VR `+0x58`), and its slot 1 |
| `kReapplyDismember` (37644) | `0x5f3470` | `0x5fbba0` | The function the caller that maps by shape (AE `0x170380`, SE `0x129a40`, VR `0x13a020`) calls right after the call before it, as AE calls `0x685d60` then `0x686180`. Same body as AE's: ExtraDataList at `+0x70`, the vtable `+0x380` call, the actor's `+0x1f8`/`+0xf8` (`+0x1f0`/`+0xf0` on SE and VR). VR's differs from SE's only in rip displacements |
| `kSkinnedToLimb` (37634) | `0x5f1bf0` | `0x5fa330` | The function just before the mapped `kFillLimbBones` (SE `0x5f1d20`, VR `0x5fa460`), as AE's `0x684840` is before `0x684960`. Same body in all three: (actor, object, limb) in `rcx`/`rdx`/`r8`, null object returns false, vtable `+0x38` (as geometry) then `+0x18`/`+0x28` on a node, and the recursion over the children at `+0x118` counted by the word at `+0x122`. Too small a caller set for the shape match |
| `kDismemberSkinRtti` (410521) | (mapped) | `0x316be60` | The RTTI object the partition walk (VR `0x5fb4e0`) passes to the NiRTTI cast, as SE's (`0x3013660`) does |
| `kHitArmorXp` (38627) | `0x628c20` | `0x631af0` | The root (`.pdata` chain) of the one caller of the armor roll helper, the helper found by its body bytes (`mov rax,[rcx]; xor edx,edx; or ebx,-1; call [rax+0x3f0]`). Same entry steps as AE's `0x6ba870` with the actor's process 8 lower |
| `kRandomInt`, `kBipedBodyEntry` (68276, 15696) | `0xc081a0`, `0x1c98f0` | `0xc43030`, `0x1da060` | The helper's calls, beside the mapped skip entry and random source, in AE's order; RandomInt reads the generator's `+0x9c8`/`+0x9c4` as AE's `0xcca350` does (AE inlines its refill) |
| `kRandomSource` (14774) | (mapped) | `0x1766a0` | The helper's call before RandomInt on VR, as SE's `0x165f60` |
| `kSetPlayerEnemy` (24505) | `0x355500` | `0x364dc0` | The tail-jump of the `Faction.SetPlayerEnemy` native (SE `0x984fa0`, VR `0x9bfd20`), as AE's (`0xa1dc70`) jumps to `0x3ada80` |
| `kAlarmReaction` (40076) | `0x686db0` | `0x690220` | The `.pdata` root of the one function holding three calls of SetPlayerEnemy at AE's spacing (AE `+0x385`/`+0x48b`/`+0x4fe`; SE `+0x394`/`+0x49b`/`+0x50e`; VR ending `+0x4fa`), the last after the same crime-faction getter and `mov dl, 1`; shape score 0.99 against AE |
| `kExtraListGetByType` (12329) | `0x107480` | `0x117a70` | The call with `edx = 0x2a` in the typed lock getter (SE `0x112fb0`, VR `0x123590`), which `GetLock` calls first; the getter holds the list's `+0x10` read lock around it |
| `TESObjectACTI`, `TESObjectCONT`, `TESObjectWEAP`, `TESObjectLIGH`, `TESFlora` Activate | `0x2245a0`, `0x22b6d0`, `0x235230`, `0x21fbb0`, `0x218ce0` | `0x2358d0`, `0x23ca20`, `0x2465a0`, `0x2314a0`, `0x22a5e0` | Slot `0x1b8` of each mapped vtable, the slot that holds Activate in all three builds for every activation type. SE scores 1.00 against AE for the last three; ACTI and CONT reorder their prologues but run the same steps (CONT calls the mapped `GetLock`); VR scores 1.00 against SE |
| `kShowArrowCountName` (215397) | `0x16b2e18` | `0x1737218` | The one `ShowArrowCount` string in each build, loaded into `r9` by HUDMenu::ProcessMessage right before its call of GFxMovieView::Invoke |
| `kNodeHavokFlag`, `kNodeHavokEnable` (77867, 77875) | `0xda8280`, `0xda8780` | `0xdfd200`, `0xdfd700` | The projectile launch code (AE `0x7de3a0`, SE `0x745ae0`, VR `0x770a20`) makes the same calls in the same order with the same arguments: flag (`r8b = 1`), SetMotionType 4, flag, SetMotionType 1, enable (`r8b = 1`), SetLinearVelocity |
| `kMovieFileExists` (82411) | `0xec4420` | `0xf20ef0` | Same 11 instructions in all three builds; its two callers (the movie loaders, AE `0xfb0110`, `0xfb0980`) map to SE and VR by string and bytes and call it at the same positions |
| `kArchetypeChecks` (402940) | `0x2f26050` | `0x2feab00` | The table the add-effect check indexes by archetype: `movsxd rcx,[rax+0xc0]; lea rax,[table]; mov rax,[rax+rcx*8]; test; call rax`, once in each build (AE `0x5c31f3`, SE `0x55515d`, VR `0x558ffd`) |
| `kCombatRangedItem` (44890) | `0x7784a0` | `0x7a37f0` | The only function that calls both the equip-slot function (`kEquipSlotOf`) and the constructor that sets the `CombatInventoryItemRanged` vtable (AE `0x18c90d8`, SE `0x1681b58`, VR `0x1704c48`). Its ten calls come in the same order in every build; the equip-slot call is at +0x9a in AE, +0xb6 in SE and VR |
| `kAudioManager` (67652) | `0xbee580` | `0xc29430` | The call before each call of the function that builds a sound from a file, whose result is its first argument (SE `0x28644f`, VR `0x297b7f`) |
| `kSoundHandlePlay` (67616) | `0xbed530` | `0xc283e0` | The call the same code makes on the handle it built and placed (SE `0x2864c6`, VR `0x297bf6`); `0xd0` before Stop, as on AE |
| `kDialogueProcessMessage` (51506) | mapped | `0x8a14a0` | Slot 4 of DialogueMenu's vtable, as on SE; it makes the one call to the matched `kDialogueListTopics` (AE `+0x2ff`, SE `+0x1fd`, VR `+0x2f5`) |
| `kDialogueTopicClicked` (51509) | mapped | `0x8a1a50` | Follows SkipText (`0x8a1a10`) as on SE and AE; same argument checks, SelectTopic and start calls, with a VR haptic call between |
| `kSpawnParticle` (30071) | `0x44b9a0` | `0x45b4f0` | `BSTempEffectParticle::Spawn(cell, lifetime, model, normal, position, scale, flags, node)`, beside the class's three vtable references on each build. All three turn a random number into a spin (sine and cosine), make the rotation of `r9`'s normal, combine the two and end in the overload that takes a matrix (AE `0x4a75a0`, SE `0x44bbf0`, VR `0x45b740`). AE inlines the random seed's thread check, so its bytes do not match. |
| `kLockCheck` (34396) | `0x54bfd0` | `0x5501e0` | Its body equals `kOpenCheck`'s, so bytes cannot tell the two apart. Its static initializer passes it to the archetype registrar with archetype 0xF (AE `0x927c7`, SE `0x8f2a7`, VR `0x8fcd7`) |
| `kOpenCheck` (34723) | `0x55a8b0` | `0x5607a0` | The same, registered as archetype 0x10 (AE `0x929f7`, SE `0x8f4d7`, VR `0x8ff07`). Both checks call MagicTarget slots 2 and 3 on all three builds |
| `kConsoleExecute` (21954) | `0x2eb230` | `0x2fc730` | The bridge's 34-byte prologue signature matches once in each build, and on AE at the id's own `0x3412d0`. Its callers are the console dispatcher (SE `0x2e75f0`, VR `0x2f8af0`, AE `0x33d6a0`: target in `r9`, compiler type in `r8d`, the `0x600` console-mode store after the call) |
| `kCompileAndRun` (21964) | `0x2edcc0` | `0x2ff1c0` | ConsoleExecute's 4th direct call in all three builds (AE `+0xcb` to the id's `0x343c20`; SE, VR `+0xc8`). Same body: arguments `rcx`, `rdx` (script, null-tested), `r8`, then `byte [rdx+0x30]` read and `byte [rdx+0x32]` cleared |
| `kPapyrusLoggerVtable` (216736) | `0x16c73c0` | `0x174f948` | The RTTI vtable of `.?AVLogger@SkyrimScript@@` (AE `0x190c300`, the id's own). Slot 1, Log, is reached only through it: 0 direct calls in each build |
| `kSetScale` (56240) | `0x997e80` | `0x9d29a0` | The native `ObjectReference.SetScale` registers (`lea r9` before the "ObjectReference" and "SetScale" names; AE `0xa31100`, the id's own); its three bodies match instruction for instruction |
| `kMagicTargetHasMagicEffect` (34517) | (mapped) | `0x557380` | The jump of the `Actor.HasMagicEffect` native (VR `0x984260`, after `lea rcx, [r8+0x98]`), as AE's native `0x9e76b0` jumps to `0x5c2b80`, the id's own. VR's body calls its lockless-list visitor at `+0x56` where AE walks inline, so the shape check rejects it |

## <a id="two-id-generations"></a>There are TWO id generations

A stable id is stable **within a generation**, not across the AE boundary. AE
inserted and removed functions, so the id space was regenerated; the SE-era
databases kept the old numbers. Both are correct, and they are different
dictionaries:

| Function | SE id (1.5.x) | AE id (1.6+) |
|---|---|---|
| `ObjectReference.GetPositionX` | 55649 | 56178 |
| `Actor.GetCurrentPackage` | 53872 | 54681 |
| `Game.AdvanceSkill` | 54817 | 55449 |
| `TESNPC` vtable | 241857 | 195816 |

`ids.h` holds AE ids. Looking one up in an SE database returns whichever SE-era
function carries that number — a real function, the wrong one. Measured with
`stable_id_check --identity --identity-version 1.5.97`, resolving each
`Native<>` id and comparing it against that script's own Papyrus registration:

| Build | Correct | Wrong |
|---|---|---|
| 1.7.104 (AE ids) | **62** | 0 |
| 1.5.97 (AE ids) | **0** | **62** |
| 1.5.97 (derived SE ids) | **62** | 0 |

The delta between the two generations is not a constant — it takes 26 distinct
values across 62 natives, because it counts the functions inserted before each
one. There is no shift to apply, so the mapping must be **derived per id**.

🛑 **Never look up an AE id in an SE database.** `VersionDb` selects the
generation from the runtime version; a wrong address is called as a function
pointer, which is worse than no address at all.

### <a id="deriving-the-se-ids"></a>Deriving the SE ids

The runtime never translates an AE id into an SE id. Each frozen pre-AE build
gets its own table of addresses keyed by AE id instead
([pre-AE tables](#pre-ae-tables)). That replaced `se_id_map.py`, which derived
SE ids, was never wired up, and was deleted.
