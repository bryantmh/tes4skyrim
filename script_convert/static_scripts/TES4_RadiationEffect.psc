ScriptName TES4_RadiationEffect extends ActiveMagicEffect Hidden
{A FO3/FNV effect on Rad Level or Rad Resistance. On the player it moves Value
(TES4Rads or TES4RadResist) by its magnitude times Sign: at once, then each
further second of its duration (the importer makes every one last at least a
second, so the magnitude is still readable). A Recover effect moves it once and gives its
change back when it ends; a Resisted one is scaled down by the player's rad
resistance, capped at MaxResistance. LegacyRuntime keeps TES4Rads at 0 or more.
See docs/commentary/tes_runtime_radiation.md#effects}

GlobalVariable Property Value Auto
GlobalVariable Property Resistance Auto
Float Property Sign = 1.0 Auto
Bool Property Recover = False Auto
Bool Property Resisted = False Auto
Float Property MaxResistance = 85.0 Auto

Float applied = 0.0
Int ticks = 0

Float Function Amount()
  Float amount = GetMagnitude() * Sign
  If Resisted && amount > 0.0
    Float resist = Resistance.GetValue()
    If resist > MaxResistance
      resist = MaxResistance
    ElseIf resist < 0.0
      resist = 0.0
    EndIf
    amount = amount * (1.0 - resist / 100.0)
  EndIf
  Return amount
EndFunction

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akTarget != Game.GetPlayer()
    Return
  EndIf
  If Recover
    applied = Amount()
    Value.Mod(applied)
  Else
    ticks = GetDuration() as Int
    Tick()
  EndIf
EndEvent

Event OnUpdate()
  Tick()
EndEvent

Function Tick()
  Value.Mod(Amount())
  ticks -= 1
  If ticks > 0
    RegisterForSingleUpdate(1.0)
  EndIf
EndFunction

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  If Recover && applied != 0.0
    Value.Mod(-applied)
  EndIf
EndEvent
