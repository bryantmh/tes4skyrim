# Plan — Redguard remodel priorities
**Status: IN PROGRESS.** A ranked list of Redguard models worth remodeling, plus the ones a vanilla Skyrim mesh should replace instead. Entries 1-4 and three boats of entry 15 (`boat3up`, `boat4up`, `boat5`) are done ([what is in the overhaul](../commentary/assets_redguard_visual_overhaul.md#contents)). Entries 5 and 6 (serpent, N'Gasta's statue) are skipped for now: they suit skinned, animated creatures better. Nothing is swapped yet.

Measured 2026-12-16 from `export/Redguard.esm`.

## How the list was built

- **Usage:** every placed reference in `REFR.txt` counted against the model of its base record (STAT, ACTI,
  DOOR, LIGH, MISC, WEAP, BOOK, ALCH, KEYM). One model name can appear in several scene folders
  (`palace00/piclm000`, `catacomb/piclm000`, `sunset/piclm000`); one remodel covers every copy, so their
  counts are added. Size comes from `mesh_bounds_cache.json` (largest bounding-box side, in game units).
- **Benefit:** a judgment of how much a better model shows in play: size, how close the player gets, and how
  much it stands out (a statue gains far more than a crate). Most identities are inferred from filenames and
  placement, not from viewing the models.
- **Families:** a model is listed only together with the variants it would otherwise sit beside at old quality.
  Variants were found by filename (`ncgrav01`–`08`) and by placement (models within 150 units of the listed one
  at least a third of the time: `torchh01` sits with `torch01` 27 of 27 times). Pieces of one structure
  (the dwarven statue's arms and sword, a building kit's walls) are one entry.

## The census

| | Count |
|---|---|
| Placed objects with a model | 6,122 (3,033 exterior, 3,089 interior) |
| Distinct model names | 1,560 (1,858 counting scene-folder copies) |

Exterior cells: `RGISLAND*`, `RGNECRISLE*`, `RGEXTPALAC*`, `RGSTART*`; everything else is an interior.

## Remodel list, in order

| # | Entry | Models | Uses |
|---|---|---|---|
| 1 | Palms: `palmtr01`–`04` | 4 | 444 |
| 2 | Plants: `plant000`–`004` | 5 | 426 |
| 3 | Hunding statue at the harbor: `hunding`, `hundwl01` (2,672 units) | 2 | 2 |
| 4 | Swamp rope bridge: `ncplak01` (plank), `ncpole01`, `nc_ropek`, `nc_rope` | 4 | 268 |
| 5 | Serpent: `x_serpnt` (3,901 units, the largest exterior prop), `serpa001` | 2 | 2 |
| 6 | N'Gasta's island statue: `ncstatue`, `ncsthead` | 2 | 2 |
| 7 | Swamp trees: `nctree1`, `nctree02`, `nctree03` | 3 | 86 |
| 8 | Airship: `dr_dirig` (3,468 units) | 1 | 3 |
| 9 | Arkay statue (by name): `arkay` | 1 | 1 |
| 10 | Palace columns: `piclm000`–`007` | 8 | 121 |
| 11 | Dwarven statue: `dr_statu` with its arms and sword `dr_rtaro`, `dr_lfari`, `dr_lfaro`, `dr_swor1` | 5 | 16 |
| 12 | Temple exterior: `temple` | 1 | 1 |
| 13 | Catacomb pillars: `ctpill01`–`07`, `ctpill51`, `ctpillb1`/`b3`, `ctpillf1`–`f3`, `ctpillg1`/`g2` | 15 | 141 |
| 14 | Caverns statue: `cv_stau1`/`2`, `cv_stad1`/`2` | 4 | 4 |
| 15 | Boats: `boat1`, `boat1upr`, `boat2`, `boat2up`, `boat3up`, `boat4up`, `boat5` | 7 | 10 |
| 16 | Giant fish: `megafish` (2,677 units) | 1 | 1 |
| 17 | Swamp horns: `nchorn1`, `nchorn2` | 2 | 43 |
| 18 | Hanging shop signs: `signhg01`, `signhg02` | 2 | 34 |
| 19 | Sculptures: `ncsculp1`–`3` | 3 | 3 |
| 20 | Fountains: `jc_fount`, `ncfount1` | 2 | 2 |
| 21 | Lighthouse kit: `lh_ext1`, `lh_bld1`–`4`, `lh_wall1`–`4`, `lh_dock`, `lh_dockp`, `lh_door`, `lh_leki`, `lh_levr`, `lh_mirr`, `lh_mstan`, `lh_pole`, `lh_pyre`, `lh_shrin`, `lh_shut` | 20 | 28 |
| 22 | Observatory exterior kit: `ob_ext00`–`13` | 14 | 25 |
| 23 | Town gate kit: `twngate1`–`9` | 9 | 27 |
| 24 | Tavern exterior: `tavern` | 1 | 1 |
| 25 | Door knocker: `dolphin` | 1 | 27 |
| 26 | Palace lights: `pilight0`–`2` | 3 | 36 |
| 27 | Bell: `bell` | 1 | 2 |
| 28 | Bats: `bat` | 1 | 76 |

The catacomb pillars (15 designs) and the three building kits are placed lower than their use alone would put
them because of the work they take; if the list must shrink, they go first (58 models, about 200 uses).

## Replaced by vanilla Skyrim instead

Each replacement was confirmed present in the vanilla meshes. The swap mechanism is
[vanilla_swaps.md](vanilla_swaps.md).

| Redguard models | Vanilla replacement | Uses |
|---|---|---|
| `barrel`, `tv_barrl` | `clutter\barrel01`, `barrel02` | 77 |
| `mkcrate1` | `clutter\common\commoncrate01`/`02`, `cratesmall01` | 94 |
| `basket01`, `basket02` | `clutter\basket01`–`03` | 42 |
| `torch01`, `torchh01`, `torch` | `clutter\common\torchsconce01`, `removabletorch01` | 106 |
| `lantern1`–`5`, `lanthol1` | `clutter\common\candlelantern01` | 141 |
| `xhealth`, `xmoney`, `xstrenth`, `xironsk` | `clutter\potions\potionhealth*` and other potions, `clutter\coin01` | 238 |
| `ncgrav01`–`08` | `clutter\tombstones\tombstone01`–`03`, Riften, Solitude and Windhelm gravestones | 134 |
| `nfara001`, `deadnfar` (the catacomb dragon) | Skyrim's dragon and its dead skeleton | 2 |

`lantern5` is 207 units, much larger than the candle lantern; check it before swapping. Swapped meshes need
their placements checked for scale and pivot, since vanilla models are sized and centered differently.

**The dragon is an actor.** In Redguard, `nfara001` is the dragon's animated body; its script
(`TMRgCATACOMB_DRAGON`) breathes fire (`S_DragonBreath`), tests `S_isDead`, and on death shows `deadnfar` at
its home position and hides itself. The converter makes it a prop frozen at its first frame (one of the 346
scripted actors in [tes4_export_redguard.md](../commentary/tes4_export_redguard.md) converted as props).
A vanilla dragon mesh on the prop is the simple swap; a real Skyrim dragon actor driven by the script would
breathe and die, but must be kept from flying (Redguard's dragon stays in place). That is a converter change.

Kept for remodeling because vanilla has no real match: palms (none in vanilla), tropical plants (vanilla has
ferns), swamp trees (the closest are dead pines), the rope bridge, bats (no vanilla bat mesh; also an actor in
Redguard), the bell, the hanging signs (Redguard's own pictures), the boats (set pieces with their own layouts;
vanilla has only rowboats to match the small ones), and N'Gasta's statue (an actor in Redguard too).

## Coverage

| | Models | Placed objects | Share |
|---|---|---|---|
| Remodel list | 124 | 1,832 | 30% |
| Vanilla swaps | 28 | 834 | 14% |
| Both | 152 | 2,666 | 43.5% |

By setting, the full set (remodels and swaps) covers about 53% of exterior placements and about 18% of
interior ones (measured on the first, unexpanded 60-model list: 1,615 of 3,033 and 569 of 3,089). Exteriors
repeat a few palms, plants, trees and bridge pieces; interiors are mostly one-off room shells and
scene-specific clutter.

These are shares of objects, not of what fills the screen: one room shell such as `cv_020` (6,096 units)
counts once. Visually the list covers more of the exteriors and less of the interiors than the numbers say.

## Left out

- **Room and building shells** (`cv_0xx`, `cc#xx`, `dr_intxx`, the palace `pe*` pieces, the town
  `tsblg`/`jc_bl`/`mkblg` buildings): each is placed once and is architecture, a set rebuild rather than a
  prop remodel. Only landmark buildings (temple, lighthouse, observatory, tavern) are listed.
- **Actors placed as NPCs:** they use races, not placed models.
- **`sharkfin`** (117 uses): tiny, seen only far out at sea.
- **`tenta001`** (52) and **`cv_expl1`** (42): no recorded bounds, so probably effect or animated models.

## Limits

- Families were found by filename and placement, not geometry. Different things placed together still clash:
  a remodeled torch beside an old candle (`candbot1` sits beside `torch01` 56 times).
- Same-named copies in different scene folders were assumed to be one model: their bounds match, but their
  geometry was not compared.
- Follow-up for the exporter: deduplicate equivalent meshes across scene folders and point their model
  records at one shared NIF. Include materials, texture bindings, and collision in the equivalence check so
  authored variants keep their own copy.
