ScriptName TMRgMove extends Quest
{What Cyrus could do in Redguard and Skyrim's player can't, played by script (the quest RGMovement):
- ledges: Redguard's Cyrus caught any ledge he jumped at and pulled himself up. The build marks the ledges of
  Redguard's places that are too high to jump onto (RGLedgeMarker, at the top edge, facing onto it); jumping at one
  within reach carries the player up onto it (controls held for the moment, TranslateTo).
- ropes: Redguard's ropes and chains with nothing hanging from them (MPRP) are activators (TMRgRope). Activating one,
  or jumping at it, takes hold; the runtime (legacy/redguard_rope.cpp) swings the player on it: strafing left and right
  in turn pumps the swing, forward and back climb, and jumping (or activating it again) lets go with the swing's
  momentum. A rope within reach is caught in the air, as Cyrus caught the next rope. A rope has no collision (the
  player swings through it), so the crosshair can't pick it: pressing Activate at a rope takes hold of it.
- hanging: objects whose scripts test PlayerHanging (the palace chandeliers, the dwarven machines' handles, rope
  bridges) are grabbed by activating them from below; the player hangs under them, carried as they move, until
  activating again (or after 20 seconds) lets go.}

TMRgState Property RG Auto
Static Property LedgeMarker Auto
{The base of the ledge markers.}
GlobalVariable Property ClimbReach Auto
{How far above the player's feet a ledge can be caught (Redguard's reach; default 240).}
FormList Property Ropes Auto
{The rope activators' bases, for catching a rope in the air.}

; How far from a rope's line the player's hands catch it, and how high above the feet the hands are (the runtime's
; kHandHeight). The rope's own tuning: Redguard's are not in its data.
Float ropeReach = 80.0
Float handHeight = 120.0
; Seconds a jump, or a rope let go, can catch a rope or a ledge.
Float jumpCatch = 1.0
Float letGoCatch = 2.5

Bool busy = False
ObjectReference hanging = None
Float hangX
Float hangY
Float hangZ
Float hangUntil
ObjectReference probe
ObjectReference onRope = None
; The rope just let go of, which the air after it does not catch again.
ObjectReference leftRope = None

Event OnInit()
  RegisterForSingleUpdate(2.0)
EndEvent

Event OnUpdate()
  If hanging
    Hold()
    Return
  EndIf
  If busy
    RegisterForSingleUpdate(0.5)
    Return
  EndIf
  Actor p = Game.GetPlayer()
  ; The runtime lets go of a rope the player was moved off (a load, a script); so does the hold here.
  If onRope && !Holding(p, onRope)
    onRope = None
    UnregisterForKey(Input.GetMappedKey("Jump"))
  EndIf
  ; Jumps are heard (the player's JumpUp animation event) only where Redguard's ledges or ropes are, within a few
  ; cells; the registration is renewed here, as a race change drops it.
  Bool ledges = LedgeMarker && Game.FindClosestReferenceOfTypeFromRef(LedgeMarker, p, 3000.0)
  Bool nearRopes = Ropes && Game.FindClosestReferenceOfAnyTypeInListFromRef(Ropes, p, 3000.0)
  If ledges || nearRopes
    RegisterForAnimationEvent(p, "JumpUp")
  Else
    UnregisterForAnimationEvent(p, "JumpUp")
  EndIf
  If nearRopes
    RegisterForControl("Activate")
  Else
    UnregisterForControl("Activate")
  EndIf
  RegisterForSingleUpdate(2.0)
EndEvent

; A jump: a rope or a ledge within reach is caught while the player is in the air.
Event OnAnimationEvent(ObjectReference akSource, String asEventName)
  If akSource == Game.GetPlayer()
    Airborne(jumpCatch)
  EndIf
EndEvent

; For `seconds` in the air: a rope within reach is taken hold of, a ledge within reach ahead climbed.
Function Airborne(Float seconds)
  Actor p = Game.GetPlayer()
  If busy || hanging || onRope || p.IsSwimming() || RG.LockedOut()
    Return
  EndIf
  Float until = Utility.GetCurrentRealTime() + seconds
  Float fromX = p.GetPositionX()
  Float fromY = p.GetPositionY()
  Float fromZ = p.GetPositionZ()
  While Utility.GetCurrentRealTime() < until && !onRope && !busy && !hanging
    ObjectReference rope = RopeInReach(p, fromX, fromY, fromZ)
    fromX = p.GetPositionX()
    fromY = p.GetPositionY()
    fromZ = p.GetPositionZ()
    If rope
      GrabRope(rope, (rope as TMRgRope).RopeLength)
      Return
    EndIf
    ObjectReference ledge = None
    If LedgeMarker
      ledge = LedgeAhead(p)
    EndIf
    If ledge
      Climb(p, ledge)
      Return
    EndIf
    Utility.Wait(0.1)
  EndWhile
EndFunction

; The rope whose line the player's hands passed within reach of since (fromX, fromY, fromZ), below its top and above
; its end: the path between two checks, so a fast fall past a rope is not missed.
ObjectReference Function RopeInReach(Actor p, Float fromX, Float fromY, Float fromZ)
  If !Ropes
    Return None
  EndIf
  ObjectReference rope = Game.FindClosestReferenceOfAnyTypeInListFromRef(Ropes, p, 1500.0)
  TMRgRope r = rope as TMRgRope
  If !r || rope == leftRope
    Return None
  EndIf
  If !RopePassed(rope, r.RopeLength, ropeReach, fromX, fromY, fromZ, p.GetPositionX(), p.GetPositionY(), p.GetPositionZ())
    Return None
  EndIf
  Return rope
EndFunction

; The ledge the player is jumping at: the nearest marker to a point just ahead of them at reaching height, within
; reach above their feet and in front of them.
ObjectReference Function LedgeAhead(Actor p)
  If !probe
    probe = p.PlaceAtMe(Game.GetFormFromFile(0x0000003B, "Skyrim.esm"), 1, True, False)
  EndIf
  Float a = p.GetAngleZ()
  probe.SetPosition(p.GetPositionX() + Math.sin(a) * 56.0, p.GetPositionY() + Math.cos(a) * 56.0, p.GetPositionZ() + 140.0)
  ObjectReference ledge = Game.FindClosestReferenceOfTypeFromRef(LedgeMarker, probe, 150.0)
  If !ledge
    Return None
  EndIf
  Float reach = 240.0
  If ClimbReach && ClimbReach.GetValue() > 0.0
    reach = ClimbReach.GetValue()
  EndIf
  Float dz = ledge.GetPositionZ() - p.GetPositionZ()
  If dz < 40.0 || dz > reach
    Return None
  EndIf
  Float h = p.GetHeadingAngle(ledge)
  If h > 70.0 || h < -70.0
    Return None
  EndIf
  Return ledge
EndFunction

; Pulled up onto the ledge: hands on its edge, then up and over onto its top.
Function Climb(Actor p, ObjectReference ledge)
  busy = True
  Game.DisablePlayerControls(True, True, False, False, True, False, False)
  Float f = ledge.GetAngleZ()
  Float sx = Math.sin(f)
  Float sy = Math.cos(f)
  Float lx = ledge.GetPositionX()
  Float ly = ledge.GetPositionY()
  Float lz = ledge.GetPositionZ()
  ; Hanging at the edge: body against the wall, hands on the top.
  Float hz = lz - 110.0
  If hz < p.GetPositionZ()
    hz = p.GetPositionZ()
  EndIf
  Float hx = lx - sx * 30.0
  Float hy = ly - sy * 30.0
  Float d = Dist(p, hx, hy, hz)
  p.TranslateTo(hx, hy, hz, 0.0, 0.0, f, 450.0, 0.0)
  Utility.Wait(d / 450.0 + 0.15)
  ; Up and over.
  Float tx = lx + sx * 26.0
  Float ty = ly + sy * 26.0
  Float tz = lz + 6.0
  d = Dist(p, tx, ty, tz)
  p.TranslateTo(tx, ty, tz, 0.0, 0.0, f, 220.0, 0.0)
  Utility.Wait(d / 220.0 + 0.1)
  p.StopTranslation()
  If !RG.LockedOut()
    Game.EnablePlayerControls()
  EndIf
  busy = False
EndFunction

Float Function Dist(ObjectReference r, Float x, Float y, Float z)
  Float dx = x - r.GetPositionX()
  Float dy = y - r.GetPositionY()
  Float dz = z - r.GetPositionZ()
  Return Math.sqrt(dx * dx + dy * dy + dz * dz)
EndFunction

; ---- ropes ----

; Activating a rope: take hold of it, or let go of the one held. A player no longer at the rope they held was let go
; by the runtime (moved off it by something else), and takes hold again; a held player is never farther from the
; rope's line than its length.
Function ToggleRope(ObjectReference rope, Float length)
  Actor p = Game.GetPlayer()
  If onRope == rope && Holding(p, rope)
    LetGoRope(False)
  ElseIf !busy && !hanging
    GrabRope(rope, length)
  EndIf
EndFunction

; Whether the player is still on the rope held: within its length of its line, between its top and end.
Bool Function Holding(Actor p, ObjectReference rope)
  Float length = (rope as TMRgRope).RopeLength
  Float x = p.GetPositionX()
  Float y = p.GetPositionY()
  Float z = p.GetPositionZ()
  Return RopePassed(rope, length, length, x, y, z, x, y, z)
EndFunction

; Whether the player's hands, moving from feet at (x0, y0, z0) to (x1, y1, z1), came within `reach` of the rope's line
; below its top and above its end: the path's closest point to the line.
Bool Function RopePassed(ObjectReference rope, Float length, Float reach, Float x0, Float y0, Float z0, Float x1, Float y1, Float z1)
  Float rx = rope.GetPositionX()
  Float ry = rope.GetPositionY()
  Float dx = x1 - x0
  Float dy = y1 - y0
  Float t = 1.0
  Float d2 = dx * dx + dy * dy
  If d2 > 0.0
    t = ((rx - x0) * dx + (ry - y0) * dy) / d2
    If t < 0.0
      t = 0.0
    ElseIf t > 1.0
      t = 1.0
    EndIf
  EndIf
  Float cx = rx - (x0 + t * dx)
  Float cy = ry - (y0 + t * dy)
  Float hands = z0 + t * (z1 - z0) + handHeight
  Return cx * cx + cy * cy <= reach * reach && hands <= rope.GetPositionZ() && hands >= rope.GetPositionZ() - length
EndFunction

; The runtime holds the player on the rope from its top (the reference's origin) down `length`.
Function GrabRope(ObjectReference rope, Float length)
  onRope = rope
  rope.SendModEvent("RGRopeGrab", rope.GetPositionX() + "|" + rope.GetPositionY() + "|" + rope.GetPositionZ() + "|" + length)
  RegisterForKey(Input.GetMappedKey("Jump"))
EndFunction

; Let go with the swing's momentum, leaping when `leap` (Skyrim's jump height, as its JumpUp sets it); the next rope
; within reach on the way is caught.
Function LetGoRope(Bool leap)
  If !onRope
    Return
  EndIf
  Float height = 0.0
  If leap
    height = Game.GetPlayer().GetScale() * Game.GetGameSettingFloat("fJumpHeightMin")
  EndIf
  onRope.SendModEvent("RGRopeLetGo", "", height)
  leftRope = onRope
  onRope = None
  UnregisterForKey(Input.GetMappedKey("Jump"))
  Airborne(letGoCatch)
  leftRope = None
EndFunction

; Activate at a rope: take hold of it; held, let go.
Event OnControlDown(String control)
  If control != "Activate" || Utility.IsInMenuMode()
    Return
  EndIf
  If onRope
    LetGoRope(False)
    Return
  EndIf
  Actor p = Game.GetPlayer()
  If busy || hanging || p.IsSwimming() || RG.LockedOut()
    Return
  EndIf
  ObjectReference rope = RopeInReach(p, p.GetPositionX(), p.GetPositionY(), p.GetPositionZ())
  If rope
    GrabRope(rope, (rope as TMRgRope).RopeLength)
  EndIf
EndEvent

Event OnKeyDown(Int keyCode)
  If onRope && !Utility.IsInMenuMode()
    LetGoRope(True)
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
  If busy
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
  hangUntil = Utility.GetCurrentRealTime() + 20.0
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
  If Utility.GetCurrentRealTime() > hangUntil || hanging.IsDisabled()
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
    Game.EnablePlayerControls()
  EndIf
  RegisterForSingleUpdate(0.5)
EndFunction
