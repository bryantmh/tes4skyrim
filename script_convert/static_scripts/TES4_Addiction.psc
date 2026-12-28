ScriptName TES4_Addiction extends Quest
{Rolls for an addiction at each dose of a chem the player takes, by Fallout's rules.
See docs/commentary/tes5_import_addiction_falloutnv.md#rules}

; The chems that can addict, and at the same place each one's withdrawal, own chance and notice.
Form[] Property Chems Auto
Spell[] Property Withdrawals Auto
Float[] Property Chances Auto
String[] Property Notices Auto
; What one dose adds to a chem whose doses add up, for how many seconds; 0 for one with a chance of its own.
Float[] Property Usages Auto
Float[] Property Seconds Auto

Sound Property Alarm Auto
ImageSpaceModifier Property Flash Auto
GlobalVariable Property TimesAddicted Auto
GlobalVariable Property TimeScale Auto
; Chem Resistant, which halves the odds.
Perk Property Resistant Auto

; What each chem's doses add up to, and the day it ends.
Float[] _used
Float[] _until

Event OnInit()
  _used = new Float[128]
  _until = new Float[128]
EndEvent

Function Took(Actor player, Form chem)
  Int i = Chems.Find(chem)
  If i < 0 || player.HasSpell(Withdrawals[i])
    Return
  EndIf
  Float odds = Chances[i]
  If Usages[i] > 0.0
    odds = Odds(i)
  EndIf
  If Resistant && player.HasPerk(Resistant)
    odds *= 0.5
  EndIf
  If odds * 100.0 > Utility.RandomInt(0, 99) && player.AddSpell(Withdrawals[i], False)
    _used[i] = 0.0
    TimesAddicted.Mod(1.0)
    Debug.Notification(Notices[i])
    If Alarm
      Alarm.Play(player)
    EndIf
    Flash.Apply()
  EndIf
EndFunction

; Adds a dose of chem i and gives the chance the sum makes: nothing up to the threshold.
Float Function Odds(Int i)
  Float threshold = Game.GetGameSettingFloat("fAddictionUsageMonitorThreshold")
  Float days = Seconds[i] * TimeScale.GetValue() / 86400.0
  Float now = Utility.GetCurrentGameTime()
  If now > _until[i]
    _used[i] = 0.0
  EndIf
  _until[i] = now + days
  _used[i] = _used[i] + Usages[i]
  Return (_used[i] - threshold) / 100.0
EndFunction
