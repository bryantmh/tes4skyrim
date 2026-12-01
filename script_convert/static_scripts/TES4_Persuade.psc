ScriptName TES4_Persuade extends TopicInfo Hidden
{Fragment of the converted "Persuasion" topic's silent line: asks
MorrowindRuntime to open its persuasion window for this speaker over Skyrim's
Dialogue Menu (mod event TES4Persuade, sent from the speaker).
See docs/commentary/morrowind_runtime.md#persuasion-in-skyrims-dialogue}

Function Fragment_1(ObjectReference akSpeakerRef)
  akSpeakerRef.SendModEvent("TES4Persuade")
EndFunction

Function Fragment_0(ObjectReference akSpeakerRef)
EndFunction
