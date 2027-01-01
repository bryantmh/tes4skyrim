# tes5_import/packages/converter.py - AI packages

**Code:** `tes5_import/packages/converter.py`, `tes5_import/packages/actor_wiring.py`, `tes5_import/dialogue/converter.py`, `tes5_import/base/conditions.py`

## Contents

- [PACK Conversion Plan (TES4 → TES5)](#pack-conversion-plan)
- [1. Ground truth (verified, not assumed)](#1-ground-truth)
- [2. What we have on the TES4 side](#2-what-we-have-tes4)
- [3. Design](#3-design)
- [4. Implementation order](#4-implementation-order)
- [5. Verification](#5-verification)
- [6. Risks](#6-risks)
- [7. GetVMScriptVariable package gates need the script on the PLACED ref (2026-07-20)](#7-getvmscriptvariable-package-gates-need)
- [8. PLDT alias locations must be type 8, not type 9 (2026-07-20)](#8-pldt-alias-locations-must)
- [9. QUST.DNAM.Priority must stay in the engine's 0-100 band (2026-07-20)](#9-qustdnampriority-must-stay-engines)
- [10. What the engine actually does with a PACK (disassembly, 2026-07-20)](#10-what-engine-actually-does)
- [PACK conversion: the 2026-08-17 fix pass](#pack-conversion)
- [Status after the 2026-08-17 fix pass](#status-after)
- [PACK conversion: verified-correct behaviour](#pack-conversion-2)
- [Verified correct — do NOT "fix" these](#section)
- [Shop doors: Unlock Doors At Location becomes Unlock At Start](#shop-doors-unlock-at-location)
- [Follow with a destination is FollowTo](#follow-with-a-destination-is-followto)
- [The pathing queue cap: why test-speed NPCs freeze on a valid package](#the-pathing-queue-cap)
- [Own-list copies: load-time placement sees the authored package list](#own-list-copies)

## PACK Conversion Plan (TES4 → TES5)
<a id="pack-conversion-plan"></a>

Goal: **Oblivion-equivalent AI behavior expressed in Skyrim syntax.** Not
"records that load" — actors must keep their schedules, walk their routes,
follow, escort, flee, and ambush the way they did in Oblivion.

> **Status: IMPLEMENTED (updated 2026-07-26).** This document is the design plan
> that the implementation followed; the ground-truth sections below are still the
> reference for how Skyrim's package model works. The status text that used to
> head this file described the pre-implementation state and is preserved at the
> bottom under "Historical: pre-implementation status" so its dated claims are not
> mistaken for current behavior.
>
> Current reality:
> - `PACK` is **NOT** in `SKIP_TYPES` — it is converted.
> - `convert_PACK` lives in [tes5_import/packages/converter.py](../../tes5_import/packages/converter.py)
>   (with templates in [pack_templates.py](../../tes5_import/packages/templates.py)), not
>   in `record_types/dialog_misc.py`, and is live code.
> - PACK is written in its **own phase (import_main Phase 3b2), after QUST**,
>   because quest packages need the aliases to exist first — it is deliberately
>   not in the generic dispatch table.
> - For the verified engine contracts that came out of this work (PTDA distance,
>   Ambush→approach, force-greet topic binding, template data inputs), see
>   [package_ai_contracts.md](../reference/package_ai_contracts.md).

---

## 1. Ground truth (verified, not assumed)
<a id="1-ground-truth"></a>

Sources: `references/xEdit/Core/wbDefinitionsTES5.pas` (PACK at line 11182) and a
census of all 5,961 `PACK` records in `references/Skyrim.esm/PACK.txt`.

### 1.1 The template model — this is the whole architecture

Skyrim packages come in two kinds, and the census settles which one we build:

| Kind | `PKDT.Type` | Has Procedure Tree (`PRCB`) | Count in Skyrim.esm |
|---|---|---|---|
| Template **root** | **19** (`0x13`) | yes | 104 |
| Package **instance** | **18** (`0x12`) | no | 5,758 |

**96.6% of vanilla packages are instances that carry no procedure tree at all.**
They point `PKCU.PackageTemplate` at a root and supply *data inputs*. The root
owns the behavior; the instance owns the customization (destination, target,
radius, schedule, conditions, owner quest).

> `PKDT.Type` is **not** the behavior selector. It only says "I am a template" (19)
> or "I am a package" (18). Behavior lives in the template you point at. Any plan
> that tries to map TES4 `PKDT.Type` onto `PKDT.Type` is building the wrong thing.

**Therefore: we never author procedure trees.** We emit Type-18 instances that
point at stock Skyrim.esm template roots (master index 0, no remapping needed) and
fill in their data inputs. This is exactly what the CK does.

### 1.2 The data-input contract

A template root declares its public inputs as an ordered `UNAM`/`BNAM`/`PNAM`
list. An instance must supply values in a parallel `ANAM`(+`CNAM`/`PLDT`/`PTDA`)
list, then repeat the same `UNAM` index list, then `XNAM`.

Verified instance — `WERoad02Follow` (`0010F589`), a Follow instance.
**⚠ WERoad02 is a HORSEBACK world encounter — its `Ride Horse?=1` /
`Prefer Preferred Path?=1` values are the exception, not the norm (root and
41/44 vanilla Escort instances, 121/124 Follow instances use 0). Freezing
those values as converter defaults made every converted escort/follow NPC
stand still (a horseless actor with Ride Horse?=1 never moves — Pinarus
Inventius in FGC01Rats). Defaults now mirror the template ROOT; the TES4
Use-Horse flag (PKDT 0x00800000, 65 packages) sets `ride_horse` explicitly
in `pack_converter._choose()`. Fixed 2026-07-19.**

```
PKDT.hex = 00000000 12 00 02 82 FFFF 0000   ; Type=18 (instance)
CTDA     = <condition>
QNAM     = 001027A5                          ; owner quest
PKCU.hex = 06000000 2C9B0100 04000000        ; 6 inputs, template=00019B2C (Follow), version=4
ANAM=SingleRef  PTDA = Type 4 (RefAlias), alias 0x29, count 0
ANAM=Float      CNAM = 256.0     ; Min Radius
ANAM=Float      CNAM = 512.0     ; Max Radius
ANAM=Bool       CNAM = 1         ; Accompany?
ANAM=Bool       CNAM = 1         ; Ride Horse?
ANAM=Bool       CNAM = 0         ; Need LOS?
UNAM=0 UNAM=1 UNAM=2 UNAM=4 UNAM=6 UNAM=8
XNAM=9
POBA/INAM/PDTO  POEA/INAM/PDTO  POCA/INAM/PDTO
```

The `UNAM` index list and `XNAM` value are **copied verbatim from the template
root** — they are the root's public-input signature, not something we compute.
`XNAM` is the root's marker byte-count value (`9` for Follow, `5` for Travel,
`32` for Sandbox, `20` for EscortPlayerWhenNear).

`PKCU` = `DataInputCount:u32`, `PackageTemplate:formid`, `VersionCounter:u32`.
`DataInputCount` is the number of `ANAM` value entries (6 above), which equals the
number of `UNAM` entries.

### 1.3 Template roots we will target (all vanilla Skyrim.esm, master index 0)

Skyrim ships a **dedicated template for nearly every Oblivion package type**. This
is the crux of the whole plan: we are not approximating Oblivion behavior with
generic Skyrim sandboxing — we are mapping each Oblivion type onto the Skyrim
template that implements *the same procedure*.

| FormID | EditorID | Procedures in its tree | Key inputs |
|---|---|---|---|
| `00016FAA` | `Travel` | Travel | Place to Travel *(Location)*, Ride Horse, Prefer Preferred Path |
| `0001C254` | `Sandbox` | Travel → UnlockDoors → Sandbox | Location, + 10 booleans (Eating/Sleeping/Conversation/IdleMarkers/Sitting/Wandering/SpecialFurniture…), Energy |
| `00019714` | **`Eat`** | Travel → UnlockDoors → Find → Sandbox → **Acquire** → Find | **Eat Location**, **Food Criteria**, NumFoodItems, Chair Target, Wait Time |
| `00019717` | **`Sleep`** | Travel → **LockDoors** → Find → Sandbox → **Sleep** | **Sleep Location**, **Search Criteria** (bed), Warn Before Locking, Lock Doors |
| `00017723` | **`Patrol`** | Patrol | Patrol Start, Patrol Radius, Repeatable?, Start At Nearest?, Static Pathing? |
| `000503D0` | **`HoldPosition`** | HoldPosition | Hold Position Location, Radius, Center |
| `000A9277` | **`SitTarget`** | Sit → Wait | Sit Location, Search Criteria, **Chairs** *(ObjectList)*, Wait Time |
| `00019B2C` | `Follow` | Follow | Target to Follow *(SingleRef)*, Min/Max Radius, **Accompany?**, Ride Horse?, Need LOS? |
| `00069665` | `EscortPlayerWhenNear` | Escort → Travel | Target to Escort *(SingleRef)*, Destination *(Location)*, Distance to Wait for Player, Follower Min/Max Distance, Run if Behind |
| `000C7039` | **`FleeTo`** | Flee | Distance to Flee, **Flee To Location**, **Flee From Target**, Goal Radius, Quiet? |
| `0003C1C4` | `ForceGreet` | Travel → ForceGreet → Sandbox | Target, Location, **Topic**, Forcegreet Distance, Trigger Radius |
| `000F5842` | `UseMagicRepeat` | (dump before use) | — |

Note `Eat` and `Sleep` are *not* Sandbox-with-a-boolean — they are their own trees
with an `Acquire` procedure (go get food) and a `Sleep`+`LockDoors` procedure
respectively. Using them instead of Sandbox is what makes an Oblivion innkeeper's
"eat at 8pm in the tavern" actually read as eating rather than milling around.

**Step 0 of implementation is still to dump every root we intend to use and freeze
its exact `UNAM`/`BNAM` signature** (`tools/esm/pack_template_dump.py`). The tables in
this document are a design aid, not the source of truth — inputs are positional.

### 1.4 Substructures

`PKDT` (12 bytes): `GeneralFlags:u32`, `Type:u8`, `InterruptOverride:u8`,
`PreferredSpeed:u8` (0 Walk/1 Jog/2 Run/3 FastWalk), `pad:u8`,
`InterruptFlags:u16`, `pad:u16`.

`PSDT` (12 bytes): `Month:s8`, `DayOfWeek:s8`, `Date:u8`, `Hour:s8`, `Minute:s8`,
`unused[3]`, `Duration:s32` **in minutes**. TES4 `PSDT.Duration` is in *hours* —
multiply by 60. TES4 `PSDT.Time` is an hour → `Hour`, `Minute=0`. `-1` = Any.

`PLDT` (12 bytes): `Type:s32`, `Value:4`, `Radius:s32`. Types: 0 Reference,
1 Cell, 2 Near Package Start Loc, 3 Near Editor Loc, 4 Object ID, 5 Object Type,
6 Keyword, **8 Alias**, **9 Reference (alias)**.

`PTDA` (12 bytes): `Type:s32`, `Target:4`, `Count/Distance:s32`. Types:
0 Specific Reference, 1 Object ID, 2 Object Type, 3 Linked Reference,
**4 Ref Alias**, 6 Self.

### 1.5 PKDT General Flags (TES5)

`0x1` Offers Services · `0x4` Must complete · `0x8` Maintain Speed at Goal ·
`0x40` Unlock doors at start · `0x80` Unlock doors at end · `0x200` Continue if PC
Near · `0x400` Once per day · `0x2000` Preferred Speed · `0x20000` Always Sneak ·
`0x40000` Allow Swimming · `0x100000` Ignore Combat · `0x200000` Weapons
Unequipped · `0x800000` Weapon Drawn · `0x8000000` No Combat Alert.

<a id="interrupt-flags"></a>
### Interrupt flags

**Code:** `DEFAULT_INTERRUPT` in `tes5_import/packages/converter.py`.

PKDT Interrupt Flags (TES5 only) authorize an actor to INTERRUPT the running
package to speak: `0x01` Hellos to player, `0x02` Random conversations, `0x80`
Allow Idle Chatter, plus combat/corpse/aggro observation bits.

Oblivion has one lever, <a id="skip-fallout-behavior"></a>**Skip Fallout Behavior** (`0x1000`), on 1,702 of
Oblivion.esm's 7,209 packages. "Fallout" is falling out of the package:
FalloutNV's `Actor::ShouldSkipFallOutBehavior` lists hellos, random conversations,
watching combat and reactions. In Oblivion.exe `0x5ed730` (may this actor
converse; asked for each nearby partner by the social routine `0x62da10`) returns
false when bit 12 of the current package's flags is set, and the starter's side
tests the same bit at `0x638983`. So `packages/interrupt_oblivion.py` clears
Random conversations on such a package, whatever kind it is. An earlier version of
this section said no flag concerned dialogue; the Emperor's escort then traded
gossip in the prison cell ("The Emperor and his three sons, dead"), while 0x1000
is on nearly every package of the escort.

The other flags do not concern speech ("No Idle Anims" is idle ANIMATIONS), and
Oblivion paces ambient chatter GLOBALLY through GMSTs
(`AMBIENT_GMST_OVERRIDES` in `tes5_import/base/constants.py`).

The value was once `0xFFFF`, which is not a translation of anything: per UESP,
`0xFFFF` is precisely what the CK's "Set all interrupt flags" button writes.
Every one of the 7,209 converted packages therefore force-authorized all nine
interrupts, so every NPC was permanently allowed to break off whatever they
were doing to greet or chatter -- the "NPCs quip every few seconds, anywhere,
even mid-scripted-sequence" defect.

The over-correction to `0x0000` caused the OPPOSITE defect: actors locked in a
package stopped responding to COMBAT.  The CharacterGen ambushes stood in a
swords-out staring match until the player threw the first punch, because these
flags gate more than chatter -- `0x04` "Observe combat behavior", `0x10`
"Reaction to player actions" and `0x40` "Aggro Radius Behavior" authorize the
actor to break off the package and fight.  A census of Skyrim.esm's 5,961
packages shows `0x0000` is NOT a neutral default: the 1,411 vanilla packages
carrying it are scene lockdowns by name (dunCGAlduinBaitStayAtLinkedRefNoCombat,
pelagiusHoldPosSleepIgnoreCombat, CWFinaleEnemyLeaderWaitForExecution,
MQ206PaarthurnaxCombatHoldPosition, DefaultMasterPackageNoInterrupt,
MQ106GuardsFleePatrol...), while ordinary live-your-life packages authorize the
behavior bits (observe-combat is set on 64.2%, aggro-radius on 56.3%,
reaction-to-player on 56.4%).

TES4 packages never gate combat response at all (its only lever is the
Defensive Combat flag, which we deliberately drop -- see
`project_defensive_combat_flag`), so the default is `0x0046`: COMBAT bits ON (an
actor in a package still fights, exactly as in Oblivion), and the vocal bits OFF
except `0x02` Random conversations.  `0x10` "Reaction to player actions" stays
off: it authorizes spoken reaction comments, and a converted scene actor barking
one over a scripted Say line disturbs conversation timing.

<a id="oblivion-hellos"></a>**Hellos are on for every package without Skip Fallout Behavior (2026-12-31).** Oblivion's
`Actor::Update` (tes4decomp `AI/Actor.cpp`) gives a person who notices the player within `fAIMinGreetingDistance` (150)
the HELLO topic from any package but one with that flag. Skyrim asks the package for bit 0x01 first. This section once
said the timers alone govern hellos; they do not, so no Oblivion person ever greeted: Owyn of the Arena faced the
player in silence. The chatter that had the bit turned off came from GREETING lines on the same channel, which
[now need a conversation](tes5_import_dialogue.md#problem-1-greeting-lines-are). Nehrim has no HELLO lines.

Random conversations is ON because Oblivion let an actor on any package without
Skip Fallout Behavior be drawn into an NPC-to-NPC conversation, and without the bit Skyrim never offers a
Travel/Acquire/Escort actor to the ambient conversation quests -- see
[tes5_import_ambient_conversations.md](tes5_import_ambient_conversations.md#random-conversations-package-flag).

The combat bit itself is dropped again for every TES3 / TES4 package when it is packed
([no spectators](#no-spectators)).

### 1.6 How a package reaches an actor

Two routes, and vanilla uses both:

- **`PKID` on the actor** — the actor's own standing package list (schedules).
- **`ALPC` on a quest reference alias** — quest packages. Vanilla Skyrim.esm has
  **4,125 `ALPC` entries**. Alias packages outrank the actor's base list while the
  quest is running, which is precisely how Oblivion's "quest package with a
  `GetStage` condition sitting at the top of the NPC's list" behaves.

Our `convert_QUST` ([tes5_import/dialogue/converter.py:379](../../tes5_import/dialogue/converter.py#L379))
currently emits **no aliases at all**. That is a hard prerequisite for quest
packages.

---

## 2. What we have on the TES4 side
<a id="2-what-we-have-tes4"></a>

`export/Oblivion.esm/PACK.txt` — 7,209 records, and the exporter already emits
every field we need (`PKDT.Flags/Type/Format`, `PSDT.*`, `PLDT.Type/Location/Radius`,
`PTDT.Type/Target/Count`, `Condition[N].Raw`).

| TES4 Type | Count | Target template | Fidelity |
|---|---:|---|---|
| 6 Travel | 1,924 | `Travel` | **exact** — same procedure |
| 5 Wander | 1,820 | `Sandbox` | **exact** — TES4 Wander = wander/sit/idle in a radius, which is what Sandbox does |
| 3 Eat | 829 | `Eat` | **exact** — dedicated tree w/ Acquire+Find-chair |
| 8 UseItemAt | 751 | `SitTarget` / `Activate` / `Travel` | **partial** — see §2.1, §3.2 |
| 0 Find | 741 | `Activate` / `ForceGreet` / `Sandbox` | **partial** — see §2.1, §3.2 |
| 4 Sleep | 725 | `Sleep` | **exact** — dedicated tree w/ bed-find + LockDoors |
| 1 Follow | 208 | `Follow` | **exact** |
| 9 Ambush | 80 | player target: `ForceGreet`; actor target at a place: `TES4AmbushNear` ([§](#ambush-at-a-place)); actor target, no place: `Follow`; no target: `HoldPosition` + Weapon Drawn / No Combat Alert | **close** |
| **2 Escort** | **75** | `TES4EscortWhenNear` (converter-owned root) | **exact** ← *fgc01rats*; see [§ escort restarts](#escort-restarts-when-the-target-returns) |
| 7 Accompany | 40 | `Follow` w/ `Accompany?=1` | **exact** — Skyrim models Accompany as a Follow input |
| 10 FleeNotCombat | 11 | `FleeTo` | **exact** |
| 11 CastMagic | 5 | `UseMagicRepeat` | **close** |

3,874 have conditions, 6,576 have `PLDT`, 1,776 have `PTDT`.

### 2.1 Fidelity analysis — where Oblivion behavior does and doesn't survive

**Locations carry over almost exactly.** TES4 `PLDT` types and TES5 `PLDT` types
are the same enum for 0–5, and vanilla Skyrim *uses* the ones we need:

| TES4 PLDT type | Uses | TES5 support |
|---|---:|---|
| 0 Near Reference | 4,647 | type 0 — used 4,048× in vanilla |
| 3 Near Editor Location | 856 | type 3 — used 605× |
| 1 In Cell | 746 | type 1 — **used 448× in vanilla**, so cell-scoped Eat/Sleep survive |
| 2 Near Current Location | 237 | type 2 — used 341× |
| 4/5 Object ID / Type | 14 | types 4/5 exist |

So "sleep in *this* bed", "eat in *this* cell", "wander within radius R of *this*
marker" all translate 1:1. This is the single biggest reason the schedules survive:
**the spatial data is not being approximated, it is being copied.**

**Schedules carry over exactly.** `PSDT` is month/day-of-week/date/hour/duration in
both games. The only conversion is hours → minutes on Duration. An NPC who ate at
20:00 for 2 hours still does.

**Conditions carry over** via the existing CTDA translator, which is what preserves
the *activation logic* (`GetStage`, `GetDayOfWeek`, disposition checks).

**Where it degrades — be honest about these:**

1. **UseItemAt (751)** — TES4's target is an *object type* (336) or *object ID*
   (318) more often than a specific ref (97): "use any chair", "use any bed".
   Skyrim's `SitTarget` takes a `Chairs` ObjectList input, which covers the common
   furniture cases, but TES4 UseItemAt could point at arbitrary activators. Plan:
   route furniture-ish targets to `SitTarget`, everything else to `Travel` +
   Sandbox-with-special-furniture at the location. Some "use this specific device"
   packages will read as "go there and idle." Accept, document, revisit.

2. **Find (741)** — TES4 Find = travel to a location *and locate an object/actor
   there*, with the object in `PTDT` (464 specific refs, 84 object types). Skyrim's
   `Eat` template has a `Find` procedure but there is no standalone generic Find
   root. Plan: `Travel` to the `PLDT` + Sandbox at the destination. The travel and
   the destination — the parts a player observes — are exact; the "locate this
   object" tail is dropped.

3. **Ambush (80)** — Skyrim has no Ambush procedure. A targetless Ambush is
   `HoldPosition` + `Weapon Drawn` + `No Combat Alert` ("wait hidden, weapon out,
   don't call for help"); the trigger-on-detection nuance is the combat AI's, not
   the package's. 64 of the 80 target the PLAYER and are scripted approaches, not
   attacks: those convert to ForceGreet (an actor target gets Follow)
   ([Ambush is an approach](../reference/package_ai_contracts.md#ambush-is-an-approach-not-an-attack)).

4. **PKDT flag bits without TES5 equivalents.** TES4 "Once per day" → TES5 `0x400`
   (same concept, different bit). TES4 "Always run" → `PreferredSpeed=Run` +
   `0x2000`, not a flag. Bits with no counterpart are dropped, not guessed. **Do
   not map a TES4 flag onto a TES5 "Unknown NN" bit** — the old `convert_PACK`
   docstring proposed exactly that ("0x2000 Always run → 0x02000000 Unknown 26"),
   which would set random engine behavior.

**Net:** ~6,300 of 7,209 packages (87%) map onto a Skyrim template that runs the
same procedure with the same location, the same schedule, and the same conditions.
The rest degrade to travel-and-sandbox, which is strictly better than today's
"everything is one sandbox and nobody moves."

---

## 3. Design
<a id="3-design"></a>

### 3.1 New module: `tes5_import/packages/converter.py`

Own file (CLAUDE.md: keep files < ~1000 lines; `dialog_misc.py` is already large).
Delete `convert_PACK` from `dialog_misc.py`.

```
TEMPLATES = {...}                  # dumped from Skyrim.esm, §1.3 — the input signatures
build_package(rec, ctx) -> bytes   # one TES4 PACK → one TES5 PACK instance
```

The core is a **template-instance emitter**:

```
emit_instance(template, inputs, flags, speed, schedule, conditions, owner_quest)
  PKDT  <- flags | Type=18 | preferred speed | interrupt flags
  PSDT  <- schedule (hours→minutes)
  CTDA* <- translated conditions
  QNAM  <- owner quest (quest packages only)
  PKCU  <- (len(inputs), template.formid, version)
  ANAM/CNAM/PLDT/PTDA per input, in the template's declared order
  UNAM* <- template.unam_indices  (verbatim)
  XNAM  <- template.xnam          (verbatim)
  POBA/INAM/PDTO  POEA/...  POCA/...   (all three required)
```

Everything else is a per-TES4-type function deciding *which template* and *what
inputs*. That keeps the type-specific logic small and declarative.

### 3.2 Type mapping (behavior-first)

Each rule below preserves the TES4 `PLDT` (location, **including its type and
radius**), the `PSDT` schedule, and the conditions. Only the *procedure* is
re-expressed in Skyrim's vocabulary.

- **Travel (6)** → `Travel`. `PLDT` → *Place to Travel*. TES4 "always run" →
  `PreferredSpeed=Run` + `0x2000`.
- **Wander (5)** → `Sandbox` at `PLDT`, radius preserved. Booleans:
  Wandering/Sitting/IdleMarkers/Conversation on.
- **Eat (3)** → `Eat` template. `PLDT` → *Eat Location*. The template's own
  Find→Acquire→Sandbox chain does the food-seeking; `PSDT` carries the mealtime.
- **Sleep (4)** → `Sleep` template. `PLDT` → *Sleep Location*. Template finds the
  bed and locks doors; `PSDT` carries bedtime and duration.
- **Find (0)** → `Activate` when `PTDT` names a specific **ACTI/DOOR/CONT** ref
  (see "operate the thing" below); `ForceGreet` when it names the player;
  otherwise `Travel` to `PLDT`, then Sandbox at destination. (Object-location
  tail is dropped — see §2.1.)
- **UseItemAt (8)** → `SitTarget` when the `PTDT` target is furniture (chair/bed/
  bench, incl. object-type targets → *Chairs* ObjectList); `Activate` for any
  other specific ref; otherwise `Travel` + Sandbox with Special Furniture
  allowed.

#### "Operate the thing": Find/UseItemAt at an activator

Both TES4 types are *seek-then-use* procedures, and Skyrim has no standalone
equivalent — the seek half looks like Travel, but the **use** half is the whole
point, because the target object's `OnActivate` script is what advances the
quest. Routing these to Sandbox leaves the actor standing inert beside the
object forever; worse, this idiom usually carries **no `PLDT` at all**, so the
Sandbox gets an empty location and the actor does not even walk over.

Skyrim expresses exactly this with the **`Activate` template (`00019B2D`)** —
24 vanilla instances, e.g. `MQ101HadvarOpenGate2`, `MS02BorkulOpenDoorPackage`,
`TG08AKarliahOpenGatePackage`, `MQ203DelphineLightRightSconce`.

`pack_converter._operate_target()` is the single decision point for both types:
target must be `PTDT.Type == 0` (specific ref), not the player, and the base
signature decides — UseItemAt takes anything **non-furniture**, Find takes
`ACTI`/`DOOR`/`CONT` only. It also drives the PKDT choice (vanilla speed +
`0xFFFF` interrupts), so the actor can break off its schedule to do the job.

Census of Oblivion's 741 Find packages by target: 230 `NPC_` (a greet — must
stay Sandbox), 123 no `PTDT`, 101 `STAT` (markers — Sandbox), 84+70 object-type
targets, 73 player (ForceGreet), and **24 `ACTI`/`DOOR`/`CONT`** — the operate
set. Getting this wrong stalls scripted sequences with no error and no log
line: `CGRatAmbushAPushBricks` (rat → `CGCrumbleWall01REF`) meant the
CharacterGen wall never crumbled, `setstage MQ01 24` never ran, and the
tutorial rats never turned hostile no matter how long the player waited.
- **Follow (1)** → `Follow`, `PTDA` = target, `Accompany?=0`, radii from `PTDT.Count`
  ([§ authored distance](#follow-keeps-its-authored-distance)). With a
  same-cell `PLDT` destination → `FollowTo`
  ([§ follow with a destination](#follow-with-a-destination-is-followto)).

  <a id="follow-keeps-its-authored-distance"></a>**A follow keeps its authored distance.** On
  a TES4 Follow or Accompany, `PTDT.Count` is the distance the follower keeps: Oblivion.esm's
  values are round distances (300 x23, 256 x18, 400 x17, 128 x15, 350 x14, 150 x13, 500 x12,
  up to 2000; 45 have 0). The converter used it for an Ambush at an actor but dropped it on
  Follow, so every follower crowded its leader at the template's 128 / 256. Run 58a: Astav
  Wirich (MQ05AstavFollowBaurus, 400) ended up in front of Baurus on his way to the cellar
  door of Luther Broad's, about 47 away; Baurus does not walk through him and Astav, already
  close enough, does not move, so both stood for good. In a 60-trip loop it came on trip 19;
  moving Astav aside, Baurus reached the cellar at once. Now Max Radius = Count, Min = half
  of it (at least 64), the rule the Ambush already used (`converter.keep_within`); 0 keeps the
  template's radii.

  <a id="a-follower-left-in-another-cell-travels"></a>**A follower left in another cell travels
  to its leader.** Skyrim's Follow never moves an actor whose cell is not loaded; Oblivion's
  follower reaches its leader anyway. Run full9 (chargen walk_marker_g): Baurus
  (CGBaurusFollowEmperorToF, Follow of the Emperor, 150) was still in ImperialDungeon02 when the
  player went on to marker G in ImperialDungeon03; his cell unloaded, he stood there for good, and
  CharGenQuest waits for him in Dungeon03 before stage 58 -- a player who runs ahead through that
  door is stuck the same way. With his cell loaded again he was through the door at once. A
  Follow of one actor (a specific reference or a reference alias, no reachable destination) now
  uses the TES4AmbushNear root with the leader as its place: Follow while within
  `FOLLOW_ACROSS_RADIUS` (2048) of the leader, else Travel to the leader, which Skyrim also runs
  for an unloaded actor. In the same cell within that radius nothing changes. The PLAYER is a
  leader too: run full12 (se05_anya), Herdir (SE05HerdirFollowPlayer, Follow of the player, 150)
  stood frozen in another cell after the player went on to Anya Herrick, and her line wants him
  within 3000 of her.
  A location that is the leader itself is no destination (2026-12-25): Nehrim's MQ20KimPackageFollow01
  (location and target both the player, 180) was written as FollowTo, and Kim stood outside the door of the
  forgotten fortress for good while the player was two halls in. Two such packages in all games
  (Nehrim 001DBBC4, FalloutNV 0010A4C1).
  A leader named through reference alias 0 is a leader too (2026-12-25): the 0 was read as "no target", so a quest whose
  alias 0 is the player kept the bare Follow (Nehrim 22 packages, Oblivion 84, Knights 8, FalloutNV 30, Fallout 3 39,
  Morrowind_ob 19).
  The travel goes to the leader itself, radius 0 (2026-12-25). The engine measures the radius through the load door too, so
  a wider one ends outside: with the player inside, Kim stopped 1,987 and 994 units from the door at radius 2048, and 181
  from it at the authored 180.
- **Accompany (7)** → `Follow`, `Accompany?=1` — Skyrim models Accompany as a
  Follow input, so this is exact, not an approximation.
- **Escort (2)** → `TES4EscortWhenNear`, the converter's own root
  ([§ escort restarts](#escort-restarts-when-the-target-returns)). `PTDT` →
  *Target to Escort*, `PLDT` → *Destination*.
- **FleeNotCombat (10)** → `FleeTo`. `PLDT` → *Flee To Location*, `PTDT` →
  *Flee From Target*.
- **Ambush (9)** → at the PLAYER: `ForceGreet` (`_pick_ambush`), weapon and sneak
  flags suppressed; at another actor: `Follow` to `PTDT.Count`; targetless:
  `HoldPosition` at `PLDT` + `Weapon Drawn` + `No Combat
  Alert` ([contract](../reference/package_ai_contracts.md#ambush-is-an-approach-not-an-attack)).
- **CastMagic (11)** → `UseMagic` ([casts once and on the spot](#a-cast-package-casts-once-and-on-the-spot)).

### 3.3 Reference targets → aliases

`PTDT.Target = 0x00000014` is the **player**. In Skyrim a package can't name the
player as a raw FormID target in a base-actor package; targets resolve through
`PTDA` Type 4 (Ref Alias) on a quest, or Type 0 against a persistent ref.

Rule:
- Package is quest-owned (has a `GetStage`/`GetQuestVariable` condition, or is
  referenced only from a quest context) → emit as **alias package**: create the
  reference alias on the owning QUST, set `QNAM`, use `PTDA` Type 4 / `PLDT`
  Type 8-9 pointing at alias indices, and attach via `ALPC`.
- Otherwise → base actor `PKID`, `PTDA` Type 0 against the persistent ref.

### 3.4 QUST aliases (prerequisite, `dialog_converter.py`)

Extend `convert_QUST` to emit reference aliases:
`ANAM` (next alias id) then, per alias: `ALST`, `ALID`, `FNAM`, `ALFR` (forced ref)
or `ALUA` (unique actor), `ALPC`* , `ALED`.

Sources for aliases:
1. Every actor named by a quest package's `PTDT`/`PLDT` (e.g. `PinarusInventiusREF`).
2. The player — a `Player` alias (`ALFR = 0x00000014`) for escort/follow targets.
3. TES4 `QSTA` quest targets we already parse.

Aliases must be **stable and idempotent** (index by EditorID) because the Papyrus
`Package Property` bindings and existing quest fragments reference them by name.

### 3.5 Conditions

TES4 `Condition[N].Raw` → TES5 `CTDA` via the **existing** translator in
[tes5_import/base/conditions.py](../../tes5_import/base/conditions.py) — do not
write a second one. Quest packages' `GetStage FGC01Rats == 50` conditions are the
entire activation mechanism, so this must be reused, not approximated.

### 3.6 Actor wiring — retire the substitution shim

[tes5_import/packages/actor_wiring.py](../../tes5_import/packages/actor_wiring.py) currently *drops* types
{1,2,7,8,9,10} and collapses everything else to one sandbox. Once real packages
exist:

- `PKID` = the actor's converted packages, **in TES4 order** (Skyrim, like
  Oblivion, takes the first package whose conditions pass — order is behavior).
- Keep `DPLT` (`DefaultMasterPackageList`) as the fallback beneath them.
- Creatures get the same list, with `DefaultMasterPackageCreature` appended as
  the fallback. Dropping their authored packages stranded scripted creatures
  ([why](tes5_import_actors.md#creature-class-and-package)).
- `packages.py` shrinks to the creature default + a fallback for actors whose
  packages all failed to convert.

---

## 4. Implementation order
<a id="4-implementation-order"></a>

Each step is independently testable; **do not batch them**.

0. **Dump the template roots.** Write `tools/esm/pack_template_dump.py` — given a
   template EditorID/FormID, print its `UNAM`/`BNAM`/`PNAM` signature, `XNAM`, and
   procedure tree from `references/Skyrim.esm/PACK.txt`. Freeze the results into
   `TEMPLATES` in `pack_converter.py`. **No table in this plan is a substitute for
   this step.**

1. **Emitter + Travel.** `pack_converter.py`, `emit_instance`, and TES4 Travel →
   `Travel`. Remove `PACK` from `SKIP_TYPES`. Byte-compare one emitted record
   against a vanilla Travel instance (`MQ303OdahviingWaitToFlyAlias` structure).
   Ship it and check NPCs actually walk their routes.

2. **Routine family** — Wander → `Sandbox`, Eat → `Eat`, Sleep → `Sleep`
   (3,374 records, 47% of the corpus). This is what restores daily routines across
   the whole game, and it is the step where "is this really Oblivion behavior?"
   gets answered empirically: pick an NPC with a known Oblivion schedule (e.g. an
   Anvil innkeeper), and watch a full 24h day at high timescale. They should eat,
   sleep, and open shop at the same hours, in the same rooms, as in Oblivion.

3. **QUST reference aliases** in `convert_QUST` (player alias + actor aliases +
   `ALPC`). No behavior change yet; verify in SSEEdit that aliases resolve.

4. **Escort + Follow + Accompany**, routed through aliases. **This is the
   fgc01rats fix.** The script side already works: `TES4_QF_FGC01Rats.psc` already
   emits `PinarusInventiusRef.EvaluatePackage()` at stage 50, and
   `TES4_FGC01PiranusScript.psc` already emits
   `Event OnPackageEnd(...) If akOldPackage == FGC01PinarusEscort`. Both are
   currently calling into a package record that does not exist. Creating
   `FGC01PinarusEscort` as a real PACK is the *only* missing piece — the
   `Package Property` VMAD binding will then resolve instead of reading `None`.

5. **Find / UseItemAt** (1,492 records — sitting, eating at inns, using furniture).

6. **Ambush / Flee / CastMagic** (96 records — long tail).

7. **Delete the substitution shim** from `packages.py`; wire real `PKID` lists in
   TES4 order.

## 5. Verification
<a id="5-verification"></a>

- **Structural:** SSEEdit loads output with no PACK errors; `tools/` script
  byte-compares a converted instance against its vanilla analogue (per CLAUDE.md:
  verify against **both** the xEdit def and a real Skyrim.esm dump).
- **Behavioral, per stage:** load a save, `tc` off, watch an NPC. Step 1 = NPCs
  travel. Step 2 = NPCs eat/sleep/wander on schedule. Step 4 = **Pinarus follows
  the player after stage 50, and starts the wrap-up conversation when the escort
  ends** (proves `PKID` order, alias resolution, `CTDA` translation, `ALPC`
  priority, `EvaluatePackage()`, and `OnPackageEnd` all line up).

## 6. Risks
<a id="6-risks"></a>

- **`PKDT.Type=19` roots must never be emitted.** Writing a template root as an
  actor's package gives an actor a package with no instance data. Always 18.
- **Input order is positional.** The `ANAM` value list must match the template's
  `UNAM` order exactly; a swapped Float feeds "max radius" into "min radius".
  Drive both lists from one frozen `TEMPLATES` entry so they cannot drift.
- **`PSDT` duration unit.** Hours (TES4) vs minutes (TES5). A 6-hour package
  becomes 6 minutes if missed.
- **Alias index churn.** If alias IDs shift between runs, Papyrus property
  bindings and `ALPC` links break. Assign deterministically.
- **Package order is behavior.** Preserve TES4 `AIPackage[N]` order in `PKID`.
- Old `convert_PACK` docstring is actively misleading (wrong `PKDT.Type` semantics,
  invented template FormIDs like "DefaultTravelToRef 0x000D6B8C"). **Delete it
  with the function**; do not mine it for tables.

## 7. `GetVMScriptVariable` package gates need the script on the PLACED ref (2026-07-20)
<a id="7-getvmscriptvariable-package-gates-need"></a>

Symptom: quest NPCs don't move when they should — Arielle (MG04Restore) never
walks to her rented room, Pinarus (FGC01Rats) never hunts the mountain lions.
Their quest packages (travel / escort / find) are gated by a translated
`GetScriptVariable(ActorRef, packageVAR)==N` → `GetVMScriptVariable(630)` with the
variable name in a `CIS2 ::packageVAR_var` (see the legacy-var-condition note in
docs/commentary/tes5_import_dialogue.md). Everything downstream was correct — the
package was detected as quest-owned, an `ALPC` hung it off the actor's QUST
reference alias, `packageVAR` was declared `Auto Conditional`, and the reveal
INFO's TIF fragment set `ActorRef.packageVAR = N; ActorRef.EvaluatePackage()`.

**The break:** `GetVMScriptVariable(ref, "::var_var")` reads the property off a
script attached to the **reference named in param1 (the ACHR)** — NOT the base
actor. The converter attached the actor script to the base `NPC_`/`CREA`
(object_scripts.SCRIPTABLE_TYPES), and the placed `ACHR` had no VMAD of its own.
A base-attached script propagates to instances for property *access* (the
fragment write works), but the condition *read* fails, so the gate never passes,
the package never wins arbitration, and the actor stays put. Verified against
Skyrim.esm: **100% of vanilla func-630 (`GetVMScriptVariable`) package conditions
name a REFR that carries its own VMAD** holding the variable (RatwayDrawbridgeRef
`::isOpen_var`, ResourceObject `::ResourceState_var`, MG02DraugrAmbushTrigger
`::DoOnce_var`). Every vanilla p1 is a REFR (object) — Bethesda never stores this
on an actor, so the actor case is novel, but the VM contract is identical.

**Fix (`object_scripts._relocate_actor_scripts_to_refs`):** for each `ACHR`/`ACRE`
read by a `GetVMScriptVariable` package condition, relocate the actor's script
VMAD from the base record onto the placed ref (`convert_ACHR` now splices it in as
`EDID VMAD NAME …`). The script is *moved* (base entry removed) so there is one
instance both the write and the read resolve to — unless the base has >1
placement (SI victims, Sheogorath's sheep: 3 bases), where the base keeps its
script and the read ref gains its own copy. Scope: 94 actors relocated across
~142 gated refs. Scripts `extends Actor`, which attaches fine to a placed actor
reference. Regression: `test_actor_script_relocated_to_placed_ref`,
`test_shared_base_keeps_script_and_adds_ref`.

🛑 **Correction (2026-10-02): the "100% of vanilla" census above is wrong.**
Re-measured over Skyrim.esm: 27 of 62 `GetVMScriptVariable` targets carry the
script only on their BASE, and for package conditions alone 8 of 28 do
(`MG01FaraldaBridgeForcegreet` reads `MG05WinterholdTriggerRef::BridgeWarning`).
A base-attached script does satisfy the condition. What kept these actors still
was §8's PLDT type. The relocation is harmless and stays.
See: [wiring audit](../audits/wiring.md#disproven-rules).

## 8. `PLDT` alias locations must be type 8, not type 9 (2026-07-20)
<a id="player-target-is-the-reference"></a>
### A player package target is the REFERENCE, never the base NPC_

"The player", however TES4 spelled it, is the specific reference `PlayerRef`.
Oblivion routinely writes it as Object-ID plus the player's base `NPC_`
(0x07), but Skyrim's escort/follow procedures need a *reference* to act on,
and vanilla is emphatic about which one: **Skyrim.esm names the player as a
package target 543x as (type 0, 0x14) against just 6x as (type 1, 0x07)**.
Left as an Object-ID the engine holds a base form rather than an actor to
follow, so the package is SELECTED but its procedure never engages —
**Morroblivion's chargen guard said "follow me" and stood still**.

`resolve_target` normalizes to the reference FIRST, before the alias lookup,
so the lookup sees 0x14 and a quest package still routes the player through
its quest reference alias (`PTDA` type 4). That aliasing is what lets the
package outrank the actor's standing schedule, so it must not be
short-circuited.

<a id="8-pldt-alias-locations-must"></a>

The fix in §7 was necessary but not sufficient — after it, `sv` on Pinarus showed
`TES4_FGC01PiranusScript` attached to the ACHR, `packageVAR` = 1, the package
property bound, and the quest at stage 50 with every alias filled. He **stood up
out of his chair and then went nowhere**. That symptom is diagnostic: the package
won arbitration and its procedure started, so the fault is in the package's own
data inputs, not the gate.

`build_alias_location` emitted **`PLDT` type 9**. Per xEdit `wbLocationEnum`
(`wbDefinitionsTES5.pas:2620`):

| Type | Meaning |
|---|---|
| 8 | **Alias (reference)** — a REFERENCE alias ✅ what a quest package needs |
| 9 | Alias (location) — an LCTN-type **location** alias |

We were handing a *reference*-alias index to the *location*-alias slot, so the
destination resolved to nothing. Census of Skyrim.esm confirms 9 is a dead end:

```
vanilla PLDT types: {0: 4048, 1: 448, 2: 341, 3: 605, 6: 416, 8: 585, 9: 1, 12: 394}
```

**Type 9 appears once in 6,838 packages; type 8 appears 585 times.** Vanilla
attestation: `WERoad11EscortNoHorse` = `PLDT` type 8 alias 0x22 + `PTDA` type 4.
`PTDA` type 4 ('Ref Alias', 236 vanilla uses) was already correct — only the
LOCATION side was wrong, which is why the escort *target* (the player) was fine
and only the destination was dead.

Fixed to type 8; **85 quest packages** corrected, zero type-9 PLDTs remain.
Regressions: `test_alias_location_uses_reference_alias_type_8`,
`test_quest_escort_location_routes_through_alias_as_type_8`.

Independently confirmed against the engine's own reverse-engineered layout —
CommonLibSSE-NG `RE/P/PackageLocation.h` `PackageLocation::Type`:

```
kNone(-1) kNearReference(0) kInCell(1) kNearPackageStartLocation(2)
kNearEditorLocation(3) kObjectID(4) kObjectType(5) kNearLinkedReference(6)
kAtPackagelocation(7) kAlias_Reference(8) kAlias_Location(9) kNearSelf(12)
```

`SkyrimSE.exe` RTTI also carries `BGSLocAlias` as a class distinct from
`BGSBaseAlias`, corroborating that 8 and 9 resolve through different alias kinds.

**Debug lesson:** `sv` on a selected actor is the fastest way to split this class
of bug — it shows attached scripts, their variable values, and bound properties
in one shot. It cleared the entire condition/alias/script layer and localized the
fault to the package inputs.

## 9. QUST.DNAM.Priority must stay in the engine's 0-100 band (2026-07-20)
<a id="9-qustdnampriority-must-stay-engines"></a>

Third bug on the same symptom, and the systemic one. `FGC01Rats` was written with
**DNAM.Priority = 161**. Census of Skyrim.esm: **391 quests, max priority exactly
100, ZERO above it** — the CK field is 0-100. Our output had **265 of 391 (68%)
over 100**, up to 191.

Cause: `compute_quest_priorities` boosted every staged quest by a raw additive
offset so staged quests would outrank stage-less "conversation container" quests
in dialogue arbitration (§ dialogue notes). TES4 priority 60 + offset 101 = 161.
The boost solved the dialogue-ordering problem and silently created an AI one:
**DNAM.Priority is not only a dialogue tiebreak — it arbitrates a quest ALIAS
PACKAGE against the actor's standing schedule.** Out-of-band priority is why a
converted escort could pass its condition and start (the actor visibly stands up)
and still never travel.

Fix: keep the two-band design but **rescale** each band into the valid range
instead of adding an offset — zero-stage quests → `0..ZERO_STAGE_TOP` (49),
staged quests → `50..QUEST_PRIORITY_MAX` (100). Relative order within each group
is preserved (a linear map, not a rank remap), and the staged band still
universally outranks the container band.

Result: priorities now span 0-100 with **zero** out-of-band; staged 50-100 (n=265),
zero-stage 0-49 (n=125). `FGC01Rats` and `MG04Restore` both land at **83 — the
same priority vanilla gives MQ203**, its own escort-package quest.

Regression: `test_quest_priority_never_exceeds_engine_max` (asserts the range,
the written byte, and that the two-band ordering survives the clamp).

**Lesson:** when a derived value is written into a field the engine reads for
MORE than one subsystem, bound it to the range the engine documents for that
field, not to the storage type's range (U8 0-255). The old code clamped to 255.

## 10. What the engine actually does with a PACK (disassembly, 2026-07-20)
<a id="10-what-engine-actually-does"></a>

Settled by disassembling the **GOG** (unencrypted) `SkyrimSE.exe` 1.6.659 — the
Steam copy is Steam-DRM packed (`.text` entropy 8.00) and cannot be read
statically. Use `tools/disasm/skyrim_disasm.py --exe "D:/Other Games/Skyrim Anniversary
Edition/SkyrimSE.exe"`.

Key RVAs:

| RVA | What |
|---|---|
| `0x451990` | `TESPackage::LoadBuffer` (TESForm vtable slot 6) |
| `0x451a00` | its main subrecord dispatch loop |
| `0x4507d0` | package-type setter; types 18/19 both dispatch via `0x450c68` |
| `0x457cd0` | PKCU handler → builds the package-data object |
| `0x404710` | **the data-input reader** — driven by `PKCU.DataInputCount` |
| `0x4432e0` | single-ANAM fallback reader (only when `Template == 0`) |
| `0x4154d0` | `GetPackageData(slot)` |
| `0x404e10` | slot resolver: searches the **UNAM index-byte array** |
| `0x359c9f` | alias `ALPC` handler |

Subrecords `LoadBuffer` reads: `PKDT PSDT PLDT PTDT PTDA PKCU PKPT PLD2 PTD2
PKE2 PKW3 PKDD PKFD PT2A CTDA IDLA-F POBA POEA POCA EDID OBND VMAD`. `CNAM`/`QNAM`
are package-level u32s (`0x45217d`); `ANAM`/`UNAM`/`XNAM` are consumed by the
data-input reader, not this switch.

**Two contracts that matter for conversion:**

1. **`PKCU.DataInputCount` drives the read.** `0x404710` loops exactly that many
   times consuming `ANAM` entries — regardless of `PKCU.Template`. If the count
   disagrees with the number of `ANAM`s emitted, inputs are lost or the reader
   over-runs into following subrecords.
2. **Procedures address inputs by UNAM byte, not by position.** `0x404e10` walks
   a parallel index-byte array (the `UNAM` list) and returns the entry whose byte
   equals the requested slot. So the `UNAM` list must match the template root's
   exactly; a positional-but-wrong UNAM silently feeds a procedure the wrong
   value.

**A misread worth recording:** `0x457d59`'s `test eax,eax / jne` on
`PKCU.Template` looks like "skip the data inputs when a template is set". It is
not — the real reader (`0x404710`) already ran at `0x457d54`; the branch only
skips building the no-template fallback. Data confirms it: vanilla instances
carry `PLDT` values that differ from their root (Esbern type 0 ref `0x0010ff08`;
root type 3 value 0). **Never zero `PKCU.Template`.**

**Validator:** `tools/esm/pack_validate.py` encodes all of the above.

```bash
python tools/esm/pack_validate.py output/Oblivion.esm/Oblivion.esm \
       --ref "<SSE>/Data/Skyrim.esm" --summary
```

It checks PKDT type/size, PKCU size, count-vs-ANAM agreement, UNAM presence and
length, PLDT/PTDA type legality (rejecting the type-9 bug from §8), and — with
`--ref` — full agreement with the template root on input count, PKCU version,
UNAM order and ANAM type names. It flags the §8 bug on a synthetic pre-fix
record, so a clean run is meaningful. **Current state: all 7,209 converted PACKs
clean.**


## PACK conversion: the 2026-08-17 fix pass
<a id="pack-conversion"></a>

What changed after the audit, including two findings the audit got wrong.

## Status after the 2026-08-17 fix pass
<a id="status-after"></a>

Everything below was measured with `python tools/esm/pack_audit.py --detail`
(which now builds the import's own context via `tes5_import.pack_indexes`).
Oblivion routing before → after, Find/UseItemAt only:

```
Find      Sandbox 513 → 194   Travel 236 → 337   Acquire 0 → 72   Sit 0 → 16
          SitTarget 0 → 17    ForceGreet 79      Activate 26
UseItemAt Sandbox 662 → 656   Activate 87        Sit 0 → 6        SitTarget 2
```

### Fixed

* **Gap 1 (Object-ID / Object-Type targets).**
  `pack_converter._find_object_criteria` + `object_criteria_kind`:
  * actor base with **one** placement → the Object ID *is* that ref → Travel
    near it (alias-routed like any specific ref);
  * actor base with several placements (FGC06Goblin ×9, FGD08Goblin ×11,
    FGC01 lions/rats) → a **chain of Follow packages, one per placed target,
    nearest the hunter first**, each gated on the source's conditions +
    `GetInSameCell(target)`, `GetDisabled==0` and `GetDead==0` on the target,
    ahead of the source in the alias ALPC / PKID list; the source itself
    (a wander-only in-cell Sandbox) is the tail. FormIDs are derived from
    (source PACK, target ref). **Measured live 2026-08-18** (game bridge, FGC06
    at stage 30): with the Sandbox alone all three fighters were RUNNING their
    hunt package (`getiscurrentpackage`) yet stayed within ~300 units of spawn
    — the Sandbox wander is local; a PLDT type-4 "Object ID" location patched
    into the live package left the fighter standing (type 4/5 are dead in the
    engine); the mine's navmesh is one component (`tools/navmesh/reach.py`).
    Oblivion: 6 hunts → 46 seek links;
  * Why a chain and not one in-cell Sandbox (FGC06, measured live): a SPHERICAL
    Sandbox location is truncated to a cylinder (`fSandboxCylinderBottom` = -100
    in Skyrim.esm, top 150 by exe default), so a wanderer never descends 350 units
    to targets on another level. A type-1 "in cell" location has no centre and no
    cylinder (vanilla `MQ202SandboxInRatway`; all 448 vanilla in-cell PLDTs are
    INTERIORS, never hand it an exterior cell), but it still wanders only ~300
    units locally, hence the Follow chain with the in-cell Sandbox as tail. Every
    FormID written into a PLDT/PTDA, the cell included, goes through
    `remap_formid` (`PackContext.search_ground`): the raw cell id resolved to
    nothing and the fighters stood still. For UseWeapon, slot 1 is the
    weapon-type selector and "Target to Attack" is slot 4; the console has no
    `AddScriptPackage`, `resetai` restarts a package.
  * item base/type (WEAP/INGR/MISC/ALCH/BOOK/… incl. `SEBruscusDannusFind*`,
    `HeroLoot`, the goblins' totem staffs) → **Acquire** with the same
    criteria and `PTDT.Count` as num-to-acquire (vanilla
    `MQ101RalofGetDoorKey` type 1, `MS09Stage25JonAcquireNote` type 0);
  * furniture base/type → **Sit** with the criteria (vanilla
    `MG06Stage99MirabelleGetIntoFurniture` type 1, `DA14StartSamSit` type 2),
    also for UseItemAt "any furniture" (6);
  * a specific STAT/other ref (`SEBlackrootFindPrisonerNNTarget`, 101) →
    Travel near it; a specific FURN ref → SitTarget; a specific item ref →
    Acquire.
  * **The TES4 and TES5 object-TYPE enums differ** (Apparatus/Clothing/
    NPCs/Creatures/Soul Gems exist only in TES4, everything after Activators is
    shifted). `TES4_TO_TES5_OBJECT_TYPE` translates every PTDT type-2 target
    and PLDT type-5 location; before, the value was parsed as hex and
    load-order-shifted (TES4 "Furniture" 12 → written as 0x0100000C).
  * A PLDT type-4 (Object ID) location whose base has one placement is
    written as the type-0 reference (4,048 vanilla uses vs 0 for type 4).
* **Gap 2.** `_base_sig` now covers every placeable signature
  (`pack_indexes.PLACEABLE_BASE_SIGS`), so MS39's APPA mortar resolves;
  UseItemAt at a carriable item ref falls to the sandbox (Activate would pick
  it up), STAT stays Activate. `FURNITURE_SIGS = {FURN}`.
* **Gap 4, func 53.** `build_script_var_map` was blind to scripted
  WEAP/MISC/… bases (21 PACK + 13 INFO conditions, e.g. the goblin
  `CreatureGoblinLeaderFindHead*` totem gates). Beyond that, an unresolvable
  script variable is now emitted against `::TES4NoSuchVariable_var` — reads
  0, exactly TES4's value for a missing variable — instead of being dropped
  (fail-open). SE08's five Xedilian victims no longer force-greet/flee
  unconditionally. Func 171 `IsPlayerInJail` becomes the player's
  `GetDaysInJail` against 0
  ([conditions](tes5_import_conditions.md#is-player-in-jail)).
* **AddScriptPackage** (not in the original audit): packages forced on by
  script and gated on a quest are attached to the actor's alias as ALPCs
  (`pack_aliases.build_script_assigned_packages`; 15 Oblivion / 4 Nehrim,
  incl. `MQ12MartinPlaceWelkyndStone`, `MQ14MartinPlaceSigilStone`,
  `MQ15MartinOpenPortal`, `MQ00CalebroPackage04`). Since 2026-11-14 a forced
  package that no actor lists, gated or not, sits on the forced host behind
  its armed faction ([package hosts](#package-hosts)); the unconditioned ones
  (52 / 20) are attached that way too.

### The audit was wrong about

* **Gap 3** — `PackagePlan.build` and the base-signature indexes already take
  `master_export` (checked in HEAD before this pass).
* **Gap 5** — Escort's arrival radius IS the destination location's radius,
  which `build_location` preserves (CGEmperorToMarkerB writes PLDT type 8
  radius 70 in the built ESM). Slots 3/4/5 are follower spacing, which TES4
  does not author.

### Still open (measured)

* UseItemAt with an object-type/token criteria — 232 `aaaObeisanceToken` /
  `aaaPreachToken` / Hoe / Rake / PaintBrush MISC tokens, 79 "read any book",
  55 "any melee weapon" drills, 142 "None" — keep the sandbox at the location.
  Oblivion drives these through IDLE records conditioned on the used item;
  Skyrim's equivalent is a placed IdleMarker/furniture + UseIdleMarker/
  UseWeapon-with-a-dummy, i.e. synthesised references, not a template choice.
* Find at a container/door/activator *type* (SE12 gnarl chests ×6, obelisk,
  cathedral doors) and at "any NPC" (ImpEx couriers ×35): sandbox in the
  authored cell. `ActivateAfterFinding` exists as a root but has 0 instances.
* Unconditioned script-forced packages (above).


## PACK conversion: verified-correct behaviour
<a id="pack-conversion-2"></a>

Binary layouts and behaviours confirmed against vanilla. Do not re-litigate.

## Verified correct — do NOT "fix" these
<a id="section"></a>

Recorded so a later session does not re-litigate them.

| Area | Verification |
|---|---|
| PKDT flag re-derivation | Matches xEdit `wbPackageFlags` (`wbDefinitionsCommon.pas:7635`) bit for bit. Both collisions handled: TES4 bit 3 `Lock Doors At Package Start` vs TES5 `Maintain Speed At Goal`; TES4 bit 20 `Armor Unequipped` vs TES5 `Ignore Combat`. |
| PKDT dual format | `export_PACK` emits `PKDT.Format`, matching `wbPACKPKDTDecider` (4-byte subrecord = U16 flags + U8 type; 8-byte = U32 + U8). Measured: **561** old-format Oblivion packages, **zero** with any flag bit above 16 — so no flag is misread. Nehrim is 100% new-format. |
| PSDT layout | 12 bytes `<bbBbb3xi>`, Duration hours→minutes, `minute=-1`. Confirmed against all **5,961** vanilla PSDTs. The nonzero bytes at `[5:8]` in some vanilla records are uninitialised garbage (`ababab`, ASCII fragments), not a field. |
| PSDT DayOfWeek | `wbPackageScheduleDayOfWeekEnum` is a **shared** enum — identical 0..10 values incl. `Weekdays (MTWTF)`, `Weekends (SS)`, `Monday, Wednesday, Friday`. Oblivion's 306 day-scheduled packages copy through correctly. |
| PSDT Date | Non-issue: 7,134/7,209 Oblivion and 1,900/1,900 Nehrim packages write 0, and all 5,961 vanilla records write 0. |
| PTDA slot 3 = 0 | Re-confirmed: all **3,740** vanilla PTDA records write 0 across every target type. |
| Speed byte | Vanilla honours `PKDT` speed only when flag `0x2000` (Preferred Speed) is set — **4,386** vanilla records carry an inert `speed=2` with the flag clear. Writing walk-unflagged is inert, not a defect. |
| PKDT byte layout | `<IBBBBHH>` confirmed: `[4]`=Type (18 ×5,857 / 19 ×104), `[5]`=interrupt override, `[6]`=speed, `[10:12]`=interrupt flags. |
| Reused CTDA indices | `_FUNC_DROP` correctly catches the index collisions, incl. **365 = `GetPlayerInSEWorld` (TES4) → `IsChild` (TES5)**, 249 `GetPCFame` → `IsInDialogueWithPlayer`, 224, 227, 258, 259, 264. |
| Structural contract | `tools/esm/pack_validate.py output/Oblivion.esm/Oblivion.esm` → **clean, 7,209 records**. Every defect below is *semantic*, which is exactly why the structural validator passes. |

---

## Shop doors: Unlock Doors At Location becomes Unlock At Start
<a id="shop-doors-unlock-at-location"></a>

Oblivion opens a shop through the owner's daytime package flag `0x100` Unlock
Doors At Location; the door itself is authored locked (Edgar's Discount Spells:
inside door `0002C243`, lock 50, owned by `EdgarVautrine`). His
`aaaServicesEditorLoc8x12LockAtEnd` is a Travel to his editor location with flags
`0x311`. TES5 bit 8 is Request Block Idles, so the bit was dropped, and the Travel
template has no UnlockDoors procedure: the door stayed locked all day, and a
player who got in anyway was a trespasser, so the owner asked them to leave
instead of trading. Confirmed fixed in-game.

The TES4 bit now maps to TES5 `0x40` Unlock Doors At Package Start, which is how
vanilla writes shop hours (`MarkarthGeneralStoreVendor8x16xPackage` `0xC1`,
`LucanValeriusTraderServices7x13` `0x251`; 35 of 5,961 vanilla packages set
`0x40`). Oblivion.esm has 165 packages with `0x100`.

Still dropped: TES4 Lock Doors At Package End (`0x10`, 92 packages) and At
Location (`0x20`, 141). TES5 has no named flag for either (the vanilla bits
`0x10`/`0x20` appear on 33/2 packages but are unnamed in xEdit and the CK).
Relocking comes from the Sleep template's LockDoors procedure, so a shop whose
owner sleeps elsewhere stays unlocked overnight.

---

## An Ambush on an actor waits at its place
<a id="ambush-at-a-place"></a>

**Code:** `packages/ambush_near.py` (root `TES4AmbushNear`), `packages/custom_roots.py`
(shared with the escort root), `converter._pick_ambush`.

TES4 Ambush means: wait at the PLDT location; once the target is within its radius,
act on it (non-hostile: walk up to PTDT.Count). `MQ04CyrusGreetJauffre` waits at
MQ04CyrusWaitMarker (r 1800) and walks up to Jauffre (210); `MQ13NarinaCarvainToMartin`
waits at MarkerMQ11ChapelNarinaCarvain in the Chapel (r 500) for Martin (180).

**An Ambush on the player** is the ForceGreet template, and its place is the template's NPC Wait
and Trigger locations (input 1 "NPC hangs out here", input 2 "Player here causes forcegreet") with the
authored radius. We had set only the greet distance, so the trigger stayed at the template default (1000
around wherever the package started). Run si_14g: SE07AKithlanAmbush (Ambush the player at 00052F8E,
r 4000, SE07A 10..27) was current on Kithlan in Syl's palace, 2,497 from the player at Syl's bed, and his
"Don't be fooled, the Ritual isn't over." (stage 25) never came. Census (temp/si/persuade/ambush_census.py):
Oblivion 62 of 64 player ambushes have a place, Nehrim 13 of 13 (a radius-0 place keeps the default).

The radius is where the actor WAITS, not where the player must stand: Oblivion's ambush wait
(fnv_decomp `HighProcess::ProcessAmbushWait`, same lineage) waits at the location and turns on its target
once `FindPackageTarget` (a detection search) finds it. Using the radius as the trigger broke
MQ15MartinGreetPlayer (r 800 at MQ15MartinWaitMarker): back from Paradise the player stands 836 from the
marker and Martin never greeted (run mq_final8b). REVERTED: widening the trigger to the larger of the
authored radius and the template's 1000 (37 packages) broke Martin's MQ16 escort to the Temple District
(MQ16MartinEscortPCToTempleDistrict picked but not started until an `evp`): from one checkpoint, 3 passes in
7 runs with the widening against 17 in 18 on every plugin without it (bisect over that day's imports; the
only other change in the window touched no MQ16 record). How the widening reaches the escort is not found;
none of Martin's force greets is valid during it. The trigger is the place at its authored radius again.

We converted an Ambush on an actor to a plain Follow of the target, dropping the
place. Run 41a: the Countess stood still in BrumaCastleGreatHall on that Follow
while Martin was already in the Chapel (another cell) -- the follow only moves her
while he is near -- so "Let the battle begin." never came (36c passed only because
Martin was still walking out with her).

`TES4AmbushNear` is the escort root's pattern: Stacked { Follow (vanilla Follow's
procedure inputs) while `GetWithinDistance(target, radius)` ; Travel to the place,
flag 0 so it does not complete and the actor waits there }. An Ambush on an actor
with a location and a radius (PLDT.Radius, else PTDT.Count) uses it; one without a
location stays on Follow. Census (temp/ambush_census.py): Oblivion 2 packages
(the two above), Nehrim 16. (The 43rd import's root users: those two plus
E3SkeletonPACK, near its editor location, and SECaldanaMonriusBugPeople, near a
reference, r 10000.)

The radius is the PLACE's: Travel stops the actor at the edge of the location's
radius, so a gate measured from the actor misses a target standing inside the
place. Measured (run 56a, then on the same save, temp/ambush_ab): the Countess
stopped 498.55 from MarkerMQ11ChapelNarinaCarvain with Martin 165 from it but
516.7 from her, and stood there. So the gate runs on a 10th input `Place` (a
SingleRef, editor index 16: the location's reference or reference alias, else
Self, which keeps the actor-based check for an editor-location place) with
Run On = Package Data, the form vanilla UseWeaponCreature uses. Same save after
the fix: she walked up to Martin (181 away). Pictures:
temp/ambush_ab/shots/before.png, after.png.

---

## Sit in a seat in another cell
<a id="sit-in-a-seat-in-another-cell"></a>

**Code:** `packages/sit_at.py` (root `TES4SitAt`), `packages/custom_roots.py` (`branch`),
`converter._sit_in`. Headless runs 54c-55b, 2026-11-15, and Nehrim n45, 2026-12-19; NOT yet
confirmed in game by the user.

A TES4 Travel (or UseItemAt) whose exact destination is one furniture reference, or a
Find whose target is one, means "go and sit in it". A Find was SitTarget until 2026-12-19:
SitTarget never walks, so Nehrim's Porim (MQ01PorimAIPackageBootFahrt, his boat seat 476
away) stood with procedure -1 and the crossing never began (run n43; 27 Nehrim and 17
Oblivion Find packages name a placed seat). It converts to vanilla Sit (location = the seat, radius 500,
criteria = that reference). Vanilla Sit's tree is Sequence { Simultaneous { Find,
Sequence { Travel, Wander } }, Simultaneous { Sit, Wait } }: its Find never finds a seat
in another cell. Measured on `MQ05BaurusTakePoint` (the chair is in
ImperialSewersElvenGardens02): with his own cell 01 loaded and the player beside him,
Baurus stood in the lower hall, AI procedure 49, for 3600 ticks; in 02, 919 from the
chair, he walked to it and sat at once. Earlier passes only worked because the case sent
the player ahead, so the engine moved the unloaded Baurus through the door; that move
failed outright in another run (9000 ticks in 01).

`TES4SitAt` is Sequence { Travel to the seat, then vanilla Sit's tree node for node (checked
against Skyrim.esm's `Sit`) }, with one condition on its Find: `GetDistance(seat) < 500`.
The leading Travel goes to the seat, through doors; then Find runs as in vanilla. Its inputs
are vanilla Sit's seven plus a SingleRef `Seat` (editor index 14) holding the same seat as the
search criteria. Both Travels read the Sit Location, which the converter sets to the seat at
radius 0 (`SEAT_SEARCH_RADIUS`; vanilla does the same in TG08BMercerWaitsAtStatue and
dunHillgrundsTombSitPackage), so the root keeps vanilla's input layout and a plugin not yet
rebuilt (radius 500) still loads.

The Travel used to sit beside the Find (vanilla's own Travel, to the 500 search area). From
~460 units, inside the Find's reach, Porim then stood on MQ01PorimAIPackageBootFahrt for
anything from 3 game minutes to over 2 game hours (procedure -1 / 49) before he walked; sampled
every 0.3 game hours in 6 runs, he never moved until he suddenly walked and sat. Placed on the
boat deck ~110 away he sat at once. With the Travel first: 10 of 10 and 15 of 15 from the
checkpoint, seated before the case's first check (run n45). A checkpoint saved on the old root keeps the old
procedure state; refresh it.

🛑 A package-data parameter in a condition names an input by its EDITOR index (UNAM), and
it must be a SingleRef for a reference function: every vanilla package-data `GetDistance`
/ `GetWithinDistance` points at one (HoldPositionWithTravel's parameter 12 = its SingleRef;
WIGamesHideAndSeekPackage's 0 / 45-48 = SingleRefs). A first build pointed the condition at
Sit's input 1, a TargetSelector; loading a save in which Baurus ran the package faulted
(access violation at SkyrimSE+0x4a0a5f, 1.6.1170: the engine fetches the input, 0x444830,
and calls a reference method on it). Measured on patched plugin copies: the same root with
no condition loads that save; with the condition it faults, whatever the input count or
PKCU version. So a template change itself is safe for saves; the bad parameter was not.

## Escorts restart when the target returns
<a id="escort-restarts-when-the-target-returns"></a>

**Code:** `packages/escort_when_near.py`; created in
`base/owned_records.py::create_tes4_special_records`, adopted by dependent
plugins in `base/adopted_records.py`. Confirmed in-game (SE02).

Symptom: Jayred Ice-Veins (SE02 "Through the Fringe of Madness") led the player,
but once the player got far enough away he froze for good, even with the player
standing next to him. His "Follow me" line (`set LeadToGardens to 1` + `evp`) did
nothing; "Wait, let's do this later" then "Lead on" revived him.

Cause, from the 1.6.1170 exe and the live game:

- The escort package stayed current (`GetIsCurrentPackage` 1) while its
  procedure was dead (`GetCurrentAIProcedure` −1). `EvaluatePackage` re-picks
  the same package and does **not** restart it, so `evp` cannot revive it. The
  toggle works because the package genuinely changes (conditions go false,
  then true), which starts a fresh `BGSProcedureEscortExecState`.
- `BGSProcedureEscort`'s per-frame update (RVA `0x45E360`) keeps a waiting
  byte and path state that only a fresh start resets. The follower check
  (`0x6ED6D0`) waits once the follower is past the package's *Distance to Wait*
  (or `fAIEscortWaitDistanceInterior` 512 / exterior 2.0 × max(200, …) when the
  package has none) and resumes inside 2/3 of it (factor 0.444 = (2/3)² at
  `0x18A39C8`), with `fAIEscortHysteresisWidth` 50. Oblivion ships the same two
  wait defaults (2.0 and 512).
- `ResetAI` from the console also revives it; SKSE's `Actor.ResetAI()` is the same call (0x66ccf0 with 0, 1).

Vanilla's answer is `EscortPlayerWhenNear` (`00069665`): a Stacked tree whose
Escort branch is gated on `GetWithinDistance(input 11, input 15) == 1` (CTDA
flag 0x08, both parameters package inputs), falling through to Travel. When the
player leaves the radius the Escort procedure ends; when they return it starts
fresh. Its Travel walks the escorter to the goal alone, which Oblivion never
did (Jayred would reach the gardens and fire FindBones without the player).

`TES4EscortWhenNear` is that root byte for byte except:

| | EscortPlayerWhenNear | TES4EscortWhenNear |
|---|---|---|
| fallback | Travel (inputs 3, 13, 17), FNAM 1 | **Wait** (inputs 20 ActualSeconds = 0, 21 StopMovement = 1), **FNAM 0** — vanilla `StayAtCurrentLocation`'s stay-put Wait |
| inputs / XNAM | 10 / 20 | 12 / 22 |
| defaults | wait 300, radius 500, preferred path 1 | wait 512, radius **1500**, preferred path 0 (the converter's existing Escort values) |

FNAM bit 0 is "success completes the package": the Escort keeps it (arriving
ends the package) and the Wait must not. The 1500 radius is MQ102
Hadvar/Ralof's (open-terrain player escorts; vanilla spans 300–5000). Every
converted escort uses it — TES4 Escort, a Use Horse TES4 Follow with a
destination, and Morrowind `AIEscort` — and falls back to vanilla `Escort` only
when no root is installed (a master built before this change). Adding the root
moved no FormID (1,187,406 records before, the same plus one after). Test:
`tests/test_escort_when_near.py`.

**The Wait branch does not always hand back to Escort.** Measured on Baurus's
`MQ05BaurusGoToSewerGate` (runs 42a, 42b): after he takes a loading door ahead of
the player he stands on the package with no procedure running (`GetCurrentAIProcedure`
−1), and the player arriving beside him -- teleported, or through the same door
(1 of 3) -- leaves him there for 3,600 ticks. Within one cell the switch works (player
moved from 551 to beside him: he walked on within 5 s). Two states were measured:
one an `evp` ends (42a), and one only the Escort gate turning false then true ends
(43a, at the 03 -> 01 door: `evp` and `resetai` did nothing; the player stepping out
of range and back sent him through the door at once) -- the dead-Escort state above.
🛑 REMOVED (run 60, user 11-17: runtime hooks had been masking real bugs). Those
stalls were the HARNESS: `follow` / `approach` left the test player standing in
Baurus's path, and Skyrim's pathing waits for a player in the way (measured: player
40 in front -> he stands, 40 behind or beside -> he walks; fixed by the runner's
StepAside / StepBack, rows 60b / 60a-11th of the worklog). With the restart off,
meeting + sewer in one session passed 3 of 3. The hold condition came back to the
root on 2026-12-18, started by `OnCellAttach` instead
([an escort restarts when its cell attaches](#an-escort-restarts-when-its-cell-attaches)). The
text below records what had been built.

So the Escort branch also required `GetInFaction TES4EscortHold == 0` (a hidden
one-rank FACT, `owned_records.one_rank_faction`), and the runtime restarted a stalled
escort (MorrowindRuntime `game_calls_escort.cpp` `RestartStalledEscorts`, every 10
ticks): an actor running one of the plugin's player escorts -- `escortplayer` rows of
`attributes_formid.txt`, written by `attribute_tables.global_lines` from
`escort_when_near.player_escorts()`, beside an `escorthold` row -- that has moved
under 16 units over two checks with the player within 512 in the same place, out of
combat and out of dialogue, is put in the faction and re-evaluated (Wait), then taken
out and re-evaluated 5 s of real time later (a fresh Escort). A one-check hold
(10 ticks) changed nothing in 179 tries (run 44c), and a six-check hold (~2.2 s at test
pace) nothing in 20+ (run 54b), while the player out of range for 4-5 s restarted him at
once both times, so the hold matches that measured duration. A member
found while not being held (a save made mid-hold) is released. These freezes come in
one session -- straight out of the meeting conversation into the escort -- and almost
never from a loaded checkpoint, which starts every package fresh. Oblivion.esm lists 29 player escorts
(NPC escorts keep the engine's own wait). The runtime sidecars are staged after the
PACK phase so the list is complete (`pipeline_records._phases23_records`).
Confirmed: `mq05_baurus_meeting` + `mq05_sewer_plan` in one session 3 of 3 (44g),
restarts logged 7, 5 and 8 times (every full new-game run 42a / 43a / 44a had failed there).

### An escort of the player travels
<a id="a-player-escort-travels"></a>

**Code:** `packages/escort_when_near.py` (`lead_template`, `_lead_tree`), `converter._pick_escort`.

Nehrim MQ06 (12-21): Melvin leads the player to a sanctum 20,000 away. Past x -65,536 he stopped, turned to the
player and stayed, the player 60 to 300 beside him, in 5 of 5 walks. Read from the game's memory at the stall: the
package current, `BGSProcedureEscortExecState` running, its waiting byte (+0x36) set. That byte comes from the
follower check (1.6.1170 0x6ED6D0). The check searches a path to the goal for the escort and another for the escorted
actor. When the second search returns a partial path, the escort waits, whatever the distance; `Distance to Wait`
(`NEVER_WAIT`) is only read when both searches succeed. The player's search came back partial (it ended at
(-73028, 23944), short of the goal's cell) at his pathing radius of 22.66 and whole at 22.30 and below, with the cell
grid centered on -16; centered on -17 it was whole at 22.66 too. The shipped navmesh takes a body 80 wide on that
route, so no pin can fix it (one was tried and removed).

The player needs no leading by the AI, so the player's own path must not matter: Oblivion's escort walks while its
target is near. `TES4LeadWhenNear` is `TES4EscortWhenNear` with the near branch running Travel, with the inputs (3, 13,
17) and the flag vanilla's EscortPlayerWhenNear gives its own Travel. Only a TES4 escort whose target is the player uses
it. An escorted NPC follows only while Escort leads it, so those keep the Escort root, and so does Morrowind's AiEscort.

### A leader of the player crosses water
<a id="a-leader-crosses-water"></a>

**Code:** `packages/converter.py` (`_leader_swims`).

Nehrim MQ21 (2026-12-26): Callisto leads the player over the river at (-1480, -79390). On the bank he turned back and ran
in circles above the water for minutes. The engine's triangle search refuses every Water triangle to an actor whose
package lacks Allow Swimming, however shallow it is; only a start in the water is let through. His search from
(-337, -77535) ended after 194 triangles, exactly those a flood of our mesh reaches without a Water triangle. The next
one went round by land (19,403 triangles, cost 30,098), could not be smoothed, and left a path of a few steps. He got on
only when he happened to step into the water. With the flag set on his package in the running game the whole path came
at once, 3 of 3 from the same spots (3,328 triangles, cost 16,371).

Oblivion's leader walks the pathgrid, which crosses the ford, so an escort of the player gets Allow Swimming: 26 more in
Oblivion.esm and 58 more in Nehrim.esm (2 and 10 had it). Water still costs the search 4 times as much, and 5 times to
enter, so a bridge is preferred. Fallout's packages walk authored navmeshes and keep their own flag. Morrowind's follow
and escort packages have the flag already (`_SWIMMING_KINDS`).

Not changed: we flag a triangle Water by its center, Bethesda when all three corners are under the surface (Skyrim.esm
exteriors, by the top corner: 0.4% flagged above the water, 85.5% at 0 to 5 under it). With that rule this ford has a dry
route. It would turn 14,089 of Nehrim's 958,755 wet exterior triangles into land and 42,365 of Oblivion's 1,778,705, but
the flag is set in the navmesh generator (`navgrow/navm.cpp`), which is not to be changed.

### An escort restarts when its cell attaches
<a id="an-escort-restarts-when-its-cell-attaches"></a>

**Code:** `TES4_StagePackageAlias.psc` (`OnCellAttach`, `EscortRoot`, `LeadRoot`, `EscortHold`), `packages/hosts.py`
`_listeners`, `packages/escort_when_near.py` `_near_gate` (the hold gate).

Measured 2026-12-18 on Nehrim's MQ01Porim (Porim leads the player into SchattenrufMinePart07 on
`MQ01PorimAIPackageMineMerre`, a TES4 Escort of the player): Porim takes the mine door ahead of the
player into the unloaded interior. Once the player follows him in, he stands beside the landing on the
escort (`RunningPackage` = the PACK, `GetCurrentAIProcedure` -1), reproduced every time, by the case and by
hand. The CK wiki's Escort page notes the same: the procedure breaks across a load door. His own door use
is what breaks it: the player leaving and coming back (Porim unloaded and reloaded without using a door)
did not.

What did not restart him: the player 55 away beside him or 150 behind him (not in his path), `evp`, and a
Papyrus `EnableAI(False)` / `EnableAI(True)` in `OnCellAttach` (the event fired and the call ran: same
frame, after the Loading Menu closed, and with a one-frame wait between; all three left him standing).
Console `tai` only flips bit 1 of the actor's flags at +0xE8 (1.6.1170 `0x6764E0`), so whatever restarts him
is the AI update that sees the flag; the Papyrus pair never let one pass.

What did: the root's gate turning false and then true. The player beyond the 512 radius for 1 s and back
restarted him; for 11 ms (two consecutive console moves) it did not. The Stacked tree re-checks its branch
conditions every `fEvaluateProcedureTimer` (3.0 s in 1.6.1170), so a flip must span one re-check.

So the Escort branch is also gated on `GetInFaction TES4EscortHold == 0`, and the alias script that carries
an actor's converted packages, on `OnCellAttach`, puts an actor whose current package is built on
`TES4EscortWhenNear` in `TES4EscortHold` for `fEvaluateProcedureTimer` seconds (read from the game), then
takes it out and calls `EvaluatePackage`: the Wait branch runs once and the Escort starts fresh. The host
fills `EscortRoot` and `EscortHold` on its alias scripts. This is the faction the removed runtime restart
used (below); the hold is now started by the one event that precedes the dead state, not by a stall guess.

`TES4LeadWhenNear` needs the same (2026-12-22): its Travel dies at a load door just as Escort does. When the player
escorts moved to it the check still knew only the old root, and Porim stood dead inside Part07 again until the player
went beyond the radius for 1.5 s and came back. Both roots carry the hold gate now and the script knows both.

### A follower is reset when it loads
<a id="a-follower-is-reset-when-it-loads"></a>

**Code:** `TES4_StagePackageAlias.psc` (`OnLoad`, `OnCellAttach`, `FollowAfresh`), `packages/hosts.py` `_listeners` (`FollowRoot`).

Nehrim MQ20 (2026-12-25): the player is 28,000 units ahead of Kim, and she travels after them unloaded
([the travel of a follower](#a-follower-left-in-another-cell-travels)). Once her cell is loaded she stays on that dead Travel
(`GetCurrentAIProcedure` 17, a live Follow shows -1): she stood 989, 400 and 57 units from the player and did not take the
door after them. `evp` changes nothing; `resetai` puts her on Follow, and she goes through the door at once. So an actor on
`TES4AmbushNear` is reset (SKSE `ResetAI`, not in combat, not talking to the player) when it loads or its cell attaches.

Unloaded she also stopped for good 100 units before the door into the player's cell, and `resetai` took her through. So an
unloaded actor on that root is looked at every 5 s (`WatchFollower`) and reset if it has not moved since.

### A rider is not reset
<a id="a-rider-is-not-reset"></a>

**Code:** `TES4_StagePackageAlias.psc` `FollowAfresh`.

Nehrim MQ17 (2026-12-26): the game faulted at SkyrimSE+0x11af7f2 (1.6.1170) in 4 of 6 runs of the ride to Cahbaet.
Callisto follows Arantheal (Use Horse, on `TES4AmbushNear`). The reset at his loading took him off his horse; over 2048
from his leader he then began the root's Travel beside the horse. Skyrim has one Travel tick per process level. The one for
an actor that is loaded but not near (level 1, 0x481eb0) mounts first and then applies the path it has not made yet: a null
pointer. The near one (0x481460), the unloaded one (0x4824a0) and every other procedure that rides skip that step after
mounting. So a follower on a mount is never reset. Exempting only one whose cell is attached was not enough (4 passes, then
the fault again): `OnLoad` comes before the cell attaches, and the look at a standing unloaded follower resets it every 5 s.
The engine takes a rider off for a package change only when the evaluation is a reset (0x66ccf0, third argument).

Ruled out: a root of its own for riders (Follow while loaded, Travel only unloaded). The ride no longer faulted (3 of 3),
but in MQ19 Callisto stopped 960 and 1,360 units from Arantheal for good (stage 12 wants 900): a mounted actor whose path
was interrupted counts as still on it, and the near Follow (0x468f10) then returns before it looks at the distance.

### A Travel never mounts
<a id="a-travel-never-mounts"></a>

**Code:** `packages/riders.py`, `ambush_near.py` (`follow_riding_root`).

The fault above has a second way in (2026-12-26): in MQ18 Callisto, still mounted from the ride, began a Travel on foot. Level 1
Travel gets him off, and applies the same missing path. No package order avoids it, and a script comes too late: the
first tick runs before Papyrus hears of the package. So the packages of a horse owner (a placed actor with `XHRS`) that
travel use roots of their own: a first branch runs Skyrim's Wander, which mounts or gets off without a path, while the
actor is loaded and rides against what the package says; the Travel then starts with that settled. Mounting also asks
for the horse, within 2900 (Skyrim's limit is 3000), alive, not fighting and not ridden: else the actor walks, as before.

The Wander has an area of its own, 512 around the rider. It mounts only once it has a point to go to (0x48e279); given the
Travel's place, a marker of radius 0, it found none, and Arantheal stood 520 from his horse for good (MQ17 25, 2 of 2).

Riders: Nehrim 6 (with the kept copies 219 packages on foot, 42 riding, 7 follows), Oblivion 35, Knights 4. All their horses are persistent.
Open: the Travel inside the other roots (Eat, Sleep, Sandbox, a seat, a player escort) keeps the fault for a horse owner.

### A leader waits past a load door
<a id="a-leader-waits-past-a-load-door"></a>

**Code:** `TES4_StagePackageAlias.psc` (`OnUnload`, `OnCellDetach`, `WalkOn`).

Nehrim MQ13 (2026-12-23): Dratis leads the player out of Taranor's castle and takes the outer door first. The town is not
loaded until the player follows, and an unloaded actor's Travel tests no branch condition of the package tree: he walked
on alone, the whole 16,000 to the sewer in 45 game seconds, or stood on a balcony without a way down when the cells
loaded around him (stage 50 never came). `evp` out there puts him at the goal at once; so does the hold faction with it.
TES4's engine waits: `LowProcess::ProcessEscort` (fnv_decomp, 0x00909430) paths an unloaded escort only while its target
is within the wait distance, or while the escort is farther from the goal than the target.

So an actor on `TES4LeadWhenNear` who leaves the loaded area by himself is restrained where he comes out, until his cell
attaches or a stage gives him another package. `OnUnload` without `OnCellDetach` is that moment: when the player leaves
instead, `OnCellDetach` comes at the same instant, before or after it (traced), so the
script looks 0.1 s later. Holding him first and letting go at `OnCellDetach` is not the same: he then stood where he was. `OnDetachedFromCell` never arrived.

A cell still in memory sends no `OnUnload` (2026-12-24, traced). With the town visited earlier in the session, Dratis keeps
his 3D past the castle door while his cell is not attached, and runs on in a straight line whose height is
wrong by up to 480: 2,300 units in the seven seconds before the player came, once down onto a balcony with no way off
(MQ13 50 never came). So while a `TES4LeadWhenNear` package runs (`OnPackageStart`, which does reach an alias), the script
looks every 0.25 s whether his cell is attached. After: held 205 units past the door (one run traced).

An `OnCellAttach` inside that 0.1 s cancels the hold. MQ06 moves Melvin out of the sanctum and the player right after
(`MelvinRef.MoveTo`, `Player.MoveTo`): his cell attached before the look, and he was restrained in the loaded town for
good (stage 15 never came; one run of three, by load time). That caught one order only (2026-12-26, one run in about
60): attached between the look at his cell and the start of the wait, the event had passed before the hold and nothing
ended it. The script now looks at the cell once more right after holding him and lets go when it is attached; an attach
after that look finds the hold and ends it.

## A quest package that ran today steps aside
<a id="script-packages-go-first"></a>

<a id="package-hosts"></a>
### Packages live on host quests that never stop; a forced package is armed

**Code:** `tes5_import/packages/hosts.py`, `aliases.py` (`_own_quests`, `_arm_unlisted`),
`dialogue/quest.py` `package_host`, `TES4Polyfill.AddScriptPackage` / `RemoveScriptPackage`,
`TES4_ScriptPackageDone.psc`. Built 2026-11-14 from the failures listed below; NOT yet confirmed in
game by the user.

Oblivion keeps a package on its actor for good: its conditions are tested whether the quest they
name is running, stopped or never started (`GetStage` works on all three). A Skyrim alias package
exists only while its quest runs, so every package of a quest died at that quest's `stopquest`
(MQ14 stage 100 stops MQ14 while `MQ14MartinPlaceSigilStone`, `GetStageDone MQ14 60`, still has
work to do). And `AddScriptPackage` puts a package ABOVE the actor's list from the call until the
package completes, is removed, or another is added.

* **One host quest** (`TES4Packages`): start-game-enabled, never stopped, priority 99, no
  stages. The force-greet / force-flee pool (`TES4ForceGreets`, a script's `StartConversation`)
  sits at 100 above it: at 90 under a host of 100, Kiliban's always-valid wander from his own
  list (SE03A, run si_3f) outranked his StartConversation slot and he never greeted; TES4
  StartConversation interrupts whatever the actor is doing. `TES4ForceFlees` and
  `TES4CombatApproaches` share the pool builder and its priority. An actor with any quest-gated package gets ONE alias there carrying its WHOLE authored
  package list in authored order, ungated packages included, because Oblivion picks the first
  package in the list whose conditions hold. `PACK.QNAM` and the alias indices in PTDA / PLDT name
  the host; a source quest keeps only its objective aliases. Each package alias runs
  `TES4_StagePackageAlias` with `Source1..8` = the quests that gate its packages (more than eight:
  `Every`, the any-stage event). A plugin with masters keeps the old layout (hosts off).
* **Tried first and wrong: one host per source quest** (run 33g). Order between hosts is quest
  priority, not list order: Baurus's list has `MQ05BaurusAtLutherBroads` (35th) above
  `CGBaurusGuardEmperor` (38th, `GetStage Charactergen >= 88`, true for good), and once
  Charactergen's packages outlived its `stopquest` the tutorial package won and he never left the
  sewer exit.
* **A script-forced package on NO actor's list** goes first on the actor's alias. It gets a hidden
  faction `TES4Armed_<package>`, a first condition `GetInFaction == 1`, and the OnEnd fragment
  `TES4_ScriptPackageDone`, which takes the actor out of the faction and re-evaluates. The
  converted `AddScriptPackage` disarms the actor's other forced packages, adds the faction and
  re-evaluates; `RemoveScriptPackage` disarms. The package and faction are paired by index in two
  FormLists (`TES4ScriptPackageList`, `TES4ScriptPackageArmed`).
* A forced package that IS on some actor's list (32 of Oblivion's 107, 5 of Nehrim's 36) keeps its
  list position and its own conditions and is not armed: one PACK record cannot be gated for one
  actor and open for another. Its `AddScriptPackage` is a re-evaluation, as before.

<a id="script-packages-on-a-runtime-actor"></a>
### A forced package reaches an actor the script chose at runtime

**Code:** `packages/hosts.py` `write_forced_lists`, `TES4Polyfill.AddScriptPackage`. NOT yet confirmed
in game.

The armed faction above selects nothing on an actor no alias names, and a receiver that is a
reference variable filled at runtime cannot be resolved offline. SE05: the torture choice sets
`SEHerdirRef.TargetRef to GetSelf` (whoever the player is talking to) and `SE05QuestScript` then runs
`HerdirTarget.AddScriptPackage SE05TortureHoldPosition`. Ma'zaddha, tortured in his pew, was never
held: his worship ended and he walked home during the spell (run si_9j, measured: outdoors at
42491 16008 when the torture counter rose). Kithlan and Anya never had a schedule to leave on.

So the import writes `TES4ScriptPackagePool`: 2 empty aliases per armed package, at its index in
`TES4ScriptPackageList` x 2, each carrying that package (already gated on its faction). The
converted call passes the pool; after arming, the polyfill fills one of the package's slots with the
actor (`FillPoolSlot`, the force-greet pool's), so the package reaches it. A filled slot stays filled
after the package ends; with the faction gone it selects nothing.

### What led here (history)

**Code:** `tes5_import/packages/aliases.py` `_wire_script_assigned`. Found by headless runs 30c,
30f and 31a (2026-11-14); the mechanism below is NOT built.

Two measured failures and one reverted attempt:

* Appended after the list packages, a script package loses to a list package with the same gate
  (Martin, below).
* Moved to the FRONT (tried in the 10th import of 2026-11-14, reverted), it runs as soon as its own
  conditions hold, before any `AddScriptPackage`: `CGBaurusSearchAmbushBRoom` ran during the
  Ambush B fight, its `OnPackageDone` set CharacterGen 38 before 36, 36 then reset the conversation
  to line 30, and the scene stopped after "I know he did." for good (new-game run 31a).
* On its quest's alias it dies when that quest stops: MQ14 stage 60 adds
  `MQ14MartinPlaceSigilStone` and then sets 100, which stops MQ14, so Martin never walks back to
  Cloud Ruler Temple (run 30f).

Oblivion's script package is active from the `AddScriptPackage` call until it completes or is
removed, whatever its quest does. The converted call is a bare `EvaluatePackage()`. What is needed:
a per-package flag the converted `AddScriptPackage` sets (cleared by `RemoveScriptPackage` and by
completion), a first condition on it, front position, and a host that does not stop with the quest.

Oblivion's `AddScriptPackage` overrides the actor's whole package list. The converted package is an
ALPC on the actor's quest alias, and it was appended AFTER the list packages the same quest gates.
Martin's list holds `MQ15MartinWaitDuringPortalOpening` (`GetStage MQ15 == 15`), and stage 15 adds
`MQ15MartinOpenPortal` by script with the same gate: the list package won, the ritual package never
ran (its completion latch stayed 0), and the portal to Paradise never opened.

<a id="use-item-at-a-disabled-reference"></a>
### UseItemAt at a reference that starts disabled is a Travel

**Code:** `packages/converter.py` `_pick_use_item`, `_operate_target`; `aliases.initially_disabled`.
Headless run 36c, 2026-11-14; NOT yet confirmed in game by the user.

`MQ14MartinPlaceSigilStone` is UseItemAt on `MQRitualSigilRef`, the Great Sigil Stone activator in
Cloud Ruler Temple, placed Initially Disabled; `MartinScript`'s `OnPackageDone` for it enables the
stone. It was converted to the Activate template, and Skyrim's Activate procedure does not move
toward a disabled target: on the right package, Martin stood on the Bruma battlefield for 7,200
ticks. Enabling the stone by console sent him to the temple at once. An object that starts
disabled cannot be operated, so such a package is a Travel to the reference; arriving completes it.
Only UseItemAt: a Find at a disabled door (`MS14RytheGoesHome`, whose door a script enables) keeps
Activate. Rule measured over Oblivion.esm: 2 of 7,340 packages change.

<a id="a-find-at-a-keyless-lock-is-a-travel"></a>
### A Find at a keyless lock is a Travel

**Code:** `packages/converter.py` `_waits_at_a_lock`; `aliases.keyless_locks`. 2026-12-22.

Nehrim's `MQ09MelvinZurZelleSpieler` is a Find of the player's cell gate, locked at 100 with no key,
at a marker beside it; Melvin's script unlocks the gate once he is within 150. As an Activate he
never took a step: not from his cell, not with his own gate open, not from the corridor. With the
gate unlocked by console and his AI started afresh he walked to it at once. Skyrim's Activate does
not set out for a target the actor cannot unlock, so such a Find is a Travel to its location. A
lock WITH a key keeps Activate (12 Oblivion jailor and doorkeeper packages, 3 in Fallout 3). Census of
every exported plugin: 2 packages change, this one and Oblivion's
`JauffreWeynonPrioryUnlockChest`, which nothing in Oblivion.esm ever runs.

<a id="run-on-target-conditions"></a>
### A run-on-target condition runs on the package's target reference

**Code:** `packages/converter.py` `authored_condition_pairs`. Headless run 37e, 2026-11-14; NOT yet
confirmed in game by the user.

TES4's run-on-target bit on a package condition tests the package's target. Written as Skyrim's
Run On = Target it is on 141 Oblivion.esm packages, and Skyrim.esm has none among its 4,699 package
conditions (Subject 4,273, Reference 238, Linked Ref 15, Quest Alias 68, Package Data 105).
`MQ15EldamilFindPlayer` (Find the player; `GetInCell ParadiseGrotto03` on the target, stage 68) was
never picked with both the stage and the player's cell right; with the change it was picked in the
next run. A package aimed at one reference (PTDT type 0) writes those conditions as Run On =
Reference on it.

<a id="find-the-player-anywhere"></a>
### A Find at the player with no location seeks the player anywhere

**Code:** `packages/converter.py` `_pick_find`. NOT yet confirmed in game by the user.

The ForceGreet template's third input is its Trigger Location ("Player here causes forcegreet";
`pack_template_dump.py ForceGreet`), and until the player is inside it the actor hangs out at its
wait location. Our default was "within 1000 of where the package started". Picked at last (above),
Eldamil stepped back and forth between two points 8 units apart with the player 1,750 away in the
same cell. A TES4 Find at the player with no PLDT (61 of Oblivion.esm's 73: the Thieves Guild
couriers, `MQ10JauffreFindPlayerAtCloudRuler`, ...) has no such limit, so its trigger location is
the player, radius 1,000,000 (`force_greet_inputs`). It was first the package start with that
radius, which never holds for a player in another cell: in Nehrim MQ01Porim (stage 11) Porim, in
SchattenrufMinePart07, never left while the player waited outside (2026-12-18). The 12 with a
location keep the default.

A location "near reference: the player" limits nothing either, so it counts as none
(`_around_player`, 2026-12-22). Nehrim's `MQ11KalradorFindPlayer` (near the player, 200) kept the
default: Kalrador appeared 1,710 from the player and stood there two minutes, MQ11 40 never came. Such
packages: Nehrim 14 (MQ07 5, MQ11 4, MQ12 3, MQ15 2), Oblivion 3 (`huntPlayer`, `ChasePlayer`,
`XXXGoblinSkirmisherExplore1`; only the creature `sewerHomingRat` uses one), Fallout 3 1
(`MS08RailroadFindPlayer`), New Vegas, Knights and the DLCs 0.

<a id="start-conversation-seeks-the-player"></a>
### StartConversation seeks the player wherever they are

**Code:** `dialogue/force_greets.py` `_package`. NOT yet confirmed in game by the user (found by the Nehrim
main-quest run n10, 2026-12-18).

Oblivion's `StartConversation Player` sends the speaker to the player from any distance. Its pool
package (`TES4ForceGreet_<topic>_<n>`) kept the ForceGreet template's default trigger location, the
player within 1000 of where the package started, so a speaker farther away hung out at its wait
location (procedure -1) for good. Nehrim's exit cave: after the twelve trolls die,
`MQ00AusgangTriggerScript` disables the player's controls and calls `MQ00MerzulRef.StartConversation
Player`; when the troll fight has carried Merzul past the fire wall (1,900 from the player) he never
came, which is the occasional soft lock seen in hand play. Measured on the kept game: the player set
down 800 from him, he walked to 347 (the 350 force-greet distance) and the Dialogue Menu opened
within 4 s. The pool now takes the Find-anywhere trigger ([above](#find-the-player-anywhere)):
the player, radius 1,000,000.

<a id="how-near-the-speaker-comes"></a>**How near the speaker comes (2026-12-27).** **Code:** `TALK_DISTANCE`. The source's
`StartConversation` gives its dialogue package a target distance of 90, or 200 for a speaker who sits (Oblivion.exe
0x60f1f1, MobileObject::InitiateDialogue; FalloutNV.exe 0x00934fd0 the same). The pool packages had the template's 350.
In Nehrim MQ32 Tyr disables the player's controls at 400, talks, and then waits: under 50 the player may kill him, over
250 is mercy. He talked from 349.75, so mercy came by itself and nobody could choose. The pool now writes 200
for both. 90 cannot be had: a walking Skyrim speaker stops 118 to 140 from the player with it (10 of 13 runs, also with
the player as the walk's goal), so he counts as outside when the talk closes, takes the last steps and opens it a second
time. With 200 he stopped at 199.2 to 200.1 and greeted once (5 of 5). With 90, New Vegas's opening stalled as well: Doc
Mitchell sits 90.65 from the couch, and when the psych test's menu closed he greeted again ("Here. These are yours"),
which took the place of the `SayTo` at VCG01 95 that sets 98 (3 of 3 runs; with 200 it passes).

<a id="use-item-at-with-a-spell"></a>

### UseItemAt with a spell is UseMagic

**Code:** `tes5_import/packages/use_magic.py` `spell_item_inputs`, called from `_pick_use_item`.
NOT yet confirmed in game by the user (found by the headless main-quest run 30b, 2026-11-14).

A TES4 UseItemAt (type 8) whose Object-ID item is a spell means "go there and cast it `Count`
times". It was written as a Sandbox at the location, which never completes. `MQ15MartinOpenPortal`
(spell `MQ15OpenPortalSpell`, count 5, at `MQ15MartinSummonPortalMarker`) is what Martin runs to
open the portal to Paradise: `MartinScript`'s `OnPackageDone MQ15MartinOpenPortal` activates the
ritual drawing, so with a Sandbox the portal never opened and MQ15 stayed at 15.

Skyrim's `UseMagic` procedure does the same thing: walk to Location, cast the Spell selector's
spell, complete when the cast count is reached, and "if a specific spell is assigned by Object ID,
an actor will attempt to cast the spell even if it is not in his/her spell list" (CK wiki). The
spell goes in as an Object-ID target, the count into both cast-count inputs (0 reads as 1).
Oblivion.esm has 29 such packages of 751 UseItemAt (Mages Guild practice casting, Relmyna's
experiments, Mraaj-Dar's training); Nehrim.esm none. `SPEL` joins the package indexes' base
signatures so the item can be told from a carried object.

<a id="a-cast-package-casts-once-and-on-the-spot"></a>

### A CastMagic package casts at least once, and on the spot

**Code:** `tes5_import/packages/use_magic.py` `cast_inputs`, called from `_pick_cast`.

TES4's CastMagic (type 11) with `PTDT.Count` 0 and no PLDT casts its spell where the actor stands. It was written with
both cast counts 0 and the default location (near the editor location, radius 0). Nehrim's Arantheal
(`MQ15AranthealCastMagic`, stage 65) therefore left the player beside dead Arazdor, walked 1,700 units back to his cell
and never cast, so the teleport out of the prison never came (2026-12-24). Now the counts are at least 1 and a package
without a location gets "near self" with radius 500, as all but two of Skyrim.esm's 20 such packages have it (those two
are wider). With radius 0 he took the package and stood in it without casting. Nehrim has 10 such packages, Oblivion 5.

<a id="an-evp-leaves-a-cast-alone"></a>

### An evp leaves a cast alone

**Code:** `converter.py` `_let_go`. 2026-12-24.

Nehrim's `ArazdorSCN` runs `NarathzulAranthealGefRef.evp` in every frame of MQ15 stage 65, while Arantheal's
`MQ15AranthealCastMagic` (0x200, Continue If PC Near) is to cast the teleport. Oblivion lets the cast finish. Our `evp`
on a held package is `ResetAI` ([why](#an-evp-ends-a-continue-if-pc-near-hold)), ten times a second: the draw, the spell
and its charge began again and again (measured: charge 0.50 to 0.36 s, then the interrupt; a breakpoint on
`Actor::EvaluatePackage` 0x66ccf0 named Papyrus `ResetAI`). A CastMagic package is therefore written without the hold,
so `evp` is Skyrim's plain re-check, which keeps the package it picks again. The cast ends the package, so the hold gave
it nothing. Five packages in Nehrim, three in Oblivion (Dark10). Ruled out by live tests: the cast and cooldown times
(vanilla ships ours), and where he stood.

<a id="once-per-day-completion-latch"></a>

**Code:** `packages/done_latch.py`, `static_scripts/TES4_PackageDone.psc`. NOT yet confirmed in game by the
user (found by the headless main-quest run 24g-24j, 2026-11-13).

Oblivion's Once Per Day retires a package once it has COMPLETED, until the next day. Quest designers sequence
with it: Baurus's `MQ05BaurusGoToSewerGate` (escort to within 300 of the wheel) and `MQ05BaurusOpenSewerDoor`
(use the wheel) carry the SAME conditions (`GetStage MQ05 == 75`, wheel `opened == 0`) and sit in that order in
his list; the first completing is what lets the second run. `convert_flags` strips Skyrim's own Once Per Day
from quest-gated packages (the Renault regression: Skyrim's flag dropped a package it had only just started),
so the converted escort completed, was picked again at once, and Baurus stood 415 from the wheel for good
(measured live: on GoToSewerGate, not moving, player beside him and then at the wheel).

Fix: such a package (TES4 Once Per Day, quest-gated, not a force greet, which keeps Skyrim's flag) gets its own
short GLOB `TES4PackDone_<fid>`, a first condition `GetGlobalValue(GameDaysPassed) >= <that global>` (0 at
start, so it passes), and an OnEnd fragment that sets the global to the next whole day and re-evaluates the
actor. OnEnd fires on completion only, never on an interruption, which is Oblivion's rule.

The re-evaluation waits until the ended package is no longer current (`TES4Polyfill.ReevaluateAfterEnd`, at
most 2 s; `TES4_ScriptPackageDone` uses it too). Run 54c: the escort completed (latch set) and Baurus stood 375
from the wheel on `MQ05BaurusOpenSewerDoor` with AI procedure -1 for 3600 ticks -- the next package chosen,
never started. One console `evp` with it current started it at once (27c measured the same). A re-check made
inside the end is the one that leaves it unstarted. Headless only, not confirmed in game.


## StartConversation replaces the running package
<a id="start-conversation-replaces-the-running-package"></a>

**Code:** `TES4Polyfill.ReplacePackage` (`ForceGreet`, `CastTouch`) / `FillPoolSlot` (script_convert/static_scripts/TES4Polyfill.psc).

TES4's `StartConversation` routes the actor straight to the target with a one-time dialogue package
(fnv_decomp `Cmd_StartConversation_Execute` 0x005c8740: `actor->Route(...)`), whatever package runs.
TES4's Must Complete only keeps a package past its scheduled END (`LowProcess::CheckForNewPackage`
reads it with the schedule's duration); Skyrim's keeps it "regardless of conditions changing". So a
converted Must Complete package can hold an actor against the pool force greet: Nehrim's Merzul stayed
on MQ03MerzulPackageTravel01 (Must Complete, GetStage MQ03 == 5) at MQ03 15, holding pool Slot1, and
`evp` / `moveto` himself changed nothing; the console's `resetai` opened his greeting at once (run n51).

`ForceGreet` reads the actor's package before filling a NEW slot, and when the actor is still on it a
moment after `EvaluatePackage`, calls SKSE `Actor.ResetAI()` (not in combat, not while the player is
in dialogue, never for an actor that already held a slot, whose greeting may be running).

**Continue If PC Near (PKDT 0x200) holds an actor the same way.** Both engines' own re-checks keep a package with this
flag, finished or not, while the player shares the actor's cell (outdoors the same grid cell); a scripted `evp` ends it
only in TES4 ([below](#an-evp-ends-a-continue-if-pc-near-hold)). What else escapes it is decided by the NEW
package's type: TES4's one-time script packages do; in Skyrim (1.6.1170, 0x6DA569 calling 0x494FB0) only the
engine-made types 20-25, 27-29 and 31-38, and every converted package is type 18. Nehrim's Merzul (2026-12-22) stayed on
MQ08PMerzulHalle while holding the slot that sends him to the Sanctum's sealed door; toggling his AI changed nothing,
`resetai` sent him there and the scene played on. So `CastTouch` takes its slot through `ReplacePackage` as well.

A finished escort is held as well, and that is the source game's behavior (2026-12-25, Nehrim MQ21): Callisto stands at
MQ22CalistoTravelVErsteck06Marker in Ostian on his finished escort (0x2200) while the player shares his map cell, though
stage 89 already allows the next leg and its `evp` is commented out in the source. Oblivion.exe itself compares the two
parent cells (0x6495CB to 0x649607), as Skyrim does (0x6DA576 to 0x6DA5BD). Measured: with the player placed in the next
cell he took leg 07 at once, then waited for them as an escort does. Do not "fix" it.

The actor's own `IsInDialogueWithPlayer` is tested too. `PlayerIsInDialogue` asks the speaker of the last line, and
until the new conversation's first line begins that is someone else. SE03A's Kiliban after chamber three
(2026-12-21): his greeting opened within the 0.1 s, `GetCurrentPackage` still gave the package before it, the guard
answered False while his own answer was True, and the reset closed the menu 14 ticks later with no line said (3 of 3).

**A reset is checked and given again (2026-12-27).** One `ResetAI` can leave the old package running. Nehrim MQ09:
Melvin arrives at the cellar door, his package's end sets stage 165 and calls `StartConversation`; he took Slot1 and, in
4 runs of 17, stood on MQ09MelvinZurKellertuer (0x2206) for good. A trace of a failed run shows the reset called with
the slot held and the old package still there after it; the console's `resetai` later opened the greeting at once. Why
the engine lets the first one pass is not known. `ReplacePackage` now looks every 0.1 s, up to ten times, until the
running package's owning quest is the pool, and resets again while it is not. It stops when the actor's slot is empty (a
touch cast on a near target can be over by then), in combat and in dialogue.

## An evp ends a Must Complete or Continue If PC Near hold
<a id="an-evp-ends-a-continue-if-pc-near-hold"></a>

**Code:** `script_convert/held_package.py`, `packages/held_list.py`, `TES4Polyfill.PickAgain`. 2026-12-22.

Oblivion.exe's `EvaluatePackage` command (0x50AF90) calls `Actor::EvaluatePackage` (0x601B80), which sets the process's
current package to none (`[process+8] = 0`, at 0x601D41, unless the engine's own flag 0x4000 is on it) and only then
runs `CheckForNewPackage` (0x649340). With no previous package there is nothing for Continue If PC Near or Must Complete
to hold, so a script's `evp` always picks afresh. Skyrim's `EvaluatePackage` keeps both holds; its `ResetAI` is the
function that clears first. Nehrim MQ09: Melvin opened the player's cell on MQ09MelvinZurZelleSpieler (0x200,
GetStage 40); stage 55 and its `evp` came, and he never left for the stairs (stage 60).

**Must Complete (PKDT 0x4) holds the same way (2026-12-25).** Both engines keep such a package until it is done, whatever
its conditions say (fnv_decomp `LowProcess::CheckForNewPackage` 0x0090a1a0: with the flag and no duration it asks for a
new package only once the movement is complete), and in TES4 a script's `evp` ends that too. Nehrim MQ16: the player
takes the lift before Arantheal reaches the mark of MQ16AraStation03 (0x2004, GetStage 37); the script moves him to the
next hall and calls `evp` at stages 38 and 41. Ours stayed on the walk back to the old hall, MovementBlocked, and never
crossed his bridge (stage 42); `resetai` sent him over it at once.

So the converter writes `TES4Polyfill.PickAgain(actor, TES4HeldPackages)` for an `evp` on an actor that lists a
Must Complete or Continue If PC Near package (`held_package.HOLDS`). It resets the actor when the package it runs is on the list, which holds every package
written with either flag, its Keep and OwnList copies included; otherwise, and in combat or in dialogue with the player, it
is a plain `EvaluatePackage`. The flag itself stays: between evps it is what keeps a shopkeeper serving.

**In FO3 and FNV an evp ends Must Complete, not Continue If PC Near (2026-12-27).** The command only marks the actor
(`bEVPBuffered`); its next update runs `Actor::EvaluatePackage(1, 0)` (fnv_decomp 0x008a6ce0), which calls process slot
0x118, `SetAnimationComplete(true)`, and then `CheckForNewPackage(actor, true)`. That flag (0x02) is the very one
`IsMovementComplete` reads, so the Must Complete test passes and a new package is picked. Two limits are in the same
function: a Must Complete package with a duration still runs out its hours, and a package that is also Continue If PC
Near is kept while `g_thePlayer->GetParentCell()` is the actor's; the mark stays, so the actor goes once the two part. (An earlier
note here said Fallout's evp ends neither; it had missed slot 0x118.) So `TES4HeldPackages` holds a Fallout plugin's Must
Complete packages without a duration, `TES4NearHeldPackages` those of them with 0x200, and `PickAgainUnlessNear` leaves the second
kind alone in the player's cell and picks again through the actor's `TES4_StagePackageAlias` when the cells differ. FNV
VCG02: the geckos die at stage 50 one map cell south of Sunny, who has finished VCG02SunnySneakCloserToWell (0x204); the
stage's evp must put her on VCG02SunnySmilesDialogueSneakEnd. In Skyrim she stayed on the finished walk for good.

Fallout's `ResetAI` is the same function with its reset argument set (fnv_decomp `Cmd_ResetAI_Execute` 0x005c9530 calls
`Actor_EvaluatePackage(0, 1)`; SKSE's `Actor.ResetAI` calls Skyrim's with the same `(0, 1)`): the package goes, whatever
holds it. It was written as a plain `EvaluatePackage`, though VCG02GeckoDeathSCRIPT resets Sunny because "she tends to get
stuck in the sneak to the well package otherwise". `TES4Polyfill.ResetAI` calls it. One asked for during the actor's
talk with the player comes after the talk, since Skyrim's conversations do not pause the world, and one asked for in a
fight comes after the fight: Sunny is fighting the geckos when the second one dies, and a reset made then did not hold.
A reset given at once can be lost too (2026-12-28, 1 full run in about 25): stage 50 set, neither fighting nor talking,
and she stayed crouched on VCG02SunnySneakCloserToWell for good; her alias held `picking` for the earlier evp and no
`resets`, so the reset had gone straight to the engine. The one held back for the fight failed the other way: given blindly
at its end, it closed her greeting two ticks after it opened (`IsInDialogueWithPlayer` still said no). So
`TES4Polyfill.ResetAI` always names the package it is to end to the actor's `TES4_StagePackageAlias`, which looks two
seconds after any fight or talk and resets, three times at most, only while the actor still runs that package. Looking after
0.2 s cut the greeting too (2 runs in 4): each call takes a frame, so she had moved on between the look and the reset. A Fallout `PickAgain` asks with
a plain `EvaluatePackage` first and resets only an actor still on the held package 0.2 s later: at stage 30 Sunny's walk
to the well has just ended, she is already starting her force greet, and a reset made on the package read a moment earlier
cut the talk off (stage 35 without the line). The evp rule also missed
every `evp` with a `;` after it (FNV 174, FO3 23, Oblivion 15, Nehrim 1).

### A pick in a fight is made after it
<a id="a-pick-in-a-fight-is-made-after-it"></a>

**Code:** `TES4Polyfill.PickAgain`, `TES4_StagePackageAlias.psc` (`OnTES4PickAfterFight`). 2026-12-26.

`PickAgain` does not reset a fighting actor, and the plain `EvaluatePackage` it makes instead leaves the hold on. Nehrim
MQ13: Trimack leads the player to the second trebuchet (`MQ13TrimackZumTribok02`, 0x200, GetStage 121) and reaches the mark
in the same second a skeleton attacks him. The end block set 122 and asked for the next leg; he stayed on the finished one
for good (`evp`: nothing; `resetai` in the kept game: on the next leg at once). So a pick made in a fight also sends the
actor's own `TES4_StagePackageAlias` an event, and that picks again when the fight is over. The caller does not wait.
The alias listens from its actor's next package start on, so a save from an older build gets this too.

## A script variable ends the package it picks
<a id="a-script-variable-ends-the-package-it-picks"></a>

**Code:** `converter._variable_ends_it`. 2026-12-22.

Nehrim's Melvin waits beside the clerk Wolff on MQ09MelvinBeiWolff (0x200, own `state == 18`). Wolff's script sets
stage 105 and `evp`s Melvin in one block; Melvin's own script then sets `state` to 19, with no evp after it, and his
next package, MQ09MelvinFolgtReman, needs `state != 18`. So the evp comes before the variable turns, picks
MQ09MelvinBeiWolff again, and in Skyrim the hold kept him beside Wolff for good (stage 120 never came).
A TES4 package picked by a script variable (GetScriptVariable, 53) is therefore written without Continue If PC Near.
**What releases him in Oblivion.exe was not found**: read statically, its re-check (0x649340) would hold him too, and
neither `SayTo` (0x511AB0) nor the line's result script clears his package. The rule rests on the authored packages,
which cannot follow one another otherwise. Census: Nehrim 4 packages (Melvin's two, Marius' two patrols), Oblivion 21
(10 are XXXKvatchArcherExplore leftovers), Knights 1; Morrowind_ob 0. FO3/FNV keep the flag.

## A force greet never holds its actor
<a id="a-force-greet-never-holds-its-actor"></a>

**Code:** `converter._forcegreet_flags`

TES4 walks a Find or Ambush actor up to the player with the authored package, but the conversation itself runs on a
package the engine makes for it, flagged 0x800 (one time). `LowProcess::CheckForNewPackage` forgets a previous package
with that flag before it tests Continue If PC Near (0x200), so the `evp` in the greeting's result script picks the next
package freely. Skyrim's ForceGreet is one package from the approach to the last line, and with 0x200 it holds the actor
afterwards for as long as the player is in the cell. Nehrim MQ09 (2026-12-22): Melvin greeted the player through the
bars, stage 20 came, and he stayed on MQ09MelvinAnsprechenSpieler and greeted again with his farewell from the cave-in,
instead of opening his cell (stage 30). So a converted TES4 force greet drops 0x200. It touches 11 packages of 48 in
Nehrim (MQ09 to MQ12, MQ15, Rufus) and none of Oblivion's 152, Knights' 11 or Morrowind_ob's 1; FO3/FNV author a Dialogue
package type and keep theirs (10 in FNV).

## A goodbye greeting is given once
<a id="a-goodbye-greeting-is-given-once"></a>

**Code:** `greet_after_check.goodbye_greetings`, `converter.force_greet_inputs`

The second greet branch of vanilla's ForceGreet root ([below](#a-scripted-greeting-is-given-once)) reaches authored Find
and Ambush packages too. Nehrim MQ09 (2026-12-22): Melvin's only line at stage 10 ends the conversation and sets 20; the
other branch then greeted with the next line it found, his farewell from the cave-in, and left a menu holding only
"Persuasion" open, with his script waiting on it. A package whose stage has only Goodbye lines in GREETING therefore greets
once, on a root of its own ([below](#a-goodbye-greeting-waits-for-its-result)): 21 packages in Nehrim, 7 in Oblivion, none in Knights or Morrowind_ob.

Until 2026-12-23 the rule named type 7 (Accompany) for Ambush (9), so 8 of Nehrim's and 5 of Oblivion's
(`BolorSavelTalktoPlayer`, `MQ10BurdFindPlayer`, `MQ15KathutetWaitForPlayer`, `MQ16MartinWaitInTemple`,
`MQ16OcatoGreetPlayerInElderCouncil`) kept vanilla's root. Narel's goodbye greeting in Reman's house (MQ05) then left the
topic menu open now and then: his script never ran, and he never fled.

## A goodbye greeting waits for its result
<a id="a-goodbye-greeting-waits-for-its-result"></a>

**Code:** `packages/greet_once.py` (`TES4ForceGreetThenWait`), `converter._greet_template`

Greeting once per run of the package was not enough. Nehrim MQ05 (2026-12-23), Narel in Reman's house: his one line at
stage 15 ends the talk and its result sets 20. A breakpoint on the greet step (1.6.1170 0x46b7b0) hit twice for the same
step, a second apart: the engine starts a finished package over at once if its conditions still hold, and they do until
Papyrus has run the line's result (and the package's own rest latch) a few frames later. The second greeting finds no line
and opens a bare topic menu; his script does not run behind it, so he never fled. Fresh games, player arriving beside him:
about 7 of 9 stuck; with Must Complete (0x4) cleared, 1 of 6, so the flag is not the cause.

The goodbye greetings (above) therefore use a root of their own whose sequence ends in a 1-second Wait; the flag "success
completes package" moves from the greet step to the Wait. The scripted greetings keep `TES4ForceGreetOnce`.

## A greeting waits for its script's own check
<a id="a-greeting-waits-for-its-scripts-own-check"></a>

**Code:** `tes5_import/packages/greet_after_check.py`, `converter._source_conditions`

TES4 re-picks packages every 20 seconds or on `evp`; Skyrim does it as soon as a condition turns true. Nehrim's
`MQ09MelvinScript` relies on the first: at stage 10, once the player is within 250, it calls `evp` (which starts the
greeting) and sets `state` to 2. Converted, Melvin greeted at 320 to 350 units with the player standing still
(2026-12-22), stage 20 came while `state` was 1, and nothing could set stage 30. A greeting whose actor's script does
this at the greeting's own stage also tests the variable that block sets. Census: 1 package in Nehrim, 0 in Oblivion,
Knights and Morrowind_ob. The ForceGreet distance itself stays as it is
([tried and removed](#forcegreet-walks-up-to-300)).

## A scripted greeting is given once
<a id="a-scripted-greeting-is-given-once"></a>

**Code:** `tes5_import/packages/greet_once.py` (`TES4ForceGreetOnce`), used by `dialogue/force_greets.py`.

Vanilla's ForceGreet root (0003C1C4) stacks two greet branches: the first needs `GetDetected(player)`, the second runs
when "Player must be detected?" is off (the default). An actor that has not noticed the player greets through the
second; if it notices the player before that line is over, the first starts and greets again once its voice is free. A
normal greeting has its conversation open by then. A line with the Goodbye flag opens none (the engine only says it),
so the second greeting picks another line and opens its menu. TES4's `StartConversation` tests no detection.

Nehrim MQ06: Melvin's "Exzellent!" (Goodbye, sets 31) after the golem fight, then "Ja? Was gibt es?" with the topics
Persuasion, Der Orden and Das Sanktum, and he stood there instead of going into the sanctum: about 1 reload in 7 when
the last golem died beside him. Breakpoints (1.6.1170): two creations of the ForceGreet step (0x46b7b0) for one request
in every menu run, in different nodes of the package's tree; one in the clean runs.

Ruled out, each by a run: the slot emptied late or never (`TES4_ForceGreetDone` patched), `ResetAI` from
`TES4Polyfill.ForceGreet` (never called), an `evp` or SetAlert during the line, and Must Complete on the keep copies.

## A greeting under way outlasts the distance
<a id="a-greeting-under-way-outlasts-the-distance"></a>

**Code:** `packages/greet_once.py` `_tree`

Vanilla's ForceGreet step also requires the player within the greeting distance. Skyrim re-evaluates a package now and
then, or on `evp`, and a sequence then tests the running step again (1.6.1170 0x483e40): a step whose conditions fail
is dropped, and the sequence starts over from the approach. A normal greeting has its menu open, so its player cannot
leave; a Goodbye line opens none. A player who walks off while it is spoken is followed and greeted again as the line
ends, with no line left: a bare topic menu, and Melvin never enters the sanctum (Nehrim MQ06, 2026-12-24).

| Melvin's "Exzellent!" is being said | Bare menu |
|---|---:|
| player moved 700 away, `evp` | 2/2 |
| player stays, `evp` | 0/1 |
| player moved 700 away, no `evp` | 0/1 |

TES4's `StartConversation` tests no distance once the line runs. These roots' greeting step therefore leaves that one
condition out; the approach before it still brings the speaker into range. Vanilla's root keeps it.

Ruled out: the slot emptied late (`TES4_ForceGreetDone` delayed by 2 seconds, no menu), a blow at the dead golem
during the line, and creatures fighting the speaker.

## A force greet opens the GREETING pool when another quest outranks its own
<a id="a-force-greet-opens-the-greeting-pool"></a>

**Code:** `packages/greet_topic.py` `GreetTopics.outranked`, `packages/aliases.py` `PackagePlan.greet_pooled`,
`packages/converter.py` `patch_forcegreet_topics`.

A TES4 or Fallout force greet that names GREETING speaks from every quest's GREETING lines, the highest-priority
quest's passing line first. Skyrim's ForceGreet takes one topic, so the import gives it the quest its conditions
name (or the quest its speakers' lines point to). That quest's own topic only holds that quest's lines. FO3
MQ03: Harkness's gangplank greet `HarknessGreetPlayer` is gated on `DialogueRivetCity.SafeEntry == 0`, so it opened
DialogueRivetCity's greeting (priority 25), "Is there a problem?". It should have opened MQ03's (priority 60) "Hold it
right there." with "I'm looking for a Doctor Li." (headless fo3 r27). When a quest owning the speaker's GREETING
lines outranks the chosen quest, the force greet opens the Hello subtype instead, which pools every quest's
GREETING lines as the engine did ([Haskill's fix](../audits/oblivion_quest_runs.md)). A Fallout lead topic still
wins ([fallout follow-ups](tes5_import_dialogue.md#fallout-follow-ups)).

## A force greet rests after its greeting
<a id="a-force-greet-rests-after-its-greeting"></a>

**Code:** `packages/done_latch.py::rests_after_greeting`, `static_scripts/TES4_ForceGreetRest.psc`. Confirmed
headless (SI si_13a-13c: the global is set at every goodbye; se06_torch PASS), not yet by the user in game.

Oblivion keeps an NPC from greeting again for `fAIGreetingTimer` seconds (20.0) after a conversation ends
(Oblivion.exe: the setting at 0xB36AE8, handed to the speaker's process at 0x59DEA6 when a conversation ends,
stored in an actor timer at 0x62AD00 / 0x62AF79). Skyrim re-picks a completed force greet in the next frame. So
an authored force greet whose conditions stay true after its line, with no Once Per Day, loops: Arctus's
`SE06ArctusGreetPlayer` (an Ambush on the player, valid at SE06 190..199 until his Dementia line sets 195) greeted
the player ~20 ticks after every goodbye on the Mania path, and the player never reached the torch (SI ledger
si_12g-12n).

Fix: such a force greet (no Once Per Day, not armed by a script) gets a float GLOB `TES4GreetRest_<fid>`,
the first condition `GetGlobalValue(GameDaysPassed) >= <it>`, and `TES4_ForceGreetRest`: OnEnd sets the global
to now + `fAIGreetingTimer` (Skyrim's own setting, also 20) in game days and re-evaluates; OnBegin keeps the exit
hold of `TES4_ForceGreetHold`. The rest is per package, not per speaker: a different force greet of the same NPC
(Baurus's 86 then 87, the Emperor's 42 then 44) is not delayed.

**The rest counts from the end of the talk (2026-12-27).** A force greet's OnEnd comes as its conversation OPENS (traced on
New Vegas's Doc Mitchell: package end 1.9 s after its begin, already in dialogue), so a talk longer than 20 s had used up
its rest when it closed. Doc's farewell (`VCG01DocMitchellFarewellDialogueStart`, GetStage VCG01 >= 115, 77 s) began again
2 ticks after the menu closed and handed out its items twice, unless the timer that sets stage 200 won the race. OnEnd now
renews the rest every second while the speaker is in dialogue with the player. `vcg01_farewell`: 3 of 3.

## Follow with a destination is FollowTo
<a id="follow-with-a-destination-is-followto"></a>

**Code:** `packages/converter.py::_pick_follow`, `packages/templates.py::FOLLOW_TO`.
Confirmed in-game (CharacterGen).

Symptom: in the CharacterGen prison cell, Uriel reached his marker, then turned
and ran back toward the door for a few seconds before force-greeting the
player.

Cause: TES4 Follow with a `PLDT` destination means "trail the target, stop at
the destination" (OpenMW `aifollow.cpp` ends Morrowind's AiFollow when the
*follower* nears the destination). Skyrim's plain Follow never ends, so it was
rerouted to Escort to keep `OnPackageDone` firing — but Escort makes the actor
the *leader*. `CGEmperorToMarkerB` (stage 15, follow Renault to
`CGMarkerBEmperor`, radius 70) became "Uriel leads Renault"; Uriel arrived
first, his `OnPackageDone` set stage 16, and `CGEmperorFollowRenote` (stage 16,
until his reaction line ends) sent him back after Renault, who was still behind
him. Bethesda authors the two apart: Glenroy leading the Emperor is an Escort
(`CGGlenroyEscortEmperorToF`).

Vanilla's `FollowTo` (`00025E6D`, 6 instances incl. MQ101's
`FriendFollowToKeepMarker*`) is the exact match: *Target to Follow*, min/max
radius, *Destination (stop following at)*, *Accompany?*; procedures
`FollowTo → Travel`. It ends at the destination, so stage 16 still fires.

- Cross-cell destinations stay plain Follow (no route; Celebro, see
  `test_cross_cell_follow_stays_follow_not_escort`).
- `FollowTo` has no ride-horse input, so a Use Horse follow keeps the riding
  Escort (`MS45DarMaFollowOutside`, Nehrim `MQ14BarateonReitenZumTor01Package`).

Blast radius, Oblivion.esm: exactly 14 packages Escort → FollowTo (player
targets: Amusei ×2, ArenaFan1, Dark19 bow, FGC09, Motierre; NPC targets: Uriel,
MS26 Itius guard; area-style: OnStaya, Guilbert, Hackdirt, Cindanwe ×3). Only
`CGEmperorToMarkerB` has an end hook there. By census of the source, also
Morrowind_ob 14 (10 with `OnPackageEnd`/`OnPackageDone` quest hooks), FalloutNV
11, Nehrim 3, Knights 1 — not yet rebuilt or tested in-game. No FormID moved.

## Every placed copy gets its quest package
<a id="every-placed-copy-gets-its-quest-package"></a>

Oblivion runs a base actor's AI packages on every copy placed from it. A
quest-gated package reaches a Skyrim actor only through a quest alias, and an
alias fills one reference, so `PackagePlan._build_base_to_refs`
(`packages/aliases.py`) maps each base to **all** its placements and each one
gets its own alias carrying the package. It used to keep only the first
placement, so the other copies never ran the package.

Nehrim's mine-exit trolls are the visible case: `MQ00TrollTravel`, the march
into the fire at MQ00 stage 35, is authored on the shared base
`MQ00troll01Ausgang` placed twelve times, and only `MQ00TrollA01` got it
(MQ00 went from 13 to 24 aliases). The same fix reached 15 Nehrim quests (the
largest, the tower-defense wave quest NQ15W02, gained 177 aliases) and 20
Oblivion quests (DASheogorath's sheep, SE08Xed's knights, Charactergen's
ambush assassins). Confirmed in game on the Nehrim exit and Charactergen.

A script's `AddScriptPackage` on a BASE still goes to its first placement.
Quests that gained aliases renumber existing ones, so a save made midway
through one may hold a stale alias fill. Test:
`tests/test_packages.py::test_every_placed_copy_gets_its_quest_package`.

## Quest-only actors hold in place
<a id="quest-only-actors-hold-in-place"></a>

**Code:** `default_package_list` in `packages/actor_wiring.py`

When none of an actor's packages is valid, Oblivion leaves it standing where it
is (UESP: Kiara "never moves because she has no AI packages"; the Blackwood
Company guards "stand in place when not engaged in combat"). Skyrim instead runs
the NPC's Default Package List (`DPLT`), and every converted NPC carried
vanilla's `DefaultMasterPackageList`, which sandboxes. A sandboxing actor is
placed at a sandbox spot when its cell loads, so an actor authored to stand on
one spot turned up somewhere else each time.

Nehrim's nightmare shows it. `Celebro02`'s only packages are MQ00's
(`MQ00Cel02ZumTroll` and the `AddScriptPackage`d `MQ00CalebroPackage04`, both
`GetStage MQ00 == 20`), so before stage 20 he had nothing valid. In game he
loaded 257 units to the left of his placement, once in the entrance doorway,
instead of in front of the player where the scene expects him.

An NPC whose every authored package is quest-owned (it reaches the actor through
a quest alias, so the author gave it AI only for quest moments) now carries
vanilla's `DefaultHoldPositionCurrentLoc64List` (Skyrim.esm `000A6853`, holding
`DefaultHoldPositionCurrentLoc64`: HoldPosition, "near package start location",
radius 64) instead. It holds wherever the actor is when the fallback takes
over, so it neither pulls back an actor a script `MoveTo`'d nor lets one wander.

<a id="no-package-stands"></a>**An NPC without any package holds in place too (2026-12-25).** Until then it kept the
sandboxing list, the very case UESP's Kiara describes. In Nehrim MQ32 Tyr has no package: he wandered off from his throne,
greeted the player from 270 units away, and the script that spares him when the player goes more than 250 units off
fired at once, so the player never got to choose. NPCs without a package: 823 in Nehrim, 132 in Oblivion, 743 in New
Vegas and 275 in Fallout 3 (before templates are flattened), 80 in Morrowind_ob, 2 in Knights.

Other NPCs keep `DefaultMasterPackageList`. A creature with packages of its own is unchanged: its PKID ends in
vanilla's always-valid `DefaultMasterPackageCreature`.

<a id="a-creature-without-packages-stands"></a>
### A creature without packages stands

**Code:** `mark_standing_creatures` in `packages/stand_still.py`, `_crea_ai_subs` in `record_types/creature.py`

A creature with no authored package stands where it is, as an NPC does, and has no master package. Nehrim MQ16 needs it: the
second light-shy creature waits behind the light beam that kills it on its charge. On the master package it strolled, by
chance through the beam while the player was still elsewhere, and then stood in front of it for good (runs b190, tg6,
2026-12-26). Creatures without a package: 307 bases with 1,629 placed in Nehrim, 36 with 149 in Oblivion, 10 with 3 in
Knights. Summoned ones still follow: nine of vanilla's own summons have neither a package nor a default list, so the engine
does that. Fallout and Morrowind-format plugins keep the master package (open).

The first version covered only the creatures a script moves. Every creature ends on vanilla's `DefaultMasterPackageCreature`, which roams within 512 units of the EDITOR location. One
that a script moves therefore walks home. Nehrim MQ18 moves Arantheal's, Taranor's and Callisto's horses
(`MQ17Pferd0Nc.MoveTo MQ19Pferd0NMarker`) to the gate of the north; the horses walked 73,000 units back to the abbey, and
their riders, whose MQ19 packages are Use Horse, went after them, so MQ19 never left stage 10.

<a id="an-actor-keeps-its-package"></a>
## An actor none of whose packages holds goes on with the one it runs

**Code:** `tes5_import/packages/keep_current.py` (`add_keep_copies`, from `pipeline_finalize._finalize_records`).

The rule above covers an actor with NO package. One that is running a package and then has none valid
keeps it in the source: `PackageList::FindCurrentPackage` (fnv_decomp packagelist.cpp, 0x0067e780) walks
the list and, when nothing passes, `return selection.current;`. And it only walks the list on `evp`, with no
package, or when the game hour changes (`MiddleLowProcess_CheckforNewPackage`). Skyrim instead drops to the
default package list at once.

Nehrim MQ04 shows it: Kim's `MQ04KimFollowPackagePlayer` is `GetStage MQ04 == 60`, and
`MQ04ScriptFestung` sets 61 (the player found the gear chest) with nothing else of hers valid until 65. In
the source she follows the player out through the secret passage to the Templer's House, whose trigger
(`MQ04TriggerSanktumScn`) needs her there; converted, she stood at the chest (run n54).

Each package an NPC or creature lists that can stop holding (conditions or a schedule; not a force greet)
gets a keep copy (`<EDID>Keep`): unowned, any time, no Once Per Day, no fragments, and only the gate
`GetIsCurrentPackage` original OR own-list copy OR itself. The copies end the actor's list (a creature's
before `DefaultMasterPackageCreature`), so any authored package that holds outranks them, as it would win
the source's next evaluation. They are allocated after every other generated record and patched into the
written actors (as the creature chains are): allocated in the package plan, 2 of Nehrim's 1,283 took the
FormIDs of an existing DLBR and NAVM, which then moved.

<a id="a-kept-package-survives-an-unload"></a>
### A kept package survives an unload

**Code:** `packages/keep_current.py` (`current_package_gate`, `kept_ranks`, `kept_vmad`), `TES4_KeptPackage.psc`.

**What broke (2026-12-26, full27 `kim_to_sanktum`).** After the gear chest (MQ04 61) Kim runs
`MQ04KimFollowPackagePlayerKeep`. When the player leaves by fast travel or `moveto`, her process drops to the low
level (`process+0x137` = 3) and its next update finds no current package (1.6.1170: 0x6da2b5 reads `process+0x20`,
and 0x6da32a picks only when it is 0). `GetIsCurrentPackage` was the copy's only gate, so she dropped to
`TES4StandStill` for good: 18 of 21 moves away. With the quest condition still true (stage 60) she kept Follow, 4 of
4, and `Game.FastTravel` set her down 50 units from the player; at stage 61 it left her in the fortress, 4 of 4. The
source keeps the current package in the low process.

**Now.** While a keep copy runs, its actor holds the copy's rank in the hidden faction `TES4KeptPackage`. The copy
also holds when the actor has NO package (`GetCurrentAIPackage` is 0; -1 with any template package) and that rank is
its own. While some package runs the gate is as strict as before. Packages listed by the same actor never share a rank
(at most 67 on one actor). A copy that gives way to another package takes its rank back.

Not covered: an original that stops holding while its actor is already unloaded, as only the copy sets the rank.

<a id="a-travel-that-ends-in-a-move-is-not-kept"></a>
### A Travel whose end block moves its actor gets no keep copy

**Code:** `packages/moved_at_end.py`.

In Shivering Isles SE03A, Grommok's `OnPackageEnd SE03GrommokChamber1Done` clears the package's own condition
(`PackGromExit`) and `MoveTo`s him to chamber two. With a keep copy he went on with `SE03GrommokChamber1DoneKeep`,
walked back toward chamber one, and stood at the shut waiting-room gate (-4202 9701, about 8,600 from
`Chamber2GrommokStarts`; 2026-12-21, seen in every kept game). `se03a_chamber2` then failed. Skyrim's conditions
cannot tell a finished Travel from one under way (`GetIsCurrentPackage` is 1 for both), so the authored move decides:
5 gated Travels in Oblivion.esm (SE03 Grommok 2, Syndelius 1; `MS11CariusLeavesBradonS`; `TG03MyvrynaToJail`), none in
Nehrim. A move of another actor does not count.

**Ruled out: no copy for any Travel.** That dropped 1,493 copies, and a Travel whose conditions fail on the way would
stop there. Chamber two also stalled for another reason, the
[end of a copy](script_convert.md#a-keep-copy-ends-as-its-original).

<a id="a-moved-traveler-lets-go-on-arrival"></a>
### A moved traveler lets go of its copy at the destination

**Code:** `packages/moved_at_end.py` (`destinations_of_moved`), `packages/keep_current.py` (`short_of`).

Nehrim MQ07: Captain Blei's Travel to the ship (stage 55) is finished when stage 70 runs `KaeptnBleiRef.MoveTo
MQ07KapitaenBleiMarkerArktwend`. The source's MoveTo stops him and calls `CheckForNewPackage` (fnv_decomp
`Script_MoveToFunctionBase` 0x005ccb20, `LowProcess::CheckForNewPackage` 0x0090a1a0): nothing holds, the current
package stays, and its procedure, already at "done", does not start over. He waits in Arktwend. Skyrim runs a finished
package again, so the keep copy took him back to the Wellenfels dock within a second (2026-12-22, by script and by
console), and nobody set stage 85.

So the keep copy of such a Travel holds only while the actor is more than 128 units from its destination
(`GetDistance`). There he drops to `TES4StandStill`, which leaves him standing and lets a `MoveTo` stand (measured:
moved to Arktwend, he stayed). On the way the copy holds as before. Limited to a Travel near a reference whose actor
some script line moves by name and falls back to standing still; one whose fallback is a sandbox would wander off.

A package a script waits on by name (`OnPackageDone <package>`, `OnPackageEnd <package>`: `end_block_packages`) keeps its
copy to the end. Shivering Isles' Grommok let go 128 units short of his marker, so the package never finished, its
end block never ran and SE03A stopped in the second chamber (2026-12-22). Leaving those out took Oblivion from 970 to 850
packages and Nehrim from 321 to 239; Captain Blei keeps the rule.

Ruled out: holding his AI off during the move (`tai`), which the copy outlived.

<a id="a-traveler-arrives-while-the-player-rests"></a>
## An off-screen traveler arrives while the player rests

**Code:** `tes5_import/packages/rest_travel.py` (`add_rest_travel`, after the keep copies in
`pipeline_finalize._finalize_records`); `script_convert/static_scripts/TES4_RestTravel.psc`.

**Skyrim's low process never moves an actor.** Measured 2026-12-19 on Nehrim's Merzul (run n57): an actor whose
cell has not loaded since the game loaded has an AIProcess at process level 3 (1.6.1170: `actor+0xF8`, level at
`+0x137`, derived at 0x6e9548 from which sub-process blocks exist: no middle-low block = 3). His Travel to the
Sanktum roof (MQ03MerzulPackageTravel01) was current for a whole game day, through 22:00 starts and the Wait menu,
and he never left his study; `evp`, `resetai`, `moveto` onto himself and disable/enable leave him at level 3.
Once his cell had loaded for three seconds he stayed at level 1 and travelled off-screen at the next 22:00.

**The source teleports him while the player rests.** TES4's low process moves a traveler outside its package
radius after distance / speed, at once when the player sleeps or rests, otherwise only while neither the actor's
cell nor the target's is buffered (fnv_decomp `LowProcess::ProcessPatrolTravelingToNextRef`). Nehrim's MQ03
relies on it: the player waits on the roof for midnight and Merzul is there.

**The fix.** Every persistent placed actor whose base lists a Travel (TES4 `PKDT.Type` 6) goes on
`TES4RestTravelers`; every package converted from such a Travel, with its own-list and keep copies, on
`TES4RestTravelPackages`. A start-game quest `TES4RestTravel` runs `TES4_RestTravel`, which on each close of the
Sleep/Wait Menu (SKSE `RegisterForMenu`) calls `MoveToPackageLocation` on every listed actor whose 3D is not loaded
and whose current package is on the second list. On the level-3 Merzul that native's work function (0x673d10) put
him on his marker. The records are allocated after the keep copies, so no existing FormID moves. Not covered: the
source's teleport while neither cell is buffered (an off-screen schedule with the player away and not resting).

<a id="a-traveler-through-a-door-lands-on-its-destination"></a>
**A traveler whose path keeps failing is warped along it, by the engine.** `MovementPlannerAgentWarp` (1.6.1170
`0x796490`; `bWarpOnConsecutiveFailures`, `iWarpMaxPathFailureCount` 3, `fWarpMaxTime` 5, all `:Pathfinding`) sends
`MovementMessageWarpToLocation` to an actor after three failed paths, once out of view or 5 s later. Nehrim's
thief Narel (MQ05) showed it: with the player standing on the arrival spot of Reman's house door he had no way out,
stood against the player for 5 to 18 game seconds, and was then put down his 11,000-unit route to
`MQ05NarelMarker01` in about 1 game second (message and stack read in the debugger, 2026-12-21). His escape test
(`GetDistance Player > 3500`) fired. With the player a few steps inside he walks out at about 400 units/s. Nothing
in the conversion moves him; a test must not park the player on a door's arrival spot.

<a id="a-wander-under-60-stands"></a>
### A Wander with a radius under 60 stands at its place (2026-12-24)

**Code:** `packages/stand_at.py` (root `TES4StandAt`), `packages/converter.py` (`_pick_wander`).

Oblivion's Wander tests its radius before anything else (Oblivion.exe 0x63866D compares it with 60.0; the same
procedure in FalloutNV.exe is `HighProcess::ProcessWander`, @fnv 0x008ed420): under 60 units, unless the place is a
whole cell, the actor walks back to the place when it is off it, turns to the marker's angle when the place is a
heading marker, and does nothing else. No wandering, sitting or idle markers. Authors use it for "stand here, facing
this way": 168 of Nehrim's 192 references are XMarkerHeading, 51 of Oblivion's 79.

A radius-0 Skyrim Sandbox does not stand. Distance from the marker, four Nehrim actors, 12 samples each:

| package | Gervasius' guard | Sarah | Roland's mule | Roland |
|---|---|---|---|---|
| Sandbox as before | 44 | 49 | 41-48 (115 in the run below) | 40-108 |
| Sandbox, wander / sit / idle / furniture off | 48 | 16-71 | 47-64 | 22-73 |
| HoldPosition alone | 100 (never goes to the marker, no heading) | 42 | 6 | 50 |
| Travel alone | 5-121 | 35, right heading | 6, right heading | 5-98 |

So the root is vanilla's `HoldPositionWithTravel512` shape with the source's own reach: Stacked { HoldPosition while
within 20 units of the marker ; Travel to it }, repeat when complete. Travel brings the actor to the marker and its
heading, HoldPosition keeps it there: mule 6, guard 1-5, Sarah 45 (facing 82, marker 79), Roland 49. The 20 units
are `TESPackage::IsActorWithinPackageRadius`'s for a marker (@fnv 0x006768d0). Tried and dropped: Sequence { Travel ;
HoldPosition } (the Travel counts as done while the cell loads and is never tried again: the guard stayed 100 away),
and the same Stacked branch without its repeat flag (the package ends with the Travel and the actor strolls off).
A place that is not a reference (editor or current location) is plain HoldPosition. An actor whose marker the player
stands on steps aside and comes back; that is the engine making room, not the package. Found when Roland's mule walked into the exit of the dwarven mine and Haimon
stood behind it for good (MQ12). Packages it changes: Nehrim 225, Oblivion 185, Knights 17, New Vegas 12, Fallout 3
6. A Morrowind wander has its own rule ([location_morrowind.py](../../tes5_import/packages/location_morrowind.py)).

<a id="current-location-radius-0-is-near-self"></a>
## A radius-0 current location is near self

**Code:** `resolve_location` in `packages/converter.py` (`T4_CURRENT_LOCATION`, `STAY_PUT`)

PLDT type 2 has the same number in both games but not the same meaning: TES4
calls it "Current Location", Skyrim "Near package start location" (xEdit
`wbLocationEnum`). Skyrim anchors it where the package started and keeps it
there; Oblivion's follows the actor, so a script may move the actor after the
package is picked. SE05 stage 130 runs `SEMuurineRef.EvaluatePackage` and then
`moveto SE05MuurineCageMarker`; her `SE05MuurineHoldinCell` (Wander, current
location, radius 0) must then hold her in the cage, where Syl's button shocks
her. Copied as type 2, the package anchored her in the street where she stood at
the evaluation: a console `moveto` into the cage, followed by `evp` or `resetai`,
put her straight back (measured live, 11-28), and the execution never ran.

A radius-0 TES4 current location now becomes type 12 "near self", radius 0, the
form of vanilla's own stay-put (`DefaultBardStayAtCurrentLocation`, Skyrim.esm:
394 type-12 locations, 341 type-2). It is the same `STAY_PUT` constant that a
Morrowind distance-0 wander already used. A current location with a radius
keeps type 2: near self would let a wander drift with the actor. Oblivion.esm:
108 radius-0 current-location packages (90 converted PACKs changed, nothing
else), 129 with a radius unchanged. Confirmed in game: se05_chamber passed
(si_10f) after failing twice without the rule.

<a id="a-completion-gate-replaces-once-per-day"></a>
## A completion gate replaces Once Per Day

**Code:** `packages/converter.py` (`_forcegreet_flags`, the `quest_gated` argument of `convert_flags`).

A package with its own completion gate -- the armed faction of a script-forced package
([package hosts](#package-hosts)) or the latch global of a quest-gated Once Per Day package -- is
written WITHOUT Skyrim's Once Per Day. The gate already lets it run once until it completes; Skyrim's
flag also spends the day on a run that was cut off, so the package is never picked again. Measured in
the finale (run 60): Ocato's armed force-greet `MQ16OcatoToTempleEND` (TES4 flags Once Per Day |
Must Complete | Always Run) began before the outro movie, was replaced after it by his list's
`MQ16OcatoWaitInTemplePostQuest`, and stayed armed but never picked again: 3 of 6 replays lost his
greeting. With only that bit cleared in the instance's plugin copy: 3 of 3 passed.

<a id="no-spectators"></a>
## No spectators

A converted TES3 / TES4 package never allows interrupt flag 0x04 "Observe combat
behavior" (CK wiki Package_Flags: "allow the actor to do 'observe combat' behavior when
near combat that he is not part of" = the engine's Spectator package, type 24).
Oblivion has no such procedure: its NPCs join a fight or keep their package. The
converter had set 0x04 on every package (`DEFAULT_INTERRUPT` 0x44, force-greets
0xFEFF), and in the finale (run 60a, 29th) Martin spectated the endless Dagon fight
instead of running his stage-30 force-greet `MQ16MartinAskPC`; the spectator GMSTs at
0 did not stop it (another start path), and a runtime hook that refused converted
actors only masked this. `build_pkdt` now drops the bit for non-Fallout sources (a Fallout
package authors its own: [behavior flags](#fallout-behavior-flags)). Finale replays without any hook: Martin's walk and greeting pass.

The same goes for 0x08 "Greet corpse behavior". MEASURED (1.6.1170): the dead-body
reaction check 0x70ae90 calls 0x661f50(actor, 3), which reads bit 3 of the RUNNING
package's interrupt word (+0x28), and starts an engine ReactToDead package (procedure
type 25) that walks the actor to the body. Oblivion's reaction to a corpse is a
detection bark (DIAL `Corpse`, type 6), not a walk. Ordinary converted packages never
set the bit; force-greets (0xFEFF) and "operate an object" packages (0xFFFF), copied
from vanilla, did. With the escort restart removed, Baurus (run 60, sewer replays) ran
MQ05BaurusOpenSewerDoor (0xFFFB), went to react to a rat the player killed by the
wheel (lying 17 above the floor), and stood on type-25 package FF000EB8 for 3600 ticks
("Over here!"); `evp` ended it. `build_pkdt` drops 0x08 too.

## <a id="fallout-behavior-flags"></a>A Fallout package keeps its authored speech flags

**Code:** `tes4_export/record_types/package_falloutnv.py` (`PKDT.Behavior`),
`tes5_import/packages/interrupt_falloutnv.py`

A FO3 / FNV PKDT is 12 bytes; its u16 at +6 is the "Fallout Behavior Flags" (xEdit
wbDefinitionsFO3 PACK): hellos to player, random conversations, observe combat, (bit 3,
unnamed), reaction to player actions, friendly fire comments, aggro radius, idle chatter,
avoid radiation. Bits 0-7 are Skyrim's PKDT interrupt flags bit for bit (xEdit
wbPKDTInterruptFlags). The exporter had dropped the field, so every Fallout package got
the TES4 default.

**The flags count only under general flag 0x1000.** New Vegas's `Actor::ShouldSkipFallOutBehavior` (`0x8a78f0`)
returns "allowed" for every behavior unless `GetSelectiveFalloutBehavior` (general flags & 0x1000, `0x67a380`) is set.
Until 2026-12-31 the flags were read on every package, which silenced 2,237 of New Vegas's 4,163 packages and 1,703 of
Fallout 3's 3,266: Dusty McBride, on `DefaultSandboxEditorLocation1024` (flags 0, behavior 0), never said "Howdy."

On a package with the flag the converter takes the SPEECH bits (0x01 hellos, 0x02 random
conversations, 0x10 reactions, 0x20 friendly fire comments, 0x80 idle chatter) as
authored for every such package, force greets and "operate an object" packages
included; the combat bits (0x04, 0x08, 0x40) keep the converter's value, because in
Skyrim they decide whether an actor on a package breaks off to fight (see the
`DEFAULT_INTERRUPT` comment in converter.py) and taking FO3's 0000 there was not
measured.

Why it matters (Fallout 3 CG02, run fo3-52): `CG02AmataGreetPlayerBeginning` is a force
greet gated `GetTalkedToPC == 0` and authored with flag 0x1000 and behavior 0000 (no hellos). Written
with 0xFEFF, Amata could bark her say-once HELLO "Wow, the Pip-Boy really makes you look
all grown up." while walking up, Skyrim's GetTalkedToPC counts any line to the player
(CK wiki), and her own force greet stopped being valid: the party stalled at stage 12
whenever the hello timer beat the walk. Census, Fallout3.esm: 3,266 packages, 2,205
author 0000, the rest set per package (447 read 0xCDCD = MSVC fill, which the game reads
as set bits; the high byte is masked). Vanilla Skyrim: 190 of 302 ForceGreet-template
packages leave the hello bit clear, 98 use 0000, so a silent force greet is legal.

## <a id="fallout-object-types"></a>Fallout object types are their own enum

**Code:** `tes5_import/packages/object_types.py`, `object_types_falloutnv.py`

A package target or location of type "Object Type" stores an enum value, and each game
numbers it differently (xEdit `wbObjectTypeEnum`): Oblivion has Apparatus at 2 and Soul
Gems at 17; FO3/FNV have neither, put Ranged / Melee / NONE weapons at 21 / 22 / 23,
call spells Actor Effects (24-27) and add Actors: Any (29 in the FO3 definition, 28 in
FNV's). The importer read every source through Oblivion's table, so Fallout's 11
Furniture became Flora, 18 Food became Keys and 12 Weapons became Furniture. Values in
use: FO3 / FNV PACKs use 0, 5, 10, 11, 12, 13, 14, 17, 18, 21, 22, 23 and (FNV, once) 28.

Seen in Fallout 3's CG03: the students' "find furniture within 350" packages
(CG03AmataSitInClass, type 11) became a sandbox, so at test pace the students hopped
desks, one sat at the player's chosen desk, and `CG03ClassroomTriggerSCRIPT` never saw
the player seated (stage 50).

## <a id="fallout-use-weapon"></a>FO3/FNV Use Weapon packages become Skyrim's UseWeapon

**Code:** `tes5_import/packages/use_weapon_falloutnv.py`, `converter._pick_use_weapon`;
export `tes4_export/record_types/package_falloutnv.py` (`_emit_use_weapon`).

A Use Weapon package (PKDT type 16) stands its actor at the package location and fires at
a target: PTDT names the WEAPON (an Object ID), PTD2 the thing to shoot, and PKW3 the fire
settings (xEdit wbDefinitionsFO3: flags Always Hit / Do No Damage / Crouch To Reload / Hold
Fire When Blocked, Fire Rate Auto / Volley, Fire Count Number of Bursts / Repeat Fire, the
burst count, shots per volley min / max, pause between volleys min / max). Neither PKW3 nor
PTD2 was exported and type 16 had no handler, so it sandboxed. Fallout 3's
`MQ11PrimeToGatePKG02bus01` (Liberty Prime blasting the Enclave vertibird before the second
gate: PTD2 = `MQ11Partybus01DestroyTrig`, 3 bursts of 1-6 shots, 1-2 s apart) left Prime
standing at MQ11LD 20 (fo3 m11_6).

It is now Skyrim's `UseWeapon` template (0001C338), input order copied from its vanilla
instance `MGRArniel04UseWeaponPackage`: Use Weapon Location = the package location, Target
to Attack (and its private copy, UNAM 28) = PTD2 through the same target resolver as PTDT,
the four flags, Never End = Repeat Fire, End after N Barrages = the burst count, Pause
between Barrages = Volley Fire, min / max pause and attacks per barrage from PKW3. The rest
keep the instance's values (Use Inventory Weapons on, the weapon type selector). FO3: 56
type-16 packages; FNV: 82.

UseWeapon first finds and acquires a weapon item (Travel -> Find -> Wander -> Acquire),
which a creature such as Prime never does: in fo3 m11_7 he wandered 3,850 from his firing
place. A package run only by creatures (every runner's base a CREA) is vanilla's
`UseWeaponCreature` (0004F750, Travel -> UseWeapon -> Wait; its root's input order, as the
Faldar's Tooth wolf and dog instances), the same settings in its slots.

The Weapon input is the PTDT weapon (Object ID), in both templates. UseWeaponCreature's own
default is the object-type selector 18, which is Skyrim's "Weapons: None" (xEdit
`wbObjectTypeEnum`): with it the procedure takes the creature's gun off, and Prime, laser
equipped by console, was holding nothing 46 s later ("holds no gun", fo3 m11_11).

<a id="use-weapon-trigger-gate"></a>**The trigger gate.** In both templates the UseWeapon step
sits under its own condition: `GetWithinDistance(Trigger Ref, Trigger Radius) == 1`, run on
the Target to Attack (package data 20 and 22 in UseWeaponCreature, 28 and 30 in UseWeapon;
CTDA function 639 with the Use Packdata flag). We wrote Trigger Ref = Self and Trigger
Radius 0, so the bus was never within 0 of Prime and the step never began: at MQ11LD 20,
package current and laser equipped, his tree sat in its first Travel and no UseWeapon exec
state existed (read live, fo3 m11_20). Vanilla points the Trigger Ref at the target itself
(Arniel radius 350, Gormlaith 1500; template defaults 350 and 500), which holds always. FO3's
own `HighProcess::ProcessUseWeapon` (FNV decomp, 0x008f7730) has no such gate: it fires once
the actor is within the package radius; its only distance check is to the player
(`fUseWeaponMaxDistance`). So both templates now take the target as Trigger Ref and keep the
template's own radius. FO3: 96 PACKs change (56 type-16 + the 40 `useWeapon` pool packages),
0 FormIDs moved. Aiming the package at the bus instead of its trigger box changed nothing
(m11_19): the target's 3D is not a requirement.


## <a id="continue-during-combat"></a>FO3/FNV "Continue During Combat" is a combat override list

**Code:** `tes5_import/packages/continue_in_combat_falloutnv.py`; `dialogue/quest.quest_aliases`,
`record_types/npc.py` and `creature.py` call `ecor_subrecord`.

FO3/FNV PKDT General Flags bit 26, "Continue During Combat" (`wbPackageFlags`; Oblivion and Skyrim leave the bit
unused), keeps an actor on its package through a fight. The converter dropped it, so a fight replaced the
package outright. Liberty Prime's whole MQ11 march carries it (all 12 of his packages). With his laser able to
fire, he stopped on the river
bank to fight `MQ11Fodder01a`, an Enclave soldier on the bridge deck above whom neither could see
(`GetLineOfSight` false both ways), fired 150+ rounds into the bridge, and never marched on (fo3 m11_38,
MQ11LD 10, procedure -1, combat state 1).

Mapping it onto Skyrim's "Ignore Combat" (bit 20) would be wrong: FO3 sets it on guards holding a post (135
Guard packages), followers (33) and patrols (20) that DO fight, and Ignore Combat takes the actor out of combat
altogether. Skyrim's own mechanism is the Combat Override Package List (ECOR, a FormList on the NPC_ or on a
quest alias): in combat the engine runs the first listed package whose conditions hold. Census, Skyrim.esm: 140
ECOR lists, mostly hold-position packages (Civil War defenders hold their markers and fight), some travel ones
(`C00TrainerGetBackToTrainingSpotPackage`, `dunFrostmereCrypt_EisaFleesIgnoreCombat`).

So a carrier of flagged packages gets an ECOR whose FormList stands for exactly those packages, in its own
package order: a quest alias for its ALPC packages (key: quest FormID, alias reference), an actor for its own
PKID list (key: the actor's FormID). FO3: 366 of 3,266 packages carry the bit; FNV: 399 of 4,163.

<a id="combat-copies"></a>**A list member is a COPY of the flagged package with PKDT Interrupt Override =
Combat** (byte 5 = 4; EditorID + `Combat`, FormID from `CONTINUE_IN_COMBAT_PACK` keyed on the source FormID,
and on `(source FormID, 'OwnList')` for an own-list copy). Census, Skyrim.esm: 186 of 193 ECOR members are
(type 18, override 4); none of the 5,640 other packages is. Listing the flagged packages themselves (override
0) left Prime standing at MQ11's gate 2 in combat with a `CombatPathingRequestGeneric<...FindCover>` request
failing in 293 of 300 samples; writing 4 to the live package's override byte (TESPackage +0x25) and `evp`
marched him 5,000 units through the fight at once (fo3 f4). Override 4 on the ORIGINAL packages is not the
answer either: the actor then never picks them out of combat (Prime ran engine package type 32 and never left
the march start), so the original stays as authored and the copy fights. FO3: +556 PACK (366 flagged and their
own-list copies), 387 lists re-pointed, no FormID moved. Confirmed fo3 g1: through gate 2 in combat on
`MQ11PrimeToGatePKG03Combat`. A plugin's master-owned flagged package takes the master's copy by EditorID.
The earlier reading, "a Travel in an override list preempts combat" (CK wiki), was wrong for this case.

<a id="combat-hold"></a>**The combat copy of a Sandbox is a HoldPosition (2026-12-22).** Guard, Patrol and Sandbox
packages all convert to a Sandbox, and an actor running a Sandbox as its combat override stays in combat, sees its
target and never draws: Fallout 3's `OasisKingSniper` and `FFMutantCamp01Behemoth` stood rooted (`IsWeaponOut` 0)
while `CrMirelurk3King`, the same rig, gun and combat style without the flag, fought. In the source the flag never
stops the fighting: `CombatController::UpdatePackageData` (@fnv 0x00980ae0) only gives the combat an area, for a
Guard its package location and `GetLocationRadius`. Vanilla Skyrim holds an area in a fight with `HoldPosition` (139
of the 234 override members in Skyrim.esm; a Sandbox is 1), so the copy is that, at the package's own location and
radius. The package run out of combat stays as it was.

A follow failed the same way, on every companion of both games (FNV: 58 flagged Follow/Accompany packages, FO3: 35):
`VHDSecuritronEscort` stood 12 s in combat state 1, `IsWeaponOut` 0, with the ghoul it was fighting 130 units away.
For types 1 and 7 the same function gives the fight an area around the followed reference: near Count, far
`max(Count * fCombatFollowRadiusMult + fCombatFollowRadiusBase, fCombatFollowRadiusMin)`, 3.0 / 512 / 512 for
teammates and others alike (GECK.exe setting initializers at 0xcdc0fa; both games' GMSTs repeat 3.0). The copy is a
HoldPosition of `Count * 3 + 512` near that reference (a specific, linked or alias reference; near the actor itself
for an object ID, which no Skyrim location resolves). A Guard's area is likewise the source's: around the linked
reference it guards (PTDT type 3, radius Count) or else its location, `max(radius * 1.5, 384)`
(`fCombatGuardRadiusMult`/`Min`). A Patrol falls to the same function's default case, an area around its goal, at
least 10 (`fCombatLocationTargetRadiusMin`): a repeatable one holds near its first point; a one-way one (hostage
escapes, `MQ11ToGatePKG01left`) keeps patrolling, so the actor still arrives.

## <a id="fallout-linked-references"></a>FO3/FNV packages run on the actor's linked reference

**Code:** `tes5_import/packages/types_falloutnv.patrol_inputs`, `converter.build_target` / `build_location`,
`record_types/world_falloutnv.patrol_data_subrecords`; exporter `falloutnv._emit_linked_ref`

FO3/FNV add "linked reference" as a package target (PTDT type 3) and location (PLDT type 6), both unknown to TES4 and
both numbered the same in Skyrim (PTDA 3, PLDT 6). Until 2026-12-22 neither was read and the exporter wrote no XLKR for
placed actors (FNV: 1,164 ACHR and 242 ACRE carry one; FO3: 675 and 939), so nobody trailed a linked leader (FNV 36
follow packages: caravan brahmins, guard dogs, bighorner calves) and every linked location fell to the editor location
(FNV 229 packages). Measured before: a calf stood at 905.54 units from its mother for 25 s.

A Patrol (type 13; FNV 505, FO3 180) sandboxed at its spawn point: REPCONN's eyebots did not move a unit in 40 s. The
source (`PatrolActorPackageData::GetPatrolReference` @fnv 0x009f2d40) starts at the location's reference, else at the
actor's linked reference whatever the location type; `SetNextReferenceForPatrol` (0x009f2ea0) walks the XLKR chain,
turning back or looping when Repeatable (PKPT), and only a repeatable one starts from its nearest point (0x009f2ba0).
Each point is held for its XPRD idle time (0x00912990). Skyrim's Patrol template (00017723) is the same procedure, so a
Patrol is that, with the point radius 50 vanilla's own instances use, and a point's XPRD is written with vanilla's
empty XPPA, INAM and PDTO. A point's script, idle and topic are not converted.

An actor without a link skips a Travel, Sandbox or Patrol at "near linked reference" (`TESPackage::IsReadyToRun`
@fnv 0x006737a0) and takes its next package: creatures list `DefaultPatrolCasual` first and a sandbox second. Those
packages carry `HasLinkedRef == 1`, as vanilla's `DefaultPatrolLinkedRefNoConvoOrChatter` does. Without it a spawned
eyebot, gun mutant, fire gecko or lakelurk ran the pointless Patrol, and in combat aimed and never fired (11 of 12
fights, against 2 of 8 before patrols were converted).

## <a id="fallout-travel-walks-to-the-point"></a>FO3/FNV Travel walks to the point, whatever its radius

**Code:** `tes5_import/packages/types_falloutnv.travel_goal`, `converter._pick_travel`

Fallout's Travel paths to the goal location itself. `HighProcess::ProcessTravel` (@fnv 0x008e5e90) tests
arrival (`IsActorWithinPackageRadius`) only while `Actor::IsPathingComplete`, and asks for a path only when
that test fails; the path is built to the goal point, the request's radius only accepts an end edge when the
goal is off the mesh (`PathBuilder::CheckClosestEdgeToGoal` @fnv 0x006cb6a0, pathbuilder.cpp:561), and
`DetailedActorPathHandler::fGoalRadiusSqr` is written and saved but never read. Skyrim's Travel ends the moment
the actor is inside the location's radius. Liberty Prime's `MQ11PrimeToGatePKG03` (marker 00060A3E, radius
256) so stopped 250.8 from the marker, about one unit short of touching `MQ11LDTrigGate03`, the trigger that
drops the gate-3 force field; the marker lies inside that box (fo3 m11_55, m11_60, g1; entered 1 run in 3).

So a Fallout Travel's place is written with radius 0, where Skyrim takes its default marker radius
(`fAIMarkerDestinationRadius`, CK wiki "Package Templates"), as Fallout's own radius-0 Travel does
(`TESPackage::GetPackageRadiusActorToLocation` @fnv 0x00678670: 10 or 20). FO3: 224 of 907 Travel packages
carry a radius. Confirmed fo3 g2 (A/B on a scratch plugin: Prime walked through gate 3).

Known divergence left: an actor that is ALREADY inside the authored radius when the package starts stays put
in Fallout and now walks to the point. A procedure-tree gate cannot express it: a running procedure whose
condition turns false becomes invalid (CK wiki), so a "farther than the radius" gate would stop the walk at
the radius edge again.

## <a id="fallout-dialogue-packages"></a>FO3/FNV Dialogue packages become a ForceGreet

**Code:** `tes5_import/packages/types_falloutnv.py`, `converter._pick_dialogue`

FO3/FNV add package types TES4 lacks (Sandbox 12, Patrol 13, Guard 14, Dialogue 15, Use
Weapon 16). A Dialogue package walks the actor to its location and talks to its target;
its PKDD names the topic (none = the quest's own greeting) and whether it is a
Conversation or a Say To. With no handler it sandboxed at its location, so New Vegas's
Doc Mitchell stood silent at stage 115 (VCG01DocMitchellFarewellDialogueStart: a
Conversation with the player, radius 420, at marker 00105BCF) and the farewell never came.
A Conversation with the player is now Skyrim's ForceGreet (as the ThyMrMan fork does):
wait location = the package's location, force-greet distance = PTDT.Count, topic = PKDD's
(GREETING / HELLO = the owning quest's greeting, filled like Oblivion's). A Say To and a
Dialogue with another actor become Skyrim's Say package or a
[scene](tes5_import_dialogue.md#fallout-conversation-scenes); Patrol, Guard and Use Weapon
are not ported yet.

<a id="placed-player-conversation"></a>A Conversation with the player whose place is a
placed reference (PLDT type 0) triggers only there: the ForceGreet's trigger location is the package's place, its radius
widened by PTDT.Count. Vanilla's default trigger is "within 300 of the player", which fired
at once wherever the speaker stood. Fallout 3's `CG02DadToInsideTargetRange` (stage 44,
place = the range marker 000304DC) then had Dad say his away-from-the-range goodbye "Come on.
We'll show you the place." every few seconds beside the player and never walk to the range,
where his real greeting (`0001F9C9`, `GetDistance(000304DC) < 200`, sets 50) waits (test run
21). With the place as the trigger he travels and sandboxes there (the template's wait
branches) and greets once the player arrives. A package placed at its own current location (type 2, e.g.
CG02AmataGreetPlayerBeginning) keeps the default trigger: limiting it to 150 around her start
stopped Amata's stage-12 greeting (test run 22).

The Dialogue package authors its trigger itself: `PLD2` (xEdit "Location 2",
after `PKDD`), the place the player must be near, with its own radius, which
Skyrim's ForceGreet template takes as its trigger location. CG02's package
has PLD2 = the range marker, radius 150, the same as its PTDT.Count, so the
rule above matched it by coincidence. FO3 MQ05's
`MQ05Stage75DoctorLiGreetPlayer` (Doctor Li after Dad's death: "James... he's
gone...") has PLD2 = `MQ05DoctorLiStage75Marker`, radius 1000, and Count
150; converted, she stood at her marker with the player 639 away and never
spoke (fo3 r69). A PLD2 near a placed reference with a radius now is the
trigger; otherwise the rule above. Census of the Dialogue-with-the-player
packages: FO3 170, 141 with PLD2, 96 of them near a reference with a radius;
FNV 277, 91, 29.

<a id="a-trigger-box-is-the-trigger"></a>**A trigger box is the trigger.** 2026-12-28. When the place `PLD2` names is a trigger
volume (`XPRM`), Fallout asks whether the player is inside it and ignores the radius (`PackageLocation::IsRefAtLocationTrigger`,
FNV 0x0067f220, asked first by `TESPackage::IsTargetAtSecondLocation`, 0x00677570). New Vegas authors 38 Dialogue packages so,
32 with radius 0, Fallout 3 one: Caesar, Harland, Cachino, Judah Kreger, Primm's warning. Radius 0 used to count as no trigger,
so the greeting fell back to "within 5000 of the player": Sunny Smiles came out of the Prospector Saloon to find a player
who had just left Doc Mitchell's house, and talked to one at the saloon's back door across the room. Skyrim has no such
test: her package placed at the box with radius 0 never greeted, the player standing in it (measured in game). The trigger
is the box's reference with the radius of the sphere through its corners (`XPRM` stores half extents), so nowhere in the
box is missed; beside a long box it reaches further than the box does. An Ambush's `PLD2` (22 in New Vegas) is not read yet.

<a id="forcegreet-walks-up-to-300"></a>
## The ForceGreet template: its inputs, and the walk-up distance

**Code:** `packages/templates.py` (`FORCE_GREET`), `packages/converter.py` (`force_greet_inputs`, `_pick_find`).

Skyrim has no Papyrus "walk over and talk to the player" call; a forced conversation is a PACKAGE whose
first data input is the dialogue topic to open (ANAM=Topic + PDTO -> a DIAL record). Without that input
the actor just stands there: converting Oblivion's force-greet packages to Follow / HoldPosition produced
exactly that (Uriel at the prison cell, walking no closer than 211 units and never entering dialogue).

Slots, copied from MS05InductionForcegreet (0001703F): [0] Topic, [1] trigger location, [2] greet
location, [3] forcegreet distance, [4, 5] Bools, [6] SingleRef = who to greet, [7] leash location, the
rest Bools and one Float. Slot 5 is "Greet Using Preferred Path?"; "Player must be detected?" is UNAM 79,
and it is 0 in all 176 vanilla packages. The conversation also waits for the actor's 3D to have faded in
([hear-looks-round](headless_testing.md#hear-looks-round)).

Every Location default matters. An unset Location slot falls back to `_null_location()` = type 3 "near
EDITOR location", which sends the actor walking back to where the CK placed him instead of to the player
(Uriel turning around and going up the stairs mid force greet). Vanilla anchors slots 3 and 7 on the
PLAYER (type 0, ref 0x14) and uses type 2 "near current location" for the greet spot.

### Slot 3 is how close the actor walks; the conversation opens only within about 300

The default for slot 3 is (player, 350). Measured on a frozen Ocato in the finale
(MQ16OcatoToTempleEND, a TES4 Find of the player, Count 150, no location), four catches on kept games:

- he stops 348.2 - 348.5 from the player every time, his path arbiter reading "complete": inside 350, so
  the walk is over;
- with the player stepped toward him, nothing happens at 340 or 320 and the greeting starts at 300;
- clearing Must Complete on his running package does not move him; the Temple's mesh between them is
  clean (temp/ocato/temple_walk.png).

So a force-greeter that walks up to a standing player ended in the 300 - 350 band and stood there for
good, unless it overshot (about half the runs: the "coin flip"). Vanilla census of slot 3 over Skyrim.esm's
ForceGreet instances: 300 x85, 5000 x154 (packages whose actor stays put and greets whoever comes near),
500 x15, 512 x7, 200 x7, 150 x6; none uses 350, and 300 is the template root's own value.

TRIED AND REMOVED, 11-30: a default of (player, 300) plus the authored Find distance (PTDT.Count, 64 .. 300;
105 PACKs). Ocato stayed silent at 148.8 with it, so the 300 - 350 band is not the cause. Without it his
pair passed 4 of 4 from its checkpoint and failed once in a new game (340.6 from the player).

<a id="the-pathing-queue-cap"></a>
## The pathing queue cap: why test-speed NPCs freeze on a valid package

**Code:** `tools/live/test_instance.py` (`FAST_INI`). `packages/converter.py` writes Must Complete as authored.

**Symptom.** An NPC stands still forever on the right package: package current, conditions true,
`GetCurrentAIProcedure` -1, idle chatter only. `evp` does nothing; `moveto` itself, `resetai`, disable +
enable or the player walking into greeting range frees it. Seen in headless `--fast` runs on Renault at
the chargen secret wall, Baurus at Luther Broad's cellar, Ocato in the finale, Martin's walk to Cloud
Ruler and others, roughly one new game in three; a save taken in that state reloads frozen, at any
speed.

### Mechanism (SkyrimSE 1.6.1170, measured on a frozen Renault)

- Her `BGSProcedureActivate` step is ticked every frame (0x457bd0 -> 0x458470) and its exec state
  still holds its walk request (+0x20); nothing restarts.
- Her `MovementPathManagerArbiter` (state at +0x48, request at +0x50) reads state 0 with a request:
  "path failed". Every other actor reads 3 (complete). States: 1 = build queued, 2 = following,
  3 = complete, 0 = failed or cleared (`0x11b86d0` sets it and posts the path-failed message).
- The arbiter enters 0 when `0x11d68e0` (submit a path build) returns false. With
  `bBackgroundPathing:Pathfinding` on (the default) that is `0x11d8ea0`, whose first test is
  `pending requests >= iMaxQueuedPathingRequests:Pathfinding` (setting value at 0x2030990, default 50):
  past the cap the request is REFUSED, not queued.
- A package flagged Must Complete never asks again: at 0x459805 the Activate step, seeing a failed
  path, re-requests only when the package's Must Complete bit (TESPackage +0x20 bit 2) is clear.
  Other packages retry on a later frame, which is why most refusals pass unseen.
- Both interventions freed her on the spot without re-placing her: delivering the arbiter's
  "build the path" message by hand (`0x11b8240(arbiter, 3)`), and clearing the package's Must Complete
  bit in memory.
- Dose test, chargen_emperor_in_cell .. chargen_secret_wall from the checkpoint: cap forced to 1 ->
  frozen 3 of 3 with exactly that signature; cap 1000 -> the wall opened 6 of 6.

### It is the test speed, not the conversion

The queue is served by worker threads in real time, and requests arrive in game time. Pending
requests on the Bruma battlefield (mwtest_mq13_to_the_field), cap lifted, 40 s each:

| Run | median | p99 | max | samples at 50 or more |
|---|---|---|---|---|
| normal speed (60 frames/s, 1x) | 0 | 8 | 20 | 0.0 % |
| `--fast` (about 25x) | 163 | 671 | 757 | 88.9 % |

So at the speed a person plays, the busiest scene of the main quest never comes near the cap of 50,
and at `--fast` it is past it most of the time (a quiet prison cell at `--fast`, cap 50: 5,532
requests refused and 11,863 accepted in 30 s). Converted Oblivion adds its persistent NPCs to Skyrim's
own and has 1,079 Must Complete packages of 7,202 (Skyrim: 141 of 5,961), which is why a refusal
finds one so often.

### The fix: the harness scales the cap with its speed

`tools/live/test_instance.py` `FAST_INI` sets `Pathfinding:iMaxQueuedPathingRequests=1250` (the default 50 x the
25x target) for every `--fast` launch, so the queue has the headroom a 1x game has. Only the instance's own
Skyrim.ini changes; nothing ships to players and the game's speed is untouched (USER 12-11).

The runtime used to hand a refused request the engine's "build the path" message again in paced games
(`RetryRefusedPaths`). REMOVED 12-11 (USER): neither a player nor the engine does that, so it hid every pathing
freeze in every test run.

### What was tried and removed

A `<plugin>.ini` shipped beside every converted plugin (Skyrim loads it with the plugin; measured
live). Two settings, both taken out again the same day:

- `iMaxQueuedPathingRequests=1000`. Refusals gone (0 refused, 12,565 accepted). A new game then
  passed 82 main-quest cases in a row, every former freeze spot included, and ten more after the
  known Bruma-battle crawl; it ended in a pathfinder deadlock right after
  `player.moveto MQ16MartinElderCouncilMarker`. That deadlock (below) needs requests in flight when a
  cell change cancels them, and a deeper queue holds more of them.
- `bBackgroundPathing=0` (paths built where they are asked for: no queue, no cap, no workers). On the
  battlefield 0 submissions failed, 9,420 accepted in 25 s. But mq04_cloud_ruler, run in one session
  after its two preceding cases, failed 2 of 6 (and once in the full run) against 0 of 6 on default
  settings: Jauffre stood on MQ04JauffreAccompanyMartin with a path the engine called complete, at
  the same spot each time, 2,220 from the marker he had just been moved to. Reading: a path built in
  the frame after a cross-cell move is built before the new area's navmesh is in. Cost, frames
  uncapped: prison cell about 780 frames/s against 370-590, battlefield about 400 against 245.

Neither is safe to ship to players for a fault they do not have at 1x; the cap now lives in the harness's
`FAST_INI` (above).

### The pathfinder deadlock (one of the "job-list hang" shapes)

Capture of 2026-11-29 (temp/crash/hang_1129_172017.txt), the same shape as worklog row 535:
- One job worker is in the path manager's per-frame pass `0x11d7150 -> 0x11d91b0 -> 0x11da110`.
  `0x11da110` takes the results lock (server +8) and, holding it, drops last frame's collected jobs;
  a job whose count reaches zero is destroyed (`0x11db150`), and that destructor waits for the job's
  tasklet to stop running (`0xcff440`, a `Sleep(0)` spin).
- All six path workers stand in `0x11d7cd0 -> 0x11d8d80 -> 0x1af7d0`: `0x11d8d80` posts a result and
  needs that same results lock.
- So the collector waits for a worker that waits for the collector. It is Bethesda's own lock order
  and exists at the default cap too (row 535 was at 50); what a run controls is how many requests are
  in flight when a cell change cancels them.

### Still open

- The pathfinder deadlock above is not fixed. Its jobs are destroyed through a virtual call under an
  inline lock, so there is no call site to move; seen twice (row 535, and once with the cap at 1000).
- A slower governor was tried first (hold the step while the queue is half full): the queue stayed
  shallow, but 93 holds in 13 cases broke a case's real-time tick budget. Removed.
- A cell change at 1x can still burst past 50; no such refusal has been measured in normal play.

## <a id="own-list-copies"></a>Own-list copies: load-time placement sees the authored package list

**Code:** `tes5_import/packages/own_copies.py`; `actor_wiring.npc_packages` / `own_list` put each copy on
the actor's PKID; `pipeline_records` emits it beside its original. Test: `tests/test_own_copies.py`.

**What both engines do at load (measured).** An off-screen actor starts where the first package on its OWN
list that holds at load would put it. Real Fallout 3 on the headless Fallout instance, fresh load, AI frozen at
once (`tai`): Red stands exactly on `xMS01RedLockedUp` (1312.00, 1240.74) in Germantown Police HQ, not in her
Big Town clinic where she is placed; the AntAgonizer and the Mechanist stand on their `MS02...Battle` markers.
Skyrim does the same with its PKID: with Red's PKID holding only her Big Town schedule, at the game-select prompt
she already stood exactly on the `BigTownTownHall` spot of `BigTownRedEat8x2` (the first entry that held at 8:00).
The FO3 decomp's `LowProcess::SetMobileObjectState` is NOT this: it replays MISSED Must Complete packages
(`PackageList::CollectEligiblePackages` collects only those), and `MS01RedLockedUp` has no Must Complete.

**Why our conversion diverged.** A package whose conditions read a quest or a quest-owned script variable is
quest-owned: it reaches the actor only through a `TES4Packages` alias and may never sit on an NPC's PKID (the
engine wedges at the main menu). Red's PKID kept only her schedule, Skyrim started her at her meal, her alias
jail Travel walked her out through Big Town, and within 5000 of `xMS01BigTown` the higher `MS01RedToBigTown`
took over; its OnPackageDone set MS01 80, so every new game announced "Big Trouble in Big Town".

**The fix.** Each quest-owned package an actor lists gets an unowned copy (`<EditorID>OwnList`, FormID
`derive_formid('PACK', (source FormID, 'OwnList'))`) in the same place of the actor's PKID: the one PACK converter
with ownership hidden (direct references for alias inputs, no QNAM, Once Per Day cleared as on the quest-gated
original). Converter-added gates (done latch, dialogue gate, conversation guards) are shared state, so a copy holds
exactly when its original does, and in play the alias stack, which outranks the PKID, runs the original. A force
greet is not copied (its Topic is patched after conversion by the original's FormID). A copy of a type other than
Find, Follow, Eat, Sleep, Wander or Travel (0, 1, 3, 4, 5, 6) is a hold: the original's conditions and schedule on a
Travel to the editor location, radius 0. Measured on the 29 actors where the two forms disagree, each from a fresh
FO3 load: the hold matched 16 (Uncle Roe and the Canterbury residents in Roe's house, Mabel, Martha, Butch, two
caravan brahmin), the full copy 6, both 2, neither 5. For a plugin with masters the owner is the real quest; when
it is not running the copy runs where the alias does not, as the package did in the source game.

<a id="own-copies-of-overridden-packages"></a>**A master package the plugin overrides gets its copy too.**
`plan_own_copies` plans a copy for every quest-owned package of the plugin's export an actor lists, overrides
of master packages included, so `pipeline_records.pack_records` writes the copy on the override branch as well.
It used to skip it, and the PKID then named a missing PACK, which loops the engine's load forever
([why](tes5_import_override.md#unresolvable-list-entry-loops)): Better Cities Full.esp had 92 such entries on 56
NPCs, 0 after (confirmed in game 2026-12-16).

**Blast radius.** No FormID moved (copies are new PACKs; only PKID lists change). Each game was started on the
Skyrim test instance through TESGameSelect, as a player starts it, and every persistent actor's position read
once the game had begun: for a build without copies, then twice for the build with them. Moves the two runs of
the same build disagree on are noise (actors mid-door, sandbox picks); a move counts only when both runs agree.

| Plugin | Copies | Actors | Noise | Real moves (with copies) | Start clock |
|---|---|---|---|---|---|
| Fallout3.esm | 1,139 | 1,835 | 19 | 25 (22) | 8:02 |
| Oblivion.esm | 1,757 | 1,977 | 42 | 43 (38) | 8:01 |
| FalloutNV.esm | 739 | 3,681 | 60 | 51 (5) | 23:02 |
| Nehrim.esm | 517 | 2,451 | 3 | 4 (3) | 8:02 |

- Fallout 3, against real FO3 on the headless Fallout instance: of the 22 copy moves, 18 now stand where real
  FO3 has them (Red in her cell, Machete, Dominic, Uncle Roe and Joe Porter in Roe's house, the Mechanist and
  the AntAgonizer, Princess, Zip, Sticky, Sammy, Forty, Mr. Brotch, Scribe Rothchild, Jericho, ...); Janet
  Rockwell, Diego and one protectron are in the right room but not on the spot (closer than before); Doctor Li is
  509 units off inside his 1,024-unit lab sandbox. The birth case (`fallout3_main` `cg00_birth`, MS01 80 not
  done) passes 3/3 from a new game.
- New Vegas, against real FNV at the same clock (23:02, Sunday): Ruby Nash (Vikki and Vance) and Marie Pappas
  (asleep at home) stand where the new build puts them; Carlitos is 500 units off in the same Vault 21 room; Manny
  Vargas is mid-patrol in both. Easy Pete starts on his porch chair (`EasyPeteChairRef`).
- Oblivion and Nehrim have no headless source-game instance. Every Oblivion move read follows its own authored
  package at 8:00: the Imperial Trading Company workers at work, Itius Hayn on his gate rounds, the Cloud Ruler
  Blades in the great hall, Dairihill at the steward's audience, Bruma's priests at morning worship, Jeelius in
  `MQ06JeeliusPrisoner`'s cell, the Fringe border guards at their wander center. Nehrim's 3 are within their own
  patrol or work areas (up to 1,353 units).
- Tested Oblivion quests: the full run on the 17:56 build with copies (main 94 of 95, the stop
  `mq16_to_temple_district` = the escort walk class seen since run 53b). SE06's open stops were A/B'd from their
  checkpoints against a scratch import of the same converter with copies switched off: `se06_kaneh_plans` (no
  conversation; Kaneh on her own `aaaCreatureExterior1500`) and `se06_enter_passage` (Kaneh never reaches
  XPCylarne01) fail identically on both, so neither comes from the copies.

<a id="measure-through-the-selector"></a>An earlier measurement without TESGameSelect in the instance read every
position during Skyrim's own cart opening (New Game had no game to start) and reported regressions such as Easy
Pete indoors that do not happen when the game is chosen; `test_instance build` now always links the selector.

<a id="start-clock"></a>**Compare start positions at the same clock.** Most actors start where their schedule
puts them, so a comparison is only valid when both games start at the same hour and weekday. A converted game
starts on Skyrim's clock (8:00, `GetDayOfWeek` 0), because `convert_GLOB` drops the engine globals; Fallout3.esm
starts on its own (`GameHour` 12, `GameDaysPassed` 5, so a Friday). For the matched-clock measurement, a
two-record FO3 `.esp` (GLOB `0x38` = 8.02, `0x39` = 7.33) was added to the headless Fallout instance. Placement
happens at load, so the hour must be the load hour: at 7.95, Father Clifford took his 6-8 Eat package.

**Tried and removed:** writing the start placement into the ESM (each actor re-placed at the end of its opening
Travel, judged offline). Skyrim's own load-time placement overrides the ACHR position, so Red still started at her
meal.
