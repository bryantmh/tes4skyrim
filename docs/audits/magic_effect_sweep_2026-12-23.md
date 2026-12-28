# Magic effect sweep, 2026-12-23

**Tools:** `python -m tools.live.spell_plan <plugin> --out plan.json`, then
`python -m tools.live.spell_sweep run|sheet`. One row per distinct source effect, delivery and set of visuals. The
player casts each at an unhurt bandit, or on themselves, on the test arena. The sweep reads whether the effect took
hold and what health, magicka and stamina did, and takes a still of the hand, the missile and the target.

| Game | Effects cast | Took hold as a lasting effect |
|---|---|---|
| Oblivion | 311 | 247 |
| Nehrim | 267 | 207 |
| Morrowind, Tribunal, Bloodmoon | 306 | 266 |
| Arktwend | 305 | 266 |
| FalloutNV | 214 | 163 |
| Fallout3 | 92 | 63 |
| Redguard | 12 | 10 |

The rest end at once (damage, restore, cures) or do nothing to a living, unlocked bandit. Every still was read: no
missing, purple or misplaced art except the Fallout flames below.

## Fixed

| What was wrong | Reach | Fix |
|---|---|---|
| Calm, Charm, Frenzy, Demoralize, Rally and Turn Undead named no actor value, so they drained health and killed the target | all TES games | [influence effects](../commentary/tes5_import_magic.md#influence) |
| Command Creature and Command Humanoid did nothing | all TES games | [command](../commentary/tes5_import_magic.md#command) |
| A value effect that names no value moved health: Disintegrate took 100 to 148 | Morrowind | [no actor value](../commentary/tes5_import_magic.md#no-actor-value) |
| Self parts of a mixed spell or strike enchantment landed on the target | 64 of 138 Morrowind weapon enchantments have one | [self half](../commentary/tes5_import_magic.md#self-half) |
| Chems healed instead of raising what they name | 172 FalloutNV effects | [Fallout values](../commentary/tes5_import_magic.md#fallout-values) |
| Flames drew their whole 4 by 2 sprite sheet on every particle | 63 Fallout shaders | [shader tail](../commentary/tes5_import_magic.md#effect-shader-tail) |
| Open and Lock never worked, and Dispel had a strength of 1 | 73 effect slots in Oblivion, 60 Nehrim, 44 Arktwend, 35 Morrowind, 3 Tribunal | [open and lock](../commentary/tes5_import_magic.md#open-and-lock) |
| Reanimate raised nobody: the Staff of Worms, Risen Flesh | 3 items in Oblivion, 1 in Nehrim | [reanimate](../commentary/tes5_import_magic.md#reanimate) |
| Fire, Frost and Lightning Shield did nothing | Morrowind, Arktwend | [elemental shields](../commentary/tes5_import_magic.md#elemental-shields) |
| Feather lowered carry weight and Burden raised it | 177 records in Oblivion and Nehrim | [value direction](../commentary/tes5_import_magic.md#value-direction) |
| Silence and Stunted Magicka did nothing | 100 records in Oblivion and Nehrim name Silence, 13 Stunted Magicka; Morrowind's too | [value direction](../commentary/tes5_import_magic.md#value-direction) |
| Vampirism gave up to 100 health (Oblivion); Sun Damage healed vampires and Blind did the reverse (Morrowind) | their vampire abilities, every Blind effect | [value direction](../commentary/tes5_import_magic.md#value-direction) |
| Spell Absorption was magic resistance, Reflect Damage was armor | Oblivion, Nehrim | [value direction](../commentary/tes5_import_magic.md#value-direction) |
| Shield, Feather, Burden and the elemental shields added up on every recast | all TES games | [recast](../commentary/tes5_import_magic.md#recast) |

Everything from Open and Lock down was not caught by the sweep itself. It had set the instant effects aside as
"nothing to read", and it asked only whether a lasting effect took hold, not which way it moved its value. They were
found by testing what each spell is for: a locked chest, a running spell, a corpse, a disease, an undead. Cure
Disease, Cure Paralysis and Turn Undead passed that test.

## As authored, or as Skyrim does it

- Drain and Fortify with an authored duration of 0 change nothing, as in the source.
- The shock hand glow is green in Oblivion and Nehrim: it is their own art.
- A touch spell the player casts reaches as far as Skyrim's crosshair does, about 120 units in third person and 180 in
  first. An actor's touch flies the source game's distance.
- A bolt that misses gives its caster no Self part, because Skyrim runs that part when the bolt lands.
- Health changes by Fallout script effects (Well Rested, explosions, shock weapons) are authored.
- Morrowind's Dispel is a percent chance; Skyrim compares strength with cost.
- Skyrim works out the cost of an auto-calculated spell with its own formula, so a Dispel of a given strength ends
  somewhat dearer spells than it did in Oblivion.
- Fortify Magicka Multiplier adds its number as points of magicka: Skyrim has no Intelligence to multiply.
- Nehrim's own effect codes `BA01` to `BA10` and `DISE` are on no castable item, apart from `BA10` and `DUMY` on two
  hidden level-up abilities. There is nothing to cast.
