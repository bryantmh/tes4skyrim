# Testing the converter without full quest runs: correct, fast, easy

Status: STARTED (2026-12-31); see [progress](#progress). [Three decisions](#decisions) are the user's.

**Goal:** a converter change is checked by repeatable tests that finish in minutes and need no case written by hand. A
played quest becomes an occasional check before a release, not the price of every change.

**Why:** of December's 784 fixes, 374 corrected the tests, not the converter
([fix types](../audits/fix_types_2026-12-31.md)). A played quest runs scripts, AI and pathfinding on separate threads
against a real clock, so the same case can pass and fail on the same build.

## <a id="rules"></a>The three rules every test here follows

**Correct**

- The expected answer comes from the source game's code or data, never from the converter or from our reading of it.
- **What a test cannot answer is reported as `NOT MODELED`, never as a pass.** Each run prints how much it covered.
- A new kind of test is trusted only after it finds real bugs that were put back on purpose, and after a sample of its
  answers agrees with the running game.
- A deliberate difference from the source is listed with its reason. Everything else that differs is a failure.

**Fast**

- No game, no loading and no clock, unless the thing tested is the game's own movement, picture or sound.
- A change runs only the records and scripts it touched. The whole plugin is checked before a release.
- Target: under 120 s for a change, the project's limit for any test. Results are saved per item, and a rerun
  takes only what is left.

**Easy**

- One command, no case files. The situations to test are generated from the conditions and scripts themselves.
- A failure prints the record, the situation, the source's answer and ours, and a command that replays exactly that.
- It runs by itself after an import, so nobody has to remember it.

## <a id="layers"></a>The layers

Where December's 349 converter and runtime fixes would belong. This says which layer owns that kind of fault, not how
many it would have caught.

| Layer | Owns | December fixes | Repeatable |
|---|---|---:|---|
| 1. [Data audits](#audits) | Broken links, lost fields, duplicate ids, missing files | part of layer 2's | Yes |
| 2. [Engine comparison](#comparison) | Conditions, dialogue, commands, script order, records | 202 | Yes |
| 3. [Route checks](#navmesh) | Narrow gaps, split navmesh | 11, and 61 navmesh repairs | Yes |
| 4. [Small game tests](#small-tests) | NPC movement, animation, effects, sound, crashes | 136 | Made so by comparing builds |
| 5. [Played quests](#played) | What only shows when everything runs together | | No |

## <a id="progress"></a>Progress

**Step 1, faults and gate: gate done, faults partly.** Fixed: every duplicate FormID, 2 of the 3 kinds of missing New Vegas topic
(terminal lines and barks), and 16 engine barks filed under the wrong trigger. [The table](#found) shows what is left.
The
[gate](#audits) runs by hand, with today's findings saved as its baseline; a planted duplicate id fails it.

**Step 2, pilot: bar met.** `tools/engine_compare/` compiles both engines' condition functions unmodified and asks both
about every line of Oblivion, Nehrim and New Vegas. A line gets the situation its source conditions allow, tried with up
to four real people, and one more for each condition group failing alone.

| Check | Bar | Result |
|---|---|---|
| Returned bugs found | 5 of 10 | 8 of 10. Missed: Fallout 89 (what a hello bark records) and 95 (the Top-level flag), neither a condition |
| Held-back bugs found | | 4 of 5. Missed: the lost NPC-to-NPC chains, which are left out |
| Differences read by hand | 18 of 20 real | 18 of 20; both others were faults of the tool, now fixed |
| Faults that show in the running game | | 5 of 5 tried |
| Real-game situations | 50 | Not done |

The bugs were put back in memory, not in a rebuilt file. Differences by plugin:

| Plugin | Lines | Before the fixes | After | Not asked |
|---|---:|---:|---:|---|
| Oblivion.esm | 17,386 | 12,806 | 20 | 273 for another listener, 455 without a possible speaker |
| FalloutNV.esm | 22,934 | 429 | 40 | 507 on the radio, 61 `NOT MODELED`, 2,857 without a possible speaker |
| Nehrim.esm | 1,724 | 8 | 1 | |

It found eleven converter faults, all fixed and none needing a played quest: the listener read as the speaker, engine topics pinned to one person, quoted
names in `Say`, the engine's `Murder` topic taken for a scripted one, `IsActorTalkingThroughActivator` dropped, said topics
and quest audiences narrowed to the wrong people, topics of several quests tied to one, trainers left out of class tests,
`GetPlayerInSEWorld` and `IsActorEvil` dropped.

**Proving those in game found three more, all outside what conditions can show:**

- 512 Oblivion lines in 61 topics outlived their quest: nothing tied a line to a start-enabled quest that a script stops.
  The comparison now reports such a line (`its quest running`).
- [Fallout's package speech flags](../commentary/tes5_import_package.md#fallout-behavior-flags) were read without the
  switch that turns them on, so most of the people of both Fallouts never greeted anyone.
- [No Oblivion person ever greeted](../commentary/tes5_import_package.md#oblivion-hellos) the player either.

So a line that may play is not yet a line that does. Package flags belong to step 5.

**Small rooms.** Five people, one room each, in `tes_runtime/tes/testdata/quests/*_rooms`: one file per room, each from a new
game in about 40 s, each failing on the old build and passing three times on the new one. What made them repeatable:
a person with exactly one right answer (Oblivion picks a trader's sales line at random among nine), the character menu
closed first, and no checkpoint.

**Step 3, script commands: bar met (2027-01-01).** `python -m tools.engine_compare.script_compare` runs each OnUpdate, OnActivate
and magic effect block (start, update, finish) of Oblivion's scripts in Oblivion's own script runner, steps the converted block
beside it from the same facts, and compares the effects and the variables left: 2,380 blocks, 5 situations each, 10,944 runs,
10,795 the same, 956 not modeled, 59 blocks with a difference.

| Check | Bar | Result |
|---|---|---|
| Returned bugs found | 5 of 10 | **1 of 10 as first written**, 6 of 10 after the rules below. Missed: Oblivion 413 (which topics are said) and 630; Fallout 153 and 300 were not tried, as no Fallout runner is built |
| Held-back bugs found | | 0 of 1 tried: a dead person's health read as 0 (Oblivion 868) is missed, as nothing ties `GetDead` to health. Oblivion 698 and 734 and the two Fallout ones were not tried |
| Differences read by hand | 18 of 20 real | 53 of all 59: 39 doors (told by their one shared effect, not read singly) and 14 others. 3 are no faults (SE43SkeletalHoundScript, MG16Script, KurtTestMagicEffect), 3 are not explained (ErthorScript, SEMiriliUlvenSCRIPT, SE14WeatherSpellScript) |
| Real-game situations | 50 | Not done |

- **Why it found 1 at first:** no rule told Skyrim's EquipItem from Oblivion's, SetScale's limits and the stand-ins for `GetAttacked`
  and `GetCurrentAIProcedure` were missing, effect starts were not run, and random numbers seldom reached a guarded branch. Now a
  variable or command mostly gets the numbers it is compared with. "99% the same" had said nothing about any of this.
- **Five situations are few:** Fallout 130 showed in 4 of 200 of `MS91Script`, first at the 117th. A changed script deserves `--seeds 200 --script`.
- The bugs were put back into the converter in memory, and the scripts they reach converted and compiled again.
- It found four faults of meaning, all fixed: [`OnActivate Player` taken for a filter](../commentary/script_convert.md#block-filter-guards),
  [text after `else` taken for a condition](../commentary/script_convert.md#text-after-else-is-dropped),
  [`X.getSelf` converted to the script's own object, and commands on a reference nothing
  fills](../commentary/script_convert.md#an-unset-reference-means-the-object-itself). `GetIsAlerted` and `IsRaining` were a fixed 0.
- What still differs: NPCs pass [doors whose script would stop them](../commentary/script_convert.md#door-scripts-that-name-an-npc-user);
  reads with no counterpart (`GetCrimeKnown`, `GetCurrentAIProcedure` but for 4, `IsInDangerousWater`, `IsIdlePlaying`); disposition
  between two NPCs; and three open faults: a whole-number command divided (`GetRandomPercent / 5`) loses its fraction, a latch lets only the first
  of `stage == 44 || stage == 45` through (`MS10UlrichScript`), and `IsSwimming` is a fixed 0 though SKSE has it.
- **Papyrus is stepped by our own code**, against the rule above: the decomp's Papyrus virtual machine was not tried.
  It does arithmetic, jumps, properties and calls. What a game function means is a rule in `command_rules.py`, and one
  without a rule ends the run as not modeled.
- To do: more blocks (OnLoad, OnTrigger, OnDeath, OnHit, packages), result scripts, and New Vegas.

## <a id="order"></a>Order of work

Each step has a test it must pass before the next one starts.

| # | Step | Done when |
|---|---|---|
| 1 | [Fix the faults already found](#found) and [gate the audits](#audits) | A planted duplicate id stops an import |
| 2 | [Pilot: conditions and dialogue choice](#pilot) | At least 5 of 10 returned bugs found; otherwise stop here |
| 3 | [Script commands](#commands) | Same bar, 10 command bugs |
| 4 | [Script order](#timing) | Same bar, 10 timing bugs |
| 5 | [Which package an NPC picks](#packages) | Same bar, 10 package bugs |
| 6 | [Small game tests](#small-tests), visual checks included | 20 runs of an unchanged build raise no failure |
| 7 | [Cell and door sweep](#cells) | Every Oblivion interior entered once |

The [route scan](#route-scan) needs none of these and can go at any time.

## <a id="comparison"></a>Layer 2: compare the engines' own functions

Set up one situation for both games, call the source engine's function on the original data and Skyrim's on ours, and
compare what each decides or changes. No game is built or started.

### <a id="decomps"></a>What we have to call

| Decomp | Functions matched | Where |
|---|---|---|
| Oblivion 1.2.0416 | 98.57% | `references/tes4decomp` |
| New Vegas 1.4.0.525 | all, by its readme | `references/fnv_decomp` |
| Skyrim 1.7.104 | 92.2% of functions, 66.2% of bytes (2026-12-31) | `references/skyrim_decomp` ([source](https://github.com/Mudcrab-Team/skyrim_decomp)) |

- The pieces the pilot needs were looked at. Oblivion's `TESCondition`, `TESConditionItem`, `TESConditionFunctions`,
  `TESTopic`, `TESTopicInfo` and `MenuTopic` are present, and New Vegas has its own versions. Skyrim's
  `TESConditionItem::IsTrue` is matched and readable. Whether every function under it is matched is not checked.
- A byte match proves the code, not its names. Many Skyrim names are guesses.
- It is version 1.7.104; the user plays 1.6.1170. A result that depends on version is checked on 1.6.1170.
- Read and call it in tests only. Its files carry several licenses, GPL-3.0 among them, and nothing of it ships.

<a id="decomp-updates"></a>**Check for updates now and then**, at least before starting an area and whenever a
function we need is missing or unmatched: the Skyrim and Oblivion decomps are updated regularly (Skyrim's moved during its
own download on 2026-12-31). For each folder in the table, compare `git -C references/<folder> rev-parse HEAD` with
`git -C references/<folder> ls-remote origin HEAD`; when they differ, run
`git -C references/<folder> -c core.longpaths=true fetch --depth 1 origin main`, then
`git -C references/<folder> checkout --detach FETCH_HEAD`. A plain `pull` stalls on the Skyrim decomp's history. Then rebuild the
hosts (`python -m tools.engine_compare.build`) and rerun the comparisons, since a function that was `NOT MODELED` may now exist, and correct the matched shares above.

### <a id="calling"></a>How the functions are called

1. **Compile the decomp's function.** Oblivion's and New Vegas's as 32-bit programs, Skyrim's as 64-bit, so no code is
   ported between sizes. The programs exchange plain text.
2. **For a function the Skyrim decomp lacks,** call the code in the unpacked exe through a CPU emulator (`unicorn` is
   installed). This also covers 1.6.1170, 1.5.97 and VR exactly. It needs [the user's OK](#decisions).
3. **Never rewrite an engine function by hand** to fill a gap. Report `NOT MODELED`.

The cost is the stand-ins: actor, cell, quest and clock objects the functions expect. The animation study
([vendoring](../audits/fnv_decomp_vendoring.md)) saw 1,503 functions pull in up to 19,271. So each area is cut at a narrow
boundary: a stand-in answers only what was set for the situation, and **any other question ends that item as
`NOT MODELED`**.

### <a id="situations"></a>Which situations are tried

Not every combination. For each topic, package or script:

- Read which values its conditions look at: stage, variable, item count, faction, distance.
- Try each value just below, at and just above each number it is compared with, and present and absent for references.
- Vary one value at a time from a state in which the line passes, then pairs of values.

So the count grows with the number of conditions. Every failure is cut down to the fewest values that still show it.

### <a id="rewrites"></a>Deliberate rewrites

Skyrim lacks many source functions, so the converter keeps their answers in records of its own: disposition in a faction
rank, fame in a global, a Fallout skill in a faction. For each one `translation.py` and `kept.py` name the record and the
source fact it holds, with its scale, and the comparison sets both sides from that one fact. **A rewrite without a rule is
reported**, so a new one needs a rule here before the gate passes.

A rule states what a record is meant to hold; it does not check that the scripts fill it. For a record filled at import
(a marker faction, a crime faction), count the people who should have it and do not. That count is what showed that the
speaker's faction could not stand in for [the player's world](../commentary/tes5_import_conditions.md#player-in-se-world).

### <a id="accepted"></a>What is not reported

- A narrower audience than the source's when the source line names nobody and some of the people it allows can still say it:
  the converter picks speakers by recorded voice.
- People with no recording of a recorded line, and radio topics.
- Lines for a listener other than the player.
- **Which of several passing lines is chosen.** Skyrim's choosing functions are not in the decomp yet, so line order is
  not compared. Nor is a condition run on the combat target (61 New Vegas lines).

### <a id="trust"></a>Why a pass can be believed

- **Bugs put back:** ten known December bugs for each area, picked before the tool is written.
- **Bugs held back:** five more that the author of the tool does not look at until it is finished.
- **The real game agrees:** 50 situations per area are set in a running game once, and its answers compared. Repeat only
  when the area's code changes.
- **False alarms counted:** 20 differences on today's build are read by hand. Under 18 real ones means fix the tool first.

### <a id="pilot"></a>Pilot: conditions and dialogue choice

Clear inputs, one clear answer (which line is spoken, which topics are offered), and 46 of December's fixes.

| Bug to put back | Worklog line | Source engine |
|---|---|---|
| `IsPlayerInJail` dropped: guards greet a free player as a prisoner | Oblivion 225 | Oblivion |
| A topic owned by the wrong quest blocks Sheogorath's choice | Oblivion 397 | Oblivion |
| Hello lines without a not-in-dialogue condition | Oblivion 427 | Oblivion |
| A script-said topic with quest-NPC speaker gates is silent | Oblivion 629 | Oblivion |
| Speak-as lines with a `GetIsID` gate are silent | Oblivion 682 | Oblivion |
| Karma conditions dropped: the wrong greeting | Fallout 87 | New Vegas |
| `GetTalkedToPC` true after a hello bark | Fallout 89 | New Vegas |
| Top-level flag not exported: no topics listed | Fallout 95 | New Vegas |
| An intercom's lines carry a talked-to gate | Fallout 319 | New Vegas |
| Script variable conditions read names that do not exist | Fallout 411 | New Vegas |

Worklogs: [Oblivion](../audits/oblivion_quest_runs.md), [Fallout](../audits/fallout_quest_runs.md). The Fallout 3 bugs use New
Vegas's code; a difference between those two engines is a risk. Bugs go into a scratch copy of the plugin, never
`output/`.

- **Go on** at 5 of 10 or better, with the false-alarm check passed.
- **Stop** below that, and write down what the missed bugs needed.
- **Watch:** the share of items that end as `NOT MODELED`. Over half means the boundary is cut in the wrong place.

The offline emulators in `tools/dialog/` (`dialog_emulator`, `oblivion_dialog_emulator`) already read both sides. Reuse
their readers; the engine functions replace their hand-written rules.

### <a id="commands"></a>Next: script commands

Run each source command and its converted form on the same state and compare the state after. 72% of command calls
become a plain Papyrus call, and the fidelity audit cannot see one whose meaning is wrong. Start with the most used.

Bugs to put back, picked before the tool was begun:

| Bug | Worklog line | Source engine |
|---|---|---|
| `EquipItem` adds an item the actor lacks | Oblivion 385 | Oblivion |
| A script variable named `Self` read as the script's reference | Oblivion 400 | Oblivion |
| `SayTo` written with a comma not converted | Oblivion 413 | Oblivion |
| `SetScale` not clamped | Oblivion 426 | Oblivion |
| `GetAttacked` read as `IsAlarmed` | Oblivion 630 | Oblivion |
| `&&` and `\|\|` grouped in Papyrus's order | Oblivion 655 | Oblivion |
| `GetDead >= 1` written as not dead | Oblivion 820 | Oblivion |
| `GetCurrentAIProcedure != 4` folded to false | Fallout 130 | New Vegas |
| `GetLocked == 2` written as locked | Fallout 153 | New Vegas |
| `IsAnimPlaying` lost its group | Fallout 300 | New Vegas |

Held back: Oblivion 698, 734 and the health reads of 868; Fallout 171 and 370.

### <a id="timing"></a>Then: script order

78 of December's fixes, the most common type, and single calls cannot see them. A small loop calls the script functions
in a chosen order: updates late, events swapped, two callers at once. The order is a list saved with the result, so a
failure replays exactly. A different end state is a suspect, not proof: the source may depend on order too, so
the same orders run on the source script.

### <a id="packages"></a>Then: which package an NPC picks

The choice only, from schedule and conditions. Walking it is for [small game tests](#small-tests).

## <a id="audits"></a>Layer 1: data audits on every import

`plugin_load_audit`, `dangling_ref_check`, `wiring_audit`, `missing_mesh_refs` and `lod_texture_resolve --plugin` exist and
are run by hand; no workflow or hook calls them. Run them after each import, against a saved baseline, and fail on
anything new. Measured per plugin: the wiring audit 30 to 106 s.

`python -m tools.validate.import_gate <plugin>...` does this for the first four and for the
[engine comparison](#comparison), side by side; `--accept` saves the
findings in `tools/validate/import_baseline.json`. It is a check for us, not part of the converter: a user's mod whose
source already holds a duplicate must still convert. `lod_texture_resolve` is not in it yet.

- **Clear the noise first:** 6,657 unset slots of `TES4_StagePackageAlias`, which look optional, and Skyrim's own
  `Water2048.nif` and `Chest01.nif`.
- **Add a field count:** for each record type, which source fields were converted, dropped or defaulted. 16 of 21
  wrong-record fixes were in reach of an offline check. `override_audit` and `command_fidelity_audit` do parts of it.
- **Count skips:** 58 test files can skip. Where the game data exists, a skip is a failure.
- **Test the audits:** plant a duplicate id, a missing script and a missing texture, and expect three failures.

### <a id="found"></a>Faults the audits already show

None was tried in game.

| Plugin | Finding |
|---|---|
| Oblivion.esm | FIXED: 77,398 duplicate FormIDs in the [ambient conversations](../commentary/tes5_import_ambient_conversations.md#one-topic-for-equal-conditions) |
| Fallout, Oblivion | FIXED: 16 engine barks played on [the wrong trigger](../commentary/tes5_import_dialogue.md#bark-triggers), found by following two of the missing topics. Skyrim has no trigger named for some others (`FireExplosive`, `GuardTrespass`, `HealthQuarter`), which still play as attack shouts |
| FalloutNV.esm | 357 script properties point at missing records (382 before): 198 image-space modifiers, which are never converted, 56 placed references, 1 perk, 102 uses of 34 topics that have no lines in the source either |
| FalloutNV.esm | 10 duplicate FormIDs: FIXED (9 New Vegas, 1 Fallout 3). Its 70 regions of a missing worldspace are not faults: the source names the same missing ones, 66 of them Fallout 3's |
| FalloutNV.esm | `NVSolarReflectorMetal01` is placed 12 times without a mesh |
| Redguard.esm | 4 dialogue scripts bind `torch01` to a STAT |
| Nehrim.esm | `MQ07KapitaenBleiScript` names a missing topic |

Textures found nowhere, not sorted into seen and unseen: New Vegas 619, Nehrim 141, Fallout 3 60, Morroblivion 38,
Oblivion 34, Redguard 25. Morrowind lists 3,476, perhaps from its mode. The distant LOD check crashed and has no result.

## <a id="small-tests"></a>Layer 4: small game tests

For what functions cannot show. One empty room, one behavior, no quest, no checkpoint, and no walking player unless
that is the test: an escort through a door, a force greet, a chair, a gate's animation, an effect on its target.

**What keeps them repeatable**

- **Builds are compared, not single runs.** Each test runs 20 times on the old and the new build in one session, and
  only a clear difference in passes is a failure.
- A test waits for an event, never for a number of seconds.
- An empty room ran at 27x with ordinary 1/60 s steps, so the long steps behind many harness faults are not needed.
- A test that fails on an unchanged build is taken out and listed. Nobody repairs it in the middle of other work.

**Visual checks.** 154 of 1,629 quest cases take a picture and 4 steps record a clip, though Oblivion's scripts hold
about 1,050 animation commands, 340 casts and 300 effect commands. So the runner looks by itself:

1. After a visual command, read the game's memory: did the parts move, did the actor accept the animation, is the
   effect on its target, does the enabled object have a model? `nif_live` and `graph_trace` read much of the
   animation side; the effect check is new.
2. Record a short clip of each, captioned with what the source script asked for. A run is finished when each clip is
   marked right or wrong; the user sees only the doubtful ones.
3. In every run, watch for people sliding without steps, T-poses, missing models and purple.

### <a id="cells"></a>Cell and door sweep

Enter every interior and a grid of exteriors and use every load door: crashes, hangs, falls, purple, new Papyrus errors. Then
24 game hours in each town, listing anyone stuck. It reaches what no quest visits. Oblivion has 1,855 interiors and
4,397 load door ends, Morroblivion 1,437 and 3,690, Nehrim 649 and 1,676.

## <a id="played"></a>Layer 5: played quests

- Before a release: one proven questline for each game. A failure a player would not see does not hold the release.
- For a change: only when no other layer covers the area yet.
- An area leaves the quest runs when its comparison has passed [the trust checks](#trust), not before.

## <a id="navmesh"></a>Layer 3: navmesh

61 of December's fixes repaired navmesh, nearly all with pins. Causes, from the worklog text (approximate):

| Cause | Repairs | Generic fix |
|---|---:|---|
| A crossing too narrow for a body | about 15 | [Route scan](#route-scan) |
| Persistent outdoor buildings and rocks did not cut the mesh | 4 | Done 12-25 ([rule](../commentary/tes5_import_navmesh.md#persistent-refs-cut-nothing)) |
| A lamp did not cut the mesh | 1 | [One word](#lamps) |
| Pillars that belong to a door model | 1 | None small |
| Boards or planks dropped as movable | 3 or 4 | **Tried 12-19 and reverted:** 7 of 8 protected mine cells changed |
| Split stairs, holes, false links, mesh under the ground | the rest | No shared cause found; keep pinning |

### <a id="route-scan"></a>Scan routes for narrow gaps

No generator change. The engine refuses a route across an edge under 54 wide, tries once more, then gives up
([rule](../reference/navmesh_engine_contracts.md#narrow-crossings)). `tools/navmesh/pathfind.py` already names each gap on a
route. Run it over every authored path link and package destination, rank the gaps by the routes they stop, and pin those.

| | Meshes with a gap that is the only way through, interior | Exterior |
|---|---:|---:|
| Skyrim.esm (made by hand) | 7% | 3% |
| Oblivion.esm | 19% | 22% |
| Nehrim.esm | 34% | 21% |
| Morrowind_ob.esm | 16% | 17% |

Counted one mesh at a time, so some have a way round through the next cell, and some floors really are that narrow.

### <a id="lamps"></a>Let solid lamps cut the navmesh

`_BLOCKING_BASE_TYPES` in `tes5_import/navmesh/pool.py` leaves out LIGH, so the mesh runs through 1,596 solid lamps in 551
Oblivion cells and 723 in 176 Nehrim cells. None is in a protected cell. Needs the user's approval and, before it ships:

- gaps under 54 counted before and after; if they rise, drop the idea;
- proof that wall lamps and chandeliers cut nothing at walking height;
- pinned cells by name and every health trait, as the `navmesh` skill asks. The shared cache's tag moves.

## <a id="later"></a>Later, in no fixed order

| Suggestion | Likely to find something | Why |
|---|---|---|
| <a id="saves"></a>Old saves on a new build | Likely | A fault costs a player a save; no tool was found that loads one |
| <a id="services"></a>Shops, items and books | Likely | Few cases trade; Oblivion has 887 books and 1,319 weapons |
| <a id="old-exes"></a>SE 1.5.97 and VR | Likely | Only smoke tests are recorded |
| <a id="fallout"></a>Fallout past the openings | Very likely | New Vegas's cases touch 4 of 123 quests; waits on the user's word |
| <a id="combinations"></a>Several games together, long sessions | Possible | No recorded sweep |
| <a id="clean-pc"></a>Released exe on a clean PC | Possible | A setup fault reaches every new user |

## <a id="decisions"></a>Decisions for the user

1. **Call functions inside the unpacked exes?** `CLAUDE.md` allows them for decompilation only.
2. **Change the quest-run rules** once an area has moved to layer 2? "A flake is a bug" and "two clean full runs" are what
   turn runner faults into days of work. Until then they stand.
3. **Try the lamp change** on scratch copies?

## <a id="limits"></a>What this plan cannot promise

- Faults that need several systems at once will still reach the game. Layer 5 exists for them.
- A stand-in can be wrong in a way both sides share. The 50 situations checked in the real game are the guard.
- Layer 2 takes 10 to 40 s for a whole plugin's conditions. The later areas are not measured.
