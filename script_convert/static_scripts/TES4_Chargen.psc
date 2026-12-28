ScriptName TES4_Chargen Hidden
{Asks MorrowindRuntime for its class or birthsign menu (kind 1 or 2) through
the plugin's TES4ChargenRequest global. The runtime takes the request by
writing minus the kind, opens the one menu every game shares, grants the
pick's spells, writes the plugin's own index of the pick + 1 into the choice
global (-1 when the plugin lists no such entry) and sets the request back to
0. Nobody taking it within a second means no runtime menu: the caller shows
its own message pages instead.
See: docs/commentary/morrowind_runtime.md#chargen-menus}

; The plugin's index of the pick; -2 for a pick it does not list, whose
; choice global is cleared; -1 when the runtime did not take the request.
Int Function Ask(GlobalVariable request, Int kind, GlobalVariable choice) Global
  If !request || !choice
    Return -1
  EndIf
  request.SetValue(kind)
  Int waited = 0
  While request.GetValue() == kind && waited < 10
    Utility.WaitMenuMode(0.1)
    waited += 1
  EndWhile
  If request.GetValue() == kind
    request.SetValue(0)
    Return -1
  EndIf
  While request.GetValue() != 0
    Utility.WaitMenuMode(0.25)
  EndWhile
  Int picked = choice.GetValue() as Int
  If picked < 0
    choice.SetValue(0)
    Return -2
  EndIf
  Return picked - 1
EndFunction

; Asks for the shared class (kind 1) or birthsign (2) menu from a game without
; one, and returns once the player has picked. The first wait ends when no menu
; pauses the game, so it follows a race menu the script just opened. The runtime
; leaves a character who has one from another game alone.
; See: docs/plans/character_sheet.md#redesign
Function AskOnce(GlobalVariable request, Int kind) Global
  If !request
    Return
  EndIf
  Utility.Wait(0.5)
  While request.GetValue() != 0
    Utility.WaitMenuMode(0.25)
  EndWhile
  Int asked = kind + 3
  request.SetValue(asked)
  Int waited = 0
  While request.GetValue() == asked && waited < 10
    Utility.WaitMenuMode(0.1)
    waited += 1
  EndWhile
  If request.GetValue() == asked
    request.SetValue(0)
  EndIf
  While request.GetValue() != 0
    Utility.WaitMenuMode(0.25)
  EndWhile
EndFunction

; Asks for the attribute screen (kind 3), a FO3/FNV SPECIAL screen's stand-in,
; and returns at once: the runtime opens it at its next tick.
; See: docs/plans/character_sheet.md#special
Function AskAttributes(GlobalVariable request) Global
  If request && request.GetValue() == 0
    request.SetValue(3)
  EndIf
EndFunction
