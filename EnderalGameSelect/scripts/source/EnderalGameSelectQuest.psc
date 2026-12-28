ScriptName EnderalGameSelectQuest extends TESGameSelectQuest
{Threads of Prophecy in Enderal. Every converted game begins as it does in
Skyrim; a character who skipped Enderal's prologue is then given what the
prologue gives: the meditation talent, a first memory point and learning
point, and the racial ability.

See docs/commentary/enderal.md#character-setup}

; True once this character was given Enderal's system by us, not its prologue.
Bool Property SystemGiven = false Auto

; Fires on a new game only. The race menu is closed by the time Wait returns.
Function BeginChosenGame()
  parent.BeginChosenGame()
  If ChosenGame != GAME_SKYRIM
    Utility.Wait(0.1)
    GiveEnderalSystem()
  EndIf
EndFunction

; Enderal's own talents and memory points stand in for a class.
Function AskMissingMenus(Int game)
EndFunction

; What _00E_MQP03_Functions.SetupPlayer and ShowSkillbookTutorial give, without
; their tutorial messages.
Function GiveEnderalSystem()
  If SystemGiven
    Return
  EndIf
  SystemGiven = true
  Actor player = Game.GetPlayer()
  Shout meditate = Game.GetFormFromFile(0x0005C231, "Skyrim.esm") as Shout
  WordOfPower word = Game.GetFormFromFile(0x0005C270, "Skyrim.esm") as WordOfPower
  player.AddShout(meditate)
  player.EquipShout(meditate)
  Game.UnlockWord(word)
  Game.TeachWord(word)
  GlobalVariable talents = Points(0x0005BCFA)
  talents.Mod(1)
  player.SetActorValue("dragonsouls", talents.GetValueInt())
  Points(0x00031ACB).Mod(1)
  UpdateRacial()
EndFunction

; Enderal's TalentPoints (0005BCFA), Lernpunkte (00031ACB).
GlobalVariable Function Points(Int formID)
  Return Game.GetFormFromFile(formID, "Skyrim.esm") as GlobalVariable
EndFunction

; One racial ability, by _00E_MQP02_Functions.AddRacialAbilites' own rule. Run
; again when the race changes: some games show their race menu long after the
; start.
Function UpdateRacial()
  If !SystemGiven
    Return
  EndIf
  Actor player = Game.GetPlayer()
  Race worn = player.GetRace()
  Int mine = 0x0001EC66
  If worn == Game.GetFormFromFile(0x00013743, "Skyrim.esm") as Race
    mine = 0x0001EC69
  ElseIf worn == Game.GetFormFromFile(0x00013746, "Skyrim.esm") as Race
    mine = 0x0001EC68
  ElseIf worn == Game.GetFormFromFile(0x00013741, "Skyrim.esm") as Race
    mine = 0x0001EC67
  EndIf
  Int id = 0x0001EC66
  While id <= 0x0001EC69
    Spell ability = Game.GetFormFromFile(id, "Enderal - Forgotten Stories.esm") as Spell
    If id != mine
      player.RemoveSpell(ability)
    ElseIf !player.HasSpell(ability)
      player.AddSpell(ability, false)
    EndIf
    id += 1
  EndWhile
EndFunction
