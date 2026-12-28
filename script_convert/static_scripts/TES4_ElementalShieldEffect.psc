ScriptName TES4_ElementalShieldEffect extends ActiveMagicEffect Hidden
{Morrowind's Fire, Frost and Lightning Shield burn whoever strikes their bearer
in melee, for a tenth of the shield's magnitude less what the striker resists.
The effect itself raises the bearer's own resistance.
See docs/commentary/tes5_import_magic.md#elemental-shields}

; The actor value number of the shield's element: 41 fire, 42 shock, 43 frost.
Int Property Element Auto
; Morrowind's fElementalShieldMult.
Float Property Share = 0.1 Auto

Event OnHit(ObjectReference akAggressor, Form akSource, Projectile akProjectile, Bool abPowerAttack, Bool abSneakAttack, Bool abBashAttack, Bool abHitBlocked)
  Actor striker = akAggressor as Actor
  If !striker || akProjectile || !(akSource as Weapon)
    Return
  EndIf
  Float resisted = 1.25 * striker.GetActorValue("Destruction") * striker.GetActorValuePercentage("Stamina") - Utility.RandomInt(0, 99)
  If resisted < 0.0
    resisted = 0.0
  EndIf
  If Element == 41
    resisted += striker.GetActorValue("FireResist")
  ElseIf Element == 42
    resisted += striker.GetActorValue("ElectricResist")
  Else
    resisted += striker.GetActorValue("FrostResist")
  EndIf
  If resisted < 100.0
    striker.DamageActorValue("Health", Share * GetMagnitude() * (1.0 - 0.01 * resisted))
  EndIf
EndEvent
