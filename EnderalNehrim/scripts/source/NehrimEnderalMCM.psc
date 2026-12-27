ScriptName NehrimEnderalMCM extends SKI_ConfigBase
{The MCM page of Nehrim in Enderal: how skills are trained.

See docs/commentary/enderal.md#training}

; 0 = Nehrim's trainers, 1 = Enderal's training books.
GlobalVariable Property TrainBooks Auto

Int trainingId

Event OnConfigInit()
  ModName = "Nehrim"
EndEvent

Event OnPageReset(String a_page)
  SetCursorFillMode(TOP_TO_BOTTOM)
  AddHeaderOption("Progression")
  trainingId = AddTextOption("Learn skills from", TrainingName())
EndEvent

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
  EndIf
EndEvent

Event OnOptionHighlight(Int a_option)
  If a_option == trainingId
    SetInfoText("Trainers: Nehrim's own trainers teach for learning points and gold, crafts included. " + \
                "Training books: merchants sell Enderal's books, which use learning and crafting points, and the trainers stop teaching.")
  EndIf
EndEvent
