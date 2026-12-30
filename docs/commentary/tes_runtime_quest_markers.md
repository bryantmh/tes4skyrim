# Quest markers for games that had none

**Code:** `tes5_import/dialogue/quest_markers.py`, `tes5_import/generated/quest_targets/`,
`tes_runtime/legacy/quest_markers.cpp`, `tools/audit/redguard_places.py`,
`tools/generators/quest_target_kit.py`, `tools/dialog/journal_lines.py`.

Morrowind-format games and Redguard name no quest targets. Their objectives can carry hand-written
ones, off by default: `[QuestMarkers] Enabled` in `LegacyRuntime.ini`, "Generated Quest Markers" on the
[MCM page](tes_runtime_settings.md#mcm-page). Oblivion's, Nehrim's and Fallout's authored markers
carry no gate and always show.

## The gate

The importer writes one GLOB, `TES4QuestMarkers` (0), into each such plugin, or adopts a master's,
and every QSTA it adds carries `GetGlobalValue(TES4QuestMarkers) == 1`. LegacyRuntime.esp's own
setting global cannot be the gate: converted plugins do not master it. `<plugin>.questmarkers.json`
names the global, and the runtime writes the setting into every one loaded: at data load, on a new
game, after each load, and when the MCM changes it. Without the runtime the markers stay off.

## <a id="running-quests"></a>Quests already running in an older save

The engine fills aliases only as a quest starts, and a load restores what the save held. A journal started before
its plugin had markers therefore keeps empty aliases, and shows none with the setting on. After each load
`FillRunningQuests` walks the running quests the player has an objective of and gives every `Marker_` alias the
reference its record names (`BGSRefAlias` +0x28, a handle, with fill type 1 at +0x20) through
`ReferenceAlias.ForceRefTo`. One that holds another reference, as the old Quest Markers mod could leave behind,
is corrected too; one already right is skipped, so a save made afterwards fills nothing again.

The player keeps the way to each shown target (`PlayerCharacter` +0x5a8 on 1.6.1170, by quest) and finds it again
only when the target's conditions change, its reference moves, or the player changes place. A load finds the ways
while the aliases are still empty, and `ForceRefTo` does not disturb them, so on the first load after a launch a
filled alias alone showed nothing until the setting was switched off and on. Each fill therefore calls
`kPlayerRefreshQuestTargets` with the reference, as the engine does when a script moves one. Test this on a fresh
launch: a second load in the same session, tracking a quest or changing cell hides the fault.

Measured 2026-12-30 on `mwtest_a2_4_orders`, saved 2026-12-19: 44 aliases of 12 quests filled, the compass markers
at the same headings as when the engine starts the quest itself, and nothing refilled after a save and load.
Redguard's aliases carry other names and are not covered.

## <a id="old-mod"></a>The Quest Markers mod it replaced

Until 2026-12-26 an optional shared mod, `Quest Markers.esp`, marked the journals instead. It pointed at each NPC
whose line a page opens up and that writes a later page, which reached 3,450 of 13,151 pages, and never an item or
a place. It overrode the journal QUSTs whole, so where it is still installed its copies win and the built-in
markers do not show. Packaging the runtime deletes it from `output/`; in a mod manager the user removes it.
It also covered Sky_Main.esm and the Morroblivion compatibility patch, which have no table yet.

## <a id="authoring"></a>Authoring the targets

`generated/quest_targets/<plugin>.json` is `{quests: {quest: {objective: [target]}}}`. A Redguard
target is a placed base's EditorID, `EditorID@CELL` where it stands in several cells; the import
makes its reference persistent and stops on a target that is not placed exactly once. A Morrowind
target is an EditorID (the TES3 id) placed once, `EditorID@Cell name` for one of several placements, or
`cell:Cell name`, the door leading into it, an outdoor one first. The quest is the journal id and the
objective the page index. The import finds the plugin's own references before anything is written, makes
them persistent and lists them in `targets_formid.txt` for dependents; a master's come from its
`refs_formid.txt` and `targets_formid.txt`. A target found nowhere is left out. An override of a master's
journal carries the master's targets too.

`tools/generators/quest_target_kit.py` prepares and checks the work: per page, who or what writes the next
page and what it needs, straight from the dialogue and scripts, plus the only targets allowed. The writers'
and reviewers' rules are [quest_target_guide.md](../reference/quest_target_guide.md).

Redguard's were written by three Haiku agents (2026-12-25), 33 objectives, from the log, UESP's
walkthrough and `redguard_places.py`'s list, checked with its `--check`. Graded by hand: 28 right,
2 a marker was possible but none given, 1 near, 1 arguable, 1 wrong. All 13 answers rated "high" were
right; every fault was rated "medium".

Tamriel Rebuilt's (2026-12-25): 5,538 open pages in 79 batches, written by 20 Haiku agents; seven Sonnet
agents then judged the 1,692 answers rated medium or low and changed 370 (22%). The 3,846 rated high went in
unread. 4,854 pages in 1,133 quests have a marker; 684 have none, by choice.

The other five (2026-12-25) took 14 Haiku and three Sonnet agents; Sonnet saw only medium and low answers:

| Plugin | Open pages | Judged by Sonnet | Changed | Pages marked |
|---|---|---|---|---|
| Morrowind.esm | 2,487 | 710 | 135 | 1,435 |
| Tribunal.esm | 277 | 88 | 19 | 232 |
| Bloodmoon.esm | 390 | 110 | 11 | 343 |
| Arktwend_English.esm | 454 | 118 | 24 | 339 |
| MA_RoK_Eng v0001.esm | 75 | 42 | 6 | 47 |

Morrowind marks fewer because its last pages often carry no `Finished` flag: 625 of its 722 "no marker" answers
rated high have no later page at all. Tribunal and Bloodmoon carry copies of Morrowind's journals; a master's page
is only context in their batches, and its targets come from the master's table.

## <a id="translations"></a>Translations

A table serves every language of its game. A plugin with no table under its own file name takes the one
over half of whose quests it has as journals (`journal_table`); journal ids, page numbers and object ids
are the same in a translation. Cell names are not, so each table's `cells` lists up to nine things that
stand only in each cell its targets name. Where the plugin has no cell of that name, the one cell holding
most of them, and over half, is taken. That also covers a localized Morrowind.esm, which keeps its file name.

Measured on the German Myar Aranath (`MA_RoK_1.00.ESM`, export only): it picks the English table, three cells
are renamed, and 37 of 40 targets resolve. The other three (Esbundan's two wings, `schattenpriester erkash`)
do not exist in that version. No German Arktwend was at hand.

Skyrim shows markers only for a tracked quest, so a second quest started from the console shows none
until it is tracked in the journal.
