ScriptName TES4_Survival extends ReferenceAlias
{Tells Skyrim's Survival Mode about a converted game, on the player's alias: its worlds are warm except where it snows,
its planes of Oblivion are Oblivion, and its fires give heat. Does nothing without Survival Mode.
See docs/commentary/tes5_import_weather.md#survival-mode}

; The plugin's own; a list with no members stays None.
FormList Property Worlds Auto
FormList Property OblivionWorlds Auto
FormList Property Fires Auto
; Weathers classed as snow that drop none.
FormList Property FakeSnow Auto
; 1 in a region whose weather can be snow.
GlobalVariable Property Snow Auto

; Survival Mode's Survival_InteriorAreas: worlds it treats as indoors, with no cold of their own.
FormList warmAreas
; Its Survival_AshWeather: weathers of the snow class that are not snow.
FormList ashWeather

Event OnInit()
  Connect()
EndEvent

Event OnPlayerLoadGame()
  Connect()
EndEvent

Function Connect()
  String survival = "ccqdrsse001-survivalmode.esl"
  warmAreas = None
  If Game.GetModByName(survival) == 255 && Game.GetLightModByName(survival) == 65535
    Return
  EndIf
  warmAreas = Game.GetFormFromFile(0x92F, survival) as FormList
  ashWeather = Game.GetFormFromFile(0x8A8, survival) as FormList
  AddAll(FakeSnow, ashWeather)
  AddAll(OblivionWorlds, Game.GetFormFromFile(0x92E, survival) as FormList)
  AddAll(Fires, Game.GetFormFromFile(0x8AA, survival) as FormList)
  If warmAreas && Worlds
    RegisterForSingleUpdate(1)
  EndIf
EndFunction

Function AddAll(FormList akFrom, FormList akTo)
  If !akFrom || !akTo
    Return
  EndIf
  Int i = akFrom.GetSize()
  While i > 0
    i -= 1
    Form one = akFrom.GetAt(i)
    If !akTo.HasForm(one)
      akTo.AddForm(one)
    EndIf
  EndWhile
EndFunction

; Survival Mode reads the place every few seconds too.
Event OnUpdate()
  WorldSpace here = Game.GetPlayer().GetWorldSpace()
  If here && Worlds.HasForm(here)
    Bool warm = !Snows()
    If warm && !warmAreas.HasForm(here)
      warmAreas.AddForm(here)
    ElseIf !warm && warmAreas.HasForm(here)
      warmAreas.RemoveAddedForm(here)
    EndIf
  EndIf
  RegisterForSingleUpdate(5)
EndEvent

; Is the player where it can snow, or is it snowing now?
Bool Function Snows()
  If Snow.GetValueInt() == 1
    Return True
  EndIf
  Weather now = Weather.GetCurrentWeather()
  Return now && now.GetClassification() == 3 && !(ashWeather && ashWeather.HasForm(now))
EndFunction
