ScriptName TES4_WeaponAnim Hidden
{Fallout's GetWeaponAnimType: what kind of weapon an actor has in hand, by that game's own numbers.}

; Every converted Fallout weapon carries the keyword of its number. 1 is what both games answer for empty hands.
Int Function Get(Actor akActor) Global
  Weapon held = akActor.GetEquippedWeapon()
  Int kind = 11
  While held && kind > 1
    If held.HasKeywordString("TES4WeaponAnim" + kind)
      Return kind
    EndIf
    kind -= 1
  EndWhile
  Return 1
EndFunction
