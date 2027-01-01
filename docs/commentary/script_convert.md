# script_convert/ - TES4 script to Papyrus

**Code:** `script_convert/converter.py`, `tes5_import/base/constants.py`, `script_convert/tes5/blocks.py`, `tes5_import/record_types/actors.py`

## Contents

- [Papyrus / Script Conversion Notes](#papyrus-script-conversion-notes)
- [Language mapping basics](#language-mapping-basics)
- [Paired on/off commands — the asymmetric-map trap](#paired-onoff-commands-asymmetric-map)
- [Skyrim has GMST readers but no GMST writer (2026-07-31)](#skyrim-has-gmst-readers-but)
- [Silent mis-conversion — the unmarked loss](#silent-mis-conversion-unmarked-loss)
- [Event / timer conversion](#event-timer-conversion)
- [Magic / condition helpers](#magic-condition-helpers)
- [Reaching 100% compile (2026-07-28, 42 → 0 failures)](#reaching-100-compile)
- [A call reads its callee twice](#a-call-reads-its-callee-twice)
- [Syntax traps found via Nehrim (2026-07-20, 50.5% → 98.4% compile rate)](#syntax-traps)
- [OBSE constructs (Nehrim depends on these heavily)](#obse-constructs)
- [Scripts on placed references](#scripts-placed-references)
- [Actor promotion must follow the DECLARING type, not the "feels like an actor" test (2026-08-18)](#actor-promotion-must-follow-declaring)
- [StopQuest converts to Stop() — a "run bit" global does NOT work (2026-08-19)](#stopquest-converts-stop-run-bit)
- [The SCRO table outranks the script TEXT (2026-08-22)](#scro-table-outranks-script-text)
- [Zero-argument commands must be ROUTED or they survive undefined](#zero-argument-commands-must-be)
- [A raw FormID in a FORM-ARGUMENT slot is never a numeric literal](#raw-formid-form-argument-slot)
- [TES4's destroyed flag has no Papyrus READER — mirror it in a FormList (2026-08-27)](#tes4s-destroyed-flag-has-no)
- [Closing an Oblivion gate is the destroyed FLAG and nothing else (2026-08-27)](#closing-oblivion-gate-destroyed-flag)
- [Script conversion: known defects found during the parse-tree rewrite](#script-conversion-known-defects)
- [1. Cross-plugin script types are a BUILD-ORDER dependency (measured 2026-08-28)](#1-cross-plugin-script-types)
- [2. Shadowed command handlers in _emit_function (measured, pre-existing)](#2-shadowed-command-handlers-emitfunction)
- [3. Two latent scanner bugs — both FIXED in stage 3 (measured 2026-08-28)](#3-two-latent-scanner-bugs)
- [4. Authored typos in source scripts (measured, not our bug)](#4-authored-typos-source-scripts)
- [5. Divergent block scanners in the repair passes — FIXED in stage 4 (measured 2026-08-28)](#5-divergent-block-scanners-repair)
- [6. Two divergent boolean-function lists (measured 2026-08-28)](#6-two-divergent-boolean-function)
- [7. this → Self substitution leaked INTO string literals — FIXED by the tree emitter (2026-08-28)](#7-this-self-substitution-leaked)
- [8. A local variable named like a built-in was shadowed by the FUNCTION — FIXED by the tree emitter (2026-08-28)](#8-local-variable-named-like)
- [9. SetPos <axis>, <value> wrote the WRONG AXIS — FIXED (2026-08-28)](#9-setpos-axis-value-wrote)
- [10. GetLOS was listed as taking no arguments — FIXED (2026-08-28)](#10-getlos-was-listed-as)
- [11. Multi-button MessageBox degraded to a plain text box — FIXED (2026-08-28)](#11-multi-button-messagebox-degraded)
- [12. pms <shader>, <n> created a second, unbound property — FIXED (2026-08-28)](#12-pms-shader-n-created)
- [13. Twelve commands were treated as unknown by the node path — FIXED (2026-08-28)](#13-twelve-commands-were-treated)
- [14. GetDayOfWeek had two conversions and the worse one won — FIXED (2026-08-28)](#14-getdayofweek-had-two-conversions)
- [15. FUNCTION_MAP silently drops 20 entries — LATENT (2026-08-28)](#15-functionmap-silently-drops-20)
- [16. Two disagreeing lists of Bool-returning Papyrus names — FIXED (2026-08-28)](#16-two-disagreeing-lists-bool)
- [17. Type coercion guessed from emitted text — REPLACED (2026-08-28)](#17-type-coercion-guessed-from)
- [18. Operator precedence encoded twice, and the copies disagreed — LATENT (2026-08-29)](#18-operator-precedence-encoded-twice)
- [19. Activate drops its arguments when the caller passes nodes — LATENT (2026-08-29)](#19-activate-drops-its-arguments)
- [20. Feature flags scanned from raw source matched COMMENTS — FIXED (2026-08-29)](#20-feature-flags-scanned-from)
- [21. Set X to <literal> dropped when the block filter was unconvertible — FIXED](#21-set-x-literal-dropped)
- [22. If True where one && term had no equivalent — FIXED](#22-if-true-where-one)
- [23. Sentence spacing stripped from message text — FIXED](#23-sentence-spacing-stripped-from)
- [24. setDestroyed 0 and setDestroyed 1 both destroyed — FIXED](#24-setdestroyed-0-setdestroyed-1)
- [25. Three converter regressions in the parse-tree rewrite — FIXED](#25-three-converter-regressions-parse)
- [script_convert: measurements and failure modes](#scriptconvert-measurements-failure-modes)
- [7. Why it is this way — the failure modes to not repeat](#7-why-this-way-failure)
- [TES4 Script → Papyrus Conversion Plan](#tes4-script-papyrus-conversion-plan)
- [Scope](#scope)
- [Architecture](#architecture)
- [Step-by-Step Implementation Plan](#step-step-implementation-plan)
- [Conversion Quality Tiers](#conversion-quality-tiers)
- [Testing Strategy](#testing-strategy)
- [Known Limitations](#known-limitations)
- [Creation Kit Papyrus Compiler Contracts (2026-07-12)](#creation-kit-papyrus-compiler-contracts)
- [The command table: what a row is, and what it is not](#command-rows)
- [A neutralised command must be inert IN POSITION](#neutralised-command-inert-in-position)
- [Zero-argument reads need a `FUNCTION_MAP` entry to be seen at all](#zero-arg-reads-need-function-map)
- [Receiver and argument are not interchangeable](#receiver-and-argument-not-interchangeable)
- [An argument that looks ignorable usually is not](#argument-that-looks-ignorable)
- [Weather holds are RE-APPLICATION in TES4, a LOCK in Skyrim](#weather-holds-reapplication-vs-lock)
- [Commands whose Skyrim equivalent is a different SUBSYSTEM](#equivalent-in-a-different-subsystem)
- [Reads Skyrim genuinely cannot answer](#reads-skyrim-cannot-answer)
- [OBSE constructs with no shape to translate](#obse-constructs-no-shape-to-translate)
- [Commands that must NOT be promoted to `Actor`](#commands-that-must-not-promote)
- [Papyrus VALUE types, and why a global is one](#papyrus-value-types)
- [Command families matched by PREFIX](#command-prefix-families)
- [FO3/FNV commands that reach the compiler unrouted](#fnv-unrouted-commands)
- [An unmapped AV command silently became a READ](#unmapped-av-command-became-a-read)
- [FO3/FNV actor-value names](#fallout-actor-value-names)
- [A negative comparand is still a number](#negative-comparand)
- [A digit-leading member name swallowed its dot](#digit-leading-member-names)
- [`Kill` takes only the killer](#kill-takes-only-the-killer)
- [An inert read must never FIRE a guard](#an-inert-read-must-never-fire)
- [A ref tested against `1` is still a null test](#ref-compared-to-one)
- [A declaration can nest at ANY depth](#declarations-nest-at-any-depth)
- [Not every INFO needs a fragment — the dialogue stutter](#info-fragment-stutter)

## Papyrus / Script Conversion Notes
<a id="papyrus-script-conversion-notes"></a>

Linked from [CLAUDE.md](../../CLAUDE.md). TES4 script → Papyrus conversion
learnings. Implemented in `script_convert/`. For the original scope analysis and
record counts see [Script_Conversion_Plan.md](script_convert.md).

## Language mapping basics
<a id="language-mapping-basics"></a>

TES4 uses an imperative scripting language with event blocks (GameMode,
OnActivate, …). TES5 uses Papyrus, an object-oriented language.

- Variables become Properties: `short myVar` → `Int Property myVar Auto`
- Event blocks change: `begin OnActivate` → `Event OnActivate(ObjectReference akActionRef)`
- Functions change: `Message "text"` → `Debug.Notification("text")`
- TES4 `set x to y` → `x = y`
- Player reference: `player.` → `Game.GetPlayer().`
- No direct equivalent for: GetInCell (→IsInLocation), ShowMap, CloseOblivionGate, SetQuestObject
- TES4 attributes (Strength, etc.) have no Papyrus equivalent — reads are
  stubbed open and writes dropped, never aliased onto a look-alike actor value
  (see "Skyrim has NO attributes" below)
- Vanilla forms with no TES4 counterpart are reached via
  `Game.GetFormFromFile(0x..., "Skyrim.esm")` in TES4Polyfill (ActorTypeNPC
  keyword for GetIsCreature, GuardDialogueFaction for IsGuard,
  PlayerVampireQuestScript.VampireStatus for HasVampireFed) — no property
  binding needed.

**Vanilla Papyrus has more than the wikis suggest** — check the game's
`Data/Source/Scripts/*.psc` headers before declaring something unconvertible.
`Faction.SetReaction/ModReaction`, `Actor.GetCurrentPackage()` (→
GetIsCurrentPackage/GetCurrentAIPackage-vs-form),
`ObjectReference.PushActorAway` and
`ObjectReference.GetAnimationVariableBool("bAnimPlaying")` (→ IsAnimPlaying) all
exist and are used by the converter.

## Paired on/off commands — the asymmetric-map trap
<a id="paired-onoff-commands-asymmetric-map"></a>

**A `;NE:` (no-equivalent) comment on ONE HALF of a paired on/off command is a
latent soft-lock, not a cosmetic gap.** When the "on" half converts to a
state-changing call and the "off" half is a no-op, the actor can never return to
the original state. Audit the partner call before accepting either.

- **`SetAlert` is NATIVE in both games (`Actor.SetAlert(bool)`) — never
  approximate it with `DrawWeapon()`.** Oblivion's SetAlert sets the AI
  combat-READINESS flag; the engine clears it and it does NOT suppress dialogue.
  The old mapping sent `SetAlert 1`→`DrawWeapon()` while `SetAlert 0` was a
  silent no-op, so any actor alerted for a scripted ambush drew a weapon and
  NEVER stood down. CharacterGen alerts Uriel for the prison-cell ambush (stage
  15) and clears it at stages 17/24 to run the conversation — converted Uriel
  stood weapon-drawn, could not force-greet, and the intro SOFT-LOCKED with
  player controls disabled. 97 scripts across the game use SetAlert, most in
  talking scenes (MQ13/MQ14 Bruma, SE06 battle, MS13), not fights.

- **`ResetFallDamageTimer` (2026-07-31)** was a `;NE:` no-op with no "on" half
  at all, so a levitation/flight effect converted to a spell that dropped the
  player to their death. Skyrim keeps the console command (opcode 4404) but
  binds no Papyrus equivalent, and `fJumpFallHeightMin` has readers but no
  vanilla writer. It now calls `TES4Polyfill.SuppressFallDamage()`, and the
  converter **injects the paired `RestoreFallDamage()` into the teardown
  event** — synthesizing an `OnEffectFinish` when the script has none, so the
  suppression can never outlive the effect. The injection is a post-pass run
  after the synthesized `OnInit`/`OnUpdate` are appended, because TES4 does not
  order its blocks and the teardown event must already be in the output for the
  restore to land inside it. `SetGhost`/`SetInvulnerable` were rejected as the
  mechanism: both suppress ALL damage, so the scroll would grant temporary
  immortality — a worse defect than the one being fixed. The suppression itself
  is now a falling-damage perk, not DamageResist:
  [fall damage is a perk](#fall-damage-is-a-perk).

## ResetFallDamageTimer is a falling-damage perk window (2026-09-25, unconfirmed in game)
<a id="fall-damage-is-a-perk"></a>

**The old mechanism did nothing to falls.** `SuppressFallDamage` forced
`DamageResist` to 10000. Skyrim's falling damage is
`((height - fJumpFallHeightMin) * fJumpFallHeightMult) ^ fJumpFallHeightExponent * modifiers`,
where the only modifiers are perk entry points (UESP Skyrim:Damage). There is no
armor term, so the forced resistance left falls untouched and handed out an 80%
physical damage cut instead. The call also had no subject outside a magic
effect, so `SE02GatekeeperScript`'s every-tick `ResetFallDamageTimer` forced the
PLAYER's resistance. `TG11FallingExit`'s one-shot `Player.ResetFallDamageTimer`
did the same, permanently, because neither script has a teardown.

**The engine's own mechanism** is perk entry point 58, Mod Falling Damage. Vanilla
Cushioned uses it at ×0.5. Papyrus `AddPerk` works only on the player, and so
does a magic effect's PerkToApply: the CK wiki's Magic Effect page says the perk
is added "if and only if the target is the player", and a 2026-10-31 in-game probe
agreed (an NPC holding `TES3BrawlAbility` answered `HasPerk` 0 and took full
damage). Vanilla uses PerkToApply both ways: `NN01PerkEffect` (constant) and
`ghostExtraDamageEffect` (fire-and-forget). **So `ResetFallDamageTimer` on an NPC
does nothing to its falls;** the player's falls, the case `TG11FallingExit` and
`SE02GatekeeperScript` reach, are covered.

**Fix:** the importer writes `TES4NoFallDamagePerk` (entry point 58, Multiply
Value ×0, unconditioned like `TGSkeletonKeyPerk`), `TES4NoFallDamageEffect`
(Value Modifier Health at magnitude 0, PerkToApply, hidden in the UI), and the
spell `TES4NoFallDamage`: fire-and-forget, Self, 10 s. A dependent plugin adopts
its master's copy by EditorID. `ResetFallDamageTimer` converts to
`TES4Polyfill.SuppressFallDamage(<actor>, TES4NoFallDamage)`, which casts the
spell on the calling actor. A caller that polls every tick keeps renewing the
window, and a one-shot caller gets one fall's worth. A magic effect's teardown
still dispels the spell early through `RestoreFallDamage`.

The effect must NOT carry No Magnitude. The engine turns that into magnitude
1.0, so every cast healed 1 HP/s for 10 s, and an every-tick caller stacked
about 27 of them
([no-magnitude-forces-one](tes5_import_magic.md#no-magnitude-forces-one)).

## Skyrim has GMST readers but no GMST writer (2026-07-31)
<a id="skyrim-has-gmst-readers-but"></a>

`Game.GetGameSettingFloat/Int/String` are vanilla natives. **`Game.SetGameSetting*`
is SKSE-only and does NOT compile against the vanilla headers this pipeline
builds with** — verified directly against `papyrus.exe`: a script calling the
setter fails with "undefined function `SetGameSettingFloat`" on the same line
the getter resolves fine.

So OBSE's `SetNumericGameSetting` cannot convert literally. The settings that
have a per-actor equivalent go through `Actor.ForceActorValue` instead
(`_GMST_TO_ACTOR_VALUE` in `script_convert/converter.py`) — same observable
change, scoped to the actor rather than the world, which is what these scripts
actually want. Two rules fall out:

- **The READ must use the same channel as the WRITE.** These scripts all use the
  save/restore idiom ("remember the old value, set a new one, put it back"); if
  the getter still goes to the global GMST it reads back a number the write
  never changed, and the restore writes garbage. `GetGameSetting` is redirected
  to `GetActorValue` for exactly the settings in the table.
- **`fJumpHeightMax` does not exist in Skyrim** — only `fJumpHeightMin`.
  Confirmed against both Skyrim.esm's GMST records and the SkyrimSE.exe settings
  strings. A TES4 script that sets both is writing one real setting and one
  Oblivion had that Skyrim dropped; the second write is a harmless no-op.

Settings with no actor-value equivalent keep a `;TODO` marker — a call that
compiles and silently does nothing is the dangerous outcome, not the honest one.

## FO3/FNV script blocks
<a id="fo3fnv-script-blocks"></a>

**Code:** `script_convert/constants_falloutnv.py`

`assemble` looks a block type up in `BLOCK_MAP` and, on a miss, `continue`s --
dropping the block **body and all**, silently. Oblivion's vocabulary covers
Oblivion, so a FO3/FNV-only block type was pure data loss.

Measured over `export/FalloutNV.esm/SCPT.txt`: 2,581 scripts, **3,876 `begin`
blocks**, of which 183 are types Oblivion never emits.

| FO3/FNV block | blocks | Papyrus |
|---|---:|---|
| `saytodone` | 133 | a function, called from the topic's INFO End fragments ([saytodone](#saytodone)) |
| `oncombatend` | 26 | `OnCombatStateChanged`, guard `aeCombatState == 0` |
| `ondestructionstagechange` | 11 | `OnDestructionStageChanged(int, int)` |
| `ongrab` | 4 | `OnGrab()` |
| `onrelease` | 3 | `OnRelease()` |
| `onfire` | 3 | none -- FNV weapon-fire hook |
| `onopen` | 2 | `OnOpen(ObjectReference akActionRef)` |
| `onclose` | 1 | `OnClose(ObjectReference akActionRef)` |

Signatures are taken verbatim from
`references/SkyrimCKWiki_210522/skyrim/<Event>_-_ObjectReference.html`, never
invented. `oncombatend` reuses the existing `COMBAT_STATE_GUARDS` mechanism
that already merges `onalarm` and `onstartcombat` into the one event.

`onfire` has no Skyrim equivalent: its 3 blocks still reach the script as an
inert `;TODO:` rather than vanishing.

### `begin SayToDone`: the speaker's script runs as its line ends
<a id="saytodone"></a>

**Code:** `script_convert/say_to_done.py`, `assemble.events`,
`pipeline._info_end_fragment`, `pipeline.scan_say_topics`

FO3/FNV run a `begin SayToDone <topic>` block on the speaker's own script when
it finishes a line of that topic. Chains of NPC lines are built from it, the
Fallout 3 tutorial most of all: Dad's `CG01DadSpeech` lines open the playpen
gate (CG01 16) and start "Follow Dad" (CG01 80), and CG00 through CG04 hook 24
of their topics this way. Skyrim has no such event, so these blocks did
nothing.

A block now becomes `Function TES4_SayToDone_<topic>()` on its script. Every
INFO End fragment of the topic calls it after `LineEnded`:

```
  FALLOUT3_CG01DadSCRIPT TES4_Done0 = akSpeakerRef as FALLOUT3_CG01DadSCRIPT
  If TES4_Done0
    TES4_Done0.TES4_SayToDone_cg01dadspeech()
  EndIf
```

The cast is None for any speaker without that script, which is the "on the
speaker's own script" rule. The call comes after `LineEnded` so a follow-up
`SayTo` in the block does not wait on the finished line. A SayToDone topic
also counts as script-driven (`scan_say_topics`, shared with the importer's
VMAD writer), so its lines always have an End fragment. A block with no topic
runs after any SayTo (`Script::OnSayToDoneFunction`, FNV 0x005ca950: a null
form matches every topic), wherever the call is written, so it is hooked to
every script-driven topic (`scan_say_topic_fids`), not just the ones its own
script names. Fallout 3's Lucas Simms shows why: his hello line is said by the
`MS11LucasSayHelloTravel` package's OnBegin, his script's topic-less block
clears `talking` and runs `evp`, and `MS11LucasForceGreet` waits on
`talking <= 0`. Hooked only to the topics his script named, the block never
ran, so he said hello and never opened the conversation. Topic-less blocks:
Fallout3.esm 9 scripts, FalloutNV.esm 1, and every one only clears a
`talking` flag (Lucas's also runs `evp`), except FNV `L38Alarmwoman`, which re-says its
own topic as before. Counts: Fallout3.esm 3,095 calls on 331 topics (was 155
on 125), FalloutNV.esm 737 on 605 (was 133 on 123). Fallout 3's
`CG04StanleyAndySCRIPT` authors `begin SayToDone HELLO`, so every HELLO line
gets an End fragment with that one cast. Ported from the ThyMrMan fork
(`01162ca0d`).

A Say the engine drops never reaches its End, so the block waits for good.
Skyrim drops a Say issued while the actor is still speaking (see the Say-path
notes in TES4Polyfill.psc); FO3's Say cut in instead. Fallout 3 CG03 (run
fo3-53): once packages kept their authored hello flags
([tes5_import_package.md](tes5_import_package.md#fallout-behavior-flags)), Mr.
Brotch's HELLO "Yes?" (INFO 00030449) could be playing when stage 60's
`doTalk` reached `Say CG03BrotchSpeech`; the line was lost, `talking` stayed 1,
`question` stayed 0 and no G.O.A.T. question box ever opened. So a bare Say in
a poll whose script has a SayToDone block on that topic (or on none) becomes
`TES4Polyfill.SayUntilBegun`: SayLine, then up to `SAY_REASKS` (8) more asks
half a second apart until the line begins. Fragments and events keep the plain
Say (they must not block). Oblivion and Nehrim have no SayToDone, so no script
of theirs changes.

## A Bool against another number
<a id="a-bool-against-another-number"></a>

**Code:** `_as_number` / `_bool_literal_cmp` in `script_convert/emit/expr.py`

A source function that converts to a Papyrus Bool collapses `X == 1` to `X` and `X == 0` to
`!X`. Compared with any other number it was emitted as written, and Papyrus then casts the
NUMBER to Bool: `IsLocked() == 2` is `IsLocked() == True`. Fallout's `GetLocked` returns 0
open, 1 locked, 2 locked out or needing a key (`Script_GetLockedConditionFunction`, FNV
tesconditionfunctions.cpp:4676), and CG04Script's `CG04OverseersTerminalREF.getLocked == 2`
shows the "You are now locked out of the terminal" tutorial (CGTutorial 110). Once terminal
locks became real it fired the moment CG04 began, and the box sat over Amata's wake-up talk
(fo3 full2).

A real Bool against another number now reads as its 0/1 number, `(X as Int) == 2`, which is
false, as in the source. The first fix (12-10) applied that to `GetLocked` too, which made
every `== 2` test dead: the box stopped only because the check could no longer pass. The
two Fallout functions that answer 0 / 1 / 2 now convert to Int reads that report all three:

- `GetLocked` -> `TES4Polyfill.GetLocked`: a terminal answers through
  `TES4_Terminal.TES4GetLocked` in `GetTerminalAccessResult`'s order (FNV
  playercharacter.cpp:45304): no password note held and locked out (`TES4Failures`) or
  difficulty 5 is 2, otherwise locked is 1. A lock's own 2 is `MeetsMinimumLockLevel`,
  a lock broken by forcing (`SetLocked(false)` clears it), which Skyrim lacks: 0 / 1 there.
- `GetMapMarkerVisible` -> `TES4Polyfill.GetMapMarkerVisible`: 1 visible, 2 visible and
  `CanFastTravelToMarker()` (FNV `Script_GetMapMarkerVisibleConditionFunction`, 2 =
  `IsTravelLocation`).

Sites comparing with 2: `GetLocked` FO3 1 (CG04's lockout tutorial), FNV 5;
`GetMapMarkerVisible` FNV 5 (VMQ01's Nipton marker, NarratorScript x3, VDialogueEDE).

## Comparing an inert operand
<a id="comparing-an-inert-operand"></a>

**Code:** `_inert_note` / `_bool_literal_cmp` in `script_convert/emit/expr.py`

A command with no Papyrus equivalent yields `note()`'s inert `0`, which is
right in a VALUE position (`getdeadcount X + 3`) and wrong in a COMPARISON:
the authored test supplies its own literal, so `Target.isActor == 0` converts
to `0 == 0` — always true.

Nehrim's freeze and impact spells are the case in point. All six author

```
if (Target.isActor == 0) || (Target.getDead == 1) || (Target.isRidingHorse == 1)
    Return
endif
```

`isActor` has no Papyrus native, so the guard returned unconditionally and the
spell never fired — a silent kill that still compiled. Measured over the three
test plugins, 9 scripts hit this: `SpellEinfrieren10/15/18/100Prozent`,
`SpellEinschlag12/100Prozent`, `TrigZoneEMCStopHoldMusicSCRIPT` and two more.

The comparison therefore hands the note back instead of an answer, and the
term drops out of its `&&`/`||` chain exactly as a bare unknown operand does.
Dropping a term from an `&&` widens the guard and from an `||` narrows it;
inventing `0 == 0` instead decides it.

### An inert read must never FIRE a guard
<a id="an-inert-read-must-never-fire"></a>

Outside a chain the note used to stay inert (`0`), on the reasoning that a lone
`If <unknown> == 0` has no surviving term to carry the line, and handing the
note back would comment out the `If` itself.

That reasoning covers the LINE but not the LOGIC. `0` compared against the
author's own literal is still a decided answer, and half the time it decides
wrong in the dangerous direction:

| Authored | Emitted | Effect |
|---|---|---|
| `if <unknown> == 1` | `If (0 == 1)` | always false — body dead, **safe** |
| `if <unknown> == 0` | `If 0 == 0` | always TRUE — **guard gone** |

Nehrim's `Nexusplanet01SCN` was the clear case: `if GetIgnoreFriendlyHits == 0`
means "friendly hits are not ignored, so retaliate". The read was then
(wrongly) inert, so the guard became unconditional — the NPC force-combats the
player every time. It now maps to `IsIgnoringFriendlyHits()`.

The comparison therefore folds to the literal `false` when its operand went
inert, which keeps the `If` intact (no paren swallowing), keeps the `;NE:` note
on the line, and makes both directions fail SAFE. This matches what the `== 1`
half already did by accident.

Measured across all four plugins before the fix: **668 constant guards from a
neutralised read** — FalloutNV 538 in 377 files, Nehrim 92 in 39, Morroblivion
25 in 10, Oblivion 13 in 5. The dangerous `== 0` direction is 272 of FNV's and
32 of Nehrim's.

### When EVERY term drops

`DAMephalaUlfgarFactionScript` guards on
`(GetCrimeKnown 0 Player NivanDalviluRef == 1) || (GetCrimeKnown 1 ... == 1)`.
`GetCrimeKnown` has no Papyrus native, so both sides vanish and the chain has
nothing left. Falling back to `True` sets `BleakerCrime` on every frame — the
Bleaker's Way massacre quest treats the player as a known criminal from the
start. The fallback therefore follows the operator's own direction: `False`
for `||`, `True` for `&&`. Measured over the three test plugins, 32 scripts
emit the `||` fallback — 29 in Oblivion (the Mephala faction pair plus 27
`QF_*` quest scripts guarding on `GetCrimeKnown`) and 3 in Morroblivion;
Nehrim has none.

## Block type mapping
<a id="block-type-mapping"></a>

**Code:** `script_convert/blocks.py`

`BLOCK_MAP` is the vocabulary of what survives conversion: `assemble` looks the
block type up and, on a miss, drops the block body and all. The rationale that
used to sit as comments beside the table:

**`OnTrigger` is per-frame, not an edge.** TES4 `Begin OnTrigger` runs EVERY
FRAME an object is inside the volume -- Nehrim's Magieverbot (magic-ban)
scripts count 25 and 100 *executions* in it, which is only meaningful under
repeat semantics. Skyrim keeps the same three-way split (all three are distinct
engine events in SkyrimSE.exe): `OnTrigger` is sent repeatedly while inside,
`OnTriggerEnter`/`OnTriggerLeave` are the edges. Mapping `OnTrigger` ->
`OnTriggerEnter` froze every such state machine on its first state, which left
the Erothin bell latch stuck and re-ringing.

**`OnTriggerActor` / `OnTriggerMob`** differ from `OnTrigger` only in WHAT trips
them (any actor / any creature), not in edge-vs-repeat, so they take the
repeating event too. Skyrim has no actor-vs-creature split, so the filter is
left to the block body.

**`OnAlarm`** (actor noticed a crime/attack) has no Papyrus event; entering
combat/search via `OnCombatStateChanged` is the closest trigger. The block loop
adds an `aeCombatState` guard per block type so several block types merge
cleanly into the one event -- that is what `COMBAT_STATE_GUARDS` is for.

**The `scripteffect*` signatures are fixed by `ActiveMagicEffect.psc`** -- an
invented one fails to compile ("the parameter types of function oneffectstart
... do not match the parent script activemagiceffect").

**Block filters** (`begin OnEquip player`) restrict a block to one object;
Papyrus has no such filter, so the body is wrapped in a guard on the event
parameter that carries the filtered object. A block type absent from
`BLOCK_FILTER_PARAM` has no such parameter, so its filter is dropped with a
TODO.

## Block filter guards
<a id="block-filter-guards"></a>

**Code:** `block_filter_guard` in `script_convert/blocks.py`

`begin OnEquip player` fires the block ONLY when the player equips the item;
`begin OnPackageDone SomePkg` only when that package ends. Papyrus events carry
no filter, so the restriction becomes an `If` around the body testing the event
parameter that holds the filtered object. Without it the block runs for every
actor / container / package -- which is how an item's "you can't equip this"
message ended up firing for NPCs the moment they loaded in.

**A block type with no parameter naming an object cannot be guarded.**
MenuMode's argument is a menu ID and OnAlarm's a crime type, so neither is in
`BLOCK_FILTER_PARAM` and their filters are dropped.

**The comparison has to typecheck against the event parameter.** On an ACTOR
script `begin OnEquip SomePotion` filters the ITEM equipped, not the equipper --
but Skyrim's `OnEquipped` only hands us the actor, so there is nothing to test
the item against. Emitting the comparison anyway gives
`akActor == SomePotion`, which does not compile; the filter is lost instead.

**A property already bound at another type is not automatically a conflict.**
A `TES4_*` script type extends Actor/ObjectReference, so the comparison still
compiles and the existing binding is kept -- dropping the guard there ran
CGRenote's `begin onHit CGAssassin01Ref` bodies on EVERY hit, so any stray arrow
killed her and jumped CharacterGen's stages out of order. A base record likewise
compares to a `Form` parameter perfectly well, and the body converts BEFORE the
guard, so the property is normally already bound at its own narrow type.

Genuinely incomparable (bound as Faction/GlobalVariable, say) returns None: an
unguarded body is WRONG for every event the filter excluded, so the caller keeps
the body but does not execute it.

**`OnActivate` has no guard.** `Script::OnActivateFunction` reads the name after it and never compares it, in Oblivion
and FalloutNV, so `begin OnActivate Player` runs for every activator. OnHit, OnDeath, OnStartCombat, OnTrigger, OnEquip
and OnDrop do compare theirs.

<a id="block-type-guards"></a>
**Some block types need a guard with no filter at all** (`BLOCK_TYPE_GUARDS`),
because their Papyrus event fires more widely than the TES4 block did. The
blocks merged into `OnCombatStateChanged` each test their state. `OnTriggerActor`
fires in TES4 only for actors, but Skyrim's `OnTrigger`/`OnTriggerEnter` fire for
any object in the volume, so its body runs only when `akActionRef as Actor`.
Without it, Nehrim's nightmare cave-in (`TrigZoneACTOR01SCRIPT`,
`SchattenrufTrigZoneGeroellSoundACTOR01SCRIPT`) dropped its rocks and dust the
moment the cell loaded, set off by loose clutter settling at the zones' edges,
before Celebro walked into them.

`OnDrop` runs in TES4 when an item leaves its holder for the ground or another container, and not when
`RemoveItem` destroys it (Obsidian's note in FalloutNV `vSnowGlobeScript`, their issue 22563; Nehrim's
`Bombenscript01` tests `getContainer == 0` for the container case). `OnContainerChanged` also fires when the item is
given (no old container) or destroyed (no new container and no reference in the world), so the body runs only on
`akOldContainer && (akNewContainer || Self.GetParentCell())`. Nehrim's MQ05: Narel's answer adds the letter to the
player and removes his copy, and `MQ05BriefScript`'s drop block set stage 85 there and then, past the 80 his walk
to the hideout and greeting wait for.

<a id="onhitwith-ammo"></a>
**`OnHitWith <ammo>` is read off the shooter, not `akSource`.** For an arrow,
Skyrim's `OnHit` passes the BOW as `akSource` (CK wiki: "the Weapon, Spell,
Explosion, Ingredient, Potion, or Enchantment"), and `akProjectile` is None when
the target is an actor. So `akSource == SomeArrow` can never be true. An AMMO
filter instead becomes `TES4Polyfill.HitWithAmmo(akAggressor, SomeArrow)`: the
attacker is an actor with that ammo equipped (`Actor.IsEquipped`) and a bow (7)
or crossbow (12) in either hand (`GetEquippedItemType`). Both are vanilla
natives, so no SKSE is needed. The Shivering Isles Gatekeeper's eight
`OnHitWith SE02GKBoneArrowN` blocks never fired before this.

## Unknown commands must be inert
<a id="unknown-commands-must-be-inert"></a>

**Code:** `_is_known` / `emit_command` in `script_convert/emit/dispatch.py`

`_emit_mapped` renders a call under its **TES4** spelling when no row matches.
For a name Papyrus does not define that is an undefined function, and the
compiler rejects the whole script -- which then cascades, because one bad
script disables every script naming its type.

A name with no row, no handler and no prefix family therefore becomes a
`;TODO:` line instead of a call. The same rule already covered
`HANDLED_COMMANDS` (a handler-only command that fell past its handler); it now
covers genuinely unknown names too, which is what a non-TES4 source hits.

Measured over `export/FalloutNV.esm/SCPT.txt` -- 2,581 scripts, 3,876 `begin`
blocks -- **116 distinct unknown commands across 3,956 call sites**, none of
which has a Papyrus spelling. Highest-frequency, with their real equivalents:

| TES4 command | sites | Papyrus |
|---|---:|---|
| `setobjectivedisplayed` | 777 | `Quest.SetObjectiveDisplayed` |
| `setobjectivecompleted` | 404 | `Quest.SetObjectiveCompleted` |
| `setenemy` | 159 | `Faction.SetEnemy` |
| `setreputation` | 127 | none (FNV reputation) |
| `setquestdelay` | 110 | none (Papyrus has no poll delay) |
| `rewardxp` | 87 | `Game.AdvanceSkill` (approximate) |

Making the fallthrough inert is what lets those rows land incrementally: the
corpus compiles at every step instead of only once the last row is written.

The same holds for a FO3/FNV function read as a bare operand (`elseif
GetIsLockBroken == 1`): `resolve_name._unresolved` turns a name in
`FNV_FUNC_NAMES` (every Fallout condition function, generated with the CTDA
remap table) into an inert 0 with a `;NE:` note. The first version used only the
237 functions Skyrim's CONDITION table lacks, so a function both tables share
but Papyrus does not (`GetKillingBlowLimb`, `IsLimbGone`, `IsChild`) stayed an
undefined identifier. Fallout 3's `CG04OverseerOfficeDoorSCRIPT`, on Escape!'s
path, failed to compile on such a bare name. A name that reaches this point was
an undefined identifier before, so only scripts that did not compile change.

<a id="fallout3-compile-failures"></a>
### Fallout 3's last compile failures (and why they broke MQ01)

A script that fails to compile disables every script that names its type, and
the chain reaches far: `MQ11LDPrimeSCRIPT` failing broke `MQ11Script`, which
broke `MQ01SarahLyonsSCRIPT`, which broke `MQ01Script` -- so on leaving Vault
101 CG04's `setstage MQ01 10` hit an "invalid object" and the main quest never
started (measured on a fresh new game; a console `setstage MQ01 10` worked).
The 15 failures and their fixes, all 15,711 Fallout 3 scripts now compiling:

- Bare Fallout functions (Tenpenny, Dave, Dukov, Ted Strayer, MS13's Mesmetron,
  RobcoRobotScript): the full name set above.
- `IsLimbGone -1 || IsLimbGone 0 || ...`: the parser read `IsLimbGone - 1`
  (a tight negative first argument is taken only for the names in
  `parser._NEGATIVE_FIRST_ARG`, now including `islimbgone`), and the
  `GetDistance Player <= Player 500` rule (`expr._bare_comparand`: drop a
  redundant name before a comparand's number) also fired under `||`, turning
  each later unknown call into its argument -- `If 0 || 0 || 1 || 2 ...`, always
  true, so the robot never resurrected. The rule now applies under comparisons
  only.
- `tan fvar 1` (MQ11LDPrime): FO3's trig functions take an arc flag; 1 is the
  arc function (`commands.trig` -> `Math.atan`). OBSE's take one argument.
- `SCAOnActor Player` with no receiver (CitadelDoorToLab, TLExitDoor): the
  authored actor is the subject, not the door.
- `Playsound3D` in a quest script (MS18): a quest has no reference, so it plays
  at the player.
- `Dispel StealthBoy` (MQ04, MQ09): a potion, like an enchantment, has no Skyrim
  Spell to dispel; inert with a note (open: the Stealth Boy's effect is not
  ended).
- `GetPCSleepHours > 0` in a bare MenuMode block (MS10): the sleep idiom, like
  Oblivion's `isPCSleeping` (`constants.SLEEP_STATE_READS`).
- Two dialogue results with a stray DEL character: the lexer treats control
  characters as blanks.

## Silent mis-conversion — the unmarked loss
<a id="silent-mis-conversion-unmarked-loss"></a>

**A `;NE:`/`;TODO:` marker is the HEALTHY failure. The dangerous conversions are
the ones that emit a plausible call which compiles, runs, and does nothing.**
Audited output carries only 2 `;TODO:` markers across 18,566 scripts, so marker
counts measure honesty, not correctness — never treat a clean output scan as
evidence the conversion is complete.

### <a id="quoted-names-register-bare"></a>A quoted form name registers its property bare

**Code:** `script_convert/converter.py:_mark_topic_property`, `script_convert/commands.py` (`cast`, `dispel`)

TES4 lets any EditorID stand in quotes. The body and the property declaration drop them, but a command that
registers the raw argument filed the property as `"MQ07AranthealConversation"`, quotes included, and the importer
then found no record of that name and left it out of the VMAD: the script compiled and its topic read None
("cannot speak a None topic info"). Nehrim had 11 such scripts (ten topics in MQ07, MQ15, MQ20, MQ22 and MQ23, one
spell); Oblivion, Fallout 3 and New Vegas none. In game Arantheal never answered Arkt over the silver plate.

### <a id="script-type-property-binding"></a>When an attached script class may stand in for a property type

**Code:** `script_convert/resolve_name.py:script_type_binds`

A property naming a record is normally typed by the record's signature. Where
the record carries an attached script, the generated script class is the more
useful type — it exposes that script's variables for cross-script reads — but
the VM refuses to bind a script class to a BASE object, so `script_type_may_override`
gates it.

One exception is measured: a scripted world object (ACTI/LIGH) with exactly ONE
placed ref binds fine, because the property binder redirects the binding to that
ref, which is what actually carries the script instance. Without the exception
the base gate stripped cross-script variables off unique activators and
`SE01Metronome.weatherVAR` and the SE11 trigzone stopped compiling.

Inventory types (ARMO/WEAP/…) stay excluded even with a lone world placement:
their properties mean the BASE (AddItem/RemoveItem), never that placement.

Three places may give a property its record's script class: the body resolver
(`resolve_name._record`), `converter._record_property_type`, and the SCRO table
(`scro_refs.add_scro_ref`), which declares every record a script's SCRO list
names before the body is converted, and again before each quest stage. All three
ask this function. While the table did not, a scripted key, book, armour, weapon
or ingredient was declared with its script class unless a command of the body
re-typed it afterwards, and in a quest's fragment script a later stage's list
declared it again after one had. Oblivion.esm had 42 such properties in 20
generated scripts (18 armour, 13 books, 7 keys, 3 weapons, 1 ingredient), 17 of
them named by a statement such as `JulienneFanisVendorChest.AddItem(MS37FrostSalts, 5)`
in `TES4_QF_MS37.psc`; Knights.esp had 10 in one script.

### <a id="generated-script-types"></a>🔴 A generated script type is recognized by PREFIX, and the prefix is per-game

**`is_generated_script_type()` in `script_convert/constants.py` is the ONLY way
to ask "did this pipeline emit that class". Never test `startswith('TES4_')`.**

The prefix comes from `script_prefix()`, which is `current_namespace().upper()`
— `TES4_` for Oblivion/Nehrim but `FALLOUTNV_` for FalloutNV.esm. A generated
class is the carrier of the source script's variable table, so the prefix test
is what these passes key on:

| Site | Answers False → |
|---|---|
| `converter.remote_type_of` | `Owner.Var` member type unresolved; no `as Int` cast on a `GetValue()` |
| `assemble._specific` | script type stops winning type inference |
| `emit/expr._is_form` | form-vs-number pun undetected |
| `blocks._rebind_existing` | two script classes compared directly |
| `constants.wants_placed_reference` | VMAD binds the BASE, property reads None |
| `commands._as_actor` | missing `as Actor` cast |

13 sites hardcoded `'TES4_'`. Under the FalloutNV namespace every one answered
False and **67 FalloutNV scripts stopped compiling** — `Float cannot be assigned
to Int` (the `remote_type_of` family), `field or property not found`, and
`you can't compare type X with type Y`. Oblivion was unaffected throughout,
which is exactly how a namespace-scoped regression hides.

`TES4_SecondsPassed`, `TES4_LastTick`, `TES4_pendingRelock`, `TES4_MsgButton`
and friends are generated LOCAL VARIABLE names, not script classes. They are
internal to one emitted script and never namespaced — leave them alone.

#### <a id="stem-a-script-type-via-script-edid-for"></a>Stem a script type with `_script_edid_for`, never by slicing

A longer prefix makes names truncate that never truncated before.
`GomorrahCasinoEnterTriggerScript` fits under `TES4_` (37 chars) but not under
`FALLOUTNV_`, so it becomes `FALLOUTNV_GomorrahCasinoEnterTrig_B9F2`. Slicing
the prefix off yields `gomorrahcasinoentertrig_b9f2`, which matches no
EditorID in `script_all_vars`.

`generated_script_stem()` is the plain slice and is only safe when the caller
does not need to hit `script_all_vars`. `_script_edid_for()` falls back to a
reverse map built from `papyrus_script_name(edid)`, so it recovers the real
EditorID through the truncation hash. **Any lookup keyed by script EditorID
must use it.** `_owning_scripts` and `_dangling_cross_script_target` both
sliced, so under FalloutNV their owner silently read as "unresolved" — which
in the dangling check means "don't fire", letting a genuinely bad cross-script
access through to the compiler.

#### <a id="dangling-cross-script-read"></a>A dangling cross-script access is AUTHORED, not a conversion bug

`GomorrahHotelDoorScript` writes `GomorrahCasinoEnterTriggerREF.Follower1`,
but that script declares only `Companion1REF`/`Companion2REF` — `Follower1` is
a variable of the CALLING script that the author also used as if it were the
target's. TES4 silently ignored the write; Papyrus rejects it at compile time.
The same area's `NVCCPlayerStorageActivatorScript` carries
`showWarning "Add Lily's ref ID to GomorrahCasinoEnterTriggerScript"`, so this
corner shipped unfinished.

`_dangling_cross_script_target` exists to convert these to a `;NE:` marker
rather than emit an access that cannot compile. It fires ONLY when the owner
resolves to a script whose variable table is KNOWN and lacks the name — an
unresolved owner is left alone, so it never suppresses a legitimate access.

### 🔴 An `as Actor` cast on a non-actor INVERTS every guard around it (2026-08-09)

**`(Self as Actor)` on an ObjectReference is `None` at runtime — and Papyrus
does not stop there. It aborts the call and substitutes `0` for the result**,
so a distance test built on it silently flips to always-true.

`MS48OblivionGateScript` rides on an ACTI (the Oblivion gate). TES4:

```
if getdistance player < 8000
    if MQ00.nearOblivionGate == 0 && getdistance player < 1000
        forceweather OblivionStormTamriel 1
```

emitted as `If (Self as Actor).GetDistance(Player) < 1000`. The gate is not an
actor, so the cast is None, the call aborts, the comparison reads `0 < 1000`,
and the gate hammered `OblivionStormTamriel.ForceActive()` **every 0.1s** while
the player crossed into the Plane of Oblivion. Papyrus.0.log shows the
signature 34x in the two seconds before the CTD:

```
error: Cannot call getDistance() on a None object, aborting function call
warning: Assigning None to a non-object variable named "::temp5"
```

Cause: `_ACTOR_ONLY_FUNCTIONS` and `_OBJREF_SHARED_FUNCTIONS` deliberately
overlap — 14 entries are declared on BOTH Actor and ObjectReference. The
ref'd-receiver site in `converter.py` subtracts the shared set; the
**implicit-Self site did not**, so any bare call to an overlapping function on
a non-actor script got the cast. Blast radius before the fix: **383 calls in
101 scripts** (137 GetDistance, 115 GetItemCount, 115 AddItem, 11 RemoveItem,
4 RemoveAllItems, 1 SetAlpha).

Rule: **every site that consults `_ACTOR_ONLY_FUNCTIONS` must subtract
`_OBJREF_SHARED_FUNCTIONS`.** Note `saa`/`setactoralpha` are deliberately NOT
in the shared set — their documented `(Self as Actor).SetAlpha()` degradation
is intentional and must survive. Guarded by
`tests/test_script_converter.py::TestObjRefSharedFunctionsNeverCastToActor`,
which asserts the invariant across the whole overlap, not just GetDistance.

This is the archetypal silent mis-conversion: it compiles, it is plausible, and
it does the opposite of the original.

### The two stages build DIFFERENT CrossRefGraphs (2026-07-31)

A conversion decision that depends on the graph can come out **differently in
the script stage than in the import stage**, because they do not share a graph:

| Stage | Writes | Builds its graph via |
|---|---|---|
| `--scripts-only` | the `.psc` / `.pex` | `CrossRefGraph.load_from_export()` (the parallel scan) |
| `--import-only` | the **VMAD property bindings** | hand-rolled loop over `all_records` in `import_main` |

`_resolve_props` re-runs the *whole converter* over the source to learn which
properties to bind. If the import's hand-built graph is missing a field the
scan collects, the converter takes a different branch there — and you get a
`.psc` that reads properties the VMAD never declares. They are `None` at
runtime: **as dead as whatever they replaced, while looking fixed in the
source.**

Found via R9-1 (`GetCurrentAIPackage`): the new `pack_type`/`actor_packages`
indexes existed only in the scan, so `TES4_MG17Script.psc` referenced six
`Package` properties and its VMAD declared 25 properties, none of them packages.

**Rule: anything added to `_scan_record_lines` must be mirrored into
`import_main`'s hand-built graph.** Verify with `tools/script/vmad_probe.py <esm>
<script> --props` — compare the bound set against the `.psc` declarations, and
never assume a correct-looking `.psc` means the binding happened.

### <a id="extends-inference"></a>`extends` must be a base type EVERY attaching record can bind (2026-07-31)

The quietest failure in the pipeline so far. Papyrus binds a script to a form
only when the declared base type matches; a mismatch is rejected outright and
**nothing in the script runs** — no events, no poll, no properties:

```
error: Unable to bind script TES4_GoblinHeadScript to (1A08564B)
       because their base types do not match
```

It is invisible to every static check. `Actor extends ObjectReference`, so an
`extends Actor` script on a WEAP/ACTI/CONT/DOOR still **compiles cleanly** —
all 15,959 compiles passed while 67 scripts were dead in-game. The only place
it shows up is the Papyrus log.

Two independent sources of a wrong base type, both fixed in round 7 of the
quest-script audit ([quest_script_conversion.md](../audits/quest_script_conversion.md), R7-1):

* **`_infer_extends` overriding a correct answer.** `get_extends_class` derives
  the type from the attaching record's signature and is right; the bare-call
  pre-scan then upgraded 88 non-actor scripts to `Actor`. Its function set
  shared 14 entries with `_OBJREF_SHARED_FUNCTIONS` (`GetDistance` alone hit
  101 scripts), it matched inside comments and string literals, it matched
  locals *named* like functions, and it matched actor-only calls inside
  `OnEquipped`-style events whose subject is the passed-in actor, not the item.
* **A script shared between an actor and a non-actor record.**
  `NoActivationScript` sits on both a DOOR and an NPC_. The scan returned on
  the first actor attachment, so every DOOR copy was unbound — and its empty
  `OnActivate`, which exists purely to *consume* the activation, never ran.
  The base type must now be one all attachments can bind.
* **A genuinely Actor-only call on a script that also sits on a non-actor**
  (2026-12-11). Fallout 3's `MQ09HoldingCellPresIntercomScript` sits on a CREA
  and a talking activator; its bare `Look Player` made `_infer_extends` upgrade
  it to `Actor`, and the TACT copy never bound. The pre-scan now runs only when
  no attaching record is a known non-actor (`ScriptContext.on_object`, set in
  `pipeline.primed_converter`); the call is then cast, `(Self as Actor)`, which
  is None on the non-actor copy. FO3: 3 scripts change; 0 FO3 bind errors after.

Rules that follow:

* **Never widen `extends` for convenience.** It is not a cosmetic type change;
  it decides whether the script exists at runtime.
* **`_ACTOR_ONLY_FUNCTIONS` is not a sound test for "is this an actor".** It
  lists methods `ObjectReference` also declares — that is why
  `_OBJREF_SHARED_FUNCTIONS` exists (see also R3-5's `PlaceAtMe` trap). Any
  new consumer of it must subtract that set.
* **Read the Papyrus log for bind errors after a script-side change.**
  `grep -c "Unable to bind script"` is a one-line health check that no amount
  of compiling or record inspection replaces.

### GameHour is FLOAT — never truncate a global read (2026-07-28)

`GameHour` is FormID `0x00000038` in **both** games, and Skyrim declares it
**float** (`GLOB.FNAM=102`), so `GetValue()` returns fractional hours — 23.9847,
not 23. Oblivion mislabels it `short` in its own GLOB record but the engine still
reports the fraction, which is why the bell/chime idiom works there:

```
if ( GameHour >= 23.98 ) || ( GameHour <= 0.02 )   ; the top of the hour
```

Emitting `GameHour.GetValue() as Int` truncated that, and every such window
collapsed into an **always-true whole-hour test** (`23 >= 23.98` is false, but
`0 <= 0.02` is true for all of hour 0). The guarded body then ran every frame:
the Erodans-Kapelle chapel bell and Oblivion's `BellTowerScript` rang
continuously instead of once on the hour. 157 comparisons across 7 scripts in
both plugins.

- `_global_read()` decides the cast from the GLOB's real `FNAM.Type` (now carried
  by `CrossRefGraph.global_types`), plus an explicit `_FRACTIONAL_ENGINE_GLOBALS`
  set for engine globals Oblivion mislabels. `TimeScale` really is short
  (Skyrim `FNAM=115`) — do NOT add it.
- Assignments into Int variables still get their cast from
  `_coerce_float_to_int` (`GetValue` is in `_FLOAT_RETURNING_FUNCS`), so
  `currenthour = GameHour` remains correct.
- **General rule: a blanket cast on a global read is a silent behaviour change.**
  Type the cast from the record, not from the call site.

### The chime latch is REAL seconds vs a GAME-hour window (2026-07-30)

The `as Int` fix above was necessary but **not sufficient** — the bell still rang
on repeat in Nehrim. The guard was fixed; the *latch* was not.

The idiom is a one-shot latch. The GameHour window sets `soundplaying = 1`, and a
countdown holds the latch until it passes a negative sentinel:

```
if ( soundplaying == 1 )
    set timer to ( timer - GetSecondsPassed )
    if ( timer <= -5 )              ; REAL seconds
        set soundplaying to 0
```

The window is measured in **game hours**; the sentinel in **real seconds**. The
two only stay in step at the TimeScale the author used:

| TimeScale | 1 game hour | 0.04gh window | 5s latch | rings/hour |
|---|---|---|---|---|
| 30 (Oblivion) | 120s | **4.8s** | outlasts it | 1 ✓ |
| 10 (**Nehrim**) | 360s | **14.4s** | expires 2× *inside* the window | 3 ✗ |
| 5 | 720s | 28.8s | expires 5× inside | 6 ✗ |

Nehrim ships `TimeScale = 10` (GLOB `0x3A`; Oblivion ships 30), so the latch
clears while `GameHour` is *still* inside the window and immediately re-fires.
**This is not a Papyrus artifact** — Oblivion's own interpreter rings 3× per hour
at TimeScale 10. The scripts were only ever correct at the author's TimeScale.

- `_scaled_debounce_seconds()` widens the sentinel to `window * 1.25` whenever
  the authored value no longer outlasts the window, and **returns it untouched
  when it already does** — so TimeScale-30 output is byte-identical (verified:
  `TES4_BellTowerScript.psc` diffs clean, 0 Oblivion scripts widened).
- Gated on `_uses_hour_window` (the `GameHour >= X.98` idiom) so ordinary timers
  keep their authored durations; `_LATCH_EXPIRY_RE` only matches a `<= -N`
  sentinel, never `<= 0` or a `>=` test.
- `CrossRefGraph.global_values` now carries GLOB `FLTV` values, so the converter
  can read the plugin's *own* TimeScale rather than assuming 30.
- Measured with `temp/bell_sim.py`: Nehrim 3.0 -> 1.0 rings/game-hour, Oblivion
  unchanged at 1.0.
- **General rule: a TES4 constant in real seconds that gates on game time is
  only valid at the author's TimeScale.** Scale it, don't copy it.
- **This was NOT the cause of the reported "bells on infinite repeat."** It is a
  real defect and the fix stands, but the chapel bell had a separate cause — see
  the next section. Do not re-litigate the latch when a bell repeats.

### `Begin OnTrigger` is PER-FRAME, not on-entry (2026-07-30)

The chapel bell that "tolls ~12 times, breaks briefly, then tolls again forever"
is **not** `SoundZoneKapelleGlockenScript` at all, and not a sound-record loop
(`SNDX.Flags=0`, emitted `LNAM=00000000` — verified in the built ESM).

Two facts have to land together:

1. **`fx\nehrim\kapelleglocke.wav` is 15.46 s long and contains a full peal of
   ~12 tolls.** "12 tolls" is ONE `Play()` call, not twelve. Measure the asset
   before treating a count of anything as a loop count.
2. The bell is rung by nine `Magieverbot*` (magic-ban) scripts, not the chapel
   script — `AAKapelleGlocken` is referenced by **10** Nehrim scripts. It is an
   *alarm* bell for casting inside Erothin's no-magic zone.

Those scripts are `Begin OnTrigger Player` blocks, and **TES4 runs an
`OnTrigger` block every frame the object is inside the volume.** The block's own
code proves it: it counts `frame >= 25` and `frame >= 100` *executions* as a
cooldown. Converting it to Papyrus `OnTriggerEnter` — which fires once, on entry
— froze the state machine on `counter == 1`, so the 100-frame cooldown never
ran and the alarm re-fired on every re-evaluation.

- Skyrim keeps the same three-way split, and all three are distinct engine
  events (`OnTrigger`, `OnTriggerEnter`, `OnTriggerLeave` each appear once,
  NUL-terminated, in `SkyrimSE.exe`). `ObjectReference.psc` documents
  `OnTrigger` as "a trigger is tripped" versus "volume is entered/left".
- `TES4_BLOCK_MAP` now sends `ontrigger`, `ontriggeractor` and `ontriggermob`
  to `Event OnTrigger`. The latter two differ only in *what* trips them, not in
  edge-vs-repeat; Skyrim has no actor/creature split, so that filter stays in
  the body.
- Scope: **504 blocks** (Nehrim 317, Oblivion 187); 79 of them keep a
  per-execution counter and were therefore hard-frozen. Verified no script
  declares two blocks that would now collide into a duplicate `Event OnTrigger`
  (0 in both plugins), and both plugins compile clean.
- **General rule: check whether a TES4 block is edge-triggered or per-frame
  before picking the Papyrus event.** A body that counts its own executions is
  proof of per-frame.
- This is a real defect and the fix stands, but it was **not** the cause of the
  looping chapel bell either. See below.

#### …but the ENTRY frame still has to fire — emit BOTH (2026-08-05, in-game confirmed)

Keeping the body on `OnTrigger` is right, but it is not sufficient: **Skyrim does
not deliver `OnTrigger` for a fast crossing**, which is exactly what walking over
a tripwire or a pressure plate is. Stepping on the Vilverin plate did nothing at
all — the body never ran once.

The vanilla census is unanimous and settles it: `Tripwire.pex`,
`PressurePlate.pex`, `TrapTriggerBase.pex` and `TrapTriggerHinge.pex` **all**
define `OnTriggerEnter`, and vanilla's own `Tripwire` does **not** define
`OnTrigger` at all. (Read them with `skyrim_assets.get_asset_bytes('scripts/
<Name>.pex')` and grep the string table for `On*` — the .psc sources are not
shipped.)

So a converted `begin OnTrigger` block now emits **both** events: the body stays
in `Event OnTrigger` (repeat semantics preserved, Magieverbot counters still
work) and a generated `Event OnTriggerEnter` delegates to it for the crossing
frame:

```papyrus
Event OnTriggerEnter(ObjectReference akActionRef)
  OnTrigger(akActionRef)
EndEvent
```

- Scope: **187 Oblivion scripts**. Skipped when the script authors its own
  `OnTriggerEnter` block (Papyrus allows one definition per event; 0 Oblivion
  scripts do, but a third-party plugin may).
- **Do not "simplify" this back to a single event.** Remapping to
  `OnTriggerEnter` alone re-freezes the per-frame counters above; leaving it on
  `OnTrigger` alone means trap triggers never fire. Both are required.

<a id="bare-state-reads"></a>**Bare names read from the script's state** (`resolve_name.py`, `_CONTEXT_READINGS`):

- `GetCurrentTime`/`GameHour` keep the fraction. The bell scripts bracket the top of each hour with a +-0.02
  window; cut to a whole hour the test is always true, and the Erodans-Kapelle bell (and Oblivion's
  `BellTowerScript`) rang without end.
- A sleep read inside a sleep-idiom MenuMode body is the script-managed flag. Elsewhere Oblivion never ran a script
  while the player slept, so the raw `GetSleepState()` keeps the same truth.
- `GetDisabled` and `GetDestroyed` go through the polyfill. Oblivion keeps two independent bits, and closing a gate
  sets only destroyed. `GetCurrentDestructionStage()` is 0 for every converted record (no DEST is written): read
  that way, MS48's Kvatch gate never set stage 50 and the quest stopped at 10.
- `GetContainer` is the actor of an equip event. Papyrus cannot walk from an item to its container, so elsewhere it
  is None; a comparison is answered on the BinOp before this read.

<a id="one-trigger-at-a-time"></a>**One OnTrigger at a time (2026-09-25, confirmed
in game).** TES4 finished each frame's `OnTrigger` before the next frame's began.
Papyrus gives every event its own thread, and a thread waiting on a game call
lets the next event in. So a one-time block whose `set doOnce to 1` comes after
a slow call ran once for EVERY overlapping event. Nehrim's
`StartCelleAufzugTriggerZone01Script` (the intro lift) hit this: its
`Autosave` + `DoOnce` block made about 7 saves in 2 seconds (counted from
TESRuntime's `journal: saved` line, which logs once per game save). The result
was a multi-second stutter as the lift started. The body now lives in
`Function TES4_OnTriggerBody`, and the event skips while a `TES4_TriggerBusy`
flag is set. It is a function so that a TES4 `return` inside the body still
clears the flag. After the fix, the same run made one autosave.

<a id="a-trigger-body-has-its-own-clock"></a>**A trigger body has its own clock (2026-12-25).**

**Code:** `script_convert/trigger_events.py` (`clocked`, `restart_on_entry`), `resolve_name.py` (`_elapsed_seconds`).

`GetSecondsPassed` inside `Begin OnTrigger` used to read the poll's `TES4_SecondsPassed`, or a bare 0.1 in a
script with no poll. Both are the length of a POLL pass, but the body runs once per Skyrim `OnTrigger` event, which
comes at its own rate. Nehrim's `MQ34TriggerHerz01SCN` (`Set Timer to Timer + GetSecondsPassed` in the trigger, the
speeches in GameMode) gained 1.6 in 66 game seconds in a test run, so Arantheal's speech of about 100 seconds took
3650. The body now measures the time since it last ran for an actor its block's filter admits, and a gap over 1 s
goes through `WorldSeconds` like a late poll pass
([a slow pass](#a-slow-pass-keeps-its-time)). The first run, and the first after an `OnTriggerEnter` (the script's own
one too), counts one TES4 frame, so time spent outside the box is not counted. In an unfiltered block all actors in the
box share the clock: TES4 added a frame's time once per actor.
Scripts that read it there: New Vegas 13, Nehrim 3, Oblivion, Knights and Fallout 3 none.

<a id="player-trigger-loop"></a>**A player-only trigger runs a loop, not the per-frame event
(2026-11-24, unconfirmed in game).** Skyrim sends `OnTrigger` every frame for EVERY
occupant, and each one is a new Papyrus stack even when the body returns at once.
Measured in Xedilian (SE03A chamber one): a static tapestry (`SEDungeonTapestryD01`,
REFR 000805C6) rests inside `SE03WaitingRoomExitTrigger`, and the player stands in
`SE03XedilianTriggerC1` while pressing a chamber button; in 27 minutes the VM made
2.17 million stacks and logged "Suspended stack count is over our warning threshold"
three times, starving every poll in the cell. So when every TES4 block feeding the
event is `begin OnTrigger player` (Oblivion 126 of 188 trigger blocks, Nehrim 257 of
359), the script handles no `OnTrigger` at all: `OnTriggerEnter` for the player runs
the body once per frame (`Utility.Wait(0.0)`) until `OnTriggerLeave` bumps
`TES4_PlayerInside` (or the trigger unloads). Per-frame counters such as Nehrim's
Magieverbot cooldowns keep counting frames. A script that authors its own
`OnTriggerEnter`/`OnTriggerLeave`, or mixes in an unfiltered trigger block, keeps the
per-frame event.
**REVERTED the same day (main-quest regression).** With the loop compiled into the four
chargen player triggers, `walk_marker_f` failed 3 of 3 (Baurus's stage-50 torch greeting
never came) where the per-frame form passed 3 of 3 on the same instance; later loop runs
passed 2 of 3 more, so the loop changed a race rather than breaking the greeting outright.
The cause of the regression was not proven. The per-frame form (`trigger_events.py`) is back,
and the Xedilian flood is open again.

<a id="watched-writes-wake-the-reader"></a>**An event that writes a variable another poll reads wakes
that poll (2026-11-24, unconfirmed in game).** TES4 ran every GameMode block once a frame,
so a state another script held for one frame was seen. A converted poll passes every
0.1 real seconds, so at any game speed above real time a shorter state is missed.
Measured in Xedilian (SE03A chamber one, the Mania Gnarl): `SE03GnarlScript` fades the
Gnarl when `SELewinRef.LewinGo == 2 && SESyndelRef.SyndelGo == 2 && SEGrommokRef.GrommokGo == 2`;
each flag is set in its actor's `OnPackageEnd`, and Lewin's goes on to 3 after one more
597-unit leg. All three stood at 2 for about 1.5 game seconds (0.07 real seconds at the
test pace) and the poll never saw it (stage 15 never came in about half the runs). The
cross-reference index now records, per script, every `Owner.var` its GameMode blocks
read (`cross_ref.gamemode_reads`); a script whose variable is read that way, by a poll
carried by ONE named quest or placed reference, wakes that carrier after each write in
an event block: `(Carrier as ReaderScript).RegisterForSingleUpdate(0.0)`. The carrier is
a property of the reader's script type. Writes inside the writer's own poll are left
alone.
**REVERTED the same day (suspected main-quest regression, not proven).** Three runs built with
the wake (3 of about 10) had a new silence after the Emperor's "You ... I've seen you ..." in
the chargen cell (32.7, 15.7, 19.7 game seconds; 2-3.6 before). The game ran at full test pace
through the 19.7 one (pace log 22-25x), so the Charactergen poll that ends the pause ran
late; it was not a machine stall. The wake is removed (`watched_reads.py` deleted); the Gnarl's
race is open again.

**Back, narrower (12-06), `script_convert/poll_wake.py`.** The chargen silence blamed above was
proven on 12-05 to be a late pass draining the stage-16 Say pre-charge (fixed by
[a-say-holds-its-timer](#a-say-holds-its-timer)), and the poll clock now counts real elapsed time capped
by game time, so an extra pass no longer speeds a timer. The wake now covers only a reader run by ONE
named placed reference (no quests), reading `Ref.var` / `Quest.var` in GameMode where the owner's
script declares `var`; each write of that variable outside the writer's own OnUpdate is followed by
`(Carrier as ReaderScript).RegisterForSingleUpdate(0.0)`. Oblivion.esm: 38 wakes in 19 scripts, none in
chargen; the only main-quest one is CPLog01Script (MQ15's rolling rock). Measured first: with the evp
window fixed, se03a_chamber1 still failed 1 of 3 at stage 12 with Grommok and Lewin at Go 2 and
Syndelius already on her Mania03 leg.

<a id="a-quest-poll-stands-aside-for-its-results"></a>**A quest's poll stands aside for its own results (2026-12-28).** `script_convert/stand_aside.py`.
SE05: the victim's "Please, no!" sets `SEHerdirRef.TargetRef`, and Herdir's GameMode, one frame later in TES4, copies it to
`SE05.HerdirTarget` and casts. SE05's own GameMode, every 5 s, clears `TargetRef` when `HerdirTarget` is in another cell than
the player, and until Herdir's pass that is still the victim before. Our polls are not one frame: the quest's check takes several
frames and Herdir's pass comes up to 0.1 s later. Traced in the running game: target Ma'zaddha, HerdirTarget Anya, her cell the
House of Dementia, the player's the Sacellum, CastSpell 1; the target was cleared, no torture came and he walked off. It needs the
last victim's cell still loaded, so a replay from a save passes (12 of 12) and one session with both victims fails (2 of 3 with the
quest polling every 0.1 s). A result of a quest that writes a variable of a placed reference which the reference's own GameMode
names and the quest's GameMode sets now first calls `TES4_StandAside`: it waits out a pass under way and holds off the next for 1 s.
Waking Herdir's poll instead left the quest's running pass free to clear the target after it. Of 1,281 result writes to a variable
their owner reads, 19 in Oblivion.esm qualify (18 on `SEHerdirRef.TargetRef`, 1 on `SE32HlovaldRethRef.CastSpell`), none in Nehrim
or Knights.

<a id="trap-damage"></a>
### Physical-trap damage: TES4's ENGINE read the script's variables (2026-08-09, in-game confirmed)

A converted swinging mace, swinging log, falling log or cave-in fired, swung
and connected — and dealt **zero damage**. Nothing in the TES4 script explains
it, because **the damage is not in the script**: Oblivion's engine dealt it.

When a Havok body on layer 14 (`OL_TRAP`) struck an actor, TES4 read three
magic variables off the striking object's script and applied
`fTrapDamage + fLevelledDamage × victimLevel` damage plus `fTrapPushBack`:

| TES4 script variable | Meaning |
|---|---|
| `fTrapDamage` | flat damage |
| `fLevelledDamage` | per-victim-level damage coefficient |
| `fTrapPushBack` | knockback impulse |
| `fTrapMinVelocity` | contact speed floor (NOT converted — see below) |
| `bTrapContinuous` | re-hit while in contact (NOT converted) |

The names are a **convention the engine keys on**, not ordinary locals — the
script body never assigns damage anywhere. `CTrapSwingMace01SCRIPT` sets
`fTrapDamage 20 / fLevelledDamage 1.5` on activation, which is exactly UESP's
documented "20 + 1.5 × level" for the swinging mace; the swinging log's 15 and
the falling logs' 30 match their scripts the same way. Census:
`fTrapDamage` appears in **226 Oblivion and 127 Nehrim** scripts.

**Skyrim keeps the detection but moves the damage into the script.** The
layer-14 contact still fires — it arrives as the `OnTrapHitStart` script event
— and vanilla answers it in `TrapHitBase.psc` with the native
`ObjectReference.ProcessTrapHit`. So the conversion mirrors vanilla's contract:
every converted `ObjectReference`/`Actor` script that DECLARES `fTrapDamage`
gets a synthesized handler.

```papyrus
Event OnTrapHitStart(ObjectReference akTarget, float afXVel, float afYVel, \
    float afZVel, float afXPos, float afYPos, float afZPos, int aeMaterial, \
    bool abInitialHit, int aeMotionType)
  Actor victim = akTarget as Actor
  If victim == None
    Return
  EndIf
  Float totalDamage = fTrapDamage + fLevelledDamage * victim.GetLevel()
  If totalDamage <= 0.0
    Return   ; not armed yet - TES4 variables start at 0
  EndIf
  akTarget.ProcessTrapHit(Self, totalDamage, fTrapPushBack, afXVel, afYVel, \
      afZVel, afXPos, afYPos, afZPos, aeMaterial, 0.0)
EndEvent
```

- **Read the variables LIVE, never bake the numbers in.** Doing so reproduces
  the whole authored lifecycle for free: the mace script leaves `fTrapDamage`
  at 0 while the trap is armed and held (so brushing it is harmless), sets 20
  on release, and drops it to 5 six seconds later. The `<= 0.0` guard is what
  makes the held phase safe, and it is why an un-triggered trap does nothing.
- Only `fLevelledDamage`/`fTrapPushBack` that the script actually declares are
  referenced; a script with `fTrapDamage` alone emits the flat term only.
- Scope: **64 Oblivion + 33 Nehrim** scripts (maces, swinging/falling logs,
  cave-ins, spike pits, blades, gas emitters).
- `fTrapMinVelocity` and `bTrapContinuous` are deliberately **not** converted.
  The event's velocity units are unverified, and gating on a wrong threshold
  silences all damage — the exact failure being fixed. `OnTrapHitStart` fires
  per contact-start rather than per frame, which already approximates the
  non-continuous case.
- The collision side needed no change: `_remap_world_filter` passes authored
  layer 14 straight through, and vanilla agrees — `trapmace01`'s striking mace
  head is layer 14 while its chain links are layer 10.
- **General rule: when a TES4 feature has no code behind it, suspect an engine
  convention keyed on variable names.** Grepping the script for "damage" finds
  nothing; the census of variable NAMES across all scripts is what exposes it.
- Pinned by `tests/test_script_converter.py::TestPhysicalTrapDamage` — including
  the two cases that would not compile if the emission were naive: a script
  declaring `fTrapDamage` alone must not reference the variables it lacks, and a
  Quest script must get no handler at all (`OnTrapHitStart` is an
  `ObjectReference` event).

### Engine globals must bind UNSHIFTED (2026-07-30) — the actual bell bug

**Root cause of the endlessly-looping chapel bell**, found in `Papyrus.0.log`
after two wrong theories (the TimeScale latch and `OnTrigger`, both above):

```
error: Property Gamehour on script TES4_SoundZoneKapelleGlockenScript
attached to (1A20DD0F) cannot be bound because <nullptr form> (1A000038)
is not the right type
error: Cannot call GetValue() on a None object, aborting function call
	[ (1A20DD0F)].TES4_SoundZoneKapelleGlockenScript.OnUpdate()
```

`convert_GLOB` deliberately drops the engine-owned globals (`GameHour`,
`TimeScale`, …) because Skyrim already ships them — and at the **same FormIDs
Oblivion uses** (`GameYear 0x35` … `TimeScale 0x3A`, verified in both GLOB
dumps). But the VMAD property binders still ran those FormIDs through the
load-order remap, producing `1A000038` — a form that does not exist. The
property bound to **None**, so `GameHour.GetValue()` returned **0.0 forever**,
which is permanently inside every `GameHour <= 0.02` hour-boundary window. The
bell re-fired on a continuous loop.

The `constants.py` comment claimed these references "are canonicalized to the
vanilla forms by script_convert (`_GLOBAL_CANONICAL`)". That was **false** —
`_GLOBAL_CANONICAL` only canonicalizes the *name*; nothing ever fixed the
FormID, and `_ENGINE_GLOBALS` had exactly one use (dropping the record). A
documented mechanism that does not exist in the source is worse than none.

- `constants.ENGINE_GLOBAL_FORMIDS` maps the six engine globals to their vanilla
  FormIDs. All three VMAD binders now bind them unshifted, exactly like Player
  (`0x14`): `object_scripts._resolve_props`,
  `dialog_converter._build_info_script_properties`, and
  `dialog_converter._collect_scro_properties` (the SCRO path shifted them too).
- Scope: **338 bindings** repaired (Nehrim 113, Oblivion 225); 0 remain shifted
  in either plugin.
- **Why "~12 chimes" is not a bug**: `fx\nehrim\kapelleglocke.wav` is a 15.46 s
  recording of exactly 12 evenly-spaced strikes (1.24 s apart, measured). Nehrim
  has only one bell asset and the script never counts hours — it plays the same
  12-strike file at every hour. That is vanilla Nehrim behaviour, not a
  conversion artifact. Making it strike the hour would be a redesign.
- **General rule: any FormID shared with the engine must skip the load-order
  remap.** Player was special-cased; the globals were not. When a property reads
  None in-game, check the Papyrus log for the binding error *first* — it names
  the exact FormID and costs one grep, versus days of modelling script logic.

### Synthesized records were unbound on object scripts (2026-07-31)

Same failure mode as the engine-globals bug above — a property binding to
**None** — from the opposite cause, and it survived that fix because it lives on
a different code path.

The converter mints properties for records that exist only in the OUTPUT:
`TES4Fame`, `TES4Infamy`, `TES4GoldFenced`, the crime realm list
`TES4CrimeFactions` (once `TES4CyrodiilCrimeFaction`), and the
`TES4Unlock_*` topic gates. `object_scripts._resolve_props` binds properties
through `resolve_property_formid()` → `xref.edid_to_formid`, which is built
**from the TES4 export** and therefore can never contain a synthesized record.
Every one silently resolved to nothing.

Only the **object-script** binder was affected: `dialog_converter` already
injects the same registry as `well_known_props`, so `QF_*`/`TIF_*` fragments
bound correctly — which is why a verification counting the 4,762 *dialogue*
bindings reported all-clear while every object script was broken.

- `synth_records.WELL_KNOWN_PROPERTIES` is the registry, imported directly by
  `object_scripts`. `_resolve_props` consults it before falling through to the
  EditorID lookup.
- Worst case found: `TGStolenGoodsScript`, the **Thieves Guild rank driver** —
  all ten of its gates read `TES4GoldFenced.GetValue()`, so a None property
  threw on the first tick and no TG rank ever advanced.
- **General rule: a record the importer synthesizes needs an explicit binding
  route in EVERY VMAD binder.** The export-derived EditorID map cannot see it.
- **The registry is a LOOKUP TABLE, never a payload.** Merging all ~1,880
  entries into every scripted INFO/QUST VMAD (`prop_vals.update(well_known_props)`)
  gave 4,985 of Morroblivion's 19,393 INFOs a ~70 KB VMAD and the chargen QUST
  72,989 bytes, bloated the ESM 633 MB -> 203 MB once removed, and made the engine
  log `Property <X> ... cannot be initialized because the script no longer
  contains that property`. Iterate the properties the generated `.psc` actually
  DECLARES and look each up (INFO: `_build_info_script_properties`; QUST:
  `_quest_well_known_refs`, which re-runs `convert_fragment` over the stage
  result scripts and needs the real `xref`, since `xref=None` aborts mid-line and
  silently under-collects).
  Check with `python tools/script/vmad_probe.py <esm> <script> --props` — a property the
  `.psc` declares but the probe does not list is unbound.

### <a id="object-script-binder"></a>How `object_scripts._resolve_props` binds a property

**Code:** `tes5_import/base/object_scripts.py` (`_collect_scpts`, `_resolve_props`).

- <a id="master-scpt-keying"></a>**Masters' scripts are indexed too, keyed on
  the master_export KEY.** A dependent plugin routinely attaches its master's
  scripts to its own records (33 of ElsweyrAnequina.esp's resolve only from the
  master), and a SCRI that misses the index gets no VMAD, silently. A master
  record's `FormID` field is in the master's own index space while every SCRI is
  in this plugin's, so keying on the raw field misses (or collides) whenever the
  master has a different master count. Masters go in first so an override wins.
- <a id="base-name-binds-placed-ref"></a>**A reference-typed property naming a
  BASE binds the base's one placed reference.** Oblivion resolves
  `ArenaMouth.Say ...` through the NPC_ EditorID; the VM refuses an
  NPC_/CREA/ACTI/LIGH base in a reference property and it reads None.
- <a id="engine-hardcoded-bindings"></a>**Engine-hardcoded forms bind to
  Skyrim's record, not our remapped copy.** `player.AddItem Gold001 200` must
  hand out Skyrim gold. The playable RACEs are not converted at all (actors are
  retargeted onto Skyrim's races), so a race property binds to the Skyrim race;
  otherwise the CK reports "pointing at an invalid object" (22 on
  DAHermaeusStaff/DABoethiaPortal alone).
- <a id="local-shadows-form"></a>**A script's own variable binds a same-named
  form only when the compiled script referenced that form (SCRO)** (2026-09-28,
  confirmed in game; the 70 newly bound UL references were not separately
  played). TES4
  compiles each name to one of two reference kinds: `SCRO` (a form) or `SCRV`
  (a local variable, by index). The same name can go either way: Unique
  Landscapes' `xulcvhSchalterScript0101` declares `ref xulcvhSchalter0102`, yet
  `xulcvhSchalter0102.playgroup` compiled to `SCRO=010C0F8F`, the placed switch.
  `xulrhChickenPickScript` declares `ref xulrhHenIdle`, and `playsound
  xulrhHenIdle` compiled to `SCRV=2`, the never-set local, so it played nothing.
  Binding by name alone filled the local with the SOUN of the same name, and 18
  chickens started a cluck every 0.1 s on the player: a feedback-like screech
  across the Rolling Hills farm. The export writes SCRO but not SCRV, so the
  test is "the resolved form is in this script's SCRO list". The binder used to
  read only the body's property table, which never lists a declared variable,
  so it also got the opposite case wrong: the SCRO-backed `xulcvhSchalter0102`
  stayed None and throwing one switch never moved its partner. Declared
  variables are now candidates too, both directions gated on SCRO. UL has 72
  same-named variables: 70 SCRO-backed references now bind, and the 2
  SCRV-backed chicken sounds no longer do.

### An early `return` killed the OnUpdate poll (2026-07-31)

TES4 `return` ends only **this frame's** `GameMode` pass; the script runs again
next frame. The converted `OnUpdate` is one-shot and self-rescheduling, so a
`Return` that falls past the trailing `RegisterForSingleUpdate` stops the script
**for the rest of the game**.

`if GetStage X < N / return` is a standard Oblivion early-out, so this was
widespread: **115 Returns across 96 scripts**, including quest drivers
(`MG01`/`MG02`/`MG05`/`MG06`/`MG08`/`MG12`/`MG17`/`MG18`, `MQ16Script`,
`MS04`/`MS09`/`MS14`). `MG05RockScript` fires one shock bolt per tick and uses
`return` to serialize six — it fired exactly one bolt, ever.

<a id="the-poll-is-armed-at-three-places"></a>The poll is armed at three places, each for a different reason (2026-08-16):

* **top of `OnUpdate`: `RegisterForSingleUpdate(5.0)` — abort insurance
  ONLY.** A runtime error mid-body aborts the event; without this the poll
  died for the rest of the game. 🛑 It must NOT be the real interval:
  `RegisterForSingleUpdate` counts from *now*, so a top arm at `interval`
  starts the next pass `interval` after this one **started**, and a pass whose
  body takes longer than that (MQ01Script's tutorial poll does ~15 latent
  natives per 0.1s tick) overlaps itself; each overlap slows the VM, and the
  pile grows without bound. Measured in game (Papyrus stack dump at the start
  of CharacterGen): **251 concurrent `TES4_MQ01Script.OnUpdate` stacks**, End
  fragments of 1–2s lines running 19–24s late, conversations with 10s+ gaps
  and repeated lines. That was the "excruciating" prison scene.
* **every TES4 `return` in the body**: `RegisterForSingleUpdate(<interval>)`
  spliced before `Return` (`_poll_return_prefix`), `Is3DLoaded()`-gated for
  object/actor scripts. A value-returning `Return <x>` (OBSE user function) is
  not touched; the `!IsRunning()` guard keeps the 5s insurance (a quest that
  is not running need not poll faster); the dialogue gate re-arms at 0.5s.
* **bottom of the body: `RegisterForSingleUpdate(<interval>)`** — the cadence,
  measured from the END of the pass, so passes never overlap.

### `begin MenuMode` — the BARE form is not the menu-ID form (2026-07-31)

The two spellings look alike and behave completely differently, and conflating
them costs real quest logic in one direction or a stage blowout in the other.

* **`begin MenuMode <id>`** fires only while that one menu is open (1014 =
  lockpicking, 1030 = class menu, 1002 = inventory). Skyrim has no per-menu
  hook, so these **must not run**: MQ01's id'd blocks `setstage MQ01 70`/`84`
  unconditionally, and merging them into the poll blew the tutorial's whole
  stage machine on the first tick, then hit stage 100's `stopquest MQ01`.
* **`begin MenuMode`** (bare) fires on *every* menu frame. Censused over
  Oblivion.esm, **not one of the 20 bare blocks is a menu-specific trigger** —
  they are all time-and-inventory bookkeeping that runs on the frames where
  GameMode does *not*, i.e. wait/sleep and the inventory screen. Several say so
  in their own comments (`ErthorScript`: *"contingency if player is
  waiting/resting"*; `SE02OrcCaptainScript` guards on `isTimePassing`).

Dropping the bare bodies deleted the **only** writer of two quest flags:
`MelisandeScript`'s `set MS40.cureready to 1` (so MS40's vampirism cure could
never be handed over) and `Dark09RetirementScript`'s `set GotFinger to 1`. Also
lost: the 7 innkeeper rent timers, 195 lines of SE37 item checks, and
`GandredhelScript`'s topic reveal.

The faithful conversion is to **merge a bare, non-sleep MenuMode body into the
GameMode poll** at its source position — in Oblivion the pair together covered
every frame, so one always-running pass reproduces the union rather than half of
it. `_has_gamemode` must account for it too, or a script whose only block is a
bare MenuMode (`SE42Script`, `DAOghmaInfiniumScript`) gets no loop at all.

Two exceptions keep their own routes: the `isPCSleeping` idiom becomes
`OnSleepStart`/`OnSleepStop`, and menu-ID blocks take the route below.

### <a id="menumode-with-a-menu-id"></a>`begin MenuMode <id>` → `OnMenuClose`

The blanket "menu-ID blocks stay commented" rule above cost a real quest. FNV's
`VCG01` — Doc Mitchell's opening — parks forever at stage 36:

* INFO `00104BF8` ("How'd I do?") ends with `SetStage VCG01 36`.
* Stage 36's entire body is `ShowRaceMenu` (the reflectron).
* Stage 37 is an empty placeholder: *"set when the player leaves menu mode"*.
* Stage 40 is `DocMitchellREF.SayTo player VCG01Intro` — Doc resuming.

Nothing in the quest data advances 36 → 40. The only writer is `VCG01SCRIPT`:

```
BEGIN menumode 1036
	if getstage VCG01 == 36
		setstage VCG01 40
	endif
END
```

Commented out, the race menu opens and Doc never speaks again.

SKSE is a required install, so `RegisterForMenu` / `OnMenuClose` are available
and a mapped id gets a **real listener**. TES4 ran the body every frame the menu
was up; the observable Skyrim moment is the close, so the body runs once there.
That is the right beat for both known 1036 users — FNV advances a stage *after*
the player is done, and Nehrim's `CharGenQuest` accumulates a "long in the
character designer" achievement timer.

**Menu-ID mapping**, `MENU_ID_NAMES` in `constants.py`. The menu-name string is
copied verbatim from `SkyrimSE.exe` (note the space in `RaceSex Menu`):

| TES4/FNV id | Skyrim menu | Evidence |
|---|---|---|
| 1036 | `RaceSex Menu` | FNV stage 36 calls `ShowRaceMenu`; Nehrim's block feeds `LongInCharacterDesigner` |

**The map holds only ids whose body is safe to run on a close**, which is why it
has one entry rather than the six the menu-name table would allow. 1014
(lockpicking) is the counter-example: MQ01Script's `begin MenuMode 1014` is
`setstage MQ01 70`, and firing that the first time the player closes *any*
lockpick still blows the tutorial through its stage machine — the same defect as
merging it into the GameMode poll, just later. An id earns a row only when its
bodies across the corpus are genuinely "the player finished with this menu"
logic. Everything unmapped keeps the comment treatment: converted so a hand-port
only has to supply the hook, but never executed.

Census of filtered blocks (`begin MenuMode <id>`) across the three plugins —
Nehrim 1008×49, 1012×2, 1007×2, 1036, 1044, 1033, 1039; FalloutNV 1001×15,
1012×3, 1056×2, 1008, 1009; Oblivion 1023×2, 1034×2, 1012, 1040, 1002, 1022,
1014, 1030. Nehrim's 1008×49 is one script's per-menu bookkeeping, not 49
triggers.

Before merging, check the bodies are safe on an ordinary frame. All 20 are
idempotent state machines gated by their own doonce/stage variables; a merged
body that reads a menu (`DAOghmaInfiniumScript`'s `getbuttonpressed`) is safe
because the read is consume-once (see the button-MessageBox section below):
until its own box has been shown and clicked it reads -1, so no branch
matches. Where a body is duplicated in both blocks (the `Publican*` rent
counter), running both in one pass still advances the hour once — the first
copy rewrites `renthour` to `GameHour`, so the second's
`(renthour + 1) < GameHour` is false.

### Button MessageBoxes become authored MESG records (2026-08-03)

TES4 builds every in-world choice menu as `MessageBox "text" "Btn1" "Btn2"`
plus a `GetButtonPressed` poll in GameMode. Skyrim has no dynamic boxes, so
for years both halves were stubbed — the box lost its buttons
(`Debug.MessageBox`) and the poll read a constant `-1` — which left ~289
menus dead across the plugins, including two that **soft-locked chargen**:
Oblivion's `CGSewerExitScript` ("Finished - Exit Sewers" is the dead
`button == 3` branch that sets MQ01 stage 88) and Morroblivion's
`mwCGCensusExitDootScript` (same shape, `fbmwChargen` stage 100).

The real conversion (`script_convert/message_menus.py` is the shared plan
both sides run):

* the **importer** writes one MESG per call site — EDID
  `TES4Msg_<Script>_<NN>`, DESC = text, one ITXT per trailing quoted string,
  DNAM bit 0 — and registers the EDIDs in `_WELL_KNOWN_PROPERTIES` so VMAD
  property binding resolves them;
* the **converter** emits `TES4_MsgButton = TES4_ShowMsg(TES4Msg_X_NN)` at
  the call site and `TES4_TakeMsgButton()` for `GetButtonPressed`.
  `TES4_ShowMsg` clears the state before `Show()` (TES4: displaying a box
  resets GetButtonPressed to -1), `Show()` parks its thread on the box, and
  the take helper returns the clicked index once, then -1 — TES4's own
  contract, which is what keeps `if button == N` polls from re-firing on a
  stale index.

Sites are matched by (text, buttons) content, not position — MenuMode merges
can reorder blocks. A `GetButtonPressed` in a script that never shows a
button box of its own (cross-script polling of TES4's global button state —
a handful of sites) still reads `-1`, explicitly dead rather than miswired.
Format specifiers inside a button-box's text (`"...%.0f Drakes?" cost "Yes"
"No"`) survive literally: MESG DESC is static text.

### A modal menu in a POLLED body must block the whole pass (2026-08-15)

`ShowBirthsignMenu` / `ShowClassMenu` convert to a `Message.Show()` chain
(`message_menus.build_chargen_menus`). TES4's chargen menus were modal to the
**entire GameMode pass**: the statement written after `ShowBirthsignMenu` did
not run until the player had chosen. Papyrus only parks *the thread that
called* `Show()`, so the poll's next tick — 0.1s later, on another thread —
re-enters the same body **while the menu is still open**.

A re-entrancy latch alone is not enough. The first form latched the menu but
let the latched-out pass **fall through to the authored tail**, which for
CharacterGen ran `setstage 44` mid-menu. Stage 44's fragment force-greets the
Emperor (`UrielSeptimRef.evp`) at a player still locked in the menu, so the
greet is evaluated and consumed with nobody able to receive it: the menu
closes onto an Emperor with nothing pending, and chargen soft-locks with the
player free-roaming mid-scene.

Verified live through the game bridge rather than by reading: driving
`setstage charactergen 43` advanced the stage to 44 **instantly** while
`TES4ChargenBirthsignChoice` was still 0 — the menu had not yet returned a
choice. That single readback is what separated this from the (superficially
identical) "menu shows twice" symptom the latch was originally added for.

So the emission is **context-dependent**:

* **Polled body** (`_current_event == 'Event OnUpdate()'`) — a latched-out
  pass `Return`s. The tick defers entirely; the pass that owns the menu runs
  the authored tail itself once `Show()` returns. Safe because the poll
  re-arms at the TOP of `OnUpdate`, so returning cannot kill the loop.
* **One-shot site** (quest-stage fragment, `OnActivate`) — keeps the
  fall-through `If !busy` form. Nothing repeating re-enters it, so the latch
  can only trip on a genuine race, and there a `Return` would **drop** the
  authored tail rather than defer it.

The general rule: when a converted call blocks, ask whether its caller
repeats. A `Return` is only correct where something will call again.

### <a id="chargen-menu-reopens-the-dialogue"></a>A chargen menu closes the dialogue it opened from; the partner must re-greet at once

**Code:** `commands.chargen_menu`, `TES4Polyfill.DialogueSpeaker`.

CharacterGen stage 87: Baurus's class-guess line ends, its End fragment sets
stage 87, the stage fragment opens the class menu, the player picks, and
Baurus restarts the conversation only after a long delay. The quest reads 87
meanwhile, and 88 (the completion stage, set only by the four `CGBaurusI`
INFOs) is unreachable until he does.

What the records say:

* Stage 87's TES4 result script is **only** `showclassmenu`. Everything the
  section above once credited to it (`MQ02.SetStage(10/20)`, the topic
  unlocks, the autosave) is stage **88**.
* Oblivion authored the re-greet itself: `CGBaurusToPlayerB` (`0001EC0F`) is a
  player-targeted Ambush gated `GetStage CharacterGen == 87`, beside
  `CGBaurusToPlayerA` gated `== 86`. TES4's modal menu sat over a dialogue that
  stayed open; ToPlayerB is the fallback for a player who left it.
* Skyrim's `Message.Show()` closes the dialogue menu. The CK wiki's ForceGreet
  procedure "completes after the actor says the line and exits dialogue", and
  the package stack is otherwise re-evaluated only **periodically** — so
  Baurus sits on the finished ToPlayerA until the engine's next evaluation,
  and only then runs ToPlayerB (`fAIForceGreetingTimer` = 3.0s after that).
  The birthsign path never showed this because stage 44's authored
  `UrielSeptimRef.evp` re-evaluates the Emperor the moment the menu closes.

The conversion supplies the evp TES4 did not need. `chargen_menu` captures
`TES4Polyfill.DialogueSpeaker()` before `Show()` — the actor whose line last
played in the player's dialogue menu, from the Variable05/06 stamp
`LineBegan` writes on the player (`Actor.GetDialogueTarget()` is documented to
return None on the player) — and calls `EvaluatePackage()` on it after the
menu. At a polled site (the birthsign menu) the poll only runs once
`PlayerIsInDialogue()` is false, which has cleared the stamp, so the call is a
no-op and that path is byte-identical to before.

Reverted on the way here: a `ReleaseSpokenLine()` polyfill that cleared the
speaking latch before `Show()`. Emitted at every chargen-menu site it fired
inside polled bodies mid-line and stopped actors finishing their lines
game-wide; its theory (the modal swallowing the End fragment) was also wrong —
the End fragment is what opens the menu.

### A "no equivalent → 0" fallback can shadow a working handler (2026-07-31)
<a id="no-equivalent-fallback-shadows-handler"></a>

`_convert_expression` keeps a list of argument-less commands that have no Skyrim
equivalent and returns the literal `'0'` for them. Two entries on that list
**also had real handlers** in `_emit_function` — and because those commands take
no arguments they are *always* read bare, so the fallback always won and the
handler was unreachable dead code.

* **`IsPCAMurderer`** → `If 0 == 1`. `DarkBrotherhoodScript`'s site is the sole
  trigger for the entire Dark Brotherhood questline, so Lucien Lachance never
  appeared and `Dark01Knife` never started.
* **`GetDetectionLevel`** → 56 dead threshold tests, including all 7 of
  `Dark04ExecutionScript`'s guard-aggro triggers and the Dark Sanctuary
  assassins' reaction to the player.

The lesson generalises: **before adding a command to a "no equivalent" list,
grep for an existing handler**, and before trusting one that is already there,
check whether the command's arity lets the handler be reached at all. A flat `0`
is invisible — it compiles, it never warns, and the call site quietly becomes a
constant.

When flattening *is* right, it must still be justified by how call sites read
the value. `GetDetectionLevel` was defensible only if scripts read the level
numerically; censused over the plugin, **not one of the 56 sites does** — every
one is `>= 2`, `>= 3` or `== 3`, i.e. "is the target detected", which
`IsDetectedBy` answers exactly.

### A compound `player.X` entry can shadow a handler too (2026-08-02)
<a id="compound-playerx-shadows-handler"></a>

Same family as above, different mechanism. `_emit_function` short-cuts any
`ref.func` whose **compound** key (`player.moveto`) exists in `FUNCTION_MAP`,
returning before the dedicated handler further down. `_COMPOUND_HAS_OWN_HANDLER`
exempts commands that need the handler; only `placeatme` was listed.

`moveto` needed the exemption for three reasons:

1. The compound path routes args through `_convert_args`, which **splits on
   commas only** — Oblivion writes the offsets space-separated
   (`MoveTo marker 0 100 0`), so they glued onto the target name.
2. It never registers the destination as a property. The call then emitted a
   bare identifier that nothing declared, and the compiler rejected the **whole
   script**.
3. Only the `Player.`-prefixed form took that path, so a plain `ref.MoveTo`
   looked correct — which is exactly what hid the bug.

MoveTo's destination is a placed reference, so the handler now types it
`ObjectReference` (and skips `player`, a converter keyword that is never a
property, and any already-converted expression).

**Morroblivion symptom:** `CATChargenAndTransport` failed on
`Player.MoveTo CGPlayerStartMarker1`. Note the mod's own typo — no such marker
exists; the SCRO table binds only `CGPlayerStartMarker`, because Oblivion's
compiler treated the trailing `1` as MoveTo's optional offset argument. Oblivion
silently no-ops an unresolved target; Papyrus will not compile an undefined
name, so **one dead line in the mod took down the whole start-menu script**, and
with it the Imperial City transport.

### A script that fails to COMPILE takes its dependents down with it (2026-08-07)
<a id="compile-failure-takes-dependents-down"></a>

**Symptom:** Morroblivion's Fighters Guild handed out no quests after joining.
The Papyrus log named a *linking* failure, not a compile one:

```
Error: Unable to link type of variable "::fbmwFGAdvancement_var" on object
  "TES4_QF_fbmwFGKillBosses"
error: Unable to bind script TES4_QF_fbmwFGKillBosses to fbmwFGKillBosses (...)
  because their base types do not match
```

**The chain, and why the log points at the wrong file.** `TES4_QF_...KillBosses`
declares a property typed `TES4_fbmwFGAdvancementQuestScript`. That script
declares one typed `TES4_mwGetFactionWitnessesFunc` — which **failed to compile,
so no `.pex` was ever written**. A missing type cannot be linked, so the quest
script fails to load, so the QF fragment cannot bind, so **no stage fragment ever
runs**. Three files away from the error message.

The lesson generalises: **check `output/<plugin>/scripts/compile_errors.log`
before theorising about a dead quest.** One uncompilable script silently
disables every script that names its type, and the runtime error surfaces on the
dependent, never on the culprit.

`mwGetFactionWitnessesFunc` is called by **all nine** Morroblivion guild
advancement scripts, so a single unconvertible OBSE loop disabled every guild.

**What was actually wrong with it**, each fixed generically:

| Defect | Fix |
|---|---|
| OBSE `Label`/`Goto` ref-walk — not Papyrus keywords at all | `GetFirstRef 69`/`GetNextRef` → `Game.FindRandomActorFromRef` sampling; `Label` opens a `While`, `Goto` is a no-op (the header re-tests) |
| `GetIsGhost` / `GetUnconscious` unmapped (only the SETTERS were) | → `IsGhost()` / `IsUnconscious()` |
| `NextActor.IsCreature` — the dotted path resolves a name only if it is a `FUNCTION_MAP` key | added the `iscreature` alias beside `getiscreature` |
| `SetFunctionValue` with **no following `return`** | staged value inside a branch now returns where it stands — it was being dropped, making the function a constant `false` |
| `IsInFaction(Form)` — Papyrus wants a `Faction` | table-driven downcast at UDF call sites (`_UDF_ARG_DOWNCASTS`) |
| `_balance_if_endif` matched only a bare `function `, never `Int Function ...` | typed UDF bodies are now balanced too |

**Two parser bugs found alongside, both silent corruption rather than errors:**

- The arithmetic split ignored string literals, so `FileExists "Data\Morrowind_ob
  - Meshes.bsa"` split on the hyphen *inside the path* and leaked fragments out
  as code (`If 0 - Meshes.bsa(") == 0`).
- `_convert_args` split on whitespace regardless of quotes, so
  `IsModLoaded "Voice Overs V002.esp"` became three arguments and collapsed to a
  bare `If True` — firing every "deprecated plugin detected" warning
  unconditionally.

**Polarity matters when neutralising an install probe.** `FileExists` and
`GetModIndex` have no Papyrus answer, but every TES4 caller uses them to detect a
BROKEN install (`if FileExists ... == 0 → "ERROR: ... is missing"`). The paths
named are Oblivion-side BSAs and inis that do not exist after conversion *by
design*. Answering `0` fired every missing-file branch at once and greeted the
player with a bogus error box, so both answer the not-an-error side.

### `GetIsClass` / `GetPCIsClass` read the ActorBase (2026-08-02)

Both were **absent from `FUNCTION_MAP` entirely**, so the call survived
untranslated and Papyrus parsed `GetPCIsClass CharactergenClass` as a bare name
after a name — a syntax error that failed the whole script. Skyrim reads the
class off the ActorBase (`ActorBase.GetClass()`); `Actor` has no `GetClass()`.
The CLAS argument types as `Class`.

Site: Morroblivion's `fbmwChargenQuestScript` (the class quiz), which the
Chargen-and-Transport start menu imports — so the failure propagated to the
transport NPCs.

### A Bool cannot carry a multi-valued TES4 threshold (2026-07-31)
<a id="bool-cannot-carry-multivalued-threshold"></a>

Mapping `GetDetectionLevel` onto `IsDetectedBy` is only half the fix, and the
missing half fails *silently*. Papyrus rejects a bare `Bool >= 2` outright
(*"cannot relatively compare variables of type bool"*), so the generic
`_BOOL_CMP_RE` pass wraps it as `(... as Int) >= 2` — and **`true as Int` is 1**.
That compiles cleanly and is permanently false, so a naive mapping trades one
dead form for another while looking like a fix.

TES4 detection levels run 0 (unnoticed) to 3 (fully detected), so the emission
scales the Bool to the source's own top value:

```papyrus
((target.IsDetectedBy(observer) as Int) * 3)
```

0 or 3 satisfies every threshold the plugin uses (`== 3`, `>= 2`, `>= 3`)
exactly when detected and never otherwise. **Whenever a TES4 function with a
range wider than 0/1 is mapped onto a Papyrus Bool, rescale to the source's
range** — do not let the generic `as Int` cast decide, because it collapses the
range to 0/1 and quietly kills every threshold above 1.

### <a id="actor-value-reads"></a>Actor-value commands: what `actor_value` emits

**Code:** `script_convert/commands.py` `actor_value`.

- **The AV name is a quoted string** in Papyrus, for the OBSE `...2` aliases
  too: they take the same (name, value) arguments, and without quoting
  `modAV2 Health 300` emitted an unquoted `Health` ("undefined identifier").
- **Attributes** read as the stub and drop their writes; see
  [below](#skyrim-has-no-attributes).
- **Encumbrance is two values in Skyrim.** A read is `InventoryWeight` (carried),
  the base stays `CarryWeight` (the cap). Oblivion's over-encumbered idiom is
  `player.getav encumbrance > player.getbaseav encumbrance` (MQ01 stages 75/78);
  mapping both to CarryWeight compared the cap with itself and those stages
  never fired.
- **`GetAV Blade`/`Blunt` reads the higher of One-Handed and Two-Handed**
  (`SPLIT_SKILLS`, `TES4Polyfill.HigherActorValue`). Both covered one- and
  two-handed weapons in Oblivion, so a gate on either must pass for a character
  who trained either kind. **Writes and BASE reads stay One-Handed**: a base
  read feeds a write (Nehrim's trainers run `LPState = GetBaseAV Blade`,
  `SetAV Blade LPState + 1`), and reading the higher half there would jump
  One-Handed to Two-Handed's value on one lesson. The same rule covers NPC
  skills and dialogue conditions; see
  [the character sheet plan](../plans/character_sheet.md#bug-blade-blunt).
- <a id="a-killmove-takes-no-health"></a>**A script reads an actor's current Health through
  `TES4Polyfill.HealthLeft`**, -1 once dead. In Oblivion a dead actor never has any left, so
  scripts test a death as `GetAV Health < 1` or `< 40`; a Skyrim killmove kills without
  taking any. Nehrim's MQ34 (`MQ34TriggerHerz01SCN`) read 100 from a dead player for good and
  never woke them in the soul keeper's sphere (measured in the stuck game: with 90 Health
  taken from the corpse the script revived the player at once). The ending has the same test:
  `MQ33Endkampf` sets stage 80 once Sarantha's Health is below 1. Scripts reading Health:
  Nehrim 24, Oblivion 25 (the arena's fighters, `Dark07CabinetScript`, `DAMolagBalScript`),
  Knights 3, Morroblivion 19, New Vegas 4, Fallout 3 8. A living actor reads as before.
- <a id="a-revived-player-leaves-the-death-camera"></a>**`Player.Resurrect` is
  `TES4Polyfill.RevivePlayer`**, which also ends the death camera. When the player dies Skyrim
  enters its bleedout camera (state 11), and entering it sets the world's speed to 0.8
  (1.6.1170 RVA `0x8de060`); leaving it sets it back (`0x8de1a0`). The engine leaves it when a
  life state of bleeding out ends (`0x680740`) or the player gets up from a ragdoll
  (`0x7114b0`), never for a dying or dead player who is alive again, as Skyrim revives none.
  Nehrim's MQ34 (`MQ34TriggerHerz01SCN`: the Eliath kills the player, who wakes in the soul
  keeper's sphere) so ran at 80% speed from there to the end of the game, and the save keeps
  it. `ForceThirdPerson` does nothing in any state from 9 up; `ForceFirstPerson` ends the
  camera. Oblivion and Nehrim go back to the view the player had (`ForceTemp3rdPerson`), which
  a dead player's camera no longer tells, so the script's poll notes it each pass
  (`InThirdPerson`). Scripts: Nehrim 1, Oblivion 2 (`DAMolagBalScript`,
  `SE14ProtectionScript`), Knights, New Vegas, Fallout 3 and Morroblivion 0.
- **An actor script's own `Self` is written bare** (`GetActorValue(...)`):
  `Self.` changes nothing at runtime but makes every such line differ from the
  reference output. Any other `Self` is cast, `(Self as Actor)`.

### Skyrim has NO attributes — the AV tables share nothing (2026-08-06)
<a id="skyrim-has-no-attributes"></a>

**The two games' actor-value tables do not overlap at a single index.** TES4 0 is
Strength, TES5 0 is Aggression; TES4 5 is Endurance, TES5 5 is Assistance
(xEdit `wbActorValueEnum` in `wbDefinitionsTES4.pas` vs `wbDefinitionsTES5.pas`).
A CTDA `ptActorValue` param is a **raw index** into that table, so passing it
through unchanged reads a completely unrelated value.

Worse, Skyrim has no attributes at all. Strength, Intelligence, Willpower,
Agility, Speed, Endurance, Personality and Luck simply do not exist as actor
values, and no TES5 value is a faithful stand-in — every candidate (`SpeedMult`,
`HealRate`, `UnarmedDamage`, …) sits on a different scale, so a 0-100 attribute
threshold compared against one is arbitrary.

**This made every Morroblivion guild unjoinable.** Joining the Fighters Guild is
gated on `GetActorValue Strength >= 30 AND GetActorValue Endurance >= 30`
(INFO `013204F7`); converted verbatim that became `Aggression >= 30 AND
Assistance >= 30` — 0-3 enums that can never reach 30 at any level — so the
recruiter always fell through to *"The Fighters Guild can't just sign up anyone.
You don't meet our requirements."* The Thieves Guild (Agility/Personality →
Morality/One-Handed) failed identically, and the same defect hit ~600 conditions
across the exports. The script side had its own version: the polyfill aliased
`Strength → UnarmedDamage` (≈0, never passes) and `Agility → SpeedMult` (≈100,
always passes), so `fbmwFGAdvancementQuestScript`'s per-rank promotion gates were
equally dead.

The rule now, on **both** sides:

| TES4 AV | Conversion |
|---|---|
| The player's 8 attributes (Speed aside) | its `TES4Player<Attribute>` global ([below](#player-attributes)) |
| An NPC's 8 attributes, and its Athletics, Hand-to-Hand and Acrobatics | its rank in a stat faction ([NPC attributes](morrowind_runtime.md#npc-attributes)) |
| Speed | the walk formula ([SpeedMult](#speed-write-becomes-speedmult)), for the player too |
| Skills | Translated to the TES5 skill index / name |
| Shared derived + AI + magic values | Translated to the matching TES5 index |
| Everything else (Magicka Multiplier, Attack Bonus, Silence, Telekinesis, …) | Dropped — no TES5 equivalent |

Dropping an attribute gate **fails OPEN**, which is the faithful outcome: the
gate exists to keep an under-developed character out, and a Skyrim character has
no way to raise an attribute, so enforcing it would lock the content away
*permanently* rather than merely early.

<a id="player-attributes"></a>
**The player's attributes are real now (2026-10-02, unconfirmed in game).**
MorrowindRuntime's character sheet gives the player Morrowind's eight
attributes in every converted game. Each lives in a conversion-owned global,
`TES4PlayerStrength` … `TES4PlayerLuck`, made beside `TES4Fame`. A dependent
plugin adopts its master's, and creates any its master lacks.

- **Scripts:** `Player.GetAV Strength` becomes
  `TES4_Attributes.Read(TES4PlayerStrength)`. `SetAV` becomes `Write` and
  `ModAV` becomes `Modify`. `TES4_Attributes` is a static script, and it reads
  100 for an unbound property, so a plugin built against an old master keeps
  the old open gate.
- **Conditions:** a run-on-target (player) `GetActorValue Strength` becomes
  `GetGlobalValue TES4PlayerStrength`, as Fame and Infamy already do
  (`conditions._player_global`). The census counted 171 attribute conditions,
  every one on an INFO:

  | Plugin | On the player (converted) | On the NPC (its stat faction) |
  |---|---|---|
  | Oblivion | 6 | 0 |
  | Nehrim | 0 | 0 |
  | Morroblivion | 163 | 2 |
- **The globals start at 100**, so without the DLL every gate stays open. The
  runtime keeps them current and turns a script's write into a change of the
  attribute ([tes4-tables](morrowind_runtime.md#tes4-tables)).
- **Speed stays on the walk formula**, the player's included. Oblivion's
  Oghma Infinium writes `player.GetBaseAV Speed + 10`, and the read and the
  write must share one baseline ([SpeedMult](#speed-write-becomes-speedmult)).
  `ModAV Speed` now goes through the formula too; before, it was dropped.
- **An NPC's attribute** is its rank in a hidden stat faction, joined at its
  authored value: `TES4_Attributes.ReadActor(ref, TES4AttributeStrength,
  TES4PlayerStrength)` and `WriteActor` / `ModifyActor`, which use the
  global when the reference turns out to be the player
  ([NPC attributes](morrowind_runtime.md#npc-attributes)). The census found
  about 90 NPC attribute calls in Oblivion, Nehrim and Morroblivion. The
  two NPC-subject conditions in Morroblivion (Intelligence, Strength) are
  `GetFactionRank` on the faction.

<a id="a-push-is-a-knockback-speed"></a>**A push is a knockback speed (2026-12-26).**
Both engines add `direction * number * body-part factor` to each ragdoll body's velocity
(Oblivion.exe 0x5364b0, SkyrimSE 1.6.1170 0x3fd570), but the number differs. Oblivion's
`PushActorAway` (0x50eab0) first makes a speed of the script's force (0x547690):
`(fKnockbackAgilBase + fKnockbackAgilMult * Agility) * (fKnockbackDamageBase + fKnockbackDamageMult * force)`
= `(1 - 0.008 * Agility) * (50 + 10 * force)`, in Havok units of 7; Skyrim's (0xa2f4f0) takes
the force as it is, in Havok units of 69.99. The factors, weighted by mass over each game's
human skeleton, average 0.660 (its 0.75 + 0.25 / inertia included) and 0.756; gravity is the
same. So Skyrim's force is Oblivion's speed * 0.0873 (`TES4_Attributes.PushForce`; Luck and
fatigue, which shift Agility a little, are left out). A force of 30 at Agility 50 is 18.3.
Passed on unchanged it threw the player 2,600 units in Nehrim's last fight, off the arena and
into the void; the engine set them down at the entrance, where Arkt cannot come, with the
controls off: the ending stopped there (3 of 15 runs). FO3 and New Vegas keep the raw force.

Three places must agree, and a change to one needs the same change in the others:
`tes5_import/base/conditions.py` (`_TES4_AV_ATTRIBUTES` / `_TES4_AV_TO_TES5`,
applied in `convert_ctda` for functions 14 `GetActorValue` and 277
`GetBaseActorValue`), `script_convert/constants.py` (`TES4_ATTRIBUTES`,
`ATTRIBUTE_STUB_VALUE`, `ACTOR_VALUE_MAP`), and
`script_convert/static_scripts/TES4Polyfill.psc` (`IsTES4Attribute`).

Two AV names the map used to emit — `LuckModifier` and `MuteModifier` — are **not
names the engine knows** (verified against `SkyrimSE.exe`'s AV name table, which
runs `…Blindness, WeaponSpeedMult…` with no silence entry), so every read
returned 0 and every write was rejected. Skyrim's internal names for two skills
are also *not* the UI names: use `Speechcraft` (not Speech) and `Marksman` (not
Archery) in Papyrus strings; the CTDA side uses the numeric indices 17 and 8.

### Aggression/Confidence are ENUMS in TES5, not 0-100 (2026-07-28)
<a id="aggression-confidence-are-enums"></a>

TES4 stores the AI traits on a 0-100 scale; TES5 defines them as small enums
(xEdit `wbDefinitionsCommon.pas`: `wbAggressionEnum` 0-3, `wbConfidenceEnum` 0-4,
`wbAssistanceEnum` 0-2, Morality 0-3). `SetActorValue("Aggression", 100)` is
**rejected outright** — the engine logs *"attempt made to set illegal value"* and
leaves the trait **unchanged**, so every scripted "now turn hostile" beat
silently did nothing. 160 such writes in Nehrim alone (94 of them `Aggression
100`), 509 enum-AV writes across both plugins.

`_scale_enum_av()` buckets Aggression literals onto the same thresholds the
record-side converter uses (`tes5_import/record_types/actor_common.py`), so a
scripted change lands on the tier the NPC's AIDT was converted to. Values already
inside the enum range pass through untouched; non-literals are left alone.
Confidence is no longer one of these: see
[the next section](#confidence-through-the-polyfill). `ModActorValue` is
deliberately NOT scaled — a delta on a 0-100 scale has no enum equivalent, and no
such call exists in the source. Verify with
grep the generated sources for `Set/ForceActorValue` on the enum AVs
(`check_enum_actor_values.py` did this; removed 2026-08-25).

#### Aggression must not collapse 6..105 onto tier 2 (fixed 2026-07-31)

**TES4 aggression is only half of a PER-TARGET rule**; TES5's is a GLOBAL tier.
UESP `Oblivion:Aggression`: an actor attacks a target when
`disposition(actor→target) < aggression - 5`, so ≤5 never attacks and ≥106
attacks anyone regardless of disposition. TES5 instead names *which reaction
class* the actor attacks (UESP `Skyrim:NPCs#Aggression`): 0 nobody, 1 Enemies,
**2 Enemies AND NEUTRALS**, 3 everyone.

The old rule was `0 if raw <= 5 else (3 if raw >= 106 else 2)` — everything from
6 to 105 became tier 2. **The player is a Neutral to most factions**, so any
scripted "wake up and join this fight" turned the actor hostile to the player.

CharacterGen stage 22 is the case that exposed it: `GlenroyRef.setav aggression
10` exists so the Emperor's guards respond to the Mythic Dawn ambush. In Oblivion
10 only beats a disposition below 5, and the guards' disposition toward the
player is ≈47, so they never turn on you. Converted to tier 2 they attacked the
player from stage 22 onward — the exact failure UESP describes: *"a guard would
attack the whole town if their aggression were sufficiently raised."*

The threshold is `_ONSIGHT_AGGRESSION = 65`, matching the record path's margin
test (a default actor with disposition ≈ Personality 50 needs `(aggr-5) - 50 >=
10`, i.e. aggression ≥ 65 before it earns tier 2):

| TES4 `setav aggression` | tier | meaning |
|---|---|---|
| ≤ 5 | 0 | never initiates |
| 6 – 64 | **1** | attacks declared Enemies only — the faction graph picks the opponent |
| 65 – 105 | 2 | attacks Neutrals on sight too |
| ≥ 106 | 3 | Frenzied |

Census of the 227 scripted calls in Oblivion.esm: 38 → tier 0, **78 → tier 1**
(values 10/20/25/30/40/50, previously all tier 2), 111 → tier 2 (70/80/90/100,
the genuine "now attack anyone" beats). Keep this table in step with
`_npc_aidt` in `tes5_import/record_types/actors.py`, which applies the same rule
to base records but subtracts disposition explicitly.

Two recurring shapes, both found in the animation handlers:

- **Wrong target vocabulary.** The emitted call is valid Papyrus but the string
  argument comes from TES4's namespace, which the engine silently drops.
  `PlayIdle`/`PickIdle` passes the raw TES4 IDLE EditorID straight into
  `Debug.SendAnimationEvent(ref, "<edid>")`; Skyrim defines no such event, so the
  idle never plays and nothing is logged (`"fastforward"` survives into output
  this way, next to correctly-mapped events like `moveStart`).
- **Unconditional target-type assumption.** *The correct API depends on WHAT THE
  TARGET IS, not on whether the call names a reference.* `PlayGroup` routed every
  explicit-ref call to `Debug.SendAnimationEvent` (behavior-graph actors only), so
  `CGPrisonSecretWallRef.playgroup forward 1` — an ACTI whose NIF carries a
  `Forward` NiControllerSequence — did nothing and Renault's switch never moved
  the wall, while the SELF-call on the very next line converted correctly. Fix:
  resolve the base record via `CrossRefGraph.get_base_signature()` and treat only
  `NPC_`/`CREA`/`ACHR`/`ACRE` as actors; unknown targets keep the behavior event,
  which is inert on an object but never corrupts an actor's graph. `PlayIdle`
  still uses the old `actor_func=True` assumption and needs the same treatment.
**Census the no-op lists against the real API, not against intuition.** Six
entries in `_NO_OP_FUNCS`/`_BARE_NO_EQUIV_COMMANDS` exist natively in Skyrim:
`AddAchievement` (59 call sites), `PlayBink` (5), `SendTrespassAlarm` (2),
`SetPublic` (1), `AttachAshPile`, and `GetCurrentPackage` (already special-cased
for the PACK-comparison form; the residual sites compare TES4 package-TYPE codes,
which genuinely have no equivalent). `SetCellPublicFlag` (100 sites) sets the same
Cell flag as `SetPublic` and should route there rather than no-op. The
authoritative list is the vanilla Papyrus sources at
`references/skse64-master/scripts/vanilla` — extract every `Function` declaration
and diff it against the no-op sets before assuming a command was dropped for a
good reason.

Losses that ARE correct and should not be re-litigated: `AddTopic` (223 `;NE:`)
is deliberate — `tes5_import/dialogue/unlocks.py` re-expresses topic visibility as
`TES4Unlock_*` GLOB gates and scans SCPT sources *because* script_convert leaves
an inert comment. `ModDisposition` (414) is a genuine engine removal, with the
`<= -100` hostility case already converting to `StartCombat`.

## Confidence goes through the polyfill (2026-09-27, confirmed in game: Nehrim mine exit, Charactergen)
<a id="confidence-through-the-polyfill"></a>

**Code:** `commands._confidence`, `TES4Polyfill` (Confidence section),
`static_scripts/TES4_ConfidenceFlee.psc`.

A converted actor is only ever Cowardly or Foolhardy; its authored confidence
is its rank in `TES4ConfidenceFaction` and its flee margin its rank in
`TES4FleeMarginFaction` ([why](tes5_import_actors.md#flee-margin)). A script
therefore cannot write or read the Confidence actor value directly any more:

| TES4 | Papyrus |
|---|---|
| `GetAV` / `GetBaseAV Confidence` | `TES4Polyfill.GetConfidence(ref, TES4ConfidenceFaction)`: the rank, else 100 for Foolhardy, else 0 |
| `SetAV` / `ForceAV Confidence N` | `TES4Polyfill.SetConfidence(ref, N, TES4ConfidenceFaction, TES4FleeMarginFaction, TES4ConfidenceFlee, TES4FleeHealthScale)` |
| `ModAV Confidence D` | `SetConfidence(ref, GetConfidence(...) + (D), ...)` |

`SetConfidence` sets the confidence rank, moves the margin by the same change,
adds the flee ability when the margin falls inside the health window, and
applies the tier the actor's health calls for now. An actor with no margin (not
converted from TES4) is Cowardly at 0 and Foolhardy above. So a script's own
round trip works: Unique Landscapes'
fish (`xulcfFishScript`) reads its confidence into `baseConf`, computes a flee
distance from `100 - baseConf`, and restores it later, all on the 0-100 scale
it was written for. Before, the read returned the tier (0-4) and its
`ModActorValue("Confidence", ...)` was refused by the engine.

FO3/FNV already store Confidence as the Skyrim tier. Their plugins have no
`TES4ConfidenceFaction`, so the property stays None and `SetConfidence`/
`GetConfidence` write and read the tier unchanged (clamped to 0-4), exactly as
the old pass-through did. The script converter cannot tell the games apart; the
missing faction can.

### Changing the tier mid-fight restarts the fight
<a id="confidence-restarts-combat"></a>

The combat controller copies the Confidence tier into its own state when combat
starts (1.6.1170 0x840c90 writes controller +0x6c/+0x6d; its only caller,
0x559280, runs from combat start). Its flee test reads that copy. A
`SetActorValue("Confidence", ...)` on an actor already fighting therefore does
not change how it fights. `TES4Polyfill.SetConfidenceTier` stands the actor down
(`StandDown`, the wait `ForceCombat` already used) and starts combat again
against the same target. This is a disassembly finding; it has not been
confirmed in game.

## ForceFlee is a package
<a id="forceflee-is-a-package"></a>

**Code:** `commands.force_flee`, `tes5_import/packages/force_flee.py`,
`say_topics.build_force_flee_slots`.

Skyrim keeps `ForceFlee` (opcode 0x10F5) only as a console command. Papyrus
cannot call it, and the old conversion (`SetActorValue("Confidence", 0)`) both
dropped the destination and left the actor Cowardly forever: per the CK wiki a
Cowardly actor never fights again. Skyrim's own mechanism is the Flee procedure,
a package:

- `ForceFlee <cell> <ref>` / `ForceFlee <cell>` becomes a `FleeTo` (000C7039)
  package to that reference (PLDT type 0), else into that cell (type 1).
- `ForceFlee` with no destination becomes a `FleeFrom` (000197F1) package, which
  flees the actor's threats until it is `fFleeDistanceExterior` (5000) away, the
  value vanilla WEJS11SigarFlee writes.

The packages sit in an alias pool on the `TES4ForceFlees` quest, one pool per
destination, built exactly like the StartConversation force-greet pool. The
call becomes `TES4Polyfill.FillPoolSlot(TES4ForceFlees, first, count, actor)`,
and the package's OnEnd fragment (`TES4_ForceGreetDone`) empties the alias when
the flee completes, so nothing about the actor stays changed. Oblivion uses it
once (the Paradise cultist, `forceflee ParadiseGrotto01, MQ15ResurrectPad3`);
FalloutNV a handful of times. Unconfirmed in game, including whether a Flee
package runs while its actor is in combat.

## <a id="a-scripted-touch-cast-walks-to-its-target"></a>A scripted touch cast walks to its target (2026-12-22)

**Code:** `tes5_import/packages/touch_cast_calls.py`, `touch_cast_command.py`, `commands.cast`,
`TES4Polyfill.CastTouch`, `TES4_TouchCast.psc`

Oblivion's `<actor>.Cast <spell> <target>` with a Touch spell walks the actor up to the target and casts there.
`Spell.Cast` casts from wherever the caster stands. Nehrim MQ08 needs the walk: in the Sanctum's hall Merzul stands 790
from the door, `MerzulSanktumRef.Cast MQ08MerzulTor, MQ08OpenDoor` is the only thing that moves him, and
`MQ08HalleScript` sets stage 70 once he is within 300 of `MQ08DoorMarker`. Converted, he stood on his mark for good.

A Papyrus call cannot build a package, so each (caster, spell, target) has slots in the `TES4TouchCasts` quest: a Travel
to within 200 of the target whose end fragment casts the spell and empties the alias. 200 is inside Oblivion's touch
reach (`fMagicDefaultTouchDistance`, 256) and keeps the two bodies apart. Oblivion's own package (type 26, Cast 0x501f50 ->
0x5f5870: Travel, then the cast) goes right up to the target, but a Skyrim actor in body contact with another finds
no path away: at 128 Melvin walked into the arriving Reman, wedged between him and the wall on his next package and
MQ09 stopped at stage 70 (2026-12-23, 1 run in 2). At 200 he casts from his own mark, 138 from Reman's. An actor already beside its
target takes the package too: TES4 casts from a one-time package (0x800), which also ends a
[Continue If PC Near hold](tes5_import_package.md#start-conversation-replaces-the-running-package). Nehrim MQ09's Melvin
casts at his gate and calls `evp`; cast directly, he stayed on MQ09GehtZurTuer01 at stage 40 (2026-12-22). In combat the
spell is cast at once. Sites: 10 in Nehrim, 4 in Oblivion, 0 in
Knights. An object that casts (12 touch casts in Nehrim, 13 in Oblivion) cannot walk and is unchanged.

## UseWeapon is a package
<a id="useweapon-is-a-package"></a>

**Code:** `commands_falloutnv.use_weapon`, `tes5_import/packages/use_weapon_command.py`,
`TES4Polyfill.UseWeapon`.

FO3/FNV `<actor>.UseWeapon <weapon> <source> <target> [rounds] [volley] [always hit]
[no damage] [crouch]` makes the engine build a Use Weapon package on the spot and
apply it (FNV decomp `Cmd_UseWeapon_Execute` 0x005d7a30 ->
`Actor_InitiateUseWeaponPackage` 0x008bbf40): the actor stands at the source
reference and fires the weapon at the target. The arguments after the target
default to 0, 1, 1, 0, 0 (ExtractArgs). The call sites agree with that order:
Prime's `useWeapon libertyPrimeLaser MQ11LDPrimeREF MQ11Partybus01 3 0 0 1` fires a
no-damage volley at a vertibird whose destruction a trigger's `DamageObject`
does. Converted, every site was a `;NE: TODO` (FO3 45 lines: Amata at the
security officer in CG04, Reddin at GNR, Millicent, Prime's lasers and bombs).

Papyrus cannot build a package, so the call works like ForceFlee: the
`TES4UseWeapons` quest owns one pool per call shape (`shooter|rounds|volley|
always hit|no damage|crouch`). A slot is three aliases, the shooter (carrying
the package), the spot and the target; the package is Skyrim's UseWeapon
(UseWeaponCreature for a placed creature, as for Use Weapon packages), with its
location and target read from the spot and target aliases (PLDT type 8, PTDA
type 4), shots = rounds, one barrage, never-ending off, and PKDT flags and
interrupts 0 as vanilla's quest-handed MGRArniel04UseWeaponPackage writes them.
`TES4Polyfill.UseWeapon` fills the three aliases, equips the weapon when the
actor carries it, and re-evaluates the actor; the package's OnEnd fragment
(`TES4_ForceGreetDone`) empties the shooter's alias.

<a id="useweapon-in-combat"></a>**In combat.** `Actor_InitiateUseWeaponPackage` ends
`package->CopyAllFlags(Actor_GetCurrentEditorPackage())`: the scripted package takes every
flag of the package the actor is on, Continue During Combat among them. So a shooter whose
base actor lists a [Continue During Combat](tes5_import_package.md#continue-during-combat)
package gets a combat copy of each of its slots' packages (Interrupt Override = Combat,
EditorID + `Combat`) in a combat override list on the shooter alias
(`use_weapon_command._continuing_shooters`). The static rule is "lists any flagged
package", where Fallout reads the package current at the call. Without it Prime, in combat
on his Travel's combat copy, never fired at `MQ11vertibirdPartyBus05REF` (an Obstacle-flagged
landed vertibird across the road after gate 3, ordered by `MQ11PartyBus05PrimeDestroyTrig`)
and stood on an engine MovementBlocked package with a partial path (fo3 g2).

<a id="useweapon-dead-target"></a>**A dead target.** Fallout's `HighProcess::ProcessUseWeapon`
(@fnv highprocess.cpp:27589) fires its rounds at the target reference with no test of its
life, then ends. Skyrim's UseWeapon never fires at a dead actor and so never ends: Colvin's
`UseWeapon WeapLaserRifle MQ01ColvinRef MQ01AmbushMutantREF 1 0 0 1`, issued as he killed
that mutant in ordinary combat, held him on the pool package for good, so
`MQ01ColvinAdvanceFromCheckpoint` never ran and MQ01 stopped at 74 (fo3 full5). Each pool
package therefore carries `GetDead == 0` run on its target alias; with the target dead the
actor falls back to its own packages, and the slot is reused by the shooter's next call.

## A copy of the player is not the player (2026-11-28)
<a id="a-copy-of-the-player-is-not-the-player"></a>

**Code:** `TES4Polyfill.ForceCombatNow` (row `createfullactorcopy` stays `PlaceAtMe(GetActorBase())`).

TES4 `CreateFullActorCopy` makes a new actor from the caller's base; converted it is `PlaceAtMe(GetActorBase())`,
which for the player places Skyrim's Player record (0x7) again. SE11's Grove of Reflection (SE11bStandingStoneScript)
makes the player's shadow this way, then `startcombat player` and `moddisposition player -200`: the forced combat
(hates-player faction, aggression 1) never takes, the shadow stands at its marker and SE11 160 never comes (runs
si_19c, si_19d). MEASURED live on the shadow: `IsHostileToActor player` stays 0 with every faction removed and with
relationship rank -4; it fights the player at once only with aggression 3. So the engine never makes an actor of the
player's own base hostile to the player, and ForceCombatNow frenzies such an attacker when the target is the player.
WRONG FIRST THEORY (reverted): taking the copy out of PlayerFaction (0x0DB1) changed nothing.

## Frame fades are rates (2026-11-28)
<a id="frame-fades-are-rates"></a>

**Code:** `script_convert/poll_motion.py` `scale_frame_fades`, called from `assemble._load_time_facts`.

A TES4 fade steps a float once per FRAME and shows it: `set alpha to alpha - .01` then `SetActorAlpha
alpha` (Sheogorath leaving the Sacellum after SE07A 200), `saa fader` (SE32 ghosts), `SetScale TestScale`.
A converted poll runs every 0.1 s at best, so the 100-frame fade (~3 s at 30 fps) took 14+ s real.
That broke SE08: SE07A 200's fade was still running when the player reached the Fringe, SE08 10 enabled
Sheogorath, and the fade's own `Disable` at its end disabled him again for good, so SE08 200 could
never be reached (run si_16a: `SE07SheoMove` 4, Disabled 1 at SE08 100).

The rule: a float variable stepped by a number in a GameMode / ScriptEffectUpdate body, and handed to
`SetActorAlpha` / `saa` / `SetScale` by a later statement of the same body, steps by
`step * 30 * TES4_SecondsPassed` (30 = `TES4_FRAME_RATE`, as SpinAxis takes a per-frame step). The fade
command is the authored indicator: a float stepped once (a say-length padding `sayLength + 4`, a
`timer + .1`) is not shown by one and stays as written. Oblivion.esm: 9 steps in 7 scripts
(SESheogorathScript, SE03GnarlScript, SE13JyggylagSCRIPT, SEHaskillScript x2, SE32GhostStagingSCRIPT x2,
TestSkeletalHoundScript, TestDeadScript).

## A timer stops at its limit (2026-12-19)
<a id="a-timer-stops-at-its-limit"></a>

**Code:** `script_convert/timer_limits.py` `limit_timer_steps`, called from `assemble._load_time_facts`;
`TES4Polyfill.StepTo`; the converter-made command row `STEP_TO`.

TES4 ran GameMode every frame, so `set Timer to Timer + GetSecondsPassed` followed by `if ( Timer >= Zeit )`
passed `Zeit` by one frame at most. A converted pass stands for every frame since the last one: under the
test clock (~11x) a pass covers ~3.3 s. Nehrim's MQ01BootScript moves the boat, the player and Porim to
`start + Timer * M` and stops at `Timer >= 63`, so the last pass carried all three up to 640 units past the
landing, into the shore bushes, where Porim stood MovementBlocked (engine type 36) and MQ01Porim stayed 20
(run n46). The boat script swaps in MQ01BootIdleRef at the authored landing, 640 units behind them.

The rule: a GetSecondsPassed step of a variable (`+` rising, `-` falling) is clipped at each limit a later
`if` / `elseif` of the SAME body compares that variable against (`>=` rising, `<=` falling; a number or a bare
variable; a strict `>` is left alone, as landing on its limit fails it). `StepTo` returns the step unchanged unless it would carry the value across the limit
from the near side, then the step that lands on it. A timer already past a limit steps in full, so a body
testing several limits stops at each in turn.

## evp picks before the script goes on (2026-11-29)
<a id="evp-picks-before-the-script-goes-on"></a>

**Code:** `script_convert/command_rows.py` rows `evp` / `evaluatepackage` (plain EvaluatePackage);
`script_convert/evp_window.py` (`pick_before_flip`), `TES4Polyfill.EvaluateNow`.

Oblivion's `evp` picks the actor's package at once, and a running package is re-checked only on
`evp`, when the actor has none, or when the game HOUR changes (fnv_decomp middlehighprocess.cpp
`MiddleHighProcess_CheckforNewPackage`, `m_iValueB4 != (int)fGameHour`). Skyrim's Papyrus
`Actor.EvaluatePackage` (1.6.1170 0x9e81b0) calls `Actor::EvaluatePackage(actor, 0, 0)` at 0x66ccf0,
which only sets actor +0xE8 bit 16 for the actor's next AI update. Scripts that `evp` and then change
the variable the picked package tests lose the pick: SE03GnarlScript evaluates the three adventurers
at `StartMeUp == 5` and sets 6 in the same block (their race packages need 5), and SE03GrommokScript
sets `SE03A.Keys` 1 and evaluates while Syndelius's package end sets it to 2 (Grommok's Mania package
needs 1). Measured live: none of them ever ran the package (Go flags 0; Grommok `DoOnce2` 0).

REVERTED (user, 11-29: too broad for one quest's bug). A converted `evp` was briefly
`TES4Polyfill.EvaluateNow(ref)` (EvaluatePackage, then two `Utility.WaitMenuMode(0.0)` frames). It
rewrote every evp in every converted script of three games to fix SE03A alone, without a count of the
sites it changed; `evp` is plain `EvaluatePackage()` again.

**Scoped fix (12-06), `script_convert/evp_window.py`.** An `evp` on a named actor becomes
`TES4Polyfill.EvaluateNow` only when a later line of the SAME block writes a variable of the same
script that one of that actor's packages tests (a GetScriptVariable / GetQuestVariable CTDA, owner
resolved ref -> base -> SCRI, index -> name from the SCPT). `package_tests` reads the PACK and SCPT
records of the plugin and its masters once per run and rides on the cross-ref graph. Oblivion.esm: 21
sites in 12 scripts (SE03GnarlScript x4, SE07BScript x2, SEThadonScript x2, SE10QuestScript x2,
MG09Script x3, MS49Script x2, Dark08Whodunit, Dark05Assassinated, MS11, MS31Selene, MG12,
RallusOdiil), each an evp followed by the write its package tests; every other evp is unchanged. The
SE03GrommokScript shape (another script changes the variable later) is not covered.

**The pick must also last (12-06).** A trace (script_debug, GnarlTrace) showed each adventurer's
Mania01 ending the moment StartMeUp turned 6: Skyrim drops a running package whose condition turns
false, while Oblivion re-checks a running package only on evp, on no package, or on the hour, so
Mania01 ran to its retreat marker first. The legs Bethesda timed were never the legs run, and the
Gnarl's `all three Go == 2` moment sometimes never came. `held_picks` (same module; the importer's
`_held_picks` -> `converter._held_pick`) writes those packages Must Complete, which the CK documents as
"will not terminate until it completes, regardless of conditions changing". Travels only: they complete
on arrival, where a Follow or Wander picked this way would hold its actor for good (the first import
flagged 31, including MS49FollowPlayer and MotierreFollow). Oblivion.esm: 13 Travels (the three SE03
Mania01, SE07/SE07B death spots, MG09, MG12, MS31, XXXRallusOdiilExplore3).

## SetScale is clamped (2026-11-29)
<a id="setscale-is-clamped"></a>

**Code:** `script_convert/command_rows.py` row `setscale`, `emit/commands.py` `scale_limit`,
`TES4Polyfill.OblivionScale`.

Oblivion.exe's SetScale command (CommandInfo 0xb0fa20, execute 0x5093b0) clamps its argument to
0.5 .. 2.0 before it calls the reference's SetScale (`fld [0xa379b4]` = 2.0, `fld [0xa3d65c]` = 0.5);
xOBSE's SetScaleEX exists to get past that limit. Skyrim's SetScale takes any value, and FalloutNV's
`Cmd_SetScale_Execute` (fnv_decomp) has no clamp, so a TES4 `SetScale x` becomes
`SetScale(TES4Polyfill.OblivionScale(x))`, and a FO3/FNV one stays plain (`ScriptConverter.fallout_source`).

Found on SE03 chamber one: SE03GnarlScript grows the Gnarl with `SetScale TestScale`, TestScale running
0.5 .. 8.5, so in Oblivion it stops at 2.0. Ours reached 8.5, taller than the room (surfaces at z
1137-1193 over a floor at 95), sank to z -167 and held the game at 0.3-1.2x real time (25x before) with
the job workers in Havok collision. Measured on the kept game: scale 1 / 2 / 4 / 6.5 at its floor spot
25-28x; 8.5 sank to z 82 and 0.6x, every time; disabled 26x at once.

## A moving ref is tested along its path (2026-12-19, Nehrim MQ00 gondola)
<a id="a-moving-ref-is-tested-along-its-path"></a>

**Code:** `script_convert/emit/expr.py` `_swept_distance`, `assemble._sweep_memo`, `TES4Polyfill.SweptDistance`.
NOT yet confirmed by the user in game.

A TES4 GameMode block runs every frame, so `Ref.GetDistance Marker <= R` on a ref the block moves sees every
point of its path. A converted pass runs every 0.1 s plus the frames its latent natives wait, and the ref glides
between passes, so the test samples the path. `SchattenrufGondelScript` (Nehrim MQ00) moves the gondola 5,350
units in 45 s and advances `SchattenrufGondelvar` 6 -> 7 -> 8 -> 9 only while it is within 100 of each Hirre
marker (a 182-unit window); 9 is needed for 10, which gives the controls back. At test speed the ride took 4 s
real and a pass moved the gondola ~240 units: run n38 missed the Var07 window and the player stayed frozen
(n35 passed by luck). In a moving poll (`sc.glide_secs`), `A.GetDistance(B) <= R` and `< R` become
`TES4Polyfill.SweptDistance(A, B, TES4_Sweeps, site, share, TES4_SweepPass)`: the distance from B to the straight
path A covered since that site last ran (at most 16 sites; the memo is described below). It costs one `GetDistance` per
site, and every site after the first testing the same A reads that site's
position (`share`) once it ran this pass. Each ObjectReference native costs the pass a frame: the first version
read A's and B's positions at every site (7 natives x 5 sites), the gondola's passes grew, and it stopped up to
200 short of `SchattenrufGondelAnkunftMarkerRef` (needs <= 300; 1 of 3 failed). The stop is an authored race:
`SchattenrufGondelHalterungScript` (the holder) keeps its own 45 s timer and enables V02, which ends the gondola's
motion, so the gondola stops wherever its own timer stood at the holder's last pass (measured: Timer 44.40, x 8985
instead of ~9057). Oblivion runs both every frame and they differ by one frame; ours differ by up to a pass, so
pass length decides how short it stops. Only a check made in the PREVIOUS pass starts a path, so a test inside a branch that ran minutes
ago never sweeps the walk since. A real-time gap (first try, 2 s) was wrong: at test speed `GetCurrentRealTime`
runs ~11x the wall clock, so consecutive passes looked stale and the Var09 window was missed again. A
ref that did not move answers its plain distance; a jump of a cell or more (a MoveTo) and refs in different cells
keep it. Only `<`/`<=` against a number with GetDistance on the left change. Sites: Nehrim 81 in 57 scripts
(gondolas, mine trains, platforms, statues, boats, traps), Fallout 3 1 (MQ11LDPrimeScript), Oblivion and New Vegas 0.

**An actor's own small circle is swept too (2026-12-24).** `MQ16LichtscheueKreatur02Script` kills its creature within 80
units of the light beam. The script polls every 0.5 s and a charging creature crosses the 160 units in about that, so the
second of the two ran through and lived. A polling actor's own `GetDistance <placed object> < R` with R up to 125
(`OWN_SWEEP_RADIUS`, what an actor at 500 units a second crosses in one pass) now uses the same sweep. Actors as the
target keep the plain test, as the sweep needs a target that stands still.

**R up to 200 (2026-12-26).** A path that only grazes the circle is inside it as briefly. Nehrim's ending waits for Arkt
within 200 of `MQ16MarkerArantheal` (`ArktEndeScript` state 10); he starts 232 from it, his path dips to 176, his goal is
230 from it. In 1 of 8 runs no pass fell into the dip: he stood at the grave in state 10 for good.

**The path is measured against the target's position (2026-12-26).** The first version worked the closest approach out of the
two distances and the step. The distance and the position are read some frames apart, and a creature at 500 units a second
moves 25 units meanwhile at 60 fps, 50 to 100 in a test run. The second light-shy creature ran straight through the marker,
the triangle said 92 units, and it lived (run b190; the errors grow with the square root of the leg). Each site now
remembers where its target stands and measures the leg against that; it reads the target again when the leg is new or the
distance does not fit. The memo is eight floats a site (128 in all); a save's shorter one is replaced.

**Sites of the second kind.** Sites by source census: Nehrim 8, Oblivion 15,
Knights 9, Fallout 3 7, New Vegas 0; at nearly all of them the actor walks to the marker and stops there.

## <a id="onload-places-itself"></a>An OnLoad that turns its own object

**Code:** `script_convert/poll_motion.py:load_glides`, `assemble.py:_block_body`.

Papyrus's `SetAngle` and `SetPosition` reload the object's 3D, and every load raises `OnLoad`, so an `OnLoad` block that
turns its own object started itself again without end. New Vegas's Euclid's C-Finder target (`EuclidTargetSCRIPT`) ran
9,485 times in 15 s, resetting its one-second timer each time, and the strike never came. Such a block now glides
(`TES4Polyfill.GlideAxis`), as a poll does, which leaves the 3D alone. An actor's script keeps the natives: they do not
reload an actor.

Sites (non-actor scripts): `EuclidTargetSCRIPT` and `DLC03TeslaChainEffectScript` in New Vegas, `SE39ObjectScript` and
`SEBruscusDannusItemSCRIPT` in Oblivion; none in Fallout 3 or Nehrim.

## GameMode steps are rates (2026-09-26, confirmed in game)
<a id="the-others-arrive-with-the-player"></a>**The others arrive with the player (2026-12-26).** **Code:**
`release_order.py:arrive_with_player`, `TES4Polyfill.PutBack`. A TES4 block that moves people and then the player does it in
one frame, so they start from their markers once the player is there. In Papyrus each `MoveTo` takes a frame or more, and in
between they are far from the player, where Skyrim advances an actor by the clock and sets it down at its package's goal.
Nehrim's ending (`ArktEndeScript`) moves Arkt to the grave, sets the clock to 6:36 and then moves the player: in 2 of 20
runs Arkt was already at the end of his walk, 230 from the marker he has to pass within 200 of, and the quest stopped at
stage 85. Put back once the player was there he walked past it at 150 and the quest went on. So after the player's `MoveTo`
everyone moved before it in the same run of statements, and now more than 128 from where they were put, is moved again.
Sites: Nehrim 13 blocks, Knights 1, Oblivion 0; Morroblivion's 22 move a marker, which `PutBack` leaves alone.

<a id="a-teleport-ends-the-glide"></a>**A teleport or a push ends the glide.** **Code:** `commands.py:_end_players_glide`, from
`move_to` and `push_actor_away`. TES4's `SetPos` is over at once, so a `MoveTo` after it wins. A `TranslateTo` still runs
and takes the player back. Nehrim's prison lift (`GefAufzug`, MQ15) drops the player 33,000 units in 8 seconds, pushes
them over twice (`PushActorAway`) and teleports them beside its wreck. Traced in game (2026-12-24), two causes threw them
300 to 1,200 units off, once onto a ledge 385 above the floor: they went on from the falling lift, and the push made a
ragdoll of a player still falling at 4,000 units a second, which bounced up to 2,300 units off the floor and kept its
speed through the `MoveTo`. A script that moves anything by `SetPos` in its poll now calls `StopTranslation` on the player
before `MoveTo` and before `PushActorAway`. Recorded rides: with the first call alone 3 of 3 were thrown, 1 of them more
than 1,000 up; with both, 6 of 6 end on the hall's floor, but a later case run still ended on the ledge (next entry).
The same push at a standstill leaves them at the marker, which hid the cause at first.

<a id="a-pushed-player-is-placed-until-they-stay"></a>**A pushed player is placed until they stay.** **Code:**
`commands.py:_hold_pushed_player`, from `move_to`. `PushActorAway` is queued and takes effect about a frame later, after a
`MoveTo` in the same pass, so it carries the player off the spot the script had just put them on. In a script that pushed
the player further up, their `MoveTo` is repeated every 0.2 s until they have stayed within 64 units for 5 checks, at most
40. Recorded rides of the same lift (2026-12-24) that ended at the marker: this rule 6 of 6; stopping at the first check
within 64, 4 of 6; one more `MoveTo` after 3 s, 3 of 6; `ForceRemoveRagdollFromWorld` around the `MoveTo`, 8 of 18; no
repeat, 0 of 6. Reach: `GefAufzug` is the only script in Nehrim that pushes and then moves the player.

<a id="the-player-turns-without-a-glide"></a>**The player turns without a glide.** **Code:** `commands.py:set_pos`.
A `TranslateTo` holds a position as well as an angle. Nehrim's MQ04ScriptBetaubung sets `Player.SetAngle Z 0` every pass while
the player is knocked out, then moves them to the fortress in the same pass; now and then the glide put them back at the
hut's coordinates inside the fortress cell, 900 under its floor, and they fell for good (one case run in 4 to 9). Measured
2026-12-23/24 by repeating that teleport in game: the old script with a glide before each teleport fell 73 of 120 in one game,
0 of 80 in another, and on the first to third teleport in six more; with only the script's own earlier glide, 17 of 120 (the
first 17, all at the glide's exact x/y). The converted script with `SetAngle` fell 0 of 80, and its case passes. The falls come
in streaks per game, so one clean game proves nothing. A turn to a fixed
angle now stays `SetAngle`; it is the only such site in Nehrim, Oblivion, Knights, New Vegas, Fallout 3 and Translation.

<a id="gamemode-steps-are-rates"></a>

**Code:** `script_convert/poll_motion.py`, `commands.py:set_pos`/`rotate`,
`TES4Polyfill.SpinAxis`/`GlideAxis`, `tes_runtime/legacy/spin.cpp`.

TES4 ran GameMode every frame, so `set a to GetAngle Z` / `set b to a - 2` /
`SetAngle Z b` turns two degrees per FRAME. Nehrim's wheels, gears, platforms
and trains all move this way (171 sets in 105 scripts). A converted poll runs
every 0.1 s at best, and late whenever the VM is busy, so every motion paced by
it was wrong in game. Three versions failed:

1. **One glide per pass, one step each:** slow (about 20°/s where TES4 at 30 fps
   gave 60°/s) and choppy, because a late pass left the wheel standing still.
2. **The step scaled by the frames the pass stood for, with the glide kept
   between passes and aimed half a step ahead:** the wheel flickered. Each late
   or early pass re-aimed a wheel that was not where the chain expected it.
3. **The same glide sent to TESRuntime through a mod event:** still paced by
   Papyrus, so no better.

What works is MorrowindRuntime's model: a native tick at a steady 30 Hz re-aims
the object one tick ahead every tick. The converter finds each SetPos/SetAngle
whose value is the SAME object's axis read in the SAME pass, plus or minus a
step, and hands the step to `SpinAxis` as a rate per second: × 30 for a
per-frame step, ÷ `TES4_SecondsPassed` when the step itself holds
`GetSecondsPassed`. TESRuntime moves the object from then on, and stops an
axis no pass has renewed for 2.5 pass gaps (never under 0.5 s).

- **Same pass only.** A read inside an `if` counts only for statements after it
  in that branch. Nehrim's intro lift reads its base height once behind a
  DoOnce, and treating that base as a step gave the lift a nonsense rate.
- **Actors keep the Papyrus glide.** The cutscenes turn the player's view with
  per-frame SetAngle, and TranslateTo fights an actor's own movement.
- **The driver keeps its target within two ticks of the 3D,** so a paused game
  cannot bank a jump.
- **Its clock is the engine's frame clock** (`PeerCalls().gameMs`), as the script's passes run on game time. On the wall
  clock, at 25x, Nehrim's signal beam (`MQ14Strahl01Script`) lagged its script by nearly 4 of its 6 seconds: the script
  had ended the rise before it saw the beam above 5300, and MQ14 stayed at 15 (2026-12-23).
- **Without LegacyRuntime,** `SpinAxis` falls back to `GlideAxis` (`TES4Polyfill.RuntimeMoves`). <a id="runtime-name"></a>From
  the merge of the runtimes until 2026-12-23 the scripts still asked for `TESRuntime` 5 or 6, a name no DLL had any more, so
  every object fell back: Nehrim's mine crane (`001CADE9`, 0.4 degrees per frame, 12 a second) went 0.4 degrees every 0.4 s,
  1 a second. A test compares the name with the DLL's.

**Absolute moves go to the same tick.** A SetPos that computes the position
itself (Nehrim's intro lift: a base height read once, plus elapsed time × speed)
has no step to call a rate. With LegacyRuntime, `GlideAxis` sends each
target as a `TES4Track` event. TESRuntime moves the object from where it is
headed to the new target over 1.5 pass gaps, re-aimed every tick, so a late
pass never leaves it standing, and it lands exactly on the script's last target
when the script stops. A reference with no 3D is placed at once, as SetPosition
did.

**TES4 `Rotate <axis> <degrees per second>` is the same rate.** It was a
comment before, so every object it turned stood still (Nehrim 64 calls,
Morroblivion 29, Oblivion 9, including MQ09's bridge and the SEXedPuzStatue
puzzle). Inside a GameMode poll it is now `SpinAxis` at its authored rate; the
Papyrus fallback turns one pass's worth.

<a id="a-spin-ends-at-its-limit"></a>**A spin ends at its limit (2026-12-24).** **Code:** `script_convert/spin_stops.py`,
`commands.py:_spin`, `TES4Polyfill.SpinLeft`/`SpinFor`. TES4 tested the angle every frame, so `If rot > 90 ... set activated
to 0` left the well of Nehrim's MQ16 at 90.1 to 90.3 degrees, and the balls' scripts ask for 89 to 91. Our poll tests ten
times a second and the object turns on for at least 0.5 s after the last pass: the well stopped at 95.7, no beam ever
reached its ball, and the main quest ended there, at any game speed. `rot < 1` after a full turn is a window of a tenth of
a second, which a pass can miss altogether. The converter now pairs each relative move with the tests that end it: an `If`
comparing a moved axis with a number whose body assigns a variable guarding the move. While the test's other conditions
hold, the script works out the seconds left (`SpinLeft`, from the axis the test reads), and within three passes of the end
glides to that very spot, a frame's step past the limit. A move no test names but guarded by the same variable ends with
the tested one (a bridge's end pieces with its middle, the beam with the well), or the parts would come to rest apart.
Range tests on the player's view are no stops. Reach: Nehrim only, and its copy of `MQ16Kugel05Script` in Translation.esp;
0 sites in Oblivion, Knights, New Vegas, Fallout 3 and Morrowind_ob.

<a id="an-angle-stays-within-a-turn"></a>**An angle stays within a turn (2026-12-24).** **Code:** `commands.py:get_angle`,
`TES4Polyfill.AxisOf`. Skyrim's `GetAngleZ` counts on: the same well read 4479 degrees after twelve turns, so `rot < 1`
never held and it turned for good. Every angle test in a poll that moves things expects 0 to 360 (Nehrim 23 tests in 9
scripts, the Shivering Isles' Xeddefen puzzle 18 in 5, Knights' statues 16 in 4), so `GetAngle` in such a poll reads the
angle within one turn. The player's own angle and every other script keep the native read.

## Event / timer conversion
<a id="event-timer-conversion"></a>

- `begin OnAlarm` → `OnCombatStateChanged` guarded `aeCombatState != 0`;
  `OnStartCombat` bodies are guarded `== 1` (the event also fires on combat END).
- `pme` / `sme CODE` take a magic EFFECT CODE, not a shader EditorID: resolve
  code -> TES4 MGEF -> its EFSH (`CrossRefGraph.get_mgef_shader_edid`) and
  `Play`/`Stop` that shader property; no shader found leaves a note.
- Before calling a command unconvertible, grep the vanilla `Data/Source/Scripts`
  `.psc`: `Faction.SetReaction/ModReaction`, `Actor.GetCurrentPackage()`,
  `ObjectReference.PushActorAway` and `GetAnimationVariableBool` all exist
  despite wiki silence (the 2026-07-16 sweep took `;TODO` markers 188 -> 2).
- Bare `begin MenuMode` + `isPCSleeping` (Oblivion's sleep-detection idiom) →
  `RegisterForSleep()` + OnSleepStart/OnSleepStop running the body twice with a
  `TES4_PCSleeping` flag (11 quests incl. MG04 inn ambush, Rufio murder,
  vampirism relied on it). Menu-ID MenuMode blocks stay commented out.
- `GetSecondsPassed` substitutes `_get_update_interval()` (must equal the
  RegisterForSingleUpdate arg or timers run off-rate).
- Converted GameMode loops must not only start on cell attach — an
  already-loaded actor never ticks. They start from an `OnInit` gated on
  `TES4Polyfill.ShouldRunGameMode(Self)`.
- **That gate is cell attachment, NOT `Is3DLoaded()`** (2026-08-01). A disabled
  reference has no 3D, so a 3D-gated poll can never start on one — and the poll
  body is routinely the only thing that ever calls `Enable()` on that same
  reference. See "The self-enable deadlock" below.

### <a id="polled-conversations"></a>Say() timers — `TES4Polyfill.SayLine` (2026-08-16)

**The single design fact.** TES4's `Say`/`SayTo` were **synchronous**: the
engine picked the INFO, started the audio and **returned its length before the
next script line ran**, so every scripted conversation is written as

```
if CharacterGen.speaker == 4 && CharacterGen.convTimer <= 0
    set CharacterGen.convTimer to SayTo player, CharGenMain 1   ; := line length
endif
```

and every other participant waits on that one countdown. Papyrus `Say()` is
fire-and-forget and returns nothing. Every previous conversion tried to
*estimate* the missing number (a topic-max charge at the call site, a "park"
sentinel released by the End fragment, an OnBegin re-charge, per-owner
property bindings, a decay-proof beat companion, a race-safe decrement, an
`If T <= 0` override guard, three End-fragment ordering constraints, quest-
scoped release …) and each estimate had an edge where a line was cut, repeated,
dropped or held. **The rewrite stops estimating: the length comes from the
engine.**

#### The mechanism

* **Every INFO carries a Begin+End fragment pair** (`TES4_TIF__<fid>`, VMAD
  flags 0x03; `build_vmad_info_fragment` and `_info_batch` are both
  unconditional so the two sides can never disagree). Their fixed job:
  `Fragment_1` (OnBegin) → `TES4Polyfill.LineBegan(akSpeakerRef, <measured
  length of THIS line>)`; `Fragment_0` (OnEnd) → the TES4 result script, then
  `TES4Polyfill.LineEnded(akSpeakerRef)` **last**. The hooks carry only the
  speaker — no owner analysis, no property binding, nothing to miss.
* **INFO fragment entries are POSITIONAL, not name-bound.** The VMAD flag
  byte is a bitmask (bit0 = OnBegin, bit1 = OnEnd); the engine binds the Nth
  ENTRY to the Nth set BIT and `FragmentName` is arbitrary, so the Begin entry
  must be written FIRST or the End body runs at line start. Vanilla Skyrim.esm
  has 1,234 Begin-only INFOs, 250 Begin+End (every naming order) and 3,773
  End-only.
* State lives in four script Actor Values **on the speaker** (`Variable07`
  claim, `Variable08` claim deadline, `Variable09` playing line's length,
  `Variable10` speaking deadline; deadlines in game time, see the polyfill).
* A converted `set T to [ref.]Say[To] … topic [+ n]` becomes
  ```
  T = <topic max + 1>                    ; closes this poll's own guard for the ~2s a SayLine can take
  T = TES4Polyfill.SayLine(<speaker>, <topic>, <topic max>) [+ n]
  ```
  `SayLine` **blocks until the engine has begun the line** and returns that
  line's real length **+ an adaptive tail**. The tail must cover the engine's
  own overhead between the measured audio length and the End fragment running
  (dispatch + trailing hold + inter-response gaps); it is stable per machine
  but unknowable in advance (measured here: median 0.35s, p90 0.54s; 11–24s
  under a starved VM), so `LineEnded` records each played-through line's
  overhead into a per-speaker running average (`Variable04`, plus a
  game-wide one on the player) and the tail is that estimate + 0.2s, clamped
  to [0.35, 2.5] (0.8 until anything is measured). A fixed 1.0s cost 0.6s of
  silence on every line (~1.5s audible gaps); a fixed 0.4 repeated lines when
  the VM was slow. Say-driving scripts poll at 0.25s and the pre-charge is
  capped at 2.0s (it is shared with the other speakers' guards, so a stray
  Say costs them at most that). Then the script continues at once, exactly
  as after TES4's `set T to Say`. A Say nothing qualifies for returns **0**
  after a 2s start timeout and the caller's own poll retries — Oblivion's
  behaviour too. Before Saying it waits while the speaker is in the player's
  dialogue menu (Oblivion froze GameMode in menus) or still speaking a tracked
  line (Skyrim silently drops a Say on a talking actor; Oblivion cut the line),
  and it keeps **one waiter per speaker** (a second SayLine returns 0.5 and the
  poll comes back). A `short` timer rounds UP (`Math.Ceiling`).
* **Fragments never write timers.** The owning script's countdown is a plain
  `T = T - dt` again; a fixed override right after the Say (`set convTimer to
  12`) replaces the length before any countdown, exactly as in Oblivion; a
  `set Q.convTimer to Q.convTimer + 2` in an End result lands on the live
  countdown's tail as an after-line pause; `convTimer - .4` "cut him off"
  trims it. None of that needs machinery any more.
* **An ACTOR script's poll skips the pass while the player is in a dialogue
  menu with anyone** — `Self.IsInDialogueWithPlayer() ||
  TES4Polyfill.PlayerIsInDialogue()` (Oblivion's GameMode never ran while a
  menu was open). Skyrim has no "is the player in dialogue" query, so
  `LineBegan` stamps the speaker of any line spoken inside the player's menu
  on the player (`Variable05/06` = FormID hi/lo) and `PlayerIsInDialogue`
  asks that actor. Two in-game failures drove it: the Emperor's
  `speaker == 4 && convTimer <= 0` poll fired during his stage-42 greeting
  (the greeting's End result is what sets `speaker = 0`), its SayLine waited
  for the menu and then spoke a stale "come closer" line exactly as stage
  44's force-greet arrived, which was consumed by a talking actor; and
  Baurus's stage-19 torch line fired INTO the player's conversation with the
  Emperor because a reply's result set stage 19 while the menu was open.
  Quest polls are NOT gated (the conversation countdown lives there; freezing
  it in 2026-08-14 shifted every beat).
* **Diagnostics are built in.** Every SayLine / LineBegan / LineEnded writes
  a `TES4Say …` `Debug.Trace` with real-time stamps; `python
  tools/dialog/say_trace_stats.py` turns the Papyrus log into Say→Begin latency,
  End overhead vs measured length (what SAY_TAIL must cover), pre-waits,
  drops and the dead-air gap between lines. Read those before touching the
  tail.
* Bare `Say`/`SayTo` (no assignment) stay plain fire-and-forget `Say()`
  (Nehrim's 727 hand-timed speech state machines). The measure-then-deliver
  pair (`set L to ref.Say T` / `ref.Say T`) collapses to the SayLine alone.
* The NPC-to-NPC driver (`tes5_import/dialogue/conversations.py`) uses the same
  primitive: `Utility.Wait(TES4Polyfill.SayLine(A, T, fallback) + 0.6)`.

#### <a id="stage-say-waits"></a>A quest stage's Say waits for its line; an INFO's and a callback's do not

`SayLine` blocks until the line begins (0.18s median, 0.84s max for a line the
engine accepts; `SAY_ACCEPT_WAIT` for one it refuses). Where that wait lands
decides which call a site gets:

* **A poll (`OnUpdate`)**: the wait costs only that script's own tick. `SayLine`.
* **A quest stage fragment**: `SetStage` does not return until the stage's
  fragments finish (CK wiki, `SetStage - Quest`, Notes), so the wait lands on
  whoever set the stage, after the line has already started. Nothing audible
  is lost. `SayLine`.
* **An INFO fragment, or an `OnPackageStart/End`, `OnHit`, `OnCombatStateChanged`
  callback** (`DISPATCH_EVENTS`): the line or package transition itself waits.
  `SayLineNoWait`, which says the line and returns the topic's longest line.

Stage fragments used `SayLineNoWait` until 2026-11-17, and that overcharged
the timer. The Emperor's stage-16 "You ... I've seen you ..." (INFO
`00032B11`, 3.06s) was charged CharGenVoice's longest line, 5.85s. Stage 17,
gated on `convTimer <= 0`, then started about 2.8s late, which played as a
silent gap before his "Let me see your face..." force-greet. Oblivion.esm had
4 stage-fragment sites (`QF_Charactergen` 2, `QF_SE06` 2) and 22 in callbacks,
which still use `SayLineNoWait`.

#### <a id="a-result-that-waits-for-a-say"></a>A result that waits for a Say runs beside the talk

**Code:** `script_convert/spoken_stage.py`, `pipeline._end_watch`.

The Dialogue Menu goes on only when the line's OnEnd fragment has returned (1.6.1170 0x5e1e50 clears the manager's
`+0xba` as it runs the fragment, and 0x5e1ba0 does nothing while it is 0). SE06: "I'll help you. Let's go." sets stage 50, whose
fragment says Kaneh's battle cry with SayLine. SetStage returns after the fragment, SayLine waits until Kaneh is
out of the conversation, and the conversation waits for the OnEnd: it stayed open until SayLine gave up after 600 s
(`SAY_HOLD`), or until the player pressed Tab. Seen 2026-12-28 in `se06_kaneh_plans`, 3 of 3; earlier passes took the
10 minutes within the step's limit.

An INFO whose result sets a stage that says a timed line (`set T to ref.sayTo ...`, `CrossRefGraph.saying_stages`) now
only reports in its OnEnd. OnBegin, which already runs on its own stack until the line is over, then runs the result, with
the line counted as ended first, because SayLine waits for that too. Nothing else changes: Oblivion.esm has 4 such stages, set by six lines (CharacterGen 2,
SE06 2).

#### Why results stay in the END fragment

Oblivion ran an INFO's result script when the line **finished**. The evidence
is the CS wiki's own scripted-conversation recipe (`How do you set up a
scripted conversation between two or more NPCs?`): it has each result write
`set <quest>.convTimer to <duration of sound file +/- a few seconds>` "to
further refine the timing between this dialogue and the next, and allowing for
momentary pauses" — an after-line pause, which is only meaningful if the
result runs at the end (at line start `set T to Say` would overwrite it). MQ04's
`set MQ04.convTimer to MQ04.convTimer + 2 / + 3 / + 10` beats and CharGen's
`convTimer - .4  ; cut him off` are the same idiom. So OnBegin only reports;
the sequence gate (`_sequence_gate`, applied only when the body itself steps
the counter it is conditioned on) still protects against a mid-line re-seed.

#### Measured in game (2026-08-16, CharacterGen 30-50, `TES4Say` traces)

* Say→Begin latency **0.14–0.26s** when the engine takes the line.
* End overhead (End fragment vs measured audio) **0.4–0.72s** for single
  lines — so a 0.4 tail was genuinely too small and 1.0 leaves ~0.3s.
* **The player can skip a menu line** (click through) and **exit the menu**
  mid-line; Skyrim then runs the skipped line's End and the next line's
  Begin in the SAME frame, End sometimes second. An unconditional clear in
  `LineEnded` wiped the flag of the line that had just started; the speaker's
  own poll saw him idle, and its `Say()` **INTERRUPTED the live line — a Say
  on a talking actor is not always dropped, it can cut the line, and the cut
  line's End result is lost** (`CGEmperor09`'s `setstage 43` → birthsign
  menu never opened). Hence the length-matched clear.
* A Goodbye reply keeps playing after the menu closes; `IsInDialogueWithPlayer`
  goes false at once. Hence `PlayerIsInDialogue()` also holds while the last
  dialogue speaker is still speaking, and QUEST polls are gated too (stage
  `45 → 50` fired from the quest poll mid-dialogue and sent Baurus in).
* **The Papyrus VM starves easily** (`Update budget: 1.2ms` per frame in the
  log). With the dialogue gate on every poll (~210 quest polls at 0.1s +
  every actor poll), from the START of CharacterGen the End fragments of 1–2s
  lines ran **11–17s late**, the VM dumped stacks, SayLine's 10s busy margin
  expired first and "Yessir" played twice. Only scripts that speak carry the
  gate now (153 in Oblivion), the busy deadline is length+30s (it only bounds
  a lost End), the pre-charge is capped at 3.5s (it is shared with the other
  participants' guards), and the start timeout is 1.5s nominal (each
  iteration is a VM turn, so it stretches with load). Same code from a stage-30
  save had 0.4–0.7s End overhead — load, not logic, was the difference.
* Right after an ambush, `Say(CharGenMain)` on Glenroy was refused for ~20s
  while his HELLO greeting bark did play (combat/search state — traces now log
  `inCombat`/`weaponDrawn`); the first Say after a busy wait was dropped
  because the End fragment was still returning — hence the 0.25s wait.

#### What was measured (Oblivion.esm)

397 timer-assigned Say sites in 207 scripts over 275 topics (+28 in QUST stage
results, 1 in an INFO result); 409 bare Say sites; Nehrim: 0 timer-assigned,
727 bare. Only 6 INFO results write a Say timer (MQ04's three beats, the
CharGen `- .4`, one `= 1`, one unrelated `timer = 0`).

#### Traps

* `Utility.GetCurrentRealTime()` restarts with the process, so a deadline
  stamped in one session is garbage in the next — deadlines are game-time
  days at the current TimeScale (`_GameDays`).
* A dead SayLine thread (mod update, script removed) would hold the per-speaker
  claim; the claim is renewed every 0.1s and expires 5s after the last
  renewal, so it can never strand a speaker.
* A lost End (actor killed or unloaded mid-line) expires the speaking state
  `length + tail + 2s` after Begin — a stale busy flag costs one line's length,
  never a stall.
* If OnBegin ever fired *before* the audio started by more than SAY_TAIL, the
  guard would reopen while the audio still played and the same speaker's next
  SayLine would wait on the busy flag (bounded) before Saying — no repeat is
  possible because the state has advanced by then, but the pause would show.
  Raise `SAY_TAIL` in `TES4Polyfill.psc` if that is ever observed.

#### <a id="sequenced-fragment-surgery"></a>Sequenced fragment surgery — `conversation_sequence.py`

**Code:** `script_convert/conversation_sequence.py`, consumed only by
`pipeline._info_batch`.

A polled conversation is a **sequencer**: each INFO is gated on an exact
counter (`GetQuestVariable CharacterGen.convCount == 8`) and its result script
steps that counter to hand the turn to the next line. Because TES4's `Say` was
synchronous the whole body ran in the frame the line STARTED; running the same
body at OnEnd breaks it four different ways, each fixed by one helper.

- <a id="sequence-gate"></a>**`sequence_gate` — the counter is re-seeded
  out-of-band.** Quest stages re-seed it ("make sure we're at the right spot",
  10 of them in CharacterGen alone) and those stages fire off *package
  completion*, which lands whenever the actor arrives, not when the line ends.
  A re-seed landing mid-line makes the in-flight line's `+1` overshoot:
  CharacterGen stage 12 sets `convCount=8` for "What's this prisoner doing
  here?" while line 7 is still audible, line 7's fragment makes it 9, and the
  cell-door exchange never plays (runtime trace: `FRAG 00032B0A cnt=8` →
  `cnt=9 spk=0`). Gating the fragment on the counter the INFO itself requires
  makes the re-seed authoritative. Applied **only** when the body actually
  steps that counter — a line the quest script advances for is not a sequencer
  and must never be gated.

- <a id="remote-write-runs"></a>**`hold_runs` — a run of writes to another
  script is one step.** Oblivion ran one script at a time, so `set Q.speaker`,
  `set Q.target`, `set Q.convCount` in a stage result and the same three in a
  line's result could not mix. In Papyrus each is its own call into the owning
  script and two fragments interleave: measured in run 17d (failure snapshot
  of `chargen_renote_at_marker_a`): `convCount=9 Speaker=2 Target=4`, the
  stage-12 reset (`speaker 2, target 3, convCount 8`) crossed with the
  Emperor's line handing over (`+1, speaker 2, target 4`), after which no
  line qualifies and the scene stalls (about 1 run in 7). Every script that
  carries an add helper (`TES4Add_<var>`) also carries `TES4Hold` /
  `TES4Release`; a stage fragment's run of two or more plain writes to such
  a script, and a line's OnBegin handoff (its gate test included), sit between
  them. The hold wraps only plain writes, never a call, so it cannot nest;
  a release lost to an aborted thread frees itself after 100 waits of 0.01 s.
  Every converted script's runs are held, not only fragments: the MQ09
  skeletons' OnDeath writes `timer`, `ghostRef`, `ghostTarget`, `lastBlade`
  into MQ09 as four calls, and MQ09's poll could read `ghostRef` set with
  `ghostTarget` still None. The owner's poll pass therefore also skips while a
  hold under 1 s old (`TES4_heldAt`) is taken. Oblivion.esm: 40 more scripts
  hold a run, 87 polls carry the check; `tests/test_script_remote_holds.py`.
  This was first blamed for the first MQ09 ghost never greeting (run 60b); later
  runs showed MQ09's branch ran and moved it, and the real cause was the
  restraint (next entry).
  **Frame counters** (`script_convert/remote_adds.py`). Two scripts' GameMode
  blocks reacting to the same state add in ONE Oblivion frame; converted, they
  are two separate polls and the owner's pass can read the value in between.
  SE03A (run si_8a): at the Gnarl's StartMeUp 8 Lewin and Syndelius each add 1
  to `OrcRoom1` (0 -> 2), and Grommok's talk chain later sets exactly 1, which
  fires SE03AScript's `OrcRoom1 == 1` block (stage 15, `PackGromExit 1`) once.
  The quest's 0.5 s pass landing between the two adds fired it early and again
  at Grommok's 1, after his chamber-one done block had moved him, so he walked
  back to chamber one. A variable GameMode blocks of 2+ scripts add a plain
  number to, and that nothing counts down with `GetSecondsPassed` (a timer's
  padding is not a count), is a frame counter: its add stamps `TES4_addedAt`
  once per owner pass, and the owner's pass waits until 1 s after it.
  Oblivion.esm: 7 (Arena combatantsKilled, Damalacath doorsOpen, Dark10
  assassinsPurified, Dark11 draconisKilled, MS18 monstersKilled, SE03A
  OrcRoom1, SE11 C2AFlameStatus); the chargen / MQ06 `convTimer` paddings are
  left alone. si_8b: stage 18 with `PackGromExit` 0 all through.
  `tests/test_script_frame_counters.py`.
- <a id="setrestrained-is-restrained"></a>**`setrestrained` is Skyrim's
  `SetRestrained`, and a release hands over its package first.** Measured in
  two new-game runs with per-tick reads of MQ09's first ghost (60a, ghost
  watch 2): stage 10 restrains the four ghosts and MQ09Script frees the first
  only after a 3 s timer, then `addscriptpackage MQ09GhostBladeToPlayer`. The
  converter wrote `SetDontMove`, which per the CK wiki only stops an actor
  being pushed: right after the move the ghost walked off on its list package
  `MQ09GhostBlade01ToShrine` (358, 931, 2056 from the player), left the cell,
  was placed on its Shrine marker, and never greeted. `TES4Polyfill.
  SetRestrained` calls Skyrim's `SetRestrained` ("will not move ... but will
  continue to think ... and go into dialogue"); a release also clears
  `SetDontMove`, so an actor restrained by an older build's save goes free.
  With that the ghost held (154.58 at 0 and 20 ticks), yet still reached the
  Shrine: the release and the `addscriptpackage` after it ran in one frame in
  Oblivion but are separate Papyrus calls, so the freed ghost took its list
  package first. `release_order.arm_before_release` emits a release directly
  followed by an AddScriptPackage on the same actor package-first (MQ09Script,
  MQ15AnaxesDoorSCRIPT, CPRollingRock01SCRIPT). That passed 2 of 3; two more
  causes, measured on kept games:
  1. **Skyrim's MoveTo drops a restraint** (life state 6 -> 0, actor +0xC8
     bits 21-24) when the actor's package is moving it. The first ghost's
     ToShrine is valid from its skeleton's death (GetDeadCount > 0), so
     MQ09Script's `ghostRef.MoveTo` freed it. A restrained ghost on no moving
     package kept the restraint across MoveTo and loading. Fix: the polyfill's
     `SetRestrained` lists restrained actors in the import-owned FormList
     `TES4Restrained`, and a converted non-player `moveto` is
     `TES4Polyfill.MoveTo`, which restrains a listed actor again after the move
     (measured: re-restrained after the move, the ghost stayed 42 away). 259
     Oblivion scripts move through it, 21 restrain.
  2. **Release and hand-over must land together.** Package-first (the
     swap above) armed ToPlayer while the ghost was still restrained; in a
     full run it ended at once and its OnEnd disarmed it, so after the release
     the ghost stood unarmed on ToShrine (MQ09 checkpoint + console kill:
     deterministic). Release-first let ToShrine run in between. Fix:
     `release_order.release_into_package` merges the pair into
     `TES4Polyfill.ReleaseIntoPackage`, which turns the actor's AI off, arms,
     releases (the release also re-evaluates), turns AI on and evaluates once
     (MQ09Script, MQ15AnaxesDoorSCRIPT).
  Before: mq09_first_blade failed 3 of the last 4 full runs, and the console
  reproduction every time. After: replays 3 of 3 and the console reproduction
  opens the ghost's conversation beside the player. A console `setrestrained 1`
  did NOT stop the ghost walking a package already running (347 -> 2004), so
  Skyrim's restraint holds an actor only until a moving package starts.
  `tests/test_script_restraint.py`.
- <a id="redress-after-inventory-change"></a>**An item call that moves armor on
  an actor re-dresses it (`redress.py`, `TES4Polyfill.Redress`).** Oblivion
  re-scores an NPC's inventory when it changes and wears the best piece per
  slot; Skyrim never does. MQ05 stage 20 takes Baurus's Blades armor away so he
  can go undercover, and Oblivion dresses him in the LowerShirt11 /
  LowerPants08 he carries; MQ06 stage 10 hands the armor back with `addItem`.
  Converted, he stood bare-chested in loincloth, boots and bracers from MQ05 to
  the end of the main quest (2026-11-17 recording: the Bruma chapel, the Great
  Gate, Cloud Ruler, the finale). Each run of `AddItem` / `RemoveItem` /
  `RemoveAllItems` on one non-player reference that names an Armor property
  (or removes everything) is followed by one `TES4Polyfill.Redress(<ref>)`,
  which walks the actor's inventory (SKSE `GetNthForm`) and equips per slot in
  the importer's outfit order: upper body first, armor over clothing, then gold
  value ([upper-body-first](tes5_import_actors.md#upper-body-first)). Jewelry,
  the player and dead actors are left alone. **The equip is locked**
  (`abPreventRemoval`): measured on Baurus at Luther Broad's, an unlocked
  `equipitem LowerShirt11` read `GetEquipped 0` straight away (the NPC's AI puts
  its outfit back), while the locked one held, also across a move from Luther
  Broad's to Cloud Ruler Temple. Because a locked piece is not swapped out by the
  AI, each equip first unequips whatever is worn in the new piece's slots
  (SKSE `GetWornForm`).
- <a id="lost-line-ends"></a>**`_end_watch` (pipeline.py) — a line's result
  must not depend on the player hearing it.** Measured in run 23c (the Blades'
  welcome at Cloud Ruler Temple, player left at the gate ~3,000 units away):
  every line's OnBegin ran (`MQ04.convCount` reached 16) but no OnEnd did
  after the "Hail" lines -- stage 43 ("Jauffre.", OnEnd of INFO 00037C3C) and
  44 never came, and Jauffre and Martin still carried their line lengths in
  Variable09. Oblivion ran a result script whether or not the line was
  heard. So an INFO whose OnEnd has a body counts lines begun and not ended
  (`TES4_pending`), and its OnBegin waits the line's length plus 3 s (12 s
  for an unvoiced line) and then runs `Fragment_0` itself if the count is
  still up; a real OnEnd that arrives afterwards finds the count at 0 and
  returns. The count, not a flag, keeps overlapping speakers of ONE INFO
  apart (six Blades say the same "Hail"). NOT yet confirmed in game by the
  user.
  OnEnd also waits (at most 2 s, `TES4_stepped`) until its OnBegin's steps are
  done. Run 57c: Mankar's 0001F876 ("Praise be to your Brothers ...") was cut at
  once and never heard, yet `MQ06.mankarSpeech` stood at 3 with `nextSpeaker` 1,
  a state no authored line can leave (Mankar has no line at 3; Ruma speaks only
  on `speaker == 2`), so the speech stopped for good. Reading: the OnEnd of the
  cut line ran while OnBegin was paused in its calls, found the counter still at
  2, judged the turn not its own and skipped `nextspeaker = 2`; OnBegin then
  stepped 2 -> 3, and its own fallback found the count already spent. (Cut, most
  likely, by Mankar's next poll Say: SayLine had given up before the engine
  began the line.) Failed in 1 of 7 runs of the speech; not reproduced on demand.
  <a id="one-begin-per-response"></a>**A line spoken without the Dialogue Menu fires OnBegin once per
  response, OnEnd once** (traced 2026-12-22, Nehrim INFO 001D8709, Kalrador's seven-response force
  greet: begins 13.1 and 16.6 s apart, the lengths of its first two responses, one OnEnd after the
  third). Each begin counted as a line whose end was lost, so its fallback ran the result again: three
  star maps in the player's pack in 3 runs of 6, all seven at a full hearing. An INFO of several
  responses therefore keeps its speaker (`TES4_speaker`): a begin by the same one while the line is
  pending returns at once. That also keeps the say-once test (`TES4_firstSay`) and the counter steps on
  the first begin. Not covered: an INFO whose OnEnd has no body has no pending count, so its OnBegin
  steps still run per response (Nehrim 8, all harmless: 0 -> 1 globals and one SetStage).
- <a id="turn-handoff"></a>**`split_turn_handoff` — the handoff cannot wait for
  OnEnd.** In TES4 the result script set `convCount`/`speaker` and charged
  `convTimer` in the frame the line started, so the next speaker's guard
  (`speaker == N && convTimer <= 0`) was already open and only the timer paced
  him. Emitting the handoff at OnEnd makes every line pay a serial round trip
  (measured, `temp/chargen_rec_5.log`):

  ```
  79.11  LineBegan Renault len=2.06     <- line starts
  81.54  LineEnded Renault              <- 2.43s later
  81.57  request   Baurus ("Yessir.")   <- only now does he ask
  ```

  Only the counter step and `speaker`/`target` literal writes move to OnBegin.
  Stage advances, AddTopic unlocks and item/faction changes stay in OnEnd:
  those are consequences of the line having been DELIVERED, not of whose turn
  it is.

- <a id="stepped-gate"></a>**`stepped_gate` — OnEnd must test the STEPPED
  value.** Once OnBegin performs the handoff the counter has already moved, so
  the original `convCount == 8` is false by OnEnd and the rest of the body —
  item grants, faction changes, the author's other writes — would be silently
  dropped. The compared value is shifted by the same delta the step applies.

- <a id="stage-advances-survive"></a>**`split_stage_advances` — a stage advance
  must survive a REJECTED turn.** The gate originally swallowed the fragment's
  `SetStage` too, and that line is frequently the only path to the next quest
  beat: a package-completion re-seed landed while CharacterGen line 11 was
  still audible, line 11's End fragment was rejected, its `SetStage(13)` never
  ran, and the quest stalled forever — the Emperor greeted generically and
  offered only 'Rumors', with nothing in the Papyrus log because a rejected
  gate is silent by design. Advances are lifted OUTSIDE the gate behind a
  `!GetStageDone(N)` guard: stage N already set → skipped; turn rejected but
  the advance still owed → it runs. The guard was `GetStage() < N` until
  headless run 29q (2026-11-14, not yet confirmed in game by the user): MQ12
  sets 25, 26 and 27 while it already stands at 30, so the last line of the
  Jauffre / Martin exchange never set 26. Only TOP-LEVEL
  `<quest>.SetStage(<literal>)` lines are lifted.

- <a id="writes-before-setstage"></a>**`state_writes_before_setstage` —
  `SetStage` runs its fragment INLINE.** Those fragments call
  `EvaluatePackage()`, and the engine arbitrates packages against whatever
  state is committed at that instant, so a `speaker`/`convCount` write placed
  after the SetStage is invisible to it. CharacterGen stage 18 showed it
  directly: the package was selected then kicked back within the same second
  (`PKGSTART 04D84D` → `PKGCHANGE` back to `032B14`), and whether it stuck
  varied run to run purely on engine latency. Only literal assignments are
  hoisted, and only from a FLAT tail — a nested block after the SetStage may
  depend on what the stage did, and `classify` is the shared barrier (it also
  stops on a `Return`, which this pass's own regex did not; measured: no
  fragment body has one in the tail, 0 of 75,170). Hoisting a write above the
  SetStage can strand it below a `Start()` on the same quest, the one
  reordering that silently destroys it — Skyrim's `Start()` resets every Auto
  property, losing the seeded value (`ArenaICGrandChampion`'s `CrazyIdea`, 2
  sites) — so `hoist_quest_start_above_writes` re-establishes that invariant on
  the reordered result. That is a fixup of this pass's own output, not a second
  pass over the script.

The two narrow regexes exist for the same reason. `_STATE_WRITE_RE` matches a
bare literal assignment or a counter step on ITSELF — no calls, nothing whose
value depends on anything a `SetStage` could change, because 13 CharacterGen
stage fragments re-seed `convCount`. `_HANDOFF_WRITE_RE` matches a bare literal
assignment to a field whose name says it selects the next talker.

## Magic / condition helpers
<a id="magic-condition-helpers"></a>

- <a id="magic-effect-visuals"></a>`pme`/`sme` (PlayMagicEffectVisuals) take a
  MGEF code and show that effect's **model**, never its shader (scripts call
  `pms` beside it for that). Oblivion.exe's handler (0x512ca0) builds a
  `MagicModelHitEffect` (constructor 0x69e4f0) from the MGEF's model path and
  the duration, default -1; `sme` (0x512fa0) removes it by model. Skyrim's equal
  is a Visual Effect: `magic_art.write_script_visuals` writes one RFCT,
  `TES4Visuals_<code>`, for each MGEF with a model, over the hit art the spells
  already use, and the script emits `TES4Visuals_<code>.Play(ref, dur)` or
  `.Stop(ref)`. An effect with no model has nothing to show and becomes a note;
  one whose model has no hit phase (`FIDG`, `TURN`) gets a Visual Effect without
  art, which shows nothing, as in Oblivion.
- `HasMagicEffect X` on an MGEF → `ref.HasMagicEffectWithKeyword(TES4FX_x)`,
  and `IsSpellTarget S` → the same test on S's first effect with an MGEF
  record: the converted spell carries a copy of the effect, and only the
  family keyword is shared
  ([effect families](tes5_import_magic.md#effect-families)).

## Reaching 100% compile (2026-07-28, 42 → 0 failures)
<a id="reaching-100-compile"></a>

Nehrim 2620/2620 and Oblivion 15959/15959 now compile. The failures clustered
into a few generic causes, all fixed in the converter rather than per-script:

- **Comma-form token on a zero-arg command.** Passing `StopCombat, Player`'s
  `Player` as an argument gave "function takes 0 parameters not 1". The fix
  here promoted it to the RECEIVER, which the bytecode later disproved: the
  statement form now DISCARDS it
  ([why](#comma-argument-is-discarded)). `_ZERO_ARG_REF_FUNCTIONS` (derived from
  the empty-argument `ref.` rows of `docs/reference/skyrim_commands.md`) names
  the commands. **When widening the
  bool-comparison regex, keep the `\b` and the mandatory separator** — without
  them `GetDead` matched the prefix of `GetDeadCount` and split off `Count` as an
  argument across 28 scripts.
- **A local variable may shadow `player`.** `StartCelleAufzugTriggerZone01Script`
  declares `Short Player` as its own trigger flag; substituting the keyword gave
  the un-assignable `Game.GetPlayer() = 1`. Locals win in a VALUE position but
  never as a **receiver** (a Short has no methods) and never inside
  `IsActionRef`, whose operand is always a reference — hence
  `_convert_ref(..., as_receiver=True)`.
- **Property names must key on the CANONICAL EditorID.** TES4 lookup is
  case-insensitive, so `SetEssential Kornderbraumeister` refers to
  `KornderBraumeister`; keying on the local spelling created a second
  `_property_refs` entry differing only in case, and since Papyrus is also
  case-insensitive the two declarations collided and the typed one lost.
  Where the EditorID collides with one of the script's own variables (MQ19Script
  has an `Int narel` beside the NPC_ `Narel`), `_actor_base_property()` mints a
  `<Name>Base` property and `resolve_property_formid` strips the suffix to bind it.
- **A mapped GLOBAL call takes no receiver.** `Player.DisablePlayerControls`
  emitted `Game.GetPlayer().Game.DisablePlayerControls()`. Any `FUNCTION_MAP`
  target starting `Game.`/`Utility.`/`Debug.`/`Math.` drops the TES4 receiver.
- **`as` binds tighter than arithmetic.** A trailing `as Int` only types the whole
  expression when no bare operator precedes it; `A - B.GetValue() as Int` is
  `Float - Int`. Also: a plain Float→Int copy (`ihour = vtime`) needs the cast
  just as much as an expression does, and OBSE `let` needs the same coercion
  `set` already had.
- **No-equivalent handlers must return a BARE literal.** These sit inside larger
  conditions, where a trailing `;` comment swallows the rest of the line
  (`If True  ;(False ;NE: ...)`). Push the note to `_line_comments` instead.
- **Match no-equivalent FAMILIES by pattern, not by name.** Enumerating OBSE
  commands one per build is how `disableKey` and `setMenuFloatValue` each survived
  to fail alone. `con_*`, `get/setMenu*`, and the input family are prefix-matched,
  and the bare-read router honours those prefixes without a `FUNCTION_MAP` entry.

New native equivalents found (always check before declaring one absent):

| TES4 / OBSE | Papyrus | Note |
|---|---|---|
| `GetDeadCount <base>` | `ActorBase.GetDeadCount()` | Exact match. Previously emitted a literal `0`, silently disabling **152 quest gates** (126 of them `== 1` checks that became `0 == 1`). |
| `SetEssential` | `ActorBase.SetEssential(bool)` | On ActorBase, not Actor. |
| `PositionWorld x y z ang ws` | `SetPosition` + `SetAngle` | No worldspace param; dropped. |
| `ForceFlee` / `Flee` | `SetActorValue("Confidence", 0)` + `EvaluatePackage()` | Skyrim drives fleeing off Confidence — the engine's own mechanism. |
| `GetAttacked` | `Actor.IsInCombat() as Int` | |
| `IsInAir` | `Actor.IsFlying() as Int` | |
| `con_Save` | dropped | See [console saves are dropped](#console-saves-are-dropped). |
| `DispelSpell` | `Actor.DispelSpell(Spell)` | Actor-only — must NOT sit in `_OBJREF_SHARED_FUNCTIONS`. |
| `$var` (OBSE) | `(var as String)` | `$` is not even a legal Papyrus character. |
| `string_var` / `array_var` | `String` | Missing from `TYPE_MAP`, so the variable got **no declaration at all**. |

Genuinely absent (inert `;NE:`): OBSE UI/menu (`get/setMenu*`), raw input
(`isKeyPressed*`, `disableKey`, `getControl`), console commands (`con_*`),
INI access (`Set/GetNumericINISetting`), `getCrosshairRef`, `getObjectType`
(Skyrim's form-type numbering differs entirely), `GetStringGameSetting` (Papyrus
has only the numeric getters), `SkipAnim`, `getPackageTarget`, and
`UnlockAchievement`. An OBSE `forEach … loop` suppresses its **whole body** — the
body reads an iterator that cannot exist.

A cross-script write to a variable the owner never declares
(`AutoSaveQuest.ReadyForAutosave`, 3 scripts) is **dangling in the original mod**.
Oblivion ignored it; Papyrus fails the whole file, so it is commented out.

## Syntax traps found via Nehrim (2026-07-20, 50.5% → 98.4% compile rate)
<a id="syntax-traps"></a>

- **`;/` opens a Papyrus BLOCK comment** (closed by `/;`). Oblivion scripts use
  `;//////...` banner rules constantly and TES4 had no block-comment syntax, so
  every banner swallowed the rest of the file. The compiler only reports this as
  `unexpected end of file` at the LAST line, and one unterminated banner in a
  widely-extended base script cascaded into ~300 downstream failures.
  `_postprocess_lines` pads a space after the `;`.
- **Oblivion accepted a comma between a command and its first argument**
  (`IsActionRef, Player`, `MessageBox, "text"`, `SetPCExpelled Fac, 1`).
  `_emit_function` strips a leading comma once for all handlers; the expression
  router also matches `^(\w+)(?:\s*,\s*|\s+)(.+)$`. Handlers that
  `split(None, 1)` must still `rstrip(',')` the token.
- **TES4 EditorIDs may start with a digit** (`1Feuerball`, `01SetBonus...`);
  Papyrus identifiers may not. Regexes anchored on `^[a-zA-Z_]` silently skipped
  these, leaving the raw name in the output. Use `^\w+` and exclude pure digits /
  `(?!\d+\.)` so float literals still parse. `_safe_property_name` strips the
  leading digit for the declaration, so call sites must go through the same
  lookup or the two disagree.
- **`"EditorID".Function` (quoted ref)** is valid TES4 and appears in 143 Nehrim
  scripts. Unquote before the ref patterns run, or the call is emitted as a
  property access on a string.
- **Anything unparseable must be emitted COMMENTED**, never as bare code — TES4
  uses `-----` separator rules, which parse as a prefix expression.
- A `FUNCTION_MAP` entry with a `None` Papyrus name normally falls through to the
  EditorID lookup on purpose (bare `getSecondsPassed` etc. are rewritten by later
  passes; routing them early TODO's them mid-expression and leaves
  `timer = timer - `). Bare-read commands that have no such pass belong in
  `_BARE_NO_EQUIV_COMMANDS`.
- `Activate` conversions: bare `Activate` → `(akActionRef/self, true)`. Passing
  `Game.GetPlayer()` produced door/lockpick/teleport storms.
  - TES4 `Activate [ActionRef] [RunOnActivateFlag]`: a bare `Activate` inside
    OnActivate/OnTrigger is the default activation by the ORIGINAL activator and
    must NOT re-run the script's own OnActivate, so it keeps the `true`
    (`abDefaultProcessingOnly`; without it the call recurses forever). Only
    `RunOnActivateFlag == 1` may re-enter OnActivate and omits the `true`.
  - `X.Activate` (explicit ref, no args) is X activating ITSELF (quest fragments
    opening secret walls) → `X.Activate(X, true)`; in a TopicInfo context a bare
    `Activate` → `Activate(akSpeakerRef, true)`.
  - Why it mattered: once NPCs could pathfind, `AutoClosingDoor`/`AutoCloseDoorLock`
    (and 266 other scripts) re-activated doors NPCs had used as the PLAYER, so load
    doors teleported the player and locked doors opened the lockpick UI. The handler
    sits in `converter.py` before the `FUNCTION_MAP` lookup; `activate` is not in
    `_DEFAULT_ARGS`.

### An item is picked up once
<a id="an-item-is-picked-up-once"></a>

**Code:** `script_convert/assemble.py` (`_picked_up_once`)

An OnActivate whose bare `Activate` runs on every path is a passthrough: no `BlockActivation`, so Skyrim's own
activation runs as well as the script's `Activate(akActionRef, true)`. On an item that is two pick-ups. In Treomar's
temple (Nehrim MQ11) one click on an activation stone (`TreomarAktivierungssteinScript`, MISC) put two in the
inventory, 4 stones out of 4 (2026-12-22). The converted body of an item therefore leaves the `Activate` out.

Reach, by the scripts whose passthrough sits on an item that is no book: Nehrim 8 (`TreomarAktivierungssteinScript`,
`NQGer02SteintafelSCN`, `WerkzeugStabileSchaufelScript`, four `ItemNotification*Script`, `MQ04RafusKeySCN`), New
Vegas 1 (`VCG02TargetSCRIPT`), Fallout 3 1 (`MQ04BrochureScript`), Oblivion and Knights 0. Books keep theirs
([read books](#carried-items-and-read-books)); doors, containers and actors were not measured.

The same holds for the script of a Fallout radio (an activator with `RNAM`): its activation switches the radio, so two
switch it back ([world radios](tes5_import_radio_falloutnv.md#world-radios)).

Not handled: a `Return` ahead of the top-level `Activate` swallows the click on that path in TES4, but the block still
counts as a passthrough (Nehrim `MQ11AspheronSCN`, `MQ34EliathSchwertNoPickup`, `MQ19PalaceDoorScript`; Oblivion
`Dark05MotierreDoorScript`, `SE10DSScript`; New Vegas 3).

### The last activator outside OnActivate
<a id="last-activator"></a>

A bare `Activate` (or `GetActionRef`) in a GameMode block means the object's
LAST activator: Nehrim's mining rocks and dig sites (`WerkzeugSteinSchuerfenScript`,
`WerkzeugSchatzErdhaufenScript`) play the swing in OnActivate, then a second
later `Activate` opens the container for the player. OnUpdate has no action-ref
parameter, so this emitted `Activate(None, true)` — a container opened by
nobody. A script with an OnActivate block now records `TES4_LastActivator =
akActionRef` first thing in OnActivate, and every event without an action-ref
parameter reads that variable. Scripts without OnActivate keep `None`/`Self`.

Before anyone has activated the object the variable is None, and a TES4 bare
`Activate` then has nobody to hand the activation to; the converted call sits
inside `If TES4_LastActivator`. Fallout 3's Protectrons showed why:
`OnPackageEnd ProtectronNotActive` runs `Activate` ("to get pod to close
behind me"), the [package-done repeat](#onpackagedone-repeats-while-the-package-stays) runs that body
every 0.1 s, and ten Protectrons never activated by a pod logged 86,953
"Action ref cannot be None" errors with stack dumps in one CG02 test run.

## OBSE constructs (Nehrim depends on these heavily)
<a id="obse-constructs"></a>

- **User-defined functions**: `begin Function{ a, b }` + `Call <ScriptName> arg1,
  arg2` (first arg space-separated, rest comma-separated; param list may use
  EITHER separator). Converted to a Papyrus method named `TES4Call` on the callee
  script, reached through a property typed as that script. NOT `Global` — the
  bodies read the script's own object properties.
  - Params must NOT also be emitted as auto-properties; the parameter would
    shadow the property while callers write neither, so the body reads a
    permanent 0.
  - A TES4 `ref` param is an untyped handle: type it from USAGE (convert the body
    first, then read `_property_refs`), else `Form`. Typing it
    `ObjectReference` — the literal translation — rejected all 170 call sites
    that pass a Spell.
  - `SetFunctionValue X` sets the result and does NOT end the function; see
    [below](#set-function-value).

### SetFunctionValue keeps running
<a id="set-function-value"></a>

OBSE's `SetFunctionValue X` stores the result; the function continues to its
`return` or its end. The converter assumed a `return` always followed and
dropped the value otherwise — `HMSfromFloat24h` ends `SetFunctionValue sTime`,
`sv_destruct sTime`, `end`, so Nehrim's wait menu got no time string. It also
typed every result `Int`. Now `SetFunctionValue X` → `TES4_Result = X`, every
`return` → `Return TES4_Result`, a trailing `Return TES4_Result` closes the
function, and the first value's type is the return type (`String` here).

### A function script is hosted on its own quest
<a id="udf-host-quest"></a>

Converting the function was only half of it: the callee property must be FILLED
with a record carrying the script. The fill resolves the script's EditorID to
the SCPT's own FormID, and no Skyrim record lived there, so every property read
`None` — Nehrim's 474 calls (244 of them `GlobalScriptExpGained`, the XP
awards) all logged `Cannot call TES4Call() on a None object`, while every
script still compiled. The July OBSE audit had marked `Call` "handled" from
compilation alone.

- A script with a `begin Function` block is HOSTED as a quest script
  (`cross_ref.hosted_script_type`), so it `extends Quest`. The detector must
  match both SCTX spellings: the CLI scan sees export-escaped `\n`, the
  importer's parsed records carry real CRLF — matching only the first made the
  scripts `extends Quest` while no host quest was written.
- Two of the 25 Morroblivion functions DO use `Self` (`fbmwMoveToFunct` calls a
  bare `MoveTo`, `JDLevitate` plays a sound on it), which the next section covers.
- The importer writes one never-started QUST per function script at the SCPT's
  own FormID (`object_scripts.write_udf_host_quests`), so the fills callers
  already carry resolve. No FormID moves: source SCPT ids are reserved against
  derived ids and nothing else occupied them.
- A never-started quest still works: the CK wiki's OnInit page says quest
  scripts initialise at game startup, before and independent of the quest
  starting.
- Script variables are properties, and that is RIGHT: xOBSE
  (`FunctionScripts.cpp`, `FunctionContext`) reuses the function's one
  persistent event list unless the call is recursive, so values carry over
  between calls.
- `vmad_property_typecheck.py --cross-master` checks script-typed properties for
  existence; it reports this defect as `<no such record>`.

### A user function's `Self` is its calling reference
<a id="udf-calling-reference"></a>

OBSE runs `Player.Call fbmwMoveToFunct marker` with Player as the function's
implicit reference, and a bare `Call` with the caller's own. Hosted on a quest,
the function has no reference of its own, so `TES4Call` takes the calling
reference as its FIRST parameter (`akCallingRef`) and the body's `Self` is
rewritten to it. Every call site passes one — the receiver, the caller's own
reference, or `None` from a quest script. It is uniform because a caller is
converted without seeing the callee's body. Two Morroblivion functions used
`Self` and failed to compile until this.

### A nested command no longer erases its caller's arguments
<a id="nested-call-arguments"></a>

The current call's argument nodes live in one converter field,
`_arg_nodes`. Converting an argument that itself holds a command replaced that
field with the INNER call's arguments, so every later argument of the outer
call read as absent: `Call GlobalScriptExpGained 30 * (getPCMiscStat 8 - l), 1,
1, -1` emitted `TES4Call(30 * (...), , , )`. `dispatch.emit_command` now
restores the caller's arguments when a command finishes.

### `forEach` is a block
<a id="foreach-is-a-block"></a>

`forEach <it> <- <container> ... loop` parses as a `ForEach` node owning its body,
and the emitter comments out exactly that block. Papyrus has no OBSE container
iterator, so the body cannot run. Before, the parser read the `loop` as an
unmatched closer, the emitter's "inside a forEach" counter never came down, and
EVERY statement after the first forEach in the event was commented out —
Nehrim's `AAGeneralUpdateQuest` lost its lock-picking and discovery XP awards,
its music check and more.

### GetPCMiscStat names the stat
<a id="pc-misc-stat-names"></a>

TES4 numbers its misc stats (xEdit `wbMiscStatEnum`, 34 entries); Skyrim's
`Game.QueryStat` / `IncrementStat` take the stat's NAME (CK wiki
`ListOfTrackedStats`). The old row passed the number as the name —
`QueryStat("8")` — which the game rejects (`Misc stat "3" is not a stat` in the
Papyrus log) and reads as 0. `TES4_MISC_STAT_NAMES` maps each index to the
Skyrim stat with the same meaning (Places Discovered → Locations Discovered,
Potions Made → Potions Mixed, People Fed On → Necks Bitten, Days In Prison →
Days Jailed, Hours Waited → Hours Waiting). Picks Broken, Oblivion Gates Shut,
Artifacts Found, Last Day As Vampire and Jokes Told have no Skyrim stat; they
are globals of ours (below). `CloseCurrentOblivionGate` adds 1 to Gates Shut's,
as Oblivion.exe's own command added 1 to the stat
([statistics tab](morrowind_runtime.md#statistics-tab)).

**A write converts only for the stats Oblivion's own content writes**
(`TES4_SCRIPT_OWNED_MISC_STATS`: Horses Owned 14, Houses Owned 15, Stores
Invested In 16, Artifacts Found 19, Nirnroots Found 27, the only indices
`ModPCMiscStat` touches in Oblivion.esm). The engine keeps every other stat
itself, so a plugin writing one has repurposed it. Nehrim does exactly that: its
`GlobalplayerScript` runs `ModPCMiscStat 22 EPdiff` and `ModPCMiscStat 24
LPdiff`, relabeled "Overall amount of experience points" and "Current amount of
learning points" through its `sMisc*` game settings, so converted Nehrim added
every experience point to Skyrim's "Days as a Vampire". The labels are the
precise indicator but cannot be compared across languages (German Nehrim.esm
relabels every stat), so the rule is the census.

**Such a stat is a global of ours** (2026-10-02, unconfirmed in game): every
index Skyrim has no stat for, and every index the engine kept, is
`TES4MiscStat<NN>` (`script_convert/misc_stats.py`). `ModPCMiscStat` becomes
`TES4MiscStat22.Mod(EPdiff)`, and `GetPCMiscStat` reads the global, plus
Skyrim's own stat of that meaning where one exists (Nehrim's trainers count
`ModPCMiscStat 3` on top of Skyrim's Training Sessions). The importer creates
a global for every index the plugin's scripts name, a master's adopted, and
the character sheet's Statistics tab lists the written ones
([statistics tab](morrowind_runtime.md#statistics-tab)). See
[the character sheet plan](../plans/character_sheet.md#bug-nehrim-misc-stats).
- `eval <expr>` is a pure pass-through wrapper (Nehrim uses it only around
  `Call`) — drop it. Beware over-broad stripping: an earlier pass ate a variable
  named `Eval`.
- `Let X := Y` and the compound forms `+= -= *= /=` → `X = X op Y` (Papyrus has
  no compound assignment).
- **OBSE `IsCasting` maps NATIVELY** — `GetAnimationVariableBool("IsCastingRight"
  /"IsCastingLeft")`, no SKSE needed. Check for a native equivalent before
  declaring a function unconvertible.
- **`sv_Construct` is the ONE OBSE string command with an exact equivalent**: it
  builds a `string_var` from a literal, and a Papyrus `String` *is* that literal,
  so `set q to sv_Construct "text"` → `q = "text"`. It used to fall through to
  the inert `ar_`/`sv_` catch-all below, which left an undefined identifier and
  failed the whole script (2026-08-02). `sv_Destruct` stays a no-op — Papyrus
  strings are garbage-collected, so there is nothing to free.
- No Papyrus equivalent, emitted inert with `;NE:` — OBSE arrays/strings (`ar_*`,
  the rest of `sv_*`, `forEach`), path-based music (`StreamMusic` and Nehrim's bundled `emc*`
  plugin; Skyrim music is MusicType-based), `GetPlayerHasLastRiddenHorse`,
  `HasFlames`/`AddFlames`/`RemoveFlames`, `PositionCell` (Papyrus `MoveTo` takes
  a reference, not cell coordinates).
- `Set/GetIgnoreFriendlyHits` map to `IgnoreFriendlyHits(bool)` /
  `IsIgnoringFriendlyHits()`. Dropping the setter made scripted allies (Nehrim's
  Celebro in the intro) turn on the player at the first stray hit.

## Scripts on placed references
<a id="scripts-placed-references"></a>

Reference events (`OnPackageEnd`, `OnActivate`) never fire on a base NPC_ VMAD —
they must be relocated to the placed ACHR. This was the CharacterGen stage-10
stall.

🛑 **Correction (2026-10-02): vanilla contradicts the general rule.** Skyrim.esm
binds scripts with reference events to base `NPC_` records 856 times, 553 of
them on no placed reference at all (`defaultGhostScript` on summoned dragon
priests: `OnDying`, `OnHit`, `OnLoad`). Base-attached actor scripts do receive
those events. The relocation is harmless and stays, but whatever made the
CharacterGen stall go away was not this mechanism.
See: [wiring audit](../audits/wiring.md#disproven-rules).

### Bare self-reference calls also force relocation (2026-08-01)

`_relocate_actor_scripts_to_refs` originally moved a script for two reasons: a
`GetVMScriptVariable` package gate, or a `begin <reference-event>` declaration.
There is a **third**: a script that calls a reference function on *itself* with
no `ref.` prefix — `enable`, `disable`, `moveto`, `startcombat`, `playgroup`,
`evp`, … An ActorBase is not a reference, so on the base record these calls have
nothing to act on and do nothing at all, whatever event drives them.

This matters because Oblivion's standard scripted-entrance idiom is an
**initially-disabled placement (record flag 0x800) whose OWN GameMode block
enables it on a cue**. `_script_uses_self_reference_call` now detects the bare
call (skipping comment lines, so a commented-out `;evp` does not trigger a move,
and requiring no `.` prefix so `CelebroRef.Disable` — someone *else's* method,
which works fine from the base — does not either).

### The self-enable deadlock (2026-08-01)

The same idiom hit a second, independent bug in the poll gate. The chain:

1. The ref is initially disabled → **no 3D**.
2. `OnLoad` / `OnCellAttach` need 3D or a cell *transition*; a ref already
   sitting in the player's starting cell gets neither.
3. The `OnInit` fallback was gated on `Is3DLoaded()` → **false while disabled**.
4. So the poll never starts, `Enable()` never runs, the ref never gets 3D.

The script that enables the reference only runs once the reference is enabled —
unbreakable. **200 placed refs in Nehrim** were stranded this way (Kim/MQ04,
Erik/NQ01, the MQ20 paladins, MQ31 batteries, MQ33 mirages, sound zones).

The fix is `TES4Polyfill.SafeGameModeGate(akRef)`: 3D-loaded **or** (alone since 12-25) parent cell
attached. Oblivion's own rule was cell-scoped, not 3D-scoped — GameMode ran for
every ref in an active cell, disabled ones included, which is precisely what
makes the self-enable idiom work. Cell attachment preserves the anti-storm
property the 3D gate was introduced for (refs in detached cells still never
tick); it only stops treating "invisible" as "not there".

**Nehrim intro symptom:** Celebro, the companion who is supposed to attack a
troll and then talk to the player, never appeared in the start cell
(`StartCelle`, 0x00000B9B). `MQ00CelebroScript` is nothing but
`begin GameMode / if ( GetStage MQ00 == 5 ) / enable / endif` — it declared no
reference event, so it stayed on the base NPC_ (bug 1), and its poll was
3D-gated, so it could not have run anyway (bug 2). Both had to be fixed for him
to spawn.

### <a id="poll-lifecycle"></a>What starts and stops a reference's poll

`assemble.lifecycle` arms an object or actor poll from four events:

- **OnCellAttach** fires each time the reference streams into an active cell,
  which confines the loop to when the object is present, like TES4 GameMode.
- **OnLoad** covers a reference already standing in an attached cell when the
  script binds (new game, or the player is already there). OnCellAttach only
  fires when a cell *becomes* attached, so without OnLoad the poll never
  started. That kept Arielle (MG04Restore) standing still: her package waits on
  `startconv == 1`, which only her GameMode body sets. A script with its OnLoad
  block arms inside that block's event: SEHaskillScript (own OnLoad: ghost,
  block activation) was summoned by MoveTo into the player's loaded cell, which
  fires OnLoad and no OnCellAttach, and its fade / send-back poll never ran
  (run si_9c; Oblivion.esm 117 such scripts, Nehrim 69).
- **OnAttachedToCell** fires when the reference itself moves from a detached cell into an attached one (an actor
  coming in after the player), where neither of the other two is promised.
- **OnInit**, behind the poll gate. OnInit alone is not enough on a placed
  reference because it runs before the 3D exists (that silenced Valen Dreth).
  The gate keeps the anti-storm property: an unconditional OnInit register made
  every scripted object in the game start ticking at load.

**Nothing unregisters on OnCellDetach.** Cell-transition events arrive in no
guaranteed order, so the detach for the old cell could land after
OnLoad/OnCellAttach had re-armed the poll for the new one and kill a loaded
actor's loop mid-scene (the CharacterGen escort NPCs went mute this way). The
gate in OnUpdate stops the loop itself one tick after the reference leaves.

<a id="a-deleted-objects-poll-ends"></a>**A deleted object's poll ends** (`poll_interval.deleted_stop`). A disabled
reference keeps its GameMode, so the gate lets it run; a reference that ran `MarkForDelete` on itself is gone in
Fallout. In Skyrim `Delete()` only flags it while a script property still holds it (`set rSelf to GetSelf` is
enough), and OnCellAttach armed its poll again at every visit. Euclid's C-Finder's marker placed its explosion five
times per shot and five more at each return to the place. A script that names `MarkForDelete` now returns from
OnUpdate, without arming again, once `IsDeleted()`. Self-deleting scripts with a GameMode block: 27 in New Vegas (the
Nellis, Hoover Dam and shared artillery strikes among them), 15 in Fallout 3, none in Oblivion or Nehrim.

<a id="own-distance-after-a-door"></a>**A script's own "farther than" test after its reference went through a
door** (`emit/expr.py` `_own_far_distance`, `TES4Polyfill.OwnDistance`). Both games answer FLT_MAX for a distance
across an interior's walls or between worldspaces. TES4 runs no GameMode on a reference whose cell is not active;
ours could: `SafeGameModeGate` passed on `Is3DLoaded` until 12-25 ([below](#the-street-keeps-its-3d)). A pass also spans frames, so one begun in
the street can finish past the door. MQ05NarelScript then read `GetDistance Player > 3500` as true as he ran through
a door ahead of the player and set `EscapedNarrel` ("Der Dieb ist Euch entkommen."). `GetDistance X > R` on the
script's own reference now reads 0 when the answer is infinite and that reference's cell is not attached.

<a id="the-street-keeps-its-3d"></a>**Loaded 3D opens the gate only where the player is (2026-12-25).** With the
player indoors Skyrim keeps the street's cells and their 3D (cell state 4), so outdoor scripts went on running. In
Nehrim MQ30 a marker in Arktwend waits for the player to come back out with the sword and then has Arantheal speak; it
ran while the player still stood in Tyr's chamber, Arantheal was put beside the player there, spoke, and MQ31 began
with him shut inside the temple, unable to lead anyone. The gate now passes on `Cell.IsAttached`, or on loaded 3D in the
player's own interior or worldspace (`WithPlayer`). `IsAttached` alone was tried first: of 121 loaded persistent
references around the player in Ostian every one sat in an attached cell, but a cell is not attached while it still
attaches. The guard on Nehrim's mountain dock (MQ32WacheScript, polled every 0.1 s) armed as the player was put there,
found the gate shut and never ran again, one run in three.

### <a id="an-idle-never-unseats-an-actor"></a>An idle never unseats an actor (2026-12-22)

**Code:** `command_rows.py` (`pickidle`, `playidle`), `TES4Polyfill.PlayIdle`.

`PickIdle` has the actor pick an idle; in Oblivion a seated actor stays seated. It converts to the event
`IdleForceDefaultState`, which in Skyrim resets the actor's whole graph. On a seated actor that ends the furniture
animation at once and he stands on top of the seat. Measured on Ma'zaddha at his pew in the Sacellum: seated at (290, -231, 2);
the event put him at (289, -231, 33) with sit state 0. Without it he got up and walked out of the chapel.

Usually he climbs down and sits again. When Herdir's torture bolt did it (`SEHerdirScript`: `TargetRef.PickIdle`) he
could stay wedged there: after the torture he left the chapel in 6 of 15 replays, and in run si6 he never came to his
night meeting, so SE05 stopped at 60. `PlayIdle` now sends the event only to an actor who is not in furniture. Sites:
Oblivion 189, Nehrim 98, New Vegas 3.

### <a id="a-poll-that-waits-for-the-player-to-leave"></a>A poll that waits for the player to leave (2026-12-22)

**Code:** `away_polls.py` (`pass_while_away`), called by `assemble.build`.

The source engine runs a reference's script while the player is elsewhere. `ProcessLists` passes over an actor in
middle-high processing every 0.15 game hours, in middle-low every 0.3 and in low processing every 1.0, and each pass
runs its script (fnv_decomp `processlists.cpp`: `UpdateMiddleHighList` 0x0096b810, `UpdateMiddleLowList` 0x0096b470
and the low list; `TESObjectREFR_RunScript` after `Update`). Our poll re-arms only while its actor is loaded, so it
ended for good on the first pass after the player left.

SE05 needs those passes. `SEMazaddhaSCRIPT` removes Ma'zaddha once he is indoors and `GetInSameCell Player == 0`,
and only then does his body appear in his house. The removal hung on a single last pass seeing the player already
gone. Clean runs passed the case at once (f2) or after 971 checks (f1); from the same checkpoint it then failed 5 of 5.

An actor script whose GameMode asks for the player to be in another cell now re-arms on game time when its gate is
shut: 0.15 hours after the actor is left, then every hour, until the actor is disabled or loads again. The off-screen
pass counts one tick of `GetSecondsPassed`, as the source's did. Scope: only scripts with that test, which cannot
work otherwise. Oblivion 7 (SEMazaddhaSCRIPT, SE14GuardScript, SEUnaArminaSCRIPT, MS45DarMaScript, MS43ScampScript, the
two BanditSentry scripts), New Vegas 6, Nehrim 0.

### <a id="carried-items-and-read-books"></a>Carried items and books read from an inventory (2026-09-26, confirmed in game)

**Code:** `assemble._track_holder`, `assemble._carried_read`, `cross_ref.attached_signatures`.

TES4 runs an item's GameMode block while it sits in a container, and a book's
`OnActivate` is its "the player read this" hook. Skyrim breaks both:

- **The poll died on pickup.** The gate refused any reference without a parent
  cell, so a GameMode body that finishes after pickup never ran. Nehrim's torn
  note (`SchattenrufNotizScript`) sets MQ00 stage 27 (the torch journal entry)
  from GameMode once its MenuMode block has marked it read. Now
  `OnContainerChanged` and `OnEquipped` record the holder in `TES4_Holder` and
  re-arm, and the gate also passes while the holder is loaded.
- **`OnActivate` misses carried reads.** A read from the inventory, or a take
  by a perk-based "take books" mod, never raises it. For scripts attached only
  to BOOK records whose `OnActivate` contains a bare `Activate` (51 in Nehrim,
  23 in Oblivion), the same body also runs from `OnRead` with the opening
  `Activate` dropped. `OnActivate` sets `TES4_ReadByActivate`, so the read its
  own book-open raises is skipped and the body runs once per read.
- **Nothing ticked after the read.** An in-game trace showed `OnEquipped` and
  `OnRead` arrive during the book menu and `OnRead` set `lesen = 1`, but the
  note's poll never ticked again. `OnRead` now calls `Utility.Wait(0.001)`
  (the CK wiki's idiom for waiting out an open menu) and runs one `OnUpdate()`
  pass, as TES4 GameMode ran on the first frame after the menu.

Measured along the way (save `save_papyrus_dump`, Papyrus log, one trace):

- `GetParentCell()` is **not** a carried-item test. The first `OnRead` guard
  `If !GetParentCell()` skipped the body silently for a taken note.
- A mod's perk take bypasses `OnActivate` entirely. The note's `lesen` stayed 0.
- Books whose `OnActivate` never opens them (Oghma Infinium, Nehrim's
  Jagdbuch books) keep `OnActivate` only; their activation replaces reading.

Known gap: when a player activation of a book is consumed without opening it
(a "not yet readable" gate), the flag stays set and the next carried read is
skipped once.

### <a id="carried-menumode-runs-in-event"></a>A carried item's MenuMode runs from its own events (2026-09-27, confirmed in game)

**Code:** `assemble._menu_passes`, `assemble._menu_pass_loop`, `assemble._track_holder`.

Nehrim's diary is a MISC whose `OnEquip` sets `step 1` and whose bare
`MenuMode` block shows the diary menu. Clicking it did nothing, although
Skyrim does raise `OnEquipped` for a clicked MISC:

- **The engine sends the equip event for a MISC** (disassembled on 1.6.1170).
  The inventory's `ItemSelect` (`0x92d970`) calls `0x92f640`, which calls the
  equip toggle `0x6ca610`. That runs the equip path `0x6c9820` → `0x6cbe30` →
  actor equip `0x69f9c0`. Its form-type switch sends MISC (`0x20`) to the
  default case (`0x6a018a`), which sends the equip event through
  `0x6b0070` (source at `+0x478`). Papyrus's sink `0x9c4b50` turns that
  into `OnEquipped`. The only early exit is an item carrying extra-data
  type `0x3D` (`0x15f230`).
- **The script cannot register for updates.** The Papyrus log showed
  `OnEquipped` running on "Item 3 in container (00000014)" and then
  `Unable to call RegisterForSingleUpdate - no native object bound`. An
  item that never lay in the world has no native object while it sits in
  an inventory, so the `OnUpdate` that held the merged MenuMode body never
  ran. `GetParentCell` inside `SafeGameModeGate(Self)` fails the same way.

For an `ObjectReference` script with a poll and a bare MenuMode block, the
poll body is the function `TES4_PollPass()`. `OnUpdate` calls it between its
two arms, and a converted `return` needs no arm of its own. `OnEquipped` and
`OnContainerChanged` end by calling `TES4_MenuPasses()`, which runs a pass
per update interval through `Utility.WaitMenuMode` while
`Utility.IsInMenuMode()`, the frames TES4 ran MenuMode on. It calls no
native on `Self`, and a newer run ends an older one through a counter, so
no flag can stick. 30 Nehrim scripts and 25 of Translation.esp's carry it.

Rejected: writing such a MISC as a BOOK. That changes the item's type and
inventory category and opens an empty page on every click.

The two log errors from the holder re-arm at the top of `OnEquipped` remain;
they are harmless.

### <a id="carried-gamemode-runs-in-event"></a>A carried item's GameMode runs from its own events

**Code:** `assemble._carried_pass_loop`, `assemble._carried_passes`,
`pipeline.primed_converter` (`sc.on_item`), `constants.CARRIED_SIGNATURES`.

The same missing native object stops a carried item's GameMode poll: its
`OnContainerChanged` runs, but the `RegisterForSingleUpdate` that should
start the poll fails, so nothing in the GameMode block ever runs while the
item sits in an inventory. TES4 ran it every frame there.

For a script attached to an inventory item type, the poll body is
`TES4_PollPass()` and `OnContainerChanged` / `OnEquipped` end by calling
`TES4_CarriedPasses()`: a pass every update interval while the PLAYER holds
it, through `Utility.Wait`, which stands still in menus as GameMode did.
**Only the player.** The first version looped for any holder, so every scripted
item in an NPC inventory (the Blades' equipment Baurus, Glenroy and Renault carry
through chargen) kept a stack waking every interval. That load made chargen's
polls late and broke the main quest's timing: commit bisect 11-27, a9379495
(which added the loop) quiet 39.2 / 44.2 / 7.0 s, the same commit with the loop
off 2.2 / 0 / 1.4 (docs/audits/oblivion_quest_runs.md, "commit bisect").
It calls no native on `Self`; a newer run (the next container change) ends an
older one through a counter, and it ends when the item leaves for the world
(no holder). It idles while `OnUpdate` has finished a pass within two
intervals (`TES4_LastPass`), so an item that does have a native object does
not run twice.

**Measured (Shivering Isles SE03, case se03_crystal1):** the Focus Crystal's
`OnAdd` raised `SE03.FocusCrystals` to 1, but stage 20 comes from its GameMode
(`FocusCrystals == 1 && CrystalDone == 0`) and never came; the Papyrus log
showed `Unable to call RegisterForSingleUpdate - no native object bound`.

### <a id="message-rewrites-one-line"></a>`Message` rewrites one HUD line (2026-09-27)

**Code:** `commands._message_function`, `assemble.notify_helper`.

Oblivion's `Message` (`QueueUIMessage` `0x57acc0` → `0x5a9980`, flag 1) does
not queue: it overwrites the single HUD message line and resets its timer.
Only flag 2 queues (`0x5a95c0`). Scripts rely on that and call `Message`
every frame. Nehrim's `GlobalplayerScript` repeats its level-up nag
("Tagebuch Level Nachricht Message Spam"). Skyrim queues every
`Debug.Notification`, so those calls flooded the screen.

A full script's `Message` calls `TES4_Notify`, which drops a repeat of the
text still on screen. A Skyrim notification lives 3.33 s: `hudmenu.swf`'s
`MessageText` clip is 80 frames at 24 fps. A negative gap, which happens
after a load because the real-time clock restarts, also sends. Fragments
keep a plain `Debug.Notification`, since they run once.

### <a id="stray-elseif-starts-a-chain"></a>A stray `elseif` starts a new chain (2026-09-27, confirmed in game)

**Code:** `tes4/parser.Parser.parse_statement`.

Translation.esp's English `GlobaltagebuchScript` has one extra `endif`, so its
`elseif (Step == -10)` … `(Step == -60)` sub-menus follow a closed chain. The
German original in Nehrim.esm does not. The CS compiled it anyway: the
bytecode reads `endif`, `endif`, `elseif`. The converter dropped each header as
an unmatched closer and ran every sub-menu body in turn.

Oblivion's runner (`ExecuteLine` `0x5169a0`) keeps a depth at `+0x20` and a flag
word per level at `+0x24 + depth*4`: bit 0 in use, bit 1 branch taken.

| Opcode | Handler | Does |
|---|---|---|
| `if` 0x16 | `0x516e9f` | one level deeper if this one is in use; mark it in use; test |
| `elseif` 0x18 | `0x516ebe` | never changes depth; skip if taken, else test |
| `else` 0x17 | `0x516fce` | run if not taken |
| `endif` 0x19 | `0x517007` | clear the level; one level up unless at the top |

A skip is a count of statements the loop at `0x5174da` passes over. So a
stray `elseif` at a block's top level finds its flags cleared by the `endif`
and tests its condition like a new `if`; the parser now reads it as one. A
stray inside a running branch would find "taken" set and never run; the parser
only sees strays at a block's or fragment's top level, since inside an `if`
body the `elseif` belongs to that chain.

### <a id="messagebox-values-fill-show"></a>A button MessageBox passes its values to Show() (2026-09-27, confirmed in game)

**Code:** `commands._box_values`, `ScriptConverter._emit_button_helpers`.

`Message.Show(afArg1 … afArg9)` fills `%[flags][width][.precision]f` in the
MESG text (CK wiki, `Show_-_Message`). The converter used to call `Show()`
with no arguments, so every value read 0. The unquoted arguments between the
text and the first button are now passed, cast to `Float`, through
`TES4_ShowMsg`. All 73 specifiers in Nehrim's, Translation.esp's and
Oblivion's button boxes are `%…f` (plus 9 copies of the authored typo
`%4.O`), and none has more than 9 values.

### <a id="messageboxex-buttons"></a>MessageBoxEX's `|` buttons are a button box too

**Code:** `message_menus.resolve_pipe_box`, `commands.message_box_ex`.

OBSE's `MessageBoxEX "Do you want to take the class quiz?|Take Quiz|Skip Quiz"`
puts the buttons inside the one string, split on `|`. It used to become a
buttonless `Debug.MessageBox`, and the script's `GetButtonPressed` the constant
`-1`, so Morroblivion's census office waited forever for the answer that sets
`ClassQuizStage` and opens the class menu. A static box now enters the MESG
plan like a `MessageBox` with buttons. Its sites are numbered after the
script's `MessageBox` sites, so no existing `TES4Msg_*` EditorID moves.

A `%z` names a string variable. When the script gave that variable a fixed
text with `set <var> to sv_Construct "<literal>"` above the box (the quiz
question and its three answers), the literal is filled in and the box becomes
a MESG too; `%r` is a line break and `%%` a percent sign. A `%z` with no such
literal, or a `%` left in a button, keeps the box text-only. In Morrowind_ob
1 static and 10 `%z` boxes become MESGs. Nehrim and Translation's
`AAWaitMenuActorScript` box builds its time text at run time and stays
text-only. Oblivion, Tamriel Rebuilt, Tamriel Data and the compatibility
patch have none.

### <a id="one-box-at-a-time"></a>One button box at a time per script

**Code:** `ScriptConverter._emit_button_helpers` (`TES4_ShowMsg`).

TES4's GameMode never runs while a box is up, so a script shows a box once
and reads `GetButtonPressed` on a later frame. The converted poll can have
more than one pass in flight: a pass parked in a latent call (`SayLine`
waiting on its speaker) lets the 5-second insurance arm start another (see
[the poll's three arms](#an-early-return-killed-the-onupdate-poll-2026-07-31)),
and when the parked passes wake at the same stage, each reached the same
`Show()`. Traced in Morroblivion's census quiz: question 3's box was shown
three times in one second at `ClassQuizStage` 7, and each copy needed its
own click. One click answered one copy and the next held the game.

`TES4_ShowMsg` now keeps `TES4_MsgOpen` set while its `Show()` waits, and a
second request in that time shows nothing and returns `TES4_MsgButton`
unchanged, so the waiting box's answer still lands. A top-of-pass guard was
tried first and never fired: the duplicate passes were already past it, and
a box pauses Papyrus updates, so no new pass starts under it.

Making the whole pass non-reentrant would also stop the overlap, but it
changes timing for every poll that waits on a line: 63 of Oblivion.esm's
1,361 polls, including chargen (`CharGenQuest`, `CGGlenroyScript`, ...) and
the main quest (`MQ04Script` through `MQ15Script`). This fix touches only
polls that show a box: 3 in Oblivion.esm (`DAClavicusStatueScript`,
`Dark02CrateScript`, `DarkSanctuaryDoorScript`) and 42 in Morrowind_ob.

### A bare GameMode block also forces relocation (2026-08-02)

The two triggers above still missed a whole class: an actor script that is
**nothing but a `GameMode` block making explicit `Other.Method()` calls**. It
declares no reference event and makes no bare self-call, so neither reason
fired and it rode the base NPC_ — where it is dead code, because the converter
compiles `GameMode` into an OnUpdate poll whose only starters are
`OnCellAttach` / `OnCellDetach` / `OnLoad` / `OnInit`, all gated on
`TES4Polyfill.ShouldRunGameMode(Self)`. Every one of those is an
`ObjectReference` member; on a base VMAD `Self` is an `ActorBase`, so the events
never fire, the gate has no reference to answer for, and the poll never starts.

`gamemode` is therefore in `_TES4_REFERENCE_EVENTS` now. It is not an engine
reference event — it is there because *our own* lowering of it is
reference-only.

**Morroblivion symptom:** `CATDestinationSorter`, the script driving the
Cyrodiil↔Vvardenfell world transport, is pure GameMode polling a global
(`CATDestinationCode`) and calling `Player.MoveTo(marker)`. Attached to the
base NPC_ of both ferrymen (Kisimba in the Imperial City, Jo'Tesh in Seyda
Neen), it never ran: the player paid 1000 gold, the dialogue fragment set the
destination code, and nothing ever moved them.

### A script on the PLAYER base needs a quest alias (2026-08-01)
<a id="player-base-script-needs-quest-alias"></a>

**A type-0 script's base must be one EVERY attaching record can bind.** Papyrus
refuses a script whose declared base does not match the form ("Unable to bind
script X because their base types do not match"), so a script shared between an
actor and a non-actor record cannot be `Actor` — the non-actor copies would
silently never attach. Scanning for the FIRST actor attachment and returning
early did exactly that to `NoActivationScript`, which Oblivion puts on **both a
DOOR and an NPC_**. `Actor extends ObjectReference`, so the shared base binds to
both and every inherited event still resolves.

The player-base case is the exception, and only when the player base is the
script's SOLE attachment — a script shared with real NPCs still has to bind to
them as an `Actor`.

Oblivion let a plugin script the player by attaching a SCPT to the player's base
`NPC_ 0x00000007`. **Skyrim has no equivalent binding**, and the relocation above
cannot help: it walks ACHR/ACRE, and the player has no ACHR — `PlayerRef 0x14` is
engine-created and its record signature is **PLYR**, not ACHR, so a plugin cannot
author an override of it. PlayerRef's base is *Skyrim's own* `0x07`; our shifted
copy (`0x01000007`) is a record nothing ever instantiates, so a VMAD there is
inert.

Vanilla's mechanism for "code that runs on the player forever" is a
start-game-enabled quest holding a reference alias forced to `0x14`, with the
script on that **alias** — `JailQuestPlayerScript`, `TutorialPlayerScript`; 71
Skyrim.esm quests force an alias to `0x14`, and the vanilla `Player` NPC_ carries
no VMAD at all. The converter now mints `TES4PlayerScripts` for this
(`object_scripts.build_player_alias_plan` →
`dialog_converter._make_player_script_quest`), lists it in the `.seq`, and emits
the script as `extends ReferenceAlias`, routing every implicit-self call through
`GetReference()` / `GetActorReference()` (`Self` there is the alias, so
`Self as Actor` is a cast the compiler rejects).

Vanilla Oblivion attaches nothing to the player base, so this only ever surfaced
on Nehrim — where `GlobalplayerScript` holds the **entire** XP / level /
learning-point / gold economy *and* the only `SetStage MQ00 1`, which is what
starts the main quest. Without it the intro never began and no character levelled.

Two consequences worth remembering:

- **The player is never a script-typed property.** `player`/`playerref` is a
  converter keyword emitted as `Game.GetPlayer()`. Because the player base has
  EditorID `Player` *and* can carry a SCRI, both `_add_scro_ref` (which skipped
  only `0x14`, not `0x07`) and `get_record_script_type` typed it as the attached
  script — so 242 Nehrim scripts declared
  `TES4_GlobalplayerScript Property Player` and then failed to convert it to
  `ObjectReference` at every `X.GetDistance(Player)` / `MoveTo(Player)`.
- **A property typed as the attached script is not an Actor.** `_add_scro_ref`
  deliberately prefers the script type so cross-script variable reads work, so
  actor-only calls on such a property must be **cast at the call site**
  (`(KreoRef as Actor).EvaluatePackage()`) rather than retyped — and likewise for
  arguments of the four functions whose Papyrus signature declares an `Actor`
  (`_ACTOR_ARG_FUNCTIONS`: `StartCombat`, `IsHostileToActor`,
  `GetRelationshipRank`, `SetRelationshipRank`).

### Quoted EditorIDs — the `_MQ01Tate_` property (2026-08-01)

Oblivion's parser accepts quotes around any EditorID and Nehrim's authors use
them constantly (**173 sites**: `SetStage "MQ01Tate" 20`, `GetStage "NQ00Karick"`,
`StartQuest "NQ05"`, `AddScriptPackage "..."`). `_safe_property_name` maps
`[^\w]` to `_`, so `"MQ01Tate"` became the property `_MQ01Tate_` while the *same
script's* unquoted `GetStage MQ01Tate` became `MQ01Tate`. Only the unquoted
spelling matches an EditorID, so only it was bound in the VMAD — `_MQ01Tate_`
stayed **None** and every `_MQ01Tate_.SetStage(...)` threw at runtime.

The damage was structural, not cosmetic: MQ01Tate could never advance past stage
15, so it never reached stage 40 — the only thing that runs `SetStage MQ01 1` —
and MQ00's completion stage 65 (behind an INFO owned by MQ01) was unreachable
too. `_safe_property_name` now strips a wrapping quote pair, and
`_convert_line` unquotes the dotted member form (`"NQ16"."NQ16CountBooksVar"`,
which previously emitted un-parseable Papyrus because the assignment target and
its value took different code paths). Genuine string literals are untouched.

### `AdvancePCLevel` → the Level actor value (2026-08-01)
<a id="advancepclevel-level-actor-value"></a>

Vanilla `Game.psc` (from `Data/Scripts.zip`) has **no level setter** —
`Game.SetPlayerLevel` exists only in mod-supplied headers, so it will not
compile against the shipped set. `Game.GetPlayer().ModActorValue("Level", 1)` is
the equivalent the base game does offer. Nehrim drives its whole custom level-up
through `AdvancePCLevel` (`GlobaltagebuchScript`'s journal menu), so leaving it
unmapped pinned the player at level 1 forever.

> Check `Data/Scripts.zip`, not `Data/Scripts/Source/`, when asking whether a
> Papyrus native exists: the latter is where mods install their own headers, and
> in this install its `Game.psc` is 454 lines against vanilla's 266.

## Actor promotion must follow the DECLARING type, not the "feels like an actor" test (2026-08-18)
<a id="actor-promotion-must-follow-declaring"></a>

**Symptom:** the Imperial City Arena softlocked. The player arranged a match with
Owyn, walked up the ramp, and the announcer never spoke — so `Arena.GateDownFight`
was never set, the gates never opened, and nothing could advance.

**Cause:** the dedicated `Say` handler resolved its receiver with
`_resolve_self_ref(..., actor_func=True)`, which PROMOTES the receiver's property
to `Actor`. But `Say` is declared on **ObjectReference**:

```
ObjectReference.Say(Topic akTopicToSay, Actor akActorToSpeakAs = None,
                    bool abSpeakInPlayersHead = false)
```

Oblivion exercises that breadth. A census of Oblivion.esm's `Say`/`SayTo`
receivers found **144 calls on 21 non-actor references**: every Daedric shrine
(ACTI), Clavicus' dog statue (MISC), and — the arena case — four **XMarker
(STAT)** refs the announcer talks through: `ArenaMatchPlayerRef`,
`ArenaGalleryMarkerRef`, `ICArenaPlayerMarkerRef`, `ICMonsterFightPlayerRef`.
The announcer is not an NPC standing somewhere; it is an invisible marker
positioned in the arena that the topic is played from.

Declared `Actor Property`, those refuse to bind ("cannot be bound because
`<fid>` is not the right type"), the property comes back **None**, and the first
call on it aborts the whole function. In `ArenaAnnouncerScript` that first call
is `ArenaMatchPlayerRef.GetDistance(Player)` on the very first gate, so the
entire `OnUpdate` body was dead every tick.

This is the same failure the `Unlock` handler already documents. Four handlers
had it:

| Handler | Real declaration | Non-actor subjects in Oblivion.esm |
|---|---|---|
| `say` / `sayto` / `saycustom` | `ObjectReference.Say` | arena XMarkers, Daedric shrines, dog statue |
| `cast` | `Spell.Cast(ObjectReference akSource, …)` | `SEHaskillSummonMarker`, `MG05ShockMark1`, `SE05SpellMarker1-3` |
| `pms` / `sms` | `EffectShader.Play/Stop(ObjectReference)` | `SEXedPuzStatue1-5` |
| `getpos`/`getangle`/`setpos`/`setangle`, `moveto` | all on `ObjectReference` | the Xeddefen puzzle statues, summon markers |

All now use `_resolve_objref_ref`. Whole-plugin `Actor Property`-bound-to-a-
non-actor count went **54 → 3**, and the 3 survivors are `LVLC` refs called with
`evp`, which spawn actors — correct as-is.

**The rule:** promote to `Actor` only when the Papyrus method is declared on
`Actor` and nowhere up the chain. `ObjectReference` is the base type, so anything
declared there must resolve with `_resolve_objref_ref` — no matter how strongly
the TES4 call reads like something only an actor would do. `Say` reads exactly
like an actor-only call and is not one.

**Audit for the whole class** (map REFR/ACHR/ACRE EditorID → base record type,
then flag every `Actor Property <name>` whose named ref has a non-NPC_/CREA
base) — worth re-running after touching any handler that passes
`actor_func=True`.

## `StopQuest` converts to `Stop()` — a "run bit" global does NOT work (2026-08-19)
<a id="stopquest-converts-stop-run-bit"></a>

**The real difference** is that Skyrim's `Quest.Start()` on a stopped quest
RESETS it: every `Auto` property back to its default, stage back to 0.
Oblivion's `StopQuest` clears a run bit and touches nothing, so the authored
idiom "seed the variables, then StartQuest" is safe there and destructive here.

**The hoist alone was not enough (2026-09-24, confirmed in game).**
`hoist_quest_start_above_writes` moves `Start()` above the writes it would
clobber, which saves values seeded in the SAME fragment. It cannot save state
that must outlive a stop/start: `ArenaAggressionScript` picks which combatant
attacks by `Arena.CombatantsKilled`, every match restarts the stopped `Arena`,
and the reset put the counter back to 0 — so from the second match on it armed
`Combatant0ARef` (the first, already dead opponent) and the real opponent was
never told to fight ("second combatant not hostile").

**Fix:** every converted quest script gets a Global
`TES4Start(<script> akQuest)` (`assemble.quest_restart`) that copies each TES4
variable into a typed local, calls `Start()`, and writes them back; a
converted `StartQuest Q` on a quest with a script calls it. The quest script is
the only place that knows each property's final Papyrus type. Global, so the
saved values live in the caller's frame rather than in the instance the restart
replaces. Stop/Start still happen, so stages behave as below. The hoist does
not match this shape and is now inert for scripted quests.

**Also:** the hoist had silently stopped running. The AST rewrite deleted
`_postprocess_lines`, its only call site outside `state_writes_before_setstage`,
so every fragment without a `SetStage` wrote its seeds before `Start()` again —
the announcer-and-gates softlock returned. `emit/script.emit_body` now applies
it to every body.

🛑 **A converter-owned run bit was built and REVERTED (2026-08-19).** The idea:
keep the TES4 run bit in a GLOB `TES4Stopped_<Quest>`, never engine-stop the
quest, and gate dialogue/`GetQuestRunning` on the global — so variables and
stages survive a stop/start cycle exactly as in Oblivion. It preserved the
variables correctly (`CombatantsKilled`/`FirstWin` measured surviving), and it
still broke the Arena, because **a quest that never stops keeps its CURRENT
STAGE**:

* `Arena` has exactly ONE stage, 10 (`AllowRepeatedStages`), whose script
  zeroes the whole match state and then stops the quest.
* Oblivion restages it every match: stopped quest -> `SetStage 10` runs the
  reset again.
* Left engine-running, `Arena` sat at stage 10 permanently. `SetStage(10)` on
  the stage it is already at does nothing, so the reset never re-ran,
  `ReadyMatch` stayed 1, and Owyn's next-match line (gated `ReadyMatch == 0`)
  could never fire — he behaved as though the match had not happened, and the
  gate stayed down. Measured live: `GetStage Arena >> 10`, `ReadyMatch = 1`.

Reverted in full: no `TES4Stopped_*` globals, no INFO stop-gates, no
`GetQuestRunning` expansion, no `IsQuestStopped` poll gate, no
`TES4PersistentActors` FLST / `ResetInterior` polyfill (that rode on the same
design). `StopQuest`/`StartQuest`/`GetQuestRunning` are plain
`Stop()`/`Start()`/`IsRunning()`.

**Kept from that work** (both independently verified): the `Start()` hoist now
also matches a renamed call shape, and `set X.fQuestDelayTime to N` emits
`RegisterForSingleUpdate`, never `RegisterForUpdate` — the latter is a
REPEATING registration and `RegisterForUpdate(0)` shipped in 45 scripts as an
every-frame storm, ended only by the engine stop that the reverted design
removed. Measured on the shipped build: 0 repeating registrations.

## StartCombat retargets an actor already in combat (2026-09-25, confirmed in game)
<a id="startcombat-retargets"></a>

**Symptom:** at the start of "Through the Fringe of Madness" the Gatekeeper
fights the four orc adventurers for a very long time instead of killing them one
by one.

**Cause:** `SE02OrcCaptainScript` keeps every orc invincible until its turn,
then calls `GatekeeperRef.startCombat SE02OrcAdventurerNRef` every frame; that
orc dies on the next Gatekeeper hit (`OnHit SE02GatekeeperNRef → kill`). The
authored code only works because TES4 StartCombat switches an actor that is
already fighting. Skyrim's does not (1.6.1170):

- the `StartCombat` native (0x9eae60) queues task 0x2a; its handler (0x657e1f)
  skips the whole start when the actor's combat controller (`actor+0x160`)
  already lists the target in its group (0x803df0 scans the group's target
  array). All four orcs are hitting him, so every call was a no-op and he kept
  swinging at whichever invincible orc his AI preferred.
- `StopCombat` (0x9eb250) only sets the controller's stop flag (`+0x40`);
  combat ends on its next update, so StopCombat + StartCombat in one call still
  hits the no-op.

**Fix:** `TES4Polyfill.ForceCombat` — when the attacker is in combat with a
different target it calls `StopCombat`, waits (0.05 s steps, 1 s cap) until
`IsInCombat()` is false, then calls `StartCombat`. Generic: every converted
`StartCombat` now retargets as TES4's did.

## ForceCombat keeps the player out of the shared faction pair (2026-09-25, confirmed in game)
<a id="forcecombat-player-faction"></a>

**Symptom:** in the Nehrim intro, Celebro turns hostile around the elevator room
without the player ever hitting him.

**Cause:** `StartCelleAufzugRaumTrigZoneScript` runs `troll.StartCombat Player`,
`troll.StartCombat CelebroRef`, then `CelebroRef.StartCombat troll`. ForceCombat
put the player in `TES4ForceCombatVictims` and Celebro in
`TES4ForceCombatAttackers`. The pair is Enemy both ways, so Celebro (Aggression
1, which attacks Enemies) attacked the player. The memberships are permanent, so
every later forced attacker in the game would also have turned on the player.

**Fix:** when either side is the player, ForceCombat adds the other actor to
vanilla `WIPlayerEnemyFaction` (Skyrim.esm 0x06E02D: Hidden, with one relation,
Enemy of PlayerFaction), which vanilla WI scripts join before `StartCombat` on the
player. Skyrim.esm has 60 such one-purpose player-enemy factions. ForceCombat also
removes the player from both pair factions, which repairs saves made after the old
behavior. The 4-argument signature is unchanged, so already-compiled callers from
other plugins keep working.

## StartCombat closes on its target through a combat override package (confirmed in game: Nehrim mine exit, Charactergen)
<a id="startcombat-approaches-an-undetected-target"></a>

**Code:** `TES4Polyfill.ForceCombatApproach` / `CombatPair` / `HoldCombatPair` /
`EndCombatApproach`, `tes5_import/actors/combat_approach.py`.

**Symptom:** at the Shadowshriek Mine exit the twelve 1-HP trolls hang back and
retreat instead of charging through Merzul's fire (their script kills any troll
within 300 units of a fire marker), and Merzul walks through the fire after
troll A05.

**Oblivion's rule** (Oblivion.exe CombatController, vtable 0xa70a14, update
0x6245b0): a melee attacker out of reach ADVANCEs (0x61d320, re-plans every 3 s);
a path failure puts it in MELEE_ALERT (0x622d40), standing weapon out and
retrying every 3 s. It never hides or searches. A ranged attacker that loses its
target enters RANGED_ALERT (0x622bd0), which keeps it inside its attack band
(0x6142d0: optimal 1000, max 2000; `fArrowOptimalDistance`/`fArrowMaxDistance`
are the same) and returns to ADVANCE once the target is reachable. `StartCombat`
(0x514660) needs no detection.

**Skyrim's** (1.6.1170): the combat movement tree (0x8ad390) adds Search, Hide
and Fallback. Hide (condition 0x841ef0) fires on an "unreachable" flag or when
the target, over `fCombatRangedDistance` (1024) away, faces the attacker within
30° (`fCombatHideCheckViewConeDistanceMin/Max` 1024-4096); Backoff is a flat
`fCombatBackoffChance` 0.25. No combat style field reaches either, and a game
setting would change every actor in the game.

**Fix:** the importer writes a start-game quest `TES4CombatApproaches` with 32
attacker/target alias pairs (attacker alias 2n, target 2n+1). Each attacker
alias carries a combat override package list (ECOR; vanilla puts 218 on quest
aliases, e.g. CWFinale, MQ104, followers) of two instances of vanilla's
HoldPositionWithTravel templates aimed at the target alias (PLDT type 8 /
PTDA type 4):

| | ranged (bow, staff, spell or crossbow in either hand) | melee |
|---|---|---|
| template | HoldPositionWithTravel1024 (0010FAAF) | HoldPositionWithTravel512 (0002A85F) |
| applies while `GetDistance(target alias)` > | 1024 | 512 |
| hold radius | 1024 (2000 until 2026-12-22) | 512 |

<a id="ranged-hold-radius"></a>**The hold radius equals the travel stop (2026-12-22, Nehrim MQ04, confirmed in game).** It was
2000 for a ranged attacker, Oblivion's outer band. An archer who had closed in once and then backed off to between 1024 and
2000 was inside the hold and stood there, target out of sight, for good: Kim on one side of the fortress, the fleeing Solran
cornered on the other, the player's controls off until he dies. Oblivion's archer ADVANCEs again without a line of
sight. From a save of that moment, at 25x, Solran was dead within 20 s in 3 of 8 loads at 2000 and in 29 of 34 at 1024;
in the rest Kim ran backwards into a door frame. The same fight from its start: stuck in 1 of 61.

Both also require `GetDead(target alias) == 0`, and carry the PKDT of vanilla
`CWFinaleEnemyHoldPositionNearPlayer` (Weapon Drawn, combat interrupt override,
run). A converted `StartCombat` sets up the factions as before, starts combat,
then fills a pair (`HoldCombatPair`; an empty pair, one whose actors are dead,
else pair 0). `StopCombat` empties the attacker's pair (`EndCombatApproach`). A
dead attacker or target is skipped, as TES4 does nothing there. The 4-argument
`ForceCombat` stays for scripts compiled before this and never approaches.

**Reverted attempts, each measured in game:**
- A Papyrus watcher spell that walked a hiding or searching attacker to its target
  out of combat (`PathToReference`, aggression 0): the actor's own package
  interrupted the walk (the trolls' `MQ00TrollTravel`), the latent path blocked
  the watcher for minutes, and Merzul marched out of combat ignoring every troll.
- Plain HoldPosition (000503D0) has no travel step: an actor outside the radius
  was never moved, so no troll charged.
- HoldPositionWithTravel16 with no distance gate: the Travel step never ended
  (two actors cannot come within 16 units), so a pooled attacker walked up and
  never attacked. Charactergen's ambush assassin `CGAssassin04Ref` stood beside
  Renault, and the Blades, only fighting back once hit, stood too.

**StartCombat and StopCombat return at once (confirmed in game: Nehrim mine
exit).** The pairing first ran on the caller's thread. `MQ00AusgangTriggerScript`
starts twelve trolls in one state, then counts Nehrim's timers to Merzul (+3 s)
and the fire wall (`MQ00Feuer01`–`07`, done +5.3 s); the twelve calls, each
walking all 32 pairs through alias natives, held that countdown back until the
trolls had charged. The quest now carries `TES4_CombatQueue`: `ForceCombatApproach`
and `EndCombatApproach` push onto its 128-entry ring and return; its `OnUpdate`
carries the calls out one at a time in call order (a StopCombat never overtakes
its StartCombat, and two fights never race for a pair), keeps its own
attacker/target array per pair (read from the aliases once per save), and folds
a repeat of an attacker's pending call. A pool quest without the script, or a
full ring, falls back to `ForceCombatNow` with no pair.

The distance gate is what makes it work for both: far out, the override pulls
the attacker in; inside its travel stop, Skyrim's own combat fights. `GetDistance`
with the CTDA "use aliases" flag (0x02) is vanilla's (230 uses, 13 in PACK);
`GetWithinPackageLocation` was rejected because it reads a thread-local package
context (0x336880) that only the procedure tree sets. Tests:
`tests/test_import.py::TestCombatApproachPool`, `tests/test_script_converter.py::TestStartCombatIsForced`.

## StartCombat calls in one burst add targets; the pool leaves such a fight to Skyrim (2026-09-29, confirmed in game: Nehrim elevator room)
<a id="startcombat-adds-targets"></a>

**Code:** `TES4_CombatQueue.AddsTarget`, `TES4Polyfill.ForceCombatNow(abAdd)`,
`tes5_import/actors/combat_approach.py` `_conditions`.

**Symptom:** after the queue landed, Nehrim's elevator-room troll
(`StartCelleAufzugRaumTroll01Ref`) never attacked. It stood still, unable to
reach Celebro past the player.

**Authored intent:** `StartCelleAufzugRaumTrigZoneScript` calls
`troll.StartCombat Player` and then `troll.StartCombat CelebroRef` in the same
frame. Oblivion's `StartCombat` (Oblivion.exe 0x514660) is immediate. On an actor
already in combat it ADDS the target (process vtable +0x228 at 0x514826),
re-sorts the target list (0x5b27a0, comparator 0x614190) and makes the new
target current (+0x22c). The troll is hostile to both, fighting whichever is
nearer.

**Cause, in three parts (SkyrimSE 1.6.1170):**
- Papyrus `StartCombat` (0x9eae60) only queues the start on the task queue
  (0x6564c0). The queue ran the two calls back to back, so the second saw
  `IsInCombat()` false, skipped the stand-down and added Celebro (task
  0x657e1f → 0x6e2970). The pair was still re-aimed at Celebro.
- The pair's combat override then drove the troll toward Celebro. A combat
  override replaces fighting, so with the player in the way it stood still.
- No condition can see "the target actually fought". `IsCombatTarget` (0x803df0)
  and `GetCombatTargetHasKeyword` (0x339410) both scan the whole combat-group
  target list. Only run-on 3, **Combat Target**, reads the current one: case
  0x4a0683 reads `Actor+0x104`, as Papyrus `GetCombatTarget` (0x9e84f0) does.
  0x662be0 mirrors it from the controller (+0x2c) while in combat and clears it
  only when combat ends (0x662c44, 0x6b723c), so it stays set while searching or
  hiding.

**Fix:**
- A StartCombat within a second of one the queue made on another LIVE target of
  the same attacker is an add (`AddsTarget`). `ForceCombatNow(..., abAdd)` then
  skips the stand-down, and the pair is released so Skyrim's own multi-target
  combat fights.
- A later StartCombat, or one after the earlier target died, still retargets
  and re-pairs, so SE02's Gatekeeper is unchanged.
- Each approach package also requires `GetDistance(target alias) < 1` run on the
  Combat Target, so an attacker Skyrim has turned on someone else is never
  pulled away.
- Reverted: waiting for the first start to land before the second call. It made
  the second call a retarget, which dropped the player and pinned the troll on
  Celebro.

**Scope:** about a dozen scripts give one attacker two live targets in a row.
Nehrim: the intro guards-vs-trolls trigger, `MQ01TateScript`, `CalistoScn`,
`NQ01TheophilScript`. Oblivion: `Dark18MotherScript`, `MS91MazogaScript`. The
mine-exit finale gives each troll one target (the player) and Merzul one (troll
A05), so it keeps its pull. Tests:
`TestStartCombatIsForced::test_same_burst_startcombat_adds_a_target_and_unpairs`,
`TestCombatApproachPool::test_override_pulls_only_toward_the_current_combat_target`.

## A forced attacker fights only its own targets (2026-12-18, Nehrim MQ01Tate)
<a id="a-forced-attacker-fights-only-its-own-targets"></a>

**Code:** `TES4_CombatQueue` (`SlotOf`, `ClearSlot`), `tes5_import/actors/combat_approach.py` `_slot_factions`,
`tes5_import/base/owned_records.py` `add_enemy_pair`.

**Symptom:** after Tate's siege every mage was dead, yet Bartulus, Malte and Kelrim kept Tate (`WachsoldatTateRef`)
as their combat target, so the player could never talk to him for the reward (run n26).

**Cause:** `ForceCombatNow` made every forced pair hostile through ONE shared pair of enemy factions,
`TES4ForceCombatAttackers` / `TES4ForceCombatVictims`. The mages' `StartCombat WachsoldatTateRef`
(`MQ01MagierAttackZoneTrigBoxScript`, `TateScript`) put Tate in Victims. The soldiers' own `StartCombat` on the mages
(`MQ01TateScript`) put them in Attackers, so they were enemies of Tate. Probed in the kept game: Tate in Victims, the
soldiers in Attackers, all three `GetCombatTarget` = Tate. Oblivion's StartCombat is per pair. The old note "cross-pair
contamination is accepted between NPCs" was wrong.

**Fix:** each of the pool's 32 pair slots owns its own enemy pair (`TES4ForceCombatAttackers<n>` /
`TES4ForceCombatVictims<n>`, listed in slot order in `TES4CombatSlotFactions`, the queue's `SlotFactions`).
- A forced attacker takes a slot: its own, else a free one, else one whose attacker is dead. It joins A_n, and every
  target it is given joins V_n, so it is hostile only to its own targets. Same-burst adds join the same V_n.
- A StopCombat on the attacker, or the slot's reuse, takes the attacker and its targets back out.
- Each forced actor also leaves the shared pair, which cleans saves from older builds.
- The shared pair remains the fallback when the quest has no `SlotFactions` (an older import) or all 32 slots hold
  live attackers. The converted call sites are unchanged.

### <a id="a-forced-attacker-calms-down"></a>A forced attacker calms down

**Code:** `TES4_CombatQueue` (`SettleRaised`, `FightOver`).

`ForceCombatNow` raises an attacker of Aggression 0 to 1, or Skyrim ends its fight at once. TES4's `StartCombat` raises
nothing, and an actor of TES4 Aggression 5 or less never starts a fight itself. The raised value used to stay for good.
Nehrim MQ06 (2026-12-24): Melvin (Aggression 5) is sent on a golem outside the sanctum. Inside, he summons a creature to
help the player; it is in the golems' faction, his faction's enemy, so he attacked it on sight and reached the energy beam
only when that fight ended, 3 to 25 game minutes later. His record was right (tier 0); in game he read 1.

The queue now notes an attacker it raised. Once the attacker is out of combat and every target it was given is dead, it
gets Aggression 0 back and leaves its slot. The queue looks every 3 seconds while a loaded raised attacker still fights.
An enemy of the player (`WIPlayerEnemyFaction`) and an attacker with a target alive keep the raised value.

## A SetStage that starts a quest keeps its variables (2026-09-25, unconfirmed in game)
<a id="setstage-start-keeps-variables"></a>

`SetStage` on a stopped quest starts it, so it resets the quest script's `Auto`
properties exactly as `Start()` does. TES4 authors write a quest's variables
before its first stage: the Shivering Isles door (`SEDoorToShiveringIslesScript`)
stores the leveled Gatekeeper in `SE02.GatekeeperRef`, and SE02 only starts
later at `SetStage SE02 5` in the waiting room. The start wiped it, and
`SE02OrcCaptainScript` logged `Cannot call IsEssential() on a None object` every
tick. It never made the Gatekeeper invincible, never put him in
`SE02SpecialCombatFaction`, and never started the staged fight.

**Fix:** `SetStage` on a quest with a script converts to
`TES4_<Script>.TES4SetStage(<quest> as TES4_<Script>, N)`. That Global sits beside
`TES4Start`, routes a stopped quest through `TES4Start`, then calls `SetStage`.
`conversation_sequence` recognizes both call shapes.
Its locals are named `TES4_started` and `TES4_done`, as no source variable is: until 2026-12-28 they were `started` and `done`,
and New Vegas's `VCG04QuestScript`, the one quest script with a variable `Done`, lost its stage's answer ("Failed to find
variable ::done_var" as it loaded).

**The write-back keeps a value a stage set meanwhile** (`_restore_if_reset` in
`assemble.py`). Two callers can start a quest together: SE05's stage 200 and
SE04Shell's stage 200 both `SetStage SE06 5`. The second finds SE06 not yet
running, starts it too, and its `SetStage(5)` fragment (`TotalSaints 8`,
`TotalSeducers 15`) can run while the first caller is still writing its copies
back, so the copies (all 0) overwrote both totals. With `TotalSeducers` 0,
`SE06DarkSeducerSCRIPT` set 140 ("all Dark Seducers dead") on the first kill,
Kaneh went for the altar at 150 with Seducers still alive, and `se06_battle`
stopped there 4 times of 4 on 12-04. Scratch diagnostic from the
`mwtest_se05_report` checkpoint (`setstage SE05 200`, then read the totals),
traced with `tools/script/script_debug.py`: the totals read 0, 15, 0 within
one second, 1 run of 2 lost them. A claim that made the second caller wait until
`IsRunning()` still lost them 2 of 3: the quest is running before the first
caller's write-back ends. Now each copy is written back only while the variable
still holds its reset value (0, 0.0, False, "" or None): 6 of 6. A fresh quest's
copies are all 0, so nothing is written back at all. Left open: a fragment that
deliberately sets a variable to 0 during the restart of a stopped quest whose
older value is still being written back.

## SetStage re-evaluates alias packages
<a id="setstage-re-evaluates-alias-packages"></a>

**Code:** `TES4Polyfill.StageSet`, `static_scripts/TES4_StagePackageAlias.psc`,
`_quest_vmad` in `tes5_import/dialogue/quest.py`

Oblivion picked up a package gated on a quest stage on its own once the stage
was set. Skyrim re-checks an actor's packages only on `EvaluatePackage` (vanilla
stage fragments call it on the aliases they change), a forced alias fill, or a
package ending. Nehrim's nightmare shows the gap: `MQ01CelebroDeadScript01` sets
MQ00 20, which turns on Celebro's walk to the troll (`MQ00Cel02ZumTroll`, `GetStage
MQ00 == 20`), and enables the troll 2.5 s later. In game the stage landed at
23.5 s and the walk only started at 26.7 s, when the combat pool's `ForceRefTo`
re-checked him, so the troll caught him standing at his start.

Every converted `SetStage` now ends in `TES4Polyfill.StageSet` (inside
`TES4SetStage`, or `TES4Polyfill.SetStage` for a quest with no script), which
sends the SKSE mod event `TES4StageSet<quest FormID>`. The importer attaches
`TES4_StagePackageAlias` to every alias that carries the quest's packages; it
registers for its own quest's event and calls `EvaluatePackage` on its actor.
Walking the aliases in the caller instead would block it: `Quest.GetAlias` and
`EvaluatePackage` are delayed natives (absent from the CK wiki's non-delayed
list, as are SKSE's `GetNthAlias`), about a frame each, the same stall the
combat queue removed from the Nehrim mine exit. Each alias runs on its own
thread, and the caller pays one `SendModEvent`.

## ResetInterior sends moved-in references home (2026-09-24, confirmed in game)
<a id="resetinterior-sends-moved-refs-home"></a>

**Symptom:** the previous Arena opponent's corpse still lies in the arena on
the next match.

**Cause:** the 26 combatants are authored in `ArenaCombatantsHolding` and a
match INFO `MoveTo`s one into `ArenaMatchCell`; the reward INFO's
`ResetInterior ArenaMatchCell` cleared the corpse in Oblivion. Skyrim's
`Cell.Reset()` resets only references whose editor location is that cell, so
a moved-in corpse stays.

**Fix:** the authored indicator of "can be in cell C without belonging to it"
is a script's `X.MoveTo M` with the marker M placed in C and X placed
elsewhere. `tes5_import/dialogue/reset_interior.py` writes one FormList
`TES4Movers_<cell>` per cell any script resets, and `ResetInterior C` becomes
`TES4Polyfill.ResetInterior(C, TES4Movers_c)`: each listed reference still in
C goes back via `MoveToMyEditorLocation()`, then `C.Reset()`.

### Renaming a converted call can silently disable a post-pass (2026-08-19)

**Symptom:** after the StopQuest run-bit change, ALL arena dialogue stopped —
no announcer line, no subtitle, and the gate never opened. Regression, not a
new bug.

**Cause:** `_hoist_quest_start_above_writes` exists because Skyrim's
`Quest.Start()` resets every `Auto` property, so the authored TES4 idiom
"seed the variables, then StartQuest" must become "Start, then seed". Its
`_QUEST_START_RE` matched only the literal `Q.Start()` shape. Converting
`StartQuest` to `TES4Polyfill.StartQuest(Q, TES4Stopped_Q)` renamed the call
out from under that regex, the hoist stopped firing, and every seeded write
was clobbered again — **91 writes across 43 scripts** (every arena match INFO,
the arena betting, FGC01), reproducing the exact softlock the hoist was
written to fix. The polyfill still calls `Q.Start()` internally, so the
hazard was unchanged; only the pattern that detected it moved.

**Rule:** when a converted call site changes SHAPE, grep for every post-pass
regex that matches the old shape. A post-pass that silently stops matching
fails open — no error, no warning, just the original bug back.

**Second, independent clobber (same symptom class):** `pipeline.py`'s
`_state_writes_before_setstage` hoists literal state writes ABOVE the first
`SetStage` (so an inline stage fragment's `EvaluatePackage` sees committed
state). That runs AFTER the converter's post-processing, and it can lift a
write above `SetStage` while leaving the `Start()` below it — stranding the
seed again (`ArenaICGrandChampion.CrazyIdea`, 2 sites). Fixed by
re-establishing the invariant on that pass's own output.

**This was a fixpoint re-run until 2026-08-28**, and read like one: the hoist
was called a second time, from a fabricated `ScriptConverter.__new__(...)`
instance (it never touched `self` — only three class-level regexes). Nothing
proved the two reordering passes could not ping-pong. It is now
`tes5.blocks.hoist_quest_start_above_writes`, a module function
`_state_writes_before_setstage` calls on its own result as an ordinary fixup
— the same emitted lines, but a pass repairing what it just did rather than
two passes iterating to agreement.

**Guard:** the invariant is "no write to `Q.<prop>` may precede a `Start()` /
`TES4Polyfill.StartQuest` on the same `Q` within one straight-line run".
Measured on the shipped build: 91 → 0.

## The SCRO table outranks the script TEXT (2026-08-22)
<a id="scro-table-outranks-script-text"></a>

**Oblivion runs the COMPILED script, not the source the CK shows you, and the
two can disagree.** When a record is renamed after its scripts were last
compiled, the source keeps the old name while the compiled form-reference table
(the `SCRO` array) keeps the FormID. The engine reads the FormID, so the stale
spelling is completely invisible in-game.

Converting the TEXT, such a name resolves to nothing. Two failure modes, both
measured:

| Symptom | Where | Cost |
|---|---|---|
| Undefined identifier | Knights.esp `TES4_QF_ND00/03/07/09` | CHECKER error → **no `.pex` for the whole script**, so every OTHER stage of the quest dies too |
| Property declared but bound to nothing | Oblivion.esm `TES4_QF_SE02` | compiles fine; the first use ABORTS the fragment ([tes5_import_dialogue.md](tes5_import_dialogue.md), `_adopt_master_special_records`) |

Knights.esp's stage result scripts still read `player.additem NDArmorCuirass 1`
and `player.additem NDLL0WeaponSword 1` while their SCROs bind
`NDArmorHeavyCuirass1` ("Cuirass of the Crusader") and
`NDLL0WeaponSwordLvl100` — these fragments are what hand out the Crusader
relics. Oblivion's SE02 stage 15 reads `startQuest SE02FIN`, a name no record
carries, while the SCRO binds the real quest `SE02Conv`; the Shivering Isles
post-quest dialogue quest was silently never started.

### Recovery is a SET DIFFERENCE, not a positional walk

`pipeline.resolve_scro_aliases()`. The compiler's emission order does **not**
follow source order — `player.additem X` emits the receiver first, so the ND03
stage reads `ND02 / ND02 / ND02 / player / NDArmorCuirass / ND03` against SCROs
`[Player, ND02, NDArmorHeavyCuirass1, ND03]`. A positional walk mis-binds. The
CONTENTS of the table, however, are exact:

- a SCRO whose EditorID the body never spells = a form referenced under some
  other name;
- a body name that resolves to no record = a reference with no form.

**Exactly one of each ⇒ they are the same reference.** Anything less certain
binds nothing.

A prefix rule does not work either: two of the five Knights renames only append
(`NDLL0WeaponSword` → `…Lvl100`) but `NDArmorCuirass` → `NDArmorHeavyCuirass1`
inserts a word in the middle.

### Tokenising the body — the two traps

- **Command names must be dropped** (`low in FUNCTION_MAP`): a command is not a
  form. Otherwise `setstage` looks like an unresolvable name.
- **Quoted EditorIDs must be KEPT, quotes stripped.** Oblivion's parser accepts
  quotes around any EditorID and vanilla uses them. Stripping the whole literal
  made TG03Elven's `PlaceAtMe "TG03LlathasasBust"` look unspelled, and that
  stage's `IsXBox` — an OBSE command with no `FUNCTION_MAP` entry — looked like
  the rename it paired with. It would have bound a variable to a statue.

### Measured selectivity

| Plugin | fragments scanned | aliases fired |
|---|---|---|
| Oblivion.esm | 9,892 (2,393 SCPT + 1,870 QUST stages + 5,629 INFO) | **1** (SE02FIN → SE02Conv, a true rename) |
| Knights.esp | 495 (194 SCPT + 146 QUST stages + 155 INFO) | **5**, across the four failing quests (ND00 twice, ND03, ND07, ND09) |

Oblivion's other 22 stage scripts with unresolvable names have **no** unspelled
SCRO — master-owned records and local variables, correctly left alone. Full
Oblivion `--scripts-only` rebuild after the change: 16,518/16,518 compile, and
exactly ONE of the 16,518 `.psc` files differs from the pre-change baseline.

### Handlers that name a property directly need their own hook

`_convert_ref` and the bare-identifier path in `_convert_expression` both
consult the alias map, but `startquest`/`stopquest`/`getquestrunning` build the
property name themselves via `_safe_property_name` and bypass both — that is
why SE02 still emitted `SE02FIN.Start()` after the first fix. Any new handler
that skips `_convert_ref` must call `_scro_alias_for()` itself.

### <a id="bytecode-names-stale-script-text"></a>The bytecode names every stale spelling, line by line

The set difference above pairs only ONE stale name with ONE unspelled SCRO.
TamRes.esm (TWMP's resource pack) renamed records after its scripts compiled,
and 7 of its 57 scripts failed to compile on the old names (found 2026-12-16):

| Script | Stale text | Record now | Why the set difference failed |
|---|---|---|---|
| CellarKeyhole{Bronze,Gold,Iron,Silver}Script | `AADDBronzeKey` | `CellarBronzeKey` | locals (`parent`), `scn` name, block type, `playgroup forward` also resolve to nothing |
| TamResSpearmanScript | `TamResLegionLongspear` | `WeapLegionLongSpear` | the block type `GameMode` resolves to nothing |
| TamResAlchemySinkPackScript | 10 `TamResX` names | `X` | ten stale names, ten unspelled SCROs |
| TamResBakingScript | `TamResYeast`, `TamResSalt` | `Yeast`, `Salt` | the message text "1 Yeast and 1 Salt" spells both, so no SCRO is unspelled |

SCRO ORDER does not settle it: compilers append a form on first use, but a
script edited after its first compile keeps its old slots, and 633 of
Oblivion.esm's 2,109 fully-spelled scripts list their SCROs out of first-use
order (measured 2026-12-16 over the export).

The compiled SCDA does settle it. Its layout (read from TamRes.esm, matching
xOBSE's reader): each statement is `opcode u16, length u16, data`; a
`ref.Command` statement is prefixed by opcode `0x1C` and the ref's slot; every
form operand is `r` (0x72) and a 1-based slot. Slots number SCRO **and** SCRV
(local ref variable) subrecords together, in record order, so the export writes
`SCDA=<hex>` and `SCRV[i]=<slot>` beside `SCRO[i]` (`emit_script_refs`).
Variable declarations compile to nothing and every other code line to one
statement, so lines and statements pair up; `bytecode_aliases` refuses a
script whose counts differ. On each line, the names that resolve to no record
(locals excluded) pair in order with the forms its statement reads that the
line's resolved names do not, but only when the two counts agree: `playgroup
forward 1` reads no form, so `forward` pairs with nothing. A name pairing two
different ways is left out. Exports from before this change carry no SCDA and
keep the set difference. Only SCPT records export SCDA so far; QUST stage, INFO,
package and terminal result scripts still use the set difference.

## Zero-argument commands must be ROUTED or they survive undefined
<a id="zero-argument-commands-must-be"></a>

A command taking no arguments is ALWAYS read bare, so it never reaches
`_emit_function` through the call path — it must be in `_BARE_NO_EQUIV_COMMANDS`
(with a `FUNCTION_MAP` entry) or the name reaches the compiler as an undefined
identifier and fails the CHECKER. Added 2026-08-22:

- `getcurrentweatherpercent` — the spelled-out form of `getweatherpercent`, used
  by Knights' `ND08WraithSCRIPT`. Both now reach the real handler and return
  `Weather.GetCurrentWeatherTransition()` (0..1). `getweatherpercent` was
  previously caught by a stub list that returned a constant `0`, which made
  every `< 0.1` "still transitioning" test permanently true.
- `isplayerslastriddenhorse` — the other authored spelling of
  `GetPlayerHasLastRiddenHorse` (both are engine function `0x1153`, confirmed via
  `tools/misc/uesp_lookup.py`). No Skyrim equivalent; neutralised to `0` with an
  `;NE:` marker.

## A raw FormID in a FORM-ARGUMENT slot is never a numeric literal
<a id="raw-formid-form-argument-slot"></a>

`_convert_expression`'s bare-identifier path only reinterprets a **6-8 digit**
token as a FormID, because anywhere else a short run of digits is an ordinary
number. In an argument slot the engine reads as a FORM there is no such
ambiguity, and the LOW ids are the ones scripts write by hand: Knights'
`ND10TimeStopSpellScript` tests `GetIsID 7`, i.e. the Player NPC_ at
`0x00000007`.

Left a literal it produced `Form == Int` (checker error, no `.pex`) plus a
phantom `Form Property d7` — `_safe_property_name` prefixing the digit.
`_form_operand_edid()` resolves any 1-8 digit token in such a slot.

**An `ActorBase`-typed `Player` property must bind to `0x7`, not `0x14`.** Both
binders (`dialog_converter`, `object_scripts`) hardcoded the reference id; the VM
refuses a reference into an `ActorBase` property and the script's whole init
aborts. Skyrim's Player ActorBase is `0x00000007`, the same id as TES4's.

## TES4's destroyed flag has no Papyrus READER — mirror it in a FormList (2026-08-27)
<a id="tes4s-destroyed-flag-has-no"></a>

**Symptom.** Closing the Kvatch Oblivion gate teleported the player out
correctly, but the gate stayed standing and MS48 never advanced past stage 10.

**Cause.** `MS48OblivionGateScript`'s only `setstage ms48 50` is gated on
`getdestroyed == 1`:

```
begin gamemode
  if getdisabled == 1
    return
  endif
  if getdestroyed == 1 && getstage ms48 < 50
    setstage ms48 50
  endif
```

**What `SetDestroyed` actually does**, per the CK wiki's own page:

> "Objects that have been Destroyed no longer present mouseover text and
> cannot be activated. Note that they still exist, and continue to render and
> process events normally — they are **not Disabled or Deleted**, and their
> visual **Destruction State, if any, is unaffected**."

So it is *only* non-interactability. Three states share the word "destroyed"
and are all distinct — in Oblivion.exe they are literally different bits of
`[ref+8]`:

| State | Oblivion bit | Read in Papyrus by |
|---|---|---|
| destroyed **flag** | `0x2000` | *(no member — see below)* |
| enable state | `0x800` | `IsDisabled()` |
| DEST destruction **stage** | *(not a flag)* | `GetCurrentDestructionStage()` |

**Availability of the reader.** Skyrim exposes the setter to Papyrus
(`ObjectReference.psc:553`) but **not** the getter. `GetDestroyed` is real —
it is a console command (`0x10CB` / 4299) and a condition function (CTDA
index 203, no params, per xEdit `wbDefinitionsTES5.pas:336`) — but it has no
`ObjectReference` member: **0 hits across every vanilla `.psc`**, and it is
absent from the CK wiki's ObjectReference member list.

The CTDA route is not usable either, and not worth building: **0 of 134,748
conditions** across all 16 exported plugins use function 203.

**This conversion never writes a DEST subrecord** (grep `tes5_import/` — the
signature appears only in comments), so `GetCurrentDestructionStage()` returns
0 for *every* converted record. Both spellings of `getdestroyed` were
therefore dead reads that could never become true, and every quest advancing
off its own destruction was stuck.

**Do not shadow it in a script Actor Value.** `SetActorValue`/`GetActorValue`
are declared on `Actor.psc` (lines 521/143), **not** on `ObjectReference`, so
they do not compile against the things TES4 destroys — the Kvatch gate is a
`DOOR`, and the rest are activators, statics and trap triggers.

**The fix.** A conversion-owned FormList, `TES4DestroyedRefs`:

* `tes5_import._create_destroyed_formlist` mints it at
  `writer.chargen_fid_base + 0x44`, in the already-reserved 0x800 gap beside
  the ForceCombat FACT pair — a fixed slot, so **no FormID drift**.
* `TES4Polyfill.SetDestroyed(ref, list, bool)` calls the real native *and*
  mirrors the write into the list; `GetDestroyed(ref, list)` reads it back.
  `AddForm` / `HasForm` / `RemoveAddedForm` are native and work on any
  reference type, and script-added entries persist in the save.
* Every writer routes through the polyfill — `setdestroyed` is a special
  handler in `converter.py`, **not** a `constants.py` direct-native mapping.
  A direct mapping there silently bypasses the mirror and reproduces the bug.
* `CloseCurrentOblivionGate` / `CloseOblivionGate` / `DestroyAfterAnimation`
  all take the list and go through the same setter.

**Measured in the built artifacts (Oblivion.esm):** FLST `0118E17B`
`TES4DestroyedRefs`; 138 `SetDestroyed` writers, 26 `GetDestroyed` readers and
19 `DestroyAfterAnimation` calls across 69 scripts; 89 VMAD properties, all
bound to `0118E17B`, none misbound; zero remaining bare-native writes and zero
`GetCurrentDestructionStage` reads. `DOOR 011778C8` (MS48OblivionGate) and the
sigil-stone scripts are both bound, so the read and the write meet.

It is general, not gate-specific: tripwires, breakaway planks, cave-ins,
pressure plates, crumbling walls, Elven statues, the MQ06 Paradise portal and
all 20 gate-closing scripts use the same mechanism, including the
`setDestroyed 0` re-arm path (`TES4Polyfill.SetDestroyed(Self, list, false)`).

## Closing an Oblivion gate is the destroyed FLAG and nothing else (2026-08-27)
<a id="closing-oblivion-gate-destroyed-flag"></a>

Decompiled from `Oblivion.exe` (the Nehrim install), so this is the engine's
own answer rather than an inference:

| | Address | What it does |
|---|---|---|
| `CloseOblivionGate` handler | `0x515ef0` | opcode `0x10DE` |
| `CloseCurrentOblivionGate` handler | `0x515d20` | opcode `0x10C0` |
| destroyed-flag setter | `0x46aa50` | `or [ref+8], 0x2000` / `and ...,~0x2000` |
| `GetDestroyed` handler | `0x4f82c0` | `[ref+8] >> 0xD & 1` — same bit |
| `Disable` handler | `0x50a240` | tests/sets bit `0x800` — a DIFFERENT flag |

Walking every call target transitively from `0x515ef0`: the flag setter
`0x46aa50` **is** reachable; `Disable` `0x50a240` is **not**, at any depth.
So closing a gate sets one bit and does nothing else.

**Then why does the gate visibly disappear?** Because the visible portal is an
*animation*, not the reference's presence. The gate NIF
(`Oblivion\Gate\OblivionArchGate01.NIF`) carries exactly three sequences —
`Forward`, `Backward`, `SpecialIdle` — and the gate's own `GameMode` re-issues
the looping one only while it is not destroyed:

```
if GetDisabled == 0 && GetDestroyed == 0
    if IsAnimPlaying == 0
        playgroup specialidle 1
```

Once the flag is set that branch stops running, the loop is no longer
re-issued, and the portal closes itself. UESP's "the gate ... disappearing" is
describing this, not a `Disable`.

**Do NOT `Disable()` the gate.** Two independent reasons:

1. Oblivion never does (measured above), and Bethesda's own MQ14 stage script
   closes three gates with bare `CloseOblivionGate` while disabling only a
   *sound* marker (`MQ13Gate2Sound.disable`) — proof they reached for
   `.disable` when they wanted it, and did not here.
2. It would break the quest. The gate's poll opens with
   `if getdisabled == 1 / return`, *above* the `getdestroyed` stage check, so
   a disabled gate can never run its own `setstage`.

It is also not available: Skyrim refuses `Disable()` on a reference with an
enable-state parent (`SkyrimSE.exe`: "cannot disable an object with an enable
state parent" — and symmetrically "cannot enable ..."), and `MS48KvatchGate`
has `XESP.Reference=00091229`. Disabling that parent instead is wrong too —
`MQ13CountessBattleMarker` parents all four MQ13 gates, so it would close
gates the script left open.



## Script conversion: known defects found during the parse-tree rewrite
<a id="script-conversion-known-defects"></a>

The `script_convert/` rewrite (see the parse-tree plan) reproduces **current
behaviour, bugs included** — the tree path emits the same wrong thing the regex
path emits, and defects are recorded here instead of being fixed inline. Fixing
is separate work, done on a foundation where the fix is one transform rather
than one more repair pass.

Each entry says how it was measured and what is *not* yet known, so nothing here
gets treated as more certain than it is.

---

## 1. Cross-plugin script types are a BUILD-ORDER dependency (measured 2026-08-28)
<a id="1-cross-plugin-script-types"></a>

**Status:** not a runtime defect. Recorded because it is invisible to both
whole-tree repair passes and will matter to stage 5.

A converted script can declare a property typed as a script owned by another
plugin, which its own output directory does not contain:

| Plugin | Distinct missing script types | Property declarations | Files |
|---|---|---|---|
| Translation.esp | 165 | 830 | 179 |
| Knights.esp | 14 | 42 | 25 |
| Morrowind_ob.esm | 5 | 10 | 4 |
| **Nehrim.esm** | **0** | 0 | 0 |
| **Oblivion.esm** | **0** | 0 | 0 |

The split is exact: **every plugin with masters has them; both standalone
plugins have none.** Examples — `TES4_AltaroftheNine`, `TES4_FXDustFall01SCRIPT`
and `TES4_TG03Main` are declared by `Knights.esp` scripts and defined in
`Oblivion.esm`; `TES4_HMSfromFloat24h` is declared by
`Translation.esp/TES4_AAWaitMenuActorScript.psc` (which calls `.TES4Call()` on
it three times, from OBSE `Call HMSfromFloat24h GameHour`) and defined in
`Nehrim.esm`.

**Verified**: every one of the sampled missing types IS generated into its
owning plugin's output (`TES4_AltaroftheNine.psc` etc. are present under
`output/Oblivion.esm/`), and all plugins deploy to the same `Data/Scripts/`
folder, so the `.pex` resolves at runtime. `tools/script/compile_papyrus.py`
already carries `--extra-headers` for exactly this case.

**Not yet known**: whether every one of the 165 Translation.esp types resolves
(only a sample was checked), and whether a *compile* of one plugin in isolation
fails without `--extra-headers`. Neither affects a full-pipeline build.

**Why it matters to the rewrite**: `_comment_undeclared_identifiers` cannot see
this class at all — the property *is* declared, it is just typed as a script
absent from this output tree. A symbol table spanning plugins can check it; the
grep passes cannot.

---

## 2. Shadowed command handlers in `_emit_function` (measured, pre-existing)
<a id="2-shadowed-command-handlers-emitfunction"></a>

Six TES4 command names have two competing branches in the 201-branch chain, one
of them unreachable. Dated with `git log -L`, they split into two opposite
kinds:

**(a) Superseded corpses — safe to delete, zero output change.** The
earlier-in-file branch is the *newer* commit; a better handler was added above
the old one and the corpse left below: `getpcisrace` (L7338 shadows L8166),
`ispcexpelled`/`getpcexpelled` (L6391 shadows L8016), `isexpelled`, `expel`
(L7380 shadows L8008).

**(b) Unreachable NEW code of UNKNOWN correctness.** Commit `fd04769`
(2026-07-28, "handle OBSE extensions") added implementations that an older stub
~1,100 lines above silently defeats:

- **`forceflee`** — the new branch emits `SetActorValue("Confidence", 0)` +
  `EvaluatePackage()`; the April stub at L7299 returns `;NE: ForceFlee` + `0`
  and wins. Its sibling name `flee`, added in the same commit, **does** reach
  the new code — so one commit's two names behave differently today.
- **`positioncell`** — the new branch emits `SetPosition(x,y,z)` + `SetAngle`;
  the 2026-07-20 stub at L6604 wins. `positionworld` works, `positioncell`
  returns `0`.

**This code has never executed.** It was shadowed at birth, so it has never
produced a line of output or been seen in game, and its rationale comment is an
argument rather than evidence — it is *not* known to be better than the stub it
lost to. Enabling it changes output and needs an in-game test; it is out of
scope for the rewrite.

**A precedence inversion, not a duplicate**: `getbookread` is in `_NO_OP_FUNCS`
(L7477) but `bookread` is not, so the membership test at L7500 claims
`getbookread` and the later L8503 branch is reachable only for `bookread`.
Deleting that branch wholesale would change `bookread`'s emitted comment text;
only the `'getbookread'` tuple entry may be removed.

---

## 3. Two latent scanner bugs — both FIXED in stage 3 (measured 2026-08-28)
<a id="3-two-latent-scanner-bugs"></a>

Found while replacing the hand-rolled scanners with the lexer. Both were cases
where the old character-level code did the wrong thing on input the corpus
happens not to contain, so neither changed emitted output — verified by a
zero-diff rebuild of all 38,612 scripts across four plugins after each fix.

**`_split_logical` was not quote-aware.** It tracked parenthesis depth but not
string state, so `MessageBox "a || b"` split into two parts. Verified over
413,210 comparisons: no corpus script has `||` or `&&` inside a string literal.
**Fixed** — the parser-based replacement is quote-aware by construction.

**Two regexes missed digit-leading EditorIDs.** An Oblivion EditorID may start
with a digit (`"1TrapFireMineWorldRef"`, `"2akulaSdoorSa"` — 118 lines, 16
distinct ids, across Nehrim, Morrowind_ob and Translation), but both
`_QUOTED_MEMBER_RE` and `_QUOTED_NAME_RE` required a letter or underscore
first, so those kept their quotes. Only `_safe_property_name` saved them: it
strips the quotes *and* prefixes the `d` that makes the name legal Papyrus, so
quoted and unquoted spellings happened to normalize to the same property
(verified for all 12 sampled ids). Anything reading the name without going
through it would have hit the `_MQ01Tate_` failure that
`_QUOTED_NAME_RE`'s own comment describes — a property bound to nothing,
throwing at every use.

**Fixed** — both name classes widened to `\w+`, and `_unquote_identifiers`
now delegates to `parser.unquote_member_names`, where "a quoted name touching
a `.`" is a structural test rather than a lookahead/lookbehind pair with a
second character class to keep in sync. Verified identical on all 206,612
source lines before the substitution.

**A non-finding, recorded so it is not re-investigated:**
`d1TrapFireMineWorldRef.MoveTo(d1TrapFireMineWorldRef)` looks like an object
being moved to itself, but it is the deliberate conversion of TES4
`Reset3DState` (`converter.py`, `fname_low == 'reset3dstate'`) — `MoveTo(self)`
is the Skyrim idiom for forcing a 3D reset.

---

## 4. Authored typos in source scripts (measured, not our bug)
<a id="4-authored-typos-source-scripts"></a>

The parser degrades an unparseable line to a `Raw` node rather than failing the
script — Oblivion's own compiler was permissive, and a script that fails to
convert takes down every other script declaring a property of its type. Across
all 19,013 script bodies in 10 plugins there are **17** such lines, every one an
authored typo:

- `MG09Script` line 132 (Oblivion.esm): a stray `` ` `` after `endif`.
- `SE09BodyPartActivatorScript` (Oblivion.esm): a bare `:` where the author
  meant `;`, so a comment line lexes as code.
- `AkarusScript`, `MelvinScript`, `AchievementsQuestScript` (Nehrim.esm): bare
  `-----` / `:= == ==` separator lines with no leading `;`.

No action needed; recorded so a future session does not re-investigate them.

---

## 5. Divergent block scanners in the repair passes — FIXED in stage 4 (measured 2026-08-28)
<a id="5-divergent-block-scanners-repair"></a>

Four post-emit passes each re-derived Papyrus block structure from text, with
their own keyword spellings, and disagreed. The disagreements were invisible
because they only bite on shapes the emitter does not currently produce —
exactly the class of latent defect §3 records.

**`_remove_dead_code_after_return` did not know `If(`.** `_balance_if_endif`
matched `if ` *and* `if(`; the dead-code pass matched only `if `. So a `Return`
inside an `If(x)` block counted as top-level, and **every statement after that
block was rewritten to `;  <line>  ;dead code after Return`** — live code
silently commented out, including the `EndIf` itself:

    Event A()          old ->  Event A()
    If(x)                      If(x)
    Return                     Return
    EndIf                      ;  EndIf  ;dead code after Return
    foo                        ;  foo  ;dead code after Return
    EndEvent                   EndEvent

**A third divergence, same shape**: `_hoist_quest_start_above_writes` carried
its own barrier list (`_HOIST_STOP_RE`) which matched a bare `Function` but
not a typed `Int Function` header — so a `Quest.Start()` could in principle
hoist ACROSS a function boundary into an unrelated body. Also unreachable:
walking back from all 40,586 files' `Start()` sites crosses a typed header
**0 times**. A 200,000-case randomised differential found the loop rewrite
byte-equivalent to the old cursor loop once the barrier was held constant,
and every divergence with it unpinned was this hardening.

**Not currently reachable**: censused all 40,586 generated `.psc` — **0 lines**
begin `If(`, `While(` or `ElseIf(`; the emitter always writes a space. The
pass also missed `While(` openers and typed `Int Function` headers (which
`_balance_if_endif` did handle), both harmless for the same reason.

**Fixed** — `script_convert/tes5/blocks.py` classifies an emitted line once
(`classify`) and resolves depth/stack once (`scan`); the passes consume `Line`
records and no longer mention a keyword. A future emitter change to `If(` now
lands on every pass at once instead of on one of them. Verified: the
scan-based rewrite is byte-identical to the old logic on all 40,586 files, and
a 24-case adversarial suite of unbalanced input agrees everywhere except this
bug.

---

## 6. Two divergent boolean-function lists (measured 2026-08-28)
<a id="6-two-divergent-boolean-function"></a>

`_BARE_BOOL_FUNCTIONS` (constants.py, 21 names) and the `_BOOL_FUNC_NAMES`
regex inside `_convert_expression` (34 names) both answer *"does this TES4
function return a boolean?"* — and agree on only **10**. Which collapse a call
receives depends on which list happens to name it: `ref.IsDisabled == 1`
collapses to `ref.IsDisabled()`, `ref.GetDetected == 1` does not.

**Reachable, and wide**: 24 names are in the regex only, used **3,577 times
across 1,944 scripts** (`isactionref` 1,597, `getincell` 688, `getstagedone`
447). 11 names are in `_BARE_BOOL_FUNCTIONS` only.

**Deliberately NOT fixed during the parse-tree rewrite.** Unifying the lists
changes ~1,944 scripts, which would swamp the rewrite's semantic-diff gate and
make an emitter bug indistinguishable from this fix. The rewrite's expression
emitter reads ONE table (`_BARE_BOOL_FUNCTIONS`), so the union lands as a
one-line table edit once the rewrite is verified — at which point the diff is
attributable and reviewable on its own.

---

## 7. `this` → `Self` substitution leaked INTO string literals — FIXED by the tree emitter (2026-08-28)
<a id="7-this-self-substitution-leaked"></a>

`_convert_expression`'s terminal substitution pass rewrites the TES4 keyword
`this` to Papyrus `Self` with a regex over the whole expression **text**, so it
also fires inside a quoted string:

```
authored:  "... Almalexia.esp detected. This file is deprecated ..."
shipped:   "... Almalexia.esp detected.Self file is deprecated ..."
```

Both the space and the word are destroyed, in **player-facing** message text.

**Measured**: 9 lines, all in `TES4_mwFnCheckInstallation.psc` (Morroblivion's
installation-warning banner). Narrow only because few converted scripts build
long English sentences.

**Fixed** by the parse-tree emitter, structurally rather than by a better
regex: a `Literal` node with `is_string` set is emitted verbatim and no
substitution pass can reach inside it. This is the class of defect the rewrite
exists to make unrepresentable — the same shape as the `;NE:`-inside-an-
expression family.

---

## 8. A local variable named like a built-in was shadowed by the FUNCTION — FIXED by the tree emitter (2026-08-28)
<a id="8-local-variable-named-like"></a>

`fbmwMercCalvusScript` declares `short isdead` and later tests `if isdead == 1`.
Oblivion resolves that to the VARIABLE — a local always wins over a command
name. The string path checked its boolean-function tables before its local
table, so it emitted the call instead:

```
authored:  short isdead   ...   if isdead == 1
shipped:   If (Self as Actor).IsDead()      ← reads the ACTOR, not the variable
correct:   If isdead                        ← reads the declared property
```

The script also declares `Int Property isdead Auto Conditional`, so the
emitted call ignored a property the quest actually writes.

**Fixed** by the parse-tree emitter, which resolves a bare `Ident` against the
script's own declarations before consulting any command table. Found by the
semantic diff (`calls[isdead/0]: 1 -> None`), not by a compile failure — the
old output compiled perfectly and simply did the wrong thing.

**Scope**: 1 script measured across the four verified plugins. Narrow because
few TES4 authors name a variable after a command.

---

## 9. `SetPos <axis>, <value>` wrote the WRONG AXIS — FIXED (2026-08-28)
<a id="9-setpos-axis-value-wrote"></a>

TES4 separates arguments with whitespace, a comma, or both, so
`Ref.SetPos Z, PlacePosZ` is as legal as `Ref.SetPos Z PlacePosZ`. The
handler split on whitespace only:

```python
parts = args_str.split(None, 1)      # 'Z, PlacePosZ' -> ['Z,', 'PlacePosZ']
axis  = parts[0].upper()             # 'Z,'  -- not in {X, Y, Z}
```

`'Z,'` fails the axis test and the lookup falls back to its X default, so the
value is written to the **X** coordinate:

```
authored:  Ref.SetPos Z, PlacePosZ
shipped:   Ref.SetPosition(PlacePosZ, Ref.GetPositionY(), Ref.GetPositionZ())
correct:   Ref.SetPosition(Ref.GetPositionX(), Ref.GetPositionY(), PlacePosZ)
```

**Measured**: 27 sites in 10 scripts across the four verified plugins,
including Morroblivion's `JDLevitate` and `mwRotationFix` and Nehrim's
`1MarkFxEffectScript`. `SetAngle` shares the handler and the defect.

**Fixed** by splitting on `,`-or-whitespace. Found by the statement
differential — the tree path joins arguments with `", "` and produced the
correct axis, which made the old path's output the outlier.

---

## 10. `GetLOS` was listed as taking no arguments — FIXED (2026-08-28)
<a id="10-getlos-was-listed-as"></a>

`_ZERO_ARG_REF_FUNCTIONS` names the commands that take nothing, so the token
after a leading comma (`StopCombat, Player`) is not passed as an argument
([what happens to it](#comma-argument-is-discarded)).

`getlos` was in that set, and it takes a TARGET: `GetLOS, Player` asks
whether **Self** can see the player. Promoting the argument inverted the
question and dropped it:

```
authored:  if ( GetLOS, Player == 1 )
wrong:     Game.GetPlayer().HasLOS()      ← the PLAYER's line of sight, to nothing
correct:   (Self as Actor).HasLOS(Game.GetPlayer())
```

It does not even compile ("function takes 1 parameters not 0"), which is how
it surfaced: **9 Nehrim scripts** failed once the parse tree started
preserving the leading comma. Before that the comma was discarded upstream,
so the promotion never fired and the bad table entry was inert.

**Fixed** by removing `getlos` from the set. Audited the other 61 entries
against their argument counts; it was the only one wrong.

---

## A zero-argument command DISCARDS its comma-led token
<a id="comma-argument-is-discarded"></a>

**Code:** `script_convert/emit/dispatch.py` (`_promote_receiver`)

`StopCombat, Player` used to become `Game.GetPlayer().StopCombat()`, on the
theory that the comma names the receiver. Oblivion's compiled bytecode says
otherwise. In `SchattenrufAlptraumTrollScript` (Nehrim.esm SCDA), both
`StopCombat, Player` lines compile to `17 10 00 00`: opcode 0x1017 with no
parameters and no `1C` reference prefix. The explicit
`"SchattenrufAlptraumTroll01Ref".StopCombat` compiles to `1C 00 01 00 17 10
00 00`. So the compiler throws `Player` away, and the command acts on the
calling reference.

The wrong receiver ended the PLAYER's combat and left the rope troll fighting
forever, so its travel packages never ran.

Conditions compile differently, and their rule is still the receiver
promotion. `IsInCombat, Player == 1` (MQ06KreaturMelvinScript) and
`GetDead KimFermaleRef == 1` (MQ23Trigger01Script) compile the command with
no receiver prefix, then push the ref as a stray `Z` operand before `1 ==`.
Oblivion's evaluator returns an error for that stack (settled 2026-12-24,
`Oblivion.exe` 0x4f3620, the same as the FNV decomp's `CExpression::Eval`): one
value must be left at the end (0x4f372c), a comma is no operand (0x4f3f6f), and
either error sets the script's data size to 0 (0x516fae), so the whole script
is dead from that line's first pass. `promote_subject` is unchanged: whether
the MQ07 and MQ23 scripts of this shape really die in Oblivion was not tried.

## StopCombat undoes what ForceCombat added
<a id="stopcombat-undoes-forcecombat"></a>

**Code:** `script_convert/commands.py` (`stop_combat`),
`TES4Polyfill.EndCombat`

`TES4Polyfill.ForceCombat` makes a TES4 StartCombat stick. It puts the
attacker in `WIPlayerEnemyFaction` (for a player target) or the
`TES4ForceCombatAttackers`/`Victims` pair, and raises its Aggression to 1. A
plain Skyrim `StopCombat` left those memberships in place, so the actor
re-engaged as soon as it saw its target again. Every StopCombat now goes
through `EndCombat`, which removes the actor from its ATTACKER memberships
(`TES4ForceCombatAttackers` and `WIPlayerEnemyFaction`) and then calls
`StopCombat`. The raised Aggression stays; at tier 1 it attacks only enemies
(an attempt to lower it again is under
[SE02 Gatekeeper killed by his ally](#se02-gatekeeper-killed-by-his-ally)).

Victims membership is left alone. In TES4, `B.StopCombat` stops B, while the
actor attacking B fights on. Removing B from Victims would take away its
attacker's hostility and end a fight Oblivion continues. The first version
removed Victims too, and the blast-radius review caught it.

## SE02 Gatekeeper killed by his ally: two foes stopped together
<a id="se02-gatekeeper-killed-by-his-ally"></a>

**Code:** `TES4_CombatQueue` (`NoteStop`, called for every drained StopCombat).

**Symptom (Shivering Isles SE02, run si_2c and scratch replays, about 1 run in
5):** the Gatekeeper dies offstage right after the orc scene (stage 10), so
stage 150 and Jayred's "The Gatekeeper is slain" come before the player fights
him. **Measured (OnHit / OnCombatStateChanged / OnDeath traces):** the killer is
`SE02OrcCaptainRef`. `SE02OrcCaptainScript` (fightStage 6, then
startFightDoOnce 2) stops the captain, stops the Gatekeeper, removes the
Gatekeeper's `SE02AbInvincibility` (Restore + Fortify Health 1000) and takes
both out of `SE02SpecialCombatFaction` (special-combat flag), which leaves them
allies (`SEGatekeeperFaction` +100 = Ally). In the failing runs the captain's
combat goes to 0 (his stop), the Gatekeeper's next swing hits him, his combat
goes to 1 on the Gatekeeper, and he kills the now-mortal 90-health Gatekeeper
in about 5 s before running off.

**Reverted attempts (repeats from the SE01 end save):**
1. StopCombat carried out in the caller's call, dropping the attacker's queued
   StartCombat: 0 of 1, worse. The captain stood down while still in the
   special-combat faction (removed a few lines later), at the Aggression 1 that
   `ForceCombatNow` raised for his `startCombat`, and re-attacked at once.
2. The same, plus StopCombat lowering an Aggression the queue raised back to 0:
   0 of 1.
3. StopCombat after the caller's pass, ahead of queued StartCombats, plus the
   Aggression restore: 5 of 6, no better than the baseline (about 4 of 5).

So the stop's timing is not the cause. Also ruled out by 12-run replays: the
ally/friend hit allowances (`setgs` all four to 1000: still dies) and the
leftover `TES4ForceCombat` factions (removed by console: still dies).
**Confirmed:** console `StopCombatAlarmOnActor` on BOTH actors right after
stage 10 -> 12 of 12 clean. Each StopCombat ends only its own actor's fight, the
other side is still attacking it, so it re-enters to defend; Oblivion stopped
both in one frame.

**Fix (shipped):** the queue notes each drained stop with the foe the actor was
fighting (`GetCombatTarget` before the stop). When an actor stopped less than a
second earlier was its foe, or had it as its foe, the two are a mutual stop and
both get `StopCombatAlarm`, which ends every fight against either one,
including a fight restarted by a swing already in flight. The player is never
part of a mutual stop (`StopCombatAlarm` on the player ends every fight against
them). A stop with no mutual partner is unchanged, so the victim rule above
holds.

**Measured (12-run replays from the SE01 end save, scratch case checking that
the Gatekeeper and the captain are alive and SE02 < 150 after the scene):**
before, the Gatekeeper died about 1 run in 5. A first version that only re-stopped
a pair seen fighting again (polled every 0.05 s for 2 s) lost the captain in 2
of 6. Traces showed the captain's last swing landing after both stops, the
Gatekeeper turning on him and killing him with ONE hit, because the captain was
essential through the scene and stage 10 makes him mortal with almost no health.
With `StopCombatAlarm`: 12 of 12, and in the traces swings already in flight
still land but the Gatekeeper never re-engages the captain.

**Blast radius (blocks that stop two or more actors at once; the rule fires only
if two of them were fighting each other):** Oblivion 7 scripts (Arena kicked-out,
which already calls `StopCombatAlarm` on the player; Dark05, Dark18: stops in
separate blocks, no mutual pair; MS22 stage 75, which already alarms Srazirr;
SE02 captain; SE06 Golden Saints, never fighting each other; SEMiriliUlven, her
and the creature she caught), Nehrim 3 (NQ00 battle mages, NQ01 Theophil and
the bandits, the nightmare troll). Each ends its scene's whole fight, as the
authored stops intend.

## TES4 EquipItem never adds a missing item
<a id="equipitem-never-adds"></a>

**Code:** `script_convert/command_rows.py` (`equipitem` and its OBSE
variants), `TES4Polyfill.EquipOwned`

Oblivion's `EquipItem` equips only an item the actor already carries: the
engine lineage's `Actor::EquipObject` returns when the inventory count is 0
(`references/fnv_decomp`, `Actor_EquipObject`, `aabb2 > 0` else return).
Skyrim's `Actor.EquipItem` adds a missing item first. Every converted
`EquipItem` now goes through `EquipOwned`, which equips only when
`GetItemCount > 0`.

**Measured (Shivering Isles SE03, case se03_crystal1):** every Grummite Shaman
variant carries one Obelisk staff (01 to 05), and the template's
`SE03GrummiteStaffHoldingSCRIPT` runs `EquipItem` on all five on load,
relying on Oblivion skipping the four it lacks. Converted, each shaman got
all five; the level-1 shaman's corpse gave the player staffs 04 and 05, each
staff's `OnAdd` handed out a Focus Crystal (player held 5), and
`SE03.FocusCrystals` jumped to 3 at once, so `SE03FocusCrystalScript`'s
GameMode, which steps 1 -> 20, 2 -> 30, 3 -> 40, never set stage 20.

## GetItemCount counts an inventory nothing has touched
<a id="getitemcount-untouched-inventory"></a>

**Code:** `script_convert/command_rows.py` (`getitemcount`),
`TES4Polyfill.GetItemCount`, `script_convert/emit/dispatch.py`
(`_compound_call`)

Oblivion's `GetItemCount` creates the reference's inventory before counting
(`references/fnv_decomp/src/fallout_shared/tesconditionfunctions.cpp`,
`Script_GetItemCountConditionFunction` calls
`InventoryChanges::CreateForReference(ptarget)`), so a container nobody has
opened counts its base items. Skyrim's `GetItemCount` reads 0 there, and
`RemoveItem` of an absent item or `Enable` does not create it; `AddItem` does.

Every converted `GetItemCount` on a reference other than the player goes
through `TES4Polyfill.GetItemCount`. When the count is 0, it checks SKSE's
`GetNumItems()` (which merges the base container with the changes, leveled
entries skipped) against `GetItemCount(GetNthForm(0))`. Only a listed item that
counts 0 means an untouched inventory. Then it adds and removes one lockpick
(`0000000A`, silent) and counts again. Once the inventory exists, the check
fails, so this never repeats. Side effect: one `OnItemAdded`/`OnItemRemoved`
pair for the lockpick on the container's own script. `player.GetItemCount`
stays the native call through its compound row: the player's inventory
always exists.

**Measured (Oblivion.esm, Discord report "DB quest trigger error"):**
`Dark11ChorrolDropScript` on the initially disabled sack
`Dark11ChorrolSackRef` (00031B44) sets `Dark10SpecialWizard` 100 and
`Dark11Kin` 10 when the sack holds fewer than one `DarkLachanceOrdersChorrol`.
On first entry to Chorrol, the fresh sack read 0 orders (`showinventory`: 501
items), so Next of Kin started at once. The console `additem`/`removeitem` of
a lockpick made it read 1 orders and 500 gold.

## `SetAV Speed` becomes a SpeedMult ratio
<a id="speed-write-becomes-speedmult"></a>

**Code:** `script_convert/commands.py` (`_speed_write`),
`script_convert/cross_ref.py` (`walk_speed_formula`),
`TES4Polyfill.SetTES4Speed`

TES4 walk speed is `Min + (Max - Min) * Speed / 100`. For creatures the
GMSTs are `fMoveCreatureWalkMin/Max`, for NPCs `fMoveCharWalkMin/Max`. Nehrim
overrides the creature pair to 60/160. A write to Speed becomes
`SpeedMult = 100 * walk(new) / walk(authored)`, taking the converted actor's
SpeedMult 100 as its authored speed. That baseline is an assumption, not a fact:
every converted NPC is written with SpeedMult 100 (`npc.npc_acbs`), so two
actors with different authored Speed and Athletics move alike in Skyrim
(measured in Xedilian, 2026-11-24: oblivion_quest_runs.md, SI rows).

Example: the rope troll is authored at Speed 10, and its script writes 19 on
the rope, so it gets SpeedMult ≈ 113. A SpeedMult change only applies when
carry weight changes (CK wiki, Actor Value List), so the polyfill nudges
CarryWeight by +0.1 and then -0.1.

Reads (`GetAV`/`GetBaseAV Speed`) go through `TES4Polyfill.GetTES4Speed`,
the inverse of the write computed from the current SpeedMult, and they use
the same baseline as the write. A regression proved this is necessary. With
real writes but reads still returning `ATTRIBUTE_STUB_VALUE` (100), Oblivion's
`RavenCamoranScript` saved `realSpeed = 100` instead of his authored 33. MQ05
stage 85 then "restored" him to a SpeedMult of about 126 for good, and the
Oghma Infinium's `player.GetBaseAV Speed + 10` did the same to the player.

The player's baseline stays `ATTRIBUTE_STUB_VALUE`. A Skyrim character has no
Speed attribute, so gates such as `pcSpeed >= 90` keep falling open as every
other attribute read does, and the Oghma's +10 becomes 100 → 110, about 3%
faster.

The subject must resolve to a known actor: a named ref, or the actors whose
SCRI is the script. Otherwise a write is still dropped and a read still
returns `ATTRIBUTE_STUB_VALUE`.

---

## 11. Multi-button `MessageBox` degraded to a plain text box — FIXED (2026-08-28)
<a id="11-multi-button-messagebox-degraded"></a>

`_convert_function_call` split a command line with two regexes:

```python
ref_m = re.match(r'^(\w+)\.(\w+)\s*(.*)', stripped, re.IGNORECASE)
func_m = re.match(r'^(\w+)\s*(.*)', stripped, re.IGNORECASE)
```

The argument tail then reached `_emit_function` as raw TEXT, and every handler
re-split it — on whitespace, on commas, or on both. That tears a quoted
argument apart at the first separator inside it, and a `MessageBox` is
mostly quoted arguments:

```
authored:  messagebox "Do you steer by the stars of the Lover?", "No", "Yes"
shipped:   Debug.MessageBox("Do you steer by the stars of the Lover?")
correct:   TES4_MsgButton = TES4_ShowMsg(TES4Msg_DoomstoneLoverScriptNEW_01)
```

The buttons were dropped, so the box became a notification the player could
only dismiss — the Doomstone asks a question that could never be answered.

**Measured**: 39 button menus restored and 81 `Message` properties added
across the four verified plugins. The same split also ate the space after a
sentence-ending period (`"...the crowd.He screams for help."`) in 232 strings,
because the tail was re-joined with single spaces after being split.

**Fixed** by PARSING the line instead: `_convert_function_call` now builds a
`Call` node and hands `_emit_function` the parsed `args`, so arguments are
separated once, by the parser, and a quoted literal is one token.

---

## 12. `pms <shader>, <n>` created a second, unbound property — FIXED (2026-08-28)
<a id="12-pms-shader-n-created"></a>

Branches read their first argument as `args_str.strip().split()[0]`, which
keeps the SEPARATOR on the token when the source uses the comma form. The
name then went through `_safe_property_name`, which sanitises the comma to an
underscore:

```
pms effectDrain 5   ->  property `effectDrain`
pms effectDrain, 5  ->  property `effectDrain_`     ← a different property
```

Both spellings mean the same shader, so a script using both declared two
properties for one record and only one of them was ever bound.

**Fixed** by the `arg_src()` / `arg_srcs()` accessors, which read the parsed
argument nodes; the separator is gone before the name is seen. Affects
`pms`, `sms`, `pme`, `sme` and `showmap`.

---

## 13. Twelve commands were treated as unknown by the node path — FIXED (2026-08-28)
<a id="13-twelve-commands-were-treated"></a>

`_is_known_command` gates whether `name <args>` is a call at all; an unknown
name becomes `;TODO:` over the whole line. It tested a hand-kept list of
tables, and the branch chain in `_emit_function` had grown twelve names that
appeared in none of them — `setforcerun`, `resethealth`, `setgamesetting`,
`getcrosshairreference` and nine others.

While only the string path reached the command layer this was invisible: that
path never asked the question. Routing statements through the node path made
it live, and `setforcerun 1` — the SpeedMult write — became `;TODO:` in 62
statements.

**Fixed** by deriving `_BRANCH_ONLY_COMMANDS` from the chain itself rather
than maintaining a parallel list. `foreach` is deliberately excluded: it is a
statement keyword intercepted before the command layer.

---

## 14. `GetDayOfWeek` had two conversions and the worse one won — FIXED (2026-08-28)
<a id="14-getdayofweek-had-two-conversions"></a>

The command was converted in two places that did not agree:

| Path | Emitted |
|---|---|
| `FIXED_PROPERTY_CALLS` (a call) | `(GameDaysPassed.GetValueInt() % 7)` |
| a branch in the bare-identifier path | `(GameDaysPassed.GetValue() as Int) % 7` |

`GetValue()` returns Float, so the second form typed the whole expression
Float. Assigning it to a TES4 `short` then attracted a SECOND cast:

```
DayofLastUse = (GameDaysPassed.GetValue() as Int) % 7 as Int
```

Which spelling a script got depended only on whether the author wrote the
command bare or as a call — the same command, two answers.

**Measured**: 42 call sites across Knights.esp and Morrowind_ob.esm.

**Fixed** by deleting the duplicate branch and routing both spellings
(`getdayofweek`, `getdayoftheweek`) to the table. Found by the S1 typing
harness: `symbols.type_of_expr` typed the expression Int from the tree while
the old text scan typed it Float, and the disagreement was the bug.

---

## 15. `FUNCTION_MAP` silently drops 20 entries — LATENT (2026-08-28)
<a id="15-functionmap-silently-drops-20"></a>

The literal has **537 keys but evaluates to 517**: 17 keys are written more
than once and Python keeps only the last. Four of them carry *different*
values, so a working mapping is overwritten by `(None, ...)`:

| Key | Earlier | Later (wins) |
|---|---|---|
| `getcontainer` | `('GetContainer', True, None)` | `(None, True, None)` |
| `setdoordefaultopen` | `('SetOpen', True, None)` | `(None, True, None)` |
| `setdisplayname` | `('SetDisplayName', True, None)` | `(None, True, None)` |
| `getinfame` | `(None, False, None)` | `(None, True, None)` |

**Not currently a live defect**: three of the four are rescued by an explicit
branch in `_emit_function` (which is *why* those branches exist), and
`setdisplayname` correctly degrades because Skyrim needs SKSE for it. But the
duplicates are invisible, and a future edit to the earlier entry would have no
effect. To be resolved when the command tables merge into one row per command,
where a duplicate key is detectable.

---

## 16. Two disagreeing lists of Bool-returning Papyrus names — FIXED (2026-08-28)
<a id="16-two-disagreeing-lists-bool"></a>

The same fact — "does this Papyrus function return Bool" — was recorded twice:

| Where | Form |
|---|---|
| `constants.PAPYRUS_BOOL_FUNCTIONS` | a `set` of 53 names |
| `converter._BOOL_FUNC_NAMES` | a regex alternation of 33 names |

They disagreed by **twelve names** — `IsDetectedBy`, `HasLOS`, `CanSee`,
`GetDetected`, `IsAnimPlaying`, `IsRidingMount`, `IsHostileToActor`,
`IsWeaponDrawn`, `IsChild`, `IsAlarmed`, `IsCompleted`, `IsObjectiveCompleted`
— so whether a Bool got its `as Int` depended on which list the code path
happened to consult. `Temp = Player.IsDetectedBy(x)` reached the set (which
lacked it), got no cast, and failed to compile:

```
Checker error: value with type `Bool` cannot be assigned to a variable with type `Int`
```

**Fixed** by merging the twelve into `PAPYRUS_BOOL_FUNCTIONS` and DERIVING the
regex from it, so there is one list. A side effect, and the intended one: a
`GetLOS Player == 0` now knows its left side is Bool and collapses to
`!(...HasLOS(Player))` instead of comparing a Bool to `0` — 21 scripts.

**Also fixed in the same pass**: `RETURN_TYPES` is keyed by the bare Papyrus
method, but `FUNCTION_MAP` maps some commands to a QUALIFIED name
(`rand` -> `Utility.RandomFloat`). Without stripping the class prefix,
`set randint to Rand 1 5` looked untyped and lost its cast in 4 Morroblivion
scripts.

---

## 17. Type coercion guessed from emitted text — REPLACED (2026-08-28)
<a id="17-type-coercion-guessed-from"></a>

`_coerce_float_to_int` decided whether an assignment needed `as Int` by
running four scans over the ALREADY-EMITTED Papyrus: a Float-function regex,
a `\d+\.\d+` literal probe, an identifier sweep looking up each name, and a
Bool-function regex. All four re-derive the value's type from its rendering,
where a command name inside a string literal counts as a call and the shape of
the arithmetic is invisible.

Replaced by `symbols.type_of_expr`, which types the value from its PARSE TREE
before any text exists. Verified by differential harness over the corpus:

| Plugin | Assignments to Int targets | Disagreements |
|---|---|---|
| Oblivion.esm | 1,076 | 0 |
| Nehrim.esm | 1,133 | 0 |
| Morrowind_ob.esm | 1,414 | 0 |
| Knights.esp | 570 | 0 |

Getting to zero is what surfaced §14 and §16 — both were cases where the tree
and the text scan disagreed, and the tree was right.

---

## 18. Operator precedence encoded twice, and the copies disagreed — LATENT (2026-08-29)
<a id="18-operator-precedence-encoded-twice"></a>

`tes4/parser._PRECEDENCE` (six tiers, which the parser BINDS by) and
`emit/expr._PRECEDENCE_RANK` (five ranks, which the emitter PARENTHESISES by)
were written out separately and did not match: the parser gives `==` and `<`
their own tiers, the emitter collapsed both to rank 2.

The emitter parenthesises a child only when it binds LOOSER than its parent, so
the disagreement drops the parens on an equality nested under a relational
operator. `(a == b) < c` emitted as `a == b < c`, which Papyrus re-reads as
`a == (b < c)` — a different expression. Twelve operator pairs changed
parenthesisation once the tables were unified.

**Not observed in any script.** Censused all 6,364 exported TES4 scripts, 4,010
of which use a relational operator: **zero** occurrences of the shape. It cannot
change current output, which is why the semantic diff is unmoved.

Fixed by deriving both from `tes4/lexer.PRECEDENCE` — the lowest layer the
parser and the emitter both reach (`tes4/*` is stdlib-only, so `constants.py`
was not available).

**That unified table was itself wrong (2026-12-19): TES4 and Papyrus do not
share a precedence.** The engine's own operator table (8-byte entries:
priority, text), read from Oblivion.exe at file offset 0x708d2c and identical
in FalloutNV.exe and the FNV GECK: `(` `)` 0, `&&` 1, `||` 2, `<= < >= > ==
!=` 3, `- +` 4, `* / %` 5. Its infix-to-postfix pass (fnv_decomp
`ExpressionConverter::ConvertToPostfix`, 0x00593500) pops while the stacked
priority is `>=` the incoming one, so equal tiers group left to right. So in
TES4 `||` binds TIGHTER than `&&`, and all six comparisons are one tier.
Papyrus (CK wiki, Operator Reference) binds `&&` tighter than `||`, comparisons
also one tier. The lexer now has two tables: `PRECEDENCE` (TES4, the parser
binds by it) and `PAPYRUS_PRECEDENCE` (the emitter parenthesises by it, with
comparisons non-associative on the right).

Measured (parse trees of every exported script, old table vs new): 32 scripts
change, all through `&&`/`||` without grouping parentheses (Nehrim 14, Oblivion
3, FalloutNV 14, Fallout 3 1); merging the comparison tiers changes none. Every
changed line reads as its author meant only under the TES4 grouping, e.g.
Oblivion MS04DoorScript `GetStage MS04 >= 40 && Gamehour >= 23 || Gamehour <
6`, FNV FriendOfTheNightQuestScript `GetCurrentTime >= 20.25 || GetCurrentTime
<= 5.75 && Player.HasPerk FriendOfTheNight`. Found by Nehrim MQ04ScriptFestung
`( state == 18 ) && ( KimMale < 200 ) || ( KimFemale < 200 )`: read the
Papyrus way, a female Kim within 200 re-ran StartConversation every pass and
her stage-60 greeting looped (n53). Test: tests/test_tes4_precedence.py.

---

## 19. `Activate` drops its arguments when the caller passes nodes — LATENT (2026-08-29)
<a id="19-activate-drops-its-arguments"></a>

The `activate` branch read its arguments as

```python
parts = self.arg_srcs(args_str) if args_str else []
```

`arg_srcs` reads the parsed argument NODES, but the guard tests the parallel
SOURCE-TEXT channel. A caller supplying nodes with an empty `args_str` would
have had every argument silently discarded — the activator and the run-flag
both lost, emitting a no-argument `Activate()`.

**Not reachable today**: measured 0 occurrences over 6,082 scripts, because the
only caller that supplies nodes also built the text. It was one caller away, and
removing the second channel (both are now derived from the nodes) makes it
unreachable by construction rather than by luck.

## 20. Feature flags scanned from raw source matched COMMENTS — FIXED (2026-08-29)
<a id="20-feature-flags-scanned-from"></a>

Six per-script flags were set by scanning the lowercased source as text:

```python
self._uses_timer = bool(re.search(r'\btimer\b', source_low))
self._uses_say   = bool(re.search(r'\bsay(?:to)?\b', source_low))
```

A text scan cannot tell a call from the same letters inside a comment or a
string literal. Measured over 6,082 exported scripts, tree-derived facts against
the text scans:

| Flag | Scripts the text scan got wrong |
|---|---|
| `uses_timer` | **122** |
| `uses_say` | 8 |
| `uses_getsecondspassed` | 7 |
| `elapsed_is_realtime` | 6 |
| `uses_say_timer` | 1 |

Every difference is the same direction — the scan says true, the tree says
false — and every sample is a COMMENT: `;Timer for pirate placement`,
`;Float Timer`, whole commented-out `;Begin GameMode` blocks.

`_uses_timer` picks the poll interval in `_get_update_interval`, so **122
scripts polled every 0.25s when they should poll every 0.5s** — twice the VM
load, forever, because of a word in a comment. `DLCOrreryConsoleScript`,
`DLC06FletcherScript` and `ND02BattleControlSCRIPT` are among them.

Replaced by `script_convert/facts.py`, which derives all six from the parse
tree. Semantic diff 475 -> 515: 40 scripts whose interval is now correct.

---

## 21. `Set X to <literal>` dropped when the block filter was unconvertible — FIXED
<a id="21-set-x-literal-dropped"></a>

168 Nehrim scripts (`EP0001Kuecken` et al.) lost `Set EPWert to 15`. `EPWert`
is the argument to the OBSE XP-award call in `OnDeath`, so every affected
creature awarded **0 XP**.

Cause: a `begin OnHitWith <weapon>` filter was judged unconvertible whenever
the body had already bound the weapon as a property under its own narrow type
(`Weapon`), and the whole body was then emitted commented out. A base record
compares to a `Form` event parameter perfectly well. `_block_filter_guard` now
accepts `existing in _BASE_OBJECT_PAPYRUS` against a `Form` parameter.

Same cause, same fix: `TES4_CGRopeBucketScript` — shooting the CharacterGen
rope bucket with an iron arrow advances MQ01 to stage 58, and the body was
disabled — plus 8 more Nehrim scripts (`MQ06Golem01Script`: `RemoveSpell`,
two `EffectShader.Stop`, a `Say`). Nehrim went from 8 unconvertible filters
to 0; Oblivion's remaining 8 are genuine (no parameter carries the filtered
object).

---

## 22. `If True` where one `&&` term had no equivalent — FIXED
<a id="22-if-true-where-one"></a>

4 Nehrim spell scripts (`SpellEinfrieren10Prozent`) collapsed
`Target.isActor == 0 || Target.IsDead() || Target.IsOnMount()` to `If True`,
so the freeze fired on **every** target. `_logical` now keeps the convertible
terms and comments only the dead one.

---

## 23. Sentence spacing stripped from message text — FIXED
<a id="23-sentence-spacing-stripped-from"></a>

76 Oblivion scripts ran two sentences together in a `MessageBox`: the Arena
poster read `...valor and skill.Anyone can gamble...`. The authored SCTX has
the space; it was lost on the way out.

---

## 24. `setDestroyed 0` and `setDestroyed 1` both destroyed — FIXED
<a id="24-setdestroyed-0-setdestroyed-1"></a>

`SEObeliskNewSCRIPT`'s deferred-destroy rewrite dropped the boolean, so
`_deferred_destroy` turned BOTH directions into
`DestroyAfterAnimation(...)` — the "safety net for destroyed status" flipped
nothing. Only `... , true` defers now.

---

## 25. Three converter regressions in the parse-tree rewrite — FIXED
<a id="25-three-converter-regressions-parse"></a>

Found by diffing generated output against master head, not by compiling.

**An empty `OnActivate` was dropped.** In TES4 the PRESENCE of the block
consumes the activation, so an empty body is meaningful. Dropping it lost both
the consume and the door-relock preamble (`ND04TitanSCRIPT`,
`ARLesserWelkyndStoneStaticScript`). `events()` now keeps a block that
`_consumes_activation` reports, body or not.

<a id="poll-pile-up"></a>**A GameMode poll never starts on top of its own running pass
(`assemble._pass_guard`; headless runs 31e / 31f before, 32a after, 2026-11-14; NOT yet confirmed
in game by the user).** MQ14 stage 100 (`stopquest MQ14`, `stopquest MQ13`,
`setstage MQ15 10`) never got past its first `Stop()`: the fragment sat in "Waiting on other stack
for call" while the Papyrus log dumped stacks -- 42,889 frames of `TES4_MQ13SoldierScript.OnUpdate`
(about 2,500 live stacks parked on one instruction, a read of the MQ13 quest script), 5,152 of
`TES4_MQ13Script.OnUpdate`, 13,500 of the three small gates' polls. Every converted poll opens with
a 5 s watchdog `RegisterForSingleUpdate` and closes with its real one (0.1 s here); a run that
blocks on another script's lock for longer than the watchdog gets a SECOND run started on top of
it, which blocks too, and the queue into the busy script only grows. At the headless pace 5 game
seconds are about 0.23 real seconds, which makes it certain; a long save or a heavy battle can do
it at normal pace. Moving the fragment's own `Stop()` last was tried on the theory of a shutdown
race and changed nothing (reverted).

The fix is the guard box-showing scripts already had
([one box at a time](#one-box-at-a-time)), now on every poll: `OnUpdate` re-arms the watchdog,
then returns when `TES4_PassAt` (the real time its last pass started) is set and under 60 s old;
the pass stamps it and clears it at every exit (each `Return` and the bottom). A pass that died
without clearing is taken for dead after the 60 s. Run 32a, the same battle on the guarded scripts:
MQ14 stage 100 ran through to MQ15 10 and the Papyrus log holds 0 stack dumps (530,240 before).

**Nothing follows a body that ends in a top-level `Return`** (`assemble._ends_in_return`).
The bottom clear (`TES4_PassAt = 0.0`) and re-arm are unreachable there, since `_before_returns`
already put both before the `Return`. Papyrus also parses `Return` and an assignment on the next line
as one statement (`Parser error: (block statement) invalid token: =`). The guard's bottom clear
broke 46 Morrowind_ob scripts this way: 3 scripts whose GameMode is a bare `RETURN`
(`fbmwRedoranQuestScript`, `fbmwHlaaluVoteCount`) or ends in one (`fbmwCalvusNPCScript`), plus every
fragment that names them. The re-arm alone had compiled, because it starts with `If`, a keyword.

<a id="oblivion-gate-capture"></a>**`TES4Polyfill.EnterOblivionGate` was never emitted.** The gate's identity is
known only on the authored line that discards it (`set MQ00.nearOblivionGate
to 0`), so the capture must precede the body. Re-added as
`assemble.gate_capture`; without it `CloseCurrentOblivionGate` had nowhere to
send the player back to.

That line is not the authored marker of a gate, only a habit of some gate scripts. The marker is
the DOOR's Oblivion Gate flag (FNAM bit 0): Oblivion.esm flags 24 door bases, 15 with a script that
has an OnActivate, and only 10 of those carry the line. `MQ13OblivionGate4Script` (the Great Gate
at Bruma) does not, so taking the Great Sigil Stone closed nothing and the player stayed in the
citadel at MQ14 45 (headless run 29x; NOT yet confirmed in game by the user). `gate_capture` now
also takes a script on a flagged door whose OnActivate calls `Activate` (`cross_ref.gate_scripts`,
`_gate_door_lets_in`); the three small Bruma gates only show a message and capture nothing.

**`ModPCSkill`/`AdvancePCSkill` emitted `(Self as Actor).ModActorValue(...)`**
— `None` on the Quest scripts that call it, so 12 scripts' skill gains did
nothing (`DAOghmaInfiniumScript` has 9). Both are player commands by
definition and now route to `Game.GetPlayer()`. `Game.AdvanceSkill` is NOT the
right target: per the CK wiki it adds skill-USAGE progress and "won't
necessarily change the Skill itself", where `ModPCSkill Blade 10` raises the
skill by 10.

**`TES4Polyfill.RestoreFallDamage` was never emitted** — `SuppressFallDamage`
writes a GLOBAL GMST, so leaving it set disables fall damage permanently. The
flag had no setter after the rewrite; now derived in `_load_facts` from the
tree, and the restore MERGES into the script's existing `OnEffectFinish`
rather than declaring a second one.



## The command table: what a row is, and what it is not
<a id="command-rows"></a>

`command_rows.py` holds one `Cmd` row per TES4 command whose whole conversion is
"resolve a receiver, convert a couple of arguments, register a property type,
emit one expression". Each row replaced a name-guarded branch in
`_emit_function`. Anything needing real logic stays a handler in `commands.py`;
`HANDLED_COMMANDS` names those so the parser still reads them AS commands, and
`KNOWN_COMMANDS` is the union.

**Every derived set is a PROJECTION of `COMMAND_ROWS`, so it is derived below
the table and never above it.** `_flagged()` builds `_ACTOR_ONLY_FUNCTIONS`,
`_BOOL_VALUED_FUNCTIONS` and the rest by scanning row flags. Deriving one before
the FNV rows merged in froze them out of `KNOWN_COMMANDS`, and `cross_ref.py`'s
pre-pass reads `_ACTOR_ONLY_FUNCTIONS` to type ref-vars BEFORE emission — so a
row missing from the table is a missing CAST at the call site, not just a
missing conversion. Removing the `kill` row cost three Oblivion scripts their
compile that way (`ObjectReference cannot be assigned to Actor`).

Three flags carry type information the emitters cannot recover from the
template: `actor_only` (promote the subject to `Actor`), `objref_shared` (do
NOT — the method is declared on `ObjectReference`, and `(Self as Actor)` on a
STAT or DOOR yields `None`), and `bool_valued` (the `X == 1` / `X == 0` idiom
collapses to `X` / `!X`).

### Papyrus VALUE types, and why a global is one
<a id="papyrus-value-types"></a>

`_PAPYRUS_VALUE_TYPES` names the types that hold a VALUE. Everything else is an
object type, which cannot be assigned an integer — TES4 wrote `set myRef to 0`
to clear a reference, and that has to become `None`. `GlobalVariable` is listed
even though it IS an object, because a TES4 write to a global is a write to its
VALUE (`GlobalVariable.SetValue(0)`), so its integer must survive.

### Command families matched by PREFIX
<a id="command-prefix-families"></a>

`COMMAND_PREFIXES` matches a family by prefix rather than whole name, longest
prefix first so a specific family can override a broader one. The Elys music
family additionally requires a longer name: `emcount` is a local VARIABLE in
some scripts rather than a command, and a bare `emc` prefix would swallow it.

## A neutralised command must be inert IN POSITION
<a id="neutralised-command-inert-in-position"></a>

A command with no Skyrim equivalent emits an inert value plus a `;NE:` note.
**Which inert value depends on where the command is written**, and getting it
wrong is not cosmetic:

- **Operand position** (inside a larger condition or arithmetic) takes a BARE
  literal. A trailing `;` comment swallows the rest of the expression —
  `If True  ;(False ;NE: ...)` silently drops the other terms. `isKeyPressed`,
  `getControl`, `getObjectType`, `GetGameRestarted` and the OBSE form-type
  tests are all read this way.
- **Statement position** takes the note AS the whole line. `SkipAnim` and
  `SetNumericIniSetting` are written on their own line (Nehrim's portcullis
  calls `<ref>.SkipAnim`), so the comment IS the emission.
- **Never an undefined identifier.** An unrouted name fails the CHECKER, which
  emits no `.pex` for the owning script and takes every dependent down with it
  ([why](#compile-failure-takes-dependents-down)). This is what kept
  `mwMorroDefaultQuestScript` from running, and with it the `PlayerInMorrowind`
  global gating Fargoth's greeting.

**Polarity is a decision, not a default.** `FileExists` answers PRESENT: every
caller uses it as an installation check against Oblivion-side artifacts that do
not exist after conversion BY DESIGN, so answering 0 fired every "missing file"
branch and greeted the player with a bogus installation-error box on load.
`GetModIndex` lands on the not-an-error side of the `> 1` mis-order test for the
same reason.

`AddActorValues` (an OBSE plugin) is the clean case: every caller already guards
the block with `IsPluginInstalled "AddActorValues" == 0 / return`, so the body
is dead by construction and only needed to stop failing the checker.

Some neutralised names are reachable through SKSE
(`docs/audits/skse_conversion.md`); nothing here targets SKSE today, so this is
the current behaviour rather than a judgement that SKSE is off the table.

## Zero-argument reads need a `FUNCTION_MAP` entry to be seen at all
<a id="zero-arg-reads-need-function-map"></a>

A command taking no arguments is always written bare, and the dotted member path
(`NextActor.IsCreature`) resolves a name as a FUNCTION only when it is a
`FUNCTION_MAP` key. Without an entry the read falls through to raw member access
on a type with no such property — `field or property not found`, fatal to the
whole file. This is why both spellings of a command are listed even when they
convert identically: `IsCreature`/`GetIsCreature`, `GetIsGhost`/`GetUnconscious`
(only the SETTERS had been mapped), `GetTalkedToPC`/`GetTalkedToPCP`,
`GetPlayerHasLastRiddenHorse`/`IsPlayersLastRiddenHorse` (one engine function,
`0x1153`, under two authored spellings).

See also [routing zero-argument commands](#zero-argument-commands-must-be).

## Receiver and argument are not interchangeable
<a id="receiver-and-argument-not-interchangeable"></a>

Several TES4 commands name their subject on the opposite side from the Papyrus
call, so a positional mapping asks the mirror-image question and compiles
cleanly while being wrong.

- **`GetDetected` is the OBSERVER's question; `IsDetectedBy` is the TARGET's**,
  so receiver and argument SWAP. `CharGenQuest`'s `GlenroyRef.getdetected
  player` ("has Glenroy spotted the player", which advances the Ambush-B stage)
  became "has the player spotted Glenroy" — true the moment the player looks
  down the corridor.
- **`GetDetectionLevel`** has the same shape (UESP opcode `0x10B4`) and the same
  swap, plus a RESCALE: TES4 levels run 0..3 but `IsDetectedBy` is a Bool, and
  all 56 call sites read `>= 2`, `>= 3` or `== 3`. Scaling to TES4's top level
  yields 0 or 3, satisfying every threshold exactly when detected; a bare
  `Bool >= 2` is rejected by the CK compiler
  ([why](#bool-cannot-carry-multivalued-threshold)).
- **`IsActorDetected` takes NO argument** (UESP opcode `0x10B5`) — "am I
  detected by ANYONE", which Skyrim has no primitive for. Mapped to
  `IsDetectedBy` the bare form defaulted to the player and emitted
  `Game.GetPlayer().IsDetectedBy(Game.GetPlayer())`, always true.
- **`UncompleteQuest <Quest>`** names the quest as an ARGUMENT; Papyrus spells
  `Reset()` as a method ON the quest, so the argument becomes the receiver.
  Mapped straight it emitted `Reset(fbmwEBBone)` — "function takes 0 parameters
  not 1".
- **`ref.Update3D`** is written as a receiver method, so the polyfill must
  CONSUME the receiver as its argument; `ActorRef.TES4Polyfill.Update3D()` is
  not Papyrus. With no receiver the subject is the player. Papyrus has no direct
  call (`QueueNiNodeUpdate` is SKSE), but the engine's own refresh idiom is a
  disable/enable cycle, which rebuilds exactly the same 3D.
- **`StopCombatAlarmOnActor`** stops all combat and alarms AGAINST this actor —
  the opposite direction from `StopCombat`, which ends the actor's OWN
  aggression. Skyrim has the exact native, `Actor.StopCombatAlarm()`.
  `player.SCAOnActor` is the idiom for calming a mob attacking the player
  (`Dark19Whispers` holds the player still through the Night Mother's speech);
  with `StopCombat` everyone stayed hostile.
- **`IsOwner`** asks whether the ACTOR owns this reference and is written bare
  to mean the player. `IsInFaction` was a different question, and the bare form
  emitted the argument-less `IsInFaction()` — a hard compile error.
  `GetActorOwner()` answers it.

## An argument that looks ignorable usually is not
<a id="argument-that-looks-ignorable"></a>

- **`SetDoorDefaultOpen <flag>`** takes a BOOLEAN, not a flag to drop: per
  UESP (opcode `0x10D8`) "a value of 1 will make the door open by default", so 0
  CLOSES it. Hardcoding `SetOpen(true)` inverted the `0` form — MQ16's endgame
  `ICPalaceElderCouncilMainDoor.SetDoorDefaultOpen 0`, whose own authored
  comment reads "close Elder Council door", flung it open instead.
- **`ToggleFirstPerson <0|1>`** is one command with an argument in Oblivion and
  two argument-free globals in Skyrim, so the argument picks which. The bare
  form is a true toggle, which Papyrus cannot express (it cannot READ the
  camera mode — `GetCameraState` is SKSE), so it takes the third-person branch,
  the mode every caller is refreshing in. Skyrim's own model-swap script for
  the same job, `DLC1PlayerVampireChangeScript`, calls `ForceThirdPerson()`
  unconditionally rather than testing.
- **`SetCanFastTravelFromWorld <worldspace> <flag>`** toggles per worldspace;
  Skyrim's `Game.EnableFastTravel(bool)` is GLOBAL, so the worldspace operand is
  dropped and the widened scope noted. The arity difference is why this needs a
  handler — a straight map passed the worldspace where the bool goes.
- **`SetCurrentHealth <value>`** (OBSE) takes only the value; the actor value is
  implicit in the name. Mapped onto `SetActorValue` it swallowed the number as
  the AV NAME and set nothing.
- **The OBSE `...NS` / `...Silent` / `...2` spellings** differ from the vanilla
  command only in suppressing the pickup sound and the "item added" message, or
  in widening argument types. Papyrus carries `abSilent` on the SAME natives, so
  these are the same command, not a missing feature.
- **`PlaySound`** is written QUOTED as often as bare, and the property must be
  registered under the name actually EMITTED. Registering the raw argument kept
  the quotes and `_safe_property_name` turned each into an underscore, declaring
  a second, never-bindable `Sound Property _X_` beside the real one — 75 dead
  properties across 23 files.
- **`Autosave`** takes a save-slot NAME, which Papyrus does not accept, so it
  is dropped and the engine picks the slot.
- <a id="console-saves-are-dropped"></a>**`con_Save` / `con_SaveGame` /
  `SaveGame` are dropped entirely (2026-09-25).** Across
  every export there are 8 calls, in 2 scripts. Seven of those calls are in Nehrim's
  `AutoSaveQuestScript`, a save manager: at startup it turns off Oblivion's own
  save on wait/travel/rest and the `Autosave` command. It then saves every
  2 minutes and on every cell change, rotating through seven named slots. The
  eighth is Morroblivion's `fbmwBMWerewolfPC`, which saves once per night the
  player turns into a werewolf. `Game.RequestSave()` writes a NEW save file
  every call, so the conversion piled up a new save file every few minutes.
  Skyrim's own autosaves (load doors, rest/wait/travel, the player's
  settings) do the job these scripts did for Oblivion. The story checkpoints
  all use `Autosave` (45 calls), which stays `Game.RequestAutoSave()`.

### FO3/FNV commands that reach the compiler unrouted
<a id="fnv-unrouted-commands"></a>

FO3/FNV name commands Oblivion never had, and an unrouted name reaches the
compiler as an undefined identifier — which fails the CHECKER, so no `.pex` is
written for the owning script
([why that cascades](#compile-failure-takes-dependents-down)). They live in
`constants_falloutnv.py`, which merges into `COMMAND_ROWS` before every derived
set is projected from it.

Routed to a real native, verified against the vanilla headers:

| FO3/FNV | Papyrus | Note |
|---|---|---|
| `ShowMessage <MESG> [args]` | `Message.Show(afArg1..afArg9)` | takes exactly the substitution values FNV passes (807 sites, max 2) |
| `AddToFaction <fac> <rank>` | `Actor.SetFactionRank(Faction, int)` | "Adds the actor to the faction if necessary", so one native covers both |
| `RemoveFromFaction <fac>` | `Actor.RemoveFromFaction(Faction)` | |
| `GetFactionRelation <actor>` | `Actor.GetFactionReaction(Actor)` | returns 0=Neutral 1=Enemy 2=Ally 3=Friend, the enum FNV's own source comments document |
| `GetHealthPercentage` | `Actor.GetActorValuePercentage("Health")` | 0.0-1.0, matching the authored `< 0.5` tests |
| `GetDestructionStage` | `ObjectReference.GetCurrentDestructionStage()` | the honest native; returns 0 because this conversion writes no DEST |
| `GetMapMarkerVisible` | `ObjectReference.IsMapMarkerVisible()` | `bare_bool cmp_bool`, so `== 0` collapses to `!(...)` rather than comparing Bool to Int |
| `CIOS <spell>` / `CastImmediateOnSelf` | `Spell.Cast(self, self)` | the shared `cast` handler under FNV's names (`FALLOUT_COMMAND_ALIASES`; 49 SCPT + 28 INFO sites) |

Neutralised — no equivalent exists: `GetFurnitureMarkerID`, `GetHitLocation`,
`IsHardcore`, `GetWeaponHealthPerc`, `GetActorFactionPlayerEnemy`,
`GetAnimAction`, `GetIgnoreCrime`, `IsGoreDisabled`, `GetXPForNextLevel`.
`IsWin32` answers **1**: it guards a platform branch, and the Windows build is
the one that exists.

**A row whose emit reads arguments must match how the command is WRITTEN.**
`getfactionrelation` was first written `{p0}.GetReaction({p1})`, reading
arguments 0 and 1 — but all 3 authored sites name the actor as the RECEIVER
(`VFSGloriaRef.GetFactionRelation player`), so `{p0}` took `player` and `{p1}`
found nothing, emitting `player.GetReaction(var_)` plus a bogus
`Faction Property player`.

### An unmapped AV command silently became a READ
<a id="unmapped-av-command-became-a-read"></a>

`commands.py`'s AV handler is registered for every `av`-flagged command and
picked its Papyrus name with `_AV_PAPYRUS.get(call.name, 'GetActorValue')`.
That default is a trap: a command absent from the table converted into a
**read** whatever it meant. FO3/FNV's `RestoreAV`/`DamageAV` (18 + 37 + 49 + 6
authored sites, and **zero** in Oblivion, Nehrim or Morroblivion) fell through
it, so `Player.RestoreAV perceptioncondition 100` — a heal — emitted
`GetActorValue("perceptioncondition", 100)`, which is both the wrong operation
and a two-argument call to a one-argument native.

The fallback is now the ROW's own `emit`, with `_AV_PAPYRUS` kept as the
override for the two commands whose row cannot say it (`advancepcskill` has no
emit; `modpcskill` deliberately differs — `Game.AdvanceSkill` adds skill USAGE,
not the skill itself). Every other entry already agreed with its row, so no
TES4 call site moves. `Actor.psc` declares both natives with exactly the TES4
argument shape: `RestoreActorValue(string, float)`, `DamageActorValue(string,
float)`.

### <a id="fallout-actor-value-names"></a>FO3/FNV actor-value names

**Code:** `constants_falloutnv.py` `FALLOUT_ATTRIBUTES`, `FALLOUT_ACTOR_VALUE_MAP`,
`FALLOUT_UNMAPPED_ACTOR_VALUES`; merged in `constants.py` (`PRIMARY_STATS`,
`AV_ARGUMENT_NAMES`, `SPLIT_SKILLS`); applied in `commands.py` `actor_value`.

Scripts name actor values by string, and the AV argument went through
Oblivion's `ACTOR_VALUE_MAP` only, so a Fallout name missing from it reached
Skyrim unchanged: an unknown name reads 0 and its write is rejected
([above](#skyrim-has-no-attributes)). The script side now follows the
condition side's table ([conditions](tes5_import_conditions.md#fallout-actor-values)),
so a value reads the same in a script and in a dialogue condition:

| Fallout name | Now |
|---|---|
| Barter, Speech | `Speechcraft` |
| Lockpick, Repair, Medicine | `Lockpicking`, `Smithing`, `Restoration` |
| Science, Explosives, Guns, Small Guns, Big Guns, Energy Weapons | the [custom skill](tes_runtime_custom_skills.md): `TES4_Attributes.ReadCustomSkill` / `WriteCustomSkill` / `ModifyCustomSkill` on the stat faction rank, the player's included (`stat_access.custom_skill_call`) |
| Melee Weapons | `OneHanded`; a current read takes the higher of One- and Two-Handed, as Blade and Blunt do |
| Unarmed | `OneHanded` |
| Strength, Perception, Endurance, Charisma, Intelligence, Agility, Luck | the [shared attribute](../plans/character_sheet.md#special) on Fallout's scale (`stat_access.special_call`): a read is `Math.Floor(attribute / 10.0)`, a write or mod × 10. Charisma is Personality; Perception is cut and reads Agility. In another game's script the names keep the old stub |
| Karma | the player's `TES4Karma` global, any other actor's `TES4KarmaRank` rank ([karma](tes_runtime_karma.md#scripts)) |
| RadiationRads, RadResist (the player's, or with no reference) | the `TES4Rads` / `TES4RadResist` global ([radiation](tes_runtime_radiation.md#scripts-and-conditions)) |
| XP, Action Points, Survival, another actor's rads, Energy/EMP resist, Turbo, Bloody Mess, Damage Threshold, the hardcore needs | inert read (`note`), write dropped |

An inert read folds a comparison to `false`, or drops out of its `&&`/`||`
chain ([comparing an inert operand](#comparing-an-inert-operand)), so no karma
or skill check is decided by a 0 nobody authored.

The renames apply to the actor-value argument only, never to a bare name
(`resolve_name` still uses `ACTOR_VALUE_MAP`): `lockpick` is also Fallout's
bobby-pin item, and `GetItemCount lockpick` must keep it. Names Skyrim already
has pass through: the limb conditions, `Variable01`-`10`, `DamageResist`.

Census of the names FalloutNV.esm's records pass to AV commands, among those
that used to reach Skyrim unchanged: Repair 49, Medicine 43, Science 29,
Explosives 26, Perception 23, Guns 9, RadiationRads 9, Melee Weapons 8,
Charisma 6, Energy Weapons 6, Lockpick 5, Speech 5, Karma 4, Unarmed 4,
Barter 3.

### <a id="fallout-player-control-flags"></a>FO3/FNV player-control flags

**Code:** `commands.py` `player_controls`, `_fallout_control_args`.

Oblivion's `DisablePlayerControls`/`EnablePlayerControls` take no arguments;
FO3/FNV's take seven flags: movement, Pip-Boy, fighting, POV, looking,
rollover text, sneaking. `DisablePlayerControls` turns off only the flagged
controls and leaves the rest alone; its defaults are `1 1 1 0 0 0 0`.
`EnablePlayerControls` defaults to all seven (FNV decomp
`Cmd_DisablePlayerControls_Execute` 0x005cae30,
`Cmd_EnablePlayerControls_Execute` 0x005cad20).

The handler used to drop the arguments, so every call became Skyrim's bare
`Game.DisablePlayerControls()` (movement, fighting, menus and activation).
Fallout 3's G.O.A.T. section runs `DisablePlayerControls 0 0 1` ("no more
fighting") at CG03 stages 9 and 12; converted bare it froze the player in
place before they could walk to a desk and sit, and only stage 15 (after the
test) enables controls again: a softlock. Each FO3 flag now feeds
its Skyrim parameter: movement → `abMovement`, Pip-Boy → `abMenu`, fighting →
`abFighting`, POV → `abCamSwitch`, looking → `abLooking`, rollover text →
`abActivate`, sneaking → `abSneaking`.

### <a id="negative-comparand"></a>A negative comparand is still a number

**Code:** `emit/expr.py` `_numeric_cmp`, `_is_number`.

`-250` parses as unary minus over the literal `250`, so `_numeric_cmp` did not
treat it as a number and the comparison took the plain path. An inert read
compared against it stayed a decided `0 >= -250`, where against `250` it folds
to `false` (measured: `GetPCMiscStat 99 >= -250`). A negated literal now takes
the same path as any other number; this applies to every source game.

### A digit-leading member name swallowed its dot
<a id="digit-leading-member-names"></a>

FO3/FNV declare variables whose names start with a digit — `int 1stFloorDetect`
in `RepconHQFreeform` — which the declaration path already renames through
`_safe_property_name` (`d1stFloorDetect`). A REMOTE access did not survive the
LEXER: `.` starts a number when a digit follows, so `RepconHQFreeform.1stFloor
Detect` lexed as one IDENT `.1stFloorDetect` with the dot inside the name. The
parser never saw a member access, so the whole `set <quest>.<var> to <n>`
statement passed through as raw TES4 text and the compiler rejected it —
"(block statement) invalid token: ." on 38 FNV sites.

The dot is emitted as its own OP when a digit-leading identifier follows it.
TES4 is unaffected: a digit-leading name there is always an EditorID in
argument position (`1TrapFireMineWorldRef`), never a member, and those still
lex as one token because no `.` precedes them.

### `Kill` takes only the killer
<a id="kill-takes-only-the-killer"></a>

`Actor.psc` declares `Function Kill(Actor akKiller = None) native` — one
optional argument. TES4 matches it (measured: Oblivion 115 bare calls and 6 with
a killer, Nehrim 97/9, Morroblivion 6 bare — never more), but FO3/FNV's `Kill
killer dismember caused-by-explosion` adds two flags Papyrus has no target for:
48 FNV sites pass 2 or 3 arguments and failed the checker with "function takes 1
parameters not 2".

The row therefore renders `{ref}.Kill({a0})` rather than mapping the argument
list through, which is identical to the old output for every TES4 call and drops
only the flags that cannot be expressed. It keeps `actor_only`: that flag is
what `cross_ref.py` reads to type a ref-var before emission, and removing it
cost three Oblivion scripts their compile (`ObjectReference cannot be assigned
to Actor`).

### `Self` compared against a SCRIPT-typed reference
<a id="self-compared-to-a-script-typed-ref"></a>

A property naming a placed reference whose base carries a script is typed as
that SCRIPT (`_add_scro_ref` prefers it so cross-script variable reads work).
`Self` is likewise the script's own class, so an identity test between two such
references compares two unrelated classes:

```
If Self == vHVLevel02MainDoorREF || Self == vHVLevel01DownstairsDoorREF
you can't compare type `TES4_NVEcvDoorBG01SCRIPT` with type `TES4_HVLevel1To2DoorScript`
```

`_self_cast` already handled `Self == <Actor>` and `Self == <script>.member`;
the bare script-typed property fell through. It casts the OTHER side to
`ObjectReference` — the type both really are — rather than casting `Self` to
Actor, because a door is not an actor and the comparison only asks whether the
two references are the same object.

🛑 **Guard the arm on `_self_reference(extends) == 'Self'`.** In an
ActiveMagicEffect, TopicInfo or PlayerAlias script, TES4's `Self` is NOT the
script's own object — it redirects to `GetTargetActor()`, `akSpeakerRef` or
`GetReference()`. Without the guard, `MS40PotionEffect`'s
`if (GetSelf == RonaHassildorRef)` emitted
`(Self as ObjectReference) == (RonaHassildorRef as ObjectReference)`, comparing
the MAGIC EFFECT against an NPC instead of the effect's target — a test that can
never be true. Caught by the semantic diff as `calls[gettargetactor/0]: 3 -> 2`.

### `SetFactionRank <faction> -1` is REMOVAL, not a rank
<a id="setfactionrank--1-is-removal"></a>

**Code:** `script_convert/commands.py:set_faction_rank`,
`script_convert/static_scripts/TES4Polyfill.psc:SetFactionRank`

TES4 spells "leave this faction" as `SetFactionRank <faction> -1`. Papyrus's
`Actor.SetFactionRank` does the opposite: the CK wiki says it "adds the actor to
the faction if necessary", and a negative rank is one it RETAINS — vanilla parks
Lydia in `PotentialMarriageFaction` at rank -1 while every other member sits at
0. So the 1:1 mapping JOINED the faction the script meant to leave. Removal in
Skyrim is `RemoveFromFaction`.

Census of every `SetFactionRank`/`ModFactionRank` call in the exported corpus
(`SCPT`/`QUST`/`INFO`/`PACK` script text, all plugins):

| Rank argument | Calls |
|---|---:|
| `0` | 374 |
| **`-1`** | **271** |
| `1`-`10` | 387 |
| `NehrimSymbolVar` (non-literal) | 1 |

So 271 of 1033 calls (26%) were inverted. The user-visible symptom was
vampirism: the CURE scripts are what enrolled the player, since
`MS40PotionEffect` ends with `player.setfactionrank playervampirefaction -1`
and Morroblivion's `fbmwVAVampCureQuest` cure stage does the same for
`0clanSaundae`/`0clanSberne`/`0clanSquarra`. Faction membership is global
state every NPC's conditions read, which is why *every* NPC — including Tamriel
Rebuilt's Morrowind NPCs, reading vampire-clan membership — treated a
non-vampire player as a vampire at once. The rest of the 271 are ordinary
faction departures (`BleakersWayFaction`, `MQ15PrisonerFaction`,
`claudemaricthugfaction` — the UESP mod-fix for *Nothing You Can Possess* uses
the `-1` idiom explicitly to stop S'razirr fighting the player).

A LITERAL negative emits `RemoveFromFaction` directly; the one variable rank
routes through the polyfill, which branches on the sign at runtime.
`ModFactionRank` is NOT affected — it is relative, and Papyrus's
`ModFactionRank` has the same meaning.

### `GetFactionRelation` has TWO receiver kinds
<a id="getfactionrelation-has-two-receivers"></a>

**Code:** `script_convert/commands_falloutnv.py`

FNV writes `<x>.GetFactionRelation <actor>` against two different receivers.
Censused over all 9 authored sites (FNV-only; Oblivion, Nehrim and Morroblivion
have none):

| Receiver | Sites | Papyrus |
|---|---:|---|
| ACHR (a placed actor) | 8 | `Actor.GetFactionReaction(Actor)` — exact |
| FACT (a faction) | 1 | none |

`Faction.psc` offers only `int Function GetReaction(Faction akOther)`, which
takes a FACTION, so the faction-toward-actor question has no reader. The
handler declines for an actor receiver — letting the row emit the real native —
and neutralises only the faction one.

⚠️ The row alone got this wrong in both directions earlier: first reading the
ARGUMENT as the receiver (emitting `player.GetReaction(var_)` plus a bogus
`Faction Property player`), then typing the FACT receiver as an Actor.

### A TRUNCATED script name breaks cross-script member types
<a id="truncated-script-names"></a>

Papyrus caps a ScriptName at 38 characters, so `papyrus_script_name` truncates a
long EditorID and appends a 4-hex hash — `VHDLegionPowerPlant01BattleControllerScript`
becomes `TES4_VHDLegionPowerPlant01BattleC_AD35`.

`remote_type_of` stripped the `TES4_` prefix and looked the stem up in
`script_all_vars`, which is keyed by the AUTHORED EditorID. For a truncated name
that lookup always misses, so the member's type came back `''` and
`_typed_assign` skipped the coercion it exists to apply:

```
Replacement = VHDLegionPP01BCREF.CurrentBackup
value with type `ObjectReference` cannot be assigned to a variable with type `Actor`
```

The transform is the single source of truth, so re-applying it to each known
script EditorID identifies the original. The mapping is built once and cached —
it is a hot path.

🛑 **Build it from ORIGINAL-CASE EditorIDs.** The suffix is an MD5 of the whole
prefixed name, so it is case-sensitive:

| Input | `papyrus_script_name` |
|---|---|
| `VHDLegionPowerPlant01BattleControllerScript` | `TES4_VHDLegionPowerPlant01BattleC_AD35` |
| `vhdlegionpowerplant01battlecontrollerscript` | `TES4_vhdlegionpowerplant01battlec_B88E` |

`script_all_vars` is keyed lowercase, so a map built from ITS keys computes the
wrong hash and never matches. `script_formid_to_edid` carries the authored
spelling and is the right source.

### <a id="plugin-without-scripts"></a>A plugin with no scripts of its own still needs its masters' script indexes

**Code:** `CrossRefGraph.build_script_indexes`, called by `context_setup.build_xref` and the importer's graph.

Both callers built the script indexes only when the plugin's own export held `SCPT.txt`. A plugin that restates a
master's quest and leaves the script to the master then had no variable declarations to check against, so
`set MGExpulsion01.UOPEatMyDust to 0` (a variable only the Unofficial Patch's script has) was written as code and
failed to compile (issue #105, Open Imperial City). The scan already read every master; only the gate stopped it.

### A cross-script READ was never checked for danglingness
<a id="dangling-cross-script-read"></a>

`_dangling_cross_script_target` already comments out a WRITE to `Owner.Var` when
the owner resolves to a script whose variable table is known and lacks the name.
The matching READ in `emit_member` had no such check — its last branch ("not a
command anywhere, so a cross-script variable read") emitted the property access
unconditionally, and the compiler rejected the script:

```
field or property `behemoth` not found      If (Game.GetPlayer().behemoth == 1)
field or property `HasBeenEaten` not found  If ... && FortCaesarRef.HasBeenEaten
```

Censused over `export/FalloutNV.esm/SCPT.txt`, `behemoth` and `HasBeenEaten` are
declared by **no script at all** — dangling in Bethesda's own data. `Follower1`
and `CurrentBackup` ARE declared, but by a different script than the ref
resolves to (`GomorrahCasinoEnterTriggerREF` carries
`GomorrahCasinoEnterTriggerScript`, which has no `Follower1`), which is the same
defect seen from the other side.

The read now takes the note the write already took. The DETECTOR is unchanged:
it still fires only when the owner resolves to a script whose variable list is
known and lacks the name.

🛑 **Do not widen it to "the record resolved but carries no SCRI".** That looks
like it should catch `player.behemoth`, and it does — but a placed reference
carries its script on the BASE OBJECT, not the REFR, so `record_scri` misses it
and the rule condemns perfectly good cross-script access. Measured: the
widening changed **480 Oblivion scripts**, dropping writes such as
`DAClavicusDogStatueREF.dogtalk1` and `HorsePCWhiteAnvilREF.respawnhorse`, and
it hit the play-tested `TES4_CharGenQuest`. Reverted; the four FNV names are
left to their own row entries instead.

### Five zero-argument commands were listed but never ROUTED
<a id="listed-but-unrouted-commands"></a>

`ZERO_ARG_REF_FUNCTIONS` named `getalarmed`, `getdisease`, `getwantblocking`,
`ismoving` and `isturning`, but none had a row in `COMMAND_ROWS` — so nothing
ever emitted them and `Ref.GetAlarmed` fell through `emit_member` to a property
read that does not exist.

The CK wiki's own "Papyrus Version" section names `IsAlarmed - Actor` as
GetAlarmed's equivalent, so that one converts properly; the other four have no
Papyrus section at all and become inert reads. With rows in place the literal
set collapses to `isactor`, the rest arriving through `_flagged('zero_arg')`.

Authored use: `getalarmed` 1 (FNV), `getfriendhit` 2 (Nehrim) + 2 (FNV),
`getcontainerinventorycount` 3 (FNV); the other four are unused in all four
plugins. `GetContainerInventoryCount` maps to `ObjectReference.GetNumItems()`
(`Int Function GetNumItems() Native`), an exact equivalent.

## The stage-arrival latch
<a id="stage-arrival-latch"></a>

**Code:** `script_convert/stage_latch.py`

🛑 A `GetStage()==N && <timer> <= 0` guard waits on a timer that **stage N's own
fragment charges**, and nothing makes that charge land before the guard is first
tested. At or below zero is the timer's NORMAL resting state — it also goes
negative whenever a line is dropped — so the instant stage N arrives the guard
is ALREADY satisfied and the body runs before stage N's fragment has spoken.

Measured (`temp/chargen_rec_4.log`, 14:47:14–18): CharacterGen sat at
`convTimer = -0.076` for four seconds after Renault's line was dropped, so
`GetStage()==16 && convTimer<=0` fired the moment stage 16 was set. `SetStage(17)`
ran, the force-greet pulled the player into the menu, and the Emperor's stage-16
line was never spoken — INFO `00032B11` ("You ... I've seen you") is gated on
`GetStage CharacterGen == 16` and is the ONLY CharGenVoice entry for that stage,
so once the stage reads 17 nothing qualifies at all.

The fix is a latch: remember which stage the quest was on last pass, and require
one full poll pass at stage N before honouring the guard — that pass is what lets
stage N's fragment run and charge the timer. 25 guards of this shape exist in the
Oblivion build; the CharacterGen ones are simply the ones that show.

The latch is keyed CASE-INSENSITIVELY. One TES4 file spells the same quest both
ways (CharacterGen's poll uses `characterGen` on some lines and `CharacterGen` on
others); keying on the raw spelling emitted TWO latches, and a guard could then
compare against the one the poll tail never updates — so it would never open.
Papyrus is case-insensitive, so the duplicate declarations compiled and the fault
would only have shown in game.

<a id="a-slow-pass-keeps-its-time"></a>
### A slow poll pass keeps its time

**Code:** `script_convert/assemble.py` (`_elapsed_prologue`, `_menu_clock_hold`, `_stopped_quest_skip`,
`_clock_restart`, `RESUME_GAP`, `_dialogue_gate`), `TES4Polyfill.psc` (`WorldSeconds`).

A real-second poll measures each pass with `Utility.GetCurrentRealTime` (`TES4_SecondsPassed`).
It used to replace any delta over 2 s with the tick interval, to skip gaps TES4 never counted. But a
merely LATE pass lost its time too, so every counted timer ran long. Under test pacing that clock is
the engine's frame clock (frame timer +0x20, the same clock `TESTestGameMs` stamps lines with), which
runs ~4-25x wall time, so late passes are routine: the Emperor's 3.06 s stage-16 timer took 3, 6, 9 or
12 passes and the greeting came 5.7, 9.2, 18.2 or 24.8 game s after his line (traced, 11-27;
`expect quiet <= 6 since seen you` failed on the committed build too).

**Tried and REVERTED (11-27): counting a late pass in full.** It fixed the silence (3/3) but the main
quest then lost the Emperor's stage-16 line twice ("You ... I've seen you" never spoken): the stage
fragment's 1.75 s pre-charge (`convTimer` held while `SayLine` waits for the line to begin) now drained
on late passes, so stage 17's greeting cut the line before it started. The late passes themselves were
the real fault: a commit bisect traced them to the carried-item loop's VM load
([carried-gamemode-runs-in-event](#carried-gamemode-runs-in-event)), and with that fixed the 2 s clamp
passed 3/3 (a9379495 with the loop off). The clamp stayed, until 12-05.

**Shipped (12-05): a late pass counts its time, capped by the game clock.** The clamp broke Bruma.
Under load, MQ13Script's `gateTimer` crawled: each pass over 2 s late counted as one interval, and
`mq13_battle` stalled at 45 -> 46 in long sessions (`pace 5` for the case did not help: 0 of 3). Now
`_elapsed_prologue` keeps the real delta up to 1 s. A longer one goes through
`TES4Polyfill.WorldSeconds(real, gameDays, interval)`, which counts the game seconds that passed
(`TES4_LastGameTick`). So a pass held up by load keeps its time, and a gap the world did not live
through counts as the game clock says: a load screen or wait does not, and a game-time jump backward
counts one interval. Three things restart the clock (`TES4_LastTick = 0`), so the next pass counts
one interval:
- a stopped quest's skipped pass (`_stopped_quest_skip`);
- the quest's start (`_clock_restart` in `lifecycle`);
- every pass skipped while the Dialogue Menu is open, or while a forced greeting is spoken without one
  (`_menu_clock_hold`, `TES4Polyfill.DialogueStopsClock`). Without the second half the first pass after Arantheal's greeting
  at Zelara's grave (Nehrim MQ16) counted its 68 s at once: his 24.5 s and 10.3 s timers were over, and his next line and
  the second talk cut the one he had just begun (3 of 3 runs, 2026-12-26).

TES4 did not run GameMode under a menu, so time spent talking counts for nothing. A first version
restarted the clock on every dialogue-gate skip; that delayed chargen lines and was narrowed to the
menu. Results: `mq13_battle` 3/3 and 5/5 from its checkpoint, and 1/1 after MQ08..MQ12 in one
session. Chargen at 1x (`temp/flakes/line_gaps.py` over the runs' line logs): every timer-paced
Emperor line kept its gap within ~0.1 s. Lines that follow NPC movement vary from run to run on one
build: "Stay put, prisoner." (ends a Travel package) came 4.68 s and -1.83 s after the line before it
in two runs.

The 11-27 failure came back once with this clock, at `--fast` (new game, 12-05). The pre-charge is
now a hold that outlasts any SayLine call ([a-say-holds-its-timer](#a-say-holds-its-timer)).

<a id="a-pass-counts-once-per-timer"></a>
### A pass counts once for each timer

**Code:** `script_convert/timer_chain.py` (`count_once`), `script_convert/assemble.py:_poll_body`.

A timed scene is a chain of steps on one timer: `if state == 12` adds `GetSecondsPassed`, and past 4 it sets the timer to
0 and the state to 13; the next block, `if state == 13`, adds `GetSecondsPassed` again in the same frame. In TES4 that is
1/60 s. A converted pass adds the whole time since the last pass, and the second step got it too, although it went by before
the reset. One pass of 6 s (Calisto's script starting MQ19) paid for the 4 s step and nearly all of the 6.5 s step: stage 5
stood 1.25 s instead of 10.5 (traced 2026-12-27), and MQ19's own poll, every 5 s, never saw it (run b229). A pass held up by
a save does the same in ordinary play.

Each timer that a pass can set and then advance further down now has its own share of the pass
(`TES4_Elapsed_<timer>`): the whole elapsed time, and nothing once the timer has been set. Other timers keep the full time.
Source scripts of that shape: 272 of Nehrim's 448 timed ones, Oblivion 381 of 516, Knights 48 of 52, New Vegas 131 of 255,
Fallout 3 165 of 238. At a usual pass of 0.1 s each step lasts at most 0.1 s longer than before.

<a id="a-quest-script-keeps-its-delay"></a>
### A quest script runs at its own fQuestDelayTime

**Code:** `script_convert/poll_interval.py` (`rearm_interval`), `script_convert/assemble.py` (`poll`),
`script_convert/converter.py` (`_quest_delay_set`), `TES4Polyfill.psc` (`QuestDelay`).

Oblivion runs a quest script when a counter set to its `fQuestDelayTime` runs out (OBSE `Script.h`:
`questDelayTimeCounter`, "init'd to fQuestDelayTime, decremented by frametime each frame"). A delay of 0
means the default, every 5 s. The converter polled every TES4 quest script at 0.1-0.5 s, picked from the
body. `set Q.fQuestDelayTime to N` only started one early pass and never stored N.

Running a quest script ten times as often as Oblivion opens races that Oblivion's cadence closed. In SE05
the torture choice writes Herdir's `TargetRef` and `CastSpell`, and Herdir's own script casts on its next
pass. `SE05QuestScript` clears `TargetRef` when `HerdirTarget`, still holding the previous victim, is in
another cell. In Oblivion it ran every 5 s (SE05 sets no delay before stage 60), so Herdir cast first.
Converted, the quest polled every 0.5 s: in the 12-06 full run Anya said "Please, no!" and walked off
untortured. That is the "victim walks off" failure also seen at normal speed (11-30).

Now a TES4 quest poll with no authored delay re-arms at `TES4Polyfill.QuestDelay(fQuestDelayTime)`: 5 s
while it is 0, never under 0.1 s. A quest script that does not declare the variable re-arms every 5 s.
`set Q.fQuestDelayTime to N` stores N and starts Q's next pass at that delay. An authored delay (FO3/FNV
`DATA.Delay`) still wins. Oblivion.esm: 255 scripted quests, 90 of which set their delay somewhere.
CharacterGen sets 0.001 at stage 5, so chargen keeps its 0.1 s cadence.

<a id="a-say-holds-its-timer"></a>
### A Say's timer holds until SayLine returns

**Code:** `script_convert/converter.py` (`_emit_say_line`, `_held_say`, `SAY_TIMER_HOLD`),
`TES4Polyfill.psc` (`SAY_HOLD`, `SayLine`).

TES4 `set T to Say topic` returned the line's length at once. SayLine blocks until the engine begins
the line, so the converter first sets T to a hold and then to SayLine's result. While SayLine
blocks, the poll that counts T down must not see `T <= 0`. Charactergen stage 16 sets `convTimer`
and Says the Emperor's "You ... I've seen you ..."; the quest's poll sets stage 17 at
`stage == 16 && convTimer <= 0`. Once 17 is set the line's `GetStage == 16` condition fails, and
nothing is spoken.

The hold was 1.75 s (`SAY_START_WAIT` + 0.25), sized for the start timeout alone. But SayLine also
waits up to 600 s for its own speaker, and one late poll pass longer than 1.75 s drained the hold.
That pass lost the line on 11-27 and once on 12-05 (new game at `--fast`; heard 4 of 4 at 1x). Now the
hold is `SAY_TIMER_HOLD` = `SAY_HOLD` (600) + `SAY_START_WAIT`, longer than any SayLine call. SayLine's
return always replaces it, so the hold never shows once the call ends. The no-wait variants return at
once and are unchanged. Oblivion.esm: 399 hold sites in 94 scripts (236 SayLine, 141 SpeakAsLine, 22
no-wait).

Measured (12-05): a new game at `--fast` passed 22/22 to the end of the tutorial with the line heard.
At 1x, the 11-12 s silence that the clock change had put before Glenroy's "What's this prisoner
doing here?" went back to 0.88 s and 2.07 s (0.80 s before the clock change). The Emperor's
timer-paced lines kept their gaps.

<a id="a-stage-fragment-runs-before-its-poll"></a>
### A stage fragment runs before its quest's poll reads the stage

**Code:** `script_convert/assemble.py` (`quest_restart` / `_settling`, `_pass_waits`),
`script_convert/quest_fragments.py`, `script_convert/cross_ref.py` (`fragment_stages_of`).

TES4 `setstage` ran the stage's result script inside the call; Skyrim's `SetStage`
queues the fragment on its own stack. The stage-arrival latch above waits one poll
pass, which is not enough when the fragment starts with slow calls: MQ16 stage 65 runs
EnablePlayerControls, two crime-gold calls and an AddScriptPackage before its
`MQ16.timer = 15`, and MQ16Script's poll passed in between, read 65 with the old
timer and set 80 (run 60, finale replays: 1 of 2 and 1 of 3 lost Ocato's greeting).
Now a quest script whose quest has stage fragments (this plugin's own scripts only)
notes the stage in `TES4SetStage` (`TES4StagePending`) when that stage has a
fragment; the fragment's last line is `((Self as Quest) as <script>).TES4StageRan(N)`;
the script's poll skips its pass while a noted stage is under 1 real second old.
NOT yet confirmed in game.

**A skipped pass re-arms the poll's own interval** (`_pass_guard`'s `rearm`; the
same for a skip on another script's held writes). It used to return with only the
5 s insurance arm set, so the poll slept 5 s. Measured at real speed on
CharacterGen stage 16 (2026-11-20, `chargen_emperor_in_cell`, Papyrus trace): the
fragment says the Emperor's 3.06 s "You ... I've seen you ..." and sets
`convTimer` to its length; the pass at the stage skipped, the next came 5.0 s
later and counted 0.1 s (a gap over 2 s is clamped), then the timer ran its whole
3.06 s again, so "Let me see your face..." began 8.0 s after the line did (5 s of
silence). With the re-arm the next pass comes 0.03-0.06 s after the fragment ends,
and the greeting began 3.04-3.09 s after the line, 3 runs of 3. A skip because
the previous pass is still running keeps the plain return: that pass re-arms
when it ends ([poll pile-up](#poll-pile-up)).

**The fragment's end restarts the poll's count of real seconds** (`_settle_pair`,
when the poll counts `getSecondsPassed`). A pass charges the time since the
previous pass, so a timer the fragment set between two passes also lost the time
before it was set: the stage-16 trace showed a pass 0.07 s after the timer was set
charging 0.224 s. The greeting then cut the end of the Emperor's line. TES4 ran a
stage's result inside the frame, so the fragment's own time counts for no timer
(one set before the stage runs at most that much longer). Measured at true real
time (no `--fast`: `iFPSClamp=0`, vsync on), the greeting's start after "You ...
I've seen you ..." (3.07 s audio): before 2.72, 3.31, 2.83, 3.14, 3.30 s (cut 2 of
5); after 3.59-3.94 s (0 of 5). Under `--fast` the same case read 2.67-3.59 s
either way: see [timing under the governor](headless_testing.md#quiet).

<a id="the-first-pass-sees-the-starting-stage"></a>
### The first pass of a quest sees the stage that started it

**Code:** `script_convert/assemble.py:quest_restart`.

TES4 `setstage` on a stopped quest starts it and sets the stage in one step, so the quest script's first pass reads that
stage. Skyrim's `Start()` is latent: MQ19's took 23 frames (0.38 s at 60 fps, 0.77 s at 30 fps), and the pass `OnInit` arms
is due 0.5 s after the start. When it comes first it reads stage 0 and the poll sleeps its whole interval (5 s for a quest
without a delay of its own). Nehrim's `CalistoScn` sets MQ19 to 5, and to 10 on its two timers (4 and 6.5 s, which also
count the time `Start()` took: 3.8 to 9.1 s measured); `MQ19Script` burns the farm only at stage 5. Run b229 (2026-12-27)
missed it: Kim was never brought to the bridge and the quest was dead. A `TES4SetStage` that had to start its quest now
arms the poll again (0.5 s) once the stage is in. A quest with an authored delay (Fallout) keeps it for the first pass too.

### The dialogue poll gate
<a id="the-dialogue-poll-gate"></a>

**Code:** `script_convert/assemble.py:_dialogue_gate`

TES4 `GameMode` never ran while a dialogue menu was open. Measured in game
(CharacterGen 40-50) with no gate: the Emperor's poll fired during his stage-42
dialogue and its `Say()` INTERRUPTED his 17.8 s Goodbye reply, so the reply's
`setstage 43` was lost and the birthsign menu never opened; the quest poll's
stage-45 guard fired during the stage-44 dialogue and sent Baurus in to
force-greet over it.

**Only scripts that SPEAK carry the gate** (`conv.sc.uses_say`). Applying it to
every poll -- the first attempt, same day -- put `PlayerIsInDialogue` on ~210
quest polls at 0.1 s and the VM starved: End fragments ran 11-17 s late and
"Yessir" played twice. A poll that never speaks cannot cut a line, so it does
not need the gate.

**A speaking OBJECT script carries it as well** (Actor, Quest and ObjectReference). Object
scripts were left out at first, for no measured reason. Nehrim MQ07: a marker's script
(`MQ07DialogScript`) starts Arantheal's quarrel with Arkt on stage 115, which his last line to
the player sets. The poll ran the quarrel while that conversation was still open, and the engine
drops a `Say` on someone who is speaking, so he stayed silent. Polling object scripts that speak
and had no gate: Nehrim 39, Oblivion 8, FalloutNV 9, Fallout3 18.

**A poll that raises a MessageBox carries it too** (`conv.sc.shows_box`; Actor,
Quest and ObjectReference scripts). Run 46a: Blade1Script's practice reward,
"By observing these Blades at practice ... raised by 2 points", opened OVER
Jauffre's greeting. Its GameMode had counted 60 s within 400 of a practicing
Blade, and the box held the conversation, so his topic never answered. In
Oblivion that box could only come after the dialogue closed.

**A poll that calls StartConversation carries it too** (`sc.starts_talk`, 2026-12-28). New Vegas's VCG03SCRIPT calls
`SunnyREF.StartConversation Player` on every pass until objective 40 shows, which her last line sets. The poll ran on during
that talk and filled a greeting slot again, so she greeted the player a second time as the menu closed ("Hi there. Sticking
around Goodsprings"). Scripts it adds the gate to: Oblivion 78, Nehrim 13, FalloutNV 21, Fallout3 5.

The exception is a script whose bare `MenuMode` block shares the poll: that work
must run in menus. The change moved Oblivion.esm from 151 gated scripts to 249.
The new ones are altars, Doomstones, Daedric statues, Arena combatants,
runestones and gate scripts, almost all object and actor polls at 0.5 s.

### A line the script waits on is asked for until it begins
<a id="a-line-the-script-waits-on"></a>

**Code:** `script_convert/awaited_lines.py`, `commands.py:_awaits`

TES4's `Say` cut in on the line the same actor was still speaking. Skyrim drops
the new `Say`, and with it the line's result script. Nehrim MQ08: Acorias's
`MQ08Acorias01` lasts 4.83 s, his script says `MQ08Acorias01b` 4.6 s after it,
and that line's result sets MQ08 22, which the script waits for. The stage never
came, and the player stood with the controls off for good.

A plain `Say`/`SayTo` in a poll now goes through `TES4Polyfill.SayUntilBegun`
(as for SayToDone) when the same speaker says another line in that script and the topic's result script sets
a stage, if the speaking script tests that stage or the topic belongs to a single quest. Lines several quests share
(HELLO, a battle cry) are barks and count only with the test.
The single-quest half came with Nehrim MQ13 (2026-12-23): Dratis's `MQ13Dratis17` lasts 11.15 s, his script asks for
`MQ13Dratis18` after 10.4 s, and only that line sets MQ13 100, which other lines and packages test but his script does
not. Reach: Nehrim 9 topics in 6 scripts, Fallout3 6 topics (CG02DadScript, CG04Script, MQ01Script), FalloutNV 3 topics
in 7 scripts, Knights 1, Oblivion 0. MelvinScript's `MQ06TopicSay2` qualifies too, but it is said in a package callback,
which may not block, so it stays a plain `Say`. A dropped line that sets no stage is left alone.

### A worldspace property must use the CONVERTED EditorID
<a id="worldspace-property-rename"></a>

The importer renames Oblivion's `Tamriel` worldspace to `TES4Tamriel`
(`tes5_import/record_types/world.py`, `convert_WRLD`): its FormID 0x3C remaps to
0x0100003C, which would otherwise override Skyrim's own Tamriel.

Arktwend is a Morrowind-engine game, so the TES3 exporter gives it the same
synthesized `WrldMorrowind` as Morrowind itself; when Arktwend (or a master of
it) is in the plugin chain, the importer writes `WrldArktwend` instead so the two
never share an EditorID. Its persistent cell (`<worldspace>Persistent`) follows,
and its display name becomes "Arktwend" in place of the exporter's hardcoded
"Morrowind" (which also names its Location, `TES4ArktwendLocation`). Myar
Aranath (`MA_RoK_Eng v0001.esm`, another total conversion on the same grid) gets
`WrldMyarAranath` / "Myar Aranath" the same way. Morrowind, both modes, keeps
`WrldMorrowind`.

Every rename lives in ONE table, `core/worldspace_names.py`. An import run sets
the chain (`set_worldspace_plugins`) from the plugin and its export's masters;
`CrossRefGraph` carries its own copy (`worldspace_renames`) because script
conversion ships the graph to pool workers, where a module global would reset.
The shipped-LOD lookup in `terrain_lod.shipped_lod_worldspaces` still has its
own Tamriel-only copy.

A `GetInCell` family whose members include EXTERIOR cells compares them by
worldspace plus grid square, because a Papyrus `Cell` property cannot bind to an
exterior (see `split_cell_family`). That emits a `WorldSpace` property named
after the TES4 worldspace -- and for Tamriel the TES4 name is the one the output
does NOT use, so the property binds to nothing and reads `None`. Every
`TES4_ws == Tamriel` arm is then false forever, and the helper returns false for
any exterior position.

Measured on Oblivion.esm: `Tamriel` was the 4th most common unbound declared
property, in 51 scripts (`tools/validate/vmad_property_typecheck.py --unbound`).

MQ04 is the case that shows the cost. Its poll bails the Cloud Ruler scene out
to the waiting stage when the player is not in the temple family:

```
if (getstage MQ04 >=35 && getstage MQ04 <= 41)
  if player.getincell CloudRulerTemple == 0
    setstage MQ04 45
```

Fast travel lands the player OUTSIDE the gates, in exterior cell
`CloudRulerTempleExterior02` (grid 3,39) -- inside the prefix family, so vanilla
does not bail. With the worldspace property unbound the exterior arms cannot
match, the helper returns false, and stage 35 -> 45 fires on the arrival pass,
skipping the gate speech, the Blades hail and Martin's speech.

`converted_worldspace_edid()` in `script_convert/constants.py` is the single
spelling of the rename; `asset_convert/lod/terrain_lod.py` needs the same
mapping to find LOD worldspaces in the converted ESM.

### A bare ref command on a receiver parses as a MEMBER
<a id="a-bare-ref-command-parses-as-member"></a>

TES4 writes a zero-argument command without parentheses, so `rSelf.GetLinkedRef`
reaches the tree as a `Member` (owner `rSelf`, name `GetLinkedRef`) rather than
a `Call`. `is_ref_typed` answered the Call spelling from `_REF_RETURNING` but
sent the Member spelling to the remote-variable lookup, which of course has no
entry for a COMMAND name — so the null test never fired and
`rSelf.GetLinkedRef != 0` emitted literally:

```
you can't compare type `ObjectReference` with type `Int`
```

The Member arm now checks `_REF_RETURNING` first. Both spellings mean the same
read; only the punctuation differs.

The rest of that arm is unchanged, and both its lookups are still required:
`remote_type_of` resolves through the owner's declared `TES4_<script>` property
type, while a quest named bare (`SE09.rebuiltGatekeeperRef`) has no such
property and is reached by `_is_ref_typed_access` via EditorID → SCRI.

### Code after a `Return` fails the whole script
<a id="unreachable-after-return"></a>

TES4 accepted unreachable code and simply never ran it. Bethesda shipped some:

```
If Button == 0
    Return
    Set FailMessage to 0        ; never executed, in the ORIGINAL
    Set DisplayOnce to 0
```

Papyrus rejects the whole script for it — reported, confusingly, as
`(block statement) invalid token: =,` on the assignment. Since the statement
provably cannot run, replacing it with a `;NE:` marker changes no behaviour and
saves the script.

Measured: 17 statements across 5 scripts — FalloutNV 13 in 3
(`LegateCampMongrelCageScript`, `VERT4BloodborneStalkerScript`,
`VMS21aSupportScript`), Morroblivion 4 in 2. Oblivion and Nehrim have none.
The Morroblivion pair already compiled, and dropping dead code cannot change
what they do.

### The cross-ref declaration scan did not know `int`
<a id="cross-ref-scan-missed-int"></a>

`cross_ref.py` builds `script_all_vars` — the table `remote_type_of` consults
to type `Owner.member` — with its own regex over the SCTX text, and that regex
listed `short|long|float|ref`. `TYPE_MAP` and the PARSER'S `VAR_TYPES` both
accept `int`; only this one scan did not.

A member declared `int` therefore resolved to `''`, so `_typed_assign` saw no
target type and skipped the coercion it exists to apply:

```
VFSAtomicPimp.iChipTimeA = GameDaysPassed.GetValue()
value with type `Float` cannot be assigned to a variable with type `Int`
```

Measured declarations by keyword: FalloutNV **1,789 `int`** (of 7,837),
Oblivion 11, Nehrim 1, Morroblivion 0. `int` is legal TES4, so this is a shared
bug that FNV merely exposes at scale — the three TES4 plugins have 12 members
that were invisible to every cross-script type lookup.

### `GetIsReference` is an IDENTITY test, not an actor test
<a id="getisreference-not-an-actor-test"></a>

The row rendered `{ref} == {a0}` under the `AV` subject, and `AV` passes
`actor_func=True` into `_resolve_self_ref` — which promotes the receiver, and
the local it was assigned from, to `Actor`. So a TRIGGER script's
`set ThisTrigger to GetSelf` / `if ThisTrigger.GetIsReference <ref>` declared
`Actor Property ThisTrigger` and compared it against a property typed as the
script attached to the named record:

```
you can't compare type `Actor` with type `TES4_VHDOliverPlayerInRoomScript`
```

`GetIsReference` asks whether two references are the same object. It reads no
actor value and calls no actor-only native, so `OBJREF` is the right subject —
and a trigger, a door or a terminal is not an Actor, so the promotion was also
wrong on its own terms (the `as Actor` cast on a non-actor hazard this file
documents at #an-as-actor-cast-on-a-non-actor).

9 FNV scripts failed on this. The emitted comparison text is unchanged for
every TES4 call site — only the DECLARED type of the operands moves.

### A ref tested against `1` is still a null test
<a id="ref-compared-to-one"></a>

TES4 refs coerce to 0 when unset, so scripts test them against a literal. The
ordering forms (`ref > 0`, `ref >= 1`, `ref <= 0`) were already folded to
`!= None` / `== None`, and so was `ref == 0` — but `ref == 1` fell through to
the Bool-literal rule and emitted `ObjectReference == 1`, which the checker
rejects ("you can't compare type `ObjectReference` with type `Int`").

`== 1` means "is set", so it inverts: `ref == 1` → `ref != None`, and
`ref != 1` → `ref == None`.

Against any other number (`X8SchoolDoor02 != 3`, a `GetOpenState` the author left out) a reference is never
equal: `!=` is `True` and `==` is `False`.

Measured across all four plugins, this idiom appears only in FNV — 4 sites
(`LinkedRef == 1` twice, `Companion1REF != 1`, `Companion2REF != 1`). Oblivion,
Nehrim and Morroblivion have none once `ref`-declared names are separated from
similarly-spelled `short`/`Int` ones.

It applies to a DECLARED ref variable only (`_is_ref_variable`), never to a
ref-RETURNING command. Only a stored reference can be unset; a command without
a Papyrus native converts to an inert `0`, and rewriting that to `!= None`
would DECIDE a guard the inert-operand path exists to drop. The first attempt
skipped that distinction and broke `GetCrimeKnown ... == 1`, whose whole `||`
chain is supposed to collapse — caught by
`test_an_or_chain_that_loses_every_term_stays_shut`.

### A declaration can nest at ANY depth
<a id="declarations-nest-at-any-depth"></a>

TES4 variables are script-global wherever they are written, so the parser hoists
every `VarDecl` into one declaration list. The block hoist walked only
`block.body` — the block's IMMEDIATE statements — so a declaration inside an
`if` was never collected:

```
begin ScriptEffectStart
    if myself == player
        float randomTime                 ; <- invisible to the hoist
        set randomTime to 5.0 + 20.0/99.0 * GetRandomPercent
```

The assignment then emitted against a name Papyrus had never seen: "undefined
identifier `randomTime`". The hoist now uses `walk_stmts`, which already
recursed through `body`/`orelse`/`elifs` for other callers.

Measured: 12 FNV failures across 8 scripts (`randomTime`, `legToDisable`,
`mytarget`, `targetREF`, `rLink`). Zero TES4 scripts nest a declaration, so the
three Oblivion-family plugins are unaffected — but the fix is theirs too, since
nothing in TES4 forbids the shape.

A FRAGMENT's own body takes the same walk: Dead Money's `NVDLC01HologramStopPackage` declares `Short bRand`
inside an `if` of its OnChange script, and the script failed on `bRand`.

## A casino's winnings are a decided 0
<a id="casino-winnings"></a>

**Code:** `getcasinowinningslevel` in `script_convert/constants_falloutnv.py`

No converted casino has a game to win at, so `GetCasinoWinningsLevel` is truly 0. It had no row, and an unknown
term is dropped from an `&&` chain: `GetCasinoWinningsLevel SierraMadreCasinoData >= 4 && bBanned == 0` became
`bBanned == 0`. Four passes of Dead Money's `NVDLC01CasinoCompsScript` then gave a new player every comp, the
voucher for 1,000 chips included, and banned them from the tables. FalloutNV.esm has five such scripts. The row
emits a plain `0` with no note, so the comparison stays in the chain and is false.

## A gun is told by New Vegas's own number
<a id="weapon-anim-type"></a>

**Code:** `tes5_import/record_types/weapon_anim_falloutnv.py`, `script_convert/static_scripts/TES4_WeaponAnim.psc`

`GetWeaponAnimType` answers from a table over the held weapon's authored animation type (FalloutNV.exe 0x0118a838,
read by 0x005a09b0): 1 for bare hands and fist weapons, 2 and 3 for melee, 4 for pistols, 5 to 8 for rifles, carried
guns and launchers, 9 to 11 for what is thrown or placed. It was converted as `GetEquippedItemType(1)`, where every
gun is a crossbow (12), so a script that asks for `> 3 && < 9` never saw one: the bottles Sunny Smiles has the player
shoot (`VCG02TargetSCRIPT`) counted no hit. Each FO3/FNV weapon now carries the keyword `TES4WeaponAnim<number>`, and
`TES4_WeaponAnim.Get` reads it. New Vegas asks in 11 comparisons, Dead Money in 2 and Honest Hearts in 1; Fallout 3
never does. Oblivion's numbers are its own and keep the shared row.

## New Vegas script-extender functions
<a id="a-loaded-game"></a>
### A loaded game

**Code:** `script_convert/game_loads_falloutnv.py`, `tes5_import/dialogue/player_quests.py`

The script extender's `GetGameLoaded` and `GetGameRestarted` answer 1 the first time a script asks after a save is loaded or
the game is started. Both read as 0 until 2026-12-28, so everything Tale of Two Wastelands and Delay DLC set up "on every
load" never ran. Skyrim tells the player's alias of each load: `TES4_GameLoads` counts them in the global `TES4GamesLoaded`
(made only for a plugin whose scripts ask; a master's is shared), and each script compares the count with the one it last
saw. A start of the game cannot be told from a load, so both commands answer alike; every script seen sets up again
what a save does not hold. An effect's first ask answers 0: the extender answers once per script, so an effect that begins
in the middle of the game is told nothing. Oblivion's scripts are unchanged.

<a id="nvse-functions"></a>

**Code:** `script_convert/commands_nvse.py`, rows in `script_convert/constants_falloutnv.py`

Tale of Two Wastelands' own scripts call NVSE. An unknown name failed its whole script. What each becomes:

- `GetHitAttacker` is the attacker the running event hands over (`akAggressor`, `akCaster`), and None elsewhere.
- `GetKiller` is Skyrim's own `Actor.GetKiller`.
- `GetGameDaysPassed <year> <month> <day>` counts from that date. Skyrim keeps its own calendar, so the date is read
  against the day its game starts counting: 2277-08-17 for Fallout 3, 2281-10-13 for New Vegas (18 October with
  `GameDaysPassed` 5), both from their `GLOB` records. TTW's two dates are those days, give or take one.
- `GetCombatDisabled` and `ToggleCraftingMessages` are a decided 0, in the chain like
  [a casino's winnings](#casino-winnings).
- `GetHitWeapon` is the event's source, or the caster's weapon where a weapon's enchantment starts.
- `GetEquippedObject <slot>` is the weapon at slot 5, else `GetWornForm` of the slot the wearable's armor converts to
  (`FNV_BIPED_SLOT_MAP`). It read the weapon for every slot before.
- `ListGetCount`, `ListGetNthForm`, `ListGetFormIndex`, `ListAddForm`, `GetParentWorldspace`, `GetBaseObject`,
  `LogicalAnd`, `LogicalOr` and `IsFormValid` are natives of Skyrim or SKSE. TTW tells the Capital Wasteland from
  the Mojave by them.
- `GetNVSEVersion`, `GetPluginVersion`, `IsPluginInstalled` and `GetIsLAA` answer as if the newest extender, its
  plugins and the memory patch were there: TTW shows a "please install" box for each one it misses at a new game.
- `Call <variable>` reaches the one function the plugin's form lists hold (TTW: `TTWFNWorldspaceMapper`, first in
  all eleven of its worldspace lists), and is a note where they hold none or several.
- `GetProjectileRefImpactRef`, `GetProjectileRefSource`, `GetHitProjectile`, `GetAshPileSource` and `GetCreatureType`
  have no Papyrus equivalent: None (or -1) with a note.

<a id="loops-with-steps-and-breaks"></a>
### Loops with steps and breaks

**Code:** `script_convert/emit/loops.py`

`while (iIndex += 1) < iCount` steps the counter before every test. Papyrus has no assignment inside an expression:
the step went missing and `While (iIndex)` never ended (15 loops, all in Tale of Two Wastelands, the repair kit's
among them). The step now runs before the loop and at the end of each pass. `break` and `continue` have no Papyrus
form either: they set the loop's own counter, which guards the rest of the pass and the loop's test.

<a id="a-reference-whose-script-comes-later"></a>
### A reference whose script comes later

**Code:** `script_convert/script_owners.py`

New Vegas took the script off some of Fallout 3's actors (`CG04Andy`), and TTW's last plugin puts it back. Fallout
3's own scripts are converted before that plugin, so `set CG04AndyREF.startTalking to 2` had no script to write to
and the file failed. The base takes the one script that declares the variable and names the reference or its base.

<a id="the-type-of-a-ref-variable"></a>
### The type of a `ref` variable

TES4 has one `ref` type for placed references, base records and integer flags, so only its use decides:

- only ever given integers and never used as a reference: Int;
- given a call with a narrow return type: that type, since Papyrus converts in neither direction. `Form` is a
  fallback, and a more specific record type wins over it;
- called through an actor-only command: Actor, unless it is given items (an `EquipItem rWeap` argument);
- given integers and records both (`set r to 0` clears it): `Form`, the one handle that takes every record;
- given records only: their type when they agree (`stockFX` holds only `EFSH`, and `.Play` needs that), else Form.
  `= None` says nothing, and `Player` is an Actor, never its `NPC_` record;
- a variable that is called through stays a reference, and the value given to it is cast.

## Weather holds are RE-APPLICATION in TES4, a LOCK in Skyrim
<a id="weather-holds-reapplication-vs-lock"></a>

`ForceActive(bool abOverride=false)` is the instant switch,
`SetActive(bool abOverride, bool abAccelerate)` the gradual one — signatures
verified against vanilla `Weather.psc`. WTHR/CLMT/REGN weather is fully
converted, so scripted weather moments drive the real converted records.

**`abOverride` must be FALSE on both.** Oblivion holds scripted weather by
CONTINUOUS RE-APPLICATION: the gate scripts re-force the storm every `GameMode`
pass while the player is near, and stop running when the ref unloads, after
which the sky rolls naturally. Skyrim's `abOverride=True` is a GLOBAL lock that
survives the caller unloading, so mapping to True let a fast-travel away from an
Oblivion gate strand `OblivionStormTamriel` over the whole world forever — the
release call lives in the same unloaded script's update loop and can never run.

## Commands whose Skyrim equivalent is a different SUBSYSTEM
<a id="equivalent-in-a-different-subsystem"></a>

Where Skyrim has no matching call, the engine's own mechanism is preferred over
a Papyrus approximation.

- **`ForceFlee` / `Flee`** (UESP index 407): Skyrim's flee is a package
  procedure, handed out through an alias pool
  ([ForceFlee is a package](#forceflee-is-a-package)).
- **`SetForceRun`** → the `SpeedMult` actor value; Skyrim has no force-run flag
  and the AV is what the engine reads for movement speed. Its getter reads the
  live sneak state for the same reason. `setforcerun` is deliberately absent
  from the plain rows: it carried `SetDontMove`, the exact INVERSE, unreachable
  only because the handler runs first
  ([the shadowing defect](#13-twelve-commands-were-treated)).
- **`GetPCFaction{Murder,Attack,Steal}`** have no native, so they are rebuilt
  from the crime-gold split: Steal = non-violent, Attack = violent below the
  murder bounty, Murder = violent at or above. All 14 Skyrim.esm crime factions
  use murder=1000 assault=40, which the importer also writes. One shared
  `GetCrimeGoldViolent()` had shadowed every murder branch (`FGExpulsionScript`,
  `TGCastOut`, both MGExpulsion scripts). `IsPCAMurderer` is the 1000-gold band;
  `> 0` was the *Attack* test and made the player a murderer for a bar brawl.
- **`GetNextRef`** — OBSE's walk over every reference in the loaded cells. An
  ACTOR walk becomes repeated `FindRandomActorFromRef` sampling: the authored
  loop re-assigns the variable each pass, so a fresh sample per pass is exactly
  the iteration it asked for. `GetFirstRef` carries the form TYPE and has its
  own handler — only form type 69 (actors) has an Actor-typed primitive behind
  it. Neither may be neutralised: listing them as inert left the loop body
  walking a ref that was never assigned.
- **`ResetFallDamageTimer`** (OBSE) has a console command (opcode 4404) but no
  Papyrus binding, so the substitute is the GMST the fall-damage formula reads
  (`fJumpFallHeightMin`, default 600): pushing the threshold beyond any
  reachable fall makes the landing survivable, which is the whole observable
  behaviour. `TES4Polyfill` restores the original on release.
- **`ModAmountSoldStolen`** adds GOLD to the "amount fenced" counter, which
  Skyrim exposes only as a condition function, so it is backed by the
  synthesized `TES4GoldFenced` global — NOT the vanilla "Items Stolen" stat,
  which counts items and is engine-driven on every theft.
- **`GetLocalGravity`** (OBSE) reads per-axis gravity on the calling reference.
  Papyrus exposes no accessor (the value lives in the `fGravity` INI setting,
  present in both engines and reachable from neither script language), so the
  literal constant IS the faithful translation: Skyrim gravity is a world
  constant pointing straight down, so X and Y are always 0 and only Z carries
  the magnitude, signed to match OBSE's downward-acceleration callers.
- **`GetPlayerControlsDisabled`** has no getter: Skyrim exposes the two WRITERS
  as natives (`Game.DisablePlayerControls`/`EnablePlayerControls`) and nothing
  to read them back, so the writers also shadow the state into a synthesized
  global and the read returns that. Flattening the read to 0 was actively wrong
  rather than merely inert — `MG18Script` polls it three times to sequence
  Mannimarco's confrontation, and a constant 0 made the force-greet branch
  (`== 1`) permanently false while the combat branch (`== 0`) fired
  immediately, so Mannimarco never spoke and attacked at once.
- **`CreateFullActorCopy`** places a fresh instance of the actor's BASE, which
  is the copy TES4's callers use it for.
- **`SetActorRefraction`** has no Papyrus refraction control; a translucent
  alpha fade is the closest visual, and 0 restores full opacity.
- **`GetAttacked`** → `IsInCombat`. Skyrim's own GetAttacked condition (1.6.1170 0x32CB80) reads a byte of the
  actor's AI process (Actor vfunc 245 -> +0x322) that a hit sets and the end of combat clears, so IsInCombat is
  true whenever it is; no Papyrus native reads the byte. The earlier `IsAlarmed` (a crime alarm) stayed false
  for a mage the player had punched while GetAttacked read 1 (Nehrim NQ00MagierScript, the one live site in
  Oblivion and Nehrim; run n22, 2026-12-18), so the shelling never started.
- **`HasVampireFed`** reads `PlayerVampireQuestScript.VampireStatus`, which is 1
  exactly while the vampire has recently fed.
- **`IsAnimPlaying`** is exposed by the behavior graph as an animation variable,
  cast to Int because TES4 call sites compare and assign 0/1.
- **`IsCasting`** (OBSE) asks "is this actor playing a cast animation", which
  the animation graph answers natively — no SKSE dependency.
- **`GetIsCreature`**: Skyrim marks people with the `ActorTypeNPC` race keyword,
  and converted creatures use generated races without it.
- **`LoopGroup`** plays an idle on repeat; `PlayGamebryoAnimation` is Skyrim's
  own looping Gamebryo-animation call.
- **`IsOnGround`** (OBSE) is the complement of `IsFlying` — both engines only
  distinguish "supported by the ground" from "not".
- **`IsModLoaded "Foo.esp"`**: SKSE's `Game.GetModByName` answers 255 for an
  unloaded file. `Morrowind_ob` guards every Oblivion XP hand-off with it, and
  polls it, so the query must not log: `Game.GetFormFromFile` on a missing file
  writes "does not exist or is not currently loaded" every call.
- **`IsPluginInstalled "Name"`** asks for an OBSE DLL plugin, not a data file;
  `SKSE.GetPluginVersion` asks the same of SKSE plugins (-1 when absent).
- **`print`/`printc`** write to the console log; `Debug.Trace` is Papyrus's own
  log write, the same capability.
- **`GetPCExpelled`/`SetPCExpelled`** have exact natives on both sides —
  `Faction.psc` declares `IsPlayerExpelled()` and `SetPlayerExpelled(bool)`.
  Reading it as `GetFactionRank(...) < 0` was asymmetric with the setter, which
  touches an engine flag and never rank, so nothing ever drove rank negative and
  every read was permanently false.
- **`IsArrested`** is "serving a jail sentence", NOT faction expulsion, which is
  what all four spellings used to emit. `Actor.psc` declares
  `bool Function IsArrested() native` (condition form `GetArrestedState`, index
  656). All 9 TES4 sites are jail mechanics — the prison cell doors, the
  Leyawiin jailor, Amusei, the tutorial prison start, and
  `TG00FindThievesGuildScript`, whose stage 10 is the ENTRY POINT of the Thieves
  Guild questline. Expulsion is never set on `TES4CyrodiilCrimeFaction` for the
  player, so every one read false.

## Reads Skyrim genuinely cannot answer
<a id="reads-skyrim-cannot-answer"></a>

Checked against `Actor.psc`, `ObjectReference.psc`, `Form.psc`, `Game.psc` and
`Utility.psc`, and absent from all five:

| TES4 read | Why there is no target |
|---|---|
| `GetObjectType`, `IsDoor`/`IsActivator`/`IsContainer` | Skyrim's form-type numbering differs entirely; `GetType` is SKSE |
| `GetDisplayName` / `SetName` | no name accessor on any vanilla script |
| `GetGodMode` | third-party SKSE plugins only |
| `GetModIndex` | Papyrus cannot read load order |
| `isKeyPressed`, `getControl`, `getMenuHasTrait` | no vanilla input or UI API |
| `SetPlayerSkeletonPath` | Skyrim's skeleton is fixed by race |
| `GetPlayerHasLastRiddenHorse` | the engine tracks no "last ridden" horse |
| `HasFlames` | Skyrim lights carry no scriptable flame state |
| `GetGameRestarted`, `IsPlayerMovingIntoNewSpace` | a one-off engine transition Skyrim does not expose; False is safe because the guarded body is a re-initialisation allowed to be skipped |

**`WakeUpPC` is the instructive one.** It kicks the player OUT OF SLEEP — it
does not move them, change the camera or play an animation, so the old mapping
to `Game.ForceThirdPerson()` did none of the right things. No native in
`Game`/`Debug`/`Actor`/`ObjectReference` ends an active sleep and SKSE registers
none (grepped every `NativeFunction` in `references/skse64-master`); vanilla's
closest case, the Dark Brotherhood abduction, runs its whole sequence inside
`OnSleepStart` rather than waking the player with a function. That is exactly
where the converted body already runs: all 5 TES4 call sites sit in a `MenuMode`
block reading `isPCSleeping`, which this converter routes into
`OnSleepStart`/`OnSleepStop`. So the surrounding code runs at the right moment
and only "cut the sleep short" has no target — a no-op keeps that faithful and
visible instead of inventing a side effect the original never had.

**`PositionCell`** teleports to raw coordinates in a named cell; `MoveTo` takes
a TARGET REFERENCE and Skyrim exposes no cell-coordinate move.
**`GetInWorldSpace`** becomes a WorldSpace comparison, but `GetPlayerInSEWorld`
stays literal 0: an SI interior has no worldspace and no invariant to key on,
and 11 of 16 sites test `== 0` (suppression guards, right in Cyrodiil).

## OBSE constructs with no shape to translate
<a id="obse-constructs-no-shape-to-translate"></a>

- **`runScriptLine "<console command>"`** compiles and runs a console command at
  runtime. Papyrus cannot execute the console at all, and `Morrowind_ob` uses it
  exclusively to poke the OPTIONAL ObXP mod's globals — not part of the
  conversion, so there is no target even in principle. The payload carries
  OBSE's escaped-quote token and apostrophes, which as emitted broke the Papyrus
  string literal it was pasted into.
- **`SetEventHandler "OnDeath" <script> "object"::Player`** registers a callback.
  Papyrus binds an event by DECLARING it (`Event OnDeath()`) on a script
  attached to the form, so there is no registration API of this shape. The
  argument syntax carries OBSE's `::` type-tag operator, which is not Papyrus
  syntax at all and failed the parse of every script importing this one.
- **`ar_*` / `sv_*`** are OBSE's dynamic arrays and string-variables. Papyrus has
  real arrays and strings but nothing equivalent, and the surrounding logic
  reads them element-by-element — there is nothing to translate call-for-call.
  The `sv_` builder has its own handler; the inert catch-all would leave it
  undefined.
- **`forEach <it> <- <container> ... loop`** converts as the OPENER only; the
  walker comments out the body (`emit/script.py`), which is what makes the
  iterator's absence harmless.
- **`MessageBoxEX`**'s `|`-separated button list has no Papyrus equivalent, so
  only the message text survives — the closest faithful rendering without a UI
  menu.
- **Elys Music Control** (`emcMusicStop`, `emcSetMusicHold`,
  `emcIsBattleOverridden`, bundled with Nehrim) controls the PLAYLIST rather
  than naming a track, so there is no equivalent even with MUSC authored.
- **The math globals** (`sin`, `cos`, `atan2`...) are written with a bare
  whitespace operand (`set x to sin angleZ`), which is why they reached the
  Papyrus parser unconverted as "no viable alternative at input 'sin'".
  `Math.psc` has the same set and BOTH engines take and return DEGREES, so no
  unit conversion is needed. `exp`/`log` have no native — see `_EXP_POLYFILL`.
- **The raw-input family** is kept as ONE group rather than enumerated a build
  at a time: that is how `disableKey` survived to fail on its own.

## Commands that must NOT be promoted to `Actor`
<a id="commands-that-must-not-promote"></a>

`objref_shared` marks rows whose Papyrus method is declared on
`ObjectReference`. The subject must stay un-promoted because TES4 calls these on
plain scenery and an `Actor Property` on a STAT or ACTI never binds, so the read
comes back `None`:

- **`GetPos`/`GetAngle`/`GetStartingAngle`** — the Xeddefen puzzle rotates
  `SEXedPuzStatue1-5`, which are STATs.
- **`sms`/`StopMagicShaderVisuals`** — `EffectShader.Stop` takes an
  `ObjectReference`, and TES4 casts these shaders on markers and statues (the
  SE05 spell markers).
- **`GetInSameCell`** — `GetParentCell` is an `ObjectReference` method.

The reverse case is `_ACTOR_ONLY_FUNCTIONS`: commands naming their target as an
ARGUMENT (`GetDeadCount X`, `SetEssential X 0`) are declared on `ActorBase`, so
a bare occurrence says nothing about the script's OWN type. They are listed only
to stop `_infer_extends` upgrading an ACTI or DOOR script to `extends Actor`,
which will not bind; the call site still needs its cast. A separate set covers
commands whose Papyrus signature declares an `Actor` PARAMETER (`StartCombat`,
`IsHostileToActor`, `Get`/`SetRelationshipRank`), where a script-typed argument
must be cast or the checker rejects it; `SetLookAt`, `Say` and `GetDistance` are
absent because their parameters are `ObjectReference`, which converts
implicitly. Full rules: [Actor promotion](#actor-promotion-must-follow-declaring).

**`ref.` commands written with a COMMA** are the third case. Oblivion let the
receiver follow a comma instead of a dot — `StopCombat, Player` and
`IsInCombat, Player == 1` mean `Player.StopCombat` / `Player.IsInCombat`.
Generic comma-stripping treats what follows as an argument, so these emitted
`IsInCombat(Player)` ("function takes 0 parameters not 1") or dropped the token
and acted on the wrong actor. The set is derived from the `ref.` rows with an
empty argument column in `docs/reference/skyrim_commands.md`, intersected with
`FUNCTION_MAP`; `IsInCombat`'s "Integer" column there is its RETURN type, not a
parameter.

### A ref tested against a marker stays an ObjectReference
<a id="ref-tested-against-a-marker"></a>

A `ref` the body ALSO tests for identity against a placed non-actor reference (a
REFR, not an ACHR / ACRE; `x == SomeMarker`, `x.GetIsReference SomeMarker`)
holds non-actors by the script's own design, so it is never promoted to `Actor`,
whatever actor calls it carries. Comparisons with NPC references do not count:
SEHerdirScript's `TargetRef == SEKithlanRef` keeps TargetRef an Actor, which
SE05QuestScript's `HerdirTarget = SEHerdirRef.TargetRef` needs. Those calls get the `(x as Actor)` cast at the call site, which gives
`None` for a non-actor, as TES4's `GetInFaction` on a marker gives 0.
SEObeliskNewSCRIPT is the case that showed it. `set myActivator to GetActionRef`
is followed by `myActivator.GetInFaction SEOrderPriestFaction` and then
`myActivator.GetIsReference SEObeliskTurnOn`, a marker (base 0x3B) that scripts
pass as the activator to switch an obelisk on. Promoted, the
`myActivator = akActionRef as Actor` gave `None` for the marker, so the turn-on
branch never ran. SE13's second obelisk then stayed destroyed by its OnLoad, and
activating it did nothing (si_21d).


## script_convert: measurements and failure modes
<a id="scriptconvert-measurements-failure-modes"></a>

The working log behind the architecture contract.

### What the baseline IS

`temp/psc_semantic/` matches **HEAD**. The working tree is not expected to
match it: the current output is *HEAD plus the intentional bug fixes* recorded
in [script_conversion_bugs.md](../commentary/script_convert.md), which is the ledger
for this rewrite — 17 numbered, dated entries marked FIXED / LATENT / REPLACED,
each naming what was measured and in which scripts.

So the changed-count is **not noise and not debt**. It is the footprint of
those deliberate fixes, and every script in it should be traceable to a
numbered entry.

🛑 **If the count GROWS, you had better have a very good reason.** It is a
justification threshold, not a hard cap — a refactor legitimately uncovers real
defects, and §14, §16 and §17 of the ledger were all found exactly that way,
by the tree and the text scan disagreeing. What is forbidden is growth that
nobody looked at. When the number moves up:

1. Name every newly-changed script (`--show`).
2. Decide, per script, whether it is a fix or a regression.
3. A fix gets **a new numbered entry in `script_conversion_bugs.md`** in the
   existing format: what was measured, how many sites in which plugins, the
   authored-vs-shipped-vs-correct comparison, and how it was found.
4. A regression gets reverted.

Growth without steps 1-3 is how a rewrite quietly ships twelve behaviour
changes because "the number only moved a little".

A change is acceptable when **all four** hold:

1. **No CharacterGen script changed.** The tutorial dungeon is the most
   play-tested content in the project and every new game passes through it.
   `psc_semantic_diff` exits 1 and names the file. **Any gated diff is a
   regression until proven otherwise: revert first, diagnose second** — never
   explain it away in the pass that introduced it.
2. **Every semantic change is accounted for** in
   `script_conversion_bugs.md` — see the threshold rule above.
3. **All scripts compile, 0 failures.**
4. **No fitness metric moved away from its target.**

`Morrowind_ob.esm` is non-negotiable: the only plugin exercising
`ctx.master_export`, and at ~18,000 scripts the largest corpus.

🛑 **A stale baseline makes the whole guarantee meaningless.** Re-snapshot
(`psc_semantic_diff.py snapshot --all`) from a clean build before starting, and
confirm `compare` reports **0 changed** — that zero is what proves the net is
measuring the tree you are actually working from.

---

### S3 closed the round trip (2026-08-29)

`emit_call` flattened its parsed argument nodes back into a TES4 source string
and handed it to `_emit_function`, which re-split and re-parsed it. Measured
before cutting, since the cut depends on the two channels agreeing:

| Check | Result |
|---|---|
| Calls reaching `_emit_function` with nodes | 44,322 |
| Where `args_str` differed from the rebuilt node text | **0** |
| Expression conversions through the tree | 30,315 |
| Falling back to the string scanner | **0** |
| `parser.parse` calls per script, after | **1.000** |

`args_str` is gone from `_emit_function`, from all four argument accessors and
from the row engine's `_Args`. `_convert_expression` and `_tree_expression` are
deleted -- 38 call sites became `arg_expr(n)`, which emits from the node.

**reparse-round-trip measures the ROUND TRIP, not `emit_source`.** The old pattern counted every
`emit_source` mention, which was right while it fed the re-parse. It is now a
node->text formatter for `;NE:`/`;TODO:` markers and for keying a lookup on the
authored spelling -- neither re-enters the parser. The pattern was narrowed to
`_convert_expression(` / `_tree_expression` / `parse(emit_source` /
`tokenize(emit_source`, and reparse-round-trip is 0.

**One real regression, caught by the semantic diff and fixed.** Routing the
printf helpers at `_format_string_call` onto the node list made them ignore the
trimmed argument string their callers had built: `message "Rank %.0f Fireball",
SpellRank, 10` emitted the trailing display-duration as text
(`+ (10 as String)`), 73 scripts. Fixed by passing argument INDEXES down instead
of a rebuilt string, so the trim happens on nodes and both helpers stop
reconstructing text at all.

### ms-per-script is noisy; sample it before believing it

ms-per-script is a median of 5 runs x 40 iterations, which is not enough to reject
background load. It read 0.75-0.82 ms three times during S2 -- an apparent
1.8x regression -- while six clean samples on the same code gave 0.452-0.495
(median 0.465 against a 0.443 baseline, i.e. 1.05x). Every high reading
coincided with another job on the machine.

So a single ms-per-script flag is not evidence. Re-sample it 5-6 times with nothing else
running before acting; a real regression holds its value across samples.

### The baseline is not a scratchpad

`--update-baseline` used to write whatever it measured. That makes the whole
fitness suite advisory: add a violation, refresh the baseline, and
`--fail-on-regression` compares the file against itself and reports
`no regressions`. It happened -- 5 plain-`#` comments were added to
`psc_semantic_diff.py` and enshrined in the same session.

`--update-baseline` now REFUSES when any metric moved away from its target and
prints which. `--accept-regression` overrides it, and the override is the point:
accepting one becomes a deliberate, visible act rather than a side effect of
running the tool.

🛑 **Refresh the baseline only at a stage EXIT, never mid-edit.** The metrics are
package-wide totals, so a new violation in one file nets out against unrelated
improvements elsewhere in the same run and the guard never sees it. Order:
fix, verify with `--fail-on-regression`, THEN refresh.

## 7. Why it is this way — the failure modes to not repeat
<a id="7-why-this-way-failure"></a>

- **A stage's exit criterion must be a STRUCTURAL FACT, never a deletion list.**
  "Delete these helpers" was satisfied by *moving* them: every named function
  went away, the corpus stayed byte-identical, and the package shrank 54 lines
  while `parse()` still had zero callers. Write it as a property that cannot be
  faked — which is what the fitness metrics are.
- **Build the foundation and USE it in the same change.** An unwired foundation
  is indistinguishable from dead code, and the next change routes around it.
- **Count lines, not branches.** "98 of 197 branches are identical" sounds like
  thousands; it was 356.
- **A metric that cries wolf gets deleted.** The naive form of invariant 2 fires
  32 times and flags `tes4/parser.py` (which legitimately takes TES4 source) and
  `tes5/blocks.py` (which legitimately is the Papyrus classifier). Scope it, and
  give every exemption a comment saying why.
- **Comment volume is not comment value.** The comment-to-code ratio correlates
  *inversely* with code quality here: `converter.py` sits at 0.59 and the clean
  AST layer at 0.13, because prose was compensating for code that could not
  express its own intent. Compression is the comment counts down with every anchor kept — the same
  knowledge in fewer characters, never fewer facts.
- 🛑 **Inline comments track COMPLEXITY, but the comment rules stand.**
  Measured across the package: inline comments per 10 code lines run **1.16**
  at complexity 1-5, 2.18 at 6-10, 2.80 at 11-25 and **7.42 at 26+** — a 6.4x
  spread. `_emit_function` (complexity 295) carried 869 inline comments against
  882 code lines. The correlation shows prose compensating for code that cannot
  state its own intent — `converter.py` sits at a 0.59 comment-to-code ratio
  against 0.13 for the clean AST layer — so it argues for KEEPING the pressure
  on, not for exempting the comments.

  An earlier revision of this section concluded the opposite and told future
  agents not to add a docstring-only rule. That is superseded: `inline-comments`
  and `stray-comments` are gated at 0 by `tools/validate/code_rules.py`, and
  evidence that must survive (a measurement, a census count, a reverted attempt)
  goes to a `docs/` file cited by a `See:` line, which the gate verifies
  resolves. Compression keeps every fact and drops the narration.

  What is forbidden at any complexity: a comment that narrates the next line.
  If a function of complexity <10 needs inline signposts, the docstring is
  missing, not the comments.


## TES4 Script → Papyrus Conversion Plan
<a id="tes4-script-papyrus-conversion-plan"></a>

## Scope
<a id="scope"></a>

| Source | Count | Description |
|--------|-------|-------------|
| SCPT records | 2,393 | Standalone scripts (object, quest, magic effect) |
| INFO ResultScript | 5,694 | Dialogue result scripts (run when INFO is selected) |
| QUST stage SCTX | 1,881 | Quest stage result scripts (NOT yet exported) |
| **Total** | **9,968** | All scripts requiring conversion |

### SCPT Type Distribution
| SCHR.Type | Meaning | Count | Papyrus `extends` |
|-----------|---------|-------|--------------------|
| 0 | Object script | 2,031 | `ObjectReference` (or `Actor` if attached to NPC_/CREA) |
| 1 | Quest script | 265 | `Quest` |
| 256 | Magic effect script | 97 | `ActiveMagicEffect` |

### Variable Type Distribution
| Type | Count | Papyrus |
|------|-------|---------|
| `short` | 4,994 | `Int Property ... Auto` |
| `float` | 1,147 | `Float Property ... Auto` |
| `ref` | 984 | `ObjectReference Property ... Auto` |
| `long` | 1 | `Int Property ... Auto` |

### Top 10 Block Types (from 2,393 scripts)
| Block | Count | Papyrus Event |
|-------|-------|---------------|
| `GameMode` | 1,335 | `OnUpdate()` + `RegisterForSingleUpdate()` |
| `OnActivate` | 899 | `OnActivate(ObjectReference akActionRef)` |
| `OnDeath` | 452 | `OnDeath(Actor akKiller)` |
| `OnReset` | 224 | `OnReset()` |
| `OnLoad` | 208 | `OnLoad()` |
| `OnPackageDone` | 174 | `OnPackageEnd(Package akOldPackage)` |
| `OnTrigger` | 151 | `OnTriggerEnter(ObjectReference akActionRef)` |
| `OnPackageEnd` | 135 | `OnPackageEnd(Package akOldPackage)` |
| `OnAdd` | 102 | `OnContainerChanged(ObjectReference akNew, ObjectReference akOld)` |
| `OnPackageChange` | 90 | `OnPackageChange(Package akOldPackage)` |

---

## Architecture
<a id="architecture"></a>

### Pipeline Overview

```
1. Export phase (tes4_export)
   └── SCPT.txt         (SCTX source + SCHR.Type + SCRO refs)
   └── INFO.txt          (ResultScript field)
   └── QUST.txt          (Stage[i].Log[j].ResultScript — NEEDS ADDING)
   └── NPC_.txt / CREA.txt / ACTI.txt / etc. (SCRI → script attachment)

2. Script conversion (`script_convert/`)
   ├── Parse all script sources
   ├── Build cross-reference graph (FormID→EditorID→ScriptName)
   ├── Classify each script (extends type)
   ├── Convert line-by-line with function mapping
   ├── Inject RegisterForSingleUpdate for GameMode blocks
   ├── Generate property declarations for all external refs
   ├── Generate polyfill calls for unmapped functions
   └── Write .psc files

3. Quest fragment generation (tes5_import side)
   └── For QUST with stage scripts → populate VMAD script fragments

4. Compilation (optional)
   └── PapyrusCompiler.exe validates output
```

### Output Structure
```
output/oblivion.esm/
  scripts/source/
    TES4_<EditorID>.psc              # Standalone scripts
    TES4_QF_<QuestEDID>.psc          # Quest fragment scripts
    TES4_TIF_<FormID>.psc            # Topic info fragment scripts
    TES4Polyfill.psc                 # Polyfill library
    TES4Compat.psc                   # Compatibility utilities
  scripts/compiled/                   # .pex (if compiler available)
```

---

## Step-by-Step Implementation Plan
<a id="step-step-implementation-plan"></a>

### Step 1: Export Quest Stage Scripts

The TES4 QUST export currently only captures stage index, flags, and log text. It misses 1,881 per-stage SCTX (result scripts) and per-stage CTDA (conditions). These are INDX → QSDT → CTDA → SCHR → SCDA → SCTX ordered subrecords.

**Changes to `tes4_export/record_types/dialog_misc.py::export_QUST()`:**
- After QSDT, check for SCHR/SCTX subrecords following the stage entry
- Export as `Stage[i].Log[j].ResultScript=<escaped source>`
- Export `Stage[i].Log[j].SCHR.Type=<int>` for script type context

### Step 2: Build Cross-Reference Graph

Before converting any script, build a lookup table from the export data:

1. **FormID → EditorID map**: From ALL record types (ACTI, NPC_, CREA, QUST, WEAP, etc.)
2. **EditorID → Script name map**: From SCRI fields on all records → SCPT EditorID
3. **SCPT FormID → SCHR.Type**: Script type classification
4. **QUST EditorID → variable list**: Quest scripts' variables are globally accessible

This graph enables:
- Resolving `set SomeRef.VarName to value` → `(SomeRef as ScriptType).VarName = value`
- Determining correct `extends` class when SCHR.Type=0 (check if attached to NPC_→Actor)
- Property declaration for all referenced FormIDs

### Step 3: Script Type Classification

| Signal | Extends | Priority |
|--------|---------|----------|
| SCHR.Type = 1 | `Quest` | Highest |
| SCHR.Type = 256 | `ActiveMagicEffect` | Highest |
| Attached to NPC_/CREA via SCRI | `Actor` | High |
| Contains `ScriptEffectStart` block | `ActiveMagicEffect` | Medium |
| Contains `SetStage`/`GetStage` as self | `Quest` | Medium |
| Calls `Kill`, `GetAV`, `StartCombat` on self | `Actor` | Low |
| Default (SCHR.Type = 0) | `ObjectReference` | Lowest |

### Step 4: Function Mapping (Complete)

The existing FUNCTION_MAP has ~90 entries. Full Oblivion has ~200+ vanilla functions. We need three tiers:

**Tier 1: Direct equivalents (~100 functions)**
Same or very similar Papyrus function exists. Mechanical substitution.

**Tier 2: Polyfill required (~50 functions)**
Function exists in Oblivion but not Papyrus. A polyfill script provides the equivalent:
- `GetRandomPercent` → `Utility.RandomInt(0, 99)`
- `GetButtonPressed` → Queue-based message system via polyfill
- `PlayGroup` → **routes on WHAT THE TARGET IS, never on call syntax**:
  animated OBJECTS (ACTI/DOOR/STAT/MSTT — a NiControllerManager NIF that keeps
  its TES4 sequence names) get `PlayAnimation("Forward")`; ACTORS
  (NPC_/CREA/ACHR/ACRE, and the leveled lists LVLC/LVLN that place one) get
  `Debug.SendAnimationEvent()` (animation group name
  mapping), because `PlayAnimation()` on an actor corrupts its behavior graph.
  Resolve the base record via `CrossRefGraph.get_base_signature()`; an unknown
  target keeps the event (inert on an object, never harmful to an actor).
  `PlayAnimation` is an ObjectReference method, so an explicit ref must play on
  THAT ref, not on `Self`.
  Sending every explicit-ref call to `SendAnimationEvent` broke **every
  lever-operated secret door in the game** (196 calls / 86 scripts: Anvil
  Castle ×4, Bravil Castle, Anga, mine traps). CharacterGen's
  `CGPrisonSecretWallRef.playgroup forward 1` went inert, so Renault threw the
  switch, the quest advanced, and the wall never moved — while the SELF-call on
  the next TES4 line converted correctly. **When one of a pair of identical TES4
  statements converts and the other doesn't, suspect the branch that
  distinguishes them.** Guarded by `TestPlayGroupTargetRouting`.
  <a id="playgroup-variable-target"></a>
  A receiver that is a ref VARIABLE has no EditorID, so `get_base_signature()`
  reads `''` and the call took the event unconditionally:
  `MQ05SewerWheelScript01`'s `set myParent to GetParentRef` /
  `myParent.playgroup "Forward", 1` asked an activator for an actor event,
  while the wheel's own bare call on the line before converted to
  `PlayAnimation`. The variable is now TRACED, and takes
  `PlayAnimation` only on positive proof -- every condition must hold, and
  anything short of it keeps the inert event:
  - every assignment to it in the script is the same bare `getSelf` or
    `getParentRef` (`symbols.assignment_sources`; `other.getParentRef`, a named
    ref, a literal or a second command all disqualify it, and so does an OBSE
    `forEach` header naming it as the iterator: `symbols.foreach_iterators`);
  - no other script assigns it (`CrossRefGraph.remotely_assigned`: every
    `set Owner.var to X` in SCPT sources and in INFO / QUST-stage result
    scripts, masters included, keyed on the owning script; a write whose owner
    resolves to no script vetoes the variable NAME);
  - it is not declared `Actor`;
  - `getSelf`: every record carrying the script has the same signature;
    `getParentRef`: every such record is placed, every placement names an
    enable parent (XESP, indexed as `record_parent` by the shared
    `index_record_details`, so the script stage's graph and the importer's
    agree), and every parent's base has the same signature;
  - that signature is a placeable object that can carry a sequence
    (`SEQUENCE_OBJECT_SIGS`: ACTI/DOOR/CONT/FLOR/FURN/LIGH/MISC/STAT) -- a
    whitelist, because "not an actor" is not "an animated object".

  The proof is closed-world: a master's script is judged on the master's own
  placements, and a later plugin that places the same base under an actor
  parent does not re-emit it. A promoted variable target does not get
  `ReleaseBreakaway`: `_needs_havok_release` resolves the receiver by EditorID.
  Guarded by `tests/test_playgroup_variable_target.py`.
  <a id="playgroup-waits-for-3d"></a>
  An object's `playgroup` is `TES4Polyfill.PlayGroup(obj, "<Group>")`, which
  waits (at most 5 real seconds) while the object is enabled in an attached cell
  but has no 3D yet, then calls `PlayAnimation`. MQ16 stage 58 enables
  MQ16EndgameBattle (the dragon-vs-Dagon fight that ends as the stone statue) and
  its script plays `Equip` on its next pass; in the 2026-11-17 full run the
  object had no 3D then (`(05062C7D): does not have 3d`), the animation never
  started, `TES4IsAnimPlaying` read false at once, and the finale ended on the
  model's opening pose: Dagon standing, no statue. Measured on a kept game: a
  freshly enabled MQ16EndgameBattle shows that opening pose; setting the script's
  `startAnimating` to 1 with its 3D loaded played the fight to the statue; a
  console `setdestroyed 1` / `0` on it changed nothing visible (the stage
  58 / 60 `setdestroyed` calls are not the cause). After the change the finale
  ends on the statue with Dagon gone. The fire shader the same script plays one
  line earlier (`pms effectfiredragon`) still meets no 3D.
- `GetPos X/Y/Z` → `GetPositionX()` / `GetPositionY()` / `GetPositionZ()`
- `SetPos X/Y/Z` → `SetPosition(x, y, z)` (needs axis decomposition)
- `GetAngle X/Y/Z` → `GetAngleX()` / `GetAngleY()` / `GetAngleZ()`
- `ShowMap` → `Game.ShowFirstPersonGeometry(true)` (approximate)
- `SetCrimeGold` → `Faction.SetCrimeGold(amount, false)`
- `GetInCell` → Polyfill: compare `GetParentCell() == targetCell`
- `GetSelf` → `Self` (keyword, not function call)
- `IsActionRef player` → `akActionRef == Game.GetPlayer()` (event parameter)
- `PMS`/`SMS` (play/stop magic shader) → `Game.ShakeCamera()` (approximate)
- `PlaceAtMe` with persistent flag → `Game.CreateReferenceAtLocation()`

**Tier 3: No equivalent (~50 functions)**
Functions with no Papyrus equivalent. Emit `;TODO:` comments:
- `CloseOblivionGate` — Oblivion-specific
- `SetQuestObject` — Engine-level, no Papyrus API
- `PurgeCellBuffers` — Engine memory management
- `SetCellOwnership` — No direct Papyrus equivalent
- `Reset3DState` — Rendering internals
- `ShowMap` (discovery) — Partial via `WorldSpace.SetMapMarkerVisible()`

### Step 5: GameMode → OnUpdate Conversion

Every `begin GameMode` block becomes:

```papyrus
Event OnInit()
  RegisterForSingleUpdate(0.5)  ; Default interval
EndEvent

Event OnUpdate()
  ; ... converted GameMode body ...
  RegisterForSingleUpdate(0.5)  ; Re-register at end
EndEvent
```

**Interval heuristic:**
- Script uses `GetSecondsPassed` → 0.1s (fast poller)
- Script checks distance/position → 0.5s (spatial check)
- Script only checks flags/stages → 1.0s (slow check)
- Default → 0.5s

**`begin MenuMode <id>` blocks: comment out, do NOT merge into OnUpdate**

A `begin MenuMode <id>` block runs *only while that specific menu is open* —
1014 = lockpicking, 1030 = class menu, 1002 = inventory, 1023 = quest/map,
1022 = magic. Skyrim has no per-menu event, and `Utility.IsInMenuMode()` only
answers "is *some* menu open", so **there is nothing to convert the trigger to.**

Merging these bodies into the GameMode `OnUpdate` loop (which is what the
converter used to do, with no guard at all) makes them run on the first tick as
if every menu were open at once. `MQ01Script` is the worst case: its
`MenuMode 1014` and `MenuMode 1030` blocks call `setstage MQ01 70` / `84`
unconditionally, so on a new game the tutorial quest blew straight through its
stage machine and hit stage 100's `stopquest MQ01` — this was the
"MQ01 starts then immediately fails / jumps to the last stage" bug.

The converter now emits MenuMode bodies as a converted-but-commented block after
`OnUpdate`, so the trigger can't fire and the translation stays available for
anyone hand-porting it to a Papyrus menu hook. Only ~11 MenuMode blocks exist in
all of Oblivion.esm, 5 of them in MQ01Script.

**Locals whose name collides with a TES4 command**

`DiveRockScript` declares `short message`. A local is registered under BOTH its
original TES4 spelling and its Papyrus-safe rename (`message` → `myMessage`,
since `Message` is a Papyrus type): the body still spells it the TES4 way, so if
only the safe name is registered, `if message == 0` is compiled as the TES4
`Message` *command* and comes out as `If Debug.Notification("") == 0`.

### Step 6: Variable → Property Conversion

```
TES4: short doOnce            → Int Property doOnce = 0 Auto
TES4: float timer             → Float Property timer = 0.0 Auto
TES4: ref mySelf              → ObjectReference Property mySelf Auto
```

**Special cases:**
- Variables used as boolean flags (short with only 0/1 values) → `Bool Property ... Auto`
- `ref` variables that always hold actors → `Actor Property ... Auto`
- Quest variables accessed cross-script → public properties on Quest script

**`_property_refs` MUST be keyed on the Papyrus-safe name**

Everything that writes a property ref — `_add_scro_ref` (SCRO preload) and
`_convert_ref` (body conversion) — has to key `_property_refs` on
`_safe_property_name(edid)`, which is also what `_collect_scro_properties` writes
into the VMAD. Keying on the raw EditorID anywhere creates a *second* entry for
any EditorID that gets renamed, and many Oblivion EditorIDs collide with vanilla
Skyrim script names (`MS14` → `myMS14`).

When that happened, the generic `Quest` type seeded from the SCRO and the
specific `TES4_MS14Script` promoted by `_convert_ref` lived under different keys.
The "don't downgrade a promoted type" guard compared the wrong key and never
fired, so the *generic* type won the declaration and the script compiled to
`Quest Property myMS14` with a body calling `myMS14.QuestDone` →
`field or property QuestDone not found`. Same root cause for `GoHomeRythe`.

### Step 7: Expression Conversion

TES4 expressions have function calls inline:
```
if GetActorValue Health > 50
set myVar to GetDistance player
```

Papyrus requires:
```papyrus
If GetActorValue("Health") > 50
myVar = GetDistance(Game.GetPlayer())
```

Key transformations:
1. Actor value names become string parameters: `Health` → `"Health"`
2. Function calls get parenthesized arguments
3. `player` → `Game.GetPlayer()`
4. `set X to Y` → `X = Y`
5. `let X := Y` (OBSE) → `X = Y`
6. `X <> Y` → `X != Y`
7. `&&` / `||` already valid in Papyrus

### Step 8: INFO Result Script → VMAD Fragments

Each INFO ResultScript becomes a Papyrus fragment:

```papyrus
; TES4_TIF__<InfoFormID>.psc
ScriptName TES4_TIF__<InfoFormID> extends TopicInfo Hidden

Function Fragment_0()
  ; converted result script body
EndFunction
```

The import script must populate INFO VMAD with the fragment reference. VMAD structure:
```
VMAD {
  Version: 5
  ObjectFormat: 2
  Scripts: []  (empty — no persistent scripts)
  ScriptFragments: {
    UnknownByte: 0
    FileName: "TES4_TIF__<InfoFormID>"
    Fragments: [
      { Unknown: 0, ScriptName: "TES4_TIF__<InfoFormID>", FragmentName: "Fragment_0" }
    ]
  }
}
```

### Step 9: Quest Stage Script → VMAD Fragments

Each QUST stage script becomes a function in a quest fragment script:

```papyrus
; TES4_QF_<QuestEditorID>.psc
ScriptName TES4_QF_<QuestEditorID> extends Quest Hidden

Function Fragment_Stage_0010_Item_0()
  ; converted stage 10 script body
EndFunction

Function Fragment_Stage_0020_Item_0()
  ; converted stage 20 script body
EndFunction
```

QUST VMAD gets populated with:
```
VMAD {
  Scripts: [{ name: "TES4_QF_<QuestEditorID>", properties: [...] }]
  ScriptFragments: {
    FileName: "TES4_QF_<QuestEditorID>"
    Fragments: [
      { StageIndex: 10, Unknown: 0, StageIndex2: 10,
        ScriptName: "TES4_QF_<QuestEditorID>",
        FragmentName: "Fragment_Stage_0010_Item_0" },
      ...
    ]
  }
}
```

### Step 10: Polyfill Library

Create `TES4Polyfill.psc` — a utility script providing functions that don't exist in vanilla Papyrus:

```papyrus
ScriptName TES4Polyfill extends Quest
{Utility functions for converted TES4 scripts. Attach to a quest and access via property.}

; --- Random ---
Int Function GetRandomPercent() Global
  Return Utility.RandomInt(0, 99)
EndFunction

; --- Cell comparison ---
Bool Function IsInCell(ObjectReference akRef, Cell akCell) Global
  Return akRef.GetParentCell() == akCell
EndFunction

; --- Timer utility ---
Float Function GetSecondsPassed() Global
  ; Papyrus has no frame delta. Return update interval estimate.
  Return 0.5
EndFunction

; --- Actor value wrappers with TES4 AV name resolution ---
Float Function GetTES4ActorValue(Actor akActor, String avName) Global
  ; Maps TES4 attribute/skill names to TES5 equivalents
  If avName == "Strength"
    Return akActor.GetActorValue("UnarmedDamage")
  ElseIf avName == "Intelligence"
    Return akActor.GetActorValue("Magicka")
  ElseIf avName == "Willpower"
    Return akActor.GetActorValue("MagickaRate")
  ElseIf avName == "Agility"
    Return akActor.GetActorValue("SpeedMult")
  ElseIf avName == "Speed"
    Return akActor.GetActorValue("SpeedMult")
  ElseIf avName == "Endurance"
    Return akActor.GetActorValue("HealRate")
  ElseIf avName == "Personality"
    Return akActor.GetActorValue("Speechcraft")
  ElseIf avName == "Luck"
    Return 50.0  ; No equivalent
  ElseIf avName == "Fatigue"
    Return akActor.GetActorValue("Stamina")
  ElseIf avName == "Armorer"
    Return akActor.GetActorValue("Smithing")
  ElseIf avName == "Athletics"
    Return akActor.GetActorValue("Stamina")
  ElseIf avName == "Blade"
    Return akActor.GetActorValue("OneHanded")
  ElseIf avName == "Blunt"
    Return akActor.GetActorValue("TwoHanded")
  ElseIf avName == "HandToHand"
    Return akActor.GetActorValue("UnarmedDamage")
  ElseIf avName == "Mysticism"
    Return akActor.GetActorValue("Alteration")
  ElseIf avName == "Mercantile"
    Return akActor.GetActorValue("Speechcraft")
  ElseIf avName == "Security"
    Return akActor.GetActorValue("Lockpicking")
  ElseIf avName == "Acrobatics"
    Return akActor.GetActorValue("SpeedMult")
  Else
    Return akActor.GetActorValue(avName)
  EndIf
EndFunction

; --- PlayGroup approximation ---
Function PlayAnimationGroup(ObjectReference akRef, String groupName, Bool abForward) Global
  ; TES4 PlayGroup → TES5 animation event
  If groupName == "Forward"
    Debug.SendAnimationEvent(akRef, "IdleForceDefaultState")
  ElseIf groupName == "Backward"
    Debug.SendAnimationEvent(akRef, "IdleForceDefaultState")
  ElseIf groupName == "SpecialIdle"
    Debug.SendAnimationEvent(akRef, "IdleForceDefaultState")
  Else
    Debug.SendAnimationEvent(akRef, "IdleForceDefaultState")
  EndIf
EndFunction

; --- MessageBox with button tracking ---
; Note: Full MessageBox conversion requires creating Message form records.
; This provides a basic notification fallback.
Function ShowMessage(String text) Global
  Debug.Notification(text)
EndFunction
```

### Step 11: VMAD Binary Generation

The import script (`tes5_import`) needs a VMAD writer to attach scripts to records.

**VMAD binary format (version 5, object format 2):**
```
I16  version (5)
I16  objectFormat (2)
U16  scriptCount
  For each script:
    WSTRING  scriptName
    U8       flags (0=local, 1=inherited)
    U16      propertyCount
    For each property:
      WSTRING  propertyName
      U8       propertyType (1=Object, 2=String, 3=Int, 4=Float, 5=Bool)
      U8       propertyFlags (0x01=readonly)
      <value depending on type>
        Object:  U16(1) + U16(aliasId) + U32(formID)
        String:  WSTRING
        Int:     I32
        Float:   F32
        Bool:    U8
```

**For QUST ScriptFragments:**
```
After scripts array:
  U8   unknownByte (0)
  WSTRING fileName
  U16  fragmentCount
  For each fragment:
    U16  stageIndex
    U16  unknown (0)
    I32  stageIndex2 (same as above, signed)
    U8   unknown2 (1)
    WSTRING scriptName
    WSTRING fragmentName ("Fragment_Stage_NNNN_Item_0")
```

**For INFO ScriptFragments:**
```
After scripts array:
  U8   unknownByte (0)
  WSTRING fileName
  U8   fragmentCount (usually 1)
  For each fragment:
    U8   unknown (0)
    WSTRING scriptName
    WSTRING fragmentName ("Fragment_0")
  U8   unknown (1 if has condition scripts, 0 if not)
```

### Step 12: Pipeline Integration

Add to `run/convert.py` as Phase 4 (after Phase 3: Assets):

```
Phase 4: Script Conversion
  1. Load cross-reference graph from export data
  2. Convert SCPT → .psc files
  3. Convert INFO ResultScript → fragment .psc files
  4. Convert QUST stage scripts → fragment .psc files
  5. Generate polyfill library
  6. (Optional) Compile via PapyrusCompiler.exe
  7. Copy .psc to output/scripts/source/
  8. Copy .pex to output/scripts/compiled/ (if compiled)
```

---

## Conversion Quality Tiers
<a id="conversion-quality-tiers"></a>

### Tier 1: Mechanically Correct (~60% of scripts)
Simple scripts with direct function mappings. No cross-script references. No complex expressions.

**Example:**
```oblivion
scriptname SE09RootGateScript
short open
begin onActivate
  if isActionRef player == 1
    message "The roots will not budge."
  endif
end
```
→
```papyrus
ScriptName TES4_SE09RootGateScript extends ObjectReference
Int Property open = 0 Auto
Event OnActivate(ObjectReference akActionRef)
  If akActionRef == Game.GetPlayer()
    Debug.Notification("The roots will not budge.")
  EndIf
EndEvent
```

### Tier 2: Needs Polyfill (~25% of scripts)
Uses functions without direct equivalents. Polyfill library provides replacements.

### Tier 3: Manual Review Required (~15% of scripts)
Complex patterns: state machines, multi-frame sequences, cross-script communication, MessageBox with choices, animation sequencing. Emit `;TODO:` markers.

---

## Testing Strategy
<a id="testing-strategy"></a>

1. **Syntax validation**: Every .psc must parse without errors (basic Papyrus grammar check)
2. **Property completeness**: Every referenced FormID/EditorID has a property declaration
3. **Event coverage**: Every TES4 block maps to a Papyrus event
4. **Function coverage**: No unmapped functions appear without `;TODO:` markers
5. **Compilation test**: If PapyrusCompiler.exe is available, compile all .psc and report errors
6. **Round-trip test**: Convert sample scripts, verify output matches expected Papyrus

---

## Known Limitations
<a id="known-limitations"></a>

1. **No VMAD generation yet**: The import script doesn't write VMAD subrecords. Scripts will compile but not attach to records until VMAD writer is implemented.
2. **Cross-script variable access**: `set QuestRef.VarName to value` requires knowing which script type is on QuestRef. Partial solution via cross-reference graph.
3. **MessageBox choices**: Oblivion MessageBox with buttons + GetButtonPressed needs synthetic Message form records. Initially emit `;TODO:`.
4. **Frame-rate dependent timing**: `GetSecondsPassed` has no Papyrus equivalent. OnUpdate interval is an approximation.
5. **Cell/location mismatch**: TES4 `GetInCell` uses Cell records; TES5 `IsInLocation` uses Location records (not created by converter).
6. **Animation events**: TES4 PlayGroup animation names don't map 1:1 to Skyrim animation events.
7. **OBSE extensions**: Scripts using OBSE functions (ar_*, sv_*, etc.) cannot be mechanically converted.

---

## Creation Kit Papyrus Compiler Contracts (2026-07-12)
<a id="creation-kit-papyrus-compiler-contracts"></a>

The bundled MIT compiler (`external/papyrus-compiler/papyrus.exe`) accepts code the
**real** compiler rejects, so a clean run there means nothing. Always validate with
`python tools/script/ck_compile_check.py` — it drives Skyrim's own
`Papyrus Compiler/PapyrusCompiler.exe`, the one the CK uses. A script that fails to
compile produces no `.pex`, so **the object it is attached to silently does nothing
in-game** — and it takes every script that references it down too (all member
accesses on it then fail), so one bad script can mask hundreds.

These contracts were each verified against `PapyrusCompiler.exe`:

| Contract | Symptom if violated |
|---|---|
| **ScriptName ≤ 38 chars.** Enforce via `constants.papyrus_script_name()` — the single source of truth for the `.psc` ScriptName, the `.psc` filename, AND the VMAD ScriptName (they must agree or binding breaks). Long names are truncated + given an MD5 tag, since many Oblivion EditorIDs differ only past the cut (`…RdCitadel0{1..5}SCRIPT`). | `"…" is too long, please shorten it to 38 characters or less`. 81 Oblivion scripts overflowed. |
| **No identifier may start with a lowercase `temp`.** The compiler mangles a variable `x` to the register `::x_var` and reserves the `::temp*` namespace for its own scratch registers. Case-sensitive, prefix-anchored: `temp`, `tempstage`, `template`, `temperature` all fail; `Temp`, `tmp`, `atemp` are fine. `_safe_property_name` capitalises the leading `t`. | `Attempting to add temporary variable named ::temp_var to free list multiple times` (558 errors from 15 scripts). |
| **No identifier may reuse ANY Skyrim script name** — not just native types. `Door`, `DarkBrotherhood`, `MS14` are all real Skyrim `.psc` files. The reserved list lives in `script_convert/papyrus_reserved.txt`, generated by `tools/generators/gen_papyrus_reserved.py` from `Data/Scripts.zip` (Bethesda's pristine archive — do NOT read `Data/Source/Scripts`, which on a modded install also contains the user's mods and would make conversion non-reproducible). | `cannot name a variable or property the same as a known type or script`, then `Door is not a variable` / `cannot call the member function SetStage … on a type` at every use. |
| **A rename must reach EVERY emission path.** Renames are only recorded when `safe != vname` (**case-sensitive** — `temp`→`Temp` differs only in case, and a case-insensitive test skipped it). Handlers that emit an operand *raw* bypass renaming entirely: `setstage`'s stage arg, `startquest`/`stopquest`'s quest arg, and `_convert_ref`'s quest path all had to be routed through `_convert_expression` / `_safe_property_name`. | Declaration renamed but body still references the old name. |
| **No doubled cast.** `X as Int as Int` is a parse error. Emit casts via `ScriptConverter._cast()`, which is a no-op if the expression already ends in that cast. | `no viable alternative at input 'Int'` — 1965 errors, the single biggest class, from just 116 sites (the CK reports each one many times). |
| **Bool-returning functions can't meet a number.** TES4's `GetDetected`/`GetDead`/`GetDeadCount` return Int 0/1, so scripts write `getdetected X > 0` and `set n to getdeadcount X + 3`. Papyrus refuses to order or add a Bool. `_BOOL_CMP_RE` casts the call; `GetDeadCount` (which has no Papyrus equivalent at all, and whose operand is a *base* form, not a reference) now emits a typed `0`. | `cannot relatively compare variables of type bool`, `cannot add a bool to a int`. |
| **`OnEffectStart`/`OnEffectFinish` take `(Actor akTarget, Actor akCaster)`.** The signature is fixed by `ActiveMagicEffect.psc`; an invented one is rejected. | `the parameter types of function oneffectstart … do not match the parent script activemagiceffect`. |
| **A `Global` function may not touch a script property** (there is no instance). `TES4Polyfill` is all-Global, so `GetDayOfWeek` fetches GameDaysPassed via `Game.GetFormFromFile(0x39, "Skyrim.esm")` instead of holding a property. | `variable GameDaysPassed is undefined`. |
| **`GetIsID` → `GetBaseObject()`, never `(x as Actor).GetActorBase()`.** TES4's `GetIsID` compares against *any* base form (the SE38 oddities are MISC/INGR/WEAP/KEY, not actors). `GetBaseObject()` is declared on ObjectReference (no cast needed, works for actors too) and returns a Form, which compares against every base type. Operands are typed via `_record_type_to_base_papyrus` (NPC_/CREA → **ActorBase**, not Actor). | `cannot cast a tes4_se38oddityscript to a actor, types are incompatible`. |
| **`_property_refs` must be keyed on `_safe_property_name(edid)` on EVERY write path** (`_add_scro_ref` *and* `_convert_ref`) — that is also the name `_collect_scro_properties` puts in the VMAD. Keying on the raw EditorID makes a *second* entry for any renamed EditorID (`MS14` → `myMS14`), so the "don't downgrade a promoted type" guard compares the wrong key, never fires, and the generic `Quest` from the SCRO beats the specific `TES4_MS14Script` promoted from the body. | `field or property QuestDone not found` / `field or property GoHomeRythe not found` — a `Quest`-typed property with a body calling quest-script members on it. |
| **Always pass `-nocache` to `papyrus.exe compile`.** Its cache keys on the *source* only, not the output path: an unchanged `.psc` is treated as already compiled, so it **exits 0 and writes no `.pex` at all**. Static scripts whose text never varies between runs (`TES4_ShowBarterMenu`, `TES4_ShowTrainingMenu`, `TES4Polyfill`) hit this every time. | Reported as a bare `exit code 0` "failure" with no error text, and the object the script is attached to silently does nothing in-game. |

### Quest scripts: gate the GameMode body on `IsRunning()`

In TES4 a **quest script**'s `begin gamemode` block only executes *while the quest is
running*, so its body routinely assumes that. Skyrim raises `OnInit` on the quest
object whether or not the quest ever started, and **`SetStage` on a stopped quest
STARTS it** — so an ungated body silently auto-starts the quest at load. This is why
"Imperial Dragon Armor" appeared in the journal on a new game: `MQDragonArmorQuestSCRIPT`
runs `if gamedayspassed >= armorFinishDay: setstage MQDragonArmor 20`, and at day 1
vs. an unset `armorFinishDay` of 0 that is immediately true.

The converter now wraps the OnUpdate body of any `extends Quest` script in
`If (!IsRunning()) … Return`, re-arming the poll while stopped so it resumes on its own
once the quest legitimately starts (211 quest scripts affected).

### <a id="batch-compilation"></a>Batch compilation, and why a failure is quarantined

**Code:** `papyrus_compile.py`.

`papyrus.exe` parses the ~3,000 Skyrim headers once **per invocation**, so
compiling per file paid that cost 15,961 times — ~82 ms each, about 22 minutes
of serial CPU, which is what a 4-core machine actually experiences. Batch mode
is ~2.4 ms/script marginal: the whole plugin in ~40 s in a single process, with
no dependence on core count at all.

The catch, and why this is not a plain swap: **the compiler ABORTS the run on
the first bad file and writes NO `.pex` at all** (measured: 1 broken script of
201 → 0 `.pex`). So a failing file must be quarantined and the batch retried.
Scanner and parser errors surface one file at a time; checker errors surface
for every bad file at once. Either way each error line names its file, so the
quarantine set grows by at least one entry per pass and the loop terminates
(capped at `_MAX_BATCH_RETRIES`).

A quarantined file has to leave the input directory, so once anything fails the
batch runs against a **staging copy**, built once and then maintained
incrementally — re-copying ~16k scripts on every retry costs far more than the
compile, and each retry only ever removes files.

Quarantined scripts are then re-checked **individually**, because a file is
frequently dragged into a batch failure by a *dependency's* error and compiles
perfectly well alone. Only a batch that cannot name any new failing file gives
up and falls back to the per-file path.

### <a id="operator-table"></a>The lexer operator table is longest-first

`lexer._OPERATORS` is scanned in order and the first prefix match wins, so a
two-character operator MUST precede its one-character prefix:

| operator | must beat | or else |
|---|---|---|
| `<>` (TES4 inequality) | `<` | `x <> 5` lexes `x < >` — not an expression |
| `->` (TES3 member) | `-` | `player->GetPos` lexes `player - >` |

`:=` is not TES4 at all, but costs nothing to recognise and keeps a mis-typed
script from lexing as two tokens that silently reparse.

**`->` is TES3's explicit-reference operator and means exactly what TES4 spells
`.`** — OpenMW's scanner lexes it as `S_ref` (`scanner.cpp:524-538`) and
`exprparser.cpp:475-485` consumes `S_ref` and `S_member` identically. So
`_OPERATOR_ALIASES` rewrites the token text to `.` at lex time and every
`Member` path downstream is untouched; no parser or emitter knows two
spellings.

Measured: 8,164 uses across 1,508 of TR_Mainland's 3,569 scripts, which failed
with "invalid right operand in infix expression" before the token existed.
**Zero** occurrences in Oblivion.esm's scripts, and no `- >` (spaced) anywhere
in either corpus, so the longest-first match is unambiguous.

### <a id="vanilla-headers"></a>Where the vanilla headers come from

The CK ships the vanilla `.psc` sources in one of two loose layouts —
`Data/Source/Scripts` (modern) or `Data/Scripts/Source` — or not at all, as
just `Data/Scripts.zip` on a fresh install. That archive is unpacked in place
into `Data/Source/Scripts`, which is also where the loose search looks first.
Without these headers nothing compiles: they carry the native type definitions.

An override plugin additionally needs its **masters'** converted sources on the
header path. Its scripts declare properties typed as the master's converted
scripts (`TES4_NQ16Script Property …`) because the record they name carries
that master's SCRI, and those `.psc` live in the master's own output — 198 of
Translation.esp's scripts fail with "undefined type" without them. They are
headers only; the master's own run compiles and ships the `.pex`.

<a id="headers-in-mo2"></a>**With Mod Organizer 2 (2027-01-01).** Users reported that TESRACT can't find Skyrim's scripts with MO2. Both lookups
(vanilla's and SKSE's) read only the game's real Data folder, and MO2 never puts anything there: SKSE's sources installed
as a mod stay in `mods/<name>/Scripts/Source`, what the Creation Kit unpacks when MO2 starts it lands in Overwrite, and a
mod list with its own copy of Skyrim has them in that copy. Dependencies said "Missing" and the Scripts step was held.
`papyrus_compile._header_roots` now goes on, after Data, to Overwrite, the profile's switched-on mods (the winner first)
and the Data folder of the game MO2 starts. It asks MO2 whatever "Install with" says, since that is only how converted mods
are installed. A folder counts only with three files of the set (`_VANILLA_MARKS`, `_SKSE_MARKS`): a mod may ship one
edited `Debug.psc` or `UI.psc`. The setup `mo2_scripts` of `gui_setups` shows it in the window.

<a id="the-last-header-wins"></a>**The last header folder wins (2026-12-27).** Given one script name in two `-h` folders,
`papyrus.exe` compiles against the last. The folders were passed newest first, so a script a DLC overrides was read from
the oldest master: Broken Steel's `RadioGNRScript` adds `MQ11Clear`, and every quest of `TaleOfTwoWastelands.esm` that sets
it failed on Fallout 3's copy. They now go vanilla, SKSE, masters in load order, the plugin itself.

**The walk is TRANSITIVE, not one level.** `TES4Polyfill` is owned by the
MASTERLESS plugin alone (see the static-script deploy in `pipeline.py`), and
every generated body calls it, so a plugin whose own master is itself a
dependent never sees it. Resolving one level left TR_Mainland
(TR → `Morrowind_ob.esm` → `Oblivion.esm`, and only `Oblivion.esm` is
masterless) with 2,324 scripts failing on `undefined identifier TES4Polyfill`;
walking the whole chain took it from 64 to 850 compiled. Nothing about this is
Morrowind-specific — any plugin two or more levels from the masterless root
hit it.

Order is **nearest master first, then its masters**, so a nearer plugin's
override of a script still wins the `-h` search ahead of the root's copy.
Each master is resolved through `record_dir`, never by joining its name onto
the export root: plugins imported from one mod archive share a folder named
for the MOD, so a plain join misses them.

## The Say fallback line length
<a id="say-line-fallback-duration"></a>

Fallback line length (seconds) a converted `set T to Say topic` assumes when
the topic has no measured audio.  The real value comes from the engine at run
time: TES4Polyfill.SayLine blocks until the INFO's OnBegin fragment reports
the selected line's own length (say_durations, `info:<FID>`), and only falls
back to this when the line has no voice file at all.  See the "Say() timers"
section of docs/commentary/script_convert.md.

<a id="info-length-key"></a>**The per-line key is the low 24 bits under index `00`.**
A TES4 voice file names its INFO as `<quest>_<topic>_<fid>_<n>.mp3`, and the
`<fid>` always carries index `00` (all 19,340 Oblivion, 1,610 Nehrim and 344
Morrowind_ob lines), whatever the plugin's masters. Until 2026-11-17 both
readers (`pipeline._info_fragment_psc` and the NPC-conversation driver) looked
lines up by the full FormID, so in a plugin with masters every line missed and
its Begin fragment reported 0. `SayLine` then charged the topic's longest line:
Socucius Ergalla's 9.82s class-quiz offer (`0103D326`) was charged 21.16s, about
11s of silence before the quiz box. Both now go through
`say_durations.info_seconds`.

## The StartQuest post-pass fails open
<a id="startquest-postpass-fails-open"></a>

`<Quest>.Start()` and a write to a property of that same quest's script.
🛑 If the emitted shape of a `StartQuest` conversion ever changes, this
regex must change with it: a post-pass that silently stops matching
FAILS OPEN -- no error, just the original bug back (measured: renaming
this call once re-clobbered 91 seed writes across 43 scripts).  See
docs/commentary/script_convert.md.

## Journal objective completion

**Code:** `script_convert/objective_completion.py`;
`script_convert/data/parallel_objectives.json`;
`tes4_export/record_types/dialog_misc.py` (`export_QUST`).
**Audit:** `tools/validate/objective_completion_audit.py`.

Oblivion's journal is an append-only log; Skyrim's is a set of objectives each
independently Displayed / Completed. A Displayed-but-not-Completed objective
renders as an open bullet with a live compass marker, so every converted quest
must say which step each stage FINISHES.

That is authored data, not something to infer. Oblivion's journal filter
(`Oblivion.exe` 0x52af40, reached from 0x52adf0 -> the condition evaluator at
0x56a950) walks the quest's subrecords matching `QSDT`/`CNAM` and evaluates
each log entry's OWN CTDA set, displaying the entry only while it passes. The
`ShowFullQuestLog` console command ("Show all log entries for a single quest")
exists precisely because the normal journal shows a subset.

Two idioms express supersession. Censused over the 950 log-entry CTDAs in
Oblivion.esm:

| Condition | Count | Meaning |
|---|---|---|
| `GetStage <quest> < N` | 102 | supersedes at N |
| `GetStageDone <quest> N == 0` | 167 | supersedes at N |

`GetStageDone` names its stage in **param 2**, not in the comparison value.
Only a LATER stage is a supersede: the same function against an EARLIER stage
(112 uses) selects WHICH WORDING to show. MS48 stage 20 is the worked example
— two entries on `GetStageDone MS48 10`, one `== 0` and one `== 1`, choosing
between two phrasings of the same step.

Other functions appearing on log entries (79 GetQuestVariable 249x, 84, 309
IsXBox) are not display-supersedes and are ignored.

**The export dropped all of this.** `export_QUST` parsed log-entry CTDAs into
`entry['ctdas']` and then emitted only Flags/Text/ResultScript/SCRO — targets
got their conditions written, log entries did not. 950 CTDAs across 71 quests
were silently lost, which is why the data looked absent and the completion
points had to be guessed from quest-target marker gates.

Where no authored gate exists the marker-gate inference remains as fallback:
an objective's step runs while its QSTA markers are live and ends at the first
stage they go dark. That is NOT "complete every lower-numbered objective" —
quests legitimately hold several objectives open at once, guarded by
`tests/test_script_converter.py::TestQuestObjectiveCompletion`.

### Only a CLOSING gate is evidence

A marker gate that never stops being satisfied says nothing about whether a
step finished. Reading it as "still in progress" stranded **617 of 6,312**
objectives (9.8%) across the big 3 — 607 of them because the marker rule
returned nothing and, being an `elif`, never reached the sequential default.
Quests WITH targets had 617 stuck of 4,819; quests WITHOUT targets had **0 of
1,493**, which located the defect.

MS48 is the worked example. Targets 0-3 are bounded (`GetStage >= 10, < 30`)
and complete correctly; Target 4 (SavlianMatiusRef) is `GetStage >= 50` with no
upper bound, so it is live at 50/60/70/80/90/200 and objectives 50-90 hung
forever — the reported bug.

`_target_closes` therefore counts a gate as evidence only when it can stop
being satisfied: a `GetStage` comparison with a closing edge (`==`, `<`, `<=`),
or ANY `GetStageDone` test. **GetStageDone must count.** 316 of 2,724 targets
are not purely GetStage-gated (47 GetStageDone only, 169 both, 100 neither),
and `fbmwBMStones`' six Standing Stone rituals are gated purely on
`GetStageDone` with no stage window — order-independent by construction.
Measured over every objective in every export:

| predicate | unchanged | stuck->closes | closes EARLIER | residue |
|---|---:|---:|---:|---:|
| `GetStage` closing op only | 5181 | 498 | **51** | 65 |
| exclude any `GetStageDone` target | 5120 | 501 | **109** | 62 |
| **`GetStageDone` counts as closing** | 5240 | 487 | **3** | 76 |

The 3 remaining early closures were each read against their quest text and are
improvements, not regressions:

| objective | was | now | why |
|---|---:|---:|---|
| `TrainingHeavyArmor` 10 | 30 | 20 | 10 is "go see Pranal"; 20 is Pranal's own request, so 10 is done |
| `fbmwTR09` 60 | 90 | 70 | 60/70 are two ways to extract the same promise; 90 is the alternate "I killed him" ending |
| `fbmwTR09` 70 | 90 | 80 | as 60 — answered by the next step, not by the later duplicate ending |

### Terminal stages are mutually exclusive

TES4 QSDT is `wbBoolEnum` "Complete Quest" — one boolean
(`wbDefinitionsTES4.pas:3212`). TES5's is a flags byte with bit 0 Complete and
bit 1 **Fail** (`wbDefinitionsTES5.pas:8811`): Bethesda added failure in
Skyrim, and Oblivion.esm contains **zero** QSDT values of 2 or 3. Success and
failure endings are the same bit, and **374 of 1,130 quests (33%) have 2+
ending stages** — SE44 stage 200 "Ahjazda rewarded me" beside 201 "Ahjazda is
dead". A sequential rule would close 200 with 201 in **572** cases, so
`_terminal_stages` excludes any flagged stage from ever being superseded.

Failure is therefore NOT inferable. The only signals are prose (39 of 2,338
Oblivion log entries match a failure vocabulary; just 17 of those also carry
the flag) and the stage-band convention, which **SE38 inverts** (190 failure,
200 success). Both are heuristics and are not used. `CompleteAllObjectives()`
on the flag settles endings dynamically instead.

### The runtime sweep

76 objectives across 19 quests remain unresolvable statically. Static analysis
cannot know which branch a player walked, but the running game can, so the
generated fragment asks it: an objective still Displayed and not Completed is
one the player saw and has moved past. A branch never taken was never
Displayed, so it is left alone — which is exactly "mark it only if it is
already in the player's journal".

Scored against the 76, hand-classified by reading all 19 quests:

| approximation | correct | wrong |
|---|---:|---:|
| blind sequential fallback | 33 | 43 |
| "run of >=3 unclosed => parallel" | ~48 | ~28 |
| **runtime displayed-and-incomplete sweep** | **61** | **15** |

The 15 are genuinely concurrent tasks — MQ11's six city gates, TGDirections'
four fences, ND02's four relics, SE13's obelisks — listed in
`parallel_objectives.json` and exempted from the sweep. A quest absent from
that table is swept normally; a miss leaves an objective open, which is the
pre-existing behaviour rather than a wrongly-ticked one.

**An order-independence probe over the 10,353 `setstage` callers does NOT
separate parallel from linear**: MS48 is linear yet has 14 ungated callers,
because dialogue-driven stages are ungated in linear quests too. The parallel
table is hand-read, not derived.

**The residue is a biased sample** — it holds only what the rules give up on,
so it can never reveal an objective the rules close WRONGLY. That is why
`objective_completion_audit.py --against` sweeps all 6,338 objectives; it is
what caught the 51 and the 109 above, neither of which appears in the residue.

## <a id="property-names-go-through-safe-property-name"></a>Every property name goes through `safe_property_name`

**Code:** `script_convert/constants.py`, `script_convert/converter.py`,
`script_convert/pipeline.py`, `tes5_import/dialogue/quest.py`

`safe_property_name` (and `sanitize_name` / `record_type_to_papyrus` beside it)
are the cross-package spelling contract for Papyrus identifiers. They carry no
leading underscore precisely because `tes5_import` imports them across the
package boundary -- 66 call sites in 13 files.

The rule is that a name reaches Papyrus through this function on **every** path,
because the same identifier must be spelled identically in the declaration, in
the body, and in the VMAD key. Three separate bugs came from one path skipping
it:

**Quest refs in the body.** An Oblivion quest EditorID can collide with a Skyrim
script name (`MS14`). Emitting it raw left the body calling `MS14.SetStage()`
while the declaration said `myMS14`; the CK then reads `MS14` as the TYPE and
fails with "cannot call the member function SetStage ... on a type".

**Sequence-counter conditions.** TES4 allows names Papyrus reserves (`endstate`,
`MS40`), so a raw variable name in a generated condition is a parser error.

**SCRO property keys.** Keying on the raw EditorID created a SECOND entry for any
renamed EditorID: the generic `Quest` from the SCRO and the specific
`TES4_MS14Script` from `_convert_ref` lived under different keys, so the
type-downgrade guard never fired and the generic one won the declaration --
leaving the body calling `myMS14.QuestDone` on a plain `Quest` ("field or
property QuestDone not found"). The key must be the Papyrus-SAFE name, which is
what `_convert_ref` stores and what `_collect_scro_properties` writes into the
VMAD.

A type already upgraded by `_convert_ref` (`Quest` -> `TES4_FGQuestTrack`) must
not be downgraded: `_preload_stage_scro_refs` runs once per stage and would
otherwise reset types promoted when an earlier stage's result script accessed
cross-script variables.

## Not every INFO needs a fragment — the dialogue stutter
<a id="info-fragment-stutter"></a>

**Code:** `script_convert/pipeline.py:info_needs_fragment`

🛑 **`info_needs_fragment` is the single source of truth.** The fragment
EMITTER (`_info_batch`) and the VMAD WRITER (`tes5_import.dialogue.converter`)
must agree exactly: a VMAD flag bit with no function behind it makes the engine
bind a missing function, and a `.pex` nothing attaches is dead weight. Both
call it.

### Why not always — the stutter fix

**Not confirmed to cure the stutter.** As of 2026-09-25 the user reports that
no fix aimed at the stutter when a scripted line starts has ever worked; its
cause is still unknown. The size and binding cost below are measured and
worth keeping regardless.

Every INFO used to get one, so the plugin shipped **19,278 per-INFO `.pex`
files** against vanilla Skyrim's ~5,500 — 100% of INFOs carrying a fragment
where vanilla carries one on **17.6%**, and **141 bytes of VMAD per INFO**
against vanilla's 14.

That cost falls **on the line-selection path**: when the engine picks a
dialogue line it must bind that INFO's fragment — load the `.pex`, link it,
resolve its properties — *before* anything is spoken. This matches every
symptom the other theories could not:

- it fires on plain NPC activation (no script of ours runs, but the greeting's
  fragment is still bound);
- it happens even when the voice file is **missing**, because binding precedes
  playback;
- it warms up on repeat, because a bound script stays loaded;
- consecutive lines reusing an already-loaded fragment do not stutter.

**54% of the fragments (10,417) contained nothing but the LineBegan/LineEnded
timing calls.** Those matter only for a topic a converted SCRIPT drives through
`TES4Polyfill.SayLine`, which blocks until `OnBegin` reports the line started.
A line the PLAYER picks never goes through SayLine, so its timing-only fragment
was pure per-line cost with no behaviour attached.

So a fragment is emitted only when it actually does something: the INFO has a
TES4 result script to run; it reveals AddTopic unlock globals; it opens a
service (barter/training) menu; or its topic is script-driven, so SayLine needs
the Begin/End hooks.

<a id="sayto-comma"></a>**`SayTo Target, Topic` counts too (2026-11-28).** TES4 allows a comma after SayTo's
target, and the scanner (`pipeline._TES4_SAY_RE`) only accepted a space, so such topics were not script-driven
and their result-less lines got no hooks. SayLine then never saw them begin and returned 0. Sheogorath's three
SE11 farewells (`set Timer to Sayto SESheogorathREF, SE11SheogorathFarewell1`) broke on this: line 1 played with
a 0 timer, lines 2 and 3 were asked over it and refused, and line 3's result (`SE11SheogorathTransform`) never
ran, so SE11 10 never came (run si_19a, twice). Oblivion.esm: 267 -> 276 topics, none lost (the three farewells,
ChargenTaunt2, FGD02Insults, MS18OdiilTalk01-04).

### <a id="poll-interval"></a>The OnUpdate poll interval

**Code:** `script_convert/poll_interval.py`, read by `assemble.poll`,
`assemble.lifecycle` and the `GetSecondsPassed` constant in `resolve_name`.

An authored quest delay wins. FNV writes one per quest
([export](tes4_export_falloutnv.md#quest-delay)); the pipeline maps each
quest's SCRI to it and `_scpt_batch` seeds `ScriptContext.quest_delay` before
`convert_standalone`, so the OnUpdate re-arm and the `OnInit` start both use
it. Values below 0.1 s floor at 0.1: `RegisterForSingleUpdate(0.01)` is every
frame, which is what 0.1 already delivers under load. The canteen quest's 300 s
delay is the fix for the sip message that fired every 0.5 s.

Without an authored delay the interval is content-driven: 0.1 s for a script
that reads `GetSecondsPassed`, 0.15 s for a Say timer, 0.25 s for any other
timer, else 0.5 s. The 0.15 s figure has history: 0.1 s was tried for Say
timers and measurably LENGTHENED the gaps between lines, so 0.25 s shipped.
That measurement was taken when every SayLine also blocked on
`Utility.Wait(0.05)` for its claim handshake and `Utility.Wait(0.25)` after
any busy wait, and when fragments blocked the dispatch path; the VM was
saturated by the Say path itself and extra poll passes queued behind it. All
three are gone, so 0.15 s buys back most of the tick latency without returning
to the 0.1 s measured as too aggressive.

#### <a id="an-effect-that-counts-its-frames"></a>An effect that counts its frames (2026-12-22)

TES4 ran `ScriptEffectUpdate` every frame, and a script can count those frames: Nehrim's MQ08 staff
(`MQ08ZauberBarateon02Script`) does `Set counter to ( counter + 1 )` and kills Merzul at `counter > 10`, a third of a
second into an effect that lasts 3. Polled at 0.5 s the eleventh pass is due at 5.5 s, after the effect is gone: Merzul
cried out, lived, and beat Barateon down instead, so stage 140 never came. A block that adds 1 to its own variable on
every pass now polls at 0.1 s, the fastest cadence, and gets there in 1.1 s. Two scripts do it, both in that scene
(Acorias's death and Merzul's); none in Oblivion, Knights, FO3 or FNV, whose counters are globals behind an `if`.

### <a id="fnv-showmessage-menus"></a>FNV `ShowMessage <MESG>` + `GetButtonPressed` is the button-menu idiom

**Code:** `message_menus.button_messages`, `commands_falloutnv.show_message`,
`converter._mesg_for_show`.

Oblivion's choice menu is `MessageBox "text" "A" "B"` polled by
`GetButtonPressed`; FO3/FNV write `ShowMessage <MESG>` against an authored
MESG whose `Button[i].Text` rows are the choices, polled by the same
`GetButtonPressed`. The plan only knew `messagebox` lines, so an FNV script
that shows a buttoned MESG had no plan entry and its `GetButtonPressed` fell
to the dead `-1` — `VCG01SCRIPT`'s `bChooseSex` block (stage 17,
`VCG01ChooseSexMessage`: Mister / Ma'am) could never leave `nButton == -1`.
(That block is dead in vanilla FNV too — nothing sets stage 17 — but the idiom
is FNV's standard menu.)

An authored MESG with buttons that a script names in `ShowMessage` now enters
the plan under the MESG's own EDID with text None; `create_message_menu_records`
skips those (the record is converted by `convert_MESG`), the converter emits
`TES4_MsgButton = TES4_ShowMsg(<MESG>)` at the site, and `GetButtonPressed`
becomes the consume-once `TES4_TakeMsgButton()` exactly as for Oblivion. A
MESG without buttons keeps the row's plain `Show()`.

**The prompt to press the VATS key is not shown** (`CrossRefGraph.vats_messages`: a MESG whose text holds
`&sUActnVats;`, which is `CGTutorialVATS` in both games). Converted games have no VATS, so the tutorial scripts' wait for
`bVATSOpened` never ended and "press V" popped up in every fight. Only the prompt is left out; texts that describe
VATS (perks, loading screens, the help pages) are unchanged.

### <a id="furniture-use"></a>`IsCurrentFurnitureRef` / `IsCurrentFurnitureObj` read SKSE's GetFurnitureReference

Both were dead `0`s. Skyrim's vanilla `GetSitState()` knows no reference,
but SKSE (a required install) adds `Actor.GetFurnitureReference()`, so the
rows call `TES4Polyfill.IsCurrentFurnitureRef(actor, ref)` /
`IsCurrentFurnitureObj(actor, base)`. FNV's `VCG01DocMitchellCouchTriggerSCRIPT`
gates its `SetObjectiveCompleted VCG01 40` ("Sit down on the couch") on
`player.IsCurrentFurnitureRef DocMitchellCouchREF`, so the objective could
never complete. Its follow-up, `DocMitchellREF.StartConversation Player`,
still converts to a `Say(GREETING)` bark; the psych test then needs the
player to talk to Doc, since Skyrim has no scripted "open dialogue" call.

### <a id="fnv-objective-commands"></a>FO3/FNV objective commands

FNV drives the journal through objectives rather than log entries
([export](tes4_export_falloutnv.md#objectives)). Sites in FalloutNV.esm:

| Command | Sites (SCPT / INFO / QUST) | Papyrus |
|---|---|---|
| `SetObjectiveDisplayed Q idx [0/1]` | 49 / 372 / 213 | `Q.SetObjectiveDisplayed(idx, flag)` |
| `SetObjectiveCompleted Q idx [0/1]` | 21 / 522 / 177 | `Q.SetObjectiveCompleted(idx, flag)` |
| `SetObjectiveFailed Q idx [0/1]` | 0 | `Q.SetObjectiveFailed(idx, flag)` |
| `GetObjectiveDisplayed Q idx` | 557 / 325 / 41 | `Q.IsObjectiveDisplayed(idx)` |
| `GetObjectiveCompleted Q idx` | 551 / 346 / 40 | `Q.IsObjectiveCompleted(idx)` |

The flag argument defaults to 1, as in the GECK. `abForce` is left false: the
CK wiki defines it as re-showing an objective that was displayed before, which
FNV's call does not do. `SetQuestDelay Q secs` kicks one
`RegisterForSingleUpdate`, the same one-shot `set X.fQuestDelayTime` gets.

A quest with authored objectives gets no synthesized `SetObjectiveDisplayed(stage)`
in its stage fragments: the objective indices are not stage indices, and the
authored scripts already display them.

### <a id="showing-an-objective-starts-its-quest"></a>Showing an objective starts its quest

**Code:** `commands_falloutnv._start_for_objective`. 2026-12-27.

In Fallout, displaying an objective of a quest that is not completed also enables the quest (fnv_decomp
`BGSQuestObjective::SetState` 0x005ec5d0: `powner->SetEnabled(true)`). Skyrim's `SetObjectiveDisplayed` does nothing on a
stopped quest, and a later start clears its objectives. Sunny's "couple ingredients" line shows VCG03's objective 10 and
only then sets its stage 10: the objective never appeared, and VCG03SCRIPT, which waits for it, never moved on. So the
converted call first starts a quest that neither runs nor is completed, through its `TES4Start` when it has a script.

### <a id="fnv-unknown-objective-index"></a>Indices the quest never authored

FNV scripts call objective indices their own quest does not define.
`nVPrimmDeputyConv` authors ten -- 10, 15, 20, 21, 22, 25, 30, 34, 36, 37 --
and `PrimmDeputyQuestScript` polls `IsObjectiveDisplayed(31)`. The index is
absent from FalloutNV.esm, so this is authored dead code, not a conversion
dropout: Fallout ignored the call, while Skyrim logs `unknown quest objective
N` for every one. In a 2026-09-15 session that single call site produced 1,671
of 13,795 Papyrus errors, because it sits in a GameMode poll.

`quest_objective_indices()` maps quest EditorID -> authored QOBJ indices and
`quest_native` drops a call naming an index outside that set, emitting `;NE:`.

Keyed on the quest the call NAMES, never the script's own: of 6,625 objective
calls in FalloutNV.esm, 5,889 target a different quest. The guard needs a
literal index (6,625 of 6,627 are; the 2 variables pass through) and stays
silent for a quest that authors no objectives at all, so a quest whose
objectives this pipeline has not converted is never second-guessed.

## <a id="script-output-dir"></a>The script output directory: wiped, static scripts by ownership

**Code:** `script_convert/context_setup.py`, called from `pipeline.build_script_context`.

### <a id="wipe-output-dir"></a>Start from an empty directory

Which scripts the conversion produces changes with the plan and with the
source records, and nothing used to delete the ones that stopped being
generated, so they SURVIVED in `output/` and kept being attached. Measured:
scoping speaker-kind Say-timer owners stopped generating 10,268 bogus INFO
fragments, but the stale `.psc`/`.pex` stayed on disk, so Uriel Septim's
GREETING went on binding a fragment that cast him to two scripts he does not
carry: the line kept its subtitle on screen and never advanced to its
remaining two responses. Wiping is the honest form of the guarantee. Every
alternative (prefix lists, mtime "written this run" checks) needs a growing
set of exceptions for the static scripts deployed alongside the generated
ones, and each exception is another way to keep a stale file. After a wipe,
anything present IS something this run produced. Both source and compiled
output are cleared: a stale `.pex` is worse than a stale `.psc`, because the VM
loads it whether or not the source is still there.

**A shared folder is cleared per plugin.** An imported mod's plugins all
convert into one `output/<Mod>/scripts/`, so the whole-folder wipe let each
plugin's run delete every sibling's `.psc`/`.pex`: converting Morrowind_ob.esp
after Morrowind_ob.esm left only the ESP's scripts, and its pack shipped them
alone. Each run now writes `scripts/<plugin>.owned.txt`, the names `write_psc`
and the static-script deploy wrote (workers return theirs in `stats['written']`).
When another plugin's list is present, a rebuild removes only the names on its
own list that no sibling also claims, the static-script purge skips a copy a
sibling owns, and `papyrus_compile` compiles only the plugin's own list. With no
sibling list the folder is wiped whole, as before, which also clears an older
build's leftovers once. A name two plugins both write is reported; the one
converted last wins, as `Data\Scripts` would resolve it.
(`script_convert/ownership.py`)

<a id="departed-owners"></a>**A departed member's list is dropped.** A list
outlives its plugin: after a patch was deleted from an imported mod folder its
list kept protecting the scripts it once wrote, among them an old
`TES4Polyfill`, whose two-argument `LineBegan` then broke thousands of fragment
compiles against the master's new three-argument calls (issue #84). Before a
plugin's scripts are cleared, every list in its folder whose owner is no longer
a live member of the same registered mod is deleted, with the scripts only it
claimed. A member is gone when it is unregistered, or when it was imported from
a folder that is still on disk and no longer holds it
(`source_registry.removed_from_folder`). An archive import or an unreachable
folder keeps every member, because nothing then says the plugin was removed.
A plugin from a game Data folder belongs to no registered mod and is never judged.

A directory another process holds open (an Explorer window or a shell sitting
in `scripts/source`) empties but cannot be removed: Windows refuses the final
`rmdir` with WinError 32. The wipe keeps that empty directory rather than
aborting the stage, because the guarantee is about files, and every file in it
is already gone. Any other failure still raises.

### <a id="bounds-cache-schema"></a>The mesh-bounds cache must be current

A cache from before the HELD bit existed loads fine and answers 0 for every
mesh, so the release silently vanishes from every converted script. The
scripts stage cannot rebuild it (`--scripts-only` runs with no mesh scan), so
it warns instead of emitting quietly wrong scripts: breakaway/trap havok
releases are not emitted and planks and traps hang instead of falling until
the import or meshes step rebuilds the cache.

### <a id="static-scripts-ownership"></a>Static scripts belong to the masterless plugin

TES4Polyfill and the shared service-menu fragments are plugin-independent:
TES4Polyfill is Hidden with none but Global functions, and the two service
fragments are stateless TopicInfos. A dependent plugin shipping its own copy
just duplicates the master's `.psc`/`.pex` under the same script name, and
whichever loads last wins. Dependents still CALL them: the generated bodies
reference `TES4Polyfill.*` and INFO VMADs name the service fragments, both of
which resolve to the master's shipped copy (`phase_compile` puts every
master's source dir on the `-h` header path). Copies an older, pre-skip build
left in a dependent's output are removed: the stale `.psc` shadows the
master's fresh copy on the compile header path (Translation.esp's Aug-1
TES4Polyfill had no ReleaseBreakaway, so every script calling it failed to
compile), and the stale `.pex` ships under the same script name as the
master's.

### <a id="stale-master-static-scripts"></a>A dependent refuses a root with stale static scripts

**Code:** `papyrus_compile._root_statics_current`.

A user who converted Oblivion.esm with an older build, updated the converter,
and then converted only The Lost Spires.esp got ~190 compile failures: the
ESP's generated bodies call the current statics (`LineBegan` with its third
`aiInfo` argument, `TES4_Attributes`, `TES4_Chargen`), but the header path
held the master's old copies. Compiling the dependent against the converter's
own `static_scripts/` would not be enough: in game the master's old
`TES4Polyfill.pex` still answers the call and Papyrus rejects the argument
count. So before compiling a dependent, the compile phase compares the
masterless root's `scripts/source/` copies against `static_scripts/`. If any
differ or are missing, it compiles nothing, fails the stage, and prints the
command that fixes it: `python convert.py -f <root> --scripts-only`. The
dependent's stage never writes into another plugin's output.

### <a id="export-papyrus"></a>Ready-made Papyrus from the export

An exporter whose source game has no TES4 script text writes Papyrus itself,
into its export folder's `papyrus/` subfolder: Redguard's exporter translates
SOUP bytecode there and copies its engine (`tes4_export/redguard_engine/`)
beside it ([Redguard scripts](tes4_export_redguard.md#scripts)). The scripts
stage copies that folder into the plugin's `scripts/source/` as written
(`deploy_export_papyrus`) and lists the names as the plugin's own, so the
compile phase builds them with the rest. The engine stays out of
`static_scripts/`, which every masterless plugin ships.

Such an exporter attaches its scripts with `Papyrus.Script` and
`Papyrus.Prop[i].Name/Type/Value` keys, which the import packs as VMAD
(`object_scripts.authored_vmad`). An item's effect may carry them too
(`Effect[i].Papyrus.*`): the import then writes that effect as its own
Script-archetype MGEF, fire and forget on self, carrying the script as an
ActiveMagicEffect (`magic_variants.authored_effect`), since Skyrim keeps an
effect's script on the MGEF.

## <a id="missing-operand-halts"></a>An expression missing an operand halts the script

**Code:** `tes4/parser.py` (`_parse_primary` returns `nodes.Missing`),
`emit/script.py` (`_halt`), `assemble.halt_guards`; tests in
`tests/test_script_missing_operand.py`.

The Lost Spires' `TeavsFuneral01Script` has
`if (getCurrentTime >= 23.7 && < 23.8)`. The CS compiled it anyway; its SCDA
holds the postfix stream `GetCurrentTime 23.7 >= 23.8 < &&`, so the stray `<`
applies to everything before it and `&&` gets one operand. We used to emit
`If (... >= 23.7 && <)`, which Papyrus rejects.

What Oblivion.exe does with it (1.2.0.416, Nehrim install, disassembled):

* The postfix evaluator (0x4F3620) checks the stack before every pop. A binary
  operator with one value left raises error 3, STACKUNDERFLOW (0x4F4004 →
  error setter 0x4F3300), and returns 0.0. Nothing is read from an empty slot.
* The `if`/`elseif` handler in `ScriptRunner::ExecuteLine` (0x516EBE) skips
  the block, sees the error, prints "failed to evaluate expression", returns
  false (the rest of the pass does not run) and sets the script's data length
  to 0 (`[Script+0x20]`). `Script::Execute` (0x4FBE00) returns at once for a
  length ≤ 4 unless forced, so the script never runs again. Result scripts run
  forced, so they lose only that pass.

A missing operand always fails evaluation: k binary operators need k+1 values,
so one of the pops finds the stack empty. The parser therefore marks the gap
with `Missing` (a binary operator where an operand should start), and the
emitter replaces any statement whose own expression contains one, or an
`elseif` arm and everything after it, with `TES4_Halted = True` plus the
block's normal `Return`. When a script sets the flag, `halt_guards` declares
it and puts a return at the top of every event, so the poll stops re-arming.
Variables stay readable from other scripts, as in Oblivion. A fragment has no
flag and just returns.

Census across every export (about 40,000 SCPT, INFO and QUST bodies, all
games): this is the only statement with a missing operand.

Known gap: a quest restart (`TES4Start`) re-creates the script instance, so
the flag clears and the script runs again until it reaches the bad line. In
Oblivion the script stayed off until the game exited.

## <a id="quest-fragments"></a>Quest-stage fragment scripts

**Code:** `script_convert/quest_fragments.py` (`quest_fragment_psc`), written by
`pipeline._qust_batch`; SCRO tables in `script_convert/scro_refs.py`.

A fragment is generated for every stage log entry that has journal text
(CNAM) or a result script. Each journal fragment calls
`SetObjectiveDisplayed` / `SetObjectiveCompleted` so the quest appears in the
Skyrim journal; without those calls CNAM text is never visible. A quest with
authored objectives ([FNV](#fnv-objective-commands)) skips them.

### <a id="one-objective-per-stage"></a>One objective per stage index

A stage has ONE objective (index = stage index) no matter how many journal
entries it carried in TES4: MQ01's tutorial stages ship a gamepad text and a
keyboard text, and emitting the objective calls per entry displayed the same
objective twice.

### <a id="complete-flag-ends-the-quest"></a>QSDT 0x01 completes the QUEST, not an objective

TES4 QSDT 0x01 marks the stage that ENDS the quest. TES4 has no fail bit: a
quest's success and failure endings are both flag 0x01, and 89 of Oblivion's
390 quests have several such stages. Nothing may be left hanging as an open
bullet, and which branch the player took cannot be known statically, so the
engine settles it: `CompleteAllObjectives()` closes whatever is still
displayed and leaves the never-shown entries of the skipped branch alone,
then `CompleteQuest()`.

### <a id="property-type-merge"></a>Merging case-variant property names

SCRO-derived properties and body-derived ones can spell one name in two
cases. The merge keeps the first-seen (SCRO-canonical) spelling so it matches
the VMAD binding, and the more specific type: a non-Quest type beats `Quest`,
and `ActorBase` beats ANY reference type, Actor and Actor-derived `TES4_*`
scripts included. Base typing comes from a base-semantics function
(SetEssential base); the VMAD binds that property to a base (NPC_/CREA)
record, and a reference-typed property bound to a base is UNBINDABLE: Papyrus
aborts the whole script's init, the quest never finishes initialising and its
aliases never fill (FGC01Rats: QuillWeave, an NPC_ base, was typed as the
Actor script `TES4_FGC01QuillweaveScript`). The same rule holds in
`scro_refs._add_scro_ref`: an `ActorBase` typing already set is never
overwritten by the SCRO's record type.

`PlaceAtMe` is the same kind of base-semantics call: its argument is always a
base form, so the handler types it `ActorBase` for an NPC_/CREA and the record's
own base type otherwise (`Form` where the map only has the `ObjectReference`
fallback). Nehrim's rat-hole spawners (`NQ00RattenSpawn01-03`) had
`NEHRIM_NQ00Ratte0NScript Property NQRatte0N` — the SCRO gave the CREA its
attached Actor script's type — so every spawn logged "cannot be bound" and
`Cannot place a None object`. A spawned actor also needs the script on its
BASE record; see
[tes5_import_quest.md](tes5_import_quest.md#actor-script-relocation).

<a id="owner-is-a-base"></a>`SetOwnership` and `IsOwner` are a third: TES4
names the owning NPC by its BASE, and `SetActorOwner` / `GetActorOwner` work in
`ActorBase`. An NPC_/CREA operand is typed `ActorBase` and passed as it is
(`commands._owner_is_base`); a placed actor is still read through
`GetActorBase()`. Typed as a reference, the owner bound its one placed
reference and `X.GetActorBase()` compiled, until the same script also named it
in `SetEssential`: the property is then `ActorBase`, which has no
`GetActorBase`, and the script did not compile. A base placed nowhere, or
several times, had no reference to bind at all.
The player is left out: `Player` is an NPC_ record too, but every other command
passes that name as a reference, so its property must stay one.

### <a id="unlock-globals-declared-once"></a>Unlock globals are declared once

The stage-reveal unlock globals are declared from `stage_reveals`. The
converter ALSO registers them, since a script `AddTopic X` emits
`TES4Unlock_X.SetValue(1)`, and a stage whose result script contains that
AddTopic is reached by both paths, so the declared set is seeded into
`property_declarations` or the same name is declared twice ("property with
`TES4Unlock_...` name already exists").

### <a id="quest-property-never-downgrades"></a>A quest property never downgrades to `Quest`

**Code:** `constants.typed_already`, used by `commands.stage`,
`commands.quest_state` and `commands_falloutnv.quest_native`.

The same quest is often reached both as a stage target and as a cross-script
variable owner (`Arena.SetStage 10` beside `Arena.ChorrolMatch`), and the
specific `TES4_<script>` type is what makes the variable read compile.
Overwriting it with the base `Quest` failed every such read ("field or
property ChorrolMatch not found"). A `TES4_XxxScript` extends Quest, so it
still answers Start/Stop/IsRunning and the objective natives. `Quest` is
enough when nothing is known: the SCPT-derived name would be wrong for the
lifecycle calls, since in TES5 the quest's VMAD script is `TES4_QF_<EditorID>`
rather than the SCPT name. The check is case-insensitive: Papyrus is, so
`CharacterGen` and `Charactergen` are ONE property, and an exact-match guard
let a later SetStage overwrite the specific type.

The FNV objective rows first carried `types={0: 'Quest'}`, which registers the
type unconditionally: 345 FalloutNV scripts then failed with "field or
property X not found" on quest-variable reads (`VMS16.nGangerDeathCount`).

## <a id="pr54-obse-commands"></a>Knockout, actor AI, IsActor and IsPlayable

**Code:** `blocks.BLOCK_MAP`, `command_rows` (`isactor`, `setactorsai`,
`toggleactorsai`, `isactorsaioff`), `commands.is_playable`,
`TES4Polyfill.IsPlayable`, `emit/expr._plain_binop`,
`converter._record_property_type`, `tes5_import/base/object_scripts._TES4_REFERENCE_EVENTS`.
Ported from Murray2k6's PR #54 and re-derived against master.

- **OnKnockout → `OnEnterBleedout()`.** Before, the block had no BLOCK_MAP
  entry and was dropped whole: 28 Nehrim blocks, 2 in Morrowind_ob. The
  Erothin beggar's (`STAFFErothinBettlerTorBettlerScript`) is the only thing
  that sets `Next to 1`, so his scene could never continue. OnEnterBleedout
  is an Actor event, so `onknockout` is a reference-only event: that script
  had only GameMode + OnKnockout and stayed on the base NPC_, which never
  receives it. There is no TES4 `OnMurder` mapping: neither the vanilla nor the
  SKSE `Actor.psc` declares an OnMurder event, so an `Event OnMurder` would
  compile and never fire.
- **SetActorsAI → `EnableAI`** (vanilla); ToggleActorsAI / IsActorsAIOff read
  SKSE `IsAIEnabled`. SetActorsAI was a `;NE:` no-op: 62 Nehrim calls, 2
  Oblivion (SE13 allies, SE14 Voice of Sheogorath).
- **IsActor → `((ref as Actor) != None)`.** It read as 0, which made Oblivion's
  Sanguine Rose, Hermaeus Mora soul spell and Skull of Corruption conditions
  `0 == 1`: their effect never fired.
- **IsPlayable / IsPlayable2 → `TES4Polyfill.IsPlayable`**, SKSE
  `Form.IsPlayable` on the base form (TES4 also accepted a placed reference).
  No header overlay is needed: the compiler searches the LAST `-h` first, so
  SKSE's `Form.psc` shadows vanilla's (see [vanilla headers](#vanilla-headers)).
- **Bool arithmetic.** Measured with the compiler: `Int + Bool`, `Bool - 1` and
  `Bool * 2.5` compile; `Bool + Bool` ("infix operator `+` not support type
  Bool") and `x += Bool` do not. Only two Bool operands are cast, so no
  compiling output changed.
- **Effect subjects.** In an ActiveMagicEffect, `Self` is the effect:
  `SetDestroyed` (now `OBJREF`) and bare `PlayGroup` act on `GetTargetActor()`.
  Both emitted `Self` and failed to compile.
- **Leading-digit owners.** `FlightQuest.X` for record `1FlightQuest` resolved
  the property's script class by the stripped name and missed, typing it
  `Quest`; `_owning_scripts`, `_dangling_cross_script_target` and the property
  type now resolve through `resolve_property_formid`/the canonical EditorID.

Blast radius on the rebuild: Oblivion 6 scripts (the three artifact spells,
SE13Ally, SE13KnightOfOrder, SE14VoiceofSheogorathSpell), no CharacterGen or
MQ script; Nehrim's arena fighters, the beggar and the IsPlayable2 line in
AAGeneralUpdateQuest; Morrowind_ob 2 OnKnockout scripts. Everything compiles.

### <a id="a-scripted-activation-runs-the-door-script"></a>A scripted activation runs the door's script

**Code:** `commands.py::activate`, `assemble.py::door_preamble`, `TES4Polyfill.ActivateScripted`,
`owned_records.py::create_scripted_use_formlist`. NOT yet confirmed in game by the user (found by the
headless main-quest run 29e, 2026-11-13).

`MankarCamoranScript` ends his Dagon Shrine speech with `MQ06ParadisePortalRef.activate MankarCamoranRef 1`:
the trailing 1 runs the portal's OnActivate block, which opens it and sets MQ06 49 and 50. The portal's
base is a DOOR, and a converted door script starts with the "an NPC opening a door does not run the
door's script" preamble, which took this call for a walk-through and returned; the portal stayed at its
script stage 0. A scripted `Activate ref 1` with a named target now goes through
`TES4Polyfill.ActivateScripted`, which lists the target in the `TES4ScriptedUses` FormList before
activating it; the preamble runs the block (and unlists the door) when it finds itself listed.

### <a id="an-npc-that-used-a-scripted-object-re-evaluates"></a>An NPC that used a scripted object re-evaluates its packages

**Code:** `assemble.py::user_rethinks`. NOT yet confirmed in game by the user (found by the headless
main-quest runs 27c / 27g / 28l, 2026-11-13).

Baurus's `MQ05BaurusOpenSewerDoor` is a UseItemAt on the sewer gate wheel, conditioned on the wheel
script's `opened == 0`. In 3 of 12 runs he stood at the wheel for good: the wheel's `opened` was 1 (its
OnActivate had run for him), so the package was no longer valid, but he was still on it, and a console
`evp` moved him on at once. Oblivion's UseItemAt ends on the activation. Skyrim's Activate procedure on
an object whose script takes the activation (the converted script blocks the default activation) does
not reliably end, and nothing else re-picks the package. A converted OnActivate that consumes the
activation now ends with `EvaluatePackage()` on a non-player activator.

### <a id="onpackagedone-repeats-while-the-package-stays"></a>OnPackageDone repeats while the finished package stays picked

**Code:** `script_convert/package_done.py`, `cross_ref.py` (`once_per_day_packs`). Found by the headless
Shivering Isles run si_5b, 2026-11-26; NOT yet confirmed in game.

Oblivion fires OnPackageDone when a package completes, then clears the completed state and picks again
(fnv_decomp `lowprocess.cpp` around the 0x400 event, `packagelist.cpp` `GetPackageForActor`). A package
that is still valid is picked again, and a Travel or Escort already at its goal completes again at once,
so the block runs on every AI update while the package stays valid. Authors rely on that: 37 of the 174
OnPackageDone blocks in Oblivion.esm test a condition that only comes true after arrival and otherwise
`return` (Grommok waits for the room-one talk to end before he moves to chamber two; Glarthir waits until
the player is not looking; the Kvatch captain checks his distance to a marker).

Skyrim fires `OnPackageEnd` once. The finished Travel stays the current package: `evp` does not re-run
it, and an actor pushed off the goal does not walk back. So a block that returned on that one call never
ran again, and Grommok stood at the chamber-one exit for good.

TES4 `begin OnPackageEnd` is the same completion event (0x400, xOBSE `GameAPI.h`) as OnPackageDone;
counting both, Oblivion.esm has 307 blocks, 86 of them conditional on a package that is not Once Per Day.

A block on a TES4 Travel or Escort that is not Once Per Day (which ends the package for the day in
Oblivion) and whose body is only condition tests now runs as `TES4_OnPackageDoneBody`; `OnPackageEnd`
calls it, then calls it again every 0.1 s while the actor is alive and still on that package. Only one
such loop runs per script (`TES4_DoneLoop`): Skyrim can send `OnPackageEnd` for one package thousands of
times (SE03 run si_7b: 3,061 queued events for Grommok's leg package), and a loop per event starved the
VM until the Gnarl's poll ran once every 20-40 s instead of every 0.65 s. A later event for the package
already repeating runs the body once; a loop ends when another package takes it over. An
unconditional body did all its work on the first run, and repeating it would only re-send work such as
a `SetStage` (each converted SetStage re-checks the quest's aliases, where Oblivion's repeat of a done
stage did nothing). Other package types redo their work before they complete again in Oblivion, so
their blocks still run once.

<a id="a-keep-copy-ends-as-its-original"></a>
### A keep copy ends as its original

**Code:** `script_convert/package_done.py` (`original_of_copy`), `tes5_import/packages/keep_current.py`
(`_write_kept_list`), `tes5_import/packages/moved_at_end.py` (`end_block_packages`).

An actor whose package stops holding on the way goes on with its
[keep copy](tes5_import_package.md#an-actor-keeps-its-package), so the package that finishes is the copy, and
`akOldPackage == <original>` was false: the end block never ran. Shivering Isles SE03A, chamber two (2026-12-21):
Grommok's `SE03GrommokActionChamber2Mania` holds while `SE03A.Keys == 1`, and Syndelius sets 2 when he reaches the keys.
Grommok then arrived 36 from his mark on the copy, his `OnPackageEnd` did not start the talk that leads to stage 20, and
the quest stood still (3 of 3). It passed only when he arrived before Syndelius (the old "Keys pick window").

The importer writes the FormList `TES4KeptPackages`: each kept package a script's end block names, then its copy. A
converted `OnPackageEnd` with a named block looks the finished package up and, at an odd index, takes the entry before
it. The repeat loop goes on comparing `GetCurrentPackage()` with the package that ran.

Not covered: `GetIsCurrentPackage <original>`, in scripts and in conditions, is false while the copy runs.

<a id="an-end-block-drops-its-package-before-it-moves-the-actor"></a>
### An end block drops its package before it moves the actor

**Code:** `script_convert/package_done.py` (`move_off_package`), `TES4Polyfill.MoveOffPackage`.

Grommok's `OnPackageEnd SE03GrommokChamber2Done` clears the package's own condition (`Set SE03A.PackGromExit to 0`) and
then runs `Moveto Chamber3GrommokStarts`. Oblivion runs the whole block in one frame, so the package is gone when he
lands. In Skyrim the finished Travel stays current until the actor's next AI update, and the move did not hold: replayed 6 of 6
on a kept game (2026-12-21, his cell not attached), the block ran and he ended at chamber two's exit. Sampled every
30 ms he was never seen on the mark, so the Travel undoes the move; he does not land and walk back. `SE03AScript` opens
the gate to chamber three only when a poll finds him within 200 of the mark. With the package dropped first he stood on
the mark 5 of 5. Why most earlier runs passed was not measured.

A converted end block therefore moves its own actor with `MoveOffPackage`: `EvaluateNow` drops the package (the
`EvaluatePackage` is what matters: with its wait cut to nothing the move still held 55 of 55), then the move is looked at
three times, 0.1 s apart, and repeated while the actor is back on the spot he was moved from (at most 60 s). The look
is there because the drop alone missed once: run c2, an unbroken chain, ended with the block run and Grommok on chamber
two's exit. From the checkpoint it never repeated (26 of 26 runs of the case, 270 replays), so what undid that one is not
known; a repeat is logged as `TES4 MoveOffPackage: ... was put back` (Papyrus trace). The anchor of `TES4StandStill`, which he
runs next, follows a move: an actor moved while on it stays where he lands.

<a id="unequip-on-removal"></a>
### An OnUnequip block does not run when a script takes the item away

**Code:** `script_convert/unequip_guard.py`. Headless run 37h, 2026-11-14; NOT yet confirmed in game by the user.

Skyrim sends OnUnequipped when RemoveItem takes a worn item. `MQ15BracersScript` (`OnUnequip player`: "The Bands are locked
around your wrists, and will not come off.") then showed its box at the moment Eldamil removes the Bands (MQ15 stage 70,
`player.removeItem MQ15Bracers 1`), and the box held the game over his dialogue. The block is authored for the wearer taking
the item off, so a converted OnUnequipped waits 0.1 s and returns when the actor no longer holds the item
(`akActor.GetItemCount(TES4_SelfBase) < 1`). `TES4_SelfBase` is a Form property the importer binds per base record to the
record the script sits on (`base/object_scripts.py` `_plan_record`): a script in a container has no usable Self. First
attempt, dropped: noting the container left in OnContainerChanged; run 37i showed the box still came, so that event does
not arrive for an item RemoveItem destroys. 22 Oblivion.esm scripts have an OnUnequip block. Oblivion not running
the block on RemoveItem is inferred from this script, not read from the exe.

<a id="text-after-else-is-dropped"></a>
### Text after `else` is dropped (2026-12-31)

**Code:** `tes4/parser.Parser._parse_if`, `_branch_after_any_text`.

`else if Busy == 1` and `else isActionRef mySelf == 0` compile to a plain `else`: the bytes hold opcode 0x17 with no
expression in both Oblivion and FalloutNV, and OpenMW's compiler warns "Extra text after else" and skips it. We read
them as an `elseif`. Once an `else` has run or been passed, no later branch of the chain can run, so a second `else`
or an `elseif` after it is parsed and left out. Oblivion has 4 such lines, Nehrim 6, FalloutNV 18.

<a id="an-unset-reference-means-the-object-itself"></a>
### A command on a reference nothing fills acts on the object itself (2026-12-31)

**Code:** `unset_refs.aim_unset_at_self`; `X.getSelf` is `tes4/parser._member`.

`ScriptRunner::Run` passes the script's own object when a line's reference variable is empty (Oblivion and FalloutNV).
The Ayleid switch script `MG10EndStairs02SCRIPT` never sets its `switch`, and its `switch.playgroup forward 1` moves
the switch. Applied to command statements of object scripts only: a quest has no object, and a function's variables
may be its parameters. Seen in game on switch 0004D48F in Vahtacen02.

`X.getSelf` is X. It was converted to the script's own object, so the Blackroot Lair gates enabled themselves instead
of their trap triggers (56 places in Oblivion). Seen in game on gate 0004A1BF: trigger 0008EC19 is enabled after the
gate is unlocked.

<a id="a-body-does-not-die"></a>
### A body that lies there dead does not die (2027-01-01)

**Code:** `blocks.body_guard`, `CrossRefGraph.owner_starts_dead`. Oblivion and Nehrim only: a Fallout body keeps its health.

Skyrim sends OnDeath when a Starts Dead actor loads (`death: 05055878 state 1, killer 00000000`). In Oblivion that is no
death: reanimating Syl's double and killing it is a listed bug because only that moves SE07A to 30 (UESP, Ritual of
Dementia), and Nehrim's `DaromithBestiariumMinotaurusScript` opens its gates and gives 300 experience on a death that
comes after the script resurrects the body. So an OnDeath block of a script that a 0-health base carries runs when there
is a killer, or when the actor has base health. 2 bodies in Oblivion and 31 in Nehrim carry such a script.

At Syl's bed the event moved SE07A to 30 in the same moment the room set 22, so Kithlan's ambush (stage below 28) was off
and nobody told the player of the decoy.

<a id="door-scripts-that-name-an-npc-user"></a>
### A door script that names an NPC user runs for NPCs

**Code:** `assemble.py` `door_preamble`, `_names_npc_user`. Headless run 37r, 2026-11-14; NOT yet confirmed in game by the user.

A converted door OnActivate starts by letting a non-player actor through with the default open and returning, without
running the block. `MQ16PalaceDistToTempleDistDoorSCRIPT` is written for NPC users: it disables the palace guards and
soldiers that use the door and sets MQ16 27 when Martin does (`isactionref MartinRef`). Martin and his escort went through
the door and 27 never came. When the block reads its activator for anything but the player test or the bare default
`Activate`, the bypass is left out and the block runs for every activator. The bypass is not what
Oblivion does: `TESObjectREFR::Activate` runs the script for whoever uses the door (tes4decomp), and 49 of 122 door
scripts in Oblivion let an NPC through that the source would stop. It is kept because quests that pass rely on it.

<a id="own-gate-writes-wait-for-the-end"></a>
### A Begin write that makes the line's own conditions false waits for its End (Fallout)

**Code:** `conversation_sequence.py` `order_writes`, `_closed_gates`. Test:
`test_a_begin_write_of_its_own_gate_waits_for_the_end`.

Skyrim rechecks the said line's own conditions when it lists the line's choices (its TCLT). If they fail, it
shows the speaker's top-level topics instead. A Fallout Begin script runs as the line starts
([fallout-begin-scripts](#fallout-begin-scripts)), so a line whose Begin script makes its own conditions
false loses its choices. Sarah Lyons's MQ01 greeting (000228A0, `GetStage MQ01 < 60`, Begin `setstage MQ01 60`)
listed only "Who did you say you were again?" and her other top-level topics (headless fo3 r15). A scratch copy
of the plugin with that one condition loosened to `< 1000` listed "Thanks for the assist..." (r16). Fallout
lists a line's choices whatever its script did.

So for a line that offers choices, a top-level Begin write whose literal makes one of the line's own
`GetStage`/`GetStageDone`/`GetQuestVariable` conditions false runs at the line's End instead. Skyrim builds the
choice list without waiting for an OnEnd fragment ([below](#choice-gate-writes-run-at-begin)), so the stage
still moves once the line is done (r17: MQ01 60, the replies listed and answered). A write the line's choices
test keeps [moving to Begin](#choice-gate-writes-run-at-begin). TES4 sources have no Begin script, so
Oblivion and Nehrim are unchanged.

Blast radius in Fallout3.esm: 5 lines move a stage set (Sarah's greeting; MQ05 0001D270 and 0001D278;
FreeformMegaton 0003896C and 0003896D) and 29 move a variable write. Of the 29, 14 are Vault 101 PA
announcements (`RadioVault101PA.lastInfoPlayed`), 7 are CG02 `BlameButch` lines, 4 are CG04 `AskVaultDoor`
lines, plus MS03 (2), MS09 (1) and MS16 (1). These counts come from the source scripts, before the moves
that a choice's own test keeps at Begin.

An earlier try of this move (r11, r13) failed only because the replies were also being promoted to top-level
topics that inherited the greeting's gate. Fallout greetings no longer promote their choices
([tes5_import_dialogue.md](tes5_import_dialogue.md#fallout-greeting-choices)).

<a id="a-said-lines-global-moves-at-begin"></a>
### A said line moves its topic's global as it begins

**Code:** `conversation_sequence.py` `said_sequence_globals`, `begin_tests`.

Nehrim MQ11: AkarusScript says `MQ11Conversation` six times by a timer, two actors in turn; each line's result sets the
global `storyvar` the next line tests. The next line is asked for before the last one is over (4.0 s after a line of
4.52 s, 2.0 s after one of 2.61 s), so the result cannot have run at the line's end in Oblivion: the write belongs to
its start. Converted, it ran in OnEnd, Akarus's third line found `storyvar` at 101, nobody spoke, and the talk stopped.

A literal write to a global that ANOTHER line of the same script-said topic tests now runs in OnBegin. Census: Nehrim
this one topic (6 lines); Oblivion and Knights none (its two such lines are in topics no script says). A Fallout source is left out: its lines name their own Begin and
End scripts (Fallout 3's `MS09VanceSpeech` moves its global in End, and the speaking script waits for it).

The same script names its targets in quotes (`SayTo "CalistoRef" MQ11Conversation 1`), which `scan_say_topics` and the
importer's `say_topics._scan_say_line` did not read, so the topic did not count as said by a script and its result-less lines had no fragments. Quotes are ignored
now: Nehrim gains 7 topics (`MQ07AranthealConversation`, `MQ11Conversation`, `MQ15Conversation`, `MQ20Kim03`/`05`/`06`,
`MQ23CalistoConversation`; 29 lines), no other game any.

<a id="choice-gate-writes-run-at-begin"></a>
### A write that a line's choices test runs when the line begins

**Code:** `conversation_sequence.py` `choice_tested_vars`, `split_choice_writes`; `pipeline.py` `_info_fragment_psc`.
Found in headless run 51a, confirmed headless in the full run 53a (mq09_first_blade), 2026-11-15; NOT yet confirmed in game
by the user. Tests: `test_a_choice_topic_tests_what_its_lines_test`, `test_a_choice_tested_write_moves_to_begin`.

Skyrim builds a line's choice list (TCLT) as the line ends and does not wait for an OnEnd fragment still running; Oblivion
ran the result script before it listed the choices. In MQ09 the Blade ghost's line "What happened to you?" ends with
`set MQ09.ghostTalk to MQ09.ghostTalk + 1`, and its choice "Is the Underking still here?" needs `ghostTalk == 2`. Run 51a
listed only the old topic; asking it again pushes the counter to 3 and the quest is stuck.

A TES4 choice names a topic, not an INFO, so the tested set is per topic: the union of the `GetQuestVariable` conditions
of that topic's INFOs. A top-level literal write or counter step (`_STATE_WRITE_RE` with no base, `_step_delta`) to a
variable in an INFO's set moves to the Begin fragment, unless an earlier line reads that variable or returns. Census:
3,353 Oblivion INFOs have choices that test a variable, 1,666 of them write one, 1,656 fragments change; samples read
(MQ09 ghostTalk, MS16 brotalk, SE10 ConvoVAR, TG04 PChasBloodPrice, the polled DarkConversations / FGD08 chains).

**A line with no choices** (`speaker_list_globals`, 2026-12-24) leads back to its speaker's topics, listed the same way, so
the globals those lines test are in its set too. Redguard gates every menu item by globals: Joto's "You want something?"
sets which word is asked for, and once in about four runs the list came up before its End fragment ran, with the plain
words ("Help!") instead of the goblin ones. Census of lines that write such a global: Redguard 1,112 of 3,438, Oblivion 10,
Nehrim 9, Knights none; Fallout is left out (its lines name their own Begin and End scripts).

**Stages too** (run 60a, mq10_burd): Burd's greeting 00026EE9 (valid at `GetStage MQ10 == 20`) runs `setstage MQ10, 30`,
and its choice "Let's go." (0003A853) needs `GetStage MQ10 == 30`; the list was built at 20 and the choice was missing.
A choice topic's `GetStage` / `GetStageDone` conditions (TES4 functions 58 / 59) enter the tested set as `stage:<quest>`,
and the line's own top-level SetStage of that quest moves to Begin -- only when every line before it moved too, since
the stage's result may read what they write. Running it at Begin is Oblivion's timing: FO3/FNV, its engine's heirs,
run the INFO's Begin script as the line starts, and the exporter maps TES4's one result script to that Begin script
([tes4_export_falloutnv.md](tes4_export_falloutnv.md#info-end-script)). Oblivion.esm: 35 fragments change (temp/run59/
tif_diff.txt). Test: `test_a_stage_set_its_choice_tests_moves_to_begin`.

**Topics the line adds count as well** (11-28, se02_jayred_lead in full runs full1 / full3b). Jayred's Gatekeeper
answer (0008E4C8) adds "Gardens of Flesh and Bone" (Add-Topics list `AddTopic[0]` = SE02Gardens) and ends with
`set SE02.JayredGardens to 1`. The Gardens lines need that variable (`GetQuestVariable SE02 JayredGardens == 1`) as
well as the unlock gate. The write ran last in OnEnd, after Skyrim had filled the topic list, so the topic was
missing; with OnEnd delayed 2 s it was missing 3 of 3 (tes5_import_dialogue.md#a-line-unlocks-at-its-start).
An Add-Topics target's tested QUEST VARIABLES now enter the set like a choice's. Its gate still opens in OnEnd,
so the topic is not listed while the line plays. Its stage tests do not: with them, 27 more fragments moved a
SetStage to Begin, four of them in the verified main quest (Charactergen 74, the assassin attack at the Emperor's
amulet line; MQ05 75; MQ06 100; MQ09 10), and no measured failure asks for that.

## <a id="essential-death-reload"></a>EssentialDeathReload is a game over

**Code:** `script_convert/command_rows.py` (`essentialdeathreload`), `script_convert/static_scripts/TES4Polyfill.psc`
(`EssentialDeathReload`).

TES4's `EssentialDeathReload "msg"` shows the message and forces a reload (UESP console-command table:
"Forces you to reload after displaying a message"). It was written as a comment, so a quest NPC the story needs
could die and the game went on with the quest dead: JauffreScript's OnDeath at MQ04 10..19 (run 58d: agent 01
killed him in the Weynon Chapel), Martin in MQ13 / MQ14 (4 sites in Oblivion.esm), and 31 failure states in
Nehrim.esm (an escort dies, a guard spots the player while sneaking, the player strays from a group).

Now it is `TES4Polyfill.EssentialDeathReload(msg)`: `Debug.MessageBox(msg)`, a 0.1 s wait (Papyrus waits do not
run while a menu is open, so the box is read first), then `Game.GetPlayer().Kill()`. Skyrim's own death flow
then reloads the last save, as Oblivion did. No runtime DLL is involved. A player already dead returns at once, so
a poll that keeps calling it does nothing more.

- <a id="playbink-halts-the-game"></a>**A block's `playbink` plays after the rest of the
  block** (`script_convert/movie_last.py`). TES4 `PlayBink` only QUEUED the movie: the
  result script's later lines ran in the same frame. Skyrim's `Game.PlayBink` freezes
  the game, Papyrus included, until the movie ends, then returns. MEASURED (run 60,
  Debug.Trace around the call): wall clock 13:37:26 -> 13:38:24, while
  `Utility.GetCurrentRealTime` advanced 0.06 s. (An earlier reading from console
  `playbink` sampling, "the world runs behind the movie", was WRONG; a runtime "movie
  hold" built on it masked the bug and is removed.) MQ16 stage 65 is `playbink
  "OblivionOutro.bik"` then `set MQ16.timer to 15`: converted in source order the
  fragment stopped inside PlayBink before its timer write, MQ16Script's poll set 80 on
  the old timer, and Ocato's finale greeting was lost. A top-level `Game.PlayBink` now
  moves to the end of its block (never past a `Return`; one inside an `If` stays).
  Uses: Oblivion 1 stage, Nehrim 3 scripts, FalloutNV 4 records.
- <a id="playbink-flags"></a>**`PlayBink`'s flags are file, skippable, pause audio, fade,
  borders** (`command_rows.py` `playbink`). FalloutNV's `Cmd_PlayBink_Execute`
  (`references/fnv_decomp/src/fallout_shared/tesscriptfunctions.cpp`) reads them with
  defaults 0, 1, 1, 1, and Morrowind's (UESP `Morrowind Mod:PlayBink`) has only the first,
  "1 if you want player to be able to escape movie". The row used to pass the skippable flag
  as Skyrim's `abMuteAudio` and always `abInterruptible = false`, so FNV's skippable
  `PlayBink "FNVIntro.bik" 1 1 0 1` became an unskippable movie. Now skippable ->
  `abInterruptible`, pause audio -> `abMuteAudio`; fade has no Skyrim argument and
  `abMuteMusic` stays false as before. Borders is not passed: `abLetterbox` is
  [off for every movie](tesgameselect.md#letterbox), since on it crops them.

## <a id="package-fragments"></a>FO3/FNV package sections become package fragments

**Code:** `tes5_import/packages/scripts_falloutnv.py` (which sections run),
`script_convert/package_fragments.py` (the `TES4_PF__<FormID>` script),
`tes5_import/packages/converter.py` (the VMAD)

Skyrim packages have OnBegin / OnEnd / OnChange fragments, the same three events
as a FO3/FNV package's sections ([export](tes4_export_falloutnv.md#package-scripts)).
Each section with code or a topic becomes `Fragment_<n>(Actor akActor)` in one
fragment script per package, numbered in VMAD flag order (OnBegin 0x01, OnEnd 0x02,
OnChange 0x04). A body converts as a TopicInfo fragment, whose implicit subject
`akSpeakerRef` is set to the actor running the package; a topic becomes `Say <topic>`.
`package_sections` is the one rule both the script stage and the importer read, so
the fragments the VMAD names always exist in the `.pex`.

A Once Per Day package is left as soon as it completes in FO3/FNV, which fires its
OnChange; Skyrim keeps a finished package current, so that OnChange never comes. A
run-once package whose OnChange sets a stage therefore runs that OnChange at the
end of its OnEnd, then re-evaluates the actor (`folds_change`; the fork's rule).
Ported from the ThyMrMan fork (commits 85b0baf0a, 01162ca0d).

## <a id="leading-dot-is-the-subject"></a>A leading `.` is the implicit subject

**Code:** `script_convert/tes4/parser.py` (`parse_statement`)

Fallout 3's vault106FatherWalk1A / 1B package OnEnd scripts write `.disable` ("turn us
off"): a dot with no reference before it, which the GECK compiled as the implicit
subject. The parser used to keep the dot and emit `. disable`, a Papyrus parse error
that failed the whole fragment script. The dot is now skipped at the start of a
statement, so `.disable` converts as `disable` on the running actor.

## <a id="fallout-begin-scripts"></a>A FO3/FNV line's Begin script runs when the line starts

**Code:** `script_convert/pipeline.py` (`_info_parts`, `_info_fragment_psc`)

A TES4 INFO has one result script, run after the line. A FO3/FNV INFO has two: Begin (run as the
line starts) and End ([export](tes4_export_falloutnv.md#info-end-script)). Both used to land in the
OnEnd fragment, Begin first. Fallout 3's CG01 shows the cost: Dad's "Listen, kiddo ..." Begin
script is `set CG01DadREF.doTalk to 0`, and the gate package's end sets stage 16 (`doTalk` 1) while
that line still plays. Run at the line's end, the 0 overwrote the 1, so Dad never said "You just stay
here ...", that Say Once line was still unsaid at stage 72, and saying it then cleared `doTalk`
again: CG01 stopped at 72 for good. For a FO3/FNV source (it exports TERM records) the Begin script now
converts into the OnBegin fragment and the End script into OnEnd, as the ThyMrMan fork does.

## <a id="a-talking-activator-starts-a-conversation"></a>A talking activator's StartConversation is the player activating it

**Code:** `script_convert/commands.py` (`_talker_opens`)

FO3/FNV `StartConversation Player` can run on a talking activator (TACT), not only an actor: Raven Rock's
`MQ09EdenForcegreetTriggerScript` runs `MQ09EdenRef.StartConversation Player` on President Eden's ZAX
console. The converted call cast the receiver `as Actor`, which is None on an activator, so
`TES4Polyfill.ForceGreet` got no speaker and Eden never said "Ah, face to face at last." (fo3 m9_8;
MQ09 stopped at 30). In Skyrim a player activating a TACT opens its dialogue (the MQ05 intercoms
already rely on it), so the call is now `<ref>.Activate(Game.GetPlayer())`. Census of the calls whose
receiver's base is a TACT: FO3 3 (Eden's trigger and FEV panel, MS09's Schenzy door talker), FNV 5
(Hidden Valley intercom x2, VHD control panel, two NCR radio speakers), all aimed at the player.
Oblivion and Nehrim have no TACT records.

## <a id="the-dialogue-procedure"></a>`GetCurrentAIProcedure == 4` is "in a conversation"

**Code:** `script_convert/emit/expr.py` (`_dialogue_procedure_test`)

Papyrus cannot read an actor's AI procedure, so `GetCurrentAIProcedure` was an inert read, and a
comparison on an inert read folds to `false` ([an inert read must never fire](#an-inert-read-must-never-fire)).
Fallout 3's `ElderLyonsScript` force-greets the player after the lab argument only once
`ElderLyonsRef.GetCurrentAIProcedure != 4`; folded to `false`, Lyons never greeted and MQ11 stopped
at 1 (fo3 m11_1). Procedure 4 is Dialogue in both Oblivion's and FO3/FNV's procedure lists, so a
comparison with 4 now converts to `(<actor>.GetCurrentScene() != None || <actor>.IsInDialogueWithPlayer())`,
negated for `!=`; any other procedure number stays inert. Census of `GetCurrentAIProcedure == / != 4`:
FO3 7 (5 `!=`, 2 `==`), Oblivion 3 (`!=`), FNV and Nehrim 0.

## <a id="terminals"></a>FO3/FNV terminals: FalloutRuntime's screen and a TM_ script

**Code:** `script_convert/terminal_plan.py` (the page plan, shared by both sides),
`script_convert/terminal_scripts.py` (the TM_ script),
`script_convert/static_scripts/TES4_Terminal.psc` (the runtime),
`tes5_import/record_types/terminal_falloutnv.py` (messages, sidecar and the VMAD); the export is
[tes4_export_falloutnv.md#terminals](tes4_export_falloutnv.md#terminals). First ported from the
ThyMrMan fork (commit 85b0baf0a) as message boxes; the screen replaced them
([tes_runtime_terminals.md](tes_runtime_terminals.md#why-not-message-boxes)).

A Fallout terminal is a menu of items. An item can run a result script, display a note, show
result text, and open another TERM as a sub-menu; conditions hide items. Each TERM becomes:
- **Message pages carrying the conditions.** One MESG per page of up to nine items
  (`TES4Term_<EDID>_<first item>`), one button per item with the item's converted conditions.
  FalloutRuntime's screen evaluates each item's button on the terminal reference. Result-text
  messages (`TES4TermResult_<EDID>_<item>`) are still written so no FormID moves; the screen
  takes its text from the sidecar.
- **A TM_ script on its ACTI** (`<GAME>_TM__<FormID>`), appended to any object script the ACTI
  already carries. It extends `TES4_Terminal`, opens the screen, and answers `TES4Pick(item)`
  by running item `item`'s converted result script as a fragment on the terminal reference.

Behaviors:
- **Notes.** A displayed note shows its text on the terminal's own screen
  ([tes_runtime_terminals.md](tes_runtime_terminals.md#notes-on-the-screen)).
- **Locks.** A TERM without DNAM flag 0x02 (Unlocked) starts locked. Holding the password note
  (PNAM) opens it; so does Lockpicking of at least 25 per step of hacking difficulty. Requires
  Key (5) opens only with the password. Skyrim has no hacking game, so Lockpicking stands in. A
  reference stays unlocked once opened.
- **Allocated last.** The pages and result messages are written in the import's late bindings
  (`pipeline_finalize._patch_late_bindings`), after every other generated record, and the
  script is appended to the written ACTI (`writer.patch_records`). Hashed FormIDs resolve
  collisions first come, first served; the fork measured that allocating them in the prescan
  moved two existing dialogue branches.

Not ported: the fork's `TES4_TwoStateActivator.DefaultActivate`, through which a terminal whose
own object script has an OnActivate block opens its menu when that script calls `Activate`.
Such a terminal is blocked by its script and shows no menu here (Fallout 3's
`CG04Vault101DoorTerminal`, dark until a stage the shipped game never sets, is one; the escape
does not use it).

## <a id="package-type-tests"></a>`GetCurrentAIPackage <type>` and conversations

**Code:** `script_convert/package_tests.py`.

The source returns the type of the actor's running package (`== 6`: Travel);
Papyrus returns only the package, so the test expands over the actor's own
packages of that type. The source's value is the runtime package object's
(FNV decomp `Script_GetCurrentAIPackageConditionFunction`, 0x005a0b60, maps it
onto the PTYPE enum), and a conversation gives both its speaker and its
listener a `DialoguePackage` (`dialoguepackage.cpp`: target, speaker and
listener). So an actor in a conversation is not running its Travel package.
FO3's MQ05 depends on it: `ColonelAutumnScript` starts Dad's death timer once
the interrogation has counted to 15 and `MQDadRef.GetCurrentAIPackage != 6`,
while Dad's only other valid package, `MQ05Stage75DadHoldatMarker`, is a
Travel package. Converted, Dad stayed on that package through the scene and
the timer never started (fo3 r68: all 15 lines played, AutumnTrigger stuck at
5). An actor in a scene now runs no package of its own: `!= <type>` passes and
`== <type>` fails while `GetCurrentScene()` is set, and type 15 (Dialogue) is
the other way round.

## <a id="a-greeting-comes-before-the-fight"></a>A greeting comes before the fight

**Code:** `script_convert/line_first.py`

Nehrim's TateScript turns five mages hostile, starts their combat, sets MQ01Tate 30 and says its stage-30 greeting,
all in one Oblivion frame, so the shout "Sie kommen durch!" always began. In Papyrus the combat calls take several
updates: Tate barked "Na warte, du Mistkerl!" first, `SayGreeting` waited for the bark, stage 35 came, and the
stage-35 greeting was picked instead (chains of 12-19 and 12-22). The calls that can start a fight now go below a
greeting said later in the same straight run of calls. Sites whose order changes: Nehrim 1 of 3 `Say Greeting`,
Oblivion 0 of 2, New Vegas 0 of 11, Fallout 3 0 of 12.

## <a id="a-bool-against-zero-or-one"></a>A yes/no function against 0 or 1

**Code:** `emit/expr.py` (`_bool_literal_cmp`)

Oblivion's `GetDead`, `GetDisabled` and their like answer 0 or 1, and scripts compare that with any operator. The
converter told only `==` from the rest and read every other operator as `!=`: `GetDead >= 1` became `!IsDead()` and
`<= 0` became `IsDead()`, both the opposite. Nehrim's MQ33 tests `kopie.GetDead >= 1` to end the first fight; with no
copy there yet it was true at once, the quest jumped from 20 to 50 as the player arrived, and the last enemy attacked
during her own speech (2026-12-25). Each comparison is now worked out for 0 and for 1.

## <a id="a-greeting-follows-its-stage"></a>A greeting follows the stage set behind it

**Code:** `script_convert/release_order.py` (`greet_after_stage`)

Nehrim's MQ34 ends the soul hunt with `StartConversation Player` and then `SetStage MQ34 243`; the line he speaks needs
243. Oblivion ran the block in one frame, so the conversation began at the new stage. `ForceGreet` waits at least 0.1 s
before the next statement. Arantheal, close to the player, was at them within that time, found no line at 242 and ended
his greeting: he stood still for good (1 run in 5, 2026-12-25). `ForceGreet` now comes behind the last `SetStage` of the
straight run of statements after it. Three places in all: two in that script, one in Oblivion's MS23 (Seridur).

## <a id="an-effect-end-names-its-target"></a>An effect's end names its target

**Code:** `script_convert/effect_target.py`

Skyrim detaches an ActiveMagicEffect script from its effect as the effect ends. `GetTargetActor()` inside
`OnEffectFinish` then fails ("Unable to call GetTargetActor - no native object bound to the script object") and
returns None, so everything the end block did to its target was lost. The event's own `akTarget` stays valid, so
the end block uses it.

Seen in Nehrim (2026-12-22): the mages of the mine siege freeze the player with `SpellEinfrieren18Prozent`
(`SetRestrained 1` at the start, `SetRestrained 0` at the end). The release went to None, and the player stayed
restrained from `siege_mages_attack` on, through every later save, until a walk in `sildren_meet_kim` could not move
them.

**The start block too (2026-12-25).** An effect of duration 0 is over before its `OnEffectStart` runs, so the same call
failed there. Nehrim's MQ34 has the player catch 15 soul fragments with an instant touch spell: every cast hit, no
fragment was counted or removed, and the quest stopped. The start block now uses `akTarget` as well. Start blocks that
read it: Nehrim 72 of 124 effect scripts, Oblivion 66 of 104, New Vegas 64 of 155, Fallout 3 27 of 45.

 End blocks that read it: Nehrim 18 of 121 effect scripts, Oblivion 33 of 101, New Vegas 12 of 152, Fallout 3
8 of 42.

## <a id="a-call-reads-its-callee-twice"></a>A call reads its callee twice

**Code:** `script_convert/held_receivers.py`

`Var.Method()` on a script's own variable compiles to `CallMethod Method ::Var_var`: the
instruction names the variable, not the object. Outside the main update the engine cannot run a
native call, so it runs that instruction twice (1.6.1170, 0x144e370): a worker thread reads the
variable, locks that object's script and parks the stack; the next update reads the variable
**again** and makes the call. If another script empties the variable in between, the second read
is None, the call is dropped ("Cannot call ... on a None object") and the first object's lock is
never released. Its owner stack ends, and every later script call on that object waits forever.

Seen on Kithlan (`se05_kithlan`, 2026-12-22): Herdir's 0.1 s poll calls
`TargetRef.HasMagicEffectWithKeyword`, and the prisoner's greeting result clears
`SEHerdirRef.TargetRef`. About one conversation in 30 lost: the line's own End fragment calls
`LineEnded` on Kithlan, never returns, and the dialogue menu will not advance past a line whose
End fragment is still running. Every poll that asks `PlayerIsInDialogue` queued behind it. A
trace of the lock (every take and release) showed `SEHerdirScript.OnUpdate` as the last taker,
with no release.

A cast compiles to a private copy (`Cast ::temp ::Var_var`) in Bethesda's compiler and in ours,
so `(Var as Type).Method()` reads the variable once. The final pass of `assemble.build` writes
every call on a variable the TES4 script declares that way. A property naming a fixed record
never changes and stays bare; `Other.Var.Method()` already reads a copy (`PropGet`).

Ruled out: clicking the answer too early, the menu's fade, and the test runner's extra Papyrus
rounds (the lock was lost with them removed too).

## <a id="quest-vmad-alias-scripts"></a>A quest VMAD ends with its alias scripts

`wbVMADFragmentedQUST` is Version, ObjectFormat, Scripts, ScriptFragmentsQuest, Aliases: an S16 count, then that many
entries. A QUST VMAD is malformed without the count, and the engine parses strictly: running off the end of the buffer
aborts the record's whole script and alias binding, so every quest alias fills as None and every QF script property
comes back None. That is why converted quests once showed a journal objective but never a marker. Vanilla QUST VMADs
with no alias script end with exactly these two bytes (DBSideContract03's 643-byte VMAD parses to 643/643 only with
the count read).

Each entry (parsed out of JailQuest, TutorialEnchanting and MQSkyHavenSparring in Skyrim.esm):

- ScriptPropertyObject: U16 unused, S16 alias id, U32 FormID of the **quest**, not of the alias's target
- S16 version 5, S16 object format 2
- S16 script count, then that many ordinary script entries

## <a id="show-barter-menu"></a>ShowBarterMenu is Skyrim's one barter menu

**Code:** `show_barter_menu` in `script_convert/commands_falloutnv.py`

A New Vegas or Fallout 3 shopkeeper's line opens the shop from its result script (90 lines in FalloutNV.esm). Nothing converted the
command, so the line was spoken and no shop opened. It is now `(akSpeakerRef as Actor).ShowBarterMenu()`, the call Oblivion's and
Skyrim's own barter lines make. The optional number, a price change in percent (`ShowBarterMenu 30` in Novac), is ignored on purpose:
prices follow one system in every converted game (user, 12-28).
