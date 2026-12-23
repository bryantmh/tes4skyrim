ScriptName TES4_RestTravel extends Quest Hidden
{Moves off-screen travelers to their package location when the player sleeps or waits.
TES4's low process teleports a traveler outside its package radius while the player
rests; Skyrim's low process (an actor not loaded since the game loaded) never moves
one. Each close of the Sleep/Wait Menu moves every listed actor whose 3D is not
loaded and whose current package is a converted Travel.}

FormList Property Travelers Auto
FormList Property TravelPackages Auto

Bool sweeping = False

Event OnInit()
  RegisterForMenu("Sleep/Wait Menu")
EndEvent

Event OnMenuClose(String menuName)
  If sweeping
    Return
  EndIf
  sweeping = True
  Int i = Travelers.GetSize()
  While i > 0
    i -= 1
    Actor traveler = Travelers.GetAt(i) as Actor
    If traveler && !traveler.Is3DLoaded() && TravelPackages.HasForm(traveler.GetCurrentPackage())
      traveler.MoveToPackageLocation()
    EndIf
  EndWhile
  sweeping = False
EndEvent
