# The player character's voice

**Code:** `tes4_export/redguard_player_voice.py`, `tes4_export/redguard_remarks.py`, `tes5_import/dialogue/player_voice.py`,
`tes_runtime/legacy/player_voice.cpp`, `player_openers.cpp`, `player_remarks.cpp`, `player_sound.cpp`, `asset_convert/audio/audio_converter.py` (`PLAYER_VOICE`)

Redguard recorded everything Cyrus says. In a conversation his line is the topic the player picks, and Skyrim's player
is silent: until 2026-12-26 each pick went straight to the other person's answer.

**Files.** The export writes each recording once, `sound/voice/Redguard.esm/Player/<its RTX tag in hex>` (a tag has any
character and its case counts), and `player_lines.json`: each recording's length and the response (INFO, low 24 bits)
each belongs to. The import copies that list to `SKSE/Plugins/LegacyRuntime/<plugin>.playervoice.json`.

**Why the runtime.** An INFO's responses are all said by its speaker: a first response with Cyrus's recording comes out
of the other person's mouth, under their name and with their lips moving, and no condition can leave one response out
when the setting is off. A script fragment starts with the answer and cannot hold it back.

## <a id="the-pick"></a>The pick, the wait and the skip

The Dialogue Menu's `TopicClicked` selects the clicked topic (`MenuTopicManager` +0x18) and calls the function that starts it.
`player_voice.cpp` stands in for that one call: with a recording for the picked response it plays the recording and starts the
topic when it ends, 150 ms later. The other person's lines, conditions, scripts and results are the engine's own from there.

The menu's `SkipText` makes one call to cut the line being said. While Cyrus speaks, that call ends his line and starts the
answer; the next press reaches the engine and skips the answer. Measured in the talk with Tobias: he waits 5.26 s for a line of
5.07 s, the first skip starts his answer and the second skips it.

While Cyrus speaks no topic is selected. The end of the other person's last line rebuilds the topic list, and with the pick
still selected it listed that topic's follow-ups and the answer never came. The pick is held by its response and found again in the
list when the wait ends; closing the talk ends the line and forgets the pick.

**The list stays away while he speaks.** The end of a line also has the menu list the topics anew: the engine queues a message
(id 52857), and the menu's `ProcessMessage` makes one call (51515) that fills the movie's list and lets it take a pick. Until
2026-12-28 a topic picked during a greeting (Siona's, on the docks) came back 1.2 s later, bright, while Cyrus was still
saying it, and a second press picked it again and said it from the start. `player_voice.cpp` holds that one call back while he
speaks: the picked line stays on screen, dimmed, as after any other pick, and a press skips his line. The end of the answer
lists the next topics as usual. If the pick is no longer in the list when his line ends, the message is queued again, so the
menu is not left empty.

**Every Skyrim build.** On AE 1.6.1170 and SE 1.5.97 a talk was played in game: his line, then the answer and its follow-ups (2026-12-26).
The call held back was read in all three (AE `0x9145af`, SE `0x875f2d`, VR `0x8a1795`) and tried in game on AE and SE (3 of 3 talks each).
On VR 1.4.15 the hooks install and every offset was read in its code ([rows proven by hand](../reference/address_library_formats.md#hand-proven)),
but no talk was heard: its headset calibration menu stops the test world.

## <a id="openers"></a>The word before a greeting

Four men in Redguard's town have [only a greeting](tes4_export_redguard.md#only-greeters), so no topic is picked and nothing above runs. Their
scripts had Cyrus address them first: "One moment.", "Excuse me.", "A word.", "Hold up a second.", one each time in turn. The export lists those lines
by person (`openers` in the sidecar, read from the script). When the player uses one of them, `ActivateHook` (`activation.cpp`) hands the use to
`OpenerTakesActivation`: it shows the line as a message, says it, and 150 ms after its end uses the person again, who then answers with Skyrim's
own greeting. No control is taken. Using them again meanwhile cuts him short and brings the answer. The hook and every call were in the runtime
already, on every Skyrim build, so nothing new is mapped.

He says nothing as the gremlin (nor did the scripts), sneaking (that is the pickpocket's use), to the dead or to one who fights. With the
setting off the line is shown and the answer comes at once.

## <a id="setting"></a>The setting

"Cyrus speaks" in the LegacyRuntime menu (`[PlayerVoice] Enabled`). Until the player sets it, it follows the character: on for a
man, off for a woman, whose sex Skyrim's own flag on the player's record gives (`TESNPC` +0x38, bit 0).
A woman's lines are shown and not said; other people's lines that call her a man have [versions of their own](tes4_export_redguard.md#her-lines).

## <a id="remarks"></a>What Cyrus says outside a talk

**Items.** Redguard's Examine view (View, key C, in the inventory) turns an item in the hand while Cyrus says its ITEM.INI
`description`. Skyrim's inventory has the same view on the same key, its item zoom (the control `Item Zoom`): the runtime says
the item's lines as it opens, and stops them at a second press or when the inventory closes. A book has no zoom worth having,
so opening it from the inventory says them too, until it closes. In a menu they play as interface sounds
(`AudioCategoryUI`): Skyrim's voices sit under `AudioCategoryPausedDuringMenu`, and Cyrus kept silent until the inventory closed. `ShowItem` in a script opens the same view on a thing just
found: the line is shown as a message and said (`RGExamine`). Its text argument is ignored, as Redguard ignores it.

Three items say more than their description, by a list in [the engine](https://michidk.github.io/redguard-preservation/print.html)
("Item viewer"): the book of the flask (36), Iszara's journal once open (53, `iij2` to `iij8`) and Kithral's (55, `ny01` to `ny11`).
The books hold these pages now; until 2026-12-26 both journals had only the one line that describes them.
The potion lines (20, 22, 24, 26: "with", the flavor's number) go with a counter Skyrim's potions lack and are left out.

**Fights.** COMBAT.INI's taunts 0 to 14 are Cyrus's: hurt (type 2), a parry (4), dying (6), and a swing at somebody he will not
strike (10 a man, 11 a woman; `attr_npc`, `attr_woman`). Types 2, 6, 10 and 11 go through the list in order, each match ending the
search one time in four; a parry is answered one time in 129 - `attr_chatty` = 4. They are said only in Redguard's own places
and only while he is himself: the gremlin has no taunts.

**The setting** covers these and the lines his scripts have him say: the runtime keeps the global `RGCyrusSilent` at 1 while it is
off, and `TMRgSoup.Line` then only shows them. The scripts find the global next to last in `RGFlags`, which old saves hold too.
