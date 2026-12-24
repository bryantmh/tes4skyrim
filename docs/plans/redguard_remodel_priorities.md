# Plan — Redguard remodel priorities
**Status: IN PROGRESS.** A ranked list of Redguard models worth remodeling, plus the ones a vanilla Skyrim mesh should replace instead. What is finished: [contents of the overhaul](../commentary/assets_redguard_visual_overhaul.md#contents). Next up: [the ranked list](#next-50), and [more items Skyrim can replace](#more-swaps). All are in the overhaul ([how](../commentary/assets_redguard_visual_overhaul.md#skyrim-swaps)).

## <a id="direction"></a>What the user asked for

- **The source model is the base** (12-21): detail is added to the very low-polygon original. No rework from scratch; the
  first attempt "barely used the reference" and was rejected.
- **Quality between Oblivion's and Skyrim's**, yet so close to the source that the source model can stand in as the
  distant LOD (12-21).
- **Insides too** (12-21): a room inside a model is remodeled with it, as in Hunding.
- **Skip what would be better as a creature or a skinned, animated mesh** (12-22, twice): see
  [skipped](#creatures).
- **No mixed quality** (12-16): things that are nominally the same are remodeled together, never one fine and one coarse.
- **No remodel where Skyrim has a very good match** (12-16), judged by color, look and size, not by name (12-23): silver, sacks, gravestones and the like
  [come from Skyrim](#replaced-by-vanilla-skyrim-instead).
- **Scanned materials, composed with care** (12-23): each stone, board and tile is one whole piece, plaster set between
  them; never two scans cut together by color.
- **What a texture shows on its own belongs in the model** (12-23): if a page can be recognized as a door, a window, a
  frieze or a block, its major detail is geometry, not only a normal map.
- **Realistic, never cartoonish** (12-23): Skyrim aims for realism. No even outlines, strong colors or soft painted grain;
  door hardware is real, worn iron, not flat gray.
- **Textures from whatever suits the surface** (12-23): a scan, a vanilla Skyrim texture or a generated page. The models
  finished before this rule are checked again too.
- **About Skyrim's polygon count** (12-23): more is fine, many times more is a fault. Every triangle carries real detail
  taken from the source's mesh and textures, never detail added to reach a number.
- **Work goes from the top of the list down, without asking** (12-23): buildings first.
- **Use the new engine** (12-17): not only reproduce. Mood that Redguard baked into its palettes belongs in cell lighting,
  not in a mesh.
- **Build the reusable tools the method needs** (12-22), and never name the models in the window's text: more are added all
  the time.

**Built 12-22, waiting for the user's look in game:** the two big ships (row 15), the town gate and its walls (23), the
temple (12), the swamp trees (7), the observatory's exterior (22), the two fountains (20) and the lighthouse (21).

## <a id="creatures"></a>Skipped: better as creatures or skinned meshes

Still skipped: the serpent (`x_serpnt`, `serpa001`). It keeps its converted model until it is made as a creature.

Done 2026-12-23: gulls, dolphins (`dolphin`), sharks, bats (`bat`), tentacles, the parrot, the cobra, fireflies, the giant
fish (`megafish`) and the cavern river fish are [rigged models](../commentary/assets_redguard_visual_overhaul.md#creatures),
N'Gasta's statue (`ncstatue`, `ncsthead`) is remodeled, and the catacomb dragon (`nfara001`, `deadnfar`), the bull and the
dead creatures are [actors](../commentary/tes4_export_redguard.md#dead-creatures).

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
| 5 | Serpent: `x_serpnt` (3,901 units, the largest exterior prop), `serpa001` ([skipped](#creatures)) | 2 | 2 |
| 6 | N'Gasta's island statue: `ncstatue`, `ncsthead` ([skipped](#creatures)) | 2 | 2 |
| 7 | Swamp trees: `nctree1`, `nctree02`, `nctree03` | 3 | 86 |
| 8 | Airship: `dr_dirig` (3,468 units) | 1 | 3 |
| 9 | `arkay`: a red, horned, big-bellied figure on a plinth, 970 units tall | 1 | 1 |
| 10 | Palace columns: `piclm000`–`007` | 8 | 121 |
| 11 | Dwarven statue: `dr_statu` with its arms and sword `dr_rtaro`, `dr_lfari`, `dr_lfaro`, `dr_swor1` | 5 | 16 |
| 12 | Temple exterior: `temple` | 1 | 1 |
| 13 | Catacomb pillars: `ctpill01`–`07`, `ctpill51`, `ctpillb1`/`b3`, `ctpillf1`–`f3`, `ctpillg1`/`g2` | 15 | 141 |
| 14 | Caverns stone stubs: `cv_stau1`/`2`, `cv_stad1`/`2` (plain five-sided rocks, no statue) | 4 | 4 |
| 15 | Boats: `boat1`, `boat1upr`, `boat2`, `boat2up`, `boat3up`, `boat4up`, `boat5` | 7 | 10 |
| 16 | Giant fish: `megafish` (2,677 units) ([skipped](#creatures)) | 1 | 1 |
| 17 | Swamp horns: `nchorn1`, `nchorn2` | 2 | 43 |
| 18 | Iron brackets of the shop signs: `signhg01`, `signhg02` (not the pictures) | 2 | 34 |
| 19 | Sculptures: `ncsculp1`–`3` | 3 | 3 |
| 20 | Fountains: `jc_fount`, `ncfount1` | 2 | 2 |
| 21 | Lighthouse kit: `lh_ext1`, `lh_bld1`–`4`, `lh_wall1`–`4`, `lh_dock`, `lh_dockp`, `lh_door`, `lh_leki`, `lh_levr`, `lh_mirr`, `lh_mstan`, `lh_pole`, `lh_pyre`, `lh_shrin`, `lh_shut` | 20 | 28 |
| 22 | Observatory exterior kit: `ob_ext00`–`13` | 14 | 25 |
| 23 | Town gate kit: `twngate1`–`9` | 9 | 27 |
| 24 | Tavern exterior: `tavern` | 1 | 1 |
| 25 | Leaping dolphins: `dolphin` (42 triangles) ([skipped](#creatures)) | 1 | 27 |
| 26 | Palace lights: `pilight0`–`2` | 3 | 36 |
| 27 | Bell: `bell` | 1 | 2 |
| 28 | Bats: `bat` ([skipped](#creatures)) | 1 | 76 |

**Status, 2026-12-23:** every entry is built except the skipped ones and the cavern stone stubs (14), which were dropped.

**Land, 2026-12-23** (asked for on its own): every ground texture, the models that stand in for land and the boulders
`rock1`-`5` are built: [the land](../commentary/assets_redguard_visual_overhaul.md#land),
[ground models](../commentary/assets_redguard_visual_overhaul.md#ground-models). The ruins' masonry on those cliffs (row 81) is not.

The catacomb pillars (15 designs) and the three building kits are placed lower than their use alone would put
them because of the work they take; if the list must shrink, they go first (58 models, about 200 uses).

## <a id="next-50"></a>Next, in order

**Done 2026-12-23:** rows 29, 30, 31, 32, 35, 36, and before them 33, 34, 45, 46, 50, 51, 52, 56, 57, 61, 74, 88 and 94 (asked for first), and the swaps. The rest, from
the top, is not started. The 50 best were ranked on 2026-12-23; the 16 the user turned down as [Skyrim swaps](#more-swaps) the same day
were scored the same way and merged in. Each row is one job: a model with the variants it stands beside (336 models, 1558
placed objects). Every row was picked by looking at the source models, not by filename.

**Score** = uses + closeness + shape, 1 to 5 points each; ties go to the more complex shape, then to more uses.

- **Uses:** 1, 2, 4, 10 or 20 placed objects and up give 1 to 5 points.
- **Close:** the median distance in units from the placed model to the nearest floor of the built navmesh: under 100 gives 5
  points, under 175 gives 4, under 275 gives 3, under 450 gives 2. Redguard's own path nodes were tried first and
  mislead: only NPCs walk them, so player-only places looked far away.
- **Shape:** judged from pictures: how much carved, rounded or jointed form the source shows or paints. A pole is 2, a
  paneled door 3 or 4, a statue or a machine 5.

| # | Entry | Models | Uses | Distance | Score |
|---|---|---|---|---|---|
| 29 | Giant dwarven crossbow, its loose parts lying at the camps, and its bolts: `campw1`–`6`, `dr_arrow`, `dr_xbow` | 8 | 32 | 42 | 5+5+5 = 15 |
| 30 | Giant horned skeleton: skull, ribs and vertebrae: `skelhead`, `skelvrt1`–`3`, `skelvrt5`–`9`, `skelvrx1`–`7` | 16 | 26 | 17 | 5+5+5 = 15 |
| 31 | Goblin braziers: stone claws round a fire bowl, on posts and on crooked arms: `cv_lite1`, `cv_lite3`–`5`, `cv_lite7` | 5 | 19 | 64 | 4+5+5 = 14 |
| 32 | Wagons: the painted caravan with its wheels and shutters, the striped tents, an ox wagon: `bwaga001`, `gypcart`, `gypshutr`, `gyptent`, `gypwheel`, `mktent1` | 6 | 12 | 54 | 4+5+5 = 14 |
| 33 | Baskets, as real items: a woven open one, a lidded one and a small one: `basket01`, `basket02`, `avk_bskt` | 3 | 43 | 47 | 5+5+4 = 14 |
| 34 | Two gravestones: the stepped one and the wide one, with their carved bases: `ncgrav02`, `ncgrav04` | 2 | 29 | 14 | 5+5+4 = 14 |
| 35 | Necromancer pillars: skulls in cracked green stone, ram's-head pillar, spiked posts: `ncpill01`–`02`, `ncpiller`, `ncpillr1` | 4 | 24 | 45 | 5+5+4 = 14 |
| 36 | Smugglers' hideout houses on stilts: `hi_bld1`–`2`, `hi_bld2a`, `hi_bld2b`, `hi_bld2c`, `hi_bld2d`, `hi_bld2e`, `hi_bld3`–`4`, `hi_bld4a`, `hi_bld5`, `hi_bld5a`, `hi_bld6`–`7`, `hi_bld7a`, `hi_bld7b`, `hi_bld7c` | 17 | 23 | 35 | 5+5+4 = 14 |
| 37 | Dwarven ruin pillars: stone drums with bronze rings, whole and broken: `dr_pil1a`, `dr_pil1b`, `dr_pil1c`, `dr_pil1d`, `dr_pil2`, `dr_pil3a`, `dr_pil3b`, `dr_pil3c`, `dr_pil4b`, `dr_pil4c`, `dr_pil4d`, `dr_pil4e`, `dr_pil8`, `dr_pil8a`, `dr_pil8b`, `dr_pil8e` | 16 | 23 | 42 | 5+5+4 = 14 |
| 38 | Palace doors: carved panels and gilded borders, some with a barred window: `pidoor00`–`06` | 7 | 22 | 28 | 5+5+4 = 14 |
| 39 | Necromancer pavilion: a tiled roof with horns on leaning stone legs: `ncgazeb1`–`3`, `ncgaztop` | 4 | 4 | 38 | 3+5+5 = 13 |
| 40 | Necromancer crypts: carved cornice, bone ribs and a sealed door: `nccript1` | 1 | 4 | 53 | 3+5+5 = 13 |
| 41 | Potion bottles, on the ground and carried: `xhealth`, `xstrenth`, `xironsk` and the carried `rgitem` bottles | 3 | 148 | 138 | 5+4+4 = 13 |
| 42 | Dwarven wall lamps, lit and dark: a riveted bronze hood over a glass bowl: `dr_lite2`, `dr_lt_of`, `dr_lt_on` | 3 | 46 | 163 | 5+4+4 = 13 |
| 43 | Dwarven ruin bridge and its walls: `drbrida1`–`2`, `drwall1`–`6`, `drwallr1`–`2` | 10 | 11 | 17 | 4+5+4 = 13 |
| 44 | Mages Guild furnishings: claw-foot tables, the scrying pool, the ring lamps and stand: `mg_mirr`, `mg_pend1`–`2`, `mg_stand`, `mg_tbl00`–`02` | 7 | 10 | 76 | 4+5+4 = 13 |
| 45 | Barrels: the common one, the powder barrel with its fuse, and the tavern's great cask: `barrel`, `cv_brl01`, `tv_barrl` | 3 | 99 | 31 | 5+5+3 = 13 |
| 46 | Crate: `mkcrate1` | 1 | 94 | 56 | 5+5+3 = 13 |
| 47 | Gold candlesticks, small and tall, and their candle: `candbot1`–`2`, `candtop1` | 3 | 82 | 96 | 5+5+3 = 13 |
| 48 | Giant cavern mushrooms, and the small ones that explode: `cv_expl1`, `cv_mush1`–`2` | 3 | 65 | 82 | 5+5+3 = 13 |
| 49 | Harbor and hideout piers: iron-banded posts, plank decks and steps: `hbdock02`–`08`, `hbdock10`, `hi_dpol1`–`3` (the last three are done, with row 36) | 11 | 46 | 30 | 5+5+3 = 13 |
| 50 | Chairs: `tv_seat`, `camp3`, `furnchr1`, `alchair1` | 4 | 28 | 16 | 5+5+3 = 13 |
| 51 | Tables: `furntab1`, `furntbl2`, `tv_table`, `alctab01` | 4 | 26 | 28 | 5+5+3 = 13 |
| 52 | Beds and bunks: `newbed`, `ar_bunk`, `jailbunk` | 3 | 25 | 68 | 5+5+3 = 13 |
| 53 | Catacomb doors: arched stone with an iron grille, and arched planks: `cc#39`, `ctdoor01`–`05`, `ctdoor58`, `ctdoorb1`, `ctdoorc1`, `ctdoord1` | 10 | 24 | 27 | 5+5+3 = 13 |
| 54 | Plank doors with iron straps and hinges, plain and barred: `jaildor1`, `pebgdor0`–`1`, `pidoor08` | 4 | 22 | 78 | 5+5+3 = 13 |
| 55 | Garden wall: plaster on a row of carved tiles, straight, corner and stepped ends: `pkwall01`–`05` | 5 | 21 | 23 | 5+5+3 = 13 |
| 56 | Wine bottle, as a real item: `tv_bottl` | 1 | 21 | 88 | 5+5+3 = 13 |
| 57 | Chests: `ar_chest`, `rr_lidded` | 2 | 20 | 33 | 5+5+3 = 13 |
| 58 | Town pavilions: the covered well and the golden-roofed shelter: `plcenter`, `well01` | 2 | 2 | 13 | 2+5+5 = 12 |
| 59 | King Thassad's great statue and its fallen head: `thashead`, `thassad` | 2 | 2 | 25 | 2+5+5 = 12 |
| 60 | Lanterns, hanging and standing lamps, and the iron arm they hang from: `lantern1`–`5`, `lanthol1` | 6 | 141 | 181 | 5+3+4 = 12 |
| 61 | Carved torch holder, to hold Skyrim's torch: `torchh01` | 1 | 27 | 181 | 5+3+4 = 12 |
| 62 | Ruined shrine circle: red stone pillars, whole and broken, and its ring: `sh_pila`, `sh_pilb`, `sh_pilc`, `sh_top1`–`2` | 5 | 8 | 23 | 3+5+4 = 12 |
| 63 | N'Gasta's furnishings: iron-bound counter, marble stands, the stone eye, antler podiums: `nceye01`–`02`, `ncpodi01`–`02`, `nctabl01`–`02` | 6 | 8 | 32 | 3+5+4 = 12 |
| 64 | Palace kitchen and hearths: the cooking pit, the roast and the fire grates: `picookgr`, `pifrgrt1`, `pifrgrte`, `pipiggie` | 4 | 6 | 99 | 3+5+4 = 12 |
| 65 | Tavern fittings: the mounted dragon head, kegs, bar and rails: `tv_bar`, `tv_head`, `tv_kegs`, `tv_rail1`–`2` | 5 | 5 | 13 | 3+5+4 = 12 |
| 66 | City braziers: a stone bowl on three curved wooden legs: `jc_braze` | 1 | 5 | 30 | 3+5+4 = 12 |
| 67 | Great fire bowl and its four curved stone arms: `pyre1`–`2` | 2 | 5 | 39 | 3+5+4 = 12 |
| 68 | Clavicus Vile's great round trees: `vr_tree1`–`2` | 2 | 5 | 41 | 3+5+4 = 12 |
| 69 | N'Gasta's gates: bent iron bars held by riveted copper bands: `ncgate01`–`04` | 4 | 4 | 14 | 3+5+4 = 12 |
| 70 | Harbor houses: `hbblg01`–`04` | 4 | 4 | 48 | 3+5+4 = 12 |
| 71 | Palace stairs: curved steps, rails and the inner balcony: `pifrrail`, `piintbal`, `pintbrst`, `pintcrrl`, `pistbrst`, `pistcrrl` | 6 | 18 | 54 | 4+5+3 = 12 |
| 72 | Hideout rigging: cargo hooks, rope coils and lines: `hi_chest`, `hi_coil`, `hi_hook`, `hi_line2` | 4 | 17 | 49 | 4+5+3 = 12 |
| 73 | Catacomb urn pillars: turned black stone with white zigzag bands, one fallen: `cc#pill1`, `cc#pillb`, `cc#pills`, `ctpil65a`, `ctpil65b`, `ctpil65c`, `ctpil72a` | 7 | 16 | 37 | 4+5+3 = 12 |
| 74 | Two silver jars in the style of Skyrim's silver, as real items: `ss_obj02`, `ss_obj06` | 2 | 14 | 97 | 4+5+3 = 12 |
| 75 | Dwarven rubble: broken floor slabs and wall blocks: `dr_ruba1`–`4`, `dr_rubb1`–`5`, `dr_rubc1`–`3`, `dr_rubd2`–`3`, `dr_rube1`–`3`, `dr_rubf1`–`4`, `dr_rubg1`–`3`, `dr_rubh1`–`6` | 30 | 91 | 33 | 5+5+2 = 12 |
| 76 | Pikes planted in the ground: `rdpike` | 1 | 21 | 54 | 5+5+2 = 12 |
| 77 | The observatory's orrery: arms, dome and planets: `ob_ory00`–`16` | 17 | 18 | 434 | 4+2+5 = 11 |
| 78 | The dwarven scarab machine and its fifteen parts: `scb_arml`, `scb_armr`, `scb_head`, `scb_hndl`, `scb_hndr`, `scb_legs`, `scb_lvrl`, `scb_lvrr`, `scb_pncr`, `scb_pvtl`, `scb_pvtr`, `scb_shdl`, `scb_shdr`, `scb_shel`, `scb_tail` | 15 | 15 | 436 | 4+2+5 = 11 |
| 79 | N'Gasta's tower: `nt_tower` | 1 | 1 | 14 | 1+5+5 = 11 |
| 80 | Shop signs: a cut board or stone plaque with its picture and lettering: `sign01`–`08` | 8 | 11 | 177 | 4+3+4 = 11 |
| 81 | Dwarven ruin buildings outside: entrance, houses and towers: `dr_exen1`, `dr_exhs1`–`2`, `dr_extw1`–`2` | 5 | 5 | 160 | 3+4+4 = 11 |
| 82 | Harbor gate with its dome and sunburst, and the harbor arch: `hbarch`, `hbgate`, `hbgate1`–`2` | 4 | 4 | 126 | 3+4+4 = 11 |
| 83 | Walls of the necromancers' isle: long green stone walls with an arch and a horn: `ncwalls`, `ncwalls1`–`2` | 3 | 3 | 33 | 2+5+4 = 11 |
| 84 | Town towers: two houses with towers and the square bell tower: `stblg00`–`02` | 3 | 3 | 66 | 2+5+4 = 11 |
| 85 | Harbor towers: tall houses stacked on timber and stone: `hbbld01`–`03` | 3 | 3 | 71 | 2+5+4 = 11 |
| 86 | Garden and market arches: plaster piers with molded bands: `mkarchs1`, `pkarch` | 2 | 2 | 31 | 2+5+4 = 11 |
| 87 | Ruined old quarter houses: broken brick walls and beams: `oq_beam`, `oq_ruin`, `oq_ruin2` | 3 | 9 | 52 | 3+5+3 = 11 |
| 88 | Mug, as a real item: `tv_bmugg` (Skyrim's tankard made to look like wood would also do) | 1 | 9 | 87 | 3+5+3 = 11 |
| 89 | Dwarven doors: an arched stone slab, and a bronze-framed panel: `dr_dor01`, `dr_dorc` | 2 | 7 | 89 | 3+5+3 = 11 |
| 90 | Clavicus Vile's realm: Oblivion symbols, bridge and bench: `vr_bridg`, `vr_door`, `vr_oht` | 3 | 5 | 25 | 3+5+3 = 11 |
| 91 | High-backed red Mages Guild chairs: `mg_chr00`–`01` | 2 | 5 | 62 | 3+5+3 = 11 |
| 92 | Palace walks: towered walls with golden caps: `plwlkfb`, `plwlkrl` | 2 | 4 | 7 | 3+5+3 = 11 |
| 93 | Canvas camp tents with an awning: `camp1` | 1 | 4 | 52 | 3+5+3 = 11 |
| 94 | Wardrobe: `ss_armr` | 1 | 2 | 20 | 2+5+3 = 10 |

**Just missed** (11 points, simpler shapes): levers and their wall boxes (`lever`, `ctlev01`, `ctlev02`), marble slabs
(`ncbench`, `ncaltar2`). Next at 10: the palace building works (`pelift*`, `pelever*`), goblin hanging lanterns
(`cv_lamp*`), cavern set pieces, dwarven clockwork and the old quarter gate (`oqgate*`).

## <a id="replaced-by-vanilla-skyrim-instead"></a>Replaced by vanilla Skyrim instead

The first table here was made from names in 2026-12-16's census and is replaced by the one below. The swap mechanism is
[vanilla_swaps.md](vanilla_swaps.md); the dragon is described at the end of this section.

### <a id="more-swaps"></a>The swaps, decided by the user 2026-12-23

Each object was compared with every vanilla mesh of its kind (DLC included) by outline, color and size, narrowed to one proposal, and
answered yes or no on a [review page](https://claude.ai/artifact/JhpJhFQ3r1c8S1Fe7r4CSx). **A match must agree in color, look and size,
not only in name.** All are in the overhaul ([how](../commentary/assets_redguard_visual_overhaul.md#skyrim-swaps)).

| Redguard models | Vanilla mesh | What it becomes | Changes |
|---|---|---|---|
| `ss_obj01` bowl | `clutter/silver/silverbowl01` | real item | 2.2 times the size: move neighbors |
| `ss_obj03` goblet | `clutter/silver/silvergoblet02` | real item | 1.2 times |
| `ss_obj04` candlestick | `clutter/silver/silvercandlestick03off` | real item | 1.8 times: check shelf height |
| `ss_obj05` plate | `clutter/silver/silverplate01` | real item | 1.8 times: move neighbors |
| `gr_shov` shovel | `clutter/common/shovel02` | real item | same length |
| `xskey` silver key | `clutter/key02` | real item | recolored silver |
| `sulgem_g` soul gem | `clutter/soulgem/soulgempetty01` | real item | recolored green |
| `ar_mace` mace | `weapons/steel/steelmace` | weapon | same size |
| `xmoney` gold | `plants/coinbagmed` | pickup, as now | 1.3 times |
| `torch` loose torch | `clutter/common/removabletorch01` | as now | the same torch goes into the remodeled holder `torchh01`, replacing `torch01` |
| `grainsck`, `grainsc1` sack | `clutter/containers/miscsack02large` | static | scale 1.85 |
| `ncskul01` skull | `clutter/bones/humanskullfullstatic` | static | 1.2 times |
| `wheel1`, `wgwheel` wagon wheels | `clutter/common/wagonwheel01` | static | 1.1 times; loose physics, needs fixed collision |
| `picaldrn`, `nccald01` cauldrons | `clutter/common/cauldronempty02` | as now | scaled up, the liquid kept |
| `pot01` urn | `clutter/glazed02potterybase03` | static | scale 1.35, recolored terracotta |
| `mkcarp2` rolled carpet | `clutter/common/rug06rolled` | static | scale 1.15 |
| `jaildoor` cell door | `dungeons/imperial/jail/impjaildoor01` | as now | scale 1.2 |

**Gravestones, a different stone for each** (the user: do not reduce variety):

| Redguard | Vanilla mesh |
|---|---|
| `ncgrav01` plain arch | `architecture/riften/clutter/rtgravestone02` |
| `ncgrav05` with the emblem | `architecture/riften/clutter/rtgravestone01`, the emblem carved into its texture |
| `ncgrav06` plain, square top | `architecture/riften/clutter/rtgravestone01a` |
| `ncgrav07` plain arch, gray | `architecture/solitude/clutter/sgravestone01` |
| `ncgrav03` tall | `clutter/tombstones/tombstone02` |
| `ncgrav08` tall | `clutter/tombstones/tombstone03` |
| `ncgrav02` stepped, `ncgrav04` wide | none: remodeled (Windhelm's slab has snow on it) |

**Real items cannot be scaled**, only statics (the user): items keep Skyrim's size and their placement is adjusted. Goblets in the
silver shop stand 13 to 19 units apart and the new candlestick is 20 wide, so those shelves need respacing.

**The sack** is a container in Skyrim, but its collision is fixed (mass 0, like the tombstones), so it is placed as a static at 1.85
times its size, the size the user accepted.

**The tavern cask** `tv_barrl` was accepted only if it looks right in place, and it does not: the hideout stacks casks directly on each
other, and the feet on Skyrim's would stick into the ones below. It is remodeled with the barrels.

**One theme:** what has no match in a set is remodeled in that set's style. The two silver jars follow Skyrim's silver, and the stacked
sacks `grainstk` follow the sack.

**Turned down, so remodeled** (in the [ranked list](#next-50)): all furniture (beds, chairs, tables, chests, wardrobe; the originals
have enough detail for good replicas), barrels, crates, baskets, lanterns and lamps, the carved torch holder, gold candlesticks, wine
bottle, mug and potion bottles. Baskets, the bottle, the mug and the jars become real items.

**The dragon is an actor** (done 2026-12-23): Skyrim's own, kept from flying and on his vault, driven by Redguard's
script ([how](../commentary/tes4_export_redguard.md#dead-creatures)).

Kept for remodeling because vanilla has no real match: palms (none in vanilla), tropical plants (vanilla has
ferns), swamp trees (the closest are dead pines), the rope bridge, bats (no vanilla bat mesh; also an actor in
Redguard), the bell, the hanging signs (Redguard's own pictures), the boats (set pieces with their own layouts;
vanilla has only rowboats to match the small ones), and N'Gasta's statue (an actor in Redguard too).

## Coverage

Measured 2026-12-16 on the first list (rows 1–28) and the first swap table, before the user's decisions of 12-23.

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
  prop remodel. The first list took only landmark buildings; the town houses were built after it, and the
  [next list](#next-50) takes in the remaining harbor, hideout and ruin buildings.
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
