ScriptName TES4_JunkGun extends ObjectReference Hidden
{A Fallout gun that throws junk: Fallout 3's Rock-It Launcher. Its ammo list
names misc items, so it has a hopper the reload key opens. What lies in the
hopper is what it is loaded with; each shot takes one item of it at random,
and the round flies with that item's model. The player gets the junk back
when the last such gun is gone.
See docs/commentary/tes_runtime_guns.md#junk-gun}

; What the hopper takes, the round that stands for each item in it, the hopper's
; container, the list that keeps the one placed hopper, and the gun.
FormList Property Junk Auto
Ammo Property Round Auto
Container Property Hopper Auto
FormList Property Placed Auto
Weapon Property Gun Auto

Form Loaded
Bool Busy

ObjectReference Function Hold()
  If Placed.GetSize() == 0
    Placed.AddForm(Game.GetPlayer().PlaceAtMe(Hopper, 1, True))
  EndIf
  Return Placed.GetAt(0) as ObjectReference
EndFunction

; The reload key, or the trigger with nothing loaded.
Event OnTES4Reload()
  If Busy
    Return
  EndIf
  Busy = True
  Hold().Activate(Game.GetPlayer())
  Utility.Wait(0.25)
  GiveBackWhatIsNoJunk()
  Load()
  Busy = False
EndEvent

Event OnTES4Fire()
  If Loaded
    Hold().RemoveItem(Loaded, 1, True)
    Loaded = None
  EndIf
  Load()
EndEvent

Event OnContainerChanged(ObjectReference akNewContainer, ObjectReference akOldContainer)
  Actor who = Game.GetPlayer()
  If akOldContainer == who && who.GetItemCount(Gun) == 0 && Placed.GetSize() > 0
    Hold().RemoveAllItems(who, True, True)
    who.RemoveItem(Round, who.GetItemCount(Round), True)
  EndIf
EndEvent

Function GiveBackWhatIsNoJunk()
  ObjectReference bin = Hold()
  Int i = bin.GetNumItems()
  While i > 0
    i -= 1
    Form item = bin.GetNthForm(i)
    If !Junk.HasForm(item)
      bin.RemoveItem(item, bin.GetItemCount(item), True, Game.GetPlayer())
    EndIf
  EndWhile
EndFunction

; One round carried for each item in the hopper, and the next item to fly.
Function Load()
  ObjectReference bin = Hold()
  Actor who = Game.GetPlayer()
  Int kinds = bin.GetNumItems()
  Int rounds = -who.GetItemCount(Round)
  Int i = 0
  While i < kinds
    rounds += bin.GetItemCount(bin.GetNthForm(i))
    i += 1
  EndWhile
  If rounds > 0
    who.AddItem(Round, rounds, True)
  ElseIf rounds < 0
    who.RemoveItem(Round, -rounds, True)
  EndIf
  If kinds > 0 && (!Loaded || bin.GetItemCount(Loaded) == 0)
    Loaded = bin.GetNthForm(Utility.RandomInt(0, kinds - 1))
    Loaded.SendModEvent("LegacyRuntimeShotModel")
  EndIf
EndFunction
