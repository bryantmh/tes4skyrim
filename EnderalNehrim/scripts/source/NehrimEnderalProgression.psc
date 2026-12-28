ScriptName NehrimEnderalProgression extends Quest
{Nehrim played by Enderal's progression.

Nehrim's scripts go on adding to its EP global and spending its learning
points; this quest turns off the levels Nehrim itself would give, hands every
EP gain to Enderal's own handler, and keeps the two games' learning points one
number. Converted script variables are properties, so nothing of Nehrim's is
overridden and Translation.esp needs no version of its own.

See docs/commentary/enderal.md#progression}

; Nehrim's.
GlobalVariable Property EP Auto
GlobalVariable Property EPLevelUp Auto
GlobalVariable Property NehrimPoints Auto
Quest Property PlayerScripts Auto
Quest Property GeneralUpdate Auto
Quest Property Trainers Auto
Actor Property MineTroll Auto
MiscObject Property Journal Auto
; Enderal's.
GlobalVariable Property EnderalPoints Auto
GlobalVariable Property CraftingPoints Auto
GlobalVariable Property EnderalLevel Auto
GlobalVariable Property EXPMult Auto
GlobalVariable Property EXPMultSlope Auto
Keyword Property BookKeyword Auto
; Ours. LevelingOff stays 0; TrainBooks is the MCM's choice, 1 = training books.
GlobalVariable Property LevelingOff Auto
GlobalVariable Property TrainBooks Auto
; One list of books per tier.
FormList Property Books Auto
MiscObject Property StockMark Auto
FormList Property Chests Auto
FormList Property SellLists Auto

; TESGameSelectQuest's id for Nehrim, as TESGS_CurrentGame holds it.
Int Property GAME_NEHRIM = 3 AutoReadOnly
; Above any count of locks or places, so Nehrim's own award for them never pays.
Int Property NEVER = 1000000000 AutoReadOnly
Int Property STOCK_TICKS = 60 AutoReadOnly
Int Property COPIES = 3 AutoReadOnly

Bool bound = false
Bool listsReady = false
Float lastEP
Int lastPoints
Int lastCrafting
Int oddCrafting
Float owedEP
Int stockTick

Event OnInit()
  RegisterForSingleUpdate(1.0)
EndEvent

Event OnUpdate()
  TakeJournal()
  If TurnOffNehrimLeveling()
    If !bound
      bound = true
      lastEP = EP.GetValue()
      lastPoints = NehrimPoints.GetValueInt()
      lastCrafting = CraftingPoints.GetValueInt()
    EndIf
    PassExperience()
    ShareCrafting()
    SharePoints()
    ApplyTraining()
  EndIf
  RegisterForSingleUpdate(0.5)
EndEvent

; Nehrim levels only while StartGlobal is 1, which the mine troll's death sets
; along with a box about the diary; locks and places Enderal already pays for.
Bool Function TurnOffNehrimLeveling()
  NEHRIM_GlobalplayerScript playerScript = PlayerScripts.GetAlias(0) as NEHRIM_GlobalplayerScript
  If playerScript == None
    Return false
  EndIf
  If playerScript.StartGlobal != LevelingOff
    playerScript.StartGlobal = LevelingOff
  EndIf
  NEHRIM_AAGeneralUpdateQuest general = GeneralUpdate as NEHRIM_AAGeneralUpdateQuest
  If general != None && general.lockspicked < NEVER
    general.lockspicked = NEVER
    general.placesfound = NEVER
  EndIf
  NEHRIM_SchattenrufAlptraumTrollScript troll = MineTroll as NEHRIM_SchattenrufAlptraumTrollScript
  If troll != None && troll.Frame >= 0
    troll.Frame = -1
  EndIf
  Return true
EndFunction

; The same share of a level: a tenth of what Nehrim asks for the player's level
; is a tenth of what Enderal asks. The fraction left over is owed to the next.
; Enderal's own menu shows the EP and points, and levels are Enderal's: the journal has nothing left to do.
Function TakeJournal()
  Actor player = Game.GetPlayer()
  Int held = player.GetItemCount(Journal)
  If held > 0
    player.RemoveItem(Journal, held, true)
  EndIf
EndFunction

Function PassExperience()
  Int level = EnderalLevel.GetValueInt()
  Float asks = level * NehrimStep(level)
  EPLevelUp.SetValue(asks)
  Float now = EP.GetValue()
  Float gained = now - lastEP
  lastEP = now
  If gained <= 0.0
    Return
  EndIf
  owedEP += gained / asks * EnderalStep(level)
  Int whole = owedEP as Int
  If whole > 0
    owedEP -= whole
    _00E_EPHandler.GiveEP(whole)
  EndIf
EndFunction

; Nehrim's EPMultiplikator by level (GlobalplayerScript).
Float Function NehrimStep(Int level)
  If level >= 30
    Return 1080.0
  ElseIf level >= 25
    Return 840.0
  ElseIf level >= 20
    Return 740.0
  EndIf
  Return 600.0
EndFunction

; Enderal's EP from this level to the next; its own function counts from zero.
Float Function EnderalStep(Int level)
  Float slope = EXPMultSlope.GetValue()
  Float mult = EXPMult.GetValue()
  Float upTo = _00E_Func_ComputeNeededExp.Run(level, slope, mult)
  If level <= 1
    Return upTo
  EndIf
  Return upTo - _00E_Func_ComputeNeededExp.Run(level - 1, slope, mult)
EndFunction

; Trainers teach crafting for learning points, so with trainers two crafting
; points gained in Nehrim become one learning point: Enderal's 5 and 4 a level
; make Nehrim's own 7. Points earned elsewhere are left alone.
Function ShareCrafting()
  Int now = CraftingPoints.GetValueInt()
  Int gained = now - lastCrafting
  If gained > 0 && TrainBooks.GetValueInt() == 0 && InNehrim()
    oddCrafting += gained
    Int pairs = oddCrafting / 2
    oddCrafting -= pairs * 2
    CraftingPoints.Mod(-2 * pairs)
    EnderalPoints.Mod(pairs)
  EndIf
  lastCrafting = CraftingPoints.GetValueInt()
EndFunction

; Without the start mod Nehrim is the only game here.
Bool Function InNehrim()
  GlobalVariable current = Game.GetFormFromFile(0x00000807, "EnderalGameSelect.esp") as GlobalVariable
  Return current == None || current.GetValueInt() == GAME_NEHRIM
EndFunction

; What Nehrim gave or took since the last look goes to Enderal's points, and
; Nehrim then reads Enderal's.
Function SharePoints()
  Int change = NehrimPoints.GetValueInt() - lastPoints
  If change != 0
    EnderalPoints.Mod(change)
  EndIf
  lastPoints = EnderalPoints.GetValueInt()
  If NehrimPoints.GetValueInt() != lastPoints
    NehrimPoints.SetValueInt(lastPoints)
  EndIf
EndFunction

; Every trainer line belongs to one quest, so stopping it takes them all away.
Function ApplyTraining()
  Bool withBooks = TrainBooks.GetValueInt() != 0
  If withBooks == Trainers.IsRunning()
    If withBooks
      Trainers.Stop()
    Else
      Trainers.Start()
    EndIf
  EndIf
  stockTick -= 1
  If withBooks && stockTick <= 0 && InNehrim()
    stockTick = STOCK_TICKS
    StockBooks()
  EndIf
EndFunction

; A merchant's restock empties the chest, our mark with it, and the books are
; put back. The books' own keyword must be on a merchant's list to be offered.
Function StockBooks()
  Int i = SellLists.GetSize()
  While i > 0 && !listsReady
    i -= 1
    (SellLists.GetAt(i) as FormList).AddForm(BookKeyword)
  EndWhile
  listsReady = true
  i = Chests.GetSize()
  While i > 0
    i -= 1
    ObjectReference chest = Chests.GetAt(i) as ObjectReference
    If chest != None && chest.GetItemCount(StockMark) == 0
      chest.AddItem(StockMark, 1, true)
      Int tier = TiersSold()
      While tier > 0
        tier -= 1
        chest.AddItem(Books.GetAt(tier), COPIES, true)
      EndWhile
    EndIf
  EndWhile
EndFunction

; Apprentice books from the start, then one more tier at levels 10, 20 and 30.
Int Function TiersSold()
  Int tiers = 1 + EnderalLevel.GetValueInt() / 10
  If tiers > Books.GetSize()
    Return Books.GetSize()
  EndIf
  Return tiers
EndFunction
