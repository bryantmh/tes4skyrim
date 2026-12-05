ScriptName TES4_WaterSource extends ObjectReference Hidden
{A FO3/FNV water source (a sink, toilet, fountain or hydrant: an activator with a
water type). Activated by the player, it gives the water's actor effect, the
spell the water names, as drinking from it does in Fallout: its healing, and
its rads through TES4_RadiationEffect.
See docs/commentary/tes_runtime_radiation.md#drinking}

Spell Property Drink Auto

Event OnActivate(ObjectReference akActionRef)
  If akActionRef == Game.GetPlayer()
    Drink.Cast(akActionRef, akActionRef)
  EndIf
EndEvent
