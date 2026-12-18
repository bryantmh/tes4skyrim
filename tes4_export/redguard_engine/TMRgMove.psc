ScriptName TMRgMove extends Quest
{What Cyrus could do in Redguard and Skyrim's player can't, played by script (the quest RGMovement):
- ropes: Redguard's ropes and chains with nothing hanging from them (MPRP) are activators (TMRgRope). Activating one,
  or jumping at it, takes hold; the runtime (legacy/redguard_rope.cpp) swings the player on it: strafing left and right
  in turn pumps the swing, forward and back climb, and jumping (or activating it again) lets go with the swing's
  momentum. A rope within reach is caught in the air, as Cyrus caught the next rope. A rope has no collision (the
  player swings through it), so the crosshair can't pick it: pressing Activate at a rope takes hold of it.
- hanging: objects whose scripts test PlayerHanging (the palace chandeliers, the dwarven machines' handles, rope
  bridges) are grabbed by activating them from below; the player hangs under them, carried as they move, until
  activating again (or after 20 seconds) lets go.}

TMRgState Property RG Auto

; How far from a rope's line the player's hands catch it, and how high above the feet the hands are (the runtime's
; kHandHeight). The rope's own tuning: Redguard's are not in its data.
Float ropeReach = 80.0
Float handHeight = 120.0
; How far a player moved off the rope held is let go by the runtime (its kLostDistance).
Float ropeLost = 400.0
; Seconds a jump, or a rope let go, can catch a rope.
Float jumpCatch = 1.0
Float letGoCatch = 2.5

ObjectReference hanging = None
Float hangX
Float hangY
Float hangZ
Float hangUntil
ObjectReference onRope = None
; The rope just let go of, which the air after it does not catch again.
ObjectReference leftRope = None
; The ropes whose cells are attached (RopeAttached), the first attachedCount of them, and the player's cell they were
; last gathered from.
ObjectReference[] attached
Int attachedCount = 0
; Each listed rope's top and length, read once when listed: ropes never move, and reading them on every check made
; native calls per rope that outlasted a jump's 1 s catch window (rg-97: 13 ropes).
Float[] ropeX
Float[] ropeY
Float[] ropeZ
Float[] ropeLength
Cell ropesOf = None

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
  ; The runtime lets go of a rope the player was moved off (a load, a script); so does the hold here.
  If onRope && !Holding(p, onRope)
    onRope = None
    UnregisterForKey(Input.GetMappedKey("Jump"))
  EndIf
  ; Jumps are heard (the player's JumpUp animation event) only where a rope's cell is attached; the registration is
  ; renewed here, as a race change drops it.
  If attachedCount > 0
    RegisterForAnimationEvent(p, "JumpUp")
    RegisterForControl("Activate")
    RegisterForMenu("Loading Menu")
  Else
    UnregisterForAnimationEvent(p, "JumpUp")
    UnregisterForControl("Activate")
  EndIf
  RegisterForSingleUpdate(2.0)
EndEvent

; A jump: a rope within reach is caught while the player is in the air.
Event OnAnimationEvent(ObjectReference akSource, String asEventName)
  If akSource == Game.GetPlayer()
    Airborne(jumpCatch, Game.GetPlayer().GetScale() * Game.GetGameSettingFloat("fJumpHeightMin"))
  EndIf
EndEvent

; For `seconds` in the air: a rope within reach is taken hold of. A jump's `rise`
; (Skyrim's jump height) is known at once: a rope the hands reach at its top is caught then, as the checks every
; 0.1 s can miss the top (the whole jump passed between two at test speed: rg-50, the cell's ceiling rope).
Function Airborne(Float seconds, Float rise)
  Actor p = Game.GetPlayer()
  If hanging || onRope || p.IsSwimming() || RG.LockedOut()
    Return
  EndIf
  Float until = Now() + seconds
  Float fromX = p.GetPositionX()
  Float fromY = p.GetPositionY()
  Float fromZ = p.GetPositionZ()
  ObjectReference atTop = None
  If rise > 0.0
    atTop = RopeInReach(p, fromX, fromY, fromZ + rise, fromX, fromY, fromZ + rise)
  EndIf
  If atTop
    GrabRope(atTop, (atTop as TMRgRope).RopeLength)
    Return
  EndIf
  While Now() < until && !onRope && !hanging
    ObjectReference rope = RopeInReach(p, fromX, fromY, fromZ, p.GetPositionX(), p.GetPositionY(), p.GetPositionZ())
    fromX = p.GetPositionX()
    fromY = p.GetPositionY()
    fromZ = p.GetPositionZ()
    If rope
      GrabRope(rope, (rope as TMRgRope).RopeLength)
      Return
    EndIf
    Utility.Wait(0.1)
  EndWhile
EndFunction

; The rope whose line the player's hands passed within reach of from (x0, y0, z0) to (x1, y1, z1) (the feet), below
; its top and above its end: the path between two checks, so a fast fall past a rope is not missed.
ObjectReference Function RopeInReach(Actor p, Float x0, Float y0, Float z0, Float x1, Float y1, Float z1)
  Int i = 0
  While i < attachedCount
    If attached[i] != leftRope && RopePassed(ropeX[i], ropeY[i], ropeZ[i], ropeLength[i], ropeReach, x0, y0, z0, x1, y1, z1)
      Return attached[i]
    EndIf
    i += 1
  EndWhile
  Return None
EndFunction

; A rope's cell attached or its 3D loaded (TMRgRope), or found in the player's cell: it can be caught. Every rope
; listed is tested, as the nearest by origin is a rope's TOP: under rope 1 (top z 726) rope 2's top (z 232) was
; nearer, and rope 1 was never tried (rg-73).
Function RopeAttached(ObjectReference rope)
  If !attached
    ClearRopes()
  EndIf
  If attached.Find(rope) < 0 && attachedCount < attached.Length
    attached[attachedCount] = rope
    ropeX[attachedCount] = rope.GetPositionX()
    ropeY[attachedCount] = rope.GetPositionY()
    ropeZ[attachedCount] = rope.GetPositionZ()
    ropeLength[attachedCount] = (rope as TMRgRope).RopeLength
    attachedCount += 1
  EndIf
EndFunction

Function ClearRopes()
  attached = new ObjectReference[128]
  ropeX = new Float[128]
  ropeY = new Float[128]
  ropeZ = new Float[128]
  ropeLength = new Float[128]
  attachedCount = 0
EndFunction

; The ropes of the player's cell, gathered again when it changes: a save loaded beside a rope sends it no
; OnCellAttach or OnLoad (rg-74: none listed from the checkpoint). Activators are form type 24.
Function GatherRopes(Cell here)
  If here == ropesOf
    Return
  EndIf
  ropesOf = here
  ClearRopes()
  Int n = 0
  If here
    n = here.GetNumRefs(24)
  EndIf
  Int i = 0
  While i < n
    ObjectReference ref = here.GetNthRef(i, 24)
    If ref as TMRgRope
      RopeAttached(ref)
    EndIf
    i += 1
  EndWhile
EndFunction

Function RopeDetached(ObjectReference rope)
  Int i = -1
  If attached
    i = attached.Find(rope)
  EndIf
  If i >= 0
    attachedCount -= 1
    attached[i] = attached[attachedCount]
    ropeX[i] = ropeX[attachedCount]
    ropeY[i] = ropeY[attachedCount]
    ropeZ[i] = ropeZ[attachedCount]
    ropeLength[i] = ropeLength[attachedCount]
    attached[attachedCount] = None
  EndIf
EndFunction

Float Function Dist(ObjectReference r, Float x, Float y, Float z)
  Float dx = x - r.GetPositionX()
  Float dy = y - r.GetPositionY()
  Float dz = z - r.GetPositionZ()
  Return Math.sqrt(dx * dx + dy * dy + dz * dz)
EndFunction

; ---- ropes ----

; Activating a rope: take hold of it, or let go of the one held. A player no longer at the rope they held was let go
; by the runtime (moved off it by something else), and takes hold again.
Function ToggleRope(ObjectReference rope, Float length)
  Actor p = Game.GetPlayer()
  If onRope == rope && Holding(p, rope)
    LetGoRope(False)
  ElseIf !hanging
    GrabRope(rope, length)
  EndIf
EndFunction

; Whether the player is still on the rope held: within the runtime's let-go distance of its line, between its top and
; end. Its length (640 for rope 1) kept a player moved 468 off "held" after the runtime had let go, and his next Jump
; let go of nothing (rg-165).
Bool Function Holding(Actor p, ObjectReference rope)
  Float length = (rope as TMRgRope).RopeLength
  Float x = p.GetPositionX()
  Float y = p.GetPositionY()
  Float z = p.GetPositionZ()
  Return RopePassed(rope.GetPositionX(), rope.GetPositionY(), rope.GetPositionZ(), length, ropeLost, x, y, z, x, y, z)
EndFunction

; A load drops the runtime's hold (a game is loaded behind a loading screen), so the rope held here is let go too: a
; checkpoint saved on rope 1 loaded with it held here only, and Jump under it let go of nothing (rg-165).
Event OnMenuClose(String menuName)
  If menuName == "Loading Menu" && onRope
    onRope = None
    UnregisterForKey(Input.GetMappedKey("Jump"))
  EndIf
EndEvent

; Whether the player's hands, moving from feet at (x0, y0, z0) to (x1, y1, z1), came within `reach` of the line of the
; rope whose top is (rx, ry, rz), below its top and above its end: the path's closest point to the line.
Bool Function RopePassed(Float rx, Float ry, Float rz, Float length, Float reach, Float x0, Float y0, Float z0, Float x1, Float y1, Float z1)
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
  Return cx * cx + cy * cy <= reach * reach && hands <= rz && hands >= rz - length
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
  Airborne(letGoCatch, 0.0)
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
  If hanging || p.IsSwimming() || RG.LockedOut()
    Return
  EndIf
  Float x = p.GetPositionX()
  Float y = p.GetPositionY()
  Float z = p.GetPositionZ()
  ObjectReference rope = RopeInReach(p, x, y, z, x, y, z)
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
    Game.EnablePlayerControls()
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
