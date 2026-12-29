ScriptName TMRgStart extends Quest
{Redguard's new game, started by whoever begins it (TESGameSelect moves the player to the start marker first): Cyrus's
starting inventory, ITEM.INI's start_item_list (player_total of each, at least one), with its default_weapon_item (his
sabre) equipped, and the class and birthsign menus every other game has. A new character sees the opening in first person and
gets the race menu
(TESGameSelect picks Redguard in it) where the docks' arrival gives him his controls. The opening itself is the START scene's own scripts.}

TMRgState Property RG Auto
Int[] Property StartItems Auto
{Item numbers (ITEM.INI index).}
Int[] Property StartCounts Auto
{How many of each.}
Int Property DefaultWeapon Auto
{The item Cyrus holds (ITEM.INI index; 0 none).}
FormList Property Clothes Auto
{What Cyrus wears.}
GlobalVariable Property NewCharacter Auto
{1 when this game begins with a new character: set before the quest starts.}
GlobalVariable Property Landed Auto
{Redguard's flag boatarrived: the docks' arrival is over.}
GlobalVariable Property ChargenRequest Auto
{TES4_Chargen's request for the class and birthsign menus.}
Bool Property Making = False Auto Hidden
{Whether a new character has not yet been through the race, class and birthsign menus: Tobias's letter waits.}
ActorBase Property Cyrus Auto
{The race menu's preset with his face.}
ColorForm Property CyrusSkin Auto
{That preset's skin tone.}
TextureSet Property CyrusHead Auto
{His race's usual head texture.}

Bool given = False
; The race the game gave the player, under Cyrus's.
Race covered

Event OnInit()
  If !IsRunning() || given || !RG || !StartItems
    Return
  EndIf
  given = True
  Actor p = Game.GetPlayer()
  Bool fresh = NewCharacter.GetValueInt() == 1
  Making = fresh
  If fresh
    BecomeCyrus(p)
    ; Skyrim's own opening shows nobody his body before he has made it.
    RG.FirstPersonOnly = True
    Game.ForceFirstPerson()
    Game.DisablePlayerControls(False, False, True, False, False, False, False, False)
  EndIf
  Int i = 0
  While i < StartItems.Length
    Form item = RG.Item(StartItems[i])
    If item && i < StartCounts.Length && StartCounts[i] > 0
      p.AddItem(item, StartCounts[i], True)
    EndIf
    i += 1
  EndWhile
  i = 0
  While i < Clothes.GetSize()
    p.AddItem(Clothes.GetAt(i), 1, True)
    p.EquipItem(Clothes.GetAt(i), False, True)
    i += 1
  EndWhile
  Form weapon = RG.Item(DefaultWeapon)
  If DefaultWeapon > 0 && weapon && p.GetItemCount(weapon) > 0
    p.EquipItem(weapon, False, True)
  EndIf
  If fresh
    RegisterForSingleUpdate(0.1)
  Else
    AskClassAndBirthsign()
  EndIf
EndEvent

; The player is Cyrus until the race menu asks who he is: a kill move or a mod's camera shows him before that.
; See: docs/commentary/tes4_export_redguard.md#new-character
Function BecomeCyrus(Actor p)
  covered = p.GetRace()
  ChangeRace(p, Cyrus.GetRace())
  ; The player has no tint layers before the race menu, and only the runtime can make them.
  Cyrus.SendModEvent("RGWearTints")
  Int tries = 0
  While Game.GetNumTintMasks() == 0 && tries < 20
    Utility.Wait(0.05)
    tries += 1
  EndWhile
  ActorBase own = p.GetActorBase()
  own.SetWeight(Cyrus.GetWeight())
  own.SetFaceTextureSet(CyrusHead)   ; first: it makes the place the hair color is kept in
  own.SetHairColor(Cyrus.GetHairColor())
  Int i = 0
  While i < 19
    own.SetFaceMorph(Cyrus.GetFaceMorph(i), i)
    i += 1
  EndWhile
  i = 0
  While i < 4
    own.SetFacePreset(Cyrus.GetFacePreset(i), i)
    i += 1
  EndWhile
  i = 0
  While i < Cyrus.GetNumHeadParts()
    p.ChangeHeadPart(Cyrus.GetNthHeadPart(i))
    i += 1
  EndWhile
  Game.SetTintMaskColor(ColorComponent.SetAlpha(CyrusSkin.GetColor(), 255), 6, 0)
  Cyrus.SendModEvent("RGRebuild")
EndFunction

; As the race menu does, the race is made the player's own first: one he is only changed into shows its default head.
; SetRace returns before the change is made, and the change takes the face with it.
Function ChangeRace(Actor p, Race to)
  to.SendModEvent("RGOwnRace")
  p.SetRace(to)
  Int tries = 0
  While p.GetRace() != to && tries < 100
    Utility.Wait(0.05)
    tries += 1
  EndWhile
EndFunction

Event OnUpdate()
  If Landed.GetValueInt() != 1
    RegisterForSingleUpdate(0.1)
    Return
  EndIf
  ; The menu gives a race's skills only as it changes the race: opened on the one SetRace put over the player's, it
  ; leaves him those of the race beneath.
  ChangeRace(Game.GetPlayer(), covered)
  Game.ShowRaceMenu()
  Utility.Wait(0.5)   ; over once the menu closes
  RG.FirstPersonOnly = False
  Game.EnablePlayerControls(False, False, True, False, False, False, False, False)
  If ChargenRequest
    TES4_Chargen.AskOnce(ChargenRequest, 1)
    TES4_Chargen.AskOnce(ChargenRequest, 2)
  Else
    AskClassAndBirthsign()
  EndIf
  Making = False
EndEvent

Function AskClassAndBirthsign()
  SendModEvent("LegacyRuntimeAskChargen", "Redguard.esm", 1.0)
  SendModEvent("LegacyRuntimeAskChargen", "Redguard.esm", 2.0)
EndFunction
