ScriptName TMRgRope extends ObjectReference
{One of Redguard's ropes or chains with nothing hanging from it (MPRP), its origin at its top: activating it takes hold
of it, and activating it again lets go (TMRgMove.ToggleRope). The swing itself is the runtime's
(legacy/redguard_rope.cpp).}

TMRgMove Property Mover Auto
Float Property RopeLength = 300.0 Auto
{How far the rope hangs below its top (its origin).}

Event OnActivate(ObjectReference akActionRef)
  If akActionRef == Game.GetPlayer() && Mover
    Mover.ToggleRope(Self)
  EndIf
EndEvent

; Names it to the runtime.
Function Announce()
  SendModEvent("RGRopeNear", Mover.Hung(Self), Mover.LeapHeight())
EndFunction

; Caught in the air only while its place is attached (the runtime's flight).
Event OnCellAttach()
  Mover.RopeAttached(Self)
EndEvent

Event OnLoad()
  Mover.RopeAttached(Self)
EndEvent

Event OnCellDetach()
  Mover.RopeDetached(Self)
EndEvent

Event OnUnload()
  Mover.RopeDetached(Self)
EndEvent
