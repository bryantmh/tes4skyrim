ScriptName TES4_Terminal extends ObjectReference Hidden
{A converted FO3/FNV terminal. FalloutRuntime draws its screen (the mod event
FalloutTerminal opens it on this reference) and decides what each pick shows;
this script runs a picked item's converted result script when the screen asks
for it through the movie's Pick / Ran variables. A locked terminal opens with
its password note or once hacked; with Science at 25 per step of difficulty the
screen opens on FNV's hacking puzzle, whose last failed attempt locks the
terminal out for good. The lock is the reference's own, so the HUD shows it as
a door's and a script's Lock, Unlock and SetLockLevel change it.
See: docs/commentary/tes_runtime_terminals.md#how-papyrus-and-the-dll-talk
See: docs/commentary/tes_runtime_terminals.md#hacking}

Book Property TES4Password Auto          ; the note that unlocks it (PNAM)
Int Property TES4Difficulty Auto         ; 0 Very Easy to 4 Very Hard; 5 opens only with the password
Bool Property TES4Locked Auto            ; the source terminal starts locked (a reference with no lock of its own)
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
  If TES4Opened && IsLocked()
    Lock(false) ; hacked on a save from before the lock was the reference's
  EndIf
  Float science = TES4_Attributes.ReadCustomSkill(player, TES4Science)
  Int difficulty = TES4Level()
  If TES4Opened || !TES4IsLocked() || (TES4Password && player.GetItemCount(TES4Password) > 0)
    TES4Run("", science)
  ElseIf TES4Failures > 0 || difficulty >= 5
    TES4Run("locked", science)
  ElseIf science >= difficulty * 25
    TES4Run("hack " + difficulty, science)
  Else
    Debug.Notification("A Science skill of " + difficulty * 25 + " is required to hack this terminal.")
  EndIf
EndFunction

; Locked by the reference's own lock; a reference with none (placed in play) by its base.
Bool Function TES4IsLocked()
  If IsLocked()
    Return true
  EndIf
  Return GetLockLevel() == 0 && TES4Locked
EndFunction

; GetLocked on this terminal: 2 where GetTerminalAccessResult is 2 (locked out, or
; difficulty 5) and the player holds no password note, else 1 while locked.
Int Function TES4GetLocked()
  If TES4Opened || !TES4IsLocked()
    Return 0
  ElseIf TES4Password && Game.GetPlayer().GetItemCount(TES4Password) > 0
    Return 1
  ElseIf TES4Failures > 0 || TES4Level() >= 5
    Return 2
  EndIf
  Return 1
EndFunction

; The lock's level as the terminal's difficulty (GetLockLevel's bands), else the base's.
Int Function TES4Level()
  Int level = GetLockLevel()
  If level == 0
    Return TES4Difficulty
  ElseIf level >= 255
    Return 5
  ElseIf level > 75
    Return 4
  ElseIf level > 50
    Return 3
  ElseIf level > 25
    Return 2
  ElseIf level > 1
    Return 1
  EndIf
  Return 0
EndFunction

; Open the screen (`mode` "hack <level>" or "locked" for the hacking screen), then
; run each item the player picks until it closes. A pick is ticket * 1024 + item + 1,
; new for every pick, and is answered by writing it to Ran. Hacked is opening * 4
; + 1 the moment the password is picked and + 2 the moment the last attempt fails;
; the movie outlives an opening, so only a value this opening wrote counts.
Function TES4Run(String mode, Float science)
  String menu = TES4Screen()
  SendModEvent("FalloutTerminal", mode, science)
  Int waited = 0
  While !UI.IsMenuOpen(menu) && waited < 40
    Utility.WaitMenuMode(0.05)
    waited += 1
  EndWhile
  Int done = UI.GetInt(menu, "_root.Pick")
  Int seen = UI.GetInt(menu, "_root.Hacked")
  While UI.IsMenuOpen(menu)
    Int hacked = UI.GetInt(menu, "_root.Hacked")
    If hacked != seen
      seen = hacked
      If hacked % 4 == 1
        TES4Opened = true
        Lock(false)
      ElseIf hacked % 4 == 2
        TES4Failures += 1
      EndIf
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
