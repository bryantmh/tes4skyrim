ScriptName NehrimEnderalMCM extends SKI_ConfigBase
{The MCM page of Nehrim in Enderal: how skills are trained, and which world map is shown.

See docs/commentary/enderal.md#training and #world-map}

; 0 = Nehrim's trainers, 1 = Enderal's training books.
GlobalVariable Property TrainBooks Auto

Int trainingId
Int mapId

Event OnConfigInit()
  ModName = "Nehrim"
EndEvent

Event OnPageReset(String a_page)
  SetCursorFillMode(TOP_TO_BOTTOM)
  AddHeaderOption("Progression")
  trainingId = AddTextOption("Learn skills from", TrainingName())
  AddHeaderOption("World map")
  mapId = AddTextOption("Show the map as", MapName())
EndEvent

; 0 = the painted map, 1 = the 3D map of the land. Not a property: a save made before it had one would leave it empty.
GlobalVariable Function LandMap()
  Return Game.GetFormFromFile(0x0000080C, "NehrimEnderalProgression.esp") as GlobalVariable
EndFunction

String Function MapName()
  If LandMap().GetValueInt() != 0
    Return "3D land"
  EndIf
  Return "Painting"
EndFunction

String Function TrainingName()
  If TrainBooks.GetValueInt() != 0
    Return "Training books"
  EndIf
  Return "Trainers"
EndFunction

Event OnOptionSelect(Int a_option)
  If a_option == trainingId
    TrainBooks.SetValueInt(1 - TrainBooks.GetValueInt())
    SetTextOptionValue(a_option, TrainingName())
  ElseIf a_option == mapId
    LandMap().SetValueInt(1 - LandMap().GetValueInt())
    SetTextOptionValue(a_option, MapName())
  EndIf
EndEvent

Event OnOptionHighlight(Int a_option)
  If a_option == trainingId
    SetInfoText("Trainers: Nehrim's own trainers teach for learning points and gold, crafts included. " + \
                "Training books: merchants sell Enderal's books, which use learning and crafting points, and the trainers stop teaching.")
  ElseIf a_option == mapId
    SetInfoText("Painting: Nehrim's painted map, seen from above like Enderal's. " +                 "3D land: the land itself, as on Skyrim's map.")
  EndIf
EndEvent
