ScriptName TES4_CombatQueue extends Quest Hidden
{The TES4CombatApproaches pool's own thread. A converted StartCombat or
StopCombat queues here and returns at once, as TES4's do, so a script that
starts a dozen fights keeps its own timing; OnUpdate carries the calls out in
the order they were made, one at a time, so two fights never race for a pair.
It remembers which attacker and target hold each pair, so a pair is found
without asking the aliases. Each attacker fights through its own slot's
enemy-faction pair, so it is hostile only to the targets it was given.
See docs/commentary/script_convert.md#startcombat-approaches-an-undetected-target
See docs/commentary/script_convert.md#a-forced-attacker-fights-only-its-own-targets}

; Attacker/target alias pairs the importer writes (combat_approach.PAIRS).
Int Property Pairs = 32 AutoReadOnly

; Each slot's enemy-faction pair in slot order (attackers 2n, victims 2n+1); None on an older import.
FormList Property SlotFactions Auto

; Queued calls, a ring of 128 (Papyrus's array limit); a None target is a StopCombat.
Actor[] Attackers
Actor[] Targets
Faction[] AttackerFactions
Faction[] VictimFactions
Int Head = 0
Int Count = 0
Bool Draining = False

; Attacker (alias 2n) and target (alias 2n+1) of pair n, and the real time it was last started.
Actor[] HeldAttackers
Actor[] HeldTargets
Float[] HeldAt

; Queue a StartCombat (akTarget set) or a StopCombat (akTarget None); False when the queue is full.
Bool Function Push(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims)
  If !Attackers
    Attackers = new Actor[128]
    Targets = new Actor[128]
    AttackerFactions = new Faction[128]
    VictimFactions = new Faction[128]
  EndIf
  Int last = LastQueued(akAttacker)
  If last >= 0 && Targets[last] == akTarget
    Return True
  EndIf
  If Count >= 128
    Return False
  EndIf
  Int slot = (Head + Count) % 128
  Attackers[slot] = akAttacker
  Targets[slot] = akTarget
  AttackerFactions[slot] = akAttackers
  VictimFactions[slot] = akVictims
  Count += 1
  If !IsRunning()
    Start()
  EndIf
  RegisterForSingleUpdate(0.01)
  Return True
EndFunction

; Ring slot of `akAttacker`'s latest queued call, -1 when none; a repeat of it is not queued again.
Int Function LastQueued(Actor akAttacker)
  Int i = Count - 1
  While i >= 0
    Int slot = (Head + i) % 128
    If Attackers[slot] == akAttacker
      Return slot
    EndIf
    i -= 1
  EndWhile
  Return -1
EndFunction

Event OnUpdate()
  If Draining
    Return
  EndIf
  Draining = True
  While Count > 0
    Actor attacker = Attackers[Head]
    Actor target = Targets[Head]
    Faction attackerFaction = AttackerFactions[Head]
    Faction victimFaction = VictimFactions[Head]
    Attackers[Head] = None
    Targets[Head] = None
    Head = (Head + 1) % 128
    Count -= 1
    If target
      Bool adds = AddsTarget(attacker, target)
      Int slot = SlotOf(attacker)
      If slot >= 0
        LeaveShared(attacker, target, attackerFaction, victimFaction)
        attackerFaction = SlotFactions.GetAt(2 * slot) as Faction
        victimFaction = SlotFactions.GetAt(2 * slot + 1) as Faction
      EndIf
      Bool passive = attacker.GetActorValue("Aggression") < 1.0
      If TES4Polyfill.ForceCombatNow(attacker, target, attackerFaction, victimFaction, adds)
        NoteVictim(slot, target)
        If passive && slot >= 0
          Raised[slot] = True
        EndIf
        If adds
          Release(attacker)
          attacker.EvaluatePackage()
        Else
          Hold(attacker, target)
        EndIf
      EndIf
    Else
      Actor foe = attacker.GetCombatTarget()
      Release(attacker)
      TES4Polyfill.EndCombat(attacker, attackerFaction)
      If SlotOwners
        ClearSlot(SlotOwners.Find(attacker))
      EndIf
      NoteStop(attacker, foe)
    EndIf
  EndWhile
  Draining = False
  Bool settling = SettleRaised()
  If RetryHeld() || settling
    RegisterForSingleUpdate(3.0)
  EndIf
EndEvent

; Actors stopped in the last second and the foe each was fighting.
Actor[] StoppedActors
Actor[] StoppedFoes
Float[] StoppedAt

; Note `akActor`'s stop. When an actor it fought each other with was stopped within a second, the
; two stop together as TES4's one-frame stops did: every fight against either ends, the one a
; last swing restarts included. See docs/commentary/script_convert.md#se02-gatekeeper-killed-by-his-ally
Function NoteStop(Actor akActor, Actor akFoe)
  If !StoppedActors
    StoppedActors = new Actor[8]
    StoppedFoes = new Actor[8]
    StoppedAt = new Float[8]
  EndIf
  Float now = Utility.GetCurrentRealTime()
  Actor player = Game.GetPlayer()
  Int i = 0
  While i < 8
    Actor other = StoppedActors[i]
    If other && other != akActor && akActor != player && other != player && now - StoppedAt[i] < 1.0 && (StoppedFoes[i] == akActor || akFoe == other)
      akActor.StopCombatAlarm()
      other.StopCombatAlarm()
    EndIf
    i += 1
  EndWhile
  Int slot = OldestStop()
  StoppedActors[slot] = akActor
  StoppedFoes[slot] = akFoe
  StoppedAt[slot] = now
EndFunction

Int Function OldestStop()
  Int oldest = 0
  Int i = 1
  While i < 8
    If StoppedAt[i] < StoppedAt[oldest]
      oldest = i
    EndIf
    i += 1
  EndWhile
  Return oldest
EndFunction

; TES4's melee alert (Oblivion.exe 0x622d40): an attacker whose path failed stands ready and
; re-plans every 3 s, where Skyrim's ends the fight. A held attacker out of combat, with it and
; its target alive and loaded, starts again; True while such a pair is held, so the retry goes on.
; See docs/commentary/script_convert.md#startcombat-retries-like-melee-alert
Bool Function RetryHeld()
  LoadPairs()
  Bool live = False
  Int n = 0
  While n < Pairs
    Actor attacker = HeldAttackers[n]
    Actor target = HeldTargets[n]
    If attacker && target && !attacker.IsDead() && !target.IsDead() && attacker.Is3DLoaded() && target.Is3DLoaded()
      live = True
      If !attacker.IsInCombat()
        TES4Polyfill.ForceCombatNow(attacker, target, None, None)
      EndIf
    EndIf
    n += 1
  EndWhile
  Return live
EndFunction

; True when this StartCombat follows, within a second, one this queue made on another live target:
; TES4 calls in one frame ADD targets (Oblivion.exe 0x514660), so it joins that fight rather than
; standing the attacker down. A pair aims at one target, so a fight with several is left to
; Skyrim's own combat. See docs/commentary/script_convert.md#startcombat-approaches-an-undetected-target
Bool Function AddsTarget(Actor akAttacker, Actor akTarget)
  LoadPairs()
  Int n = HeldAttackers.Find(akAttacker)
  If n < 0 || HeldTargets[n] == akTarget || !HeldTargets[n] || HeldTargets[n].IsDead()
    Return False
  EndIf
  Return Utility.GetCurrentRealTime() - HeldAt[n] < 1.0
EndFunction

; Put the pair in the attacker's pair, else an empty one or one whose actors are dead, else pair 0.
Function Hold(Actor akAttacker, Actor akTarget)
  Int n = PairOf(akAttacker)
  HeldAt[n] = Utility.GetCurrentRealTime()
  If HeldAttackers[n] == akAttacker && HeldTargets[n] == akTarget
    Return
  EndIf
  HeldAttackers[n] = akAttacker
  HeldTargets[n] = akTarget
  (GetAlias(2 * n + 1) as ReferenceAlias).ForceRefTo(akTarget)
  (GetAlias(2 * n) as ReferenceAlias).ForceRefTo(akAttacker)
  akAttacker.EvaluatePackage()
EndFunction

; Empty the pair `akActor` attacks from, if any.
Function Release(Actor akActor)
  If !akActor
    Return
  EndIf
  LoadPairs()
  Int n = HeldAttackers.Find(akActor)
  If n < 0
    Return
  EndIf
  HeldAttackers[n] = None
  HeldTargets[n] = None
  (GetAlias(2 * n + 1) as ReferenceAlias).Clear()
  (GetAlias(2 * n) as ReferenceAlias).Clear()
EndFunction

Int Function PairOf(Actor akAttacker)
  LoadPairs()
  Int n = HeldAttackers.Find(akAttacker)
  If n < 0
    n = HeldAttackers.Find(None)
  EndIf
  Int i = 0
  While n < 0 && i < Pairs
    If HeldAttackers[i].IsDead() || !HeldTargets[i] || HeldTargets[i].IsDead()
      n = i
    EndIf
    i += 1
  EndWhile
  If n < 0
    n = 0
  EndIf
  Return n
EndFunction

; Read the aliases once per save, for pairs filled before this script kept track.
Function LoadPairs()
  If !HeldAt
    HeldAt = new Float[32]
  EndIf
  If HeldAttackers
    Return
  EndIf
  Actor[] attackers = new Actor[32]
  Actor[] targets = new Actor[32]
  Int n = 0
  While n < Pairs
    attackers[n] = (GetAlias(2 * n) as ReferenceAlias).GetActorReference()
    targets[n] = (GetAlias(2 * n + 1) as ReferenceAlias).GetActorReference()
    n += 1
  EndWhile
  HeldTargets = targets
  HeldAttackers = attackers
EndFunction

; Slot attacker, and each target a slot's attacker was given with the slot it joined.
Actor[] SlotOwners
Actor[] SlotTargets
Int[] TargetSlots

; Slots whose attacker ForceCombatNow raised from Aggression 0, which TES4 never does.
Bool[] Raised

; Give every raised attacker whose fight is over its Aggression 0 back, as an actor of TES4 Aggression 5
; or less starts no fight itself; True while a loaded one still fights.
; See docs/commentary/script_convert.md#a-forced-attacker-calms-down
Bool Function SettleRaised()
  Bool waiting = False
  Int n = 0
  While Raised && n < Pairs
    If Raised[n]
      Actor owner = SlotOwners[n]
      If !owner || owner.IsDead()
        Raised[n] = False
      ElseIf owner.IsInCombat() || !FightOver(n)
        waiting = waiting || owner.Is3DLoaded()
      Else
        If owner.GetActorValue("Aggression") == 1.0
          owner.SetActorValue("Aggression", 0)
        EndIf
        Release(owner)
        ClearSlot(n)
      EndIf
    EndIf
    n += 1
  EndWhile
  Return waiting
EndFunction

; True when slot `aiSlot`'s attacker was given targets and all are dead; never for an enemy of the player.
Bool Function FightOver(Int aiSlot)
  If SlotOwners[aiSlot].IsInFaction(Game.GetFormFromFile(0x06E02D, "Skyrim.esm") as Faction)
    Return False
  EndIf
  Bool given = False
  Int i = 0
  While i < 128
    If SlotTargets[i] && TargetSlots[i] == aiSlot
      If !SlotTargets[i].IsDead()
        Return False
      EndIf
      given = True
    EndIf
    i += 1
  EndWhile
  Return given
EndFunction

; `akAttacker`'s slot: its own, else a free one, else one whose attacker is dead (emptied first);
; -1 for the player, without SlotFactions, or with every slot held by a live attacker.
Int Function SlotOf(Actor akAttacker)
  If !SlotFactions || akAttacker == Game.GetPlayer()
    Return -1
  EndIf
  If !SlotOwners
    SlotOwners = new Actor[32]
    SlotTargets = new Actor[128]
    TargetSlots = new Int[128]
  EndIf
  If !Raised
    Raised = new Bool[32]
  EndIf
  Int n = SlotOwners.Find(akAttacker)
  If n >= 0
    Return n
  EndIf
  n = SlotOwners.Find(None)
  Int i = 0
  While n < 0 && i < Pairs
    If SlotOwners[i].IsDead()
      n = i
    EndIf
    i += 1
  EndWhile
  If n >= 0
    ClearSlot(n)
    SlotOwners[n] = akAttacker
  EndIf
  Return n
EndFunction

; Record `akTarget` as a target of slot `aiSlot` (the player fights through WIPlayerEnemyFaction instead).
Function NoteVictim(Int aiSlot, Actor akTarget)
  If aiSlot < 0 || akTarget == Game.GetPlayer()
    Return
  EndIf
  Int free = -1
  Int i = 0
  While i < 128
    If SlotTargets[i] == akTarget && TargetSlots[i] == aiSlot
      Return
    ElseIf free < 0 && (!SlotTargets[i] || SlotTargets[i].IsDead())
      free = i
    EndIf
    i += 1
  EndWhile
  If free >= 0
    SlotTargets[free] = akTarget
    TargetSlots[free] = aiSlot
  EndIf
EndFunction

; Take slot `aiSlot`'s attacker and every target it was given out of the slot's pair and free it.
Function ClearSlot(Int aiSlot)
  If aiSlot < 0
    Return
  EndIf
  Faction victims = SlotFactions.GetAt(2 * aiSlot + 1) as Faction
  If SlotOwners[aiSlot]
    SlotOwners[aiSlot].RemoveFromFaction(SlotFactions.GetAt(2 * aiSlot) as Faction)
  EndIf
  SlotOwners[aiSlot] = None
  If Raised
    Raised[aiSlot] = False
  EndIf
  Int i = 0
  While i < 128
    If SlotTargets[i] && TargetSlots[i] == aiSlot
      SlotTargets[i].RemoveFromFaction(victims)
      SlotTargets[i] = None
    EndIf
    i += 1
  EndWhile
EndFunction

; A pair forced through a slot leaves the shared pair an older build may have put it in.
Function LeaveShared(Actor akAttacker, Actor akTarget, Faction akAttackers, Faction akVictims)
  If akAttackers
    akAttacker.RemoveFromFaction(akAttackers)
  EndIf
  If akVictims && akTarget != Game.GetPlayer()
    akTarget.RemoveFromFaction(akVictims)
  EndIf
EndFunction
