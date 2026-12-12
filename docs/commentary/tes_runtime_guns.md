# FalloutRuntime: the gun shot

**Code:** `tes_runtime/legacy/fire.cpp`, `tes_runtime/legacy/guns.cpp`,
`asset_convert/havok/gun_graph_falloutnv.py` (`fire_triggers`,
`fire_machine`), `asset_convert/havok/gun_patch_falloutnv.py` (`patch_1hm`),
`tes5_import/record_types/equipment_falloutnv.py` (`gun_profile`).

## <a id="why-not-the-crossbow"></a>Why the crossbow path cannot fire a gun

Every ranged shot in Skyrim goes through the engine's attack state machine.
A trigger pull is an attack request; the IDLE tree turns it into
`crossbowAttackStart` only while the attack state is idle; the graph then
raises `arrowAttach`, `bowDrawn`, `BowRelease`, `arrowRelease` and
`attackStop`, each handled by its own class (`ArrowAttachHandler`,
`BowDrawnHandler`, `BowReleaseHandler`, `ArrowReleaseHandler`,
`AttackStopHandler`: 18 such handlers in the RTTI), and each advancing the
state 9 → 10 → 11 → 12 → 0. `ArrowReleaseHandler::ProcessAction`
(0x75ee20, id 42859) refuses unless the equipped weapon's animation type is
7 or 9 and the state is 9 or above; only then does it launch, then sets the
state to 12. So a shot costs one whole engine attack cycle, a held trigger
is one request because bows do not repeat, and events raised faster than
the cycle are dropped: the converted guns fired like crossbows no matter
what the graph did (measured in game across three builds: a fast loop clip
played while the SMG fired a fraction of its rate).

## <a id="fallout-remnants"></a>What is left of Fallout's gun code in Skyrim

Scanned in SkyrimSE 1.6.1170: every reader of each gun setting (value and object address; the
xref index covers all of `.text`, called or not), minus its registration and teardown.

- **Body gone** (no reader besides registration): jam and reload jam (`fWeaponConditionJam*`,
  `ReloadJam*`), condition rate of fire and spread (`fWeaponConditionRateOfFire*`, `Spread*`),
  shell ejection (`fGunShell*`), burst timing (`fAutomaticWeaponBurstFireTime`/`CooldownTime`),
  clip and reload (`iMinClipSizeToAddReloadDelay`, `fCover*ReloadClipPercent`,
  `fActionPointsReload`), `fGunReferenceSkill`, `fIronSightsFOVTimeChange`/`MotionBlur`,
  `fCombatIronSights*`. No code tests `LongBursts`, `BurstShot` or `NoJamAfterReload` (+0x198).
- **Body intact, never called:** the FNV spread formula (0x418a20, every `fGunSpread*`; no call,
  jump or pointer); a weapon damage-rate helper (0x417950); a standalone copy of FNV
  `HighProcess::ChangeWeapon` (FNV 0x9037e0) at 0x7077a0; the sustained-fire getter (0x714940,
  `HighProcess+0x321`).
- **Live but inert:** the same `ChangeWeapon` block is inlined in 0x6fd880 (ranged types, tests
  the Automatic flag `gameData.flags2` 0x02 at +0x19e, then the attack-state helper 0x711910). It
  ends in `PlayAttackGroup` (0x68cf00), now `return false`: Skyrim replaced animation groups with
  behavior graphs, so the setter `SetSustainedFire` (0x714960) is never reached there, and no
  reader of the flag is called.
- **Live:** `TESObjectWEAP::Fire` (0x286c90; Automatic branch, `fVATSShot(Long)BurstTime`),
  gun condition damage (0x418e90, `fDamageGunWeapCond*`), `fDamageToWeaponGunMult`,
  `fGunParticleCameraDistance`, auto-aim and iron-sights DOF (0x764310, 0x764f10).

Re-enabling held fire would mean implementing `PlayAttackGroup` on the behavior graph and a
consumer of the sustained flag, which is what the runtime's shot trigger and `iGunAuto` already
are. The spread formula is the one intact, unused body that could be called as it stands, and
the runtime now calls it ([spread](#spread)).

## <a id="spread"></a>Spread: the engine's own formula, called per shot

**Code:** `tes_runtime/legacy/gun_spread.cpp`, `fire.cpp` (the launch hook),
`tes5_import/record_types/equipment_falloutnv.py` (`gun_profile`).

New Vegas's `TESObjectWEAP::Fire` cones each shot by `MinSpread + Spread * accuracy` degrees,
where accuracy (0 to 1) comes from the shooter's weapon skill and stance. SkyrimSE still holds
that accuracy function (0x418a20 on 1.6.1170, id 26440), compiled and never called. The runtime
calls it once per gun shot and moves the shot to a random point inside the cone (a random radius
and angle added to `LaunchData` yaw +0x48 and pitch +0x4c).

- **Data.** The exporter writes `DNAM.MinSpread` (offset 16) and `DNAM.Spread` (offset 20); the
  importer puts `min_spread`, `spread` and `skill` in each gun's `guns.json` entry. A gun with both
  at 0 gets no cone. FalloutNV.esm: 164 of 180 guns have a cone; Fallout3.esm: 100 of 108. The
  widest is 27 degrees.
- **Arguments.** The shooter's `ActorValueOwner` (Actor+0xB8), the weapon, condition 1 (Skyrim
  keeps no weapon condition), drift 0 (no aim drift), iron sights (the player's zoom key,
  `ZoomAimed`), sneaking and running (Skyrim's `Actor.IsSneaking`/`IsRunning` natives), and
  walking false: New Vegas's walk term is 1 whatever the flag (`fGunSpreadWalkMult` 0).
- **Skill.** The formula reads the weapon's skill through 0x43fd00 (id 27284) at +0x70. The
  runtime patches that one call so a Fallout custom skill (Guns, Explosives) answers with the
  shooter's level of it; any other skill falls through to the engine's own read.

Measured on the headless instance (FalloutNV.esm, a scratch DLL logging each shot's offset,
reverted afterwards): the 10mm SMG (Min 2.2, Spread 0) put 27 shots in a 2.20 degree cone. The
Assault Carbine (Min 1.2, Spread 4) gave 2.90 degrees standing (accuracy 0.43) and 2.22 degrees
sneaking (accuracy 0.26). Before the change every shot left on the aim line.

<a id="spread-empty-skill"></a>**Open: 16 New Vegas weapons carry a skill with no custom skill.**
Creature flamers and spits, the Securitron missile, a broken missile launcher (skill 32) and the
throwing spear (skill 38) fall through to the converted weapon's Skyrim skill. All but the spear
are NPC-only.

## <a id="the-shot"></a>The shot is the DLL's

The release handler's launch is one call:
`TESObjectWEAP::Fire(weapon, shooter, ammo, poison, nockedArrow)`
(0x2470b0, id 18102), the routine SKSE exposes to Papyrus as
`Weapon.Fire`. With a null ammo it reads the shooter's current ammo itself
(virtual slot 0x4f0/8 on the actor), so it consumes the round, applies the
weapon and ammo damage and launches the ammo's projectile from the weapon.
Nothing in it checks the attack state; the gate lives in the handler.

So the gun clips no longer raise the bow trio. `fire_triggers` puts one
`TES4GunShot` trigger at the clip's fire key (0.02 s for a loop clip with
no key), plus the `AttackWinStart`/`attackStop` pair at the `a:` key and
`AttackWinEnd` at the end as before, so the engine's own press gate
(`attackStop` resets the state to 0) reopens for the next pull. Every
trigger an actor's graph raises reaches `Actor::ProcessEvent` (0x645160,
id 37997), slot 1 of the `BSTEventSink<BSAnimationGraphEvent>` vtables of
`Character` (0x1750180, id 207890) and `PlayerCharacter` (0x17565e8, id
208044), the subobject at +0x30 of the actor. `fire.cpp` replaces that
slot in both vtables; on a `TES4GunShot` tag (pointer-compared against the
interned string, as the engine compares its own) it takes the actor's
equipped weapon through `AIProcess::GetEquippedObject` (0x6b37f0, id
39806) and, if the weapon is a sidecar gun, calls `Fire`. Semi-automatics
fire once per clip at FNV's attack multiplier and accept the next pull at
the `a:` key window; automatics fire once per loop pass at
[rate × loop duration](asset_convert_falloutnv.md#automatic-fire-rate).
NPCs go through the same path: their combat AI sends the attack, the
graph plays the class clip, the trigger fires the round.

## <a id="firing-node"></a>The shot starts at the barrel: ProjectileNode

The muzzle flash sat by the right hand, and so did the shot's origin.
`TESObjectWEAP::Fire` (0x286c90, id 18102) never looks at the weapon mesh
for an actor shooter: it asks the actor's process for a firing node,
0x70eb00 (id 39834) for animation type 9 (crossbow, which every converted
gun is) and 0x70e8c0 otherwise. 0x70eb00 is `GetObjectByName(3D root,
FixedStrings+0x270)` = `NPC R MagicNode [RMag]`, the other path's string
(+0xb0) is `Weapon`; the only lookup of `ProjectileNode` (the static-init
string at 0x185d4) is the no-actor fallback 0x286b00. The projectile's
muzzle flash (id 44056, 0x7e0b40) attaches its `NAM1` model to the node
the shot was launched from. FalloutRuntime repoints all 11 calls to 0x70eb00
(five in Fire, the rest aim and combat) to a hook that returns the
`ProjectileNode` under the same 3D root when one exists, the engine's node
otherwise. FNV gun meshes carry that node at the barrel tip (the 10mm SMG:
22 units down the barrel, kept by the mesh conversion) and none of the 325
vanilla weapon meshes has one, so bows and crossbows are unchanged.
Confirmed in game: the flash sits at the muzzle.

### <a id="arrow-detach"></a>An arrow as the current ammo emptied the gun hand

The report: sometimes a drawn gun (the 10mm pistol) was gone from the hand, the hand still closed in its
grip; holstering did not bring it back, re-equipping did. The model had left the `WEAPON` bone in both
views (0 children, read off the live nodes), so a holster and draw had nothing to move.

The engine's arrow detach (id 38541, 0x6b5a40; PlayerCharacter's vtable `+0x670` runs it for both views)
picks the node to empty by the actor's current ammo: a bolt (AMMO flag 0x4 clear) takes the crossbow firing
node 0x70eb00, an arrow (0x4 set) the bow's nock node 0x70e8c0 (id 39828), which is `WEAPON`, the bone a bow's
arrow is nocked on (a bow hangs on `SHIELD`). It then runs `NiNode::RemoveAllChildren` (id 70295) on it, or
queues it (task 0x3e, 0x655120). A gun is a crossbow that hangs on `WEAPON` itself, so with an arrow current
the detach took the gun. Its callers: the weapon-slot clear (id 37311, Bow and Crossbow slots) and the
handler id 42858 (attack state 9 or more, or a bow with an arrow, or a crossbow with a bolt). Converted gun
rounds are bolts (flag 0, [ammo-is-a-bolt](tes4_export_falloutnv.md#ammo-is-a-bolt)); a Skyrim or Morrowind
arrow becomes the current ammo while a gun is held (the user's log shows another round current at every gun
draw before the runtime loads the gun's own), and is the trigger.

FalloutRuntime repoints all 22 calls to 0x70e8c0 to a hook that, when the process's right hand holds a gun,
answers as the [firing node](#firing-node) hook does (the gun's `ProjectileNode`), and leaves every other
weapon to the engine. Measured on the headless instance (Fallout 3 alone, QASmoke, 10mm drawn, iron arrows
current, the `+0x670` detach called): before, `WEAPON` went from 1 child to 0 in both views and stayed empty
through a holster and draw, back only on re-equip; after, the gun stays (1, 1) through the detach and a
holster and draw. A vanilla long bow still loses its nocked `Arrow:0` from `WEAPON` on the same call, and the
10mm still fires.

## <a id="attack-loop-sound"></a>The attack loop sound: the flamer's and the minigun's only fire sound

**Code:** `tes_runtime/legacy/attack_loop.cpp` (from `Press`, the release, `TES4GunAttackEnd` and a dry
shot), `tes5_import/record_types/sound.py` `note_attack_loops`.

The FNV flamer and minigun author no shot sound (SNAM/XNAM), only `NAM7`, the attack loop
(`WPNFlamerFire3DLPM`, `WPNMinigunSpinLPM`); the SMG and the plasma rifle author SNAM and XNAM. Neither
loop SOUN sets the Loop flag (SNDD flags 0x1200, 0x1280): New Vegas loops what sits in that slot. Our
shot path never plays `NAM7`, so both guns fired silently. The SNDR of every SOUN a WEAP names as
`NAM7` is now written looping, and the DLL plays the weapon's `attackLoopSound` (TESObjectWEAP +0x1d0,
SKSE64) at the shooter when an automatic's press fires and stops it on the release, at
`TES4GunAttackEnd`, or when a shot finds no round. Not at `TES4GunFireEnd`: an ordinary automatic raises
it every pass of its loop.

## <a id="held-bodies"></a>A held gun's other bodies take the root's collision filter

**Code:** `tes_runtime/legacy/held_collision.cpp`, called from `OnShot`.

The engine moves the body on the root of the model in an actor's hand onto
the holder's layer and group, so the holder's own shots pass through it.
Read live off the held third-person flamer: the root `Weapon (0500432D)` body
had filter `0x00091408` (layer 8 BIPED, group 0x9), its `Backpack` body
`0x00090005` (layer 5 WEAPON, untouched). Twenty-three FO3/FNV weapons carry a
second body on `Backpack` (every heavy gun and the Shishkebab), others on parts
(`##NifRound`, clips, speedloaders). Once the heavy guns were crossbows and
fired from their `ProjectileNode`, the flamer's flame started inside its
backpack body and died there: no flame and no hit, where stripping that body
gave 15 hits. Copying the root's filter onto the backpack body in memory
brought the flame stream back. So before each shot every body under the held
model gets its root body's filter. The first-person model carries no
collision. A mesh census rules out doing this in the converter by shape: car
hulks, crash planks and branch bunches match the same two-dynamic-bodies
pattern and must break apart.

## <a id="gun-projectile"></a>The gun's own projectile, not the ammo's

`TESObjectWEAP::Fire` launches the ammo's projectile (`TESAmmo` +0x110,
SKSE64 `AmmoSettings.projectile`); New Vegas names the projectile on the
weapon (`DNAM.Projectile`) and the AMMO's is usually null. The importer
points each AMMO at the projectile its guns fire most
([projectiles](tes4_export_falloutnv.md#projectiles)), so a round several
guns share fired the majority's: the Microfusion Cell feeds the laser rifle
and the plasma rifle (`PlasmaProjectile`, 035EDA), and the plasma rifle
fired the laser beam (screenshot 258). The guns sidecar now carries each
gun's `projectile` (none for a thrown weapon, whose hidden round already
holds its own), and `FireRound` puts it on the round for the length of the
`Fire` call, under a lock, then puts the ammo's back. The launch happens
inside that call (the thrown-round catch relies on the same).

## <a id="ammo-restriction"></a>Ammo restriction and reload key

The gun sidecar carries each gun's ammo list (`NAM0` resolved through its
FormList, [formlists](tes4_export_falloutnv.md#formlists)); the DLL
resolves them at DataLoaded. A shot whose current ammo is not in the list
(or with no ammo) is refused and logged, once per two seconds. Equipping
the right round automatically is not done yet: it needs the
`Actor.EquipItem` native, whose id has not been measured.

The reload key is read from `SKSE\Plugins\FalloutRuntime\FalloutRuntime.ini`
(`[Guns] ReloadKey=<virtual-key code>`, default 0x52, R) and polled on a
thread; a press posts a main-thread task that sends `TES4GunReloadRequest`
to the player's graph through `IAnimationGraphManagerHolder::
NotifyAnimationGraph` (slot 1 of the holder at +0x38), then posts itself
once more for the next frame. The root `1HM_Behavior` enters the gun
attack state on that event as on `crossbowAttackStart` (hand type 13),
and the fire machine's FireA/FireB take it to Reload at priority 5; the
second send is what the freshly entered machine sees. The magazine count
is the DLL's, per actor (`g_magazines`): written into `iGunShots` on every
graph of the actor (first and third person) on each shot, on the draw, and
reset on `TES4GunReloadEnd`
(docs/commentary/asset_convert_falloutnv.md#fire-transitions-are-instant).

<a id="magazine"></a>**One magazine per actor, belonging to one gun.** New Vegas keeps a
single loaded count per actor, the process's ammo entry, and `ReloadWeapon` (actor
0x008a8420, player 0x0095d850) is the only writer: it sets the count to the carried
rounds capped by the weapon's own `GetClipRounds`. So the count always fits the gun
in hand, and a gun put in hand comes loaded. The DLL's count records the gun it was
spent from; a different gun in hand reads as zero shots spent. Before this, the count
was per actor alone: shots spent from a larger magazine carried over to a smaller
one, the HUD showed a negative loaded count, and the graph's
`iGunShots >= iGunClipSize` reload condition sent the new gun to Reload after its
first shot.

## <a id="shot-event-name"></a>The shot trigger must be an engine event name

The first builds compared the wrong field: `BSAnimationGraphEvent` is
`{tag +0, holder +8, payload +0x10}` (Actor::ProcessEvent, GOG 0x645160,
reads `[rdx+8]` as the holder and falls back to the sink's actor when it
is null), and the hook read +8 as the tag, so no event ever matched and
the "event seen" log printed the actor's vtable bytes. The trigger stays
`arrowRelease`: the hook consumes it for a gun holder (fires, returns
without calling the engine's handler), which also suppresses the
`reloadStart` the crossbow release handler raises after every shot, the
cause of a reload animation after each click. Bows and crossbows pass
through. The synthetic zoom event the DLL hands the engine uses the same
layout.

## <a id="bash-and-reload-events"></a>Bash and reload events the root already routes

Measured on the patched `1HM_Behavior` with `behavior_dump.py`: the
vanilla root has `bashStart -> BashState if iRightHandType == 7 || 12`,
and, for the player, `bashStart -> BashState if IsNPC == 0 &&
iLeftHandType != 7 && != 12`. `GetHandAnimType` answers 13 for either
hand of a gun, so on `bashStart`/`bashPowerStart` transitions the
widening rewrites only the `!=` tests (the left-hand exclusion gains
`!= 13`) and leaves the `== 12` tests alone: right-click (block, which is
bash for a ranged weapon) neither bashes nor matches the crossbow. The
same dump showed `reloadStart -> CrossBow_Reload` with
`FLAG_DISABLE_CONDITION`: the engine raises `reloadStart` when ammo is
equipped on a drawn crossbow, so equipping rounds (the DLL's own swap
included) played the crossbow reload. The root now enters a second gun
state, the attack machine started at Reload, on `reloadStart` and on
`TES4GunReloadRequest` (hand type 13, magazine not full), and
`gate_transitions` gives the vanilla `reloadStart` transitions
`iRightHandType < 13`, since with a full magazine the gun transition
declines and the unconditioned vanilla one would still fire. The gate
excludes every hand type from 13 up, not just 13: a gate only conditions a
transition that has none, so a second gun hand type (Morrowind's thrown
weapons, 14) patched on top would find these already conditioned and could
not add itself ([behavior patches](tes_runtime_behavior_patches.md)). A
sidecar gun may name its hand type (`"hand_type"`, default 13).

The widening also wrote `\&\&` into every `!= 12` condition it touched
(`re.sub` keeps an unknown `\&` escape literally), leaving the player's
`blockStart`/`bashStart` conditions unparsable since the first gun build;
the replacement is plain `&&` now.

## <a id="own-the-click"></a>The click is the DLL's: no engine attack action reaches a gun

The crossbow path kept failing one piece at a time (the interrupt below,
then an attack state of 8 through 123 of the user's clicks, because the
state that clears it belongs to the bow draw sequence a gun never plays,
and it blocks sheathing until the engine times it out). So the gun no
longer takes part in it. The action dispatcher hook swallows, for a gun
holder, the attack press (`crossbowAttackStart`), the release
(`attackRelease`), the bash (`bashStart`/`bashPowerStart`) and the
interrupt (`bowEnd`), and turns the press into the graph's own
`TES4GunFire`, sent with `NotifyAnimationGraph` on the main thread inside
the same call, and the release into `iGunAuto` = 0 ([held fire](#held-fire)). The engine's attack state is
never written for a gun; the shot stays a clip trigger the sink hook
consumes; `bBowDrawn`, the attack-window initiate flags and the crossbow
attack-data entry are gone. Zoom is a variable, not an event: the DLL
writes `iGunZoom` on the actor's `BShkbAnimationGraph` (found as
`graph_vars.py` finds it: process +8 -> middle-high +0x1a8 -> manager
+0x40 small array, graph +0x208 unused here) with the same
`SetVariableInt` the hand-type routing already calls, and every aim pose
is an `hkbManualSelectorGenerator` bound to it, which a bound selector
switches live where an event into an inactive nested machine is refused
(the log showed every zoom event refused). The camera does what the
console `fov` command does (GOG 0x32ed80): `PlayerCamera` (id 400802)
+0x13c / +0x140, the render-state setter (id 106461) and its recompute
(id 105655), plus the two cached defaults (ids 388785 / 388788), with the
gun's FOV multiplier on the values saved at zoom start and restored at
stop.

## <a id="hand-type-write"></a>The hand type reaches the graph on every gun action

**Symptom:** a gun shown in another weapon's pose (fists raised, crossbow
hold, the gun off the hands) after drawing it or swapping to it.

The engine does not write a new weapon's `iLeftHandType`/`iRightHandType`
at the draw or the equip directly. `ActorProcess` 0x6e0070 (1.6.1170)
computes both through `GetHandAnimType` (hooked, so 13), compares them with
the cache at `MiddleHighProcess`+0x1f8, and on a change queues an action
carrying the two variables (`0x70c9c0` -> `0x7c52b0`, the draw action 0x43
sheathed, 0x51 drawn) behind a load task (`0x721760`, slot +0x1b8 -> +0x40).
Only when that load reports progress does `0x6e0320` apply the queued
variables and reset the cache to -1. Measured on the instance: a vanilla
crossbow's change completes at once (cache -1, both types 12); a gun's stayed
queued forever (cache 13, the graph keeping 0 or 12), on equip, on the
draw and on a swap while drawn. Morrowind's darts (14) completed in the same
game.

The queue stalled on a broken animation set (next paragraph). Two fixes:

- CreatureRuntime drops a fragment's animation sets for a project whose clip
  data it leaves out ([fragments](../reference/tes_runtime_fragments.md#behavior-patches)).
  An old `Fallout3.json` whose behavior patch was not installed kept its
  hand-type-13 set naming clips no character registered; with it present the
  New Vegas pistol's change never applied (swap from drawn fists: 0 of 3
  correct), with it removed 3 of 3, and with the fix and the fragment back
  3 of 3.
- `fire.cpp`'s action hook calls `ApplyGunHand` (`guns.cpp`) before every
  action of a gun holder reaches the engine: both hand types and the five
  `iGun*` values on every graph of the actor. A normal draw after a crossbow
  then gives the pistol's pose with nothing forced (types 13, first person
  matches New Vegas's hold). It does not cover a swap while drawn, which
  performs no action of the gun holder's; that path is the engine queue above.

## <a id="bow-drawn"></a>The button release: bBowDrawn (superseded)

Traced live (`trace:` lines in FalloutRuntime.log): every engine-dispatched
`crossbowAttackStart` was followed within the same click by an action
`bowEnd`, and no fire-clip trigger (`arrowRelease`, `AttackWinStart`,
`TES4GunFireEnd`) ever reached the sink, while the same event sent by
`player.sae` ran the whole clip and fired. `bowEnd` is in no engine string
and in no Skyrim.esm IDLE: Dawnguard.esm's crossbow `RightInterrupt` idle
raises it under the condition `bBowDrawn == 0`, and the vanilla crossbow
sets `bBowDrawn` once loaded. A gun never set it, so every button release
became the interrupt that cuts the attack. With `player.sgv bBowDrawn 1`
every click fired and the release resolved to `attackRelease`. The gun
ready machine now asserts `bBowDrawn = 1` every frame
(`hkbEvaluateExpressionModifier`), the same contract the loaded crossbow
keeps.

## <a id="held-fire"></a>Held fire: `iGunAuto` is the button, not an event

An automatic weapon (`DNAM.Flags1` bit 1) keeps firing while the button is
held, as in New Vegas (`HighProcess::SetSustainedState(IsAutomaticWeapon)`).
The fire machine repeats at `TES4GunFireEnd` while `iGunAuto == 1`. The DLL
writes `iGunAuto` = the weapon's flag on each press and 0 on the release, so a
release stops the repeat whenever it arrives.

Nothing else may write it. The hand-type write, which runs on every action
the gun holder takes, also wrote `iGunAuto` = the weapon's automatic flag
until the flamer and minigun got their spin loop (which repeats while
`iGunAuto == 1`): any action after the release, moving included, set it
back to 1 and the flamer kept firing with the button up.

The release used to be a graph event (`TES4GunFireRelease`, FireA/B → Done).
An event is lost when it lands before the fire state starts. Fallout 3's
`MQ04Mine` ("Frag Mine", automatic) then threw every mine in the
inventory, one every ~3 s, in a user's game: their log shows
`ActionRightRelease` a second before the first `arrowRelease`, then the
clip restarting at each `AttackWinStart`. The event also cut a short tap's
throw before the clip's `Release` key, so a tap threw nothing
(`tools/live/attack_button.py --hold 0.15`: 0 throws). The event is gone.
A released automatic now finishes its current clip and stops, and a tap
throws one.

## <a id="hud"></a>The HUD magazine: New Vegas's "loaded/reserve"

New Vegas's ammo counter (`HUDMainMenu::UpdateAmmoHUD`, 0x007721c0) runs every
frame while a weapon is equipped, drawn or not. A gun shows "loaded/reserve", where
reserve is the inventory count of its ammo less the loaded rounds. A thrown or placed
weapon (anim types 10-13) shows its `AmmoUse` (the WEAP byte at +0x102, 1 for every
grenade and mine) over its own count less that.

Skyrim's HUD (vanilla `hudmenu.swf`, read with `tools/disasm/swf_as2_disasm.py`) has
one counter: `ShowArrowCount(count, hide, name)` writes `name + " (" + count + ")"`
into `_root.HUDMovieBaseInstance.ArrowInfoInstance.ArrowCountInstance.ArrowNumInstance`.
The engine calls it from one place only (`HUDMenu::ProcessMessage`, id 51612; the
name string, id 215397, has a single reference). Its clip fades in to frame 15,
holds, then a frame script plays it back out (`PlayReverse(); stop()`), so the vanilla
count vanishes about 20 s after the engine's last update. The engine's hide call also
runs `PlayReverse`, which steps the clip back a frame at a time from an
`onEnterFrame` handler.

FalloutRuntime (`hud.cpp`):

- hooks that one Invoke call and, while the player holds a gun, writes the
  text field through `GFxMovieView::SetVariable` (vtable 0x10) after the engine's own
  update, then holds the clip up with `PlayForward(15)` (which deletes a running
  rewind's handler) and `gotoAndStop(15)` through the movie's path Invoke (0x17).
  Holding with `gotoAndStop` alone left the clip rewinding after the engine's hide
  when grenades replaced the pistol: blank until the first throw;
- re-reads the gun and carried count every 100 ms (main-thread tick) and writes from
  a UI task (`PostToUiTask`) when they change, so shots, a reload, a pickup and an
  equip show at once;
- plays the clip out (`PlayReverse`) when the gun leaves the hand.

Loaded is `ClipSize - shots since the last reload` (the shot hook counts,
`TES4GunReloadEnd` resets, a different gun in hand starts full:
[magazine](#magazine)), capped by the carried count; carried is
`GetItemCount` of the equipped ammo (the thrown weapon itself for a grenade).

An earlier version guessed `ArrowInfoInstance.ArrowCountTextInstance.text`, a
field the movie does not have, and was disabled. Its other finding stands: an
Invoke of hand-built arguments sent from a main-thread task crashed
(crash-2026-09-09-21-37-11, id 82256 +0xe7). The writes here run inside the
engine's own call or from an SKSE UI task. A HUD movie with another layout (a HUD
mod) shows itself in the log: the first write probes each path and logs
`hud: <path> -> found/missing`.

Measured on the headless instance (Fallout3.esm, QASmoke, 10mm pistol with a 12-round
clip): drawn with 30 carried `12/18`; three shots `9/18`; reload `12/15`; still
`12/15` 25 s later; 20 picked up `12/35`; sheathed `12/35`; unequipped, gone;
re-equipped `12/35`; 5 frag grenades equipped `1/4`; one thrown `1/3`. With 5 rounds:
`5/0`, two shots `3/0`.

## <a id="quiver"></a>No quiver

Skyrim attaches the equipped AMMO's model to the actor's `QUIVER` node;
with FNV's box model (or the earlier bullet model) that attachment sat at
a gun holder's feet. On every `weaponDraw` and every ammo equip
(`reloadStart`, a frame later) the DLL looks the node up on the actor's
3D with the engine's `GetObjectByName` (id 76207, the lookup
`Actor::ProcessEvent` uses for its own node events) and sets the
`NiAVObject` hidden flag (bit 0 of +0xf4) when a gun is in hand, clearing
it on a non-gun draw so bows keep their quivers. Both skeletons are
walked, `Get3D(false)` and `Get3D(true)`: `Get3D()` answers for the
current camera, so a first build hid the quiver on whichever skeleton the
player was not looking at.

## <a id="loaded-round"></a>The loaded round: `##NifRound`

A weapon mesh's `##NifRound` node is the round sitting in the gun (the Fat Man's mini nuke). New Vegas
shows it while the holder has ammo equipped and hides it otherwise (`EquipProcess::UpdateEquipVisuals`,
`@fnv 0x009231d0`, on every equip-visuals update). Skyrim kept the same rule: its `FixedStrings` table still
interns `##NifRound` (SKSE `nifRound`), and the weapon attach in 1.6.1170 (0x70f226..0x70f25c) looks the
node up and clears its hidden bit only when the middle-high process's ammo entry (+0x268, an
`InventoryEntryData`) has a nonzero count (0x223590 returns +0x10), else sets it. The attach runs before
the runtime equips the gun's round (`FindRound`, a frame later), so the round was hidden for good: live,
on a freshly drawn Fat Man, `##NifRound` read flags 0x8088f on both skeletons while every other part
read 0x8088e, and clearing the bit through the bridge showed the nuke in the cradle and it stayed clear.
The runtime now applies the same rule itself (`ShowLoadedRound`) on `weaponDraw`, on every ammo equip
(`reloadStart`) and on `TES4GunReloadEnd`, on both skeletons.

<a id="reload-round-fo3-alone"></a>**Open: with Fallout 3 alone the Fat Man's reload shows no mini nuke.**
Measured 2026-12-05 on the headless instance built with Fallout3.esm only (every graph "patched by
Fallout3", see [stale mod files](headless_testing.md#stale-mod-files)) against headless Fallout 3 in the
same cell: Fallout 3's left hand carries the nuke over the cradle 1.2 to 1.5 s after the shot (frames
`temp/fo3_alone_guns/fo3ref_fm_*.png`); ours shows the hand over the cradle empty and the cradle empty,
about 3 s after the shot. The mesh's `2hlreloada_1st` part track is intact (91 keys; the round leaves the
cradle at 0.8 s, swings low until 1.5 s, sits 23 units behind its rest until 2.3 s, slides home by 3.0 s),
the runtime raises `2hlreloada_1st` in the same second as the shot, and one live read of the round's
local translation matched that track ~0.93 s in at the first sample after the press. Two later reads of
the node `Get3D(true)` names `##NifRound` stayed at rest with the hidden bit clear while a reload played,
so those reads were of a node that is not the one drawn; the hand's world position read constant while
the arm moved. Not yet decided: whether the drawn round is hidden, or the arm's reload runs late against
the part track. The missile launcher's reload showed its missile in hand late in the reload, and its
empty-handed reach matches Fallout 3's own (`fo3ref_ml_*.png`). Next step: one `graph_trace` timeline of
the first-person graph (clip start times against the part event), then the drawn node's flag.

## <a id="dry-fire"></a>Every click answers: the dry fire

Measured live (bridge, `player.getitemcount`, `graph_vars.py`): with a
9mm pistol, 49 rounds of 10mm and none of the three 9mm rounds, the first
click played the fire clip, the DLL found no usable round, unequipped the
10mm, and every later click was refused by the engine's own no-ammo check
before any graph event was raised (the recording hook on
`Actor::ProcessEvent` saw zero player events per click; `IsAttackReady`
stayed 1 and the attack state 0). That silent refusal is the "sometimes
one shot, then nothing" report. With 40 rounds added the whole cycle was
clean at one click per 1.2 s: 13 shots, the automatic reload, four more
shots, 17 rounds consumed. Clicks faster than the clip's `a:` key are the
fire rate and are dropped, as in FNV.

The click is now decided by the DLL, in the engine's own action path:
every call to the actor action dispatcher (id 39004; GOG 0x675460, the
routine that sets attack state 8 on `crossbowAttackStart` and 12 on
`attackRelease`) is patched. For `crossbowAttackStart` on a gun holder it
first looks for a round: the current ammo if the gun loads it, else the
first listed round the actor carries (equipped silently). A found round
is fired explicitly (`Fire(weapon, actor, ammo)`), so the shot never
depends on the swap having landed. With no round the action is dropped
and the gun's own TNAM (`Sound - Gun - No Ammo`, e.g.
`WPNPistol10mmFireDry`) plays through the engine's `SoundPlay` animation
event with the converted descriptor's EditorID (`TES4_<edid>_SNDR`) as
payload. A wrong round is no longer unequipped: leaving it in hand keeps
the engine's attack button alive, so the dry fire, not silence, answers.
The reload key answers the same way when no round can be loaded.

## <a id="ammo-natives"></a>Ammo enforcement through the natives

A shot or a reload first runs `EnsureAmmo`: if the current ammo is in the
gun's list it proceeds; else the first listed round the actor carries
(`ObjectReference.GetItemCount`) is equipped (`Actor.EquipItem`, silent);
else the wrong round is unequipped (`Actor.UnequipItem`) so the engine's
own no-ammo check refuses the attack, and the shot or reload is refused.
The same check runs on `weaponDraw` and, a frame later, on `reloadStart`
(the engine's ammo-equipped event), so a wrong round never stays in hand
long enough for the attack button to start the fire clip.
The same runs on the `weaponDraw` trigger, so a gun drawn over the wrong
round swaps it before the first pull. The natives' addresses come from
their registration sites: each is the `lea r9, fn` (or `lea rax, fn;
mov [rbx+0x50], rax`) beside the `RegisterFunction("<name>", "Actor", ...)`
call the name literal cross-references to (`EquipItem` 0x989160,
`UnequipItem` 0x98c680, `GetItemCount` 0x9ce530, `AddPerk` 0x988870 on
1.6.659). The reload transitions in the graph carry `iGunShots > 0`, so a
full magazine ignores the key.

The reverse holds too: a weapon that is not a gun never fires a gun round.
Every converted FO3/FNV round is a bolt (`equipment_falloutnv` AMMO flags),
because a gun is a crossbow to the engine, so a vanilla crossbow loaded one:
in a user's game, and on the instance, `DLC1Crossbow` with `Ammo10mm`
equipped fired it. `RefuseGunRound` unequips a gun round (any gun's listed
ammo, `Actor.UnequipItem` id 54774, silent) when an actor without a gun draws,
and on that actor's attack press, where the press is also dropped. The press
check is the one that counts: the engine raises no `reloadStart` for a vanilla
crossbow's ammo equip, so a round equipped while drawn is caught only there.
Measured on the instance: 10mm equipped on a drawn crossbow, click: no shot,
the round unequipped; steel bolts then fire; the 10mm pistol reloads its 10mm.

## <a id="zoom"></a>Iron sights on the zoom key

The zoom key (`[Guns] ZoomKey`, default right mouse) is polled by the key
thread; its edge posts a task (`zoom.cpp`) that ramps a blend 0..1 over
0.2 s, re-posting itself every frame. Each frame writes the REAL graph
variable `fGunZoom`, on which every aim pose is a parametric
hkbBlenderGenerator of the hip and iron stances (`pose_gen`; while
moving, the ready machine's `moving_gen`: the locomotion clip alone at
hip, the class' `aimis` pose over the locomotion's lower body at iron,
the overlay FNV plays), and lerps the camera FOV with it (SetFOV does no easing of its own; the ramp is the ease). A first ramp stepped `blend += goal > blend ? step : -step` and so, at the goal, alternated between 1.0 and 1.0 - step every frame: pose and FOV jittered between the last frames of the zoom while the once-a-second log only ever caught the 1.0 side. The step now moves towards the goal and stops on it. The blenders carry flags 17 (sync + parametric, what every vanilla parametric blend carries) and the DLL keeps the written value 0.001 inside [0, 1]: a first build used flag 16 alone and parked the parameter exactly on the iron child's anchor, and the held pose flickered between frames while the DLL log showed the blend steady at 1.00. Each attack is an
hkbManualSelectorGenerator on the INT `iGunZoom` (`_attack_gen`, FNV's
own `attack..is` clip); Skyrim's Havok has no latch on that selector, so a
change mid-clip restarts the clip and its shot trigger (a double
projectile when the key flipped during a shot): the DLL writes `iGunZoom`
only while no fire clip runs (`ZoomNoteFiring`, from the fire press to
`TES4GunFireEnd`/`TES4GunAttackEnd`/`TES4GunReloadEnd`). A first build
sent zoom events instead; the nested machines refused them mid-clip, the
variable is read every frame.

<a id="sight-alignment"></a>**Sight alignment.** FNV draws the first-person
model with its own camera, placed on the skeleton's `Camera1st`; while iron
sights are on (`Actor::SetIronSights` stores the gun's `##SightingNode`) and
the player is neither reloading nor in VATS, that camera goes to the
sighting node's world position instead, rotation unchanged (`main.cpp`,
the first-person render pass). Skyrim draws the first-person model with the
world camera, which sits on `Camera1st [Cam1]` (measured: the camera node
and Cam1 share a world position). So the port moves the model instead: in
the `PlayerCamera::Update` hook, after the engine placed the model, every
world translation under the first-person root moves by Cam1 - sight, Cam1
itself excluded, so a frame the engine did not re-place moves nothing more.
A held zoom key and no reload clip (request to `TES4GunReloadEnd`) gate it.
Measured on the grenade rifle and the 10mm pistol: the front post sits in
the rear sight on the crosshair at every pitch, eight consecutive frames
differ by under 0.6 gray levels (no flicker). An earlier build moved the
root's local translation from an SKSE task, before the engine's update,
which rewrote it: the two alternated frames. VR is skipped: its camera is
the headset and the gun is aimed with the controller. The sight stays put
across pitches only because the hand follow
([hand follow](asset_convert_falloutnv.md#hand-follow)) turns the arms by
the full look pitch while aiming.

`SetActorGraphInt` writes the variable to every graph of the actor's
BSAnimationGraphManager. The player has two, third and first person; a
build that wrote only the first (`iGunZoom written: 1` in the log) zoomed
the camera and the third-person body while the first-person arms stayed
at the hip.

The camera does what the console's `fov` command does: `PlayerCamera`
+0x13c/+0x140 (world, first person), the render camera state's SetFOV,
the recompute call and the two cached defaults, scaled by the WEAP's
Sight FOV over FNV's default 75 (`DNAM.SightFOV`, 65 when unset); the
saved values return on release. The bow-zoom perk entry route
(`BowZoomStartHandler`, perk entry point 0x14) was tried and dropped: it
zooms only through the engine's bow state, which a gun never enters.

<a id="zoom-camera-mods"></a>**A camera mod's FOV must not win over the zoom.** In the user's game the sniper's
scope came up (`scope: up`, `zoom: blend 1.00`, `sight fov 25` in the log) but the view never narrowed. That
game runs FirstPersonFOV ("FOV Override Enabled: true, World FOV: 110"), whose log names its patch at
0x7FF627332B46; with the session's image base (BSFixedString::ctor 0x7FF62773C5D0 minus its RVA 0xcec5d0)
that is RVA 0x8e2b46, the call to `TESCamera::Update` (id 33025) inside `PlayerCamera::Update` (id 50784,
0x8e29a0). So the mod sets its own FOV inside the camera update, every frame, after the zoom's task wrote
the zoomed one. The zoom now also wraps the four direct calls to `PlayerCamera::Update` (the fifth caller,
a tail `jmp` in id 44299, is conditional) and writes its FOV again after the whole update while a zoom
ticks, so a mod that writes inside the update is overwritten whichever of the two hooks loaded first.
**Untested with the mod itself:** the headless instance does not load it. Without it the zoom behaves
as before. Like the rest of the zoom this is AE only: `pre_ae_map` finds one of the zoom's six camera
ids on SE 1.5.97 / VR 1.4.15 (`kFovRecompute`, similarity 0.65), so none is listed for those builds.

Not done: spread and VATS.

### <a id="scope-overlay"></a>Scopes: New Vegas's scope model, drawn as an overlay

**Code:** `asset_convert/ui/scope_falloutnv.py`, `tes5_import/record_types/scope_falloutnv.py`,
`tes_runtime/legacy/gun_scope.cpp`.

A WEAP whose DNAM Flags1 has Has Scope (0x04) names a Scope Model in MOD3
(xEdit `wbDefinitionsFNV`: MOD3 "Scope Model", EFSD "Scope Effect"). New
Vegas draws that model full-screen while the player zooms, and hides the
first-person gun and arms. The sniper rifle's `interface\hud\mildotscope.nif`
holds four shapes, nearest first along +Y from the camera:

| Shape | Draws | Blend (NiAlphaProperty) |
|---|---|---|
| `keepScope01` | black frame with a hole, vertex colors | none (opaque) |
| `keepAdditive03` | `MilDot_o.dds`: black outside a soft circle, the reticle | SRCALPHA / INVSRCALPHA |
| `Additive01` | `scope01.dds`, a faint lens glint | SRCALPHA / ONE |
| `TintRing` | a green ring, vertex alpha up to 0.6 | SRCALPHA / ONE |

Skyrim draws no NIF in screen space, so the importer rasterizes the model
front-on, far to near, into one premultiplied bitmap and ships it as
`Interface/TESRuntime/Scopes/<plugin>/<model>.swf`; the gun's sidecar entry
names it as `scope`. Premultiplied output keeps the additive shapes additive:
their color stays above their alpha, and Scaleform's premultiplied blend adds
it to the game behind. Every factor that reads only the shape's own color and
alpha (ONE, ZERO, SRCCOLOR, INVSRCCOLOR, SRCALPHA, INVSRCALPHA) is drawn;
`scope01.nif`'s lens shading is ZERO / INVSRCALPHA and the Gauss rifle's
reticle ZERO / SRCCOLOR, a multiply. A per-channel factor on the game behind
(SRCCOLOR, INVSRCCOLOR) uses its channel mean, since one bitmap has one
alpha: the Gauss reticle is grey to within 12/255 between channels. A factor
that reads the destination fails the scope with the shape's name rather than
drawing it wrong.

The framing is New Vegas's own: on its screen (headless FNV, 960x540) the
mil-dot circle is 575 px wide and 544 px tall, which puts 592 model units
top to bottom around the model's origin (`VIEW_UNITS`), with the horizontal
scale the same (the circle is as oval as the texture's 743x696 quad).

At run time the overlay menu `TES4GunScope` shows the host movie
`Interface/fallout_scope.swf`, whose `holder` clip loads the movie the
runtime writes to `_root.scopeMovie`. It comes up once the zoom blend is
full with a scoped gun in hand and goes down as the blend leaves 1; while
it is up the first-person 3D root is hidden.

Not done: the scope effect (EFSD) and scopes a weapon mod adds.

## <a id="thrown"></a>Grenades, mines and thrown weapons

FO3/FNV anim types 10 (Grenade Throw), 11 (Land Mine), 12 (Mine Drop) and
FNV's 13 (Thrown) are guns to this system: the weapon itself is the round.
They take the clip classes the games ship for them, `1gt` (10 and 13),
`1lm` and `1md`, appended to `GUN_CLASSES`, and their attacks
(`attackthrow`..`attackthrow8`, `placemine`, `placemine2`) are appended to
`ATTACK_ACTIONS`. FO3 and FNV number those attacks differently (FO3 97
PlaceMine .. 133 AttackThrow5, FNV 102 .. 162; xEdit's two attack enums)
and the ranges do not overlap, so `ATTACK_ANIMS` holds both.

The shot trigger sits on the clip's authored `Release` text key (the
grenade throw: Hold 0.57 s, Release 0.87 s, Attach 1.53 s; the mines 0.8 s
and 1.5 s), since these clips carry no hit key.

Skyrim launches an AMMO's projectile, and a grenade has no ammo: its WEAP
names the projectile (`DNAM.Projectile`). So the import adds one hidden
(non-playable) AMMO per thrown weapon, `TES4_<EditorID>_Thrown`, whose
DATA names that projectile, its FormID derived from the weapon's own
(`derive_formid('THROWN_AMMO', weapon)`), and the guns sidecar lists it as
the weapon's only ammo with `thrown: 1` and no magazine. FalloutRuntime
fires that round, hands a lobber's to Havok ([flight](#flight)) and takes one of
the weapon from the thrower. A mine's projectile is a lobber with a proximity
trigger; New Vegas's own trigger runs for it ([mines](#mines)).

<a id="spend"></a>**The rest stay in hand.** The Papyrus `RemoveItem` worker
(id 56647, 0xa44fe0) looks up the worn copy's extra-data list when the item is
equipped (0xa45225..0xa4524c), unequips it and hands that list to
`TESObjectREFR::RemoveItem` (vtable +0x2b0): with three grenades, one thrown
left two in the pack and fists in hand (measured: right hand 0x00013790). The
runtime calls `RemoveItem` itself with no list, which takes an unworn copy:
two left, the grenade still in hand, the throw clip played to its end
(`TES4GunAttach`, `TES4GunAttackEnd`) with no draw. Throwing the last one
empties the hand, as in New Vegas. Re-equipping after the worker's removal was
tried and rejected: it played the equip clip mid-throw.

**The thrown copy leaves the hand at the release.** `ShowHeld` culls the held
model at the shot and shows it again on `TES4GunAttach` or a draw. It used to
cull the `WEAPON` node itself, which never showed: the engine clears that
node's hidden flag again within half a second in both views (measured: the
bit written through the bridge read back 0 every 0.5 s), so the thrown weapon
stayed in the hand. The node's children (the attached model) keep the flag
(read back 1 for 4 s), so those are what is culled, on both skeletons.

### <a id="one-press"></a>One press fires once

The runtime swallows a gun holder's `ActionRightAttack`, so the engine never writes an attack state, and
while the button is held it performs the action again (measured with `attack_button.py`, 0.15 s press:
two `ActionRightAttack` per press). Each one became `TES4GunFire`; the third-person thrown graph took the
second as a queued attack and threw again once the first ended (Morrowind darts: 8 spent for 4 presses).
`Hold` in `fire.cpp` lets a press fire once: a later attack action counts only after the press's
`ActionRightRelease`, or after `TES4GunAttackEnd` (an NPC may never send a release). An automatic gun
keeps firing through `iGunAuto`, which never needed repeated presses.

### <a id="morrowind-thrown"></a>Morrowind thrown weapons ride the same path

**Code:** `asset_convert/havok/thrown_morrowind.py`, `creature_split_morrowind.segment_clips`.

A Morrowind dart or throwing star (WPDT type 11) is a gun to FalloutRuntime
with its own hand type, 14, so its graph patch and New Vegas's (13) fill
different slots of the same humanoid files and both apply
([behavior patches](tes_runtime_behavior_patches.md)). Morrowind holds a
thrown weapon as a one-handed one (OpenMW's `1t` groups fall back to `1h`;
`xbase_anim.kf` has no `1t` group), so its clips are the four New Vegas's
thrown class (`1gt`) plays: `aim` from `Idle1h`, and `equip`, `unequip` and
`attackthrow` from the ThrowWeapon group's segments, cut as a bipedal
creature's are. The throw's `Shoot Release` key (0.333 s into the 0.867 s
throw on `xbase_anim.kf`, after the 0.2 s `Shoot Max Attack` hold) is the
fire frame, `Shoot Follow Attach` the next dart in hand, `Equip Attach` and
`Unequip Detach` the draw and sheathe. Both views exist in Morrowind
(`xbase_anim.kf`, `xbase_anim.1st.kf`). Damage is Skyrim's: the hidden round
carries none, so a throw deals the weapon's own damage through the Archery
scaling a crossbow-type weapon gets.

The thrown weapon is held as Morrowind holds it. Morrowind animates its
`Weapon Bone` (under the right hand) through the throw, pointing the
weapon's long axis (+Y) up at rest, back over the shoulder at the wind-up and
exactly forward at `Shoot Release`. The thrown clips map that bone onto
Skyrim's `Weapon` bone, which the retarget copies verbatim (as New Vegas's
gun bone, [asset_convert_falloutnv.md](asset_convert_falloutnv.md#weapon-bone-verbatim)),
and the thrown mesh keeps Morrowind's frame (no sword seating flip,
[asset_convert_armor.md](asset_convert_armor.md#morrowind-weapons)). Without
the bone mapped (the animation map had none), Skyrim's `Weapon` bone stayed at
its rest and the dart was held point-up like a sword hilt for the whole throw.
Measured: the weapon axis matches Morrowind's within 0.0 degrees over the whole
throw in both views offline, and in game at the release hold it is
(-0.98, -0.18, 0.0), the player's own forward at heading 260.

The record side (`tes5_import/record_types/thrown_morrowind.py`): the WEAP
becomes a Crossbow (Archery, BothHands, crossbow sounds); `add_thrown_round`
adds a PROJ (`derive_formid('THROWN_PROJ', weapon)`) and the shared hidden AMMO
(`add_hidden_round`, the same `THROWN_AMMO` site as New Vegas's). The PROJ is
built by `arrow_projectile`, the builder every converted arrow uses, with the
weapon's own model and WPDT speed, so a dart flies exactly as a Morrowind arrow
does. It drops Can Be Picked Up: a picked-up projectile gives its AMMO, which
here is the hidden round, not the dart. The plugin's `<plugin>.guns.json`
lists each thrown weapon as class `1gt`, attack `attackthrow`, `hand_type` 14,
`thrown` 1 and `flight` 0. Morrowind lets the throw's speed grow with how long
the attack is held (`fThrownWeaponMinSpeed`..`MaxSpeed`, OpenMW
`weaponanimation.cpp`); Skyrim's crossbow has no charge, so the speed is fixed.

<a id="morrowind-first-person"></a>**First person is retargeted from the camera.** Morrowind's first-person
rig (`base_anim.1st.nif`) carries a `Camera` node under `Bip01 Head`, and OpenMW follows that node's
POSITION only (`camera.cpp`: `getNode("Camera")`, else `Head`); the view's direction is the player's.
Skyrim's first-person view is `Camera1st [Cam1]`, a child of `NPC Root`. The third-person retarget maps
`Bip01` onto `NPC Root`, so the first-person clips turned the camera with Morrowind's body: measured
offline (`thrown_morrowind` clips, largest `Camera1st` turn from rest) 87.5 degrees in `1gtaim` and
`1gtattackthrow`, 90 in `1gtequip`/`1gtunequip`; in game the view faced a wall 60-90 degrees off the
player's heading and only a forearm showed. The first-person view now leaves `Bip01` unmapped (the root
stays at rest, and the camera with it), shifts the whole source each frame so `Camera` keeps its
reference position (`retarget_clip(camera=...)`), and bends both arms with New Vegas's two-bone IK
anchored camera to camera (`FIRST_PERSON_ARMS`). Measured on the same four clips: camera turn 0.0, hand
error against Morrowind's camera-relative hand positions 0.0-0.4 (right) and 0.0-1.5 (left) units, down
from 9.2-14.7 and 8.0-11.5.

<a id="new-vegas-throw"></a>**New Vegas's throw, when New Vegas is installed.** **Code:**
`asset_convert/havok/thrown_source.py`, `thrown_morrowind._new_vegas_sections`. `morrowindThrowAnims` in
conversion_config.json (`newvegas` or `morrowind`, asked in the GUI with the Morrowind mode; unset means
New Vegas when found) picks New Vegas's thrown class instead of Morrowind's ThrowWeapon. The clips come
from the first registered install whose archive holds `characters\_male\1gtattackthrow8.kf`, the throwing
knife's throw (`WeapNVThrowingKnife`, AttackAnim 162); every file is read from that one archive, so two
games' clips never mix, and nothing of Bethesda's ships with the converter. The class's other throws
(`attackthrow`..`attackthrow7` are grenades, dynamite, hatchet and spear) are left out and the knife's is
stored as `attackthrow`, the attack the record side writes, so the sidecar is the same for both sources.
The clip plan is New Vegas's own for a knife-like gun (`convert_gun_view`): aim, equip, unequip, holster,
sneak, the class's fast and turning locomotion, and the base `mt` walk as its stand-in. Fallout 3 was
looked at and left out: its thrown clips (`attackthrow`, `3`, `5`) are all grenade throws, and a knife is
not thrown like a grenade.

The weapon sits in the fist where Morrowind holds it. New Vegas pinches its knife by the blade's point,
pommel up, and its throw leads with that point; Morrowind holds a dart by its tail, tip out of the top of
the fist. `morrowind_grip` measures Morrowind's held weapon (`Weapon Bone`, its attach node in OpenMW's
`weapontype.cpp`) in a fist frame (knuckles' mean; index to pinky; wrist to knuckles) at the ready pose of
its first-person rig, the one with four fingers, and `new_vegas_hold` seats it on the `Weapon` bone in
the Skyrim fist of each view's retargeted, gripped aim (`hold_track`). Measured on the converted clips: in
both views' aim, and through first person's equip, the dart sits in the fist 0.00 units and 0.0 degrees
from Morrowind's grip. During the throw New Vegas turns its weapon in the fingers (31 degrees in first
person, 56 in third, against the aim), so the dart turns with it, and at New Vegas's release it points
back, as Morrowind's own dart does in its wind-up; the projectile then flies point first.

Two dead ends, both measured against the headless New Vegas (`fallout_instance`): a fixed half turn that
put the dart's tip on the knife's far end held the dart in the wrong place, because the knife's frame was
read with its model's `##Throwingkinfe` rest transform, which New Vegas never shows: the aim and equip
clips key that node (priority 0) to near identity, and with it the offline replay lands exactly on the
game's screenshot (55 degree first-person FOV, 69.5 horizontal at 16:9). Matching Morrowind's release
angle instead held it 3.9 degrees off the knife in third person and 20.8 in first.

The fingers are the knife's own. New Vegas's thrown class aim (`1gtaim`) is the grenade hold, fingers
spread; each weapon lays its DNAM Grip Animation (byte 13; the knife's is 230, `HandGrip1`, the hatchet's
231, the spear's 232) over the class clips as a separate sequence, and the engine plays whichever track
has the higher controlled-block priority. `1gthandgrip1.kf` keys the right hand's fingers at 56 over the
aim's 30 (third person) or 45 (first); the throw's own fingers are 60, so they win during the throw.
Without it the dart sat in an open hand in first person (measured in game). `lay_over` replays that rule
on every clip, by the priorities `kf_decode` now keeps per track. Converted New Vegas guns do not apply
their grips yet: the exporter does not write DNAM byte 13, and a class's clips are shared by all its guns.

### <a id="grenade-fuse"></a>The fuse: Skyrim's grenade has no timer of its own

A FO3/FNV hand grenade is a lobber (`DATA.Type` 2, Skyrim's `GrenadeProjectile`) with Explosion and
Alt. Trigger set, proximity 0 and a timer (frag: 2.5 s). Converted as authored, it exploded the moment
it left the hand. Read off SkyrimSE 1.6.1170 and measured in game:

- `GrenadeProjectile` vtable slot 174 (0x7d7a30) answers "alt trigger active" only when the PROJ has
  Alt. Trigger **and proximity > 0**; slot 180 (0x7d7a60) builds on it. With proximity 0 the grenade is
  an impact projectile and goes off on first contact. Vanilla's only lobbers are the six runes, all
  proximity 150, timer 0.
- An alt-trigger projectile counts its float at +0x1a8 down each update and explodes at 0
  (0x7ed986); +0x1ac is the beep interval. Launch leaves +0x1a8 at a "not counting" sentinel. Proximity
  detection explodes the round at once (rune behavior): a proximity of 10,000 set in memory blew the
  grenade up at the hand.
- Measured on the headless instance with the frag grenade's PROJ patched in memory: proximity 0 (or
  -1) exploded at the release; proximity 1.0 did not explode at the hand, on landing, or in the next 15 s.

So a fused-only lobber (`is_fused`: lobber, Explosion and Alt. Trigger, proximity 0, timer > 0) is
written with proximity `FUSE_PROXIMITY` (1.0, the value tested), which holds its explosion, and the
weapon's sidecar entry carries the timer as `fuse`. FalloutRuntime hooks every call of
`Projectile::Launch` (id 44108, called by `TESObjectWEAP::Fire` at +0xe60) to catch the handle of the
round it fires, and on the next main-thread tick writes the fuse into +0x1a8 and +0x1ac; the engine's
own countdown then explodes it, owned by the thrower. 6 PROJs in Fallout3.esm and 13 in FalloutNV.esm are fused
(grenades, bombs, dynamite); thrown knives, spears and hatchets are missiles and stay as authored.
Mines (proximity 100) keep their authored proximity ([mines](#mines)).

This is the source game's own rule: the decomp's `Projectile` launch (`references/fnv_decomp`,
`projectile.cpp`) sets the countdown to the PROJ's explosion timer whenever
`GrenadeProjectile::IsProximityTriggered` (0x009bdf80: Detonates, or Alt. Trigger with proximity > 0) is
false, and `UpdateDetonation` (0x009c3190) counts it down and explodes at 0.

### <a id="flight"></a>Flight: the round is a Havok body, as in New Vegas

New Vegas throws a grenade or mine as a rigid body that arcs, bounces, rolls and settles (the decomp's
`GrenadeProjectile::HandleContactHit` takes Havok contacts). Skyrim's `GrenadeProjectile` never moves
itself: its update (vtable slot 171, 0x7d6ee0) only runs the detonation, every motion-type call with
"dynamic" sits in the Explosion and Arrow code, and `Projectile::InitHavok` (slot 102, 0x7e5380) gives
a projectile a phantom and makes its model keyframed. Runes work because the spell finds the landing
spot first. A thrown round therefore hung where it left the hand (measured: the same position from
launch to explosion), with a vanilla apple model too, and with a collision layer set.

`thrown.cpp` steps each thrown round on a 16 ms main-thread tick until it is gone:

1. once its model is loaded, `TESObjectREFR::InitHavok` (id 19718, the base the projectile overrides)
   puts the model's body in the cell's world, then the sequence the engine runs when an arrow drops
   (0x7df504..0x7df55c): ids 77867, `SetMotionType` 77866 (dynamic), 77875;
2. a tick later, `SetLinearVelocity` (id 26008) with the round's launch velocity (+0x104, game units;
   the call scales to Havok). Set in the same tick as the body joins the world, it was ignored; passed in
   Havok units, the grenade dropped almost straight down;
3. every tick, the round's position (+0x54) is copied from its model, so the explosion and the mine
   check are where the body is.

Only a lobber flies this way: the sidecar's `flight` is 1 when the weapon's PROJ is a lobber
(`is_lobber`), and an older sidecar without the key keeps the old rule (every thrown round). Skyrim's
missile and arrow projectiles move and hit on their own, so New Vegas's throwing knife, spear and
hatchet (FNV PROJ type 1, missile) and Morrowind's darts keep the engine's own flight and impact
damage. The Havok flight was built and measured for grenades and mines only.

Measured (FalloutNV.esm, QASmoke, normal speed): the frag grenade flew about 800 units, bounced off a
wall, rolled and settled on the floor, and exploded there at 2.6 s, killing a paralyzed raider beside it
(35 health to -95; the explosion deals 125). The frag mine, at its authored speed 400, landed about 250
units ahead on the floor and settled; a raider set beside it armed it (0.65 s) and died. Testing note:
leftover actors and paused menus from earlier runs gave false "no damage" results twice; restart the
instance between damage measurements.

### <a id="mines"></a>Mines: New Vegas's trigger, not the rune's

Skyrim's proximity check (id 44217, 0x7edef0, called once from the projectile update) arms a rune
almost at once on any actor in range. A FO3/FNV mine does more, per the decomp's
`Projectile::CheckExplosionProximity` (FalloutNV.exe 0x009c39e0) and `IsFightReactionAllowed`
(0x009c3930):

- The radius is the PROJ's proximity, times `fMineExteriorRadiusMult` outside (authored 1.6 in both
  games).
- It looks over the high-process actors and the player, skipping fliers, child-sized actors, ghosts and
  the dead. The shooter counts only while `iProjectileMineShooterCanTrigger` > 0 (authored 1), and the
  shooter's reaction to the actor must be Neutral or Enemy, so the placer (Ally to themself) and their
  friends walk past.
- An actor found arms the countdown: `fMinesDelayMin` (authored 0.2 s) plus the PROJ timer times the
  actor's Explosives / 100 for a character; `fMinesDelayMin` alone for a creature. A skilled character
  has longer to get clear.

The import lists every mine PROJ (`is_mine`: Explosion and Alt. Trigger with proximity > 0, the
plugin's and its masters'; 7 in FalloutNV.esm, 5 in Fallout3.esm) and the three settings (the plugin's
GMST over its masters') in the guns sidecar's `mines` block. FalloutRuntime (`mines.cpp`) patches every
call of the proximity check: a listed mine runs the rule above and writes the countdown into +0x1a8;
anything else runs Skyrim's check. Explosives comes from MorrowindRuntime's `TESCustomSkillLevel`
export (the player's skill, an NPC's skill faction rank; none for a creature).

Not ported: the player's perk-entry chance roll (no converted perk sets it), the owner-faction exclusion
of a placed, owned mine.

Measured on the headless instance (FalloutNV.esm, QASmoke, normal speed, frag mine): the placing clip
`1lmplacemine` plays and the round lands; the placer stood 11 units from their own mine for 6 s without
setting it off; a raider (`Raider1MeleeHM`, authored Explosives 15) set beside it armed it for 0.65 s
(0.2 + 3.0 x 15 / 100) and the blast killed or wounded it (35 health to dead twice, to 13 once at
~45 units). Testing note: the instance's Classic Pack message boxes pause the game, and an explosion
placed while paused does nothing; answer them first (`press_message_button`).

### <a id="two-games"></a>Fallout 3 and New Vegas installed together

Both games patch the same humanoid graphs (`0_master.hkx`, the first-person one, the character files)
with the same gun states and append the same set file, `TES4Guns.txt`. Applied together, the gun states
never started (`sae TES4GunFire`: "The event was not processed by the graph"). Every behavior patch and
every append now carries a [claim](../reference/tes_runtime_fragments.md#claims) on `TES4Guns.txt`
(`GUN_SET_PRECEDENCE`: New Vegas 2, Fallout 3 1). CreatureRuntime drops Fallout 3's before anything is
applied, so with both installed every gun, Fallout 3's included, plays New Vegas's clips through New
Vegas's graph. The composer's first-wins rule for a repeated append only decides ties.

## <a id="beams"></a>Laser beams fade like Fallout's

**Code:** `tes_runtime/fallout/beam.cpp`.

FO3/FNV lasers fire Beam projectiles (FO3 `BeamLaserProjectile`: type 4, Fade Duration 0.14 s; 5
beam PROJs in Fallout3.esm, 14 in FalloutNV.esm). Converted, the beam hung in the air at full
brightness for over 2 s and was gone only by ~5 s, staying put while the gun moved on. Fallout draws it
and fades it over Fade Duration.

Skyrim fades a projectile only while bit 5 (0x20) of its flags at +0x1d4 is set: `Projectile::Update`
(0x7e5a7d, SkyrimSE 1.6.1170) then lowers its alpha by dt / Fade Duration (BGSProjectile +0xc4) and
removes it at 0. A beam gets that bit in one place for a single shot: BeamProjectile's vtable slot 192
(0x7cba10, id 43758), which the 3D-load step (0x7ee7ac) calls for every beam, sets it only when the
beam's spell (+0x160) has casting type 1, fire-and-forget (`MagicItem` vtable slot 85). A concentration
beam gets it from the beam update (0x7cb4ac) after twice its relaunch interval. A beam a weapon
launches has no spell, so it never fades. Vanilla never launches one: none of Skyrim.esm's AMMO or WEAP
records names any of its 12 Beam PROJs.

FalloutRuntime wraps slot 192 on BeamProjectile's vtable (id 209914): the engine's code runs, then a
beam with no spell gets the fade bit a fire-and-forget spell beam gets. Spell beams are unchanged.

<a id="beam-impact-force"></a>**A weapon's beam with an impact force draws nothing.** The Gatling laser
(`BeamLaserAutoProjectile`, Impact Force 2.0; every other Fallout 3 beam has 0) fired, spent its cells
and hit, but no beam ever showed, even at `sgtm 0.1` where the laser rifle's beam stays on screen for a
second. Measured on the headless instance with Fallout 3 alone, each change on a scratch copy of the
built plugin: the supersonic flag the laser beams carry changed nothing; pointing the gun at the laser
pistol's beam drew beams; the Gatling's own beam with only Impact Force set to 0 drew beams from the
barrel. Vanilla beams carry impact force (11 of Skyrim.esm's 12) but only spells launch them; no vanilla
weapon fires a beam. Where Skyrim drops a weapon beam with a force was not found: the three readers of
`BGSProjectile` +0xC8 in the projectile code are the cone projectile's push (id 43802), the hit impulse
on a dynamic body (id 44215) and an actor push (id 43854). So a Beam PROJ is written with Impact Force 0
(`projectile_falloutnv.convert_PROJ`). **Open:** the push a beam gave in Fallout is lost (in New Vegas the
Tesla cannon's 18.0 and the Gatling laser's 2.0).

<a id="beam-reuse"></a>**Every shot makes its own beam.** The Gatling laser lost its beams after the first
burst: the user's log showed 4 hits on the first press, then 0 hits from 41 shots over three presses, and
in a fresh headless game a held trigger drew a beam only in its first two frames. `Projectile::Launch`
(SkyrimSE 1.6.1170 0x7e46c0, SE 1.5.97 0x74b170, VR 0x776440) treats a Beam (BGSProjectile +0x80 &
0x7f0000 == 0x40000; the same gate covers Flame, 0x80000) as a concentration spell's: when LaunchData
byte +0x9f is 0, it looks for a live projectile with the same base (+0x40 vs LaunchData +0x20), shooter
(+0x128 vs +0x28) and casting source (0x7ef760 over the table at 0x20fba60). If it finds one, it re-aims
that beam instead of making a new one. A spell beam relaunches into itself; a fast gun's next shot found
the last shot's fading beam, so the shots that followed it drew nothing and hit nothing. Launch ran once
per shot event (47 of 47). With the gate jumped over in memory, every frame drew a beam.
`LaunchHook` (`fire.cpp`) sets +0x9f for a Beam a gun fires (`FireRound`), so each shot makes its own beam
as in Fallout. Spells keep the reuse. Proof (`temp/fo3_gatling_beams/proof/`): the same 3 s hold in the
same spot draws no beam with only this store disabled, and a beam in every frame with it. About 150 clicks in first
person, third person and zoomed all spent a charge, except during reloads.

The Gatling laser's barrel node is `##ProjectileNode`, an animated part, where the other guns name it
`ProjectileNode`; Fallout looks for the second when the first is missing (`TESObjectWEAP::GetFireNode`,
@fnv 0x00525700), and so does the [firing node](#firing-node) hook now. Census: only `lasergatling.nif`
in Fallout 3; in New Vegas the Gatling laser's four meshes and the plasma caster's two.

Ruled out on the headless instance (Fallout3.esm, Megaton01, a side view, the laser rifle), each by
patching a scratch copy of the built plugin: clearing Alt. Trigger (0x04, set on FO3's lasers and on no
vanilla beam); `ShockBoltAim`'s range, collision radius, Lifetime (0.35) and relaunch interval with
flags 0; and the vanilla `lightningbolt02.nif` as the beam model. All lingered the same. With the
hook, the beam shows for ~0.12 s and is gone by +0.15 s.

