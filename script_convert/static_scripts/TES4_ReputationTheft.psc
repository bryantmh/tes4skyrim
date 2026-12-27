ScriptName TES4_ReputationTheft extends Quest
{A theft or a trespass someone saw, as infamy with the factions it was done to.
See docs/commentary/tes5_import_reputation_falloutnv.md#rules}

; The factions that track crime, and at the same place each one's reputation.
Faction[] Property Factions Auto
TES4_Reputation[] Property Reputations Auto

; Crimes 0 to 2 are theft, pickpocketing and trespass; a killing has its own quest.
Event OnStoryCrimeGold(ObjectReference akVictim, ObjectReference akCriminal, Form akFaction, Int aiGoldAmount, Int aiCrime)
  If akCriminal == Game.GetPlayer() && aiCrime >= 0 && aiCrime <= 2 && akVictim
    If akVictim as Actor
      TES4_ReputationKill.Tell(akVictim as Actor, Factions, Reputations, False)
    ElseIf akVictim.GetFactionOwner()
      Int owner = Factions.Find(akVictim.GetFactionOwner())
      If owner >= 0
        Reputations[owner].Commit(False)
      EndIf
    EndIf
  EndIf
  Stop()
EndEvent
