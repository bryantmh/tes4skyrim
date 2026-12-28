ScriptName EnderalGameSelectTravelPlayer extends TESGameSelectTravelPlayer
{Threads of Prophecy in Enderal: the travel quest's Player alias. Keeps the
racial ability in step with the race the player wears.}

Event OnRaceSwitchComplete()
  (Travel.Selector as EnderalGameSelectQuest).UpdateRacial()
EndEvent
