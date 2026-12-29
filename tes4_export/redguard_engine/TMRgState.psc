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
FormList Property Pictures Auto
{The screen pictures (ViewGXA's images) as notes that show the image, by the scripts' picture number.}
FormList Property Shells Auto
{The programs OpenShell runs on their own (activators carrying them), by the translator's number.}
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

; Whether that conversation is still to come: the package empties its alias once it ends.
Bool Function Greeting(Actor a)
  Return a && (Greeters.GetAlias(0) as ReferenceAlias).GetReference() == a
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

Int[] changes

; The one array of flag changes every script shares (TMRgSoup's FlagChanges).
Int[] Function FlagChanges()
  If !changes
    changes = new Int[128]
  EndIf
  Return changes
EndFunction

Int[] potions
Int Property SelectedItem = 1 Auto Hidden
ObjectReference Property Shooter Auto Hidden
{Who last sent a projectile's program at the player (OpenShell).}
Bool Property FirstPersonOnly = False Auto Hidden
{Whether a new character has yet to be made (TMRgStart): giving the controls back leaves the camera in first person.}
Bool Property Caught = False Auto Hidden
{Whether the Flask of Lillandril holds a shot it caught.}
Int lockouts = 0
ObjectReference lockedBy = None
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
  RegisterForModEvent("RGSound", "OnSound")
  RegisterForModEvent("RGFlatSound", "OnFlatSound")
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
  Return StillPlaying(c, Now())
EndFunction

; ChannelPlaying at a time read once for all sixteen: each look at the clock costs a frame.
Bool Function StillPlaying(Int c, Float at)
  Channels()
  If c < 0 || c >= 16 || chanId[c] < 0
    Return False
  EndIf
  If chanEnd[c] > 0.0 && at >= chanEnd[c]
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
  Float t = Now()
  While c < 16 && StillPlaying(c, t)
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

; The entry for a play: the one built for its exact offset, else (a variable's offset) the effect's nearest.
Int Function EntryFor(Int kind, Int n, Int vol, Int rate)
  Int e = SoundEntry(kind, n, vol, rate)
  If e < 0
    e = SoundEntry(kind, n, 0, rate)
  EndIf
  If e < 0
    e = SoundEntry(kind, n, 0, 0)
  EndIf
  Return e
EndFunction

; The gain left to apply to that entry.
Float Function GainFor(Int kind, Int n, Int vol, Int rate)
  If SoundEntry(kind, n, vol, rate) >= 0
    Return 1.0
  EndIf
  Return (127 + vol) / 127.0
EndFunction

; Sounds the scripts start without waiting (TMRgSoup.StartSound): sender where it plays, the text the rate offset and the
; owner's form ID, the number the effect and the volume offset.
; The scripts count those they send, this script those it has played; one lost to two scripts counting at once only
; lets one more in.
Int Property SoundsSent = 0 Auto Hidden
Int Property SoundsDone = 0 Auto Hidden
Int soundsSeen = 0

Event OnSound(String eventName, String strArg, Float numArg, Form sender)
  PlayStarted(0, strArg, numArg as Int, sender as ObjectReference)
EndEvent

Event OnFlatSound(String eventName, String strArg, Float numArg, Form sender)
  PlayStarted(1, strArg, numArg as Int, sender as ObjectReference)
EndEvent

Function PlayStarted(Int kind, String text, Int packed, ObjectReference at)
  Int n = packed / 1024
  Int vol = packed % 1024 - 512
  Int gap = StringUtil.Find(text, " ")
  Int rate = StringUtil.Substring(text, 0, gap) as Int
  ObjectReference owner = Game.GetFormEx(StringUtil.Substring(text, gap + 1) as Int) as ObjectReference
  PlayEntry(EntryFor(kind, n, vol, rate), n, owner, at, 6, GainFor(kind, n, vol, rate))
  SoundsDone += 1
  If SoundsDone > SoundsSent
    SoundsDone = SoundsSent
  EndIf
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
  Float t = Now()
  While c < 16
    If StillPlaying(c, t) && (effect < 0 || chanEffect[c] == effect) && (!owner || chanOwner[c] == owner)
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
      HeldFrom = Now()
    EndIf
    lockouts = 1
    lockedBy = akBy
  ElseIf lockouts > 0
    lockouts = 0
    LetGo()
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
  LetGo()
EndFunction

; The place of a script that locked the player out was left by a door: its lock goes, another script's stays. A save
; from before the holder was kept (None) lets go too.
Function LeftBehind(ObjectReference holder)
  If lockouts > 0 && (lockedBy == holder || !lockedBy)
    MapChanged()
  EndIf
EndFunction

; The player's controls given back, but for what holds him still: a rope, and the gremlin's empty hands.
Function LetGo()
  If hangingOn
    Return
  EndIf
  Game.EnablePlayerControls()
  If FirstPersonOnly
    Game.DisablePlayerControls(False, False, True, False, False, False, False, False)
  EndIf
  If pushedRace
    Game.DisablePlayerControls(False, True, False, False, False, False, False)
  EndIf
EndFunction

; Flag 0 is the map Cyrus is on: WORLD.INI's 28 is the island at sunset, 27 the island at night. The hour goes on to
; that part of the day, by the hours of Skyrim's default climate (dusk 16:00 to 20:30, dawn from 5:30).
; See: docs/commentary/tes4_export_redguard.md#night-map
Function MapHour(Int map)
  GlobalVariable hour = Game.GetFormFromFile(0x38, "Skyrim.esm") as GlobalVariable
  Float now = hour.GetValue()
  Float ahead = 0.0
  If map == 27 && now >= 5.5 && now < 20.5
    ahead = 20.5 - now
  ElseIf map == 28 && (now < 16.0 || now >= 20.5)
    ahead = 18.25 - now
  EndIf
  If ahead < 0.0
    ahead += 24.0
  EndIf
  If ahead > 0.0
    hour.Mod(ahead)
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
; 1 while the player hangs on a rope, else 0: the runtime writes it (legacy/redguard_rope.cpp).
GlobalVariable Property RopeHeld Auto
Float clockLast = 0.0
Float Function Now()
  Return Utility.GetCurrentRealTime() + ClockBase.GetValue()
EndFunction

; While a camera shot that is not shown holds a scene, the clock runs ahead, for every script alike, to this time of its
; own (0: it does not). BusyUntil: when the last move, turn or other thing to be seen ends.
; See: docs/commentary/tes4_export_redguard.md#camera-holds
Float Property AheadTo = 0.0 Auto Hidden
Float Property BusyUntil = 0.0 Auto Hidden
Float Property HeldFrom = 0.0 Auto Hidden
{When the scene that holds the player took hold.}

; Whether `mover`, moving without a rest since `since`, does so for the scene: it began after the scene did, or the
; scene's script is it or names it. The opening's sharks swim round the ship before, in and after its scene.
Bool Function InScene(ObjectReference mover, Float since)
  TMRgSoup scene = lockedBy as TMRgSoup
  Return since >= HeldFrom || mover == lockedBy || (scene && scene.Objects && scene.Objects.Find(mover) >= 0)
EndFunction

; Whether a scene holds the player and nothing is to be seen or heard in it: no line, no move, no walk, no fight.
Bool Function Still()
  Float now = Now()
  Return lockouts > 0 && now >= DialogDue && now >= BusyUntil && !Game.GetPlayer().IsInCombat()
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

; Per group: how many members wait, and the point it is at. Per group and point (group * 8 + point - 1): how many wait
; there, and how often they were let go. The most points in a script is 8, the most groups 22.
Int[] syncWaits
Int[] syncPoint
Int[] syncAt
Int[] Property SyncReleases Auto Hidden
; Per member (group * 32 + its slot) the hold it still waits in (point and release count), -1 once it has seen its release.
Int[] Property SyncHeld Auto Hidden
Int[] syncSlots

Int Function SyncSlot(Int group)
  If !syncSlots
    syncSlots = new Int[32]
    SyncHeld = Utility.CreateIntArray(1024, -1)
  EndIf
  Int slot = syncSlots[group]
  syncSlots[group] = slot + 1
  Return group * 32 + slot % 32
EndFunction

; A member waits at a sync point: how often that point's members were let go before it came.
Int Function SyncJoin(Int group, Int members, Int point)
  If !syncAt
    syncWaits = new Int[32]
    syncPoint = new Int[32]
    syncAt = Utility.CreateIntArray(256)
    SyncReleases = Utility.CreateIntArray(256)
  EndIf
  Int i = group * 8 + point - 1
  Int before = SyncReleases[i]
  syncWaits[group] = syncWaits[group] + 1
  syncAt[i] = syncAt[i] + 1
  If syncWaits[group] >= members
    SyncRelease(group)
  EndIf
  Return before
EndFunction

; What a script outside the group writes to a flag its members read: one write per group, done as the group is let go.
GlobalVariable[] postFlag
Int[] postValue
Bool[] postStep

; False while another write waits for that group.
Bool Function SyncPost(Int group, GlobalVariable g, Int v, Bool step)
  If !postFlag
    postFlag = new GlobalVariable[32]
    postValue = new Int[32]
    postStep = new Bool[32]
  EndIf
  If postFlag[group]
    Return False
  EndIf
  postValue[group] = v
  postStep[group] = step
  postFlag[group] = g
  Return True
EndFunction

Bool Function SyncPosted(Int group)
  Return postFlag[group] != None
EndFunction

; The write that waits for the group, if any. It is taken before it is made: the call lets other scripts in.
Function SyncWrite(Int group)
  If !postFlag || !postFlag[group]
    Return
  EndIf
  GlobalVariable g = postFlag[group]
  Int v = postValue[group]
  Bool step = postStep[group]
  postFlag[group] = None
  If step
    StepFlag(g, v)
  Else
    g.SetValueInt(v)
  EndIf
EndFunction

; Lets go of those at the first point, past the one let go last and round to it again, where any member waits (RGFX.EXE
; 0x9c8d0): a part that fell a turn behind is waited for until it is level.
Function SyncRelease(Int group)
  SyncWrite(group)
  Int point = syncPoint[group]
  Int n = 0
  While n < 8
    point = point % 8 + 1
    Int i = group * 8 + point - 1
    If syncAt[i] > 0
      syncWaits[group] = syncWaits[group] - syncAt[i]
      syncAt[i] = 0
      SyncReleases[i] = SyncReleases[i] + 1
      syncPoint[group] = point
      Return
    EndIf
    n += 1
  EndWhile
EndFunction

; ---- the gremlin (PushPlayer / PopPlayer) ----

Race pushedRace
; Whether the player turned Cyrus's voice off (LegacyRuntime sets the global by its setting): his lines are shown only.
Bool Function CyrusIsSilent()
  GlobalVariable silent = Flags.GetAt(Flags.GetSize() - 2) as GlobalVariable
  Return silent && silent.GetValue() != 0.0
EndFunction

; ---- spells cast in scenes (docs/commentary/tes4_export_redguard.md#scripted-casts) ----

; The quest whose aliases cast, its spells in their order (0 changes Cyrus, 1 a shot, 2 undoes the change), and the
; burst of a summoning. The list stands before the last two of Flags, which every save has.
FormList Function Casts()
  Return Flags.GetAt(Flags.GetSize() - 3) as FormList
EndFunction

Function CastBy(Actor a, Int kind)
  FormList all = Casts()
  If all && a
    TES4Polyfill.ReplacePackage(all.GetAt(0) as Quest, kind, 1, a, False)
  EndIf
EndFunction

; Until he has cast it (his package empties the alias), 5 seconds at most.
Function AwaitCast(Actor a, Int kind)
  FormList all = Casts()
  If !all || !a
    Return
  EndIf
  ReferenceAlias slot = (all.GetAt(0) as Quest).GetAlias(kind) as ReferenceAlias
  Float waited = 0.0
  While slot && slot.GetReference() == a && waited < 5.0
    Utility.Wait(0.1)
    waited += 0.1
  EndWhile
  If slot && slot.GetReference() == a
    slot.Clear()
    a.EvaluatePackage()
  EndIf
EndFunction

Function BurstAt(ObjectReference r)
  FormList all = Casts()
  If all && r && !r.IsDisabled()
    r.PlaceAtMe(all.GetAt(4))
  EndIf
EndFunction

; Who talks with Cyrus casts spell `kind` at him: in a conversation no package runs, so it is Skyrim's gesture of a
; one-handed spell and, a second into it, the spell itself.
Function CastInTalk(Actor a, Int kind)
  FormList all = Casts()
  If all && a
    Debug.SendAnimationEvent(a, "IdleMagic_01")
    Utility.Wait(1.0)
    (all.GetAt(kind + 1) as Spell).Cast(a, Game.GetPlayer())
    Utility.Wait(0.5)
  EndIf
EndFunction

; What Cyrus wore, and held in his left and right hand, when he was changed.
Form[] worn
Form[] held

; PushPlayer('gremlin'): the player goes on as the gremlin (his race swapped for RGGremlinRace; Redguard swaps the
; player object for the GREMLIN actor, which has no weapon, no torch and no move to fight with); PopPlayer gives Cyrus
; and all he wore back. The race ends the list of flags, which every save has: a script already running in a save never
; gets a new property. See: docs/commentary/tes4_export_redguard.md#gremlin
Function PushPlayer()
  Actor p = Game.GetPlayer()
  Race gremlin = Flags.GetAt(Flags.GetSize() - 1) as Race
  If !gremlin || pushedRace
    Return
  EndIf
  worn = new Form[31]
  held = new Form[2]
  held[0] = p.GetEquippedObject(0)
  held[1] = p.GetEquippedObject(1)
  Int slot = 1
  Int i = 0
  While i < 31
    Form f = p.GetWornForm(slot)
    If f && worn.Find(f) < 0
      worn[i] = f
    EndIf
    slot *= 2
    i += 1
  EndWhile
  pushedRace = p.GetRace()
  Strip(p)
  p.SetRace(gremlin)
  LetGo()
EndFunction

Function PopPlayer()
  If !pushedRace
    Return
  EndIf
  Actor p = Game.GetPlayer()
  p.SetRace(pushedRace)
  pushedRace = None
  If lockouts == 0
    LetGo()
  EndIf
  Int i = 0
  While i < worn.Length
    If worn[i] && p.GetItemCount(worn[i]) > 0
      p.EquipItem(worn[i], False, True)
    EndIf
    i += 1
  EndWhile
  Hold(p, held[0], 0)
  Hold(p, held[1], 1)
EndFunction

; Puts what a hand held back into it: a spell, or an item he still has.
Function Hold(Actor p, Form f, Int hand)
  If f as Spell
    p.EquipSpell(f as Spell, hand)
  ElseIf f && p.GetItemCount(f) > 0
    p.EquipItemEx(f, 2 - hand, False, False)
  EndIf
EndFunction

; Takes off all the player wears and holds, spells and shout with it.
Function Strip(Actor p)
  p.UnequipAll()
  Int hand = 0
  While hand < 3
    Spell s = p.GetEquippedSpell(hand)
    If s
      p.UnequipSpell(s, hand)
    EndIf
    hand += 1
  EndWhile
EndFunction

; Skyrim hangs the third-person camera at a person's height, whatever the player's own: down to the gremlin's, and back.
; The settings outlast a load, so the height they stand at says whether they are moved.
; See: docs/commentary/tes4_export_redguard.md#gremlin
Function LowCamera(Bool low)
  Float z = Utility.GetINIFloat("fOverShoulderPosZ:Camera")
  If low == (z < -60.0)
    Return
  EndIf
  Float way = 1.0
  If low
    way = -1.0
  EndIf
  Utility.SetINIFloat("fOverShoulderPosZ:Camera", z + 80.0 * way)
  Utility.SetINIFloat("fOverShoulderPosX:Camera", Utility.GetINIFloat("fOverShoulderPosX:Camera") + 25.0 * way)
  Game.UpdateThirdPerson()
EndFunction

; His arms in first person at a person's size: shrunk with his race (.171) they hang four units from the eye, where the
; game cuts them open. The node they all hang on stands at the eye, so the view itself does not move; it is made anew,
; at size 1, with every load. See: docs/commentary/tes4_export_redguard.md#gremlin
Function FullArms(Bool full)
  Float size = 1.0
  If full
    size = 1.0 / 0.171
  EndIf
  Actor p = Game.GetPlayer()
  If Math.Abs(NetImmerse.GetNodeScale(p, "NPC LookNode [Look]", True) - size) > 0.01
    NetImmerse.SetNodeScale(p, "NPC LookNode [Look]", size, True)
  EndIf
EndFunction

; The sound of the spell as Joto undoes it.
Int Property SPELL_LIFTED = 44 AutoReadOnly

; Whether the story has called the player the gremlin since he was changed (flag 3).
Bool flagged = False

; Each second as the gremlin: what the player put on since comes off, and water kills him, as it does in Redguard. Joto's
; talk undoes the spell itself, and a talk keeps only the flags its script sets: he is a man again once flag 3 is down.
Function GremlinTick()
  LowCamera(pushedRace != None)
  FullArms(pushedRace != None)
  If !pushedRace
    Return
  EndIf
  If (Flags.GetAt(3) as GlobalVariable).GetValueInt() == 1
    flagged = True
  ElseIf flagged
    flagged = False
    CastInTalk(TES4Polyfill.DialogueSpeaker(), 2)
    PopPlayer()
    SoundsSent += 1
    Game.GetPlayer().SendModEvent("RGFlatSound", "0 0", SPELL_LIFTED * 1024 + 127 + 512)
    Return
  EndIf
  Actor p = Game.GetPlayer()
  If p.IsSwimming()
    p.Kill()
  ElseIf !Utility.IsInMenuMode() && (p.GetWornForm(0x7FFFFFFF) || p.GetEquippedObject(0) || p.GetEquippedObject(1))
    Strip(p)
  EndIf
EndFunction

; ---- movies (QueueMovie: MENU.INI's movie_name[n], made into Bink by asset_convert/video_redguard.py) ----

Function PlayMovie(Int n)
  Game.PlayBink("Redguard.esm Movie " + n + ".bik", True, True, True, False)
EndFunction

Bool endingShown = False

; WonGame: the ending (WIN.SMK), once. Redguard ended there; here the island stays open, and Richton's script
; calls it on every pass after his death.
Function ShowEnding()
  If !endingShown
    endingShown = True
    PlayMovie(4)
  EndIf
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
; Redguard's slaves (attr_slave) go and turn with their master (attr_master): the boatman's boat, the scarab's legs.
; LegacyRuntime carries them (RGMotion's kOpLink, 9: the master's FormID, both places as authored) and keeps the links in
; the co-save.
; See: docs/commentary/tes4_export_redguard.md#slaves
FormList Property Slaves Auto
FormList Property Masters Auto
String[] Property SlavePlaces Auto
Bool linked = False

Function LinkSlaves()
  linked = True
  Int i = 0
  While i < SlavePlaces.Length
    (Slaves.GetAt(i) as ObjectReference).SendModEvent("RGMotion", "9 " + Masters.GetAt(i).GetFormID() + " " + SlavePlaces[i], 0.0)
    i += 1
  EndWhile
EndFunction

Event OnUpdate()
  If !linked
    LinkSlaves()
  EndIf
  ClockTick()
  TorchTick()
  GremlinTick()
  ; None played in a second: those counted as waiting were lost (a load), and must not keep others out.
  If SoundsDone == soundsSeen
    SoundsSent = SoundsDone
  EndIf
  soundsSeen = SoundsDone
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
