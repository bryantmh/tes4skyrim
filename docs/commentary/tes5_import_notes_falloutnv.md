# Fallout notes and holotapes

**Code:** `tes5_import/record_types/note_falloutnv.py`,
`tes5_import/dialogue/speak_as.py` (`holotapes`, `_build_holotapes`),
`tes5_import/base/conditions_falloutnv.py` (`note_flag`),
`script_convert/commands_falloutnv.py` (`add_note`, `get_has_note`),
`script_convert/static_scripts/TES4_Note.psc`, `TES4_Notes.psc`.

FO3/FNV `NOTE` records are the Pip-Boy's Data > Notes: text notes, images,
recordings (voice) and sounds. Fallout3.esm has 840 (752 text, 18 image, 67
voice, 3 sound), FalloutNV.esm 894 (853, 5, 34, 2). Until this change they
imported as plain activators, so the player never got them and every
`AddNote`/`GetHasNote` did nothing.

## <a id="design"></a>Design

- **A note is a book.** Each `NOTE` becomes a `BOOK` with its own FormID (no
  FormID moves: the record only changes type), read in Skyrim's own book menu
  and announced by Skyrim's own "added" notice. No runtime DLL is involved.
- **Every note uses FO3/FNV's holotape model** (`Clutter\Holodisk\Holodisk01.NIF`,
  the model the source voice notes author), at the user's request.
- **The page:** a text note's text (HTML-escaped: FO3 writes `<<BEGIN FILE>>`
  in note text, which the book menu would eat as a tag); an image note's
  picture at its source texture's own size (the DDS header); a voice note the
  transcript of the line it plays; a sound note nothing.
- **Having a note is a flag, not the book.** Each note has a short global
  `TES4HasNote<EditorID>` (keyed on the note's EditorID; a master's note's
  global is adopted). The book's `TES4_Note` script sets it when the book
  first reaches the player, however it got there (picked up, from a
  container, or from `AddNote`).
  - `AddNote` gives the book only while the flag is 0, so a dropped or sold
    note never comes back from a terminal or a quest stage re-running.
  - `GetHasNote`, in scripts and in conditions (recipes, dialogue, packages),
    reads the flag, so dropping the note never undoes a quest gate.
  - Picking up a second copy of a note the player already holds removes the
    extra copy at once: no duplicates.

## <a id="holotapes"></a>Holotapes

How Fallout plays one (FNV decomp, `MapMenu`, `mapmenu.cpp:745`): only a voice
note with both a topic (`TNAM`) and a speaker (`SNAM`) plays. The Pip-Boy makes
a temporary character of the speaker, opens a conversation with the player on
the topic, takes its first line that passes, and plays every response of that
line in order, running the line's result script before and after each, 2D
(dialogue audio, volume 0.9).

Skyrim's way to have an absent speaker say a line is the
[speak-as scene](tes5_import_dialogue.md#speaker-activator-construction): a
plain `Say` on a non-actor never retires its subtitle. So each holotape topic
becomes a speak-as topic of `TES4SpeakAs`:

- one talking activator `TES4HolotapeVoice_<topic>` carrying the speaker's
  voice type, and one scene `TES4Holotape_<topic>` whose single dialogue action
  is said by the quest's `TES4Holotape` alias (an empty Optional alias, the
  most common flags of Skyrim.esm's 1,213 unfilled reference aliases);
- the topic's lines keep their speaker as `ANAM` and play through
  `SOMDialogue2D`, as every speak-as line said at the player does;
- reading the book (`OnRead`) places that activator at the player, forces it
  into the alias, and starts the scene. The previous tape's activator is
  deleted, and a tape still playing is stopped first.

A topic qualifies only when none of its lines names a different speaker by
GetIsID. FNV's `JacobstownAudioLog01` points its `TNAM` at `GREETING` (5,300
lines); turning that into a scene topic would break every greeting, so that
note keeps its text page and plays nothing. FalloutNV.esm also carries 23
leftover Fallout 3 voice notes with no `SNAM` and no lines in the file; they
never played in New Vegas either.

## <a id="not-converted"></a>Not converted

- The Pip-Boy's `UIPipBoyHolotapeStart` click before a recording.
- A note with no `FULL` stays nameless, as in Fallout's own list.
