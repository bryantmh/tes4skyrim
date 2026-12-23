ScriptName TES4_TouchCast extends Package Hidden
{OnEnd fragment of the TES4TouchCasts packages: the actor a script told to cast a
touch spell has walked up to its target, so it casts, and the alias (Slot) that
handed out the walk is emptied.
See docs/commentary/script_convert.md#a-scripted-touch-cast-walks-to-its-target}

Int Property Slot Auto
Spell Property What Auto
ObjectReference Property Target Auto

Function Fragment_0(Actor akActor)
  ReferenceAlias owner = GetOwningQuest().GetAlias(Slot) as ReferenceAlias
  If owner && owner.GetReference() == akActor
    owner.Clear()
    What.Cast(akActor, Target)
  EndIf
EndFunction
