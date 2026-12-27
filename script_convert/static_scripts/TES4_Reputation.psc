ScriptName TES4_Reputation extends Quest
{What one New Vegas faction thinks of the player: fame and infamy, each from 0
to Most. A change shows the game's notice, and a change of rank its title.
See docs/commentary/tes5_import_reputation_falloutnv.md}

; GetReputation's types.
GlobalVariable Property Infamy Auto
GlobalVariable Property Fame Auto
; GetReputationThreshold's answers to its modes 0, 1 and 2.
GlobalVariable Property Mixed Auto
GlobalVariable Property Good Auto
GlobalVariable Property Bad Auto

String Property Called Auto
Float Property Most Auto
; The parts of Most at which ranks 1, 2 and 3 start.
Float[] Property Thresholds Auto
; What AddReputation's levels 1 to 5 are worth.
Float[] Property Bumps Auto
; The infamy of a minor and a major crime.
Float[] Property Crimes Auto
; Fame gained, fame lost, infamy gained, infamy lost.
String[] Property Notices Auto
; By infamy rank * 4 + fame rank.
String[] Property Titles Auto
String[] Property Descriptions Auto
Sound Property Better Auto
Sound Property Worse Auto

Bool _better

Float Function Get(Int aiType)
  Return Of(aiType).GetValue()
EndFunction

; GetReputationThreshold's answer to one of its modes.
Int Function Threshold(Int aiMode)
  If aiMode == 0
    Return Mixed.GetValueInt()
  ElseIf aiMode == 1
    Return Good.GetValueInt()
  EndIf
  Return Bad.GetValueInt()
EndFunction

; Sets it outright, with no notice, as SetReputation does.
Function Set(Int aiType, Float afValue)
  Of(aiType).SetValue(afValue)
  Settle()
EndFunction

Function Add(Int aiType, Int aiLevel)
  If aiLevel >= 1 && aiLevel <= 5
    Change(aiType, Bumps[aiLevel - 1])
  EndIf
EndFunction

Function Remove(Int aiType, Int aiLevel)
  If aiLevel >= 1 && aiLevel <= 5
    Change(aiType, -Bumps[aiLevel - 1])
  EndIf
EndFunction

Function Commit(Bool abMajor)
  Change(0, Crimes[abMajor as Int])
EndFunction

GlobalVariable Function Of(Int aiType)
  If aiType == 1
    Return Fame
  EndIf
  Return Infamy
EndFunction

Int Function Rank(Int aiType)
  Float part = Of(aiType).GetValue() / Most
  Int reached = 0
  While reached < 3 && part >= Thresholds[reached]
    reached += 1
  EndWhile
  Return reached
EndFunction

Function Change(Int aiType, Float afAmount)
  Int before = Rank(aiType)
  Float value = Of(aiType).GetValue() + afAmount
  If value > Most
    value = Most
  ElseIf value < 0
    value = 0
  EndIf
  Of(aiType).SetValue(value)
  Settle()
  Int notice = (1 - aiType) * 2
  If afAmount < 0
    notice += 1
  EndIf
  Debug.Notification(Called + ": " + Notices[notice])
  If Rank(aiType) != before
    _better = (afAmount > 0) == (aiType == 1)
    RegisterForSingleUpdate(0.1)
  EndIf
EndFunction

; The new title waits for the end of a fight or a talk.
Event OnUpdate()
  If Game.GetPlayer().IsInCombat() || UI.IsMenuOpen("Dialogue Menu")
    RegisterForSingleUpdate(1.0)
    Return
  EndIf
  Sound clip = Worse
  If _better
    clip = Better
  EndIf
  If clip
    clip.Play(Game.GetPlayer())
  EndIf
  Int title = Rank(0) * 4 + Rank(1)
  Debug.MessageBox(Called + "\n\n" + Titles[title] + "\n" + Descriptions[title])
EndEvent

; TESReputation::GetReputationThreshold (FNV 0x00616a90), for conditions to read.
Function Settle()
  Int pos = Rank(1)
  Int neg = Rank(0)
  Int isMixed = 0
  Int isGood = 0
  Int isBad = 0
  If pos == 0 && neg == 0
    isMixed = 1
    isGood = 1
    isBad = 1
  ElseIf pos == 1 && neg == 1
    isMixed = 3
  ElseIf pos == 3 && neg == 2
    isMixed = 2
  ElseIf pos == 3 && neg == 3
    isMixed = 5
  ElseIf pos == 2 && neg == 3
    isMixed = 2
  ElseIf pos == 2 && neg == 2
    isMixed = 4
  Else
    isGood = OneSided(pos, neg)
    isBad = OneSided(neg, pos)
  EndIf
  Mixed.SetValue(isMixed)
  Good.SetValue(isGood)
  Bad.SetValue(isBad)
EndFunction

; The answer for the side that outweighs the other, 0 for the other side.
Int Function OneSided(Int aiMore, Int aiLess)
  If aiLess == 0 && aiMore > 0
    Return aiMore + 3
  ElseIf aiLess == 1 && aiMore > 1
    Return aiMore
  EndIf
  Return 0
EndFunction
