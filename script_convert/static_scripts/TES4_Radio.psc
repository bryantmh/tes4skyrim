ScriptName TES4_Radio extends Quest
{What a script asks of a Fallout game's radio. LegacyRuntime plays the stations.
See docs/commentary/tes5_import_radio_falloutnv.md#commands}

; The station heard, counted from 1; 0 for none, below 0 while the one tuned to is out of reach.
GlobalVariable Property Tuned Auto
; The station the radio was tuned to last.
GlobalVariable Property Last Auto
; By station: its reference, and whether it broadcasts.
ObjectReference[] Property Stations Auto
GlobalVariable[] Property OnAir Auto

; SetBroadcastState: a station that goes off the air falls silent.
Function Broadcast(ObjectReference akStation, Bool abOn)
  Int i = Stations.Find(akStation)
  If i < 0
    Return
  EndIf
  OnAir[i].SetValue(abOn as Int)
  If !abOn && Tuned.GetValueInt() == i + 1
    Tuned.SetValue(0)
  EndIf
EndFunction

; GetBroadcastState: 1 while the station is on the air.
Int Function Broadcasting(ObjectReference akStation)
  Int i = Stations.Find(akStation)
  If i < 0
    Return 0
  EndIf
  Return OnAir[i].GetValueInt()
EndFunction

Function Tune(ObjectReference akStation)
  Int i = Stations.Find(akStation)
  If i >= 0
    Tuned.SetValue(i + 1)
  EndIf
EndFunction

; The station heard last, if it still broadcasts.
Function TurnOn()
  Int i = Last.GetValueInt() - 1
  If i >= 0 && OnAir[i].GetValueInt()
    Tuned.SetValue(i + 1)
  EndIf
EndFunction

Function TurnOff()
  Tuned.SetValue(0)
EndFunction
