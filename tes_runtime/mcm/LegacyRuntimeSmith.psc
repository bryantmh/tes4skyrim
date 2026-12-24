ScriptName LegacyRuntimeSmith extends TopicInfo Hidden
{The shared fragment of LegacyRuntime.esp's repair lines: Skyrim's smith opens the repair window when the line ends.}

Function Fragment_1(ObjectReference akSpeakerRef)
EndFunction

Function Fragment_0(ObjectReference akSpeakerRef)
  akSpeakerRef.SendModEvent("LegacyRuntimeRepair", "", -1.0)
EndFunction
