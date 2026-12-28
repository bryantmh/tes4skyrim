ScriptName TES4_SelfHalfEffect extends ActiveMagicEffect Hidden
{Casts SelfHalf on the caster when the spell, scroll or weapon carrying this
effect reaches its target. Skyrim gives every effect of a spell to that target,
so the effects TES3 and TES4 author as Self are a spell of their own.
See docs/commentary/tes5_import_magic.md#self-half}

Spell Property SelfHalf Auto

Event OnEffectStart(Actor akTarget, Actor akCaster)
  If akCaster
    SelfHalf.Cast(akCaster, akCaster)
  EndIf
EndEvent
