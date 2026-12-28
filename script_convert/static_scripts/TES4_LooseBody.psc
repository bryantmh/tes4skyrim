ScriptName TES4_LooseBody extends ObjectReference
{A loose piece that falls when a script enables it and flies when a blast hits it, as in Oblivion. Skyrim
loads a dynamic body asleep, and its explosions cannot move a heavy one.
See docs/commentary/asset_convert_collision.md#a-loose-body-enabled-in-the-air}

Event OnLoad()
  ApplyHavokImpulse(0.0, 0.0, 1.0, 0.0)
EndEvent

Event OnHit(ObjectReference akAggressor, Form akSource, Projectile akProjectile, bool abPowerAttack, bool abSneakAttack, bool abBashAttack, bool abHitBlocked)
  If !(akSource as Explosion)
    Return
  EndIf
  ObjectReference blast = Game.FindClosestReferenceOfTypeFromRef(akSource, Self, 5000.0)
  If blast
    FlyFrom(blast)
  EndIf
EndEvent

; Oblivion's blast gives a loose object 650 units a second away from its center, plus half that upward, whatever
; its mass; an impulse of magnitude M moves a body heavier than 5 at 150 * M / mass.
Function FlyFrom(ObjectReference akBlast)
  Float fromX = GetPositionX() - akBlast.GetPositionX()
  Float fromY = GetPositionY() - akBlast.GetPositionY()
  Float fromZ = GetPositionZ() - akBlast.GetPositionZ()
  Float away = Math.sqrt(fromX * fromX + fromY * fromY + fromZ * fromZ)
  If away < 1.0
    Return
  EndIf
  fromX /= away
  fromY /= away
  fromZ = fromZ / away + 0.5
  Float heavy = GetMass()
  If heavy < 5.0
    heavy = 5.0
  EndIf
  ApplyHavokImpulse(fromX, fromY, fromZ, 650.0 / 150.0 * heavy * Math.sqrt(fromX * fromX + fromY * fromY + fromZ * fromZ))
EndFunction
