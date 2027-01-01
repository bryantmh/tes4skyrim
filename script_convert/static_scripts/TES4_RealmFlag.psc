ScriptName TES4_RealmFlag extends ReferenceAlias
{DEPRECATED, for saves made before 2027: rewrites the old mark of a player who is behind a SetPlayerInSEWorld border, once.
See docs/commentary/tes5_import_conditions.md#player-in-se-world}

FormList Property TES4CrimeFactions Auto

Event OnInit()
  TES4Polyfill.CrimeRealm(TES4CrimeFactions)
EndEvent
