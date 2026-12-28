ScriptName TES4_ChemTaker extends ReferenceAlias
{The player, on the addiction quest: tells it of each chem taken. Unlike an effect's start, this comes once per dose.
See docs/commentary/tes5_import_addiction_falloutnv.md#records}

Event OnObjectEquipped(Form akBaseObject, ObjectReference akReference)
  If akBaseObject as Potion
    (GetOwningQuest() as TES4_Addiction).Took(GetActorReference(), akBaseObject)
  EndIf
EndEvent
