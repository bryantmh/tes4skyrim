ScriptName TES4_ReputationKill extends Quest
{A killing by the player or a follower, as infamy with the victim's factions.
See docs/commentary/tes5_import_reputation_falloutnv.md#rules}

; The factions that track crime, and at the same place each one's reputation.
Faction[] Property Factions Auto
TES4_Reputation[] Property Reputations Auto

; A reported murder is a major crime; a killing another enemy sees is a minor one.
Event OnStoryKillActor(ObjectReference akVictim, ObjectReference akKiller, Location akLocation, Int aiCrimeStatus, Int aiRelationshipRank)
  Bool reported = aiCrimeStatus == 2
  If reported || (GetAlias(0) as ReferenceAlias).GetReference()
    Tell(akVictim as Actor, Factions, Reputations, reported)
  EndIf
  Stop()
EndEvent

Function Tell(Actor akVictim, Faction[] akFactions, TES4_Reputation[] akReputations, Bool abMajor) Global
  If !akVictim
    Return
  EndIf
  Int i = akFactions.Length
  While i > 0
    i -= 1
    If akVictim.IsInFaction(akFactions[i])
      akReputations[i].Commit(abMajor)
    EndIf
  EndWhile
EndFunction
