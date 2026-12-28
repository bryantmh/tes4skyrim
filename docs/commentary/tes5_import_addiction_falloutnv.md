# Fallout addiction (Fallout 3, New Vegas)

**Code:** `tes5_import/record_types/addiction_falloutnv.py`, `tes4_export/record_types/falloutnv.py`
(`_emit_alch_deltas`),
`script_convert/static_scripts/TES4_Addiction.psc`, `TES4_ChemTaker.psc`.

## Rules

Fallout's rules, from `MagicTarget::CheckAddiction` (FalloutNV.exe 0x00824e70):

- An ingestible names its withdrawal (an actor effect of type 10, Addiction) and an addiction chance.
- A chem with the engine's Usage Monitor effect (Jet: magnitude 30 for 108,000 s) builds up. Every dose adds its
  magnitude and starts the time again. Up to `fAddictionUsageMonitorThreshold` (70) nothing can happen; above it the
  chance is (usage - 70) / 100. So the third Jet has a 20% chance, the fourth 50%, the fifth 80%.
- A drink without the monitor (whiskey) uses its own chance at every glass: 10%.
- Perk entry points Modify Addiction Chance and Duration change it.
- An addicted player who takes the chem again feels nothing of the withdrawal while the chem lasts; it comes back after.
- Nothing cures an addiction but `RemoveSpell` in a script: a doctor, or Fixer for its own time.

## Why not the engine's own check

Skyrim's engine still has `MagicTarget::CheckAddiction` (SkyrimSE 1.6.1170 0x5c3c00, run when a potion is taken), and a
potion's ENIT still names an addiction and a chance. It was tried in game on 2026-12-27 and does half the work:

- It never creates the Usage Monitor effect (the pointer at 0x20f6328 stays 0), so a chem that names it loses the
  effect at load and rolls its flat chance at every dose, the first one too: 14 rounds of Jet addicted at dose 1 three
  times and not within 8 doses three times.
- A withdrawal of type 10 keeps running while the chem lasts: nothing sets the Inactive flag on its effects.
- The message and its sound are gone, and `HasSpell` does not see such a withdrawal.

So ENIT names nothing, which keeps the engine from rolling as well.

## Records

- **SPEL** of type 10 becomes an Ability, so `RemoveSpell` cures it and dispelling does not. (As type 0 it was a spell
  the player could cast.) Each of its effects is off while `TES4Holds<withdrawal>` is on the player, and it carries
  `TES4Withdrawn`, by which the runtime puts the withdrawal face on the Vault Boy.
- **ALCH** with a withdrawal gets one hidden effect, `TES4Holds<withdrawal>`, as long as the chem's longest effect.
- **QUST** `TES4Addiction` (one per plugin, for its own chems) carries `TES4_Addiction`, which rolls and keeps what each
  chem's doses add up to. Its alias is the player, and `TES4_ChemTaker` on it hears every item used
  (`OnObjectEquipped`). An effect on the chem was tried first: several doses taken in one menu start it once.
- The 108,000 s are seconds of play, so they are turned into days with `TimeScale`.
- Only the player is rolled for. Fallout rolls for any actor, whose withdrawal nothing shows.
- **Notice:** "You have become addicted to Jet.", `UIHealthChemsAddicted`, the flash `BloodISFXd`, and 1 more in
  `TES4TimesAddicted`, which `GetPCMiscStat "Times Addicted"` reads (the addiction tutorial waits for it).

The perk entry points above are not read; `TES4_Addiction` halves the odds itself for whoever has Chem Resistant
(More Perks, Medicine).
