ScriptName TES4_Terminal extends ObjectReference Hidden
{A converted FO3/FNV terminal. FalloutRuntime draws its screen (the mod event
FalloutTerminal opens it on this reference) and decides what each pick shows;
this script runs a picked item's converted result script when the screen asks
for it through the movie's Pick / Ran variables. A locked terminal opens with
its password note or once hacked; with Science at 25 per step of difficulty the
screen opens on FNV's hacking puzzle, whose last failed attempt locks the
terminal out for good.
See: docs/commentary/tes_runtime_terminals.md#how-papyrus-and-the-dll-talk
See: docs/commentary/tes_runtime_terminals.md#hacking}

Book Property TES4Password Auto          ; the note that unlocks it (PNAM)
Int Property TES4Difficulty Auto         ; 0 Very Easy to 4 Very Hard; 5 opens only with the password
Bool Property TES4Locked Auto            ; the source terminal starts locked
Faction Property TES4Science Auto        ; the Science stat faction (TES4_Attributes.ReadCustomSkill)

Bool TES4Opened                          ; this reference was hacked in play
Int TES4Failures                         ; failed hacks; one locks it out

String Function TES4Screen() Global
  Return "FalloutTerminalMenu"
EndFunction

Event OnActivate(ObjectReference akActionRef)
  If !IsActivationBlocked()
    TES4Open(akActionRef)
  EndIf
EndEvent

; GetTerminalAccessResult's order: the password note, then hacked or unlocked,
; then locked out (or difficulty 5), then Science enough to hack, else refused.
Function TES4Open(ObjectReference akActionRef)
  Actor player = Game.GetPlayer()
  If akActionRef != player
    Return
  EndIf
  Float science = TES4_Attributes.ReadCustomSkill(player, TES4Science)
  If !TES4Locked || TES4Opened || (TES4Password && player.GetItemCount(TES4Password) > 0)
    TES4Run("", science)
  ElseIf TES4Failures > 0 || TES4Difficulty >= 5
    TES4Run("locked", science)
  ElseIf science >= TES4Difficulty * 25
    TES4Run("hack " + TES4Difficulty, science)
  Else
    Debug.Notification("A Science skill of " + TES4Difficulty * 25 + " is required to hack this terminal.")
  EndIf
EndFunction

; Open the screen (`mode` "hack <level>" or "locked" for the hacking screen), then
; run each item the player picks until it closes. A pick is ticket * 1024 + item + 1,
; new for every pick, and is answered by writing it to Ran. Hacked reads 1 once the
; puzzle is solved and -1 once it locked the terminal out.
Function TES4Run(String mode, Float science)
  String menu = TES4Screen()
  SendModEvent("FalloutTerminal", mode, science)
  Int waited = 0
  While !UI.IsMenuOpen(menu) && waited < 40
    Utility.WaitMenuMode(0.05)
    waited += 1
  EndWhile
  Int done = UI.GetInt(menu, "_root.Pick")
  Bool failed = false
  While UI.IsMenuOpen(menu)
    Int hacked = UI.GetInt(menu, "_root.Hacked")
    If hacked > 0
      TES4Opened = true
    ElseIf hacked < 0 && !failed
      failed = true
      TES4Failures += 1
    EndIf
    Int pick = UI.GetInt(menu, "_root.Pick")
    If pick > 0 && pick != done
      done = pick
      TES4Pick(pick % 1024 - 1)
      UI.SetInt(menu, "_root.Ran", pick)
    EndIf
    Utility.WaitMenuMode(0.05)
  EndWhile
EndFunction

; Run item `item`'s converted result script; the terminal's own script overrides this.
Function TES4Pick(Int item)
EndFunction
