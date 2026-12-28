# TESRuntime: journal stage text

**Code:** `tes_runtime/legacy/journal_objectives.cpp`, `tes_runtime/tes/journal_log.cpp`,
`asset_convert/ui/journal_script.py`, `asset_convert/ui/avm1.py`. The setting: `[Journal]` `StageText`, on by default
([settings](tes_runtime_settings.md)).

## <a id="journal-stage-text"></a>Journal stage text: a clicked objective shows its stage's text

**Confirmed in game** with SkyUI's journal (2026-12-28, headless AE 1.6.1170, Bleak Falls Barrow: a click, a second
click, and the MCM switch off and on). Confirmed the same day with Quest Journal Overhaul 1.3 and its own DLL (`QuestMenu`),
with clean movies the runtime loads the script into, and with movies the old mod had patched. Vortex can hold a patched
copy inside QJO's own Widescreen Patch folder, so removing the old mod does not always bring back a clean movie.

Skyrim's journal shows ONE description per quest. Clicking one of a quest's
objectives now swaps it for the text the quest had when that objective first
appeared; clicking it again brings back the current text. It works on any
quest, not only converted ones, which is why it lives in TESRuntime rather than
MorrowindRuntime.

### What the engine keeps

Read off the journal's objective builder (`0x98a6a0` on 1.6.1170, `0x92b5f0`
on 1.6.659, same offsets in both):

- The description is NOT stored text. Each quest instance's record (array at
  `TESQuest+0x38`, count `+0x48`) holds a **(stage, log entry) pair** at
  `+0x38`/`+0x3a`, overwritten at every stage that has a log entry.
  `0x392ab0(record, quest, BSString*)` turns a pair into text: `0x3d1c70`
  fetches that stage's entry, `0x392c80` fills in alias names. It reads only
  the record's instance id, stage and entry, so the runtime calls it on a
  zeroed 0x40-byte stand-in record for any pair it saved.
- A stage number alone is not enough. In vanilla Skyrim.esm 700 stages have one
  texted log entry and 26 stages in 18 quests (MQ102, DA16, MS13, CWObj ...)
  have 2-9 condition-picked alternatives, so the pair is recorded whole.
- Objectives come from the **player's** objective array (`PlayerCharacter+0x588`,
  count `+0x598` on 1.6 -- [8 later on 1.7](#player-fields-move-on-17) -- 16 bytes each: objective, instance, state), appended in
  display order. The journal walks it **newest first** and makes one row per
  entry that is: state 1, 3 or 5; for a Miscellaneous-type quest
  (`TESQuest+0xdf == 6`) state 1 only; of the selected quest and instance; and
  not flagged ORed (`objective+0x20 & 1`), whose text joins the next row.
  `ObjectiveAtRow` is that rule, headless-tested in `journal_log_test.cpp`.
- A row the movie receives carries formID, instance, status flags, target and
  text -- **no objective number**. Row position is the only exact identity, so
  the runtime rebuilds the same row list to map a clicked row back.

### <a id="player-fields-move-on-17"></a>🛑 PlayerCharacter fields sit 8 bytes later on 1.7

The offsets above are 1.6.x offsets. On 1.7.104 the same builder (id 53171,
`0x9a1e00`) reads the objective array at `+0x590` and its count at `+0x5a0`.
Read at the 1.6 offsets, the array pointer is some other field. The first poll
after a load only stores those pointers, so nothing happens until an objective
is shown. Then `RecordShown` follows one and the game crashes at
`TESRuntime.dll+0x1683C` (`mov r9, [rdi+8]` with `rdi = 0x0908070605040302`)
on the first quest to show an objective, in any game.

Paired Actor and PlayerCharacter vtable slots (380 and 400 functions) show the
extent. Every PlayerCharacter field the runtimes read moves by exactly 8:
- objectives `0x588`/`0x598`;
- jail faction `0x720` (ServeTime, PayCrimeGold);
- serve flags `0xbe5` (ServeTime).

The Actor fields the Fallout and Morrowind runtimes read (`0xb8`, `0xc8`,
`0xcc`, `0xf8`) did not move: thousands of reads are identical on both builds.
So each PlayerCharacter offset stays written as its 1.6 value and is read
through `PlayerField()` (`common/addresses.cpp`), which adds 8 from runtime
1.7 on. 1.7.104 is the only 1.7 build measured. `stable_id_check.py` only
proves ids exist on every build, so it cannot catch a field that moved.
`tests/test_player_fields.py` requires every PlayerCharacter offset read to go
through `PlayerField()`, and checks the shift against the unpacked exes when
they are present.

The pre-AE builds move them too. SE 1.5.97 reads each 8 *earlier*
(`0x580`/`0x590`, `0x718`, `0xbdd`), as every Actor field there sits 8 lower.
VR 1.4.15 has no single shift (`0xb70`/`0xb80`, `0xd10`, `0x12d5`; its
PlayerSkills is `+0x6f8` away, not `+0x5f0`), so `PlayerField()` holds VR's
proven value per field and gives 0 for any other. Read off the objective
builder's array helpers (count at array `+0x10`, 16-byte entries) and
ServeTime/PayCrimeGold in each exe; VR's ServeTime and PayCrimeGold are
slots 188 and 189 (`PlayerSlot()`).

### Recording

TESRuntime polls the player's array every 33 ms on the game's main thread
(`StartMainThreadTick`, the same timer the jails use), **paused or not**
(dialogue shows objectives with the game held), once the player stands in a
cell, and does nothing unless the array's count or newest entry changed. A new
(objective, instance) records the quest instance's current pair under (quest
FormID, objective index, instance), saved in TESRuntime's co-save record `JRNL`
with FormIDs re-resolved on load.

The first poll after a load or new game only **learns** the array: objectives
already shown were shown under text nobody recorded, so they fall back to the
current description. Two stages inside one 33 ms poll credit both objectives
to the later stage's text. Saves made while this lived in MorrowindRuntime kept
their records under its co-save (`MWJL`); TESRuntime does not read those, so
those objectives also fall back to the current description.

### <a id="script-movie"></a>The script movie

Until 2026-12-28 the converter patched the player's own journal movie into a separate mod, which had to be rebuilt and
load after every UI mod update. Now the DLL loads `Interface/TESRuntime/journal.swf` into any open movie that defines
`_global.QuestsPage` or `_global.QuestJournal`, as it does for SkyUI's item icons (`LoadScriptClip`, `movie.cpp`), and
that script does what the patch did. It arrives up to 33 ms after the journal opens, so Quest Journal Overhaul's page,
which draws its first quest as it opens, has `SetObjectives` called on it once more.

With `StageText` off the script is not loaded, and one already loaded gets "" for every row, which runs the journal's
own handler. A movie the old mod patched still works: it gets the functions, never a second script, and the log says
`DEPRECATED`. Packaging the runtime deletes the old mod's folder (`remove_retired_mods`).

### The wraps

The journal lists dispatch clicks by NAME -- `addEventListener("itemPress",
this, "onObjectiveListSelect")` -- so replacing the method on the prototype is enough. The script
replaces class methods on the prototype:

| Movie | Class | Replaced |
|---|---|---|
| Vanilla / SkyUI `quest_journal.swf` | `QuestsPage` | `onObjectiveListSelect` (outside the Miscellaneous view it did nothing; the original still runs when there is no text, keeping Misc's set-active toggle), and `SetDescriptionText` so any movie-driven reset clears the shown row |
| Quest Journal Overhaul `questjournal.swf` | `QuestJournal` | `SetObjectives`, which then gives each row clip `"objective" + index` an `onPress` (its rows took no clicks at all) |

### <a id="journal-movies-reach-the-runtime"></a>🛑 How a movie reaches the runtime: NOT `skse.plugins`

SKSE adds `_global.skse` (and `skse.plugins.<name>`) from a hook INSIDE the
engine's `GFxLoader::LoadMovie`, at `+0x1dd` (`0xfb02ed` on 1.6.1170).
Quest Journal Overhaul does not use that function: it loads `questjournal`
through CommonLibSSE's `LoadMovieEx` (its DLL carries the `GFxMovieDef*`
lambda in `QuestMenu`'s constructor), which reimplements the load, so its
movie never gets `skse` at all. The first build called
`skse.plugins.MorrowindRuntime.GetObjectiveLog`; in game every call was a
silent no-op and nothing changed on screen.

So the runtime equips movies itself. Each poll it walks MenuManager's open
menus (`+0x110`, count `+0x120`, 8-byte `IMenu*`; view at `IMenu+0x10`) and
gives any journal movie an object at
`_root.TESRT_Runtime` holding `GetObjectiveLog` and `JournalTrace`, whoever
loaded it.

Also measured: `LoadMovie` calls `CreateInstance` with `initFirstFrame = 1`
(`0xfb02c8`) BEFORE that hook, so a movie's frame-1 actions run before any
`skse` object exists even for engine-loaded movies. Frame-1 code may REPLACE
methods, but must not call the runtime.

QJO also ships a rebuilt SkyUI `quest_journal.swf` whose Quests tab closes the
journal and opens QJO's own menu, so its `QuestsPage` is never seen; patching
it too is harmless. QJO's rows are mouse-only; its movie gives them no
gamepad focus.
