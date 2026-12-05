ScriptName TES4_RadiationBurst extends ObjectReference Hidden
{The object a FO3/FNV explosion with radiation places. It tells LegacyRuntime
the blast's radiation (the mod event TES4RadiationBurst, "level|dissipation|radius")
and removes itself once that radiation has died away; the runtime measures the
burst from this object's position, its level falling to nothing over Dissipation.
See docs/commentary/tes_runtime_radiation.md#explosions}

Float Property Level Auto
Float Property Dissipation Auto
Float Property Radius Auto

Event OnInit()
  SendModEvent("TES4RadiationBurst", Level + "|" + Dissipation + "|" + Radius)
  RegisterForSingleUpdate(Dissipation)
EndEvent

Event OnUpdate()
  Disable()
  Delete()
EndEvent
