ScriptName TMRgMove extends Quest
{What Cyrus could do in Redguard and Skyrim's player can't, played by script (the quest RGMovement):
- ropes: Redguard's ropes and chains with nothing hanging from them (MPRP) are activators (TMRgRope). The runtime
  (legacy/redguard_rope.cpp) catches the one the hands pass in a jump and swings the player on it: strafing left and
  right in turn pumps the swing, forward and back climb, and jumping (or Activate) lets go with the swing's momentum.
  This script names the ropes near and passes on the Activate key: a rope has no collision (the player
  swings through it), so the crosshair can't pick it.
- hanging: objects whose scripts test PlayerHanging (the palace chandeliers, the dwarven machines' handles, rope
  bridges) are grabbed by activating them from below; the player hangs under them, carried as they move, until
  activating again (or after 20 seconds) lets go.}

TMRgState Property RG Auto

ObjectReference hanging = None
Float hangX
Float hangY
Float hangZ
Float hangUntil
; The cell whose ropes the runtime was told of, and whether there are any.
Cell ropesIn = None
; The cell they were last gathered in, a loading screen since or not.
Cell ropesOf = None
Bool ropesNear = False

Event OnInit()
  RegisterForSingleUpdate(2.0)
EndEvent

Event OnUpdate()
  If hanging
    Hold()
    Return
  EndIf
  Actor p = Game.GetPlayer()
  GatherRopes(p.GetParentCell())
  RegisterForMenu("Loading Menu")
  If ropesNear
    RegisterForControl("Activate")
  Else
    UnregisterForControl("Activate")
  EndIf
  RegisterForSingleUpdate(2.0)
EndEvent

Float Function Dist(ObjectReference r, Float x, Float y, Float z)
  Float dx = x - r.GetPositionX()
  Float dy = y - r.GetPositionY()
  Float dz = z - r.GetPositionZ()
  Return Math.sqrt(dx * dx + dy * dy + dz * dz)
EndFunction

; ---- ropes ----

; A rope's top and length, as the runtime reads them.
String Function Hung(ObjectReference rope)
  Return rope.GetPositionX() + "|" + rope.GetPositionY() + "|" + rope.GetPositionZ() + "|" + (rope as TMRgRope).RopeLength
EndFunction

; How high Skyrim's own jump goes, which a leap off a rope adds to the swing.
Float Function LeapHeight()
  Return Game.GetPlayer().GetScale() * Game.GetGameSettingFloat("fJumpHeightMin")
EndFunction

; A rope (or RGBounce) whose cell attached or whose 3D loaded, or found in the player's cell.
Function RopeAttached(ObjectReference rope)
  ropesNear = True
  RegisterForControl("Activate")
  (rope as TMRgRope).Announce()
EndFunction

Function RopeDetached(ObjectReference rope)
  rope.SendModEvent("RGRopeFar")
EndFunction

; The ropes of the player's cell, gathered again when it changes: a save loaded beside a rope sends it no
; OnCellAttach or OnLoad (rg-74). Activators are form type 24.
Function GatherRopes(Cell here)
  If here == ropesIn
    Return
  EndIf
  ropesIn = here
  ropesNear = False
  SendModEvent("RGPlace")
  ; 1 in another place: the last one's are forgotten at once, as interiors share their coordinates.
  SendModEvent("RGRopeClear", "", (here != ropesOf) as Float)
  ropesOf = here
  RG.RopeHeld.SendModEvent("RGRopeTell")
  Int n = 0
  If here
    n = here.GetNumRefs(24)
  EndIf
  While n > 0
    n -= 1
    ObjectReference ref = here.GetNthRef(n, 24)
    If ref as TMRgRope
      RopeAttached(ref)
    EndIf
  EndWhile
  ; Those not named since the clear are forgotten.
  SendModEvent("RGRopesNamed")
EndFunction

; The runtime forgets every rope at a load.
Event OnMenuClose(String menuName)
  If menuName == "Loading Menu"
    ropesIn = None
    RegisterForSingleUpdate(0.1)
  EndIf
EndEvent

; Activating a rope: take hold of it, or let go of the one held.
Function ToggleRope(ObjectReference rope)
  If !hanging
    rope.SendModEvent("RGRopeGrab", Hung(rope), LeapHeight())
  EndIf
EndFunction

Event OnControlDown(String control)
  If Utility.IsInMenuMode() || hanging
    Return
  EndIf
  If control == "Activate" && !Game.GetPlayer().IsSwimming() && Game.IsActivateControlsEnabled()
    SendModEvent("RGRopeActivate")
  EndIf
EndEvent

; ---- hanging from objects ----

; Activating an object the player can hang from: from below, the player grabs it (and when already hanging from it,
; lets go). False when the player isn't under it (the activation is the object's own then).
Bool Function HangFrom(ObjectReference obj)
  Actor p = Game.GetPlayer()
  If hanging
    If hanging == obj
      LetGo()
      Return True
    EndIf
    Return False
  EndIf
  Float dz = obj.GetPositionZ() - p.GetPositionZ()
  If dz < 70.0 || dz > 360.0
    Return False
  EndIf
  Float dx = p.GetPositionX() - obj.GetPositionX()
  Float dy = p.GetPositionY() - obj.GetPositionY()
  Float flat = Math.sqrt(dx * dx + dy * dy)
  If flat > 48.0
    dx = dx * 48.0 / flat
    dy = dy * 48.0 / flat
  EndIf
  hanging = obj
  hangX = dx
  hangY = dy
  hangZ = -120.0
  hangUntil = Now() + 20.0
  RG.SetHanging(obj)
  Game.DisablePlayerControls(True, True, False, False, True, False, False)
  Debug.Notification("Hanging on (activate it again to let go)")
  Hold()
  Return True
EndFunction

; Held under the object, following it as its script moves it.
Function Hold()
  If !hanging
    Return
  EndIf
  If Now() > hangUntil || hanging.IsDisabled()
    LetGo()
    Return
  EndIf
  Actor p = Game.GetPlayer()
  Float x = hanging.GetPositionX() + hangX
  Float y = hanging.GetPositionY() + hangY
  Float z = hanging.GetPositionZ() + hangZ
  p.TranslateTo(x, y, z, 0.0, 0.0, p.GetAngleZ(), 300.0 + Dist(p, x, y, z) * 4.0, 0.0)
  RegisterForSingleUpdate(0.1)
EndFunction

Function LetGo()
  hanging = None
  RG.SetHanging(None)
  Game.GetPlayer().StopTranslation()
  If !RG.LockedOut()
    RG.LetGo()
  EndIf
  RegisterForSingleUpdate(0.5)
EndFunction

; The engine's clock (TMRgState.Now), read here: the real time plus the global offset a relaunch adds.
GlobalVariable clockGlobal = None
Float Function Now()
  If !clockGlobal
    clockGlobal = RG.ClockBase
  EndIf
  Return Utility.GetCurrentRealTime() + clockGlobal.GetValue()
EndFunction
