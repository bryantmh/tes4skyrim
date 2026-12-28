ScriptName RGBounce extends TMRgRope
{An object that throws up a player who falls 100 or more onto it (Redguard's attr_bounce_power): its place is named to
the runtime as a rope's is, which throws him (legacy/redguard_bounce.cpp).}

Float[] Property Box Auto
{Round its origin, its heading taken off: the middle x and y, the top, half the width and depth; and how far on a throw
goes.}
Float Property Height = 0.0 Auto
{How high a throw goes.}

Function Announce()
  String place = GetPositionX() + "|" + GetPositionY() + "|" + GetPositionZ() + "|" + GetAngleZ()
  Int i = 0
  While i < Box.Length
    place += "|" + Box[i]
    i += 1
  EndWhile
  SendModEvent("RGBounceNear", place, Height)
EndFunction

Event OnActivate(ObjectReference akActionRef)
EndEvent
