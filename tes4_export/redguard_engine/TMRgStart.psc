ScriptName TMRgStart extends Quest
{Redguard's new game, started by whoever begins it (TESGameSelect moves the player to the start marker first): Cyrus's
starting inventory, ITEM.INI's start_item_list (player_total of each, at least one), with its default_weapon_item (his
sabre) equipped. The opening itself is the START scene's own scripts.}

TMRgState Property RG Auto
Int[] Property StartItems Auto
{Item numbers (ITEM.INI index).}
Int[] Property StartCounts Auto
{How many of each.}
Int Property DefaultWeapon Auto
{The item Cyrus holds (ITEM.INI index; 0 none).}
FormList Property Clothes Auto
{What Cyrus wears.}

Bool given = False

Event OnInit()
  If !IsRunning() || given || !RG || !StartItems
    Return
  EndIf
  given = True
  Actor p = Game.GetPlayer()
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
  SendModEvent("LegacyRuntimeAskChargen", "Redguard.esm", 1.0)
  SendModEvent("LegacyRuntimeAskChargen", "Redguard.esm", 2.0)
EndEvent
