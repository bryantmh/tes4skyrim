ScriptName TMRgStart extends Quest
{Redguard's new game, started by whoever begins it (TESGameSelect moves the player to the start marker first): Cyrus's
starting inventory, ITEM.INI's player_total of each item. The opening itself is the START scene's own scripts.}

TMRgState Property RG Auto
Int[] Property StartItems Auto
{Item numbers (ITEM.INI index).}
Int[] Property StartCounts Auto
{How many of each.}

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
EndEvent
