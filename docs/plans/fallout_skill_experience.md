# Fallout skill experience from Fallout's own experience awards

**Status: PLAN, unimplemented; on hold at the user's request (2026-11-29).** What ships today is in
[tes_runtime_custom_skills.md](../commentary/tes_runtime_custom_skills.md#which-skill-which-game-which-numbers).

## The problem

The custom skills Guns, Explosives and Science train by use with numbers borrowed
from Skyrim skills, not from Fallout. Guns pays Archery's rule (base damage × 9.3
per hit), and Archery assumes a bow firing about once every 1.5–2 s. Upper bound
(every shot hits, at the authored `ShotsPerSec`): the median semi-automatic earns 399
points per second of fire in Fallout 3 and 612 in New Vegas. The median automatic
earns 930 and 1,451. A Skyrim Daedric bow earns about 110. Explosives (per blast, at
Destruction's rate) and Science (Skyrim's lockpicking values per hack) are also
Skyrim numbers.

## The idea

Fallout 3 and New Vegas have no use-based skill training. They do award character
experience for actions, all authored as game settings (identical in both games):

| Action | Fallout's experience | Skill it would train |
|---|---|---|
| Kill with a gun | `iXPRewardKillOpponent{VeryEasy,Easy,Average,Hard,VeryHard}` 1/5/10/25/50 | Guns |
| Kill with an explosive | the same table | Explosives |
| Disarm a mine | `iMineDisarmExperience` 5 | Explosives |
| Hack a terminal | `iXPRewardHackComputer{VeryEasy..VeryHard}` 20/30/40/50/60 | Science |

The kill difficulty comes from the victim's level against the player's
(`iXPLevelKillNPC*`, `iXPLevelKillCreature*`). Fallout turns experience into skill
points at level-up (`iLevelUpSkillPointsBase` 11, plus an Intelligence term; `iXPBumpBase`
150 plus a base per level). That gives an authored skill-points-per-experience
rate at the player's level. Each action would pay that share into the skill it used.
Payment per kill, not per bullet, removes the fire-rate problem.

## Open questions

- **Where the points go.** In Fallout the player spreads level-up points over 13
  skills. Putting each action's whole share into the skill used trains faster than
  Fallout by up to that factor; dividing it keeps Fallout's overall pace. Proposed:
  the whole share into the skill used.
- **Not yet read from the decomp:** the base experience per level (not an exported
  game setting) and each game's Intelligence term in the skill-point formula. Take both
  from `references/fnv_decomp`, not from memory.
- **Unarmored** is Morrowind's skill and trains by use in Morrowind itself. Move it
  onto Morrowind's authored use values the same way.
