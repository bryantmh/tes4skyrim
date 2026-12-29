ScriptName TESGameSelectQuest extends Quest Conditional
{Threads of Prophecy — detects the installed games, asks which one a new game
begins, and starts a game on request: from the MQ101 takeover on a new game,
or from the Elder Scroll's travel menu later.

Every foreign form is resolved at runtime with Game.GetFormFromFile(), so this
plugin masters only Skyrim.esm and ships to users with any subset of the
converted games installed, in any load order. A game whose plugin is absent
never appears in a menu.
See docs/commentary/tesgameselect.md}

; ---------------------------------------------------------------------------
; Plugin file names. Properties rather than literals so a repack for a renamed
; or translated plugin needs no recompile — just an xEdit property edit.
; ---------------------------------------------------------------------------
String Property OblivionPlugin     = "Oblivion.esm"         Auto
String Property MorrowindPlugin    = "Morrowind.esm"        Auto
String Property MorroblivionPlugin = "Morrowind_ob.esm"     Auto
String Property NehrimPlugin       = "Nehrim.esm"           Auto
String Property ArktwendPlugin     = "Arktwend_English.esm" Auto
String Property FalloutNVPlugin    = "FalloutNV.esm"        Auto
String Property Fallout3Plugin     = "Fallout3.esm"         Auto
String Property RedguardPlugin     = "Redguard.esm"         Auto
String Property MyarAranathPlugin  = "MA_RoK_Eng v0001.esm" Auto
String Property MyarAranathGermanPlugin = "MA_RoK_1.00.ESM"    Auto
String Property MyarAranathGermanBasePlugin = "ma_script_base.ESM" Auto

; ---------------------------------------------------------------------------
; Per-game entry points. GetFormFromFile takes a form's ID *within its own
; file*, so only the low 24 bits matter and the load order can be anything.
;
;   Oblivion      Charactergen 0002466E — stage 5 is the whole start: sets
;                 in-chargen, starts MQ01 at stage 5, and moves the player to
;                 CGPlayerStartMarker 00032AB5 in the Imperial Prison.
;   Nehrim        Charactergen 0002466E — stage 5 moves the player to
;                 PlayerMarkerStartCell 00000D33. MQ00 00000811 is the real
;                 intro driver and stops Charactergen once controls return.
;   Morroblivion  fbmwChargen 00F0A28C — stage 1 opens the prison-ship
;                 sequence; mwCGPlayerStartMarker 00F0A278 is the wake-up spot
;                 (the stage-1 fragment does NOT move the player itself).
; ---------------------------------------------------------------------------
Int Property OblivionChargenID     = 0x0002466E Auto
Int Property OblivionStartMarkerID = 0x00032AB5 Auto
Int Property OblivionChargenStage  = 5          Auto

Int Property NehrimChargenID       = 0x0002466E Auto
Int Property NehrimStartMarkerID   = 0x00000D33 Auto
Int Property NehrimMainQuestID     = 0x00000811 Auto
Int Property NehrimChargenStage    = 5          Auto
Int Property NehrimMainQuestStage  = 1          Auto
; TES4PlayerScripts, the converter's quest hosting Nehrim's player scripts. Its
; GlobalplayerScript polls every tenth of a second and starts MQ00 at stage 1
; the first time it runs, so it waits with the opening.
Int Property NehrimPlayerScriptsID = 0x0083563B Auto

Int Property MorroChargenID        = 0x00F0A28C Auto
Int Property MorroStartMarkerID    = 0x00F0A278 Auto
Int Property MorroChargenStage     = 1          Auto

; FalloutNV  VCG00 00102037 — stage 0 IS the whole opening: it moves the player
;            to VCG01PlayerStartMarkerREF 00103E6B, sets the hour, forces the
;            cemetery weather, plays the intro and advances itself to stage 90,
;            which reaches Doc Mitchell's house.
Int Property FalloutNVChargenID     = 0x00102037 Auto
Int Property FalloutNVStartMarkerID = 0x00103E6B Auto
Int Property FalloutNVChargenStage  = 0          Auto

; Fallout3   CG00 0001F388 — stage 0 IS the whole opening, as VCG00's is: it
;            moves the parents and Doctor Li to their marks, sets itself to
;            stage 5 (the birth) and moves the player to CG00PlayerStartMarker
;            00039562.
; Tale of Two Wastelands ships its own Fallout3.esm with FalloutNV.esm as a
; master, and there CG00 belongs to FalloutNV.esm (Fallout3.esm only overrides
; it), so the quest is looked up in Fallout3.esm, then FalloutNV.esm. The probe
; is CG01 (Baby Steps), a quest Fallout3.esm owns in both copies.
Int Property Fallout3ChargenID     = 0x0001F388 Auto
Int Property Fallout3StartMarkerID = 0x00039562 Auto
Int Property Fallout3ChargenStage  = 0          Auto
Int Property Fallout3ProbeID       = 0x00014E83 Auto

; Tale of Two Wastelands: the globals its scripts read to know which wasteland
; the player is in, and what its own start menu (TTWStartScript, which never
; runs here) does for a Mojave start. See: docs/commentary/tesgameselect.md#two-wastelands
String Property TTWPlugin          = "TaleOfTwoWastelands.esm" Auto
Int Property TTWInCapitalID        = 0x00001E0F Auto
Int Property TTWInMojaveID         = 0x0000DFAA Auto
Int Property MojaveCountryRadioID  = 0x0016B74C Auto
Int Property Fallout3DadNoteID     = 0x000A6A47 Auto
Int Property Fallout3MainQuestID   = 0x00014E87 Auto
Int Property Fallout3VaultDoorID   = 0x00067944 Auto
Int Property Fallout3SunBlindID    = 0x000ACD96 Auto

; Redguard   RGStart 009AEC6B — no stage: starting it gives Cyrus's starting
;            inventory (TMRgStart), and RGStartMarker 00436EFC is WORLD.INI's
;            start (START, marker 0) on Brennan's boat. The opening is the START
;            scene's own scripts, run when its cell loads.
; See: docs/commentary/tesgameselect.md#redguard
Int Property RedguardStartID       = 0x009AEC6B Auto
Int Property RedguardStartMarkerID = 0x00436EFC Auto
; GLOB RGNewCharacter: RGStart shows the race menu at the docks when it is 1.
Int Property RedguardNewCharacterID = 0x00B49FA3 Auto

; Vanilla Morrowind has NO chargen quest and NO start marker to move to: the
; opening is object scripts, set running by the TES3 global CharGenState. The
; `Main` start script polls `CharGenState == 1` and launches `CharGen`, which
; positions the player itself (`PositionCell ... "Imperial Prison Ship"`).
; See: docs/commentary/morrowind_runtime.md#vanilla-morrowind-chargen
;
; 🛑 The probe must be a BASE record, like every other game's chargen quest —
; MWJ_A1_1_FindSpymaster, the main quest's opening journal. GetFormFromFile
; resolves a non-persistent REFR only while its cell is loaded, and the
; selector runs from Skyrim's holding cell, so a placed reference answers None
; however the load order looks and the game is never offered.
Int Property MorrowindProbeID        = 0x00192940 Auto
Int Property MorrowindChargenStateID = 0x006472DD Auto

; Arktwend is a TES3 total conversion and starts the same way: its own `Main`
; polls its own CharGenState, and its `CharGen` moves the player to
; "Melee, Monastery". The GLOB is a base record, so it is the probe as well.
Int Property ArktwendChargenStateID  = 0x006472DD Auto

; Myar Aranath is a TES3 total conversion too: `Main` polls its CharGenState.
; The English translation is one merged master; the German original keeps it
; in MA_RoK_1.00.ESM (over ma_script_base.ESM). One button begins whichever is
; loaded, English first: the two never load together.
Int Property MyarAranathChargenStateID = 0x006472DD Auto

; ---------------------------------------------------------------------------
; Starting equipment: what each game's own player record carried, added and
; worn. The inventory is never cleared.
; See: docs/commentary/tesgameselect.md#starting-equipment
;
;   Oblivion      WristIrons + the Sack Cloth shirt/pants/sandals
;                 (Oblivion.esm NPC_ 00000007).
;   Nehrim        Flickweste / Geschnürte Lederhose / Jägermokassins worn,
;                 plus torch, Tagebuch and the anonymous MQ00 note carried
;                 (Nehrim.esm NPC_ 00000007).
;   Morroblivion  Morrowind_ob.esm does not override the player record, so a
;                 TES4 Morroblivion prisoner inherited Oblivion's set.
;   Morrowind     common shirt / pants / shoes (Morrowind.esm `Player`).
;   Arktwend      the same three plus common_robe_02_rr (Arktwend's own
;                 `Player`); the robe is put on last so it is the one worn.
;   Myar Aranath  English: common shirt / pants / shoes (its own `Player`).
;                 German: common_shirt_02 / common_pants_03_c /
;                 common_shoes_05 and 50 Gold_001 (MA_RoK_1.00.ESM `Player`;
;                 Gold_001 is ma_script_base.ESM's, which RoK overrides).
;   FalloutNV     nothing: VCG00 stage 0 removes the Pip-Boy, the only item
;                 its player record carries.
;   Fallout3      nothing: the player is born, and the CG quests hand out the
;                 vault suit and Pip-Boy as the years pass.
; ---------------------------------------------------------------------------
Int Property OblivionWristIronsID  = 0x000BE335 Auto
Int Property OblivionShirtID       = 0x00027319 Auto
Int Property OblivionPantsID       = 0x00027318 Auto
Int Property OblivionShoesID       = 0x0002731A Auto

Int Property NehrimShirtID         = 0x0002ECAD Auto
Int Property NehrimPantsID         = 0x000229AB Auto
Int Property NehrimShoesID         = 0x0001C82B Auto
Int Property NehrimTorchID         = 0x00000D49 Auto
Int Property NehrimDiaryID         = 0x00000B96 Auto
Int Property NehrimNoteID          = 0x00000AED Auto

Int Property MorrowindShirtID      = 0x007E3DE2 Auto
Int Property MorrowindPantsID      = 0x00A5FBF7 Auto
Int Property MorrowindShoesID      = 0x00C73369 Auto

Int Property ArktwendShirtID       = 0x007E3DE2 Auto
Int Property ArktwendPantsID       = 0x00A5FBF7 Auto
Int Property ArktwendShoesID       = 0x00C73369 Auto
Int Property ArktwendRobeID        = 0x00B75B56 Auto

Int Property MyarAranathShirtID    = 0x007E3DE2 Auto
Int Property MyarAranathPantsID    = 0x00A5FBF7 Auto
Int Property MyarAranathShoesID    = 0x00C73369 Auto

Int Property MyarAranathGermanShirtID = 0x00C1F458 Auto
Int Property MyarAranathGermanPantsID = 0x00D9623A Auto
Int Property MyarAranathGermanShoesID = 0x00B5F083 Auto
Int Property MyarAranathGermanGoldID  = 0x003FC70C Auto
Int Property MyarAranathGermanGold    = 50         Auto

; ---------------------------------------------------------------------------
; The new-game prompt. A MESG's buttons are fixed at authoring time, so each
; converted game's button carries a GetGlobalValue(<its Has global>) == 1
; condition (vanilla dunMiddenNamesMenuMSG does exactly this). Hidden buttons
; do NOT renumber the rest — Show() returns the button's own index — so the
; returned index is the GAME_* id. The DESC prologue cannot be conditioned, so
; there is one variant per installed set: entry [installedMask] of Menus.
; ---------------------------------------------------------------------------
FormList Property Menus Auto

GlobalVariable Property HasSkyrim       Auto
GlobalVariable Property HasOblivion     Auto
GlobalVariable Property HasMorrowind    Auto
GlobalVariable Property HasMorroblivion Auto
GlobalVariable Property HasNehrim       Auto
GlobalVariable Property HasArktwend     Auto
GlobalVariable Property HasFalloutNV    Auto
GlobalVariable Property HasFallout3     Auto
GlobalVariable Property HasRedguard     Auto
GlobalVariable Property HasMyarAranath  Auto

; Set true the moment the prompt has been shown, so a second entry (quest
; restart, re-add on an existing save, a stray SetStage) can never re-ask.
Bool Property HasRun = false Auto Conditional

; The game the new game began with, as a GAME_* id.
Int Property ChosenGame = 0 Auto Conditional

; True from the moment the prompt is shown until the takeover has started the
; chosen game. ChosenGame reads Skyrim (0) meanwhile, so nothing may take it
; as the answer yet.
Bool Property Selecting = false Auto

; Game identifiers, in the button order the MESGs declare. Vvardenfell is
; vanilla Morrowind or Morroblivion, whichever is loaded: the two never load
; together, so they share one button, one id and one return point.
Int Property GAME_SKYRIM       = 0 AutoReadOnly
Int Property GAME_OBLIVION     = 1 AutoReadOnly
Int Property GAME_VVARDENFELL  = 2 AutoReadOnly
Int Property GAME_NEHRIM       = 3 AutoReadOnly
Int Property GAME_ARKTWEND     = 4 AutoReadOnly
Int Property GAME_FALLOUTNV    = 5 AutoReadOnly
Int Property GAME_FALLOUT3     = 6 AutoReadOnly
Int Property GAME_REDGUARD     = 7 AutoReadOnly
Int Property GAME_MYARARANATH  = 8 AutoReadOnly

Int Property DARK_ELF_RACE = 0x00013742 AutoReadOnly
Int Property IMPERIAL_RACE = 0x00013744 AutoReadOnly
Int Property REDGUARD_RACE = 0x00013748 AutoReadOnly

String Property RACE_MENU = "RaceSex Menu" AutoReadOnly
String Property RACE_LIST = "_root.RaceSexMenuBaseInstance.RaceSexPanelsInstance._SubList1" AutoReadOnly
String Property SLIDER_LIST = "_root.RaceSexMenuBaseInstance.RaceSexPanelsInstance._SubList2" AutoReadOnly
Int Property SKYRIM_PRESETS = 10 AutoReadOnly
Int Property GAME_COUNT        = 9 AutoReadOnly

; The GAME_* numbering this save was written with. Older saves are renumbered
; once by MigrateIds(): 0 is the first numbering, 1 the one with two
; Vvardenfells.
; See: docs/commentary/tesgameselect.md#id-migration
Int Property IdVersion  = 0 Auto
Int Property ID_VERSION = 2 AutoReadOnly

; Number of games offered, counting Skyrim. 1 means "Skyrim only" — no prompt.
Int gameCount

; Bitmask of the installed gated games: bit 0 Oblivion, 1 Vvardenfell,
; 2 Nehrim, 3 Arktwend, 4 FalloutNV, 5 Fallout3, 6 Redguard, 7 Myar Aranath.
Int installedMask

; ---------------------------------------------------------------------------
; Selection: show the prompt and record the choice. Called ONLY from the MQ101
; stage-0 takeover, which runs exactly once per new game.
; ---------------------------------------------------------------------------
Function RunSelection()
  If HasRun
    Return
  EndIf
  HasRun = true
  Selecting = true
  IdVersion = ID_VERSION

  DetectInstalledGames()
  If gameCount <= 1
    ChosenGame = GAME_SKYRIM
    Return
  EndIf

  Int game = (Menus.GetAt(installedMask) as Message).Show()
  ; A mod-added button or a cancelled menu is treated as Skyrim, the safe
  ; direction: it leaves the vanilla start intact.
  If game < GAME_OBLIVION || game >= GAME_COUNT
    game = GAME_SKYRIM
  EndIf
  ChosenGame = game
EndFunction

Bool Function ChoseSkyrim()
  Return ChosenGame == GAME_SKYRIM
EndFunction

; Renumber a save written under an older numbering; returns that numbering's
; version, which the travel quest needs for its own arrays.
Int Function MigrateIds()
  Int from = IdVersion
  If from != ID_VERSION
    If HasRun
      ChosenGame = RenumberedId(ChosenGame, from)
    EndIf
    IdVersion = ID_VERSION
  EndIf
  Return from
EndFunction

; A game id written under numbering `from`, in today's; -1 when it has none.
; Version 0: Skyrim 0, Oblivion 1, Morroblivion 2, Nehrim 3, FalloutNV 4,
; Morrowind 5, Arktwend 6. Version 1: Skyrim 0, Oblivion 1, Morrowind 2,
; Morroblivion 3, Nehrim 4, Arktwend 5, FalloutNV 6, Fallout3 7, Redguard 8.
Int Function RenumberedId(Int game, Int from)
  If from == ID_VERSION || game < 0
    Return game
  EndIf
  Int[] renumbered = new Int[9]
  renumbered[0] = GAME_SKYRIM
  renumbered[1] = GAME_OBLIVION
  renumbered[2] = GAME_VVARDENFELL
  If from == 0
    renumbered[3] = GAME_NEHRIM
    renumbered[4] = GAME_FALLOUTNV
    renumbered[5] = GAME_VVARDENFELL
    renumbered[6] = GAME_ARKTWEND
    renumbered[7] = -1
    renumbered[8] = -1
  Else
    renumbered[3] = GAME_VVARDENFELL
    renumbered[4] = GAME_NEHRIM
    renumbered[5] = GAME_ARKTWEND
    renumbered[6] = GAME_FALLOUTNV
    renumbered[7] = GAME_FALLOUT3
    renumbered[8] = GAME_REDGUARD
  EndIf
  If game >= renumbered.Length
    Return -1
  EndIf
  Return renumbered[game]
EndFunction

; ---------------------------------------------------------------------------
; Openings that start themselves. Skyrim starts every Start-Game-Enabled quest
; of every loaded plugin on every new game, and Nehrim marks its opening that
; way: Charactergen moves the player into Nehrim's start cave within about half
; a second, and Nehrim's player script starts MQ00 at stage 1. The player
; script quest is held first — stopping a quest cancels its aliases' polling —
; so nothing restarts MQ00 once it is reset. BeginNehrim restarts all three.
; See: docs/commentary/tesgameselect.md#opening-hold
; ---------------------------------------------------------------------------

; Before the choice: only what would move the player. MQ00 is left alone, as
; stopping a quest already in the journal shows it failing, and Nehrim may
; well be the choice.
Function HoldOpeningMovers()
  HoldQuest(NehrimPlayerScriptsID, NehrimPlugin, false)
  HoldQuest(NehrimChargenID, NehrimPlugin, true)
EndFunction

; Nehrim is not being played: its whole opening waits, MQ00 included. Run once
; another game is chosen, and on every load until Nehrim is begun.
Function HoldSelfStartingOpenings()
  HoldOpeningMovers()
  HoldQuest(NehrimMainQuestID, NehrimPlugin, true)
EndFunction

; After the choice: the movers again (a quest started after MQ101 was not yet
; running the first time), and MQ00 too unless Nehrim is the game begun.
Function HoldOpeningsFor(Int game)
  If game == GAME_NEHRIM
    HoldOpeningMovers()
  Else
    HoldSelfStartingOpenings()
  EndIf
EndFunction

; Reset() before Stop(): Reset does nothing on a quest that is already stopped.
; Resetting undoes whatever stage already ran, journal entries included; the
; player-script quest has no stages and is only stopped.
Function HoldQuest(Int formID, String plugin, Bool reset)
  Quest q = GetQuestFrom(formID, plugin)
  If q != None && q.IsRunning()
    If reset
      q.Reset()
    EndIf
    q.Stop()
    Debug.Trace("[TESGameSelect] held " + q + " from " + plugin + " until chosen")
  EndIf
EndFunction

; ---------------------------------------------------------------------------
; Starting a game. BeginChosenGame is the new-game path: if the chosen game
; turns out broken it resets ChosenGame to Skyrim and the takeover runs the
; vanilla opening instead. BeginGame is shared with the travel scroll, which
; skips the race menu because the character already exists.
; ---------------------------------------------------------------------------
Function BeginChosenGame()
  If ChosenGame == GAME_REDGUARD
    GlobalVariable newCharacter = \
        Game.GetFormFromFile(RedguardNewCharacterID, RedguardPlugin) as GlobalVariable
    If newCharacter != None
      newCharacter.SetValue(1.0)
    EndIf
  EndIf

  If DefaultRaceID(ChosenGame) != 0
    RegisterForMenu(RACE_MENU)
  EndIf
  If !BeginGame(ChosenGame)
    Debug.Trace("[TESGameSelect] game " + ChosenGame + " could not start; resuming Skyrim")
    ChosenGame = GAME_SKYRIM
    Return
  EndIf

  ; The TES4 engine popped the race menu (with the name prompt) on every new
  ; game; Skyrim's only shows it when a script asks. The Fallouts and the TES3
  ; games show their own from inside their openings (Doc Mitchell's
  ; reflectron, Doctor Li's gene projection, the census office), and Redguard's
  ; RGStart its own once Cyrus has landed, so asking
  ; here too would put one up before any of them had spoken.
  If ChosenGame == GAME_OBLIVION || ChosenGame == GAME_NEHRIM \
     || (ChosenGame == GAME_VVARDENFELL && HasMorrowind.GetValue() != 1.0)
    Utility.Wait(0.5)
    Game.ShowRaceMenu()
  EndIf
  AskMissingMenus(ChosenGame)
EndFunction

; The Skyrim race each game's own player record converts to; 0 for a Nord,
; the race the menu opens on by itself.
; See: docs/commentary/tesgameselect.md#default-race
Int Function DefaultRaceID(Int game)
  If game == GAME_OBLIVION || game == GAME_MYARARANATH
    Return IMPERIAL_RACE
  ElseIf game == GAME_VVARDENFELL
    Return DARK_ELF_RACE
  ElseIf game == GAME_REDGUARD
    Return REDGUARD_RACE
  EndIf
  Return 0
EndFunction

; The new character's race menu has opened: the player's own pick of a race is
; made for them. SetRace would not do: the menu takes it for a passing change
; and loads none of the race's presets.
Event OnMenuOpen(String menuName)
  Int raceID = DefaultRaceID(ChosenGame)
  If raceID != 0
    PickRace(Game.GetForm(raceID).GetName())
  EndIf
  If ChosenGame == GAME_REDGUARD
    PickAddedPreset(Game.GetForm(raceID) as Race)
  EndIf
EndEvent

; Move the menu's preset slider to its last entry once it shows this race: the
; preset the game's plugin added after Skyrim's own. Nothing where there is none.
; The menu fills in the race's sliders some time after the race itself changes.
; Invoke is queued, so each call is waited for by what it writes: the redraw copies
; the row's position to its slider, and the slider's callback copies it back. The
; list drops a row its tab does not show, so its filter is the row's own meanwhile.
Function PickAddedPreset(Race shown)
  String row = ""
  Int i = 0
  Int last = 0
  While last < SKYRIM_PRESETS && UI.IsMenuOpen(RACE_MENU)
    Utility.WaitMenuMode(0.1)
    If Game.GetPlayer().GetRace() == shown
      i = PresetRow()
      row = SLIDER_LIST + ".EntriesA." + i
      last = UI.GetInt(RACE_MENU, row + ".sliderMax")
    EndIf
  EndWhile
  If last < SKYRIM_PRESETS
    Return
  EndIf

  Int selected = UI.GetInt(RACE_MENU, SLIDER_LIST + ".iSelectedIndex")
  Int shownRows = UI.GetInt(RACE_MENU, SLIDER_LIST + ".itemFilter")
  UI.SetInt(RACE_MENU, row + ".position", last)
  UI.SetInt(RACE_MENU, SLIDER_LIST + ".iSelectedIndex", i)
  UI.SetInt(RACE_MENU, SLIDER_LIST + ".itemFilter", UI.GetInt(RACE_MENU, row + ".filterFlag"))
  UI.Invoke(RACE_MENU, SLIDER_LIST + ".UpdateList")
  WaitForPosition(SLIDER_LIST + ".SelectedEntry.SliderInstance", last)
  UI.SetInt(RACE_MENU, row + ".position", 0)
  UI.Invoke(RACE_MENU, SLIDER_LIST + ".SelectedEntry.SliderInstance.changedCallback")
  WaitForPosition(row, last)
  UI.SetInt(RACE_MENU, SLIDER_LIST + ".itemFilter", shownRows)
  UI.SetInt(RACE_MENU, SLIDER_LIST + ".iSelectedIndex", selected)
  UI.Invoke(RACE_MENU, SLIDER_LIST + ".UpdateList")
EndFunction

; Wait until this part of the race menu holds the position, or the menu closes.
Function WaitForPosition(String part, Int position)
  While UI.GetInt(RACE_MENU, part + ".position") != position && UI.IsMenuOpen(RACE_MENU)
    Utility.WaitMenuMode(0.05)
  EndWhile
EndFunction

; Where the whole-face preset is in the menu's slider list (0 before it is filled).
; Each preset is one step of that slider, from 0.
Int Function PresetRow()
  Int i = 0
  String callback = UI.GetString(RACE_MENU, SLIDER_LIST + ".EntriesA.0.callbackName")
  While callback != "" && callback != "ChangeHeadPreset"
    i += 1
    callback = UI.GetString(RACE_MENU, SLIDER_LIST + ".EntriesA." + i + ".callbackName")
  EndWhile
  Return i
EndFunction

; Move the menu's list onto the race of this name from the one above it, as the
; down key does. Nothing in another mod's race menu that has no such list.
Function PickRace(String raceName)
  Int i = 0
  Int tries = 0
  String entry = UI.GetString(RACE_MENU, RACE_LIST + ".EntriesA.0.text")
  While entry == "" && tries < 30
    Utility.WaitMenuMode(0.1)
    entry = UI.GetString(RACE_MENU, RACE_LIST + ".EntriesA.0.text")
    tries += 1
  EndWhile
  While entry != "" && entry != raceName
    i += 1
    entry = UI.GetString(RACE_MENU, RACE_LIST + ".EntriesA." + i + ".text")
  EndWhile
  If entry == raceName && i > 0
    UI.SetInt(RACE_MENU, RACE_LIST + ".iSelectedIndex", i - 1)
    UI.Invoke(RACE_MENU, RACE_LIST + ".moveListUp")
  EndIf
EndFunction

; Nehrim never asks for a class or a birthsign: Merzul's menu offers its own four
; fighting styles. The first wait ends once no menu pauses the game: after the
; race menu, on a new game.
; See: docs/commentary/morrowind_runtime.md#own-signs
Function AskMissingMenus(Int game)
  If game == GAME_NEHRIM
    Utility.Wait(0.5)
    SendModEvent("LegacyRuntimeAskChargen", NehrimPlugin, 1.0)
    SendModEvent("LegacyRuntimeAskChargen", NehrimPlugin, 2.0)
  EndIf
EndFunction

; Skyrim has neither menu: both follow the race menu its opening shows, once.
; The runtime leaves a character who has one from another game alone.
; See: docs/plans/character_sheet.md#redesign
Function AskAfterRaceMenu()
  RegisterForMenu(RACE_MENU)
EndFunction

Event OnMenuClose(String menuName)
  UnregisterForMenu(RACE_MENU)
  If ChosenGame != GAME_SKYRIM
    Return
  EndIf
  Utility.Wait(0.5)
  SendModEvent("LegacyRuntimeAskChargen", "Skyrim.esm", 1.0)
  SendModEvent("LegacyRuntimeAskChargen", "Skyrim.esm", 2.0)
EndEvent

; Start one converted game; false when its plugin or entry point is missing.
Bool Function BeginGame(Int game)
  If game == GAME_OBLIVION
    Return BeginOblivion()
  ElseIf game == GAME_VVARDENFELL
    Return BeginMorrowind() || BeginMorroblivion()
  ElseIf game == GAME_NEHRIM
    Return BeginNehrim()
  ElseIf game == GAME_ARKTWEND
    Return BeginArktwend()
  ElseIf game == GAME_FALLOUTNV
    Return BeginFalloutNV()
  ElseIf game == GAME_FALLOUT3
    Return BeginFallout3()
  ElseIf game == GAME_REDGUARD
    Return BeginRedguard()
  ElseIf game == GAME_MYARARANATH
    Return BeginMyarAranath()
  EndIf
  Return false
EndFunction

; ---------------------------------------------------------------------------
; Detection
; ---------------------------------------------------------------------------
Function DetectInstalledGames()
  gameCount = 0
  installedMask = 0

  ; Skyrim is always available and owns no mask bit: its line is unconditional.
  CountGame(SetGate(HasSkyrim, true), 0)
  CountGame(SetGate(HasOblivion, \
                    IsPluginPresent(OblivionPlugin, OblivionChargenID)), 1)
  ; One Vvardenfell button: either plugin shows it.
  Bool morrowind = SetGate(HasMorrowind, \
                           IsPluginPresent(MorrowindPlugin, MorrowindProbeID))
  Bool morroblivion = SetGate(HasMorroblivion, \
                              IsPluginPresent(MorroblivionPlugin, MorroChargenID))
  CountGame(morrowind || morroblivion, 2)
  CountGame(SetGate(HasNehrim, \
                    IsPluginPresent(NehrimPlugin, NehrimChargenID)), 4)
  CountGame(SetGate(HasArktwend, \
                    IsPluginPresent(ArktwendPlugin, ArktwendChargenStateID)), 8)
  CountGame(SetGate(HasFalloutNV, \
                    IsPluginPresent(FalloutNVPlugin, FalloutNVChargenID)), 16)
  CountGame(SetGate(HasFallout3, \
                    IsPluginPresent(Fallout3Plugin, Fallout3ProbeID)), 32)
  CountGame(SetGate(HasRedguard, \
                    IsPluginPresent(RedguardPlugin, RedguardStartID)), 64)
  Bool maEnglish = IsPluginPresent(MyarAranathPlugin, MyarAranathChargenStateID)
  CountGame(SetGate(HasMyarAranath, maEnglish || IsPluginPresent( \
                    MyarAranathGermanPlugin, MyarAranathChargenStateID)), 128)

  ; A menu that never appeared, or appeared with the wrong buttons, is ALWAYS
  ; this pass: gameCount 1 means nothing was detected.
  Debug.Trace("[TESGameSelect] detected " + gameCount + " game(s), mask " \
              + installedMask)
EndFunction

; The global drives that game's button conditions: 1 shows it, 0 hides it.
Bool Function SetGate(GlobalVariable gate, Bool present)
  If gate != None
    If present
      gate.SetValue(1.0)
    Else
      gate.SetValue(0.0)
    EndIf
  EndIf
  Return present
EndFunction

Function CountGame(Bool present, Int maskBit)
  If present
    gameCount += 1
    installedMask += maskBit
  EndIf
EndFunction

Bool Function IsPluginPresent(String plugin, Int probeID)
  ; GetFormFromFile returns None when the file is not in the load order, so a
  ; successful lookup of a form we know that file defines proves it is loaded.
  Bool found = Game.GetFormFromFile(probeID, plugin) != None
  If !found
    Debug.Trace("[TESGameSelect] " + plugin + " not found (probe " \
                + probeID + ")")
  EndIf
  Return found
EndFunction

; ---------------------------------------------------------------------------
; Per-game handoff. Each converted game's opening owns itself: we dress the
; player, move them to that game's start marker, and set the stage its own
; author wrote as "the game begins here" — then get out of the way.
; ---------------------------------------------------------------------------
; The movie the source engine played on New Game, before anything of its game.
; The converter ships it under the plugin's own name; Skyrim freezes until it
; ends or the player skips it, and a game shipped without one plays nothing.
; Letterbox is off: on, it fits the movie to the screen's width and cuts its top
; and bottom on a screen wider than the movie.
; See: docs/commentary/tesgameselect.md#letterbox
Function PlayIntro(String plugin)
  Game.PlayBink(plugin + " Intro.bik", true, true, true, false)
EndFunction

Bool Function BeginOblivion()
  Quest chargen = GetQuestFrom(OblivionChargenID, OblivionPlugin)
  If chargen == None
    Return false
  EndIf
  PlayIntro(OblivionPlugin)
  WearOblivionPrisonerSet()
  HandOff(chargen, OblivionChargenStage, \
          GetRefFrom(OblivionStartMarkerID, OblivionPlugin))
  Return true
EndFunction

Bool Function BeginMorroblivion()
  Quest chargen = GetQuestFrom(MorroChargenID, MorroblivionPlugin)
  If chargen == None
    Return false
  EndIf
  PlayIntro(MorroblivionPlugin)
  WearOblivionPrisonerSet()
  HandOff(chargen, MorroChargenStage, \
          GetRefFrom(MorroStartMarkerID, MorroblivionPlugin))
  Return true
EndFunction

Function WearOblivionPrisonerSet()
  WearFrom(OblivionPlugin, OblivionShirtID)
  WearFrom(OblivionPlugin, OblivionPantsID)
  WearFrom(OblivionPlugin, OblivionShoesID)
  WearFrom(OblivionPlugin, OblivionWristIronsID)
EndFunction

Bool Function BeginNehrim()
  Quest chargen = GetQuestFrom(NehrimChargenID, NehrimPlugin)
  If chargen == None
    Return false
  EndIf
  PlayIntro(NehrimPlugin)
  WearFrom(NehrimPlugin, NehrimShirtID)
  WearFrom(NehrimPlugin, NehrimPantsID)
  WearFrom(NehrimPlugin, NehrimShoesID)
  CarryFrom(NehrimPlugin, NehrimTorchID)
  CarryFrom(NehrimPlugin, NehrimDiaryID)
  CarryFrom(NehrimPlugin, NehrimNoteID)
  HandOff(chargen, NehrimChargenStage, \
          GetRefFrom(NehrimStartMarkerID, NehrimPlugin))

  ; MQ00 drives Nehrim's intro; its stage 2 stops Charactergen and hands the
  ; controls back. Nehrim's player script sets stage 1 only ONCE, and it may
  ; have spent that before HoldSelfStartingOpenings reset the quest, so the
  ; stage is set here. Setting a done stage again does nothing.
  Quest mq00 = GetQuestFrom(NehrimMainQuestID, NehrimPlugin)
  If mq00 != None
    If !mq00.IsRunning()
      mq00.Start()
    EndIf
    If mq00.GetStage() < NehrimMainQuestStage
      mq00.SetStage(NehrimMainQuestStage)
    EndIf
  EndIf
  Quest playerScripts = GetQuestFrom(NehrimPlayerScriptsID, NehrimPlugin)
  If playerScripts != None && !playerScripts.IsRunning()
    playerScripts.Start()
  EndIf
  Return true
EndFunction

; Tell Tale of Two Wastelands which wasteland the player is in; nothing for any
; other game or without it.
Function EnterWasteland(Int game)
  If game != GAME_FALLOUTNV && game != GAME_FALLOUT3
    Return
  EndIf
  GlobalVariable capital = Game.GetFormFromFile(TTWInCapitalID, TTWPlugin) as GlobalVariable
  GlobalVariable mojave = Game.GetFormFromFile(TTWInMojaveID, TTWPlugin) as GlobalVariable
  If capital == None || mojave == None
    Return
  EndIf
  capital.SetValue((game == GAME_FALLOUT3) as Int)
  mojave.SetValue((game == GAME_FALLOUTNV) as Int)
  If game == GAME_FALLOUTNV
    GetRefFrom(MojaveCountryRadioID, FalloutNVPlugin).Enable()
  EndIf
EndFunction

; A Mojave start has left Vault 101 behind: the player holds Dad's note, looks
; for him, and the vault's leaving moments are over. Beginning Fallout 3 itself
; takes that back, since the player is then born and walks out of the vault.
; See: docs/commentary/tesgameselect.md#two-wastelands
Function SkipVault101(Bool skip)
  If !IsPluginPresent(TTWPlugin, TTWInMojaveID)
    Return
  EndIf
  Actor player = Game.GetPlayer()
  Form note = Game.GetFormFromFile(Fallout3DadNoteID, Fallout3Plugin)
  Quest search = GetQuestFrom(Fallout3MainQuestID, Fallout3Plugin)
  ObjectReference door = GetRefFrom(Fallout3VaultDoorID, Fallout3Plugin)
  ObjectReference sun = GetRefFrom(Fallout3SunBlindID, Fallout3Plugin)
  If skip
    player.AddItem(note, 1, true)
    search.Start()
    door.Disable()
    sun.Disable()
  Else
    player.RemoveItem(note, player.GetItemCount(note), true)
    search.Stop()
    search.Reset()
    door.Enable()
    sun.Enable()
    GetRefFrom(MojaveCountryRadioID, FalloutNVPlugin).Disable()
  EndIf
EndFunction

Bool Function BeginFalloutNV()
  Quest chargen = GetQuestFrom(FalloutNVChargenID, FalloutNVPlugin)
  If chargen == None
    Return false
  EndIf
  EnterWasteland(GAME_FALLOUTNV)
  SkipVault101(true)
  HandOff(chargen, FalloutNVChargenStage, \
          GetRefFrom(FalloutNVStartMarkerID, FalloutNVPlugin))
  Return true
EndFunction

Bool Function BeginFallout3()
  Quest chargen = GetQuestFrom(Fallout3ChargenID, Fallout3Plugin)
  If chargen == None
    chargen = GetQuestFrom(Fallout3ChargenID, FalloutNVPlugin)
  EndIf
  If chargen == None
    Return false
  EndIf
  PlayIntro(Fallout3Plugin)
  EnterWasteland(GAME_FALLOUT3)
  SkipVault101(false)
  HandOff(chargen, Fallout3ChargenStage, \
          GetRefFrom(Fallout3StartMarkerID, Fallout3Plugin))
  Return true
EndFunction

Bool Function BeginRedguard()
  Quest start = GetQuestFrom(RedguardStartID, RedguardPlugin)
  If start == None
    Return false
  EndIf
  PlayIntro(RedguardPlugin)
  HandOff(start, 0, GetRefFrom(RedguardStartMarkerID, RedguardPlugin))
  Return true
EndFunction

Bool Function BeginMorrowind()
  If !BeginTes3(MorrowindPlugin, MorrowindChargenStateID)
    Return false
  EndIf
  WearFrom(MorrowindPlugin, MorrowindShirtID)
  WearFrom(MorrowindPlugin, MorrowindPantsID)
  WearFrom(MorrowindPlugin, MorrowindShoesID)
  Return true
EndFunction

Bool Function BeginArktwend()
  If !BeginTes3(ArktwendPlugin, ArktwendChargenStateID)
    Return false
  EndIf
  WearFrom(ArktwendPlugin, ArktwendShirtID)
  WearFrom(ArktwendPlugin, ArktwendPantsID)
  WearFrom(ArktwendPlugin, ArktwendShoesID)
  WearFrom(ArktwendPlugin, ArktwendRobeID)
  Return true
EndFunction

Bool Function BeginMyarAranath()
  If BeginTes3(MyarAranathPlugin, MyarAranathChargenStateID)
    WearFrom(MyarAranathPlugin, MyarAranathShirtID)
    WearFrom(MyarAranathPlugin, MyarAranathPantsID)
    WearFrom(MyarAranathPlugin, MyarAranathShoesID)
    Return true
  EndIf
  String german = MyarAranathGermanPlugin
  If !BeginTes3(german, MyarAranathChargenStateID, MyarAranathGermanBasePlugin)
    Return false
  EndIf
  WearFrom(german, MyarAranathGermanShirtID)
  WearFrom(german, MyarAranathGermanPantsID)
  WearFrom(german, MyarAranathGermanShoesID)
  Form gold = Game.GetFormFromFile(MyarAranathGermanGoldID, \
                                   MyarAranathGermanBasePlugin)
  If gold != None
    Game.GetPlayer().AddItem(gold, MyarAranathGermanGold, true)
  EndIf
  Return true
EndFunction

; A TES3 game (vanilla Morrowind, Arktwend, Myar Aranath) has no chargen quest: setting its
; CharGenState global to 1 is the whole start. `Main` then launches `CharGen`,
; which positions the player itself, so no marker is moved to and no stage is
; set. MorrowindRuntime mirrors the GLOB back into its own global space each
; tick, so a write here reaches the scripts polling it.
; See: docs/commentary/morrowind_runtime.md#vanilla-morrowind-chargen
; The intro is shipped under the game's masterless plugin: `introPlugin` names
; it where that is not `plugin`.
Bool Function BeginTes3(String plugin, Int chargenStateID, String introPlugin = "")
  GlobalVariable chargen = \
      Game.GetFormFromFile(chargenStateID, plugin) as GlobalVariable
  If chargen == None
    Return false
  EndIf
  If introPlugin == ""
    introPlugin = plugin
  EndIf
  PlayIntro(introPlugin)
  chargen.SetValue(1.0)
  Debug.Trace("[TESGameSelect] " + plugin + " CharGenState " + chargen \
              + " set to 1")
  Return true
EndFunction

Quest Function GetQuestFrom(Int formID, String plugin)
  Return Game.GetFormFromFile(formID, plugin) as Quest
EndFunction

ObjectReference Function GetRefFrom(Int formID, String plugin)
  Return Game.GetFormFromFile(formID, plugin) as ObjectReference
EndFunction

Function WearFrom(String plugin, Int formID)
  Form item = Game.GetFormFromFile(formID, plugin)
  If item != None
    Game.GetPlayer().AddItem(item, 1, true)
    Game.GetPlayer().EquipItem(item, false, true)
  EndIf
EndFunction

Function CarryFrom(String plugin, Int formID)
  Form item = Game.GetFormFromFile(formID, plugin)
  If item != None
    Game.GetPlayer().AddItem(item, 1, true)
  EndIf
EndFunction

Function HandOff(Quest chargen, Int stage, ObjectReference marker)
  ; Move first so the destination cell loads while the quest spins up. Some
  ; chargen stage scripts move the player to the same marker themselves — a
  ; redundant MoveTo is harmless — but Morroblivion's does not.
  Actor player = Game.GetPlayer()
  If marker != None
    player.MoveTo(marker)
  EndIf

  ; Let the arrival cell finish loading before the game's opening runs on it.
  Int guard = 0
  While !player.Is3DLoaded() && guard < 200
    Utility.Wait(0.1)
    guard += 1
  EndWhile

  If !chargen.IsRunning()
    chargen.Start()
  EndIf
  chargen.SetStage(stage)
EndFunction
