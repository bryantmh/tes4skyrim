ScriptName TES4_LimbEffect extends ActiveMagicEffect Hidden
{Fallout's medicine for limbs. Each second it heals every limb by a tenth of its
magnitude, as Fallout does when no limb is chosen. The importer makes every one
last at least a second, so the magnitude is still readable.
See docs/commentary/tes_runtime_limbs.md#medicine}

;fMagicVACNoPartTargetedMult
Float Property Share = 0.1 AutoReadOnly

Actor patient
Int ticks = 0

Event OnEffectStart(Actor akTarget, Actor akCaster)
  patient = akTarget
  ticks = GetDuration() as Int
  Tick()
EndEvent

Event OnUpdate()
  Tick()
EndEvent

Function Tick()
  Float points = GetMagnitude() * Share
  Int limb = 0
  While limb < 7
    patient.RestoreActorValue(LimbName(limb), points)
    limb += 1
  EndWhile
  ticks -= 1
  If ticks > 0
    RegisterForSingleUpdate(1.0)
  EndIf
EndFunction

String Function LimbName(Int limb)
  If limb == 0
    Return "PerceptionCondition"
  ElseIf limb == 1
    Return "EnduranceCondition"
  ElseIf limb == 2
    Return "LeftAttackCondition"
  ElseIf limb == 3
    Return "RightAttackCondition"
  ElseIf limb == 4
    Return "LeftMobilityCondition"
  ElseIf limb == 5
    Return "RightMobilityCondition"
  EndIf
  Return "BrainCondition"
EndFunction
