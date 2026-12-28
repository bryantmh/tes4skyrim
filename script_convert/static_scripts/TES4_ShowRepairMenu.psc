ScriptName TES4_ShowRepairMenu extends TopicInfo Hidden
{Shared fragment for converted TES4 Repair-topic INFOs: opens LegacyRuntime's
repair window when the smith's line finishes. The topic only shows while that
runtime is there (the TES4RepairOffered global).}

Function Fragment_1(ObjectReference akSpeakerRef)
  TES4Polyfill.LineBegan(akSpeakerRef, 0.0)
EndFunction

Function Fragment_0(ObjectReference akSpeakerRef)
  akSpeakerRef.SendModEvent("LegacyRuntimeRepair", "", -1.0)
  TES4Polyfill.LineEnded(akSpeakerRef, 0.0)
EndFunction
