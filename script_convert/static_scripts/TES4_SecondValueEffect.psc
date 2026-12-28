ScriptName TES4_SecondValueEffect extends ActiveMagicEffect Hidden
{Oblivion's Fire, Frost and Shock Shield raise armor and the resistance to
their element. The effect itself raises the armor; this raises the other value
by the same amount for as long as the effect lasts.
See docs/commentary/tes5_import_magic.md#recast}

String Property ValueName Auto

Float raisedBy

Event OnEffectStart(Actor akTarget, Actor akCaster)
  raisedBy = GetMagnitude()
  akTarget.ModActorValue(ValueName, raisedBy)
EndEvent

Event OnEffectFinish(Actor akTarget, Actor akCaster)
  akTarget.ModActorValue(ValueName, -raisedBy)
EndEvent
