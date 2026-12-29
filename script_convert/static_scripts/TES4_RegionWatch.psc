ScriptName TES4_RegionWatch extends ActiveMagicEffect Hidden
{One effect of the player's TES4RegionWatch ability: on while the player is in its region.
See docs/commentary/tes5_import_conditions.md#fallout-region-scripts}

GlobalVariable Property Inside Auto

Event OnEffectStart(Actor akTarget, Actor akCaster)
  Inside.SetValue(1)
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  Inside.SetValue(0)
EndEvent
