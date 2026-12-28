ScriptName LegacyRobotShutdown extends Perk Hidden
{Robotics Expert's choice on a robot: it shuts down for good.}

Function Fragment_0(ObjectReference akTargetRef, Actor akActor)
  (akTargetRef as Actor).SetUnconscious(true)
EndFunction
