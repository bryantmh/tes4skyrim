ScriptName TES4_Reticle Hidden
{New Vegas's PlaceAtReticle: a new reference where the center of the screen points.}

; LegacyRuntime writes that point into the reference it is asked about, or leaves it alone when nothing is within
; range. MoveTo then puts the reference in the cell the point is in.
Int Function Place(Form akForm, Float afRange) Global
  Actor player = Game.GetPlayer()
  ObjectReference placed = player.PlaceAtMe(akForm, 1, False, True)
  If !placed
    Return 0
  EndIf
  Float x = placed.X
  Float y = placed.Y
  Float z = placed.Z
  placed.SendModEvent("LegacyRuntimeReticle", "", afRange)
  If placed.X == x && placed.Y == y && placed.Z == z
    placed.Delete()
    Return 0
  EndIf
  placed.MoveTo(player, placed.X - player.X, placed.Y - player.Y, placed.Z - player.Z)
  placed.Enable()
  Return 1
EndFunction
