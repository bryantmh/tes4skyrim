# New Vegas reputation (faction standing)

**Code:** `tes5_import/actors/reputation_falloutnv.py` (records, crimes, sidecar rows),
`base/conditions_falloutnv.py` (conditions), `script_convert/commands_falloutnv.py` (commands),
`script_convert/static_scripts/TES4_Reputation.psc`, `TES4_ReputationKill.psc`,
`TES4_ReputationTheft.psc`; shown by the side panel's Factions page.

Until 2026-12-26 every reputation condition was dropped and every command did nothing, so a line
meant for a player the NCR hates and one for a player it idolizes were equally open.

## <a id="rules"></a>Fallout's rules

From the New Vegas decomp (`tesreputation.cpp`, `staging/blk_00600000_od.cpp`). A REPU record is a
faction's name and a maximum (10 for the White Glove Society, 100 for the Legion). The player has
two values with each, fame (type 1) and infamy (type 0), from 0 to that maximum.

- **Rank** of either value: its part of the maximum against `fReputationThresholdOne` 0.15, `Two` 0.5
  and `Three` 1.0.
- **`AddReputation`/`RemoveReputation rep type level`**: level 1 to 5 is worth `fReputationBump` VeryMinor
  1, Minor 2, Average 4, Major 7, VeryMajor 12; any other level does nothing. A notice names the faction
  and "Fame Gained!", "Fame Reduced", "Infamy Gained!" or "Infamy Reduced" (FalloutNV.esm's texts).
- **`SetReputation rep type value`** stores the value as it is, with no notice.
- **A new rank** shows the faction's title (a 4 x 4 table of fame and infamy, "Neutral" to "Wild Child")
  with a line about it, and plays `UIRepGood` or `UIRepBad`; it waits for the end of a fight or a talk.
- **`GetReputation`** is the raw value; **`GetReputationThreshold rep mode`** answers from the two ranks
  for mode 0 (mixed), 1 (good) and 2 (bad): 1 when nobody knows the player, else 2 to 6 for the side that
  fits, 0 for one that does not.
- **Crimes** count against each Track Crime faction of the victim that has a reputation (FACT `WMI1`):
  a murder someone reported 30 infamy (`fReputationMajorCrimeNeg`), a theft, a trespass or a killing in a
  fight that another enemy sees 2 (`fReputationMinorCrimeNeg`). An assault costs nothing by itself
  (`AttackAlarm` passes `bModRep` 0).

## <a id="design"></a>What it becomes

Each REPU is a running quest `TES4<EditorID>` with the script `TES4_Reputation`, over five globals:
`...Infamy`, `...Fame`, and `...Mixed`, `...Good`, `...Bad` for the three threshold questions. The
script settles the last three whenever a value changes, so a condition is one `GetGlobalValue`:
`GetReputation` (573) reads fame or infamy by its second parameter, `GetReputationThreshold` (575) one of
the three. Commands call the script (`TES4RepNVNCR.Add(1, 3)`).

Crimes use Skyrim's Story Manager, as the Thieves Guild's own kill monitors do: `TES4ReputationKill`
starts on the Kill Actor event (killer: the player or a teammate), `TES4ReputationTheft` on Crime Gold.
Crime Gold is sent 30 s after the crime (`fKillWitnessesTimerSetting`; 1.6.1170 0x7a2b40), and not at all when every
witness died in that time. For a stolen thing its victim is the thing itself (measured 2026-12-27, two thefts: 4 infamy).
Both nodes sit first under Skyrim's event node and share the event, so no other quest loses it. The kill
quest's optional alias `Witness` looks for a living enemy near who sees the player.

`GetReputationPct` (574) is used by no condition or script of the game and stays dropped.
