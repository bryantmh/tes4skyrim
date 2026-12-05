# Karma (Fallout 3, New Vegas)

**Code:** `tes5_import/actors/karma_falloutnv.py` (records, memberships, sidecar rows),
`base/conditions._karma_ctda`; `script_convert/stat_access.karma_call`, `commands.reward_karma`;
`tes_runtime/legacy/karma.cpp` (the value, notices, sounds), `legacy/karma_notice.cpp` and
`tools/generators/gen_fallout_karma_swf.py` (the notice with its icon), `morrowind/plugin/stats_sheet.cpp`
(the sheet row). Built 2026-12-04; unconfirmed in the user's game. Headless (fo3-61): the converted
conditions pick Lucas Simms's neutral greeting at karma 0; the runtime adopts a write to `TES4Karma`,
shows "You've gained Karma!" and clamps 5000 to 1000. Not yet seen: a dialogue `RewardKarma` in game
(the two tried were blocked by other dialogue bugs) and the sheet row on screen.

The runtime settles karma in the sheet's sample, which runs only out in the world, so a change a
dialogue line makes shows its notice when the conversation closes.

**Goal.** Karma is a real stat of the converted Fallout games, as the
[custom skills](tes_runtime_custom_skills.md) are: converted dialogue and scripts
read and change it, a change shows Fallout's own notice and sound, and the
character sheet lists it. Before this, every karma condition was dropped (so the
first karma variant of a line always won: Lucas Simms greeted every newcomer
with his bad-karma line, [fo3-59](../audits/fallout_quest_runs.md)), script reads
were inert and `RewardKarma` did nothing.

## <a id="design"></a>Design

- **The player's karma** is the float global `TES4Karma` (each Fallout plugin
  its own, adopted from a master that has it), starting at `fDefaultKarma`.
  A global, not a stat faction rank: karma runs -1000 .. 1000 and a rank is a
  signed byte.
- **Every other actor's karma** is its rank in the hidden faction
  `TES4KarmaRank`: (karma + 1000) / 20, so -1000 .. 1000 is rank 0 .. 100. Every
  authored karma in both games is 0, ±500 or ±900 (FO3 NPC_ 2,180, FNV 5,394), all
  multiples of 20, so the rank is exact. Every converted NPC_ and creature joins
  it. A non-member (an actor no Fallout record made) reads rank -1, karma -1020.
- **LegacyRuntime owns the value** (its Morrowind part's saved state holds it, as
  it holds the custom skills). Each tick it adopts what a script changed on any
  loaded game's global, clamps the result to `iKarmaMin` .. `iKarmaMax`, writes it
  back to every global, and for a change shows Fallout's notice with its icon
  ([below](#notice)) and plays `UIKarmaUp` / `UIKarmaDown`. The value rides the
  co-save, so a load order with Fallout 3 and New Vegas keeps one karma.

## <a id="settings"></a>Settings

`PlayerCharacter::RewardKarma` (FNV 0x0094fd30) clamps the change to the karma
range, shows the minor notice for a change under `iKarmaChangeThreshold` and the
major one at or over it, and plays `UIKarmaUp` or `UIKarmaDown`.
`GetAlignmentForKarma` (FNV 0x0047e040) maps karma to five levels against four
thresholds. The settings' defaults are Fallout3.exe's own (its setting table:
each value sits beside its name pointer); a plugin's GMST overrides them, masters
first. New Vegas's exe defaults are not available (no FalloutNV.exe); FalloutNV.esm
overrides none of these, so New Vegas runs on Fallout 3's.

| Setting | Fallout3.exe | Use |
|---|---|---|
| `fDefaultKarma` | 0 | the global's starting value |
| `iKarmaMin`, `iKarmaMax` | -1000, 1000 | the clamp |
| `iKarmaChangeThreshold` | 250 | minor vs major notice |
| `fAlignVeryEvilMaxKarma`, `fAlignEvilMaxKarma` | -750, -250 | Very Evil, Evil at or below |
| `fAlignGoodMinKarma`, `fAlignVeryGoodMinKarma` | 250, 750 | Good, Very Good at or above |
| `sKarmaMinorGained` .. `sKarmaMajorLost` | (each plugin's GMST) | "You've gained Karma!", "You've lost Karma!" |

The importer writes them as `karma.<setting>` rows beside `karma.global`,
`karma.faction` and `karma.sound.up` / `karma.sound.down` (the SNDRs of the
plugin's `UIKarmaUp` / `UIKarmaDown` SOUNs) in the attributes table.

## <a id="conditions"></a>Conditions

A Karma `GetActorValue` / `GetBaseActorValue` / `GetPermanentActorValue` condition
(FO3/FNV actor value 23) is routed by whose karma it reads:

| Subject | FO3 | FNV | Becomes |
|---|---|---|---|
| the player: Run On Target in dialogue, or Run On Reference `PlayerRef` | 270 | 42 | `GetGlobalValue TES4Karma`, the comparand (a number, or a global such as `KarmaGood`) unchanged |
| the speaker (Run On Subject) | 7 | 0 | `GetFactionRank TES4KarmaRank`, the comparand on the rank's scale; a compared global (`KarmaEvil`, 2 of the 7) is read from the export |

## <a id="scripts"></a>Scripts

- `RewardKarma n` (FO3 143 call sites, FNV 129; always the player's) is
  `TES4Karma.Mod(n)`; the runtime turns the change into the notice and sound.
- The player's `GetAV Karma` (FO3 32) reads `TES4Karma`; `SetAV` / `ModAV` write it.
  No Fallout script writes the player's karma any other way than `RewardKarma`.
- Another actor's karma (FNV's two `modactorvalue karma -15` result scripts, on
  the speaker) goes through `TES4_Attributes.Read/Write/ModifyCustomSkill` on
  `TES4KarmaRank`, scaled.

## <a id="notice"></a>The notice and its icon

`RewardKarma` queues its notice with a picture: `QueueUIMessage(text, 0, image,
0, 2.0, false)`, the text one of `sKarmaMinorGained` .. `sKarmaMajorLost` and
the image the matching `sKarma*Image` setting (Fallout3.esm:
`Interface\Icons\PipboyImages_small\Karma icons\glow_karma_good.dds` for a
minor gain, `_saintly` major gain, `_bad` minor loss, `_evil` major loss).
Skyrim's `Debug.Notification` draws text only, so LegacyRuntime shows the
notice itself: `legacy/karma_notice.cpp` opens an overlay menu of its own (no
pause, no input), `Interface/fallout_karma.swf`, at the stage's top left where
Skyrim's notices sit, sets its text and the one icon to show, and closes it
after the 2 seconds Fallout gives it. `karma.cpp` reaches it through
`common/peers.h`; without the movie (packaged with no Fallout install) it falls
back to Skyrim's text notice.

The movie holds Bethesda's icons, so the repo never carries a built copy:
`tools/generators/gen_fallout_karma_swf.py` composes it whenever the runtime
mod is packaged (and when a test instance is built), from the first exported
game whose `GMST.txt` names all four images and whose install has them.

## <a id="runtime"></a>Not ported yet

- The engine's own karma changes: stealing (`fKarmaModStealing`), picking an owned
  lock, and kills. New Vegas's kill rule reads four alignment settings by address
  only (decomp `actor.cpp` 142295); Fallout 3 has `fKarmaModMurderingNonEvilNPC`
  -100, `fKarmaModMurderingNonEvilCreature` -25, `fKarmaModKillingEvilActor` (exe 1,
  Fallout3.esm 100), and its rule needs Fallout3.exe disassembly.
- Karma titles (by level and alignment) and the Pip-Boy's karma-level icons on the sheet.
