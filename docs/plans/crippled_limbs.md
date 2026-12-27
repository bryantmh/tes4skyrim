# Crippled limbs in LegacyRuntime

Status: PLAN

Limb damage, its penalties, its healing and a place to see it, as one system for every converted game and Skyrim.
Dismemberment already tracks limb damage per actor ([rule](../commentary/asset_convert_falloutnv.md#dismemberment)),
but only decides from it whether a dead body loses the limb. Nothing cripples anyone, and every item, spell and script
that touches a limb does nothing.

## The main choice: the engine's own values are the store

Skyrim still registers Fallout's seven limb conditions, actor values 46 to 52, in Fallout's order (25 to 31).
Measured 2026-12-26 on 1.6.1170, on the player:

- each starts at 100, takes `damageav`, gives it back with `restoreav`, and does not heal by itself;
- the damage is in the save and comes back with it;
- with all seven at 0 the player still jumps as high (66 to 71 units, 73 when whole).

So the limb damage moves out of our own table and into those values. Conditions already read them, spells and potions
can act on them as ordinary value effects, and scripts use the ordinary functions. We save nothing of our own.

The rule "[no effect parks its state on a vanilla actor value](../commentary/tes5_import_magic.md)" stays: it is about
unrelated effects (Levitate) that read the 100 as "on". Here the value means what its name says.

## What Fallout does, and where each part goes

| Fallout (from the decomp and the records) | Here |
|---|---|
| A hit takes limb damage = damage / (part's health % x base health) x 100, times the weapon's limb multiplier; a blast hits the 2 nearest parts | Already computed in `sever.cpp` `PlanHit`; write it to the value |
| A limb at 0 is crippled | One place watches a value cross 0, either way, and applies or lifts the penalty |
| One leg: speed x 0.85. Both: x 0.75 and no running (both numbers are in the ESM) | SpeedMult, and running disabled |
| Arm: melee and unarmed damage falls with the average of both arms (right arm alone for some weapon types); thrown weapons are less accurate | The damage step in `hit_hook.cpp`; thrown weapons in `thrown.cpp` |
| Head: Perception penalty, and now and then a blurred screen, a ringing sound and a stagger | The converted `PlayerConcussed` ability already carries the penalty and its condition; the runtime plays the episode |
| Robot's brain: frenzy | Aggression, for as long as it is crippled |
| `IgnoreCrippledLimbs` cancels the penalties, not the damage | A faction rank the watcher checks, as other missing values have |
| Player crippled: a HUD figure and a cry. Player cripples someone: "<name> <limb> crippled" | A notice each; the figure is step 5 |
| Doctor's Bag, Hydra and the restore and damage effects: 12 effects in each game | Convert as value effects on 46 to 52 |
| Stimpak on a limb (not in Hardcore), chosen on the status screen | The limb screen, step 5 |
| About 260 script commands on limb conditions | Point them at the real values |

## One system, not a Fallout feature

- **Who:** every actor whose body has a Fallout part list, which already includes the people of every game. A creature
  with no part list has no limbs to cripple, as it has none to lose.
- **What hurts a limb:** every weapon hit, not only Fallout's guns. Weapons with no limb multiplier use 1.
- **Healing where no game supplies limb medicine:** a full sleep heals every limb, and healing magic or a potion
  used at full health goes to the worst limb. The second half is our choice; Fallout has no equivalent.
- **Medicine:** the skill from [More Perks](more_perks.md) scales limb healing, as it does in Fallout.
- **Settings:** its own `[Limbs] Enabled`, separate from `[Dismemberment]`, live from the MCM like the rest. Off means no
  new damage, and every limb reads whole. With no value in the ini it is on when a converted Fallout game is
  installed, as dismemberment is. Dismemberment reads the same values, and works with limbs off by the
  current rule.

## Code

- `limbs.h/.cpp`: read, damage and heal a limb, the crossing at 0, and the penalties. The part list, `BonePick` and
  `PlanHit` move here from `sever.cpp`, which becomes a customer.
- `limb_screen.cpp`: the panel in the redesigned stats menu.
- `sever.cpp` loses its limb table. It still reads the old save record once and adds it to the values.
- Converter: the 12 effects, the script commands, and nothing new for conditions.

## Order

Each step is usable alone and is shown in game before the next.

1. **Store.** Damage goes to the values; dismemberment decides from them. Nothing visible changes. Proof: the same cuts
   as today, and an old save keeps its damage.
2. **Healing.** Effects, scripts and sleep. This comes before the penalties, so nobody can be crippled with no cure.
3. **Legs and arms.** Proof: walking speed at 0, 1 and 2 crippled legs beside New Vegas; melee damage per arm.
4. **Head and brain,** with the notices.
5. **The screen.** Seven bars and the healing items carried, on a panel to the right of the redesigned stats menu
   ([More Perks](more_perks.md)), once that redesign is done. The same place can hold Fallout's other features.
6. **Every weapon and every game.**

## Still to read before the step that needs it

- The two arm damage numbers (`fDamageArmConditionBase` and `Mult`): in neither ESM, so from the exe's defaults (step 3).
- How often a concussion strikes and how long it lasts (step 4).
- `fCombatPlayerLimbDamageMult` = 0.5 is in both ESMs, but its use was not found in the decomp. If the player's limbs
  take half damage, step 1 needs it.
- Everything above was measured on 1.6.1170 only. Values 46 to 52 need the same check on 1.5.97 and VR (step 1).

## Risks

- **Difficulty.** Skyrim fights are longer and at arm's length, so limbs will be hit far more often than in Fallout.
  Step 6 comes last for this reason, and the rate may need a multiplier.
- **Other mods.** Some may already use values 46 to 52. A mod that drains one would cripple a limb.
- **Companions.** Fallout's are healed by the player. Here they heal when the player sleeps.
