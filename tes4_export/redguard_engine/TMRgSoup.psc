ScriptName TMRgSoup extends ObjectReference
{Redguard's script engine (SOUP) for the converted scripts. Each Redguard object's compiled script becomes a script
extending this one (RgPapyrus): its code cut into blocks, Dispatch(b) running block b, which sets the next block (Go)
and, when Redguard would wait, how long (a task's time, the next frame after "end", a call's time). This script runs
them as Redguard did: a main thread from the script's entry point and, when the script has one, a second thread run
from the start every frame until "endint" (what an actor answers to whatever else it is doing); a task the script
waits on (Wait, RotateByAxis, RTX, ...) holds its thread for its time; a multitask runs alongside (WaitOnTasks waits
for those). Scripts run while their object's cell is loaded, a few times a second near the player and once a second
far away, and react at once to being activated.

Units: Redguard positions are Skyrim units (moves and distances in scripts are 256ths of one), angles 2048ths of a
turn, times tenths of a second. Every S_ function is a SOUP function of the same name acting on Who: this object, or
another one the script names (an object task, Obj), or the player.}

TMRgState Property RG Auto
Int Property EntryPoint = 0 Auto
{The main thread's first block (-1: no main thread).}
Bool Property Interrupt = False Auto
{Runs a second thread from block 0 every frame up to endint.}
Bool Property Talks = False Auto
{Skyrim's dialogue holds this object's conversations: activating it starts those, not the script's own talk.}
Bool Property Shell = False Auto
{An item's use script: runs at once on its own, then deletes itself (KillMe).}
ObjectReference[] Property Objects Auto
{The objects this script names, by the script's own index (RgPapyrus).}
FormList Property Markers Auto
{The scene's markers (MPMK), by index.}
ObjectReference[] Property Places Auto
{Where this script's LoadWorld calls lead, by call.}
ObjectReference Property Exit Auto
{The load door this script's LoadWorld opens (S_OpenDoor), this object itself where the player uses the door.}
Sound Property DoorSound Auto
{That door's own sound, where Redguard's wooden one (effect 35) is wrong for it or its script plays none.}
Bool Property Performs = False Auto
{A prop drawn with Redguard's animation groups: it plays its idle one, and those its script pushes.}
String[] Property Rest Auto
{The pose of one who idles in it from the start: the events that begin and end it.}
String[] Property Meets Auto
{The pose its script takes as it opens a talk with Cyrus: here the dialogue is open before the script gets there.}
String[] Property Rolls Auto
{One who rides a machine: the event of the clip in which it rolls. Its script's moves and turns are slides, not walks.}
Bool Property Seated Auto
{One with a seat, where a package puts them: the script moves them nowhere.}
Bool Property Breaks Auto
{A prop with health: one blow and its script finds it dead.}
Actor Property Striker Auto
{Who fights with the one weapon that breaks this prop.}
Bool Property Unseen Auto
{The object stays though its script hides it: a spot with nothing drawn the player still uses, or a creature whose own
corpse lies where Redguard shows another.}
; What a creature's stand-in must be told (docs/commentary/tes4_export_redguard.md#dead-creatures).
Float[] Property Roost Auto
{Where a creature that never takes to the air was placed (x, y, z): it stands there until it fights.}
Bool Property Answers = False Auto
{The player uses it like an object: it has no dialogue.}
Float[] Property Locations Auto
{This object's locations (x, y, z each, Skyrim units): 0 its start, then RALC's offsets.}
Float[] Property Angles Auto
{Redguard's angles (x, y, z, degrees) this object starts with, where Skyrim's alone don't tell them.}
Int[] Property UseItems Auto
{Items the script checks the player's selected item against (ActiveItem() = n), and the menu to choose among them.}
Message[] Property UseMenus Auto
GlobalVariable[] Property Picks Auto
{A talker's conversation menus: the item the player last picked in each, set by its topics (-1 none).}
Int[] Property Leaves Auto
{The item of each of those menus that ends the conversation (-1 none): taken once the player has left the dialogue.}
ObjectReference Property MyLight Auto
Bool Property ActsOnPlayer = False Auto
{Redguard's player scripts (item use scripts, COMMON): "me" is Cyrus.}
Int[] Property AttrInit Auto
{The object's starting attributes Skyrim uses (RAAT), as pairs of attribute number and value.}
Int Property SyncGroup = -1 Auto
{The synchronisation group (its scene's attr_group) as a barrier number on RG, -1 for none.}
Int Property SyncMembers = 0 Auto
{How many objects of that group take part (SyncWithGroup waits for them all).}
Int[] Property WatchedFlags Auto
{The flags this script writes that a synchronisation group it is not in reads.}
Int[] Property WatchedBy Auto
{That group's barrier number on RG, for each of WatchedFlags.}
Bool Property Hangable = False Auto
{The player can hang from it (its script tests PlayerHanging): activating it from below (TMRgMove).}
Float[] Property Footprint Auto
{Its model's outline from above round its origin (x, y, x, y..., counterclockwise, at heading 0), where its script tests
PlayerStand (redguard_footprint.py).}
Float[] Property Floors Auto
{The heights of its floors over its origin: low, high, low, high...}
Float[] Property Heights Auto
{Its model's lowest and highest point over its origin.}
Int[] Property SceneLines Auto
{Cyrus's lines (RGLines indexes) this script says, each by its scene in Scenes.}
Scene[] Property Scenes Auto
{The speak-as scene (a talking activator at this object, heard in Cyrus's head) saying each of SceneLines.}
; An indoor scene stands about Skyrim's origin, not where Redguard's numbers put it (RgPluginBuilder.CentreInteriors:
; Skyrim moves what stands 30,000 units from an interior's origin): the move, added wherever a position is worked out
; from Redguard's numbers and taken off where one is given back as them. 0 outdoors.
Float Property OffX = 0.0 Auto
Float Property OffY = 0.0 Auto

; No parameter or local here is named x, y or z: ObjectReference declares Float properties X, Y and Z (its position),
; and the compiler resolves those names to the properties, not the parameter (2026-10-29: LineUpAt(x, z, ...) "type
; mismatch", and every S_ function with such parameters read the object's position instead of its arguments).
ObjectReference Property Who Auto Hidden

Int pc0 = -2
Int pc1 = 0
Int _pc = 0
Int _cur = 0
Bool _retry = False
Int[] attrs
Bool syncWaiting = False
Int syncGen = 0
Int syncPolls = 0
Int syncIndex = 0
Int[] syncReleases
Int thread = 0
Float due0 = 0.0
Float due1 = 0.0
; Whether a thread's next run is a poll: a loop going round again (a jump back to its own block or an earlier one,
; or a Retry), which waits the poll interval (OnUpdate), not the frame Redguard gave it.
Bool polled0 = False
Bool polled1 = False
Bool _retried = False
Float _yield = 0.0
Bool busy = False
Bool loaded = False
Bool afresh = False
; It has sent the player to another place: nothing of it runs until he is back.
Bool away = False
Int myLocks = 0
Bool activated = False
Float activatedAt = 0.0
; The runs the main program has made since: a use stands a second, and until it can have come round to ask for one (8
; runs), but no more than 3 seconds. The boatman's round outlasted a second of long frames, and he took no fare.
Int activatedRuns = 0
; A use and its item, until the next round starts: a round sees one state of both from start to end
; (docs/commentary/tes4_export_redguard.md#use-at-a-round).
Bool used = False
Int usedItem = -1
Bool hookOn = True
Int[] stack0
Int[] stack1
Int sp0 = 0
Int sp1 = 0
Float startX
Float startY
Float startZ
Float startAX
Float startAY
Float startAZ
Bool started = False
Int chosenItem = -1
Int menuSel = -1
; The conversation was left in a menu no item of which ends it: the script begins anew.
Bool restart = False
Bool killed = False
Bool broken = False
; When the clip a prop was told to play ends (0: it plays its idle one).
Float clipEnds = 0.0
; A spell pushed with S_PushCast is held, its shot not gone yet.
Bool casting = False
; The idle group it plays now (-1: none, as after loading).
Int idling = -1
Bool watching = False

; ---- the engine ----

Event OnInit()
  Setup()
  If Shell
    loaded = True
    RegisterForSingleUpdate(0.05)
  ElseIf StillHere()
    ; New to a save made in this very place: neither OnLoad nor OnCellAttach comes
    ; (docs/commentary/tes4_export_redguard.md#new-script-properties).
    Begin()
  EndIf
EndEvent

Function Setup()
  If started
    Return
  EndIf
  started = True
  startX = GetPositionX()
  startY = GetPositionY()
  startZ = GetPositionZ()
  startAX = GetAngleX()
  startAY = GetAngleY()
  startAZ = GetAngleZ()
  If Exit == Self
    BlockActivation(True)
  EndIf
  pc0 = EntryPoint
  pc1 = 0
  stack0 = new Int[16]
  stack1 = new Int[16]
  attrs = new Int[128]
  If AttrInit
    Int k = 0
    While k + 1 < AttrInit.Length
      If AttrInit[k] >= 0 && AttrInit[k] < 128
        attrs[AttrInit[k]] = AttrInit[k + 1]
      EndIf
      k += 2
    EndWhile
  EndIf
EndFunction

Event OnLoad()
  Begin()
EndEvent

Event OnCellAttach()
  Begin()
EndEvent

; Hidden by a script (HideMe: disabled, its cell still there) is not unloaded: Redguard's script runs on whether its
; object shows or not. The docks' arrival (ISLAND's BOATSTAR) locks the player out, hides its boat and lets the player
; go 13 steps later: stopped by its own HideMe, it never did (2026-11-10, user: "you cant walk after opening"; the log
; of every run had its lockout taken and none given back).
; An unload that comes while the object is still with the player is not the place being left: its 3D was dropped and
; made again, or the event is a late one from the moment of arriving (events are queued and can come after the
; load's). In a new game the docks' BOATSTAR stopped for good eight seconds into its arrival that way, twice: its
; variables showed loaded False, its next step due and never run, the boat in full view and the player locked out
; (2026-11-12). Its cell could not tell: a persistent object of a worldspace is in the world's persistent cell, which
; never counts as attached.
Bool Function StillHere()
  Actor p = Game.GetPlayer()
  Cell pc = p.GetParentCell()
  ; A script holding the player locked out runs to its end however far off in his place it stands. The docks' BOATSTAR
  ; is a marker out at sea, 13,425 units from the player on the quay (read in game, 2026-11-12): past any distance
  ; limit, it stopped with the lockout held and the player could never move again. Once he is in another place its hold
  ; ends (docs/commentary/tes4_export_redguard.md#lockout).
  If myLocks > 0
    If RG.LockedOut() && (!pc || SamePlace(pc))
      Return True
    EndIf
    myLocks = 0
    RG.LeftBehind(Self)
  EndIf
  If !pc
    Return Is3DLoaded()
  EndIf
  ; The place before the 3D: Skyrim keeps the last places' in memory (docs/commentary/tes4_export_redguard.md#left-places).
  Return SamePlace(pc) && (pc.IsInterior() || Is3DLoaded() || p.GetDistance(Self) < 10000.0)
EndFunction

; Whether the player, in cell `pc`, is in this object's place: its cell inside, its worldspace outside.
Bool Function SamePlace(Cell pc)
  Cell c = GetParentCell()
  If pc.IsInterior() || (c && c.IsInterior())
    Return c == pc
  EndIf
  Return GetWorldSpace() == Game.GetPlayer().GetWorldSpace()
EndFunction

; Whether the place is left: the script then sleeps until its object loads again. A hidden object never does, nor one
; whose 3D was kept, nor one walked up to in a cell that loaded with him far off, so those listen for the
; player's cell changing (TMRgMove's RGPlace) instead (docs/commentary/tes4_export_redguard.md#hidden-sleepers).
Bool Function Leave()
  If StillHere()
    Return False
  EndIf
  loaded = Shell
  UnregisterForModEvent("RGAhead")
  AmbientRun()
  If !loaded && (IsDisabled() || Is3DLoaded() || GetWorldSpace() == Game.GetPlayer().GetWorldSpace())
    RegisterForModEvent("RGPlace", "OnPlace")
  EndIf
  Return True
EndFunction

Event OnPlace(String eventName, String strArg, Float numArg, Form sender)
  If StillHere()
    UnregisterForModEvent("RGPlace")
    Begin()
  EndIf
EndEvent

; The clock begins to run ahead: a script asleep until a time it will soon reach wakes for it.
Event OnAhead(String eventName, String strArg, Float numArg, Form sender)
  If loaded && !killed && (pc0 >= 0 && due0 < numArg && !polled0 || Interrupt && pc1 >= 0 && due1 < numArg && !polled1 || Game.GetPlayer().GetDistance(Self) < 1024.0)
    RegisterForSingleUpdate(0.05)
  EndIf
EndEvent

Event OnUnload()
  Leave()
EndEvent

Event OnCellDetach()
  Leave()
EndEvent

; A talker is one whatever its race says (Vile's guardians: a Xivilai's allows no dialogue). No save keeps this, so
; the rounds beside the player give it again.
Function Talkable()
  Actor talker = (Self as ObjectReference) as Actor
  If (Talks || Answers) && talker
    talker.AllowPCDialogue(True)
    If Answers
      talker.BlockActivation(True)
    EndIf
  EndIf
  If Roost && talker
    talker.SetAllowFlying(False)
  EndIf
  If talker && attrs[102]
    Harden(talker, True)
  EndIf
EndFunction

; The dragon's seat, the roof of his vault, has no navmesh. Skyrim loads an actor onto the nearest there is (he came up
; inside the vault), so he is put back; and he could not walk off it to a fight, as Redguard's fighters do straight at
; Cyrus, so he drops to the floor before him.
; See: docs/commentary/tes4_export_redguard.md#dead-creatures
Function Roosts()
  Actor me = (Self as ObjectReference) as Actor
  Float below = Roost[2] - GetPositionZ()
  If me.IsDead() || slid
    Return
  ElseIf !me.IsInCombat() && below > 128.0
    SetPosition(Roost[0], Roost[1], Roost[2])
  ElseIf me.IsInCombat() && below < 128.0
    ComeDown(me)
  EndIf
EndFunction

; Lands 300 short of the player, and at least as far out as the drop is deep, in the time of the fall.
Function ComeDown(Actor me)
  Actor p = Game.GetPlayer()
  Float drop = GetPositionZ() - p.GetPositionZ()
  Float d = GetDistance(p)
  If drop < 128.0 || d <= drop
    Return
  EndIf
  Float far = Math.sqrt(d * d - drop * drop)
  Float out = far - 300.0
  If out < drop
    out = drop
  EndIf
  Float tx = GetPositionX() + (p.GetPositionX() - GetPositionX()) * out / far
  Float ty = GetPositionY() + (p.GetPositionY() - GetPositionY()) * out / far
  Slide(me, tx, ty, p.GetPositionZ(), GetAngleZ() + GetHeadingAngle(p), Math.sqrt((out * out + drop * drop) * 343.0 / drop), 0.0)
EndFunction

; Whether this script belongs to Redguard's opening (the translator's override says so).
Bool Function OfOpening()
  Return False
EndFunction

; Whether the player came to the island with no game of Redguard begun (the console): its opening is not his.
; See: docs/commentary/tes4_export_redguard.md#visitors
Bool Function Uninvited()
  If !OfOpening()
    Return False
  EndIf
  Quest begun = Quest.GetQuest("RGStart")
  Return begun && !begun.IsRunning()
EndFunction

Function Begin()
  Setup()
  If Uninvited()
    Return
  EndIf
  watching = False
  idling = -1
  posing = ""
  unsure = 2
  ; Here, not in Setup: a save older than the poses is past that.
  ; One who rose to talk (Saban) sits again by the next visit, as Redguard's scenes start anew.
  If Rest && (poseEnd == "" || (Meets && pose == Meets[0]))
    pose = Rest[0]
    poseEnd = Rest[1]
  EndIf
  RegisterForModEvent("RGAhead", "OnAhead")
  Talkable()
  If !loaded && !killed
    loaded = True
    away = False
    If afresh
      afresh = False
      pc0 = EntryPoint
    EndIf
    ; A place's objects all load in the same moment (Stros M'Kai: 440 scripts): those near the player start at once,
    ; the rest over the next seconds, so the first runs don't all stand in line together (Papyrus log, 2026-11-12:
    ; 230 stacks waiting at once on arriving on the island).
    Float first = Utility.RandomFloat(0.1, 0.4)
    If !Shell
      Float d = Game.GetPlayer().GetDistance(Self)
      If d > 3072.0
        first = Utility.RandomFloat(1.0, 6.0)
      ElseIf d > 1024.0
        first = Utility.RandomFloat(0.4, 2.0)
      EndIf
    EndIf
    RegisterForSingleUpdate(first)
  EndIf
EndFunction

Event OnActivate(ObjectReference akActionRef)
  If akActionRef != Game.GetPlayer()
    If Exit == Self
      Activate(akActionRef, True)
    EndIf
    Return
  EndIf
  Actor me = (Self as ObjectReference) as Actor
  If (Talks && me && !me.IsDead()) || Uninvited()
    Return
  EndIf
  ; Something to hang from, above the player: grabbing it (again: letting go).
  If Hangable && RG.Mover && RG.Mover.HangFrom(Self)
    Return
  EndIf
  If Talks
    ForgetPicks()
  EndIf
  usedItem = ChooseItem()
  used = True
  Begin()
  Tick()
  If used
    RegisterForSingleUpdate(0.05)
  EndIf
EndEvent

; A prop with Redguard's health (Breaks) is dead from its first blow; anything with attr_v_weapon is hurt by that weapon
; alone (the ogre's columns: his axe). See: docs/commentary/tes4_export_redguard.md#blows
Event OnHit(ObjectReference akAggressor, Form akSource, Projectile akProjectile, Bool abPowerAttack, Bool abSneakAttack, Bool abBashAttack, Bool abHitBlocked)
  If akAggressor == Game.GetPlayer() && akSource && akSource == ItemForm(75)
    S_chargeWeapon(0)
  EndIf
  Int only = Attributes()[102]
  If broken || (!Breaks && !only) || (only && akSource != ItemForm(only) && !Wields(akAggressor, only))
    Return
  EndIf
  Actor me = (Self as ObjectReference) as Actor
  If me
    Harden(me, False)
    me.DamageActorValue("Health", MaxHealth(me) * 10.0 / attrs[3])
    Harden(me, True)
  Else
    Shatter()
  EndIf
EndEvent

Function Shatter()
  broken = True
  S_FlatSound(attrs[86], 128, 0)
  If loaded
    RegisterForSingleUpdate(0.05)
  EndIf
EndFunction

; Skyrim reports a creature's blow on an actor alone: Striker's swing breaks this prop when it is within his weapon's
; reach and the angle a blow covers.
Event OnAnimationEvent(ObjectReference akSource, String asEventName)
  If broken || akSource != Striker || asEventName != "HitFrame"
    Return
  EndIf
  Float reach = Game.GetGameSettingFloat("fCombatDistance") * (ItemForm(Attributes()[102]) as Weapon).GetReach()
  Float dx = Striker.GetPositionX() - GetPositionX()
  Float dy = Striker.GetPositionY() - GetPositionY()
  Float off = Math.abs(Striker.GetHeadingAngle(Self))
  If Math.sqrt(dx * dx + dy * dy) <= reach + GetWidth() / 2.0 && off <= Game.GetGameSettingFloat("fCombatHitConeAngle")
    Shatter()
  EndIf
EndEvent

; Whether `by` fights with item `n` (attr_weapon), though Skyrim's creature strikes with its own arms.
Bool Function Wields(ObjectReference by, Int n)
  TMRgSoup fighter = by as TMRgSoup
  Return fighter && fighter.Attributes()[23] == n
EndFunction

Bool Function IsBroken()
  Return broken
EndFunction

; Takes Skyrim's own damage off an actor only one weapon hurts (OnHit gives it that weapon's), or gives it back. The
; flag is its base's, so such an actor needs a base no other shares (redguard_actors.json: the giants, DRBOT02).
Function Harden(Actor a, Bool hard)
  a.GetActorBase().SetInvulnerable(hard)
  a.GetLeveledActorBase().SetInvulnerable(hard)
EndFunction

Event OnUpdate()
  If !loaded || killed
    Return
  EndIf
  If away
    If !Leave()
      RegisterForSingleUpdate(0.25)
    EndIf
    Return
  EndIf
  ; A talker's script waits while it talks with Cyrus: Redguard ran the conversation in the script itself, so its
  ; other code (facing Cyrus, greeting him, walking its rounds) stood still until it ended. Here Skyrim's dialogue
  ; holds the conversation, and turning the speaker (FacePlayer's SetAngle) closes it at once (Nidal, 2026-12-15).
  If Striker && !watching && !broken
    watching = RegisterForAnimationEvent(Striker, "HitFrame")
  EndIf
  ; A thing that talks first takes the use that opened its talk: lost, the goblins' door never opened (2026-12-29).
  If Talks && !used && !activated && IsInDialogueWithPlayer()
    talked = True
    If Meets && (act != "" || pose != Meets[0])
      EndAct()
      pose = Meets[0]
      poseEnd = Meets[1]
      posing = ""
      Idles()
    EndIf
    If acting
      due0 = Now()
      EndAct()
    EndIf
    opening = 0.0
    RegisterForSingleUpdate(0.25)
    Return
  EndIf
  If Roost
    Roosts()
  EndIf
  AmbientRun()
  Tick()
  Idles()
  If killed || (pc0 < 0 && (!Interrupt || pc1 < 0)) && !AmbientRunning() && !slid
    Return
  EndIf
  Float now = Now()
  ; A loop polls once a second near the player, less often further off (what most wait for is the player coming
  ; close); a timed task runs when it falls due. Polling each frame (EndTo's 0.01 s) or four times a second kept
  ; hundreds of scripts at once in the VM's queue (DRINT's lever pulled 11 s late, 2026-12-15). Within 256 units, where
  ; only a few ever are, four times a second: the Jail's window has the gremlin in reach for 0.4 s of his jump.
  Float wait = 1.0
  If !Shell
    Float d = Game.GetPlayer().GetDistance(Self)
    If d > 8192.0 || d < 1.0
      wait = 5.0
      If myLocks > 0
        wait = 1.0
      EndIf
      ; Far off (or no distance to be had: another world): still in the loaded world? (An unload is ignored while the cell is attached, above: this is where
      ; an object the player has really left stops.)
      If Leave()
        Return
      EndIf
    ElseIf d > 3072.0
      wait = 4.0
    ElseIf d > 1024.0
      wait = 2.0
    ElseIf d < 256.0
      wait = 0.25
      If asksStand
        wait = 0.1
      EndIf
      Talkable()
    EndIf
  EndIf
  Float next = wait
  If pc0 >= 0 && !polled0 && due0 - Lead() - now < next
    next = due0 - Lead() - now
  EndIf
  If Interrupt && pc1 >= 0 && !polled1 && due1 - now < next
    next = due1 - now
  EndIf
  If clipEnds > now && clipEnds - now < next
    next = clipEnds - now
  EndIf
  If RG.AheadTo > now
    next *= 0.1
  EndIf
  If next < 0.05
    next = 0.05
  EndIf
  RegisterForSingleUpdate(next)
EndEvent

; GetFramePassed's ticks: the engine's nominal ticks since the last run (12.14 a second), the fraction carried over.
Float lastTickAt = -1.0
Float tickCarry = 0.0
Int framesPassed = 1

Function Tick()
  If busy
    Return
  EndIf
  busy = True
  Release(False)
  If Roost
    Roosts()
  EndIf
  Float now = Now()
  If used
    used = False
    chosenItem = usedItem
    activated = True
    activatedAt = now
    activatedRuns = 0
  EndIf
  If lastTickAt >= 0.0 && now >= lastTickAt
    Float ticks = (now - lastTickAt) * 12.14 + tickCarry
    framesPassed = Math.Floor(ticks)
    tickCarry = ticks - framesPassed
  EndIf
  lastTickAt = now
  If Interrupt && hookOn && pc1 >= 0 && now >= due1 && OnTheWay(1)
    due1 = now + 0.25
  ElseIf Interrupt && hookOn && pc1 >= 0 && now >= due1
    thread = 1
    _pc = pc1
    RunThread()
    pc1 = _pc
  EndIf
  If acting && (activated || myLocks > 0)
    due0 = now
  EndIf
  If pc0 >= 0 && now >= due0 - Lead() && !killed && OnTheWay(0)
    due0 = now + 0.25
  ElseIf pc0 >= 0 && now >= due0 - Lead() && !killed
    thread = 0
    _pc = pc0
    acting = False
    EndAct()
    RunThread()
    If !acting && _yield > 0.02
      actEnds = 0.0
    EndIf
    pc0 = _pc
    activatedRuns += 1
  EndIf
  If activated
    Float stood = Now() - activatedAt
    activated = stood <= 1.0 || (activatedRuns < 8 && stood <= 3.0)
  EndIf
  If perched
    Perch()
  EndIf
  busy = False
EndFunction

; Redguard's actors fell only once they moved: one shown over nothing hung there while its script waited (Yaeli, on the
; deck of a ship still far out). Skyrim drops them at once, so one that fell is put back and held until its script goes
; on from that wait, or it fights or dies.
; See: docs/commentary/tes4_export_redguard.md#shown-over-nothing
Bool perched = False
Int perchPc = -1
Float perchX = 0.0
Float perchY = 0.0
Float perchZ = 0.0

Function Perch()
  Actor a = (Self as ObjectReference) as Actor
  If perchPc < 0 && polled0
    perchPc = pc0
  EndIf
  If killed || !a || a.IsDead() || a.IsInCombat() || (perchPc >= 0 && pc0 != perchPc) || (perchPc < 0 && due0 - Now() > 0.1)
    perched = False
    If a && slid == a
      Release(True)
    EndIf
    Return
  EndIf
  If perchPc < 0 || slid || a.GetPositionZ() > perchZ - 32.0
    Return
  EndIf
  If Math.abs(a.GetPositionX() - perchX) < 64.0 && Math.abs(a.GetPositionY() - perchY) < 64.0
    Slide(a, perchX, perchY, perchZ, a.GetAngleZ(), 20000.0, 0.0)
    slidUntil = 1000000000.0
  EndIf
EndFunction

; Moves and turns are LegacyRuntime's (redguard_motion.h): each a task that adds its share while it runs, about the
; object's own axes. An operation, its time, three numbers, and the object's start angles.
; See: docs/commentary/tes4_export_redguard.md#moves-and-turns
Int Property MOVE = 0 AutoReadOnly Hidden
{By a vector.}
Int Property MOVE_OWN = 1 AutoReadOnly Hidden
{Along its own axis, by units.}
Int Property TURN_BY = 2 AutoReadOnly Hidden
{About an axis, by degrees.}
Int Property TURN_TO = 3 AutoReadOnly Hidden
Int Property TURN_BACK = 4 AutoReadOnly Hidden
{The flagged axes to their start angles, at once.}
Int Property SET_ANGLE = 5 AutoReadOnly Hidden
Int Property STOP = 6 AutoReadOnly Hidden
Int Property MOVE_TO = 7 AutoReadOnly Hidden
Int Property PLACED = 8 AutoReadOnly Hidden
{Put somewhere by a script: its tasks go on from there.}
Int Property FASTEN = 10 AutoReadOnly Hidden
Int Property LET_GO = 11 AutoReadOnly Hidden
Int Property FASTEN_AT_START = 12 AutoReadOnly Hidden

; Counts RunThread: Redguard starts every move and turn of one run at the same moment.
Int _run = 0
; Strokes that follow each other are sent before they begin (Early), as one run: `_ahead` is how far into that run, begun
; at `_base`, the main thread has got. `_moved`: it has moved something since it last went round.
; See: docs/commentary/tes4_export_redguard.md#chained-strokes
Bool _chain = False
Float _ahead = 0.0
Float _base = 0.0
Bool _moved = False

Float Function Motion(ObjectReference r, Int op, Float seconds, Float v0, Float v1, Float v2)
  Float after = 0.0
  Int run = _run
  If thread == 0
    after = _ahead
    _moved = _moved || seconds > 0.0
  ElseIf _chain
    ; The chain's run goes on under the other thread, whose moves start as they come.
    run = 0
  EndIf
  r.SendModEvent("RGMotion", op + " " + seconds + " " + v0 + " " + v1 + " " + v2 + " " + StartOf(r) + " " + run + " " + after, 0.0)
  Return seconds
EndFunction

; Now, or the time to come that the block being run is for.
Float Function Moment()
  If thread == 0 && _ahead > 0.0
    Return _base + _ahead
  EndIf
  Return Now()
EndFunction

; Overridden by a converted script: how long before its time block b may run (redguard_strokes.py).
Float Function Early(Int b)
  Return 0.0
EndFunction

; How long before it is due the main thread runs: a chain's next strokes must be sent before the last one ends.
Float Function Lead()
  If !_chain
    Return 0.0
  ElseIf Early(pc0) < 1.0
    Return Early(pc0)
  EndIf
  Return 1.0
EndFunction

String Function StartOf(ObjectReference r)
  TMRgSoup carrier = r as TMRgSoup
  If carrier
    Return carrier.StartAngles()
  EndIf
  Return r.GetAngleX() + " " + (-r.GetAngleZ()) + " " + r.GetAngleY()
EndFunction

; Where this object, or one with no script of its own, stood at the start: "x y z".
String Function StartPlace(ObjectReference r)
  TMRgSoup carrier = r as TMRgSoup
  If carrier
    Return carrier.StartPos(0) + " " + carrier.StartPos(1) + " " + carrier.StartPos(2)
  EndIf
  Return r.GetPositionX() + " " + r.GetPositionY() + " " + r.GetPositionZ()
EndFunction

String startAngles_ = ""

; Redguard's angles this object started with, "x y z" in degrees.
String Function StartAngles()
  If startAngles_ == ""
    Setup()
    If Angles && Angles.Length == 3
      startAngles_ = Angles[0] + " " + Angles[1] + " " + Angles[2]
    Else
      startAngles_ = startAX + " " + (-startAZ) + " " + startAY
    EndIf
  EndIf
  Return startAngles_
EndFunction

; How long ago the thread's run was due, when the clock ran ahead past it: what follows still counts from its time.
Float Function Behind(Bool main)
  Float late = Now() - due1
  Bool poll = polled1
  If main
    late = Now() - due0
    poll = polled0
  EndIf
  If poll || late < 0.1 || late > 2.0 || RG.AheadTo < Now() - 2.0
    Return 0.0
  EndIf
  Return late
EndFunction

Function RunThread()
  Bool main = thread == 0
  Float overdue = Behind(main)
  If main && _chain
    ; A pause or a slow machine ran the clock on: the chain goes on where it was.
    Float late = Now() - _base - _ahead
    If late > 0.0
      _base += late
    EndIf
  ElseIf main || !_chain
    _run += 1
    If main
      _ahead = 0.0
      _base = Now() - overdue
    EndIf
  EndIf
  Bool chains = main && !((Self as ObjectReference) as Actor)
  _yield = 0.0
  _retried = False
  Int steps = 0
  While _pc >= 0 && _yield == 0.0 && steps < 300 && !killed && !away
    Who = Home()
    _cur = _pc
    Dispatch(_pc)
    steps += 1
    If chains && _yield > 0.0 && (_retried || !Moves())
      chains = False
    ElseIf chains && _pc >= 0
      If _ahead == 0.0 && Early(_cur) == 0.0
        ; It may have taken its time (a line, a menu): its wait counts from its end.
        _base = Now() - overdue
      EndIf
      _ahead += _yield
      Float may = Early(_pc)
      If _base + _ahead - Now() > may
        ; Not yet: it waits for its time, or for as long before it as it may run.
        _yield = 0.01
      ElseIf may > 0.0
        _yield = 0.0
      EndIf
    EndIf
  EndWhile
  Who = Home()
  If _yield == 0.0 && _pc >= 0
    _yield = 0.01
  EndIf
  Bool poll = _pc >= 0 && _pc <= _cur && (_retried || _yield <= 0.01)
  If main
    Bool timed = chains && _ahead > 0.0 && _pc >= 0
    _chain = timed && Early(_pc) > 0.0
    polled0 = poll && !timed
    If timed
      due0 = _base + _ahead
    ElseIf _yield > 0.0
      due0 = Moment() + _yield - overdue
    EndIf
  Else
    polled1 = poll
    If _yield > 0.0
      due1 = Now() + _yield - overdue
    EndIf
  EndIf
EndFunction

; Whether the main thread goes straight on: a loop going round again is a poll unless it moved something on its way.
Bool Function Moves()
  If _pc > _cur || _yield > 0.01
    Return True
  EndIf
  Bool did = _moved
  _moved = False
  Return did
EndFunction

; Overridden by each converted script: runs block b.
Function Dispatch(Int b)
  _pc = -1
EndFunction

; Next block now.
Function Go(Int b)
  _pc = b
EndFunction

; "end b": the rest of this frame off, then block b.
Function EndTo(Int b)
  _pc = b
  _yield = 0.01
EndFunction

; After a task of the given time, block b (or, for a task still waiting (Retry), this block again after that time).
Function Task(Float seconds, Int b)
  _pc = b
  If restart
    restart = False
    If thread == 0
      sp0 = 0
      _pc = EntryPoint
    Else
      sp1 = 0
      _pc = 0
    EndIf
  EndIf
  If _retry
    _retry = False
    _retried = True
    _pc = _cur
    If seconds < 0.05
      seconds = 0.05
    EndIf
  EndIf
  If seconds > 0.0
    _yield = seconds
    SeenFor(seconds)
  EndIf
  _waits = False
EndFunction

; A task of `seconds` begins: unless it only waits (`_waits`), there is something to see until it ends.
Bool _waits = False
Function SeenFor(Float seconds)
  If !_waits && !_retried
    SeenUntil(Moment() + seconds)
  EndIf
EndFunction

; Something of this script's is to be seen until then; rests under ten seconds do not end its moving.
Float seenFrom = 0.0
Float seenTo = 0.0
Function SeenUntil(Float until)
  Float now = Now()
  If now > seenTo + 10.0
    seenFrom = now
  EndIf
  If until > seenTo
    seenTo = until
  EndIf
  If RG.BusyUntil < until && RG.LockedOut() && RG.InScene(Self, seenFrom)
    RG.BusyUntil = until
  EndIf
EndFunction

; A task that isn't done yet (a group not all there): its block runs again after the poll time (the translator gives
; such tasks a block of their own).
Float Function Retry(Float poll)
  _retry = True
  Return poll
EndFunction

; ---- multitasks (engine/SOUP.html: six task slots an actor's two threads share; a multitask's slot is named by its
; call's address) ----
; A multitask runs alongside its thread for its time, or, for a person walking somewhere, until they get there (the
; walk on a stack of its own: PathToReference holds its caller until arrival). Issued again while it runs it doesn't
; run again (the translator asks TaskRunning first); TaskStop ends it (a walk stops where the person is, a moving
; object stops; an ambient sound's task ends, its sound playing on); WaitOnTasks waits for all of them.

; Slots 6 and 7 are the walks the main thread and the interrupt thread wait on: the thread goes on when they end.
Int[] mSite
Float[] mDue
Actor[] mWalker
ObjectReference[] mMarker
ObjectReference[] mGoal
Float[] mSeen
Float[] mPatience
Float[] mAtX
Float[] mAtY
Float[] mPace
Bool[] mWalking
Bool[] mStep
Bool nextIsStep = False
ObjectReference[] mMover
Int[] mGen
; The PathToReference waiting for each slot's marker: whose, at what pace, which call, and whether it may be lost.
Actor[] mOut
Float[] mOutPace
Int[] mCall
Bool[] mLost
Bool nextIsMulti = False
Int nextSlot = -1

Function Slots()
  If mSite
    Return
  EndIf
  mSite = new Int[6]
  mDue = new Float[6]
  mWalker = new Actor[8]
  mMarker = new ObjectReference[8]
  mPace = new Float[8]
  mWalking = new Bool[8]
  mStep = new Bool[8]
  mMover = new ObjectReference[6]
  mGoal = new ObjectReference[8]
  mSeen = new Float[8]
  mPatience = new Float[8]
  mAtX = new Float[8]
  mAtY = new Float[8]
  mGen = new Int[8]
  Int k = 0
  While k < 6
    mSite[k] = -1
    k += 1
  EndWhile
  RegisterForModEvent(WalkEvent(), "OnWalk")
EndFunction

String Function WalkEvent()
  Return "TMRgWalk" + GetFormID()
EndFunction

Bool Function SlotBusy(Int k)
  If mSite[k] < 0
    Return False
  EndIf
  If mWalker[k]
    Return Walking(k)
  EndIf
  ; Seconds this large round: a slot is over a moment early, never late.
  Return Moment() < mDue[k] - 0.02
EndFunction

Int Function FreeSlot()
  Int k = 0
  While k < 6
    If !SlotBusy(k)
      Return k
    EndIf
    k += 1
  EndWhile
  Return -1
EndFunction

; Before a multitask's call: the slot it will hold (a walk it starts goes there).
Function MultiBegin()
  Slots()
  nextIsMulti = True
  nextSlot = FreeSlot()
  If nextSlot >= 0
    mSite[nextSlot] = -1
    mWalker[nextSlot] = None
    mWalking[nextSlot] = False
    mMover[nextSlot] = None
    mGen[nextSlot] = mGen[nextSlot] + 1
  EndIf
EndFunction

; After it: the slot holds it for its time (or its walk). With all six taken, Redguard's slots are full: not kept.
Function MultiAt(Int site, Float seconds)
  Slots()
  Int k = nextSlot
  nextIsMulti = False
  nextSlot = -1
  If k < 0
    k = FreeSlot()
  EndIf
  If k < 0
    Return
  EndIf
  mSite[k] = site
  mDue[k] = Moment() + seconds
  SeenFor(seconds)
  _waits = False
  If !mWalker[k]
    mMover[k] = Who
  EndIf
EndFunction

Bool Function TaskRunning(Int site)
  Slots()
  Int k = mSite.Find(site)
  If k >= 0
    If SlotBusy(k)
      Return True
    EndIf
    mSite[k] = -1
  EndIf
  AmbientSlots()
  Return ambSite.Find(site) >= 0
EndFunction

; TaskStop(label): the task at that call's address ends (its handler not run again: a sound plays on).
Function TaskStop(Int site)
  Slots()
  Int k = mSite.Find(site)
  If k >= 0
    EndSlot(k)
  EndIf
  AmbientSlots()
  Int j = ambSite.Find(site)
  If j >= 0
    ambSite[j] = -1
    ambChan[j] = -1
  EndIf
EndFunction

Function EndSlot(Int k)
  mGen[k] = mGen[k] + 1
  If mWalker[k] && mWalking[k]
    ; The walk's target where the person stands: their PathToReference returns.
    mWalking[k] = False
    If mMarker[k]
      mMarker[k].MoveTo(mWalker[k])
    EndIf
  ElseIf mMover[k] && !(mMover[k] as Actor) && Now() < mDue[k]
    mMover[k].StopTranslation()
    Motion(mMover[k], STOP, 0.0, 0.0, 0.0, 0.0)
  EndIf
  mSite[k] = -1
EndFunction

; The longest timed multitask's time left; -1 while a walk runs (its end unknown).
Float Function MultiLeft()
  If !mSite
    Return 0.0
  EndIf
  Float now = Moment()
  Float left = 0.0
  Int k = 0
  While k < 6
    If SlotBusy(k)
      If mWalker[k]
        Return -1.0
      EndIf
      If mDue[k] - now > left
        left = mDue[k] - now
      EndIf
    EndIf
    k += 1
  EndWhile
  Return left
EndFunction

; A walk to a point: the person paths to it on a stack of its own (OnWalk), at the pace given.
Function WalkAsync(Int k, Actor a, Float tx, Float ty, Float tz, Float pace)
  If !mMarker[k]
    mMarker[k] = a.PlaceAtMe(Game.GetFormFromFile(0x0000003B, "Skyrim.esm"), 1, True, False)
  EndIf
  mMarker[k].SetPosition(tx, ty, tz)
  mStep[k] = nextIsStep
  If a.GetDistance(mMarker[k]) >= 16.0
    StartWalk(k, a, mMarker[k], pace)
  EndIf
EndFunction

; A call still waiting for the slot's marker takes him on to where the marker now is. A second one would leave the first
; waiting for good: the catacombs' rats had 535 of them (docs/commentary/tes4_export_redguard.md#one-walk-call).
Function StartWalk(Int k, Actor a, ObjectReference goal, Float pace)
  mGen[k] = mGen[k] + 1
  mWalker[k] = a
  mGoal[k] = goal
  mPace[k] = pace
  mSeen[k] = Now()
  mPatience[k] = 5.0
  mAtX[k] = a.GetPositionX()
  mAtY[k] = a.GetPositionY()
  mWalking[k] = True
  If !mCall
    mOut = new Actor[8]
    mOutPace = new Float[8]
    mCall = new Int[8]
    mLost = new Bool[8]
  EndIf
  Bool own = goal == mMarker[k] && a != Game.GetPlayer()
  If own && mOut[k] == a && Math.abs(mOutPace[k] - pace) < 0.1
    Return
  EndIf
  mOut[k] = None
  If own
    mOut[k] = a
  EndIf
  mOutPace[k] = pace
  SendModEvent(WalkEvent(), "", k)
EndFunction

; The slot a walk takes: its multitask's (-1: all taken, it is dropped), or its thread's own.
Int Function WalkSlot()
  Slots()
  If nextIsMulti
    Return nextSlot
  EndIf
  _yield = 0.25
  Return 6 + thread
EndFunction

; Still on the way. PathToReference's caller is lost when a save made on the way is loaded: everyone who walked at
; the save stood for good (2026-12-23). A walker who has not moved for 5 seconds is sent again, then after 10, 20...:
; asked again every 3 seconds, N'Gasta never took a step. One dead or hidden walks no more: a skeleton killed as it
; rose held Cyrus locked out for good (docs/commentary/tes4_export_redguard.md#dead-walkers).
Bool Function Walking(Int k)
  If !mWalking[k]
    Return False
  EndIf
  Actor a = mWalker[k]
  If a.IsDead() || a.IsDisabled()
    mWalking[k] = False
    Return False
  EndIf
  Float now = Now()
  If now - mSeen[k] >= mPatience[k]
    Float ox = a.GetPositionX()
    Float oy = a.GetPositionY()
    If Math.abs(ox - mAtX[k]) + Math.abs(oy - mAtY[k]) < 8.0 && !a.IsInDialogueWithPlayer()
      If a == Game.GetPlayer()
        ; Cyrus stands locked out until his walk ends: one that is stuck ends where he is.
        mGen[k] = mGen[k] + 1
        mWalking[k] = False
        Game.SetPlayerAIDriven(False)
        Return False
      ElseIf mStep[k]
        ; A step names no place to reach: stuck, it is over. Asked again, each of the catacombs' 30 rats left some five
        ; calls waiting for good. Stuck twice with none returned, the call was lost with a loaded save.
        If mCall && mOut[k]
          If mLost[k]
            mOut[k] = None
          EndIf
          mLost[k] = !mLost[k]
        EndIf
        EndSlot(k)
        Return False
      EndIf
      Float patience = mPatience[k] * 2.0
      If mCall
        mOut[k] = None
      EndIf
      StartWalk(k, a, mGoal[k], mPace[k])
      mPatience[k] = patience
    Else
      mSeen[k] = now
      mPatience[k] = 5.0
      mAtX[k] = ox
      mAtY[k] = oy
    EndIf
  EndIf
  SeenUntil(now + 0.5)
  Return True
EndFunction

; A thread whose walk is still on the way, or whose conversation has not begun: it looks again in a quarter of a second.
Bool Function OnTheWay(Int which)
  Return opener == which && opening > 0.0 && StillOpening() || mSite && Walking(6 + which)
EndFunction

Event OnWalk(String eventName, String strArg, Float numArg, Form sender)
  Int k = numArg as Int
  If k < 0 || k >= 8 || !mWalker[k] || !mGoal[k] || !mCall
    Return
  EndIf
  mCall[k] = mCall[k] + 1
  Int call = mCall[k]
  Int gen = mGen[k]
  Actor a = mWalker[k]
  ObjectReference m = mGoal[k]
  Float start = a.GetDistance(m)
  Bool cyrus = a == Game.GetPlayer()
  Float heading = a.GetAngleZ()
  If cyrus
    Game.SetPlayerAIDriven(True)
  EndIf
  a.PathToReference(m, mPace[k])
  While mGen[k] != gen && mWalking[k] && mCall[k] == call && mOut[k] == a && mGoal[k] == m
    gen = mGen[k]
    start = a.GetDistance(m)
    a.PathToReference(m, mPace[k])
  EndWhile
  ; Back at once without a step taken: he has not arrived, he is asked again. N'Gasta skipped the walk to his gate
  ; (docs/commentary/tes4_export_redguard.md#skipped-walks).
  Int again = 6
  While again > 0 && m != mMarker[k] && !cyrus && mGen[k] == gen && mWalking[k] && a.GetDistance(m) > 48.0 && a.GetDistance(m) > start - 16.0
    again -= 1
    Utility.Wait(0.5)
    If mGen[k] == gen && mWalking[k]
      a.PathToReference(m, mPace[k])
    EndIf
  EndWhile
  If mCall[k] == call
    mOut[k] = None
    mLost[k] = False
  EndIf
  If cyrus && (mGen[k] == gen || !mWalking[k])
    Game.SetPlayerAIDriven(False)
  EndIf
  If cyrus && mGen[k] == gen
    a.SetAngle(a.GetAngleX(), 0.0, heading)
  EndIf
  If mGen[k] != gen
    ; Stopped (TaskStop, KillMyTasks) or sent again.
    Return
  EndIf
  If m == mMarker[k] && !mStep[k] && a.GetDistance(m) > 48.0 && a.GetDistance(m) < start + 64.0
    ; Stuck on the way (no navmesh through a moving part): the rest by a short slide, so scripted positions that
    ; later puzzles depend on are reached. A step along one's own heading (mStep) names no place: slid on through the
    ; wall that stopped them, the catacombs' rats fell out of the world.
    Slide(a, m.GetPositionX(), m.GetPositionY(), m.GetPositionZ(), a.GetAngleZ(), 150.0, 0.0)
  EndIf
  mWalking[k] = False
EndEvent

; Skyrim's people walk about 90 units a second and run about 300: the pace a time asks for.
Float Function PaceFor(Float dist, Float seconds)
  Float pace = 0.0
  If seconds > 0.05
    pace = (dist / seconds - 90.0) / 210.0
  EndIf
  If pace < 0.0
    Return 0.0
  ElseIf pace > 1.0
    Return 1.0
  EndIf
  Return pace
EndFunction

Function Gosub(Int target, Int back)
  If thread == 0
    If sp0 < 16
      stack0[sp0] = back
      sp0 += 1
    EndIf
  ElseIf sp1 < 16
    stack1[sp1] = back
    sp1 += 1
  EndIf
  _pc = target
EndFunction

Function Ret()
  If thread == 0 && sp0 > 0
    sp0 -= 1
    _pc = stack0[sp0]
  ElseIf thread == 1 && sp1 > 0
    sp1 -= 1
    _pc = stack1[sp1]
  Else
    _pc = -1
  EndIf
EndFunction

; The interrupt thread's end: from the start again next frame.
Function EndInt()
  _pc = 0
  sp1 = 0
  _yield = 0.01
EndFunction

Function Halt()
  _pc = -1
EndFunction

; ---- values ----

; A flag's global, read from RG's list taken once: a call into RG waits its turn behind every other script's (one
; quest serves them all), and flags are read on most ticks (2,746 reads in the programs; a DRINT lever's tick took
; 3 s through such calls, 2026-12-15).
; The engine's clock (TMRgState.Now), read here: the real time plus the global offset a relaunch adds.
GlobalVariable clockGlobal = None
Float Function Now()
  If !clockGlobal
    clockGlobal = RG.ClockBase
  EndIf
  Return Utility.GetCurrentRealTime() + clockGlobal.GetValue()
EndFunction

FormList flagList = None

GlobalVariable Function FlagGlobal(Int i)
  If !flagList
    flagList = RG.Flags
  EndIf
  Return flagList.GetAt(i) as GlobalVariable
EndFunction

Int Function Flag(Int i)
  GlobalVariable g = FlagGlobal(i)
  If g
    Return g.GetValueInt()
  EndIf
  Return 0
EndFunction

; The flag a plate last raised, and when.
Int pressed = -1
Float pressedAt = 0.0

; A plate run over in a quarter second raises its flag and takes it back. Redguard's others see it in their next frame;
; here they look once a second, so the flag stands that long. See: docs/commentary/tes4_export_redguard.md#standing-on
Function HoldPress(Int i, Int v)
  If v != 0
    pressed = i
    pressedAt = Now()
  ElseIf i == pressed
    pressed = -1
    Float left = pressedAt + 1.1 - Now()
    If left > 0.0
      Utility.Wait(left)
    EndIf
  EndIf
EndFunction

Function SetFlag(Int i, Int v)
  AwaitGroup()
  If asksStand
    HoldPress(i, v)
  EndIf
  GlobalVariable g = FlagGlobal(i)
  If g && !GroupWrite(i, g, v, False)
    g.SetValueInt(v)
  EndIf
  If i == 0
    RG.MapHour(v)
  EndIf
EndFunction

; A flag stepped by d in one locked write (GlobalVariable.Mod): two scripts stepping it at once keep both steps.
Function ModFlag(Int i, Int d)
  AwaitGroup()
  GlobalVariable g = FlagGlobal(i)
  If g && !GroupWrite(i, g, d, True)
    RG.StepFlag(g, d)
  EndIf
EndFunction

; A lever's flag that a group's machines read is written as the group is next let go, so all of them see it in the same
; round. Three seconds at most: a group that isn't running lets nobody go. True once written.
; See: docs/commentary/tes4_export_redguard.md#group-sync
Bool Function GroupWrite(Int i, GlobalVariable g, Int v, Bool step)
  If !WatchedFlags
    Return False
  EndIf
  Int k = WatchedFlags.Find(i)
  If k < 0
    Return False
  EndIf
  Int group = WatchedBy[k]
  Int tries = 0
  While !RG.SyncPost(group, g, v, step)
    If tries >= 60
      Return False
    EndIf
    Utility.Wait(0.05)
    tries += 1
  EndWhile
  tries = 0
  While RG.SyncPosted(group) && tries < 60
    Utility.Wait(0.05)
    tries += 1
  EndWhile
  RG.SyncWrite(group)
  Return True
EndFunction

Int Function Div(Int a, Int b)
  If b == 0
    Return 0
  EndIf
  Return a / b
EndFunction

Int Function Shl(Int a, Int b)
  Return Math.LeftShift(a, b)
EndFunction

Int Function Shr(Int a, Int b)
  Return Math.RightShift(a, b)
EndFunction

Int Function BitAnd(Int a, Int b)
  Return Math.LogicalAnd(a, b)
EndFunction

Int Function BitOr(Int a, Int b)
  Return Math.LogicalOr(a, b)
EndFunction

Int Function BitXor(Int a, Int b)
  Return Math.LogicalXor(a, b)
EndFunction

Int Function B(Bool v)
  If v
    Return 1
  EndIf
  Return 0
EndFunction

ObjectReference Function Obj(Int i)
  If Objects && i >= 0 && i < Objects.Length
    Return Objects[i]
  EndIf
  Return None
EndFunction

; Object tasks: the next call acts on another object (or the player).
Function On(ObjectReference r)
  If r
    Who = r
  Else
    Who = Home()
  EndIf
EndFunction

ObjectReference Function Home()
  If ActsOnPlayer
    Return Game.GetPlayer()
  EndIf
  Return Self
EndFunction

Function OnPlayer()
  Who = Game.GetPlayer()
EndFunction

Actor Function WhoActor()
  Return Who as Actor
EndFunction

Bool Function Real(ObjectReference r)
  Return r != None
EndFunction

; Whether the player hangs on a rope, from the global the runtime keeps (legacy/redguard_rope.cpp).
GlobalVariable ropeGlobal = None
Bool Function OnRope()
  If !ropeGlobal
    ropeGlobal = RG.RopeHeld
  EndIf
  Return ropeGlobal && ropeGlobal.GetValue() > 0.0
EndFunction

; Redguard's object fields (SOUP386.DEF [refs]) the scripts read and write: 1-3 pos.vx/vy/vz (Redguard's x east, y
; down, z north, in 256ths of a unit), 4-6 angle.vx/vy/vz (2048ths), 7 hide, 8 dead, 9 torch_timer, 10 rope (the one
; the object hangs on; the scripts ask only whether Cyrus has one); others read 0.
; Positions are the stretched world's (RgWarp): what scripts copy from one object to another stays consistent, and
; the translator stretches the places scripts name by number (SetPos).
Int Function GetField(ObjectReference r, Int field)
  If !r
    Return 0
  EndIf
  If field == 1
    Return ((r.GetPositionX() - OffX + 32768.0) * 256.0) as Int
  ElseIf field == 2
    Return (-r.GetPositionZ() * 256.0) as Int
  ElseIf field == 3
    Return ((r.GetPositionY() - OffY + 32768.0) * 256.0) as Int
  ElseIf field == 4
    Return (r.GetAngleX() * 2048.0 / 360.0) as Int
  ElseIf field == 5
    Return (-r.GetAngleZ() * 2048.0 / 360.0) as Int
  ElseIf field == 6
    Return (r.GetAngleY() * 2048.0 / 360.0) as Int
  ElseIf field == 7
    Return B(r.IsDisabled())
  ElseIf field == 8
    Actor a = r as Actor
    Return B(a && a.IsDead())
  ElseIf field == 9
    ; torch_timer: the player's torch's seconds left (TMRgState); anyone else's torch burns while equipped.
    Actor p = r as Actor
    If p == Game.GetPlayer()
      Return RG.TorchTime()
    EndIf
    If p && p.GetEquippedItemType(0) == 11
      Return 60
    EndIf
    Return 0
  ElseIf field == 10
    Return B(r == Game.GetPlayer() && OnRope())
  EndIf
  Return 0
EndFunction

Function SetField(ObjectReference r, Int field, Int v)
  If !r
    Return
  EndIf
  If field >= 1 && field <= 3
    Float px = r.GetPositionX()
    Float py = r.GetPositionY()
    Float pz = r.GetPositionZ()
    If field == 1
      px = v / 256.0 - 32768.0 + OffX
    ElseIf field == 2
      pz = -v / 256.0
    Else
      py = v / 256.0 - 32768.0 + OffY
    EndIf
    SetPos(r, px, py, pz)
  ElseIf field >= 4 && field <= 6 && !(r as Actor)
    Motion(r, SET_ANGLE, 0.0, field - 4, v * 360.0 / 2048.0, 0.0)
  ElseIf field == 4
    r.SetAngle(v * 360.0 / 2048.0, r.GetAngleY(), r.GetAngleZ())
  ElseIf field == 5
    r.SetAngle(r.GetAngleX(), r.GetAngleY(), -v * 360.0 / 2048.0)
  ElseIf field == 6
    r.SetAngle(r.GetAngleX(), v * 360.0 / 2048.0, r.GetAngleZ())
  ElseIf field == 7
    If v != 0
      r.Disable()
    Else
      r.Enable()
    EndIf
  ElseIf field == 8
    Actor a = r as Actor
    If a && v != 0
      a.Kill()
    EndIf
  ElseIf field == 9
    If (r as Actor) == Game.GetPlayer()
      RG.SetTorchTime(v)
    EndIf
  EndIf
EndFunction


; An object put somewhere by a script (its pos fields set).
Function SetPos(ObjectReference r, Float tx, Float ty, Float tz)
  If r
    r.SetPosition(tx, ty, tz)
    If !(r as Actor)
      Motion(r, PLACED, 0.0, tx, ty, tz)
    EndIf
  EndIf
EndFunction

; SetPos from Redguard's numbers (pos.vx/vy/vz, 256ths) where the translator couldn't stretch them.
Function SetPosRg(ObjectReference r, Int rx, Int ry, Int rz)
  SetPos(r, rx / 256.0 - 32768.0 + OffX, rz / 256.0 - 32768.0 + OffY, -ry / 256.0)
EndFunction

; ---- rotation (Skyrim's angles: model to world is RotZ(-z) RotY(-y) RotX(-x), row vectors) ----

; Skyrim's rotation matrix for angles (degrees), row-major.
Float[] Function Matrix(Float ax, Float ay, Float az)
  Float[] m = new Float[9]
  Float cx = Math.cos(-ax)
  Float sx = Math.sin(-ax)
  Float cy = Math.cos(-ay)
  Float sy = Math.sin(-ay)
  Float cz = Math.cos(-az)
  Float sz = Math.sin(-az)
  ; RotZ * RotY, then RotX = [1 0 0; 0 cx sx; 0 -sx cx]
  Float[] q = new Float[9]
  q[0] = cz * cy
  q[1] = sz
  q[2] = -cz * sy
  q[3] = -sz * cy
  q[4] = cz
  q[5] = sz * sy
  q[6] = sy
  q[8] = cy
  Int i = 0
  While i < 9
    m[i] = q[i]
    m[i + 1] = q[i + 1] * cx - q[i + 2] * sx
    m[i + 2] = q[i + 1] * sx + q[i + 2] * cx
    i += 3
  EndWhile
  Return m
EndFunction

; Who turned right by degrees over a time (seconds), returning the time; an actor at once.
Float Function TurnRight(Float degrees, Float seconds)
  Actor a = Who as Actor
  If !a
    Return Motion(Who, TURN_BY, seconds, 1, -degrees, 0.0)
  EndIf
  ; One who sits turns only the head, as Skyrim has them do.
  If Rides(a)
    Steer(a, degrees, seconds)
  ElseIf !a.IsInDialogueWithPlayer() && !HasSeat(a)
    a.SetAngle(a.GetAngleX(), a.GetAngleY(), a.GetAngleZ() + degrees)
  EndIf
  Return seconds
EndFunction

Float Function Wrap(Float deg)
  While deg > 180.0
    deg -= 360.0
  EndWhile
  While deg < -180.0
    deg += 360.0
  EndWhile
  Return deg
EndFunction

; Whether one sits, or has a seat to be in.
Bool Function HasSeat(Actor a)
  TMRgSoup carrier = (a as ObjectReference) as TMRgSoup
  Return a.GetSitState() != 0 || (carrier && carrier.Seated)
EndFunction

; Moves Who to a point over a time (seconds), returning the time; actors walk there.
Float Function MoveTo3(Float tx, Float ty, Float tz, Float seconds)
  Actor a = Who as Actor
  Float dist = Math.sqrt((tx - Who.GetPositionX()) * (tx - Who.GetPositionX()) + (ty - Who.GetPositionY()) * (ty - Who.GetPositionY()) + (tz - Who.GetPositionZ()) * (tz - Who.GetPositionZ()))
  If a
    ; People walk there (Skyrim's pathing, at the pace the time asks) and stand exactly where the script put them. One
    ; hidden (N'Gasta between two shots) is put there: a disabled actor's walk never ends.
    If a != Game.GetPlayer() && a.IsDisabled()
      a.SetPosition(tx, ty, tz)
    ElseIf a != Game.GetPlayer() && HasSeat(a)
      Return seconds
    ElseIf Rides(a)
      Roll(a, tx, ty, seconds)
    ElseIf a != Game.GetPlayer()
      Int k = WalkSlot()
      If k >= 0
        WalkAsync(k, a, tx, ty, tz, PaceFor(dist, seconds))
      EndIf
      If !nextIsMulti
        Return 0.0
      EndIf
    EndIf
    Return seconds
  EndIf
  Return Motion(Who, MOVE_TO, seconds, tx, ty, tz)
EndFunction

; A Redguard vector (fine units, axis 0 x east, 1 y down, 2 z north) along a local axis of Who in world terms.
Float[] Function LocalAxis(Int axis)
  Float[] m = Matrix(Who.GetAngleX(), Who.GetAngleY(), Who.GetAngleZ())
  Float[] v = new Float[3]
  Int row = 0
  Float sign = 1.0
  If axis == 1
    row = 2
    sign = -1.0
  ElseIf axis == 2
    row = 1
  EndIf
  v[0] = m[row * 3] * sign
  v[1] = m[row * 3 + 1] * sign
  v[2] = m[row * 3 + 2] * sign
  Return v
EndFunction

; ---- SOUP functions: movement (tasks return their time in seconds) ----

Float Function S_Wait(Int t)
  _waits = True
  Return t * 0.1
EndFunction

; A Wait that only keeps a camera shot on the screen.
Float Function S_Hold(Int t)
  Return Unshown(t * 0.1)
EndFunction

; A shot of `seconds` that is not shown: while nothing else happens the clock runs ahead through it, a second in each
; tenth, and every script with it. Returns what is left to wait.
; See: docs/commentary/tes4_export_redguard.md#camera-holds
Float Function Unshown(Float seconds)
  _waits = True
  If seconds <= 0.2 || nextIsMulti || !RG.Still()
    Return seconds
  EndIf
  Float until = Now() + seconds
  If until > RG.AheadTo
    RG.AheadTo = until
  EndIf
  SendModEvent("RGAhead", "", until)
  Float left = seconds
  While left > 0.15 && RG.Still()
    If left > 1.0
      left = 1.0
    EndIf
    clockGlobal.Mod(left - 0.1)
    Utility.Wait(0.1)
    left = until - Now()
  EndWhile
  If RG.AheadTo <= until
    RG.AheadTo = 0.0
  EndIf
  _waits = True
  If left < 0.0
    Return 0.0
  EndIf
  Return left
EndFunction

; The six task slots are shared by the main body and the entry part (the thread run to endint): WaitOnTasks waits
; while any other slot is taken, WaitNonMulti while another blocking one is (Redguard Preservation, engine/SOUP.html
; "Wait, WaitOnTasks, and WaitNonMulti"). Here the other thread holds a blocking slot while it waits on a task (its
; next run due later than the next frame).
Bool Function OtherThreadBlocked()
  Float now = Now()
  If thread == 0
    Return Interrupt && pc1 >= 0 && due1 > now + 0.02
  EndIf
  Return pc0 >= 0 && due0 > now + 0.02
EndFunction

Float Function S_WaitOnTasks()
  Float left = MultiLeft()
  If left < 0.0 || left == 0.0 && (AmbientRunning() || OtherThreadBlocked())
    ; A walk lasts until the person arrives, an ambient sound's task until the listener leaves its range.
    Return Retry(0.25)
  EndIf
  Return left
EndFunction

Float Function S_WaitNonMulti()
  If OtherThreadBlocked()
    Return Retry(0.1)
  EndIf
  Return 0.0
EndFunction

Float Function S_WaitOnDialog()
  _waits = True
  Float left = RG.DialogDue - Now()
  If left < 0.0
    Return 0.0
  EndIf
  Return left
EndFunction

; RotateByAxis(axis, delta, t) / RotateToAxis(axis, target, t) (engine/SOUP.html): one of Who's angles turned by
; delta or set to target (2048ths, Redguard's x, y, z) over t tenths of a second; a zero time, or a zero delta, changes
; nothing. An actor turns only about y, the upright.
Float Function S_RotateByAxis(Int axis, Int amount, Int t)
  If amount == 0 || t == 0
    Return 0.0
  EndIf
  Float degrees = amount * 360.0 / 2048.0
  If !(Who as Actor)
    Return Motion(Who, TURN_BY, t * 0.1, axis, degrees, 0.0)
  ElseIf axis == 1
    Return TurnRight(-degrees, t * 0.1)
  EndIf
  Return t * 0.1
EndFunction

Float Function S_RotateToAxis(Int axis, Int amount, Int t)
  If t == 0
    Return 0.0
  EndIf
  Float degrees = amount * 360.0 / 2048.0
  If !(Who as Actor)
    Return Motion(Who, TURN_TO, t * 0.1, axis, degrees, 0.0)
  ElseIf axis == 1
    Return TurnRight(Wrap(-degrees - Who.GetAngleZ()), t * 0.1)
  EndIf
  Return t * 0.1
EndFunction

Float Function StartPos(Int i)
  Setup()
  If i == 0
    Return startX
  ElseIf i == 1
    Return startY
  EndIf
  Return startZ
EndFunction

Float Function S_MoveByAxis(Int axis, Int amount, Int t)
  Float d = amount / 256.0
  If !(Who as Actor)
    If axis == 0
      Return Motion(Who, MOVE, t * 0.1, d, 0.0, 0.0)
    ElseIf axis == 1
      Return Motion(Who, MOVE, t * 0.1, 0.0, 0.0, -d)
    EndIf
    Return Motion(Who, MOVE, t * 0.1, 0.0, d, 0.0)
  EndIf
  Float px = Who.GetPositionX()
  Float py = Who.GetPositionY()
  Float pz = Who.GetPositionZ()
  If axis == 0
    px += d
  ElseIf axis == 1
    pz -= d
  Else
    py += d
  EndIf
  Return MoveTo3(px, py, pz, t * 0.1)
EndFunction

Float Function S_MoveAlongAxis(Int axis, Int amount, Int t)
  Float d = amount / 256.0
  If !(Who as Actor)
    Return Motion(Who, MOVE_OWN, t * 0.1, axis, d, 0.0)
  EndIf
  Float[] v = LocalAxis(axis)
  nextIsStep = True
  Float took = MoveTo3(Who.GetPositionX() + v[0] * d, Who.GetPositionY() + v[1] * d, Who.GetPositionZ() + v[2] * d, t * 0.1)
  nextIsStep = False
  Return took
EndFunction

Float Function S_MoveObjectAxis(Int axis, Int amount, Int t)
  Return S_MoveAlongAxis(axis, amount, t)
EndFunction

Float Function S_MoveForward(Int t)
  Return S_MoveAlongAxis(2, t * 256 * 8, t)
EndFunction

Float Function S_MoveBackward(Int t)
  Return S_MoveAlongAxis(2, -t * 256 * 8, t)
EndFunction

Float Function S_MoveLeft(Int t)
  Return S_MoveAlongAxis(0, -t * 256 * 8, t)
EndFunction

Float Function S_MoveRight(Int t)
  Return S_MoveAlongAxis(0, t * 256 * 8, t)
EndFunction

Float Function S_WalkForward(Int t)
  Return S_MoveForward(t)
EndFunction

Float Function S_WalkBackward(Int t)
  Return S_MoveBackward(t)
EndFunction

Float Function S_MoveToLocation(Int i, Int t)
  Float[] at = LocationOf(i)
  If !at
    Return t * 0.1
  EndIf
  Return MoveTo3(at[0], at[1], at[2], t * 0.1)
EndFunction

Float Function S_WanderToLocation(Int i, Int t)
  Return S_MoveToLocation(i, t)
EndFunction

; The locations of another object, whether it runs a program or only keeps its places.
; See: docs/commentary/tes4_export_redguard.md#named-places
Float[] Function PlacesOf(ObjectReference r)
  TMRgSoup other = r as TMRgSoup
  If other
    Return other.Locations
  EndIf
  RGPlaces kept = r as RGPlaces
  If kept
    Return kept.Locations
  EndIf
  Return None
EndFunction

Float[] Function LocationOf(Int i)
  Float[] locs = Locations
  If Who != Self
    locs = PlacesOf(Who)
  EndIf
  If !locs || i < 0 || i * 3 + 2 >= locs.Length
    TMRgSoup from = Who as TMRgSoup
    If i == 0 && from
      Float[] start = new Float[3]
      start[0] = from.StartPos(0)
      start[1] = from.StartPos(1)
      start[2] = from.StartPos(2)
      Return start
    EndIf
    Return None
  EndIf
  Float[] p = new Float[3]
  p[0] = locs[i * 3]
  p[1] = locs[i * 3 + 1]
  p[2] = locs[i * 3 + 2]
  Return p
EndFunction

Int Function S_DistanceToLocation(Int i)
  Float[] at = LocationOf(i)
  If !at
    Return 0
  EndIf
  Float dx = at[0] - Who.GetPositionX()
  Float dy = at[1] - Who.GetPositionY()
  Float dz = at[2] - Who.GetPositionZ()
  Return (Math.sqrt(dx * dx + dy * dy + dz * dz) * 256.0) as Int
EndFunction

; SetObjectLocation(i, x, y, z): this object's location i set (256ths, Redguard's x east, y down, z north, as the
; position fields are read: a position copied from an object is the stretched world's). OffsetLocation(i, j):
; location i moved to location j's place.
Int Function S_SetObjectLocation(Int i, Int ox, Int oy, Int oz)
  If !Locations || i < 0 || i * 3 + 2 >= Locations.Length
    Return 0
  EndIf
  Locations[i * 3] = ox / 256.0 - 32768.0 + OffX
  Locations[i * 3 + 1] = oz / 256.0 - 32768.0 + OffY
  Locations[i * 3 + 2] = -oy / 256.0
  Return 0
EndFunction

Int Function S_OffsetLocation(Int a, Int b)
  If !Locations || a < 0 || b < 0 || a * 3 + 2 >= Locations.Length || b * 3 + 2 >= Locations.Length
    Return 0
  EndIf
  Locations[a * 3] = Locations[b * 3]
  Locations[a * 3 + 1] = Locations[b * 3 + 1]
  Locations[a * 3 + 2] = Locations[b * 3 + 2]
  Return 0
EndFunction

ObjectReference Function Marker(Int n)
  If !Markers || n < 0 || n >= Markers.GetSize()
    Return None
  EndIf
  Return Markers.GetAt(n) as ObjectReference
EndFunction

; MoveMarker(n, speed) / MoveNodeMarker: an actor walks to the marker (speed 0, the patrols' usual: its own walk;
; any other, the cutscenes' 64-16384: a run); a prop slides there at 150 a second.
Float Function Pace(Int speed)
  If speed > 0
    Return 1.0
  EndIf
  Return 0.5
EndFunction

Float Function S_MoveMarker(Int n, Int speed)
  ObjectReference m = Marker(n)
  If !m
    Return 0.0
  EndIf
  Return GoTo(m.GetPositionX(), m.GetPositionY(), m.GetPositionZ(), Pace(speed), m)
EndFunction

Float Function GoTo(Float tx, Float ty, Float tz, Float pace, ObjectReference m)
  Actor a = Who as Actor
  If a && Rides(a)
    Return RollTo(a, tx, ty)
  ElseIf a
    Int k = WalkSlot()
    If k >= 6 && m
      StartWalk(k, a, m, pace)
    ElseIf k >= 0
      WalkAsync(k, a, tx, ty, tz, pace)
    EndIf
    Return 0.0
  EndIf
  Float dx = tx - Who.GetPositionX()
  Float dy = ty - Who.GetPositionY()
  Float dz = tz - Who.GetPositionZ()
  Float secs = Math.sqrt(dx * dx + dy * dy + dz * dz) / 150.0
  Return MoveTo3(tx, ty, tz, secs)
EndFunction

Float Function S_MoveNodeMarker(Int n, Int speed)
  Return S_MoveMarker(n, speed)
EndFunction

; MoveNodeLocation(i, speed): to the object's own location i (the thugs back to their places at 4096: a run).
Float Function S_MoveNodeLocation(Int i, Int speed)
  Float[] at = LocationOf(i)
  If !at
    Return 0.0
  EndIf
  Return GoTo(at[0], at[1], at[2], Pace(speed), None)
EndFunction

Int Function S_AtNodeMarker(Int n, Int dist)
  ObjectReference m = Marker(n)
  ; Cyrus's walk there has ended, as near as his path goes: his feet are 74 below the marker, Redguard's body height.
  If !m || Who == Game.GetPlayer()
    Return 1
  EndIf
  Return B(Who.GetDistance(m) * 256.0 <= dist)
EndFunction

; Back in their seat is back at their place: it stands a step from where the script has them.
Int Function S_AtNodeLocation(Int i, Int dist)
  Actor a = Who as Actor
  If a && a.GetSitState() != 0
    Return 1
  EndIf
  Return B(S_DistanceToLocation(i) <= dist)
EndFunction

; ResetRotation(x, y, z): the axes flagged go back to the start angle, the others stay (Redguard's x, y, z are
; Skyrim's x, z, y).
Int Function S_ResetRotation(Int ox, Int oy, Int oz)
  TMRgSoup carrier = Who as TMRgSoup
  If !carrier
    Return 0
  ElseIf !(Who as Actor)
    Motion(Who, TURN_BACK, 0.0, ox, oy, oz)
  ElseIf oy != 0 && !HasSeat(Who as Actor)
    Who.SetAngle(Who.GetAngleX(), Who.GetAngleY(), carrier.StartHeading())
  EndIf
  Return 0
EndFunction

Float Function StartHeading()
  Setup()
  Return startAZ
EndFunction

Int Function S_ReloadRotation()
  Return S_ResetRotation(1, 1, 1)
EndFunction

; ResetPosition(x, y, z): the axes flagged go back to the start position, the others stay (Redguard's y is up,
; Skyrim's z).
Int Function S_ResetPosition(Int ox, Int oy, Int oz)
  Float px = Who.GetPositionX()
  Float py = Who.GetPositionY()
  Float pz = Who.GetPositionZ()
  Float sx = startX
  Float sy = startY
  Float sz = startZ
  If Who != Self
    TMRgSoup other = Who as TMRgSoup
    If !other
      Return 0
    EndIf
    sx = other.StartPos(0)
    sy = other.StartPos(1)
    sz = other.StartPos(2)
  EndIf
  If ox != 0
    px = sx
  EndIf
  If oz != 0
    py = sy
  EndIf
  If oy != 0
    pz = sz
  EndIf
  SetPos(Who, px, py, pz)
  Return 0
EndFunction

; FacePlayer(duration): a task turning Who toward the player, done when duration - 1 ticks have passed
; (engine/SOUP.html; the game's calls give 12 and 8: 0.9 s and 0.58 s).
Float Function S_FacePlayer(Int duration)
  Float seconds = 0.3
  If duration > 1
    seconds = (duration - 1) / 12.14
  EndIf
  Actor p = Game.GetPlayer()
  If !p || p == Who
    Return 0.0
  EndIf
  Return TurnRight(Who.GetHeadingAngle(p), seconds)
EndFunction

Float Function S_FacePlayerInertia(Int speed)
  Return FaceRef(Game.GetPlayer())
EndFunction

Float Function S_FaceObject(Int n)
  Return 0.0
EndFunction

Float Function FaceRef(ObjectReference r)
  If !r || r == Who
    Return 0.0
  EndIf
  Return TurnRight(Who.GetHeadingAngle(r), 0.3)
EndFunction

; An actor slid to a point turned to az, let go by the first tick after the trip's time (Release): an actor's
; translation runs until StopTranslation, and while it runs it holds the actor where it took them (the player lined up
; at a lever stayed there: SetPosition did nothing, 2026-12-15 in game). Not waited for here: a script waiting in it
; and stopping the translation mid-conversation closed Tobias's (0100_tobias, 2026-12-15). Returns the trip's time.
Actor slid = None
Float slidUntil = 0.0

Float Function Slide(Actor a, Float tx, Float ty, Float tz, Float az, Float speed, Float turn)
  Release(True)
  Float dx = tx - a.GetPositionX()
  Float dy = ty - a.GetPositionY()
  Float dz = tz - a.GetPositionZ()
  Float t = Math.sqrt(dx * dx + dy * dy + dz * dz) / speed
  a.TranslateTo(tx, ty, tz, a.GetAngleX(), a.GetAngleY(), az, speed, turn)
  slid = a
  slidUntil = Now() + t + 0.1
  Return t
EndFunction

; The slid actor let go once its trip is over (or now, when forced). One who rides goes on with a turn not yet done.
Function Release(Bool now)
  If slid && (now || Now() >= slidUntil)
    slid.StopTranslation()
    slid = None
    Actor a = (Self as ObjectReference) as Actor
    If !now && turnEnds - Now() > 0.1
      Turn(a)
    ElseIf !now && goalSeconds > 0.0 && Rides(a)
      Roll(a, goalX, goalY, goalSeconds)
    EndIf
  EndIf
EndFunction

; One who rides a machine (Erasmo): it drives on while it turns, so that he goes round in a bow.
; See: docs/commentary/tes4_export_redguard.md#rides
Float turnTo = 0.0
Float turnEnds = 0.0
; Where he drives once he has turned to it, and for how long (0: nowhere).
Float goalX = 0.0
Float goalY = 0.0
Float goalSeconds = 0.0

; Whether `a` is this script's own rider, free to move.
Bool Function Rides(Actor a)
  Return Rolls && (a as ObjectReference) == (Self as ObjectReference) && !a.IsInCombat() && !a.IsInDialogueWithPlayer()
EndFunction

; Drives to a point in `seconds`, turning meanwhile by its share of the turn under way.
Function Roll(Actor a, Float tx, Float ty, Float seconds)
  goalSeconds = 0.0
  act = Rolls[0]
  actEnd = pose
  posing = ""
  Idles()
  Drive(a, tx, ty, seconds)
EndFunction

; Turns to a point at the pace of his script's turns (50 degrees a second), then drives there at that of its walks (80
; units a second); the time both take, with the ticks that part them.
Float Function RollTo(Actor a, Float tx, Float ty)
  Float dx = tx - a.GetPositionX()
  Float dy = ty - a.GetPositionY()
  Float seconds = Math.sqrt(dx * dx + dy * dy) / 80.0
  If seconds < 0.1
    Return 0.0
  EndIf
  Float degrees = 0.0
  If dy != 0.0
    degrees = Math.atan(dx / dy)
  ElseIf dx != 0.0
    degrees = 90.0
  EndIf
  If dy < 0.0 || dy == 0.0 && dx < 0.0
    degrees += 180.0
  EndIf
  degrees = Wrap(degrees - a.GetAngleZ())
  If Math.abs(degrees) <= 2.0
    Roll(a, tx, ty, seconds)
    Return seconds
  EndIf
  Steer(a, degrees, Math.abs(degrees) / 50.0)
  goalX = tx
  goalY = ty
  goalSeconds = seconds
  Return seconds + Math.abs(degrees) / 50.0 + 0.8
EndFunction

Function Steer(Actor a, Float degrees, Float seconds)
  If Math.abs(degrees) > 2.0
    turnTo = a.GetAngleZ() + degrees
    turnEnds = Now() + seconds
    goalSeconds = 0.0
    Turn(a)
  EndIf
EndFunction

; The rest of a turn on the spot: a translation turns no one who has nowhere to go, so it goes half a unit.
Function Turn(Actor a)
  Drive(a, a.GetPositionX() + 0.5, a.GetPositionY(), turnEnds - Now())
EndFunction

; The path stays level: his own pitch is where he looks. A turn's end is what the script asked for, never what he faces at
; the moment: read while he turns, that is behind by the time the slide begins, and turned him back.
Function Drive(Actor a, Float tx, Float ty, Float seconds)
  Float dx = tx - a.GetPositionX()
  Float dy = ty - a.GetPositionY()
  Float az = a.GetAngleZ()
  Float turn = 0.0
  If seconds < 0.1
    seconds = 0.1
  EndIf
  If turnEnds > 0.0
    Float off = Math.abs(Wrap(turnTo - az))
    Float left = turnEnds - Now()
    If left < off / 100.0
      left = off / 100.0
    EndIf
    If left > 0.0
      turn = off / left
    EndIf
    az = turnTo
  EndIf
  Slide(a, tx, ty, a.GetPositionZ(), az, Math.sqrt(dx * dx + dy * dy) / seconds, turn)
EndFunction

; A teleporter: Cyrus put at an offset from this object (256ths: x east, y down, z north), his facing his own.
; MovePlayerAboveMe(x, y, z, angle) (engine/SOUP.html): the player placed at an offset (256ths, Redguard's x east,
; y down, z north) turned by Who's orientation and added to its position.
Int Function S_MovePlayerAboveMe(Int a, Int b, Int c, Int d)
  Actor p = Game.GetPlayer()
  Float[] ax = LocalAxis(0)
  Float[] ay = LocalAxis(1)
  Float[] az = LocalAxis(2)
  Float ox = (ax[0] * a + ay[0] * b + az[0] * c) / 256.0
  Float oy = (ax[1] * a + ay[1] * b + az[1] * c) / 256.0
  Float oz = (ax[2] * a + ay[2] * b + az[2] * c) / 256.0
  p.SetPosition(Who.GetPositionX() + ox, Who.GetPositionY() + oy, Who.GetPositionZ() + oz)
  Return 0
EndFunction

; The player inside a rectangle the translator stretched into Skyrim's world (x, y bounds).
Int Function S_InRectangleSk(Int x1, Int y1, Int x2, Int y2)
  Actor p = Game.GetPlayer()
  Float px = p.GetPositionX()
  Float py = p.GetPositionY()
  Return B(px >= x1 && px <= x2 && py >= y1 && py <= y2)
EndFunction

Int Function S_MoveAboveMe()
  Return 0
EndFunction

; PushPlayer('gremlin') / PopPlayer: the player as the gremlin and back (TMRgState; the argument, a script string,
; always names the gremlin: 27 and 30 uses, all of it).
Int Function S_PushPlayer(Int a)
  ReleaseSpell()
  RG.PushPlayer()
  Return 0
EndFunction

Int Function S_PopPlayer()
  RG.PopPlayer()
  Return 0
EndFunction

; X.Offset fastens this script's object to X where both stand: it goes with X, unturned, until UnOffset. Every use has
; the offset 0, 0, 0. LegacyRuntime carries it (RGMotion's FASTEN). Fastened already, nothing happens: planks ask again
; each round. See: docs/commentary/tes4_export_redguard.md#offset
ObjectReference fastenedTo = None

Int Function S_Offset(Int ox, Int oy, Int oz)
  If fastenedTo != Who
    fastenedTo = Who
    ; Redguard starts a scene's scripts in one frame, so an Offset in the first round counts from where both were placed:
    ; here the observatory's telescope already swings when its lift plate's script starts.
    Int op = FASTEN
    If _run <= 1
      op = FASTEN_AT_START
    EndIf
    Home().SendModEvent("RGMotion", op + " " + Who.GetFormID() + " " + StartPlace(Who) + " " + StartOf(Who) + " 0 " + StartPlace(Home()) + " " + StartOf(Home()), 0.0)
  EndIf
  Return 0
EndFunction

Int Function S_UnOffset()
  If fastenedTo
    fastenedTo = None
    Home().SendModEvent("RGMotion", LET_GO + "", 0.0)
  EndIf
  Return 0
EndFunction

; PlayerOffsettask holds the player to the object as it goes, until its tasks are killed: Cyrus aboard the boatman's boat.
; LegacyRuntime carries him (RGMotion's FASTEN); Skyrim's SetVehicle never follows an object moved by a script.
; See: docs/commentary/tes4_export_redguard.md#slaves
Bool carrying = False

Float Function S_PlayerOffsettask(Int ox, Int oy, Int oz)
  Actor p = Game.GetPlayer()
  carrying = True
  p.SendModEvent("RGMotion", FASTEN + " " + Who.GetFormID() + " 0 0 0 " + StartOf(Who) + " 0 0 0 0 " + StartOf(p), 0.0)
  Return 0.0
EndFunction

; BounceObject(power, speed, steer): Cyrus thrown up and forward. Its lift is his jump height (attribute 32, 70 in all
; 26 scenes) a tick and loses (256 - power) / 16 a tick; he moves (128 - speed) / 3 a tick, and falls as from a jump.
; See: docs/commentary/tes4_export_redguard.md#pit-explosion
Int Function S_BounceObject(Int power, Int speed, Int steer)
  Float ticks = 70.0 * 16.0 / (256 - power)
  Float on = ticks * (128 - speed) / 3.0
  Float heading = Game.GetPlayer().GetAngleZ()
  RG.SendModEvent("RGThrow", (on * Math.sin(heading)) + "|" + (on * Math.cos(heading)), ticks * 70.0 / 2.0)
  Return 0
EndFunction

; ---- visibility and life ----

; A load door stays: the store's and the smugglers' scripts hide the model marking their place in the editor.
Int Function S_HideMe()
  If (Exit && Exit == Who) || (Unseen && Who == Self)
    Return 0
  EndIf
  Who.Disable()
  Return 0
EndFunction

Int Function S_ShowMe()
  If Who == Self && Who.IsDisabled() && (Who as Actor)
    perched = True
    perchPc = -1
    perchX = Who.GetPositionX()
    perchY = Who.GetPositionY()
    perchZ = Who.GetPositionZ()
  EndIf
  Who.Enable()
  Return 0
EndFunction

; A shell's own program acts on the player (Home), but KillMe in it ends the shell: the player is never killed
; (Dram's loadball shell looped on its LoadWorld, sending Cyrus back to where he woke, 2026-12-18).
Int Function S_KillMe()
  ObjectReference me = Who
  If Shell && Who == Game.GetPlayer()
    me = Self
  EndIf
  Actor a = me as Actor
  If a
    If !a.IsDead() && a != Game.GetPlayer()
      a.Kill()
    EndIf
    Return 0
  EndIf
  If me == Self
    killed = True
    _pc = -1
    pc0 = -1
    pc1 = -1
    Disable()
    If Shell
      Delete()
    EndIf
  Else
    Who.Disable()
  EndIf
  Return 0
EndFunction

Int Function S_KillMyTasks()
  If carrying
    carrying = False
    Game.GetPlayer().SendModEvent("RGMotion", LET_GO + "", 0.0)
    Game.GetPlayer().StopTranslation()
  EndIf
  Who.StopTranslation()
  If !(Who as Actor)
    Motion(Who, STOP, 0.0, 0.0, 0.0, 0.0)
  EndIf
  Slots()
  Int k = 0
  While k < 6
    If mSite[k] >= 0
      EndSlot(k)
    EndIf
    k += 1
  EndWhile
  AmbientEnd()
  Return 0
EndFunction

Int Function S_EnableHook()
  hookOn = True
  Return 0
EndFunction

Int Function S_DisableHook()
  hookOn = False
  Return 0
EndFunction

; Redguard's object attributes (SOUP386.DEF attr_*, 0-126): every one is kept on the object (GetAttribute reads it
; back) and these act in Skyrim: 2 strength, 3 health, 4 armor and 120 invulnerable as actor values; 29 group (the
; barrier SyncWithGroup waits at); 44 panic group, the idle an actor stands in (Skyrim's idle for it); 47-49 the
; camera's target offset (how high a shot looks at the object); 58 aggression; 102 the one weapon that hurts it. The rest tune Redguard's own movement,
; animation and collision.
Int[] Function AttrsOf(ObjectReference r)
  TMRgSoup other = r as TMRgSoup
  If r != Self && other
    Return other.Attributes()
  EndIf
  If !attrs
    Setup()
  EndIf
  Return attrs
EndFunction

Int[] Function Attributes()
  Setup()
  Return attrs
EndFunction

; PushAnimation, for a prop drawn with Redguard's animation groups: its clip once, then its idle group (attribute 44)
; again. How long the clip takes.
; See: docs/commentary/tes4_export_redguard.md#animation-groups
Float Function S_PushAnimation(String clip, Float seconds)
  clipEnds = Now() + seconds
  idling = -1
  PlayAnimation(clip)
  Return seconds
EndFunction

; PushAnimation of a person, who shows none of it: the script still waits the time it took, unless it holds the player, or
; until the person is used (Tick) or talked with (OnUpdate). See: docs/commentary/tes4_export_redguard.md#unseen-animations
; One that follows another counts from that one's end (`actEnds`, 0 after any other wait): the code between them, a frame
; a call, took no time in Redguard.
Bool acting = False
Float actEnds = 0.0

Float Function S_ActAnimation(Float seconds)
  _waits = True
  If myLocks > 0
    Return 0.0
  ElseIf thread != 0
    Return seconds
  EndIf
  Float now = Now()
  Float left = seconds
  If actEnds > 0.0 && now > actEnds
    left = actEnds + seconds - now
    If left < 0.0
      left = 0.0
    EndIf
  EndIf
  acting = True
  actEnds = now + left
  Return left
EndFunction

; PushAnimation of the group a person casts with: he casts RG's spell `kind` as Skyrim's people do, and what the script
; has it do (S_OpenShell's shot, S_PushPlayer) waits for it to leave his hand. -1 is N'Gasta: his own graph lifts his arms
; and holds the spell. See: docs/commentary/tes4_export_redguard.md#scripted-casts
Actor caster = None
Int castKind = -1

Int Function S_PushCast(Int kind)
  casting = True
  caster = Who as Actor
  castKind = kind
  If kind < 0
    Debug.SendAnimationEvent(Who, "Spell_FireForget_LH")
  Else
    RG.CastBy(caster, kind)
  EndIf
  Return 0
EndFunction

; The spell pushed last leaves his hand.
Function ReleaseSpell()
  If !casting
    Return
  EndIf
  casting = False
  If castKind < 0
    Debug.SendAnimationEvent(caster, "Spell_Release")
  Else
    RG.AwaitCast(caster, castKind)
  EndIf
EndFunction

; FlatAnimate on a person: Skyrim's burst of a summoning where he stands, unless it is the spell he casts.
Int Function S_Burst()
  If !casting
    RG.BurstAt(Who)
  EndIf
  Return 0
EndFunction

; The idle clip of a prop that Performs, once the pushed one has ended.
Function Idles()
  If Performs && idling != attrs[44] && Now() >= clipEnds && Is3DLoaded()
    idling = attrs[44]
    PlayAnimation("Idle" + idling)
  EndIf
  String wanted = pose
  If act != ""
    wanted = act
  EndIf
  ; A body just made drops events until its graph runs, and nothing tells: one that lasts is sent twice more.
  If posing == wanted && wanted != "" && unsure > 0 && Now() >= sureAt && (act == "" || due0 - Now() > 5.0)
    unsure -= 1
    posing = ""
  EndIf
  If posing != wanted && Is3DLoaded()
    sureAt = Now() + 3.0
    If wanted != ""
      S_Gesture(wanted)
    Else
      Debug.SendAnimationEvent(Self, poseEnd)
    EndIf
    posing = wanted
  EndIf
EndFunction

; What people are seen to do (redguard_acts.json), by the events of Skyrim's character graph: the pose of the group they
; idle in, and what a pushed group shows for its time, each sent again when their 3D is new (Lakene's work began before
; he was in sight); and a gesture nothing waits for.
; See: docs/commentary/tes4_export_redguard.md#acts
String pose = ""
String poseEnd = ""
String posing = ""
String act = ""
String actEnd = ""
Int unsure = 0
Float sureAt = 0.0

Int Function S_Pose(Int group, String begin, String end)
  pose = begin
  If end != ""
    poseEnd = end
  EndIf
  Return S_SetAttribute(44, group)
EndFunction

Float Function S_Act(Float seconds, String begin, String end)
  Float left = S_ActAnimation(seconds)
  If left > 0.0
    act = begin
    actEnd = end
    posing = ""
    Idles()
  EndIf
  Return left
EndFunction

Function EndAct()
  If act == ""
    Return
  EndIf
  posing = pose
  If actEnd != ""
    Debug.SendAnimationEvent(Self, actEnd)
    posing = ""
  EndIf
  act = ""
EndFunction

Int Function S_Gesture(String begin)
  Actor a = (Self as ObjectReference) as Actor
  If a && a.GetSitState() == 0 && !a.IsInCombat()
    Debug.SendAnimationEvent(a, begin)
  EndIf
  Return 0
EndFunction

Int Function S_SetAttribute(Int attr, Int v)
  If attr < 0 || attr >= 128
    Return 0
  EndIf
  Int[] at = AttrsOf(Who)
  If at
    at[attr] = v
  EndIf
  Idles()
  Actor a = Who as Actor
  If !a
    Return 0
  EndIf
  If attr == 2
    S_setStrength(v)
  ElseIf attr == 3 && v > 0 && a != Game.GetPlayer()
    S_setHealth(v)
  ElseIf attr == 4
    a.SetActorValue("DamageResist", v)
  ElseIf attr == 58 && a != Game.GetPlayer()
    If v > 0
      a.SetActorValue("Aggression", 1)
    Else
      a.SetActorValue("Aggression", 0)
    EndIf
  ElseIf attr == 102
    Harden(a, v != 0)
  ElseIf attr == 120
    a.SetGhost(v != 0)
  EndIf
  Return 0
EndFunction

Int Function S_GetAttribute(Int attr)
  Int[] at = AttrsOf(Who)
  If !at || attr < 0 || attr >= 128
    Return 0
  EndIf
  Return at[attr]
EndFunction

Int Function S_GetMyAttr(Int attr)
  Return S_GetAttribute(attr)
EndFunction

Int Function S_SetMyAttr(Int attr, Int v)
  Return S_SetAttribute(attr, v)
EndFunction

; ---- group synchronisation ----

; SyncWithGroup: the group's members wait for one another (Redguard's machines turning together): once all of them wait
; at some point, those at the group's next point go on (TMRgState.SyncRelease). One that polls 300 times, for a
; member that isn't running (unloaded, gone), lets them go; polls, as seconds pass while a slow part is still turning. The releases are counted in one array every script reads:
; asked of RG, 30 parts' polls waited their turn behind each other.
; Where this member stands in SyncHeld, that array, and the hold it was let go from (-1: every member has seen that).
Int syncSlot = -1
Int[] syncHeld
Int syncLeft = -1

; Those let go together look at the flags in one frame there, and each at its next poll here: a flag one of them writes
; waits until the others have looked, three seconds at most. See: docs/commentary/tes4_export_redguard.md#group-sync
Function AwaitGroup()
  Int tries = 0
  While syncLeft >= 0 && tries < 60
    If syncHeld.Find(syncLeft, SyncGroup * 32) < 0
      syncLeft = -1
    Else
      Utility.Wait(0.05)
      tries += 1
    EndIf
  EndWhile
  syncLeft = -1
EndFunction

Float Function S_SyncWithGroup(Int point)
  If SyncGroup < 0 || SyncMembers <= 1
    Return 0.0
  EndIf
  If !syncWaiting
    syncIndex = SyncGroup * 8 + point - 1
    syncGen = RG.SyncJoin(SyncGroup, SyncMembers, point)
    If syncSlot < 0
      syncSlot = RG.SyncSlot(SyncGroup)
      syncHeld = RG.SyncHeld
    EndIf
    syncHeld[syncSlot] = syncIndex * 1000000 + syncGen
    syncWaiting = True
    syncPolls = 0
  EndIf
  If !syncReleases
    syncReleases = RG.SyncReleases
  EndIf
  If syncReleases[syncIndex] != syncGen
    syncWaiting = False
    syncLeft = syncHeld[syncSlot]
    syncHeld[syncSlot] = -1
    Return 0.0
  EndIf
  syncPolls += 1
  If syncPolls > 300
    RG.SyncRelease(SyncGroup)
    syncPolls = 0
  EndIf
  Return Retry(0.05)
EndFunction

Float Function S_SyncWithUser(Int point)
  Return S_SyncWithGroup(point)
EndFunction

; ---- combat and health ----

Int Function S_beginCombat()
  Actor a = Who as Actor
  If a && a != Game.GetPlayer() && !a.IsDead()
    a.StartCombat(Game.GetPlayer())
  EndIf
  Return 0
EndFunction

Int Function S_endCombat()
  Actor a = Who as Actor
  If a && a != Game.GetPlayer()
    a.StopCombat()
  EndIf
  Return 0
EndFunction

Int Function S_isFighting()
  Actor a = Who as Actor
  If a
    Return B(a.IsInCombat())
  EndIf
  Return 0
EndFunction

Int Function S_isDead()
  Actor a = Who as Actor
  If a
    Return B(a.IsDead())
  EndIf
  TMRgSoup prop = Who as TMRgSoup
  Return B(Who.IsDisabled() || (prop && prop.IsBroken()))
EndFunction

; Health is Redguard's 0-100 (Cyrus's full health is 100): a share of the actor's whole health.
Float Function MaxHealth(Actor a)
  Float pct = a.GetActorValuePercentage("Health")
  If pct > 0.001
    Return a.GetActorValue("Health") / pct
  EndIf
  Return a.GetBaseActorValue("Health")
EndFunction

; adjustHealth(delta, kill): delta of Redguard's 0-100 health; kill 0 keeps the actor alive (the game's 137 damaging
; calls pass 1, Arkay's heal 0).
Int Function S_adjustHealth(Int delta, Int kill)
  Actor a = Who as Actor
  If !a
    Return 0
  EndIf
  Float amount = MaxHealth(a) * delta / 100.0
  If amount < 0.0
    If kill == 0
      Float now = a.GetActorValue("Health")
      If -amount >= now
        amount = -(now - 1.0)
      EndIf
    EndIf
    If amount < 0.0
      a.DamageActorValue("Health", -amount)
    EndIf
  ElseIf amount > 0.0
    a.RestoreActorValue("Health", amount)
  EndIf
  Return 0
EndFunction

Int Function S_setHealth(Int v)
  Actor a = Who as Actor
  If !a
    Return 0
  EndIf
  If v <= 0
    Harden(a, False)
  EndIf
  Float full = MaxHealth(a)
  Float now = a.GetActorValue("Health")
  Float want = full * v / 100.0
  If want < now
    a.DamageActorValue("Health", now - want)
  ElseIf want > now
    a.RestoreActorValue("Health", want - now)
  EndIf
  Return 0
EndFunction

Int Function S_health()
  Actor a = Who as Actor
  If a
    Return (a.GetActorValuePercentage("Health") * 100.0) as Int
  EndIf
  Return 0
EndFunction

Int Function S_setStrength(Int v)
  Actor a = Who as Actor
  If a
    a.SetActorValue("AttackDamageMult", 1.0 + v / 100.0)
  EndIf
  Return 0
EndFunction

Int Function S_strength()
  Actor a = Who as Actor
  If a
    Return ((a.GetActorValue("AttackDamageMult") - 1.0) * 100.0) as Int
  EndIf
  Return 0
EndFunction

Int Function S_setArmor(Int v)
  Actor a = Who as Actor
  If a
    a.SetActorValue("DamageResist", v)
  EndIf
  Return 0
EndFunction

Int Function S_armor()
  Actor a = Who as Actor
  If a
    Return a.GetActorValue("DamageResist") as Int
  EndIf
  Return 0
EndFunction

Int Function S_resurrect()
  Actor a = Who as Actor
  If a && a.IsDead()
    a.Resurrect()
  EndIf
  Return 0
EndFunction

; A projectile (fireball, dragon's fire) at the player. His own is what the Flask of Lillandril caught, thrown back at
; who shot it: five kill (docs/commentary/tes4_export_redguard.md#flask-catches).
Int Function S_shoot(Int a, Int b, Int c, Int d, Int e, Int f, Int g)
  Actor p = Game.GetPlayer()
  If Who != p
    RG.Fireball.Cast(Who, p)
    Return 0
  EndIf
  Actor from = RG.Shooter as Actor
  If from && !from.IsDead()
    RG.Fireball.Cast(p, from)
    from.DamageActorValue("Health", MaxHealth(from) / 5.0 + 1.0)
  EndIf
  Return 0
EndFunction

Int Function S_shootPlayer(Int a, Int b, Int c, Int d)
  Return S_shoot(a, b, c, d, 0, 0, 0)
EndFunction

; A living dragon breathes when his own combat has him do it; the script's per-step call only moved Redguard's flames.
Int Function S_DragonBreath()
  If RG.Breath && !(Who as Actor)
    RG.Breath.Cast(Who, Game.GetPlayer())
  EndIf
  Return 0
EndFunction

Int Function S_DragonBreathTask()
  Return S_DragonBreath()
EndFunction

Int Function S_GolemSteam()
  Return 0
EndFunction

Int Function S_AddFlatEffect(Int a, Int b, Int c, Int d, Int e, Int f)
  Return 0
EndFunction

; ZapPlayer(v): v of Redguard's 0-100 health off the player (as adjustHealth and setHealth scale it; 2026-10-29, it
; took v raw points of Skyrim's health).
Int Function S_ZapPlayer(Int v)
  Actor p = Game.GetPlayer()
  Float amount = MaxHealth(p) * v / 100.0
  If amount > 0.0
    p.DamageActorValue("Health", amount)
  ElseIf amount < 0.0
    p.RestoreActorValue("Health", -amount)
  EndIf
  Return 0
EndFunction

; CollidePlayerWeapon(x, y, z, radius): whether the player's drawn blade is within radius of that point off this object.
; The hand is what Skyrim places; the sabre reaches 67 on from it.
Int Function S_CollidePlayerWeapon(Int a, Int b, Int c, Int d)
  Actor p = Game.GetPlayer()
  If !p.IsWeaponDrawn()
    Return 0
  EndIf
  Float dx = NetImmerse.GetNodeWorldPositionX(p, "WEAPON", False) - Who.GetPositionX() - a / 256.0
  Float dy = NetImmerse.GetNodeWorldPositionY(p, "WEAPON", False) - Who.GetPositionY() - c / 256.0
  Float dz = NetImmerse.GetNodeWorldPositionZ(p, "WEAPON", False) - Who.GetPositionZ() + b / 256.0
  Return B(Math.sqrt(dx * dx + dy * dy + dz * dz) <= d / 256.0 + 67.0)
EndFunction

; The projectile's flight, in its own program (a shell beside the player): a bolt from who shot it. Raised and turned to
; it, the Flask catches it as Skyrim's spell absorption does (docs/commentary/tes4_export_redguard.md#flask-catches).
Int Function S_projectileAI()
  Actor p = Game.GetPlayer()
  Actor from = RG.Shooter as Actor
  If !from
    Return 0
  EndIf
  Bool raised = Flag(361) == 1 && Math.abs(p.GetHeadingAngle(from)) < 45.0
  If raised
    p.ModActorValue("AbsorbChance", 100.0)
  EndIf
  RG.Fireball.Cast(from, p)
  If raised
    Utility.Wait(1.0)
    p.ModActorValue("AbsorbChance", -100.0)
    RG.Caught = True
  EndIf
  Return 0
EndFunction

; The Flask's script, once a round while it is raised (SOUP's scriptrv): whether it caught a shot to throw back.
Bool Function Caught()
  Bool one = RG.Caught
  RG.Caught = False
  Return one
EndFunction

; chargeWeapon(1): the sabre (item 1) becomes the burning one (75) in the player's hand; 0 turns it back, which
; Redguard's engine does at the first blow that lands. See: docs/commentary/tes4_export_redguard.md#blows
Int Function S_chargeWeapon(Int a)
  Actor p = Game.GetPlayer()
  Form from = ItemForm(75)
  Form to = ItemForm(1)
  If a
    from = ItemForm(1)
    to = ItemForm(75)
  EndIf
  If p.GetItemCount(from) > 0
    p.AddItem(to, 1, True)
    p.EquipItem(to, False, True)
    p.RemoveItem(from, 1, True)
  EndIf
  Return 0
EndFunction

; ---- the player ----

; ACTIVATE(label) / TorchActivate(label) (Redguard Preservation engine/hud.html): true on the call made while the
; player uses the object (here: activates it in Skyrim, consumed by the first call), unless the player is locked
; out or the activation hold-off runs. Firing starts the hold-off for every object: 22 ticks (1.8 s). A label without an
; RTX entry never activates (the translator writes 0). Redguard also wanted the sword sheathed and no torch burning; in
; Skyrim a lever takes any hand (docs/commentary/tes4_export_redguard.md#any-hand).
Int Function S_ACTIVATE(Int label)
  Return Activation()
EndFunction

; Where a script also asks TorchActivate, the two are told apart: a use with no torch in the left hand, and one with. A
; use of the other kind still stands: the lighthouse's pyre takes either, and the first question lost it the second.
Int Function S_BareActivate(Int label)
  If Game.GetPlayer().GetEquippedItemType(0) == 11
    Return 0
  EndIf
  Return Activation()
EndFunction

Int Function S_TorchActivate(Int label)
  If Game.GetPlayer().GetEquippedItemType(0) != 11
    Return 0
  EndIf
  Return Activation()
EndFunction

Int Function Activation()
  If !activated
    Return 0
  EndIf
  activated = False
  Float now = Now()
  If !Game.IsActivateControlsEnabled() || now < RG.ActivateHold
    Return 0
  EndIf
  RG.ActivateHold = now + 22.0 / 12.14
  Return 1
EndFunction

; Deactivate: the hold-off ends (engine/hud.html).
Int Function S_Deactivate()
  RG.ActivateHold = 0.0
  Return 0
EndFunction

; In 256ths. A player in another place is as far as an Int goes: GetDistance gives 3.4e38 there, and its 256ths
; cast to Int came out negative, "near" (Dram in the palace shot Cyrus in the catacombs again, 2026-12-18).
; A player using the object is at it and looking at it (Used): Skyrim's reach is its own, and a door 170 off its
; script, or picked by its edge, would ignore him.
Bool Function Used()
  Return activated && Who == Self
EndFunction

; The distances along the three axes added up, less what Skyrim's body keeps him off; past what any script asks for
; (2848), the straight one, a single call. Never less than that one: a jump between two of the reads mixes two places.
; See: docs/commentary/tes4_export_redguard.md#player-distance
Int Function S_PlayerDistance()
  If Used()
    Return 256
  EndIf
  Actor p = Game.GetPlayer()
  Float d = Who.GetDistance(p)
  If d >= 8388607.0
    Return 2147483647
  EndIf
  If d < 4096.0
    Float least = d - 23.0
    Float dx = Math.abs(p.GetPositionX() - Who.GetPositionX())
    Float dy = Math.abs(p.GetPositionY() - Who.GetPositionY())
    Float pz = p.GetPositionZ()
    If pz < 0.0 && p.IsSwimming() && !p.IsInInterior()
      ; Redguard's swimmer never leaves the surface; Skyrim's sinks out of a shark's reach.
      pz = 0.0
      least = 0.0
    EndIf
    d = dx + dy + Math.abs(pz - Who.GetPositionZ()) - 4.0
    If dx + dy > 1.0
      d -= 19.0 * (dx + dy) / Math.sqrt(dx * dx + dy * dy)
    EndIf
    If d < least
      d = least
    EndIf
    If d < 0.0
      d = 0.0
    EndIf
  EndIf
  Return (d * 256.0) as Int
EndFunction

Int Function S_AcuratePlayerDistance()
  If Used()
    Return 256
  EndIf
  Float d = Who.GetDistance(Game.GetPlayer())
  If d >= 8388607.0
    Return 2147483647
  EndIf
  Return (d * 256.0) as Int
EndFunction

Int Function S_PlayerInSight()
  Actor p = Game.GetPlayer()
  Actor a = Who as Actor
  If a && a != p
    Return B(a.HasLOS(p))
  EndIf
  Return B(p.HasLOS(Who) || Who.GetDistance(p) < 400.0)
EndFunction

; The player looking at the object: within arc (2048ths) of straight at it.
Int Function S_PlayerLooking(Int arc)
  If Used()
    Return 1
  EndIf
  Float h = Game.GetPlayer().GetHeadingAngle(Who)
  Return B(Math.abs(h) <= arc * 360.0 / 2048.0 + 1.0)
EndFunction

; Whether a turn (degrees) is within `width` (2048ths) of none.
Bool Function Within(Float turn, Int width)
  Return Math.abs(Wrap(turn)) <= width * 360.0 / 2048.0
EndFunction

; The heading of the object's front. Its Z angle alone is not that once it has rolled over: Skyrim writes the
; observatory's wheel, half a turn round, as -180, 0, 237 for a front at 303.
Float Function Face(ObjectReference r)
  Float yaw = r.GetAngleZ()
  Float east = Math.sin(yaw) * Math.cos(r.GetAngleY())
  Float north = Math.cos(yaw) * Math.cos(r.GetAngleX())
  Float front = 0.0
  If Math.abs(north) > Math.abs(east)
    front = Math.atan(east / north)
    If north < 0.0
      front += 180.0
    EndIf
  ElseIf east != 0.0
    front = 90.0 - Math.atan(north / east)
    If east < 0.0
      front += 180.0
    EndIf
  Else
    front = yaw
  EndIf
  Return front
EndFunction

; The player round the object within `width` of `center` (2048ths; RGFX.EXE 0x45378): 1024 is before its face, 0 behind.
Int Function S_PlayerArc(Int center, Int width)
  Return B(Within(Who.GetHeadingAngle(Game.GetPlayer()) + Who.GetAngleZ() - Face(Who) + 180.0 - center * 360.0 / 2048.0, width))
EndFunction

; Which way the object is from the player (0x45ab3), 2048ths against the clock.
Int Function S_PlayerArcTan()
  Actor p = Game.GetPlayer()
  Return Math.LogicalAnd(((-p.GetAngleZ() - p.GetHeadingAngle(Who)) * 2048.0 / 360.0) as Int, 2047)
EndFunction

; The player turned the way the object faces plus `angle` (against the clock), within `width` (2048ths; 0x4530a).
Int Function S_PlayerFacing(Int angle, Int width)
  Return B(Within(Game.GetPlayer().GetAngleZ() - Face(Who) + angle * 360.0 / 2048.0, width))
EndFunction

; The player standing on the object: over its footprint, his feet at one of its floors. On a rope he stands on nothing.
; Whether it asks for the player's feet: Redguard looked every frame, and the caverns' wheel turns for a Cyrus who only
; brushes its handle, a beam 24 wide he is over for 0.17 s.
Bool asksStand = False

Int Function S_PlayerStand()
  asksStand = True
  If OnRope()
    Return 0
  EndIf
  Actor p = Game.GetPlayer()
  Float east = p.GetPositionX() - Who.GetPositionX()
  Float north = p.GetPositionY() - Who.GetPositionY()
  Float up = p.GetPositionZ() - Who.GetPositionZ()
  If Math.abs(Wrap(Who.GetAngleX() - startAX)) + Math.abs(Wrap(Who.GetAngleY() - startAY)) > 20.0
    Return B(AtTipped(east, north, up, 32.0, 8.0))
  EndIf
  Return B(AtFloor(up, 32.0, 48.0) && OverFootprint(east, north, Who.GetAngleZ(), 8.0) && !BorneOver(p))
EndFunction

; The moving objects placed over this one's model: the player on one of them does not stand on this one. The palace's
; floor put the throne's flag back while it bore Cyrus up. See: docs/commentary/tes4_export_redguard.md#standing-on
ObjectReference[] Property Above Auto

Bool Function BorneOver(Actor p)
  Int i = 0
  While i < Above.Length
    TMRgSoup mover = Above[i] as TMRgSoup
    If mover && mover.Bears(p)
      Return True
    EndIf
    i += 1
  EndWhile
  Return False
EndFunction

; Whether the player is on this object, which may be a step ahead of him.
Bool Function Bears(Actor p)
  ObjectReference me = Home()
  Return AtFloor(p.GetPositionZ() - me.GetPositionZ(), 72.0, 72.0) && OverFootprint(p.GetPositionX() - me.GetPositionX(), p.GetPositionY() - me.GetPositionY(), me.GetAngleZ(), 8.0)
EndFunction

; Whether the feet touch the object tipped out of the pose Footprint was taken in (the scarab of the Dwarven Ruins and
; its legs turn over): this offset, turned back with it into that pose, is within `beside` of its model's outline and
; `over` of its height. At 32 of the outline the legs folded with Cyrus still on the walk before them, and back as he fell past.
Bool Function AtTipped(Float east, Float north, Float up, Float over, Float beside)
  If Heights.Length < 2
    Return False
  EndIf
  Float[] now = Matrix(Who.GetAngleX(), Who.GetAngleY(), Who.GetAngleZ())
  Float vx = east * now[0] + north * now[1] + up * now[2]
  Float vy = east * now[3] + north * now[4] + up * now[5]
  Float vz = east * now[6] + north * now[7] + up * now[8]
  Float[] was = Matrix(startAX, startAY, startAZ)
  Float height = vx * was[2] + vy * was[5] + vz * was[8]
  If height < Heights[0] - over || height > Heights[1] + over
    Return False
  EndIf
  Return OverFootprint(vx * was[0] + vy * was[3] + vz * was[6], vx * was[1] + vy * was[4] + vz * was[7], startAZ, beside)
EndFunction

; Whether a body this tall, its feet at this offset, touches the object's model as it is turned now.
Bool Function OnModel(Float east, Float north, Float up, Float tall)
  If Math.abs(Wrap(Who.GetAngleX() - startAX)) + Math.abs(Wrap(Who.GetAngleY() - startAY)) <= 20.0
    Return up <= Heights[1] && up + tall >= Heights[0] && OverFootprint(east, north, Who.GetAngleZ(), 22.0)
  EndIf
  Float at = 0.0
  While at <= tall
    If AtTipped(east, north, up + at, 22.0, 22.0)
      Return True
    EndIf
    at += 32.0
  EndWhile
  Return False
EndFunction

; Whether a height over the object's origin is at one of its model's floors: up to 32 under it (a lift on its way up)
; or 48 over it (one on its way down). The origin itself says nothing: the Palace's lift has its floor 160 below it.
Bool Function AtFloor(Float dz, Float under, Float over)
  Int i = 0
  While i < Floors.Length
    If dz > Floors[i] - under && dz <= Floors[i + 1] + over
      Return True
    EndIf
    i += 2
  EndWhile
  Return False
EndFunction

; Whether a point this far from the object, turned this way, is over its model, or within `slack` of it. Its bounding box is no answer: the
; catacombs' plates are triangles 17 apart, and the middle of plate 02 is in plate 04's box, which cleared the others.
Bool Function OverFootprint(Float east, Float north, Float turned, Float slack)
  Int n = Footprint.Length
  If n == 0
    Return False
  EndIf
  Float c = Math.cos(turned)
  Float s = Math.sin(turned)
  Float px = east * c - north * s
  Float py = east * s + north * c
  Float ax = Footprint[n - 2]
  Float ay = Footprint[n - 1]
  Int i = 0
  While i < n
    Float ex = Footprint[i] - ax
    Float ey = Footprint[i + 1] - ay
    If ex * (py - ay) - ey * (px - ax) < -slack * Math.sqrt(ex * ex + ey * ey)
      Return False
    EndIf
    ax = Footprint[i]
    ay = Footprint[i + 1]
    i += 2
  EndWhile
  Return True
EndFunction

; One look at whether the player touches the object's model. Its readings are some frames apart, so one look can mix two
; places: a touch is one that the next look sees too. See: docs/commentary/tes4_export_redguard.md#touch-twice
Bool Function Touches(Actor p)
  Return OnModel(p.GetPositionX() - Who.GetPositionX(), p.GetPositionY() - Who.GetPositionY(), p.GetPositionZ() - Who.GetPositionZ(), p.GetHeight())
EndFunction

; Touching the object: the player's body, 22 round and as tall as he is, meets its model's outline and height; without an
; outline, its widest side's circle. Redguard collides with the model itself: the catacombs' blade claws (CTBLADE1, a flat
; 184-long claw sweeping at the ring's height) hit a player on the ring, never one on the rune's raised center 78
; above, whom a plain distance check killed (rg-98).
Int Function S_PlayerCollide()
  Actor p = Game.GetPlayer()
  If Footprint && Heights && Who == Home()
    Return B(Touches(p) && Touches(p))
  EndIf
  Float reach = Who.GetWidth()
  If Who.GetLength() > reach
    reach = Who.GetLength()
  EndIf
  reach = reach / 2.0 + 22.0
  Float dx = p.GetPositionX() - Who.GetPositionX()
  Float dy = p.GetPositionY() - Who.GetPositionY()
  Float feet = p.GetPositionZ()
  Float middle = Who.GetPositionZ()
  Float h = Who.GetHeight()
  Return B(dx * dx + dy * dy <= reach * reach && feet <= middle + h && feet + p.GetHeight() >= middle - h)
EndFunction

Int Function S_PlayerCollideStatic()
  Return S_PlayerCollide()
EndFunction

; Cyrus hanging from this object (TMRgMove holds him under it).
Int Function S_PlayerHanging()
  ObjectReference h = RG.HangingOn()
  Return B(h && h == Who)
EndFunction

Int Function S_PlayerOnScape()
  Return B(!Game.GetPlayer().IsInInterior())
EndFunction

; PlayerStatus() (engine/SOUP.html): the class of the first of its rules the player meets, 0 for none: queued motion or a
; jump (1-4), falling (5-7), sliding (8), living states (9-12), animation groups (15-20), moved since the update began
; (21). The game's scripts test only for 0 (2 of them: standing still on something). Here: in the air 5, moved since this
; actor last ran 21, else 0.
Float statusX
Float statusY
Float statusZ
Bool statusSeen = False

Int Function S_PlayerStatus()
  Actor p = Game.GetPlayer()
  Float ox = p.GetPositionX()
  Float oy = p.GetPositionY()
  Float oz = p.GetPositionZ()
  Bool moved = statusSeen && (ox - statusX) * (ox - statusX) + (oy - statusY) * (oy - statusY) + (oz - statusZ) * (oz - statusZ) > 1.0
  statusX = ox
  statusY = oy
  statusZ = oz
  statusSeen = True
  If p.GetAnimationVariableBool("bInJumpState")
    Return 5
  ElseIf moved
    Return 21
  EndIf
  Return 0
EndFunction

; The player inside a rectangle of Redguard's ground plane (x east, z north; 256ths, as its positions are).
Int Function S_InRectangle(Int x1, Int z1, Int x2, Int z2)
  Actor p = Game.GetPlayer()
  Float rx = (p.GetPositionX() - OffX + 32768.0) * 256.0
  Float rz = (p.GetPositionY() - OffY + 32768.0) * 256.0
  If x1 > x2
    Int t = x1
    x1 = x2
    x2 = t
  EndIf
  If z1 > z2
    Int t2 = z1
    z1 = z2
    z2 = t2
  EndIf
  Return B(rx >= x1 && rx <= x2 && rz >= z1 && rz <= z2)
EndFunction

Int Function S_IsHoldingWeapon()
  Actor a = Who as Actor
  If !a
    a = Game.GetPlayer()
  EndIf
  Return B(a.IsWeaponDrawn())
EndFunction

Int Function S_IsInDeepWater()
  Actor a = Who as Actor
  If a
    Return B(a.IsSwimming())
  EndIf
  Return 0
EndFunction

Int Function S_SheathSword()
  Actor a = Who as Actor
  If a
    a.SheatheWeapon()
  EndIf
  Return 0
EndFunction

Int Function S_DrawSword()
  Actor a = Who as Actor
  If a
    a.DrawWeapon()
  EndIf
  Return 0
EndFunction

Int Function S_LightTorch()
  Actor a = Who as Actor
  Form torch = ItemForm(45)
  If a && torch
    If a.GetItemCount(torch) == 0 && a != Game.GetPlayer()
      a.AddItem(torch, 1, True)
    EndIf
    a.EquipItem(torch, False, True)
    RG.TorchLit(a)
  EndIf
  Return 0
EndFunction

Int Function S_UnlightTorch()
  Actor a = Who as Actor
  Form torch = ItemForm(45)
  If a && torch
    a.UnequipItem(torch, False, True)
    If a == Game.GetPlayer()
      RG.TorchOut()
    EndIf
  EndIf
  Return 0
EndFunction

; InKey(code) (engine/SOUP.html "InKey"): 1 while the key of the low byte's character is down, with each modifier the
; next three bytes name held (s Shift, c Control, a Alt); a character with no key 0.
Int Function S_InKey(Int code)
  Int dx = KeyOf(Math.LogicalAnd(code, 255))
  If dx < 0 || !Input.IsKeyPressed(dx)
    Return 0
  EndIf
  Int m = 1
  While m < 4
    Int c = Math.LogicalAnd(Math.RightShift(code, 8 * m), 255)
    If c == 115 || c == 83
      If !Input.IsKeyPressed(42) && !Input.IsKeyPressed(54)
        Return 0
      EndIf
    ElseIf c == 99 || c == 67
      If !Input.IsKeyPressed(29) && !Input.IsKeyPressed(157)
        Return 0
      EndIf
    ElseIf c == 97 || c == 65
      If !Input.IsKeyPressed(56) && !Input.IsKeyPressed(184)
        Return 0
      EndIf
    EndIf
    m += 1
  EndWhile
  Return 1
EndFunction

; A character's DirectInput key (letters either case, digits, space), or -1.
Int Function KeyOf(Int c)
  If c >= 65 && c <= 90
    c += 32
  EndIf
  If c >= 97 && c <= 122
    Int[] letters = new Int[26]
    letters[0] = 30
    letters[1] = 48
    letters[2] = 46
    letters[3] = 32
    letters[4] = 18
    letters[5] = 33
    letters[6] = 34
    letters[7] = 35
    letters[8] = 23
    letters[9] = 36
    letters[10] = 37
    letters[11] = 38
    letters[12] = 50
    letters[13] = 49
    letters[14] = 24
    letters[15] = 25
    letters[16] = 16
    letters[17] = 19
    letters[18] = 31
    letters[19] = 20
    letters[20] = 22
    letters[21] = 47
    letters[22] = 17
    letters[23] = 45
    letters[24] = 21
    letters[25] = 44
    Return letters[c - 97]
  ElseIf c >= 49 && c <= 57
    Return c - 47
  ElseIf c == 48
    Return 11
  ElseIf c == 32
    Return 57
  EndIf
  Return -1
EndFunction

; GetFramePassed (engine/SOUP.html): the whole nominal ticks of the current update, the engine's about 12.14 a second
; (normal_frame_rate 12 per 18 BIOS ticks): those since this actor's last run here, the fraction carried.
Int Function S_GetFramePassed()
  Return framesPassed
EndFunction

; QuickRnd(mask): one draw of the shared stream, masked (engine/SOUP.html "Rnd and QuickRnd").
Int Function S_QuickRnd(Int mask)
  Return Math.LogicalAnd(RG.Draw(), mask)
EndFunction

; Rnd(bound): one draw masked with the smallest of 1, 3, 7 .. 16383 that holds bound values (none past 16384), then the
; remainder by the bound: 0 to bound - 1. A bound of 0 or less still draws, and gives 0.
Int Function S_Rnd(Int bound)
  Int draw = RG.Draw()
  If bound <= 0
    Return 0
  EndIf
  If bound <= 16384
    Int mask = 1
    While mask + 1 < bound
      mask = mask * 2 + 1
    EndWhile
    draw = Math.LogicalAnd(draw, mask)
  EndIf
  Return draw % bound
EndFunction

; SetGlobalFlag turns a flag over and marks it changed; TestGlobalFlag asks whether it changed; ResetGlobalFlag takes
; the change as seen and leaves the value (docs/commentary/tes4_export_redguard.md#global-flags). RG.Changes holds, by
; the flag's number mod 128, twice the count of its changes, plus 1 once any script has seen the last.
Int[] flagChanges
Int changeSeen = 0

Int[] Function FlagChanges()
  If !flagChanges
    flagChanges = RG.FlagChanges()
  EndIf
  Return flagChanges
EndFunction

; Changed, and seen by no script yet: what a script that never takes a change as seen itself goes by.
Int Function S_TestGlobalFlag(Int i)
  Int n = FlagChanges()[i % 128]
  Return (n > 0 && n % 2 == 0) as Int
EndFunction

; Changed since this script last took the change as seen: several scripts watch one flag, each for itself.
Int Function S_TestOwnFlag(Int i)
  Return (FlagChanges()[i % 128] / 2 != changeSeen) as Int
EndFunction

Int Function S_SetGlobalFlag(Int i)
  SetFlag(i, 1 - Flag(i))
  FlagChanges()[i % 128] = (flagChanges[i % 128] / 2 + 1) * 2
  Return 0
EndFunction

Int Function S_ResetGlobalFlag(Int i)
  changeSeen = FlagChanges()[i % 128] / 2
  flagChanges[i % 128] = changeSeen * 2 + 1
  Return 0
EndFunction

; ---- items ----

; Redguard's item n, from RG's list taken once: a call into RG waits its turn behind every other script's, and the
; catacombs' ITEMLIST counts 41 and then goes through all 87 to take Cyrus's things: ~20 s after a load, and the
; prisoner's key given meanwhile was taken with them (rg-46, 2026-12-18).
FormList itemList = None

FormList Function ItemList()
  If !itemList
    itemList = RG.Items
  EndIf
  Return itemList
EndFunction

Form Function ItemForm(Int n)
  If n < 0 || n >= ItemList().GetSize()
    Return None
  EndIf
  Return itemList.GetAt(n)
EndFunction

Int Function S_AddItem(Int n, Int count)
  Form f = ItemForm(n)
  If !f || count == 0
    Return 0
  EndIf
  If count > 0
    RG.Give(f, count)
  Else
    Game.GetPlayer().RemoveItem(f, -count)
  EndIf
  Return 0
EndFunction

Int Function S_HaveItem(Int n)
  Form f = ItemForm(n)
  If !f
    Return 0
  EndIf
  Return Game.GetPlayer().GetItemCount(f)
EndFunction

Int Function S_DropItem(Int n, Int count)
  Form f = ItemForm(n)
  If f && count > 0
    Game.GetPlayer().RemoveItem(f, count)
  EndIf
  Return 0
EndFunction

Int Function S_SubItem(Int n, Int count)
  Return S_DropItem(n, count)
EndFunction

Int Function S_RemoveItem(Int n)
  Form f = ItemForm(n)
  If f
    Game.GetPlayer().RemoveItem(f, Game.GetPlayer().GetItemCount(f))
  EndIf
  Return 0
EndFunction

Int Function S_PopItem(Int n, Int count)
  Return S_DropItem(n, count)
EndFunction

Int Function S_ItemUsed(Int n, Int count)
  Return 0
EndFunction

Int Function S_SelectItem(Int n)
  RG.SelectedItem = n
  Return 0
EndFunction

; The item the player uses on this object: chosen on activating (UseMenus when several fit), else the best fitting
; one carried, else the selected item (the sabre).
Int Function S_ActiveItem()
  If chosenItem >= 0
    Return chosenItem
  EndIf
  Return BestItem()
EndFunction

Int Function BestItem()
  Actor p = Game.GetPlayer()
  If UseItems
    Int i = 0
    While i < UseItems.Length
      Int n = UseItems[i]
      If n == 45
        If p.GetEquippedItemType(0) == 11
          Return 45
        EndIf
      ElseIf S_HaveItem(n) > 0
        Return n
      EndIf
      i += 1
    EndWhile
  EndIf
  Return RG.SelectedItem
EndFunction

Int Function ChooseItem()
  If !UseItems || UseItems.Length == 0
    Return -1
  EndIf
  Int owned = 0
  Int last = -1
  Int i = 0
  While i < UseItems.Length
    If Offered(UseItems[i])
      owned += 1
      last = UseItems[i]
    EndIf
    i += 1
  EndWhile
  If owned == 0
    If UseItems.Find(45) >= 0 && Game.GetPlayer().GetEquippedItemType(0) == 11
      Return 45
    EndIf
    Return RG.SelectedItem
  ElseIf owned == 1 || !UseMenus
    Return last
  EndIf
  Return AskItem(owned)
EndFunction

; Whether "Use which item?" has a button for an item now: one carried; never the torch (item 45), used by holding it.
Bool Function Offered(Int n)
  Return n != 45 && S_HaveItem(n) > 0
EndFunction

; The pages of "Use which item?", nine items each, past those with nothing carried. Message.Show answers with the place
; among the buttons shown, the last of them More... or Nothing (the sabre, 1).
Int Function AskItem(Int owned)
  Int page = 0
  While page < UseMenus.Length && owned > 0
    Int shown = 0
    Int i = page * 9
    Int[] items = new Int[9]
    While i < page * 9 + 9 && i < UseItems.Length
      If Offered(UseItems[i])
        items[shown] = UseItems[i]
        shown += 1
      EndIf
      i += 1
    EndWhile
    If shown > 0
      Int pick = UseMenus[page].Show()
      If pick >= 0 && pick < shown
        RG.SelectedItem = items[pick]
        Return items[pick]
      EndIf
      owned -= shown
    EndIf
    page += 1
  EndWhile
  Return 1
EndFunction

Int Function S_ShowItem(Int n, Int a, Int b, Int c)
  Return 0
EndFunction

; ShowItem: the first line of the item's description, shown, and all of it said by Cyrus (LegacyRuntime).
; See: docs/commentary/tes_runtime_player_voice.md#remarks
; The opening's text is Tobias's letter, read aloud: a new character is made first.
; See: docs/commentary/tes4_export_redguard.md#new-character
Int Function S_ShowText(String text, Int item)
  If OfOpening()
    TMRgStart begun = Quest.GetQuest("RGStart") as TMRgStart
    While begun && begun.Making
      Utility.Wait(0.25)
    EndWhile
  EndIf
  Debug.Notification(text)
  RG.SendModEvent("RGExamine", "", item)
  Return 0
EndFunction

Int Function S_ShowItemNoRtx(Int n, Int a, Int b)
  Return 0
EndFunction

; DropAllItems (engine/SOUP.html): DropItem of every item Cyrus owns, by item number, then no item selected. Its one
; caller is ITEMLIST (the catacombs' prison: Cyrus wakes up stripped, counts first, and gets everything back when he
; finds his things, CatacombsFoundStuff). Only Redguard's items (RGItems) go; the player's own Skyrim things stay.
Int Function S_DropAllItems()
  Actor p = Game.GetPlayer()
  Int n = ItemList().GetSize()
  Int i = 0
  While i < n
    Form f = ItemForm(i)
    If f
      Int c = p.GetItemCount(f)
      If c > 0
        p.RemoveItem(f, c, True)
      EndIf
    EndIf
    i += 1
  EndWhile
  RG.SelectedItem = 0
  Return 0
EndFunction

; OpenShell(name): the scene's program of that name run on its own, as an item's use script is (a shell placed at the
; player: RGShells, by the translator's number).
Int Function S_OpenShell(Int i)
  If RG.Shells && i >= 0 && i < RG.Shells.GetSize()
    Form f = RG.Shells.GetAt(i)
    RG.Shooter = Who
    ReleaseSpell()
    If f as Activator
      Game.GetPlayer().PlaceAtMe(f)
    EndIf
  EndIf
  Return 0
EndFunction

Int Function S_PushAllItems(Int n)
  Return 0
EndFunction

Int Function S_GetPotion(Int i)
  Return RG.GetPotion(i)
EndFunction

Int Function S_SetPotion(Int i, Int v)
  RG.SetPotion(i, v)
  Return 0
EndFunction

; ---- sound and speech ----

; ---- sound (Redguard Preservation, engine/sound.html; the channels on RG) ----
; Sound(effect, volume offset, rate offset): placed at Who, its volume Redguard's line over distance (each offset's
; own output model: RgScripts.BuildSounds), started even where that is 0. FlatSound: centred, at the effect's volume
; plus the offset. Both at the effect's rate plus the rate offset, owned by this object, from channel 6.

; Starts a sound without waiting for it, as Redguard did: TMRgState plays it (OnSound) when its turn comes. Waiting there,
; a lever's flag was set as late as its sound was played, behind every other sound of the place.
; Redguard drops a sound that finds none of these ten channels free; here it is dropped when ten already wait their turn.
; See: docs/commentary/tes4_export_redguard.md#sound-effects
Function StartSound(String kind, Int n, Int vol, Int rate, ObjectReference at)
  If RG.SoundsSent - RG.SoundsDone >= 10
    Return
  EndIf
  RG.SoundsSent += 1
  at.SendModEvent(kind, rate + " " + GetFormID(), n * 1024 + vol + 512)
EndFunction

Int Function S_Sound(Int n, Int vol, Int rate)
  ; No placed sound is heard past Redguard's radius.
  If n >= 0 && 127 + vol > 0 && Who.GetDistance(Game.GetPlayer()) < 2304.0
    StartSound("RGSound", n, vol, rate, Who)
  EndIf
  Return 0
EndFunction

Int Function S_FlatSound(Int n, Int vol, Int rate)
  If n >= 0 && !(n == 35 && DoorSound)
    StartSound("RGFlatSound", n, vol, rate, Game.GetPlayer())
  EndIf
  Return 0
EndFunction

; AmbientSound(effect, volume offset, rate offset): a multitask per call site (called again while it runs, it doesn't
; run again). Each run: past the distance where its volume is 0, or with this object no longer updated (its cell
; unloaded), its sound stops and the task ends; otherwise its sound starts if it isn't playing (a one-shot effect
; again when it ends). The volume and pan follow the listener (Skyrim places it at Who with the offset's curve).
; Ending the task (KillMyTasks) leaves its sound playing.
Int[] ambSite
Int[] ambEntry
Int[] ambEffect
Int[] ambChan
ObjectReference[] ambWho

Function AmbientSlots()
  If ambSite
    Return
  EndIf
  ambSite = new Int[6]
  ambEntry = new Int[6]
  ambEffect = new Int[6]
  ambChan = new Int[6]
  ambWho = new ObjectReference[6]
  Int k = 0
  While k < 6
    ambSite[k] = -1
    ambChan[k] = -1
    k += 1
  EndWhile
EndFunction

; In range of the listener, in a cell that is loaded (the emitter is often an XMarker, which has no 3D of its own).
Bool Function Heard(ObjectReference r, Int entry)
  If !r
    Return False
  EndIf
  Cell c = r.GetParentCell()
  Return c && c.IsAttached() && Game.GetPlayer().GetDistance(r) < RG.SoundReachOf(entry)
EndFunction

Float Function S_AmbientSound(Int n, Int vol, Int rate, Int site)
  AmbientSlots()
  If ambSite.Find(site) >= 0 || n < 0 || 127 + vol <= 0
    Return 0.0
  EndIf
  Int e = RG.EntryFor(0, n, vol, rate)
  If e < 0 || !Heard(Who, e)
    Return 0.0
  EndIf
  Int k = ambSite.Find(-1)
  If k < 0
    Return 0.0
  EndIf
  ambSite[k] = site
  ambEntry[k] = e
  ambEffect[k] = n
  ambWho[k] = Who
  ambChan[k] = RG.PlayEntry(e, n, Self, Who, 6, RG.GainFor(0, n, vol, rate))
  Return 0.0
EndFunction

; Each run of the ambient tasks (every update while the cell is loaded).
Function AmbientRun()
  If !ambSite
    Return
  EndIf
  Int k = 0
  While k < 6
    If ambSite[k] >= 0
      If !loaded || !Heard(ambWho[k], ambEntry[k])
        RG.StopChannel(ambChan[k])
        ambSite[k] = -1
        ambChan[k] = -1
      ElseIf !RG.ChannelPlaying(ambChan[k])
        ambChan[k] = RG.PlayEntry(ambEntry[k], ambEffect[k], Self, ambWho[k], 6, 1.0)
      EndIf
    EndIf
    k += 1
  EndWhile
EndFunction

Bool Function AmbientRunning()
  If !ambSite
    Return False
  EndIf
  Int k = 0
  While k < 6
    If ambSite[k] >= 0
      Return True
    EndIf
    k += 1
  EndWhile
  Return False
EndFunction

; Ends the ambient tasks without stopping their sounds (KillMyTasks; TaskStop).
Function AmbientEnd()
  If ambSite
    Int k = 0
    While k < 6
      ambSite[k] = -1
      ambChan[k] = -1
      k += 1
    EndWhile
  EndIf
EndFunction

Int Function S_EndMySounds()
  RG.EndSounds(-1, Self)
  Return 0
EndFunction

Int Function S_EndMySound(Int n)
  If n >= 0
    RG.EndSounds(n, Self)
  EndIf
  Return 0
EndFunction

Int Function S_EndSound(Int n)
  If n >= 0
    RG.EndSounds(n, None)
  EndIf
  Return 0
EndFunction

Int Function S_StopAllSounds()
  RG.StopAllSounds()
  Return 0
EndFunction

; A line (RTX): said by Who when it is an actor with a voiced topic; Cyrus's, and one said out of his earshot while a
; cutscene holds him, by its speak-as scene (Scenes); else its
; recording played there with the text shown. Returns its length.
Float Function Line(Int i, String text, Float seconds, Bool cyrus)
  Form f = None
  If i >= 0 && i < RG.Lines.GetSize()
    f = RG.Lines.GetAt(i)
  EndIf
  Topic t = f as Topic
  Actor a = Who as Actor
  Int k = -1
  If cyrus && RG.CyrusIsSilent()
    f = None
    t = None
  ElseIf SceneLines
    k = SceneLines.Find(i)
  EndIf
  If t && a && !cyrus && k < 0
    Float said = TES4Polyfill.SayLine(a, t, seconds)
    If said > 0.0
      seconds = said
    EndIf
  ElseIf k >= 0
    TES4Polyfill.SpeakAsLineNoWait(seconds, t, Scenes[k])
  Else
    ; Speech takes a channel from 0 with no owner (StopAllSounds stops it, EndMySounds doesn't).
    Sound s = f as Sound
    If s
      If cyrus
        RG.PlaySound(s, seconds, -1, None, Game.GetPlayer(), 0, 1.0)
      Else
        RG.PlaySound(s, seconds, -1, None, Who, 0, 1.0)
      EndIf
    EndIf
    If text != ""
      Debug.Notification(text)
    EndIf
  EndIf
  Float until = Now() + seconds
  If until > RG.DialogDue
    RG.DialogDue = until
  EndIf
  Return seconds
EndFunction

; AmbientRTX(label): the line's recording as a sound, centred (at the player), owned by this object from channel 0,
; its text not shown; a multitask lasting the recording (not restarted).
Float Function AmbientLine(Int i, Float seconds)
  If i >= 0 && i < RG.Lines.GetSize()
    RG.PlaySound(RG.Lines.GetAt(i) as Sound, seconds, -1, Self, Game.GetPlayer(), 0, 1.0)
  EndIf
  Return seconds
EndFunction

; ---- the screen, the camera and animation ----

; Redguard's camera moves (show*, look*) are not converted: every shot does nothing, and a pan (show*Pan*) holds its
; script for the pan's time, cut as Unshown says (none for a pan of Cyrus while he holds a weapon, as Redguard's showCyrus forms return at
; once then).
Float Function S_Camera()
  Return 0.0
EndFunction

; A pan takes t ticks (12.14 a second: START's SCENEST waits 50 after a pan of 48, the item scripts 4 after one of 6).
Float Function PanTime(Bool abCyrus, Int t)
  If t <= 0 || (abCyrus && Game.GetPlayer().IsWeaponDrawn())
    Return 0.0
  EndIf
  Return Unshown(t / 12.14)
EndFunction

Float Function S_showObjPan(Int ox, Int oy, Int oz, Int t)
  Return PanTime(False, t)
EndFunction

Float Function S_showObjPanLoc(Int ox, Int oy, Int oz, Int t)
  Return PanTime(False, t)
EndFunction

Float Function S_showCyrusPan(Int ox, Int oy, Int oz, Int t)
  Return PanTime(True, t)
EndFunction

Float Function S_showCyrusPanLoc(Int ox, Int oy, Int oz, Int t)
  Return PanTime(True, t)
EndFunction

Float Function S_showPlayerPan(Int t)
  Return PanTime(False, t)
EndFunction

Int Function S_lockoutPlayer(Int on)
  ; A talking thing's dialogue holds the player itself.
  If Talks && !((Self as ObjectReference) as Actor)
    Return 0
  EndIf
  myLocks = (on != 0) as Int
  RG.Lockout(on != 0, Self)
  Return 0
EndFunction

; Redguard's animations are not played. WaitAnimFrame(anim, frame) keeps the time its script waited for that frame
; (12.14 frames a second: SOUP).
Float Function S_WaitAnimFrame(Int anim, Int frame)
  _waits = True
  Return frame / 12.14
EndFunction

Float Function S_WaitPlayerAnimFrame(Int anim, Int frame)
  Return S_WaitAnimFrame(anim, frame)
EndFunction

; COMMON's potion status icons: a line when one comes or goes.
Int Function S_ShowBitmap(Int a, Int b)
  RG.Status(a, True)
  Return 0
EndFunction

Int Function S_UnShowBitmap(Int a)
  RG.Status(a, False)
  Return 0
EndFunction

; ViewGXA(image, frame, count): a task showing one GXA image over the world for count - 1 ticks of the engine's
; 12.14 a second (engine/SOUP.html); the observatory telescope's star fields (count 36: 2.9 s). Picture number a is
; the translator's, from the image's file name.
Float Function S_ViewGXA(Int a, Int b, Int c)
  Float seconds = 0.0
  If c > 1
    seconds = (c - 1) / 12.14
  EndIf
  RG.ShowPictureFor(a, seconds)
  Return seconds
EndFunction

; A movie (MENU.INI movie_name[n]) played as Skyrim plays Bink: Redguard queued it for the next map change, which
; follows the call at once in every script that does.
Int Function S_QueueMovie(Int n)
  RG.PlayMovie(n)
  Return 0
EndFunction

Int Function S_PrintSingleParm(Int v)
  Debug.Trace("[TamrielMerge] Redguard " + Self + ": " + v)
  Return 0
EndFunction

; ---- lights ----

Int Function S_Light(Int radius, Int intensity)
  If MyLight
    MyLight.Enable()
  EndIf
  Return 0
EndFunction

Int Function S_LightOff()
  If MyLight
    MyLight.Disable()
  EndIf
  Return 0
EndFunction

; LightIntensity(v): Skyrim can't change a placed light's brightness: the light is on above 0 (OB_CON01 ramps its light
; up in 9s to 100 and down again before LightOff), off at 0 and below.
Int Function S_LightIntensity(Int v)
  If !MyLight
    Return 0
  EndIf
  If v > 0
    MyLight.Enable()
  Else
    MyLight.Disable()
  EndIf
  Return 0
EndFunction

; LightOffset(x, y, z): the light moved to an offset from this object (256ths; Redguard's x east, y down, z north).
Int Function S_LightOffset(Int ox, Int oy, Int oz)
  If !MyLight
    Return 0
  EndIf
  MyLight.SetPosition(Who.GetPositionX() + ox / 256.0, Who.GetPositionY() + oz / 256.0, Who.GetPositionZ() - oy / 256.0)
  Return 0
EndFunction

; ---- menus (Skyrim's dialogue holds them) ----

Int Function S_menuSelection()
  Return menuSel
EndFunction

; PlayerLineUp in a talker's own code: the talker opens the conversation (a force greet), Skyrim's dialogue says it,
; and the code after it follows the player's picks (S_TalkMenu). See tes4_export_redguard.md "speaker-starts".
Bool talked = False
; Until when, and which thread, waits for the conversation it opened to begin: its code sets "has talked" at once, and
; N'Gasta's greeting, picked a moment later, was then no longer his first (2026-12-23).
Float opening = 0.0
Int opener = 0

; Its first 10 seconds, and on while the greeting is still to come (busy, he takes longer), two minutes at most.
Bool Function StillOpening()
  Float late = Now() - opening
  Return late < 0.0 || late < 110.0 && RG.Greeting((Self as ObjectReference) as Actor)
EndFunction

Function S_Converse()
  Actor me = Who as Actor
  ; A talking thing's is open already: the player used it (OnActivate).
  If !me
    Return
  EndIf
  ForgetPicks()
  If !me.IsInDialogueWithPlayer()
    RG.Greet(me)
    opening = Now() + 10.0
    opener = thread
    _yield = 0.25
  EndIf
EndFunction

; menuProc in that conversation: waits for the player's pick in menu k of the dialogue, then takes it (once). With
; none left there after the player has left the dialogue, the menu's leaving item: Redguard's talk ends only by one.
Function S_TalkMenu(Int k)
  menuSel = -1
  ; A menu this save's script does not know (an older build had not converted it): the dialogue alone holds it.
  If Picks && k >= Picks.Length
    Retry(5.0)
    Return
  ElseIf !Picks || !Picks[k]
    Return
  EndIf
  Int pick = Picks[k].GetValueInt()
  If pick < 0 && talked && Leaves && k < Leaves.Length
    pick = Leaves[k]
  EndIf
  If pick < 0
    restart = talked && !(Who as Actor)
    If !restart
      Retry(0.25)
    EndIf
    Return
  EndIf
  Picks[k].SetValueInt(-1)
  menuSel = pick
EndFunction

Function ForgetPicks()
  talked = False
  Int k = 0
  While Picks && k < Picks.Length
    If Picks[k]
      Picks[k].SetValueInt(-1)
    EndIf
    k += 1
  EndWhile
EndFunction

; ---- the story ----

Int Function S_LoadWorld(Int slot)
  If Places && slot >= 0 && slot < Places.Length && Places[slot]
    RG.MapChanged()   ; the map left behind holds the player no more
    Release(True)
    Game.GetPlayer().StopTranslation()   ; a translation holds him where it took him: MoveTo did nothing
    Game.GetPlayer().MoveTo(Places[slot])
    ; Redguard loads a scene afresh: the boat that took him away is at its start when he comes again, and its program
    ; begins anew, which moors it where it last landed. See: docs/commentary/tes4_export_redguard.md#slaves
    If Who == Self && Locations && !(Who as Actor)
      S_MoveToLocation(0, 0)
      afresh = True
      away = Places[slot].GetWorldSpace() != GetWorldSpace()
    EndIf
  EndIf
  Return 0
EndFunction

; LoadWorld at a load door the script minds: opened when the script says so.
Int Function S_OpenDoor()
  If DoorSound
    DoorSound.Play(Game.GetPlayer())
  EndIf
  RG.MapChanged()
  Release(True)
  Game.GetPlayer().StopTranslation()
  Exit.Activate(Game.GetPlayer(), True)
  Return 0
EndFunction

Int Function S_AddLog(Int questNumber, Int stage)
  RG.AddLog(questNumber, stage)
  Return 0
EndFunction

Int Function S_WonGame()
  RG.ShowEnding()
  Return 0
EndFunction

; Functions with nothing to do in Skyrim (AI tuning, sprite flats, synchronisation that Papyrus timing already
; gives): the translator calls this with their name so they stay visible in the source.
Int Function S_None()
  Return 0
EndFunction
