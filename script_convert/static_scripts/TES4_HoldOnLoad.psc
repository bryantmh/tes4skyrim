ScriptName TES4_HoldOnLoad extends defaultDisableHavokOnLoad
{Vanilla's hold-on-load, plus the return to the editor pose: Havok moves a
dynamic body in the moments before OnLoad keyframes it, so a hanging item
would freeze below its hook. Hit or grab still release it (the parent).
See docs/commentary/asset_convert_armor.md#morrowind-held-lights}

Event OnCellAttach()
  HoldInPlace()
EndEvent

Event OnLoad()
  HoldInPlace()
EndEvent

Function HoldInPlace()
  if !beenSimmed && Is3DLoaded()
    SetMotionType(Motion_Keyframed, true)
    MoveToMyEditorLocation()
  endif
EndFunction
