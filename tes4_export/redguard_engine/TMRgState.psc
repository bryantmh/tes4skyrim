ScriptName TMRgState extends Quest
{What Redguard's converted scripts (TMRgSoup) share, on the always-running quest RGScripts: the lists that name
Redguard's flags (globals, by SOUP386.DEF index), items (by ITEM.INI index), sound effects (MAIN.SFX, by index) and
script lines (spoken by RGLine index), Cyrus's log, the spells that stand in for Redguard's fireballs and dragon
breath, the potion mixing state (GetPotion/SetPotion), the player's selected item and how many scripts hold the
player's controls; and what stands in for Redguard's engine where Skyrim has none of its own: group
synchronisation, the movies (Bink), the screen pictures (a page showing the
image) and hanging from objects (TMRgMove).}

FormList Property Flags Auto
FormList Property Items Auto
Form[] Property KeptItems Auto
{The items the player can't drop or sell while he has them (Give).}
FormList Property Sounds Auto
FormList Property Lines Auto
Quest[] Property LogQuests Auto
{The quests Cyrus's log is told in, by the translator's number (redguard_quests.json's order).}
Spell Property Fireball Auto
Spell Property Breath Auto
Spell Property Zap Auto
GlobalVariable[] Property MenuShow Auto
{Which buttons of a script's menu show (RGMenuShow0-9), as Redguard's menuAddItem added them.}
FormList Property Pictures Auto
{The screen pictures (ViewGXA's images) as notes that show the image, by the scripts' picture number.}
FormList Property Shells Auto
{The programs OpenShell runs on their own (activators carrying them), by the translator's number.}
Race Property GremlinRace Auto
{The player's body while he is the gremlin (PushPlayer('gremlin') in MGUILD's SCENE4, PopPlayer in JAILINT's JOTO):
Redguard's GREMLIN actor has no model of its own that Skyrim can animate, so Skyrim's nearest small creature race
(Dragonborn's Riekling) stands in.}
TMRgMove Property Mover Auto
{Ropes and hanging (the quest RGMovement).}

Float[] Property EffectSeconds Auto
{RGSounds starts with every effect by index as FlatSound(n, 0, 0) plays it (None where unused): how long each plays,
all its loops (0: until stopped).}
Int[] Property SoundKeys Auto
{The entries after those, the other ways scripts play an effect: (kind x 128 + effect) x 1024 + volume offset + 512,
kind 0 placed (Sound, AmbientSound: the offset's own output model), 1 centred (FlatSound: the effect's volume plus
the offset).}
Int[] Property SoundRates Auto
{Each of those entries' rate offset (its recording plays at the effect's rate plus it).}
Float[] Property SoundSeconds Auto
{How long each of those plays, all its loops (0: until stopped).}
Float[] Property SoundReach Auto
{How far off each of those is heard when placed: Redguard's volume is 0 from there on (0 for a centred one).}
Int[] Property EffectLoops Auto
{1 where the effect at that index loops (stopped once its loops have played), 0 where it plays once.}
Int[] Property SoundLoops Auto
{The same for the entries after them.}

Quest Property Greeters Auto
{The importer's force-greet quest (TES4ForceGreets): its first alias's package opens a talker's conversation.}

; A talker opens a conversation with Cyrus, as Skyrim's NPCs do: a ForceGreet package (Greeters' first alias).
Function Greet(Actor a)
  TES4Polyfill.ForceGreet(Greeters, 0, 1, a)
EndFunction

; Gives the player an item. One of KeptItems goes in as the quest's alias 0, a quest object.
Function Give(Form f, Int count, Bool silent = False)
  Actor p = Game.GetPlayer()
  If KeptItems.Find(f) < 0
    p.AddItem(f, count, silent)
    Return
  EndIf
  ObjectReference one = p.PlaceAtMe(f)
  (GetAlias(0) as ReferenceAlias).ForceRefTo(one)
  p.AddItem(one, 1, silent)
EndFunction

Int[] potions
Int Property SelectedItem = 1 Auto Hidden
Int lockouts = 0
Float Property DialogDue = 0.0 Auto Hidden
Float Property ActivateHold = 0.0 Auto Hidden
{Redguard's activation hold-off: no object activates before this real time (22 ticks after one fires; Deactivate
clears it).}
Int Property RndState = 1 Auto Hidden
{The engine's shared random stream (Redguard Preservation, engine/SOUP.html "Rnd and QuickRnd"): an unsigned 32-bit
state, 1 at the start, stepped state * 1103515245 + 12345 for each draw.}

; One draw of the shared stream: (state >> 16) & 32767 after the step (Papyrus's Int wraps as the engine's does).
Int Function Draw()
  RndState = RndState * 1103515245 + 12345
  Return Math.LogicalAnd(Math.RightShift(RndState, 16), 32767)
EndFunction

Event OnInit()
  potions = new Int[32]
  Channels()
  RegisterForSingleUpdate(1.0)
EndEvent

; ---- sound: Redguard's 16 sample channels (Redguard Preservation, engine/sound.html) ----
; A start takes the first idle channel at or above its start index (0 speech, 6 the scripts' sounds); with none idle
; the sound is dropped, never stealing one. Each remembers its owner (the object whose script started it) and effect,
; for EndSound (an effect, whoever's), EndMySound (an effect of the owner's), EndMySounds (all the owner's) and
; StopAllSounds (all 16). A channel is idle again when its sound has played out (all its loops; a sound looping until
; stopped holds it until then).

Int[] chanId
Int[] chanEffect
ObjectReference[] chanOwner
Float[] chanEnd
Bool[] chanLoop

Function Channels()
  If chanId
    Return
  EndIf
  chanId = new Int[16]
  chanEffect = new Int[16]
  chanOwner = new ObjectReference[16]
  chanEnd = new Float[16]
  chanLoop = new Bool[16]
  Int c = 0
  While c < 16
    chanId[c] = -1
    chanEffect[c] = -1
    c += 1
  EndWhile
EndFunction

Int Function Effects()
  If EffectSeconds
    Return EffectSeconds.Length
  EndIf
  Return 0
EndFunction

; The RGSounds entry for an effect played one way (kind 0 placed, 1 centred) at a volume and rate offset, -1 for none.
Int Function SoundEntry(Int kind, Int effect, Int off, Int rate)
  If effect < 0 || effect >= Effects()
    Return -1
  EndIf
  If kind == 1 && off == 0 && rate == 0
    If Sounds.GetAt(effect) as Sound
      Return effect
    EndIf
    Return -1
  EndIf
  If !SoundKeys
    Return -1
  EndIf
  If off < -512
    off = -512
  ElseIf off > 511
    off = 511
  EndIf
  Int wanted = (kind * 128 + effect) * 1024 + off + 512
  Int i = SoundKeys.Find(wanted)
  While i >= 0 && SoundRates[i] != rate
    i = SoundKeys.Find(wanted, i + 1)
  EndWhile
  If i < 0
    Return -1
  EndIf
  Return Effects() + i
EndFunction

Float Function SoundReachOf(Int entry)
  Int i = entry - Effects()
  If SoundReach && i >= 0 && i < SoundReach.Length
    Return SoundReach[i]
  EndIf
  Return 0.0
EndFunction

Float Function SoundSecondsOf(Int entry)
  Int i = entry - Effects()
  If i < 0
    If entry >= 0 && entry < Effects()
      Return EffectSeconds[entry]
    EndIf
  ElseIf SoundSeconds && i < SoundSeconds.Length
    Return SoundSeconds[i]
  EndIf
  Return 0.0
EndFunction

Bool Function SoundLoopsOf(Int entry)
  Int i = entry - Effects()
  If i < 0
    Return EffectLoops && entry >= 0 && entry < EffectLoops.Length && EffectLoops[entry] != 0
  EndIf
  Return SoundLoops && i < SoundLoops.Length && SoundLoops[i] != 0
EndFunction

Bool Function ChannelPlaying(Int c)
  Channels()
  If c < 0 || c >= 16 || chanId[c] < 0
    Return False
  EndIf
  If chanEnd[c] > 0.0 && Now() >= chanEnd[c]
    ; Played out: a sound looping a number of times is stopped after the last; one played once has ended by itself
    ; (stopping it again was an error each time, 2026-11-04).
    If chanLoop[c]
      Sound.StopInstance(chanId[c])
    EndIf
    chanId[c] = -1
    chanOwner[c] = None
    chanEffect[c] = -1
    Return False
  EndIf
  Return True
EndFunction

; Starts a sound on the first idle channel from first: the entry's sound at the given reference (placed, or the
; player for a centred one), its volume scaled by gain (1: as built). Returns the channel, -1 when dropped.
Int Function PlaySound(Sound s, Float seconds, Int effect, ObjectReference owner, ObjectReference at, Int first, Float gain, Bool loops = False)
  Channels()
  ; Nowhere to play it: a placed sound needs its object's 3D (one far off in an unloaded cell is out of hearing too).
  If !s || !at || !at.Is3DLoaded()
    Return -1
  EndIf
  Int c = first
  While c < 16 && ChannelPlaying(c)
    c += 1
  EndWhile
  If c >= 16
    Return -1
  EndIf
  Int id = s.Play(at)
  If id <= 0
    Return -1
  EndIf
  If gain < 1.0
    If gain < 0.0
      gain = 0.0
    EndIf
    Sound.SetInstanceVolume(id, gain)
  EndIf
  chanId[c] = id
  chanLoop[c] = loops
  chanEffect[c] = effect
  chanOwner[c] = owner
  If seconds > 0.0
    chanEnd[c] = Now() + seconds
  Else
    chanEnd[c] = 0.0
  EndIf
  Return c
EndFunction

Int Function PlayEntry(Int entry, Int effect, ObjectReference owner, ObjectReference at, Int first, Float gain)
  If entry < 0 || entry >= Sounds.GetSize()
    Return -1
  EndIf
  Return PlaySound(Sounds.GetAt(entry) as Sound, SoundSecondsOf(entry), effect, owner, at, first, gain, SoundLoopsOf(entry))
EndFunction

Function StopChannel(Int c)
  Channels()
  If c >= 0 && c < 16 && chanId[c] >= 0
    Sound.StopInstance(chanId[c])
    chanId[c] = -1
    chanOwner[c] = None
    chanEffect[c] = -1
  EndIf
EndFunction

; Stops every playing channel of the effect (any: -1) and owner (anyone's: None).
Function EndSounds(Int effect, ObjectReference owner)
  Channels()
  Int c = 0
  While c < 16
    If ChannelPlaying(c) && (effect < 0 || chanEffect[c] == effect) && (!owner || chanOwner[c] == owner)
      StopChannel(c)
    EndIf
    c += 1
  EndWhile
EndFunction

Function StopAllSounds()
  Channels()
  Int c = 0
  While c < 16
    StopChannel(c)
    c += 1
  EndWhile
EndFunction

Int Function GetPotion(Int i)
  If !potions
    potions = new Int[32]
  EndIf
  If i < 0 || i >= potions.Length
    Return 0
  EndIf
  Return potions[i]
EndFunction

Function SetPotion(Int i, Int v)
  If !potions
    potions = new Int[32]
  EndIf
  If i >= 0 && i < potions.Length
    potions[i] = v
  EndIf
EndFunction

; Redguard's lockoutPlayer(1/0) is a switch, not a count: N'Gasta locks Cyrus out showing himself and again for the
; talk, lets go once at its end, and Cyrus walks back to the boat (counted, he stayed locked: 2026-12-17, rg-13).
Function Lockout(Bool on, ObjectReference akBy = None)
  If on
    If lockouts == 0
      Game.DisablePlayerControls(True, True, False, False, True, True, True)
    EndIf
    lockouts = 1
  ElseIf lockouts > 0
    lockouts = 0
    If !hangingOn
      Game.EnablePlayerControls()
    EndIf
  EndIf
  Debug.Trace("[TamrielMerge] Redguard lockout " + on + " by " + akBy + ": " + lockouts + " held")
EndFunction

; A map change ends every cutscene's hold on the player, as Redguard's engine does: its opening (START's SCENEST) locks
; Cyrus out and never lets go, the island's load does (2026-11-05, user: "redguard i still cant move when npcs can").
; LoadWorld calls it.
Function MapChanged()
  If lockouts > 0
    Debug.Trace("[TamrielMerge] Redguard: a map change released " + lockouts + " lockouts")
  EndIf
  lockouts = 0
  If !hangingOn
    Game.EnablePlayerControls()
  EndIf
EndFunction

; Cyrus's log (Redguard's AddLog): the entry's stage set on its quest, started if it isn't running; the stage's own
; fragment shows and completes the objectives.
Function AddLog(Int questNumber, Int stage)
  Quest q = LogQuests[questNumber]
  If !q.IsRunning()
    q.Start()
  EndIf
  If !q.IsStageDone(stage)
    q.SetStage(stage)
  EndIf
EndFunction

; A flag's step, one at a time: GlobalVariable.Mod is a read and a write, so scripts stepping one flag in the same
; moment each added to the old value (PALACE's three guards killed together counted 2, 2026-12-17). The test and the
; claim of `flagBusy` hold this script's lock: no other object is called between them.
Bool flagBusy = False
Function StepFlag(GlobalVariable g, Int d)
  While flagBusy
    Utility.Wait(0.01)
  EndWhile
  flagBusy = True
  g.SetValue(g.GetValueInt() + d)
  flagBusy = False
EndFunction

; The engine's clock: real seconds that run on across a reload. Skyrim's real time starts again at each launch, and a
; deadline saved in the last session then held for its whole remainder (ActivateHold 2726 s after a relaunch refused
; every activation for 45 minutes: 2026-12-17, rg-26). Only this quest's one-second tick moves the clock on: a
; relaunch is real time going back between two ticks. (Every caller checking for it raced: a thread reading the time
; just before another stored it saw time go back, and the clock ran 45 times too fast, rg-27.) The offset is the
; global ClockBase, so every script reads the time itself (a global's value, no call into this quest): Now() called
; here by every script's every step queued them all behind this one script (23,294 stacks dumped, rg-34).
GlobalVariable Property ClockBase Auto
Float clockLast = 0.0
Float Function Now()
  Return Utility.GetCurrentRealTime() + ClockBase.GetValue()
EndFunction

Function ClockTick()
  Float r = Utility.GetCurrentRealTime()
  If r < clockLast
    ClockBase.SetValue(ClockBase.GetValue() + clockLast - r)
  EndIf
  clockLast = r
EndFunction

Bool Function LockedOut()
  Return lockouts > 0
EndFunction

Function ClearMenu()
  If !MenuShow
    Return
  EndIf
  Int i = 0
  While i < MenuShow.Length
    MenuShow[i].SetValue(0)
    i += 1
  EndWhile
EndFunction

Function ShowMenuItem(Int i)
  If MenuShow && i >= 0 && i < MenuShow.Length
    MenuShow[i].SetValue(1)
  EndIf
EndFunction

Form Function Item(Int i)
  If i < 0 || i >= Items.GetSize()
    Return None
  EndIf
  Return Items.GetAt(i)
EndFunction

; ---- the torch (Redguard's torch_timer, object field 9: a lit torch burns 60 s, then goes out) ----

Float torchUntil = -1.0

Function TorchLit(Actor a)
  If a != Game.GetPlayer()
    Return
  EndIf
  torchUntil = Now() + 60.0
EndFunction

Function TorchOut()
  torchUntil = -1.0
EndFunction

; Seconds left on the player's torch (0 when it isn't burning).
Int Function TorchTime()
  If torchUntil < 0.0
    Return 0
  EndIf
  Float left = torchUntil - Now()
  If left <= 0.0
    Return 0
  EndIf
  Return Math.Ceiling(left)
EndFunction

; A script setting the timer (0 puts the torch out).
Function SetTorchTime(Int seconds)
  Actor p = Game.GetPlayer()
  Form torch = Item(45)
  If seconds <= 0
    torchUntil = -1.0
    If torch && p.IsEquipped(torch)
      p.UnequipItem(torch, False, True)
    EndIf
    Return
  EndIf
  torchUntil = Now() + seconds
EndFunction

; The torch's tick (the one OnUpdate below serves the flights too): True while it still burns.
Bool Function TorchTick()
  If torchUntil < 0.0
    Return False
  EndIf
  If Now() >= torchUntil
    torchUntil = -1.0
    Actor p = Game.GetPlayer()
    Form torch = Item(45)
    If torch && p.IsEquipped(torch)
      p.UnequipItem(torch, False, True)
      Debug.Notification("The torch has burnt out.")
    EndIf
    Return False
  EndIf
  Return True
EndFunction

; ---- group synchronisation (SyncWithGroup) ----

Int[] syncCount
Int[] syncGen

Function SyncSetup()
  If !syncCount
    syncCount = new Int[128]
    syncGen = new Int[128]
  EndIf
EndFunction

; A member reaching a sync point: the barrier's generation it waits on, or -1 when it was the last to arrive (all go on).
Int Function SyncArrive(Int group, Int members)
  SyncSetup()
  If group < 0 || group >= 128
    Return -1
  EndIf
  syncCount[group] = syncCount[group] + 1
  If syncCount[group] >= members
    syncCount[group] = 0
    syncGen[group] = syncGen[group] + 1
    Return -1
  EndIf
  Return syncGen[group]
EndFunction

Int Function SyncGeneration(Int group)
  SyncSetup()
  If group < 0 || group >= 128
    Return 0
  EndIf
  Return syncGen[group]
EndFunction

; Releases everyone waiting (ResetGroupSync, or a member that waited too long for one that isn't running).
Function SyncReset(Int group)
  SyncSetup()
  If group >= 0 && group < 128
    syncCount[group] = 0
    syncGen[group] = syncGen[group] + 1
  EndIf
EndFunction

; ---- the gremlin (PushPlayer / PopPlayer) ----

Race pushedRace

; PushPlayer('gremlin'): the player goes on as the gremlin (his race swapped for GremlinRace; Redguard swaps the
; player object for the GREMLIN actor); PopPlayer gives Cyrus back.
Function PushPlayer()
  Actor p = Game.GetPlayer()
  If !GremlinRace || pushedRace
    Return
  EndIf
  pushedRace = p.GetRace()
  p.SetRace(GremlinRace)
EndFunction

Function PopPlayer()
  If !pushedRace
    Return
  EndIf
  Game.GetPlayer().SetRace(pushedRace)
  pushedRace = None
EndFunction

; ---- movies (QueueMovie: MENU.INI's movie_name[n], converted to Bink by the videos step) ----

Function PlayMovie(Int n)
  Game.PlayBink("TamrielMerge_RedguardMovie" + n + ".bik", True, True, True, False)
EndFunction

; ---- screen pictures ----

; ViewGXA: the image full page, as a note the player reads (closing it goes back to the game).
String[] Property PicturePaths Auto
{Each picture's texture as a book page names it (img://Textures/...png), by picture number.}
Int[] Property PictureSizes Auto
{Each picture's width and height, two numbers per picture.}
String Property PictureMenu = "TamrielMerge/rgpicture" AutoReadOnly

Int pictureShowing = -1
Float pictureSeconds = 0.0

; ViewGXA: the picture drawn over the game for the task's time (engine/SOUP.html), in the picture menu
; (Interface\TamrielMerge\rgpicture.swf, SKSE); without SKSE, its page opened.
Function ShowPictureFor(Int i, Float seconds)
  If SKSE.GetVersion() > 0 && PicturePaths && i >= 0 && i < PicturePaths.Length && PicturePaths[i] != "" && !UI.IsMenuOpen("CustomMenu")
    pictureShowing = i
    pictureSeconds = seconds
    RegisterForModEvent("TM_PictureReady", "OnPictureReady")
    UI.OpenCustomMenu(PictureMenu)
    Return
  EndIf
  ShowPicture(i)
EndFunction

Event OnPictureReady(String eventName, String strArg, Float numArg, Form sender)
  UnregisterForModEvent("TM_PictureReady")
  Int i = pictureShowing
  If i < 0
    UI.CloseCustomMenu()
    Return
  EndIf
  String[] args = new String[3]
  args[0] = PicturePaths[i]
  args[1] = PictureSizes[i * 2] as String
  args[2] = PictureSizes[i * 2 + 1] as String
  UI.InvokeStringA("CustomMenu", "_root.Show", args)
  ; Real time, whether or not the menu holds the game.
  Utility.WaitMenuMode(pictureSeconds)
  pictureShowing = -1
  If UI.IsMenuOpen("CustomMenu")
    UI.CloseCustomMenu()
  EndIf
EndEvent

Function ShowPicture(Int i)
  If !Pictures || i < 0 || i >= Pictures.GetSize()
    Return
  EndIf
  Form f = Pictures.GetAt(i)
  If !f
    Return
  EndIf
  Actor p = Game.GetPlayer()
  ObjectReference page = p.PlaceAtMe(f, 1, False, True)
  page.Enable()
  page.Activate(p)
  Utility.Wait(0.2)
  page.Disable()
  page.Delete()
EndFunction

; ShowBitmap/UnShowBitmap: COMMON's status icons while the strength (0) and ironskin (1) potions last, as a line when
; they come and go.
Bool[] statusShown

Function Status(Int i, Bool on)
  If !statusShown
    statusShown = new Bool[8]
  EndIf
  If i < 0 || i >= 8 || statusShown[i] == on
    Return
  EndIf
  statusShown[i] = on
  String what = "Strength potion"
  If i == 1
    what = "Ironskin potion"
  EndIf
  If on
    Debug.Notification(what + ": in effect")
  Else
    Debug.Notification(what + ": worn off")
  EndIf
EndFunction

; Every second: the clock, and the torch's burn-out.
Event OnUpdate()
  ClockTick()
  TorchTick()
  RegisterForSingleUpdate(1.0)
EndEvent

; ---- hanging from objects (PlayerHanging; TMRgMove holds the player there) ----

ObjectReference hangingOn

ObjectReference Function HangingOn()
  Return hangingOn
EndFunction

Function SetHanging(ObjectReference r)
  hangingOn = r
EndFunction
