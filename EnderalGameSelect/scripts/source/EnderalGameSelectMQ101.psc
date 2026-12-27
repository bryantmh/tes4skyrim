ScriptName EnderalGameSelectMQ101 extends TESGameSelectMQ101 Hidden
{Threads of Prophecy in Enderal: the takeover of Enderal's own MQ101.

Enderal's stage 10 (QF_MQ101.Fragment_332) is its whole new-game start: it
strips the player, offers the quick start and begins the prologue. The build
retargets that one fragment to the inherited RunTakeover, which shows the
prompt and, for Enderal, calls VanillaStart below.

See docs/commentary/enderal.md#new-game}

; Enderal's own start, run as its author wrote it. This plugin masters only
; Skyrim.esm, so the two properties Forgotten Stories binds are bound here.
Function VanillaStart()
  EnderalGameSelectTravel kept = Travel as EnderalGameSelectTravel
  If kept != None
    kept.SetAsideForEnderal()
  EndIf
  QF_MQ101 opening = (Self as Quest) as QF_MQ101
  opening.QuickStartQuest = Game.GetFormFromFile(0x0001599E, "Enderal - Forgotten Stories.esm") as _00E_MQ101_QuickStart
  opening._00E_QuickStartPrompt = Game.GetFormFromFile(0x000493CA, "Skyrim.esm") as Message
  opening.Fragment_332()
EndFunction
