# Plan — Redguard remodel priorities
**Status: IN PROGRESS.** A ranked list of Redguard models worth remodeling, plus the ones a vanilla Skyrim mesh should replace instead. What is finished: [contents of the overhaul](../commentary/assets_redguard_visual_overhaul.md#contents). Next up: [the ranked list](#next-50), and [more items Skyrim can replace](#more-swaps). All are in the overhaul ([how](../commentary/assets_redguard_visual_overhaul.md#skyrim-swaps)).

## <a id="concept-art"></a>What the concept drawings show (12-24)

The user pointed to Bethesda's drawings on UESP (`RG-concept-<name>`) as a guide for people and clothes, and to ESO's Sea
Sload (`ON-concept-Sea_Sload`) for the detail and realism wanted: "we aren't making a cartoon". The game's models still
decide what each person wears; the drawings say what their few pixels mean.

- **Cyrus:** short black hair, goatee. Oxblood sleeveless vest worn open; white shirt laced at an open neck, sleeves rolled
  to the elbow; ocher trousers gathered below the knee into tall soft black boots; black belt with a square steel buckle,
  and a slanted sword belt set with steel squares.
- **Dram:** gray-skinned elf, black hair tied back. Green cloth wound over nose, mouth and neck; dark green jerkin with
  steel studs on the chest; black strap with a square buckle and three throwing knives; green sash with a long end in
  front; blue-gray shirt and loose trousers; brown gauntlets flared to mid forearm; brown boots cross-laced to the knee,
  with ragged pale fur at the top and steel at toe and ankle.
- **Tobias:** long blond hair, horseshoe mustache, chin tuft, hairy chest. Dark green coat with broad lapels, the cuffs
  edged with gold points; open white shirt; rust trousers; black belt; brown boots with wide turned-down tops.
- **Richton:** very stout, black hair in a tail with a red ribbon. Blue tunic to mid thigh edged in red, its shoulders
  standing out in points; red sash from the right shoulder; red belt with round gold bosses; puffed upper sleeves over
  tight blue ones; gold chain with a round jewel; baggy blue breeches; high black boots.
- **Iszara:** long loose brown curls with fairer strands, large gold hoop earrings, dark red lips.
- **N'Gasta:** see [how he is made](../commentary/assets_redguard_visual_overhaul.md#ngasta).
- **Sea serpent:** pale green scales, broad smooth belly plates, a dark ragged mane down the neck, webbed fins behind the
  jaw, long curved feelers over the eyes and from the jaw.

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

Done 2026-12-24: the boatman (`bmana001`), a rowing skeleton on Skyrim's bones; the serpents (`x_serpnt`, `serpa001`);
N'Gasta the Sload; the skeleton fighters' tabard and boots; and [72 garments](../commentary/assets_redguard_visual_overhaul.md#fitted-cloth)
modeled on the source's own clothes, for every person, guard, sailor and corpse. Bare skin in a garment
takes the fur or scales of a Khajiit or Argonian who wears it, over a human's shape.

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
| ~~14~~ | **Done.** Caverns stone stubs: `cv_stau1`/`2`, `cv_stad1`/`2` (plain five-sided rocks, no statue) | 4 | 4 |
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

## <a id="next-100"></a>The next 100, ranked again 2026-12-23

Replaces the rows [above](#next-50) that are not done, which keep their order here, and is scored the same way. Coverage that day: 285 of 1,529
placed models (18.6%) and 2,754 of 6,097 placed objects (45.2%). With these 479 models it would be 50.0% and 75.6%. The birds, bats, sharks and dolphins
([skipped](#creatures)) are 283 of the objects left.

| # | Entry | Models | Uses | Score |
|---|---|---|---|---|
| ~~1~~ | **Done.** Dwarven ruin pillars: stone drums with bronze rings, whole and broken: `dr_pil1a`, `dr_pil1b`, `dr_pil1c`, `dr_pil1d`, `dr_pil2`, `dr_pil3a`, `dr_pil3b`, `dr_pil3c`, `dr_pil4b`, `dr_pil4c`, `dr_pil4d`, `dr_pil4e`, `dr_pil8`, `dr_pil8a`, `dr_pil8b`, `dr_pil8e` | 16 | 23 | 14 |
| ~~2~~ | **Done.** Palace doors: carved panels and gilded borders, some with a barred window: `pidoor00`, `pidoor01`, `pidoor02`, `pidoor03`, `pidoor04`, `pidoor05`, `pidoor06` | 7 | 22 | 14 |
| ~~3~~ | **Done.** Necromancer pavilion: a tiled roof with horns on leaning stone legs: `ncgazeb1`, `ncgazeb2`, `ncgazeb3`, `ncgaztop` | 4 | 4 | 13 |
| ~~4~~ | **Done.** Necromancer crypts: carved cornice, bone ribs and a sealed door: `nccript1` | 1 | 4 | 13 |
| ~~5~~ | **Done.** Potion bottles, on the ground and carried: `xhealth`, `xironsk`, `xstrenth` | 3 | 148 | 13 |
| ~~6~~ | **Done.** Dwarven wall lamps, lit and dark: a riveted bronze hood over a glass bowl: `dr_lite2`, `dr_lt_of`, `dr_lt_on` | 3 | 46 | 13 |
| ~~7~~ | **Done.** Dwarven ruin bridge and its walls: `drbrida1`, `drbrida2`, `drwall1`, `drwall2`, `drwall3`, `drwall4`, `drwall5`, `drwall6`, `drwallr1`, `drwallr2` | 10 | 11 | 13 |
| ~~8~~ | **Done.** Mages Guild furnishings: claw-foot tables, the scrying pool, the ring lamps and stand: `mg_mirr`, `mg_pend1`, `mg_pend2`, `mg_stand`, `mg_tbl00`, `mg_tbl01`, `mg_tbl02` | 7 | 10 | 13 |
| ~~9~~ | **Done.** Gold candlesticks, small and tall, and their candle: `candbot1`, `candbot2`, `candtop1` | 3 | 82 | 13 |
| ~~10~~ | **Done.** Giant cavern mushrooms, and the small ones that explode: `cv_expl1`, `cv_mush1`, `cv_mush2` | 3 | 65 | 13 |
| ~~11~~ | **Done.** Harbor and hideout piers: iron-banded posts, plank decks and steps: `hbdock02`, `hbdock03`, `hbdock04`, `hbdock05`, `hbdock06`, `hbdock07`, `hbdock08`, `hbdock10` | 8 | 25 | 13 |
| ~~12~~ | **Done.** Catacomb doors: arched stone with an iron grille, and arched planks: `cc#39`, `ctdoor01`, `ctdoor02`, `ctdoor03`, `ctdoor04`, `ctdoor05`, `ctdoor58`, `ctdoorb1`, `ctdoorc1`, `ctdoord1` | 10 | 24 | 13 |
| ~~13~~ | **Done.** Plank doors with iron straps and hinges, plain and barred: `jaildor1`, `pebgdor0`, `pebgdor1`, `pidoor08` | 4 | 22 | 13 |
| ~~14~~ | **Done.** Bookcases and wall shelves: `mg_shlf1`, `nccase02`, `shelves`, `ss_shelf` | 4 | 22 | 13 |
| ~~15~~ | **Done.** Garden wall: plaster on a row of carved tiles, straight, corner and stepped ends: `pkwall01`, `pkwall02`, `pkwall03`, `pkwall04`, `pkwall05` | 5 | 21 | 13 |
| ~~16~~ | **Done.** Town pavilions: the covered well and the golden-roofed shelter: `plcenter`, `well01` | 2 | 2 | 12 |
| ~~17~~ | **Done.** King Thassad's great statue and its fallen head: `thashead`, `thassad` | 2 | 2 | 12 |
| ~~18~~ | **Done.** Lanterns, hanging and standing lamps, and their iron arm: `lantern1`, `lantern2`, `lantern3`, `lantern4`, `lantern5`, `lanthol1` | 6 | 141 | 12 |
| ~~19~~ | **Done.** Ruined shrine circle: red stone pillars, whole and broken, and its ring: `sh_pila`, `sh_pilb`, `sh_pilc`, `sh_top1`, `sh_top2` | 5 | 8 | 12 |
| ~~20~~ | **Done.** N'Gasta's furnishings: iron-bound counter, marble stands, the stone eye, antler podiums: `nceye01`, `nceye02`, `ncpodi01`, `ncpodi02`, `nctabl01`, `nctabl02` | 6 | 8 | 12 |
| ~~21~~ | **Done.** Palace kitchen and hearths: the cooking pit, the roast and the fire grates: `picookgr`, `pifrgrt1`, `pifrgrte`, `pipiggie` | 4 | 6 | 12 |
| ~~22~~ | **Done.** Tavern fittings: the mounted dragon head, kegs, bar and rails: `tv_bar`, `tv_head`, `tv_kegs`, `tv_rail1`, `tv_rail2` | 5 | 5 | 12 |
| ~~23~~ | **Done.** City braziers: a stone bowl on three curved wooden legs: `jc_braze` | 1 | 5 | 12 |
| ~~24~~ | **Done.** Great fire bowl and its four curved stone arms: `pyre1`, `pyre2` | 2 | 5 | 12 |
| ~~25~~ | **Done.** Clavicus Vile's great round trees: `vr_tree1`, `vr_tree2` | 2 | 5 | 12 |
| ~~26~~ | **Done.** N'Gasta's gates: bent iron bars held by riveted copper bands: `ncgate01`, `ncgate02`, `ncgate03`, `ncgate04` | 4 | 4 | 12 |
| ~~27~~ | **Done.** Harbor houses: `hbblg01`, `hbblg02`, `hbblg03`, `hbblg04` | 4 | 4 | 12 |
| ~~28~~ | **Done.** Rows of books on the shelves: `books01`, `books02`, `books03`, `books04`, `books05` | 5 | 85 | 12 |
| ~~29~~ | **Done.** Palace stairs: curved steps, rails and the inner balcony: `pifrrail`, `piintbal`, `pintbrst`, `pintcrrl`, `pistbrst`, `pistcrrl` | 6 | 18 | 12 |
| ~~30~~ | **Done.** Hideout rigging: cargo hooks, rope coils and lines: `hi_chest`, `hi_coil`, `hi_hook`, `hi_line2` | 4 | 17 | 12 |
| ~~31~~ | **Done.** Catacomb urn pillars: turned black stone with white zigzag bands, one fallen: `cc#pill1`, `cc#pillb`, `cc#pills`, `ctpil65a`, `ctpil65b`, `ctpil65c`, `ctpil72a` | 7 | 16 | 12 |
| ~~32~~ | **Done.** Open books, wall maps and map scrolls: `cg_map`, `cg_map1`, `cg_roll`, `mg_book`, `opnbook` | 5 | 16 | 12 |
| ~~33~~ | **Done.** Shop counters, the mapmaker's table and work trestles: `camp2`, `cg_draft`, `gr_displ`, `ss_count`, `stand` | 5 | 11 | 12 |
| ~~34~~ | **Done.** Dwarven rubble: broken floor slabs and wall blocks: `dr_ruba1`, `dr_ruba2`, `dr_ruba3`, `dr_ruba4`, `dr_rubb1`, `dr_rubb2`, `dr_rubb3`, `dr_rubb4`, `dr_rubb5`, `dr_rubc1`, `dr_rubc2`, `dr_rubc3`, `dr_rubd2`, `dr_rubd3`, `dr_rube1`, `dr_rube2`, `dr_rube3`, `dr_rubf1`, `dr_rubf2`, `dr_rubf3`, `dr_rubf4`, `dr_rubg1`, `dr_rubg2`, `dr_rubg3`, `dr_rubh1`, `dr_rubh2`, `dr_rubh3`, `dr_rubh4`, `dr_rubh5`, `dr_rubh6` | 30 | 91 | 12 |
| ~~35~~ | **Done.** Pikes planted in the ground: `rdpike` | 1 | 21 | 12 |
| ~~36~~ | **Done.** The observatory's orrery: arms, dome and planets: `ob_ory00`, `ob_ory01`, `ob_ory02`, `ob_ory03`, `ob_ory04`, `ob_ory05`, `ob_ory06`, `ob_ory07`, `ob_ory08`, `ob_ory09`, `ob_ory10`, `ob_ory11`, `ob_ory12`, `ob_ory13`, `ob_ory14`, `ob_ory15`, `ob_ory16` | 17 | 18 | 11 |
| ~~37~~ | **Done.** The dwarven scarab machine and its fifteen parts: `scb_arml`, `scb_armr`, `scb_head`, `scb_hndl`, `scb_hndr`, `scb_legs`, `scb_lvrl`, `scb_lvrr`, `scb_pncr`, `scb_pvtl`, `scb_pvtr`, `scb_shdl`, `scb_shdr`, `scb_shel`, `scb_tail` | 15 | 15 | 11 |
| ~~38~~ | **Done.** N'Gasta's tower: `nt_tower` | 1 | 1 | 11 |
| ~~39~~ | **Done.** Shop signs: a cut board or stone plaque with its picture and lettering: `sign01`, `sign02`, `sign03`, `sign04`, `sign05`, `sign06`, `sign07`, `sign08` | 8 | 11 | 11 |
| ~~40~~ | **Done.** Dwarven ruin buildings outside: entrance, houses and towers: `dr_exen1`, `dr_exhs1`, `dr_exhs2`, `dr_extw1`, `dr_extw2` | 5 | 5 | 11 |
| ~~41~~ | **Done.** Harbor gate with its dome and sunburst, and the harbor arch: `hbarch`, `hbgate`, `hbgate1`, `hbgate2` | 4 | 4 | 11 |
| ~~42~~ | **Done.** Walls of the necromancers' isle: long green stone walls with an arch and a horn: `ncwalls`, `ncwalls1`, `ncwalls2` | 3 | 3 | 11 |
| ~~43~~ | **Done.** Town towers: two houses with towers and the square bell tower: `stblg00`, `stblg01`, `stblg02` | 3 | 3 | 11 |
| ~~44~~ | **Done.** Harbor towers: tall houses stacked on timber and stone: `hbbld01`, `hbbld02`, `hbbld03` | 3 | 3 | 11 |
| ~~45~~ | **Done.** Garden and market arches: plaster piers with molded bands: `mkarchs1`, `pkarch` | 2 | 2 | 11 |
| ~~46~~ | **Done.** Armory: spears, halberds and shields on the wall: `ar-hlbrd`, `ar_sheld`, `ar_spear` | 3 | 15 | 11 |
| ~~47~~ | **Done.** Burnt old quarter houses: broken brick walls and beams: `oq_beam`, `oq_ruin`, `oq_ruin2` | 3 | 9 | 11 |
| ~~48~~ | **Done.** Dwarven doors: an arched stone slab, and a bronze-framed panel: `dr_dor01`, `dr_dorc` | 2 | 7 | 11 |
| ~~49~~ | **Done.** Clavicus Vile's realm: Oblivion symbols, bridge and bench: `vr_bridg`, `vr_door`, `vr_oht` | 3 | 5 | 11 |
| ~~50~~ | **Done.** Palace walks: towered walls with golden caps: `plwlkfb`, `plwlkrl` | 2 | 4 | 11 |
| ~~51~~ | **Done.** Canvas camp tents with an awning: `camp1` | 1 | 4 | 11 |
| ~~52~~ | **Done.** Shoals and loose rocks along the shores: `ncrock00`, `ncshol01`, `ncshol02`, `ncshol03`, `ncshol04`, `ncshol05`, `ncshol06`, `ncshol07`, `ncshol09`, `ncshol10`, `ncshols1`, `ncshols2`, `rock1`, `rock2`, `rock3`, `rock4`, `rock5`, `watrock1` | 18 | 92 | 11 |
| ~~53~~ | **Done.** Levers and the wall boxes they stand in: `ctlev01`, `ctlev02`, `lever` | 3 | 25 | 11 |
| ~~54~~ | **Done.** Marble slabs and altars of the necromancers' isle: `ncaltar2`, `ncbench` | 2 | 15 | 11 |
| ~~55~~ | **Done.** Dwarven banded posts and curved, studded machine parts: `dr_flwr1`, `dr_flwr2`, `dr_flwr3`, `dr_flwr5`, `dr_flwr6`, `dr_flwr8`, `dr_flwr9` | 7 | 40 | 10 |
| ~~56~~ | **Done.** Palace building works: timber hoist, crane, cage, hook and weight: `pelever0`, `pelever1`, `pelever2`, `pelever3`, `pelever4`, `pelift00`, `pelift01`, `pelift02`, `pelift03`, `pelift04`, `pelift05`, `pelift06`, `pelift07` | 13 | 26 | 10 |
| ~~57~~ | **Done.** Palace outside: ballroom, armory, stables, kitchen and main halls: `pearmory`, `pearmytw`, `peballr0`, `peballrm`, `pekitchn`, `pemnbslt`, `pemnbsrt`, `pemndmlt`, `pemndmrt`, `pemntwt1`, `pemntwtp`, `pestable` | 12 | 24 | 10 |
| ~~58~~ | **Done.** Goblin hanging lanterns: green glass in an iron frame, on bent rib-bone arms: `cv_lamp1`, `cv_lamp2`, `cv_lamp3`, `cv_lamp4`, `cv_lamp5` | 5 | 23 | 10 |
| ~~59~~ | **Done.** Cavern set pieces: arrow signs, mill wheel, fish, teleport seats: `cv_fish`, `cv_sign`, `cv_tele2`, `cv_tele3`, `cv_wheel` | 5 | 8 | 10 |
| ~~60~~ | **Done.** Dwarven clockwork: the clock, its arms and its weights: `dr_clok1`, `dr_clok2`, `dr_clok3`, `dr_clok4`, `dr_clok5`, `dr_clok6` | 6 | 6 | 10 |
| ~~61~~ | **Done.** Old quarter gate: walls, dome, sunburst and a corner turret: `oqgate01`, `oqgate02`, `oqgate03`, `oqgate04`, `oqgate05` | 5 | 5 | 10 |
| ~~62~~ | **Done.** Fallen dwarven faces: mask halves and the great eye: `dr_eye1`, `dr_eye2`, `dr_mask0`, `dr_mask1` | 4 | 5 | 10 |
| ~~63~~ | **Done.** Hermit's shack: `shack01` | 1 | 1 | 10 |
| ~~64~~ | **Done.** Temple tabernacle: a carved altar with a gilded roof: `t_taber` | 1 | 1 | 10 |
| ~~65~~ | **Done.** Large carved fountain: `jc_water` | 1 | 1 | 10 |
| ~~66~~ | **Done.** Dwarven furnace pair: `dr_frnc` | 1 | 1 | 10 |
| ~~67~~ | **Done.** Imperial banners and their poles: `flag_01a`, `flag_02`, `flag_05`, `flag_06`, `flaga01`, `flagpole` | 6 | 46 | 10 |
| ~~68~~ | **Done.** Horn torches of the necromancers' isle: `nclight1` | 1 | 4 | 10 |
| ~~69~~ | **Done.** Great open casks in the palace cellar: `picask00`, `picaskst` | 2 | 3 | 10 |
| ~~70~~ | **Done.** Stone bridges of the harbor and the town: `hbbridge`, `twnbrdg` | 2 | 2 | 10 |
| ~~71~~ | **Done.** Shipwreck ribs: `shipwrk1`, `shipwrk2` | 2 | 2 | 10 |
| ~~72~~ | **Done.** Market carts with a roofed stall: `mkcart1` | 1 | 2 | 10 |
| ~~73~~ | **Done.** Rough stone torch holders: `cv_trch1`, `cv_trch2`, `cv_trch3`, `cv_trch4` | 4 | 30 | 10 |
| ~~74~~ | **Done.** Stone fire bowl on the cavern walls: `cv_lite8` | 1 | 26 | 10 |
| ~~75~~ | **Done.** Observatory foot plates: `ob_eng21` | 1 | 6 | 10 |
| ~~76~~ | **Done.** Shrine platforms with a carved feather: `shrine01`, `shrine02`, `shrine03`, `shrine04` | 4 | 4 | 10 |
| ~~77~~ | **Done.** Bronze hand wheels the player turns: `ncwheel`, `ts_wheel`, `wheel` | 3 | 18 | 9 |
| ~~78~~ | **Done.** Palace chandeliers: a wooden ring on ropes: `pichndlr` | 1 | 9 | 9 |
| ~~79~~ | **Done.** Temple hanging braziers on chains, with their gold wall hooks: `t_braze`, `t_holder` | 2 | 8 | 9 |
| ~~80~~ | **Done.** Market awnings: cloth on leaning poles: `canaa002` | 1 | 4 | 9 |
| ~~81~~ | **Done.** Goblin set pieces: bone brazier, jawbone throne, rusted door and cage: `cv_brazr`, `cv_cage2`, `cv_dor05`, `cv_skul2` | 4 | 4 | 9 |
| ~~82~~ | **Done.** Harbor tower: the lookout's high chair, telescope and ship's wheel: `ht_chair`, `ht_tele`, `ht_wheel` | 3 | 3 | 9 |
| ~~83~~ | **Done.** Catacomb set pieces: a jointed tripod brazier, and the gold soul-gem stand: `cc#80brz`, `sg_pdstl` | 2 | 2 | 9 |
| ~~84~~ | **Done.** Dwarven pipes, elbows and fittings: `dr_exmb`, `dr_exmc`, `dr_expp`, `dr_fit01`, `dr_fit02`, `dr_fit03`, `dr_fit04`, `dr_fit05`, `dr_fit06`, `dr_fit07`, `dr_fit08`, `dr_fit09`, `dr_fit10`, `dr_fit11`, `dr_fit12`, `dr_fit13`, `dr_fit14`, `dr_fit15`, `dr_fit16`, `dr_pip01`, `dr_pip02`, `dr_pip03`, `dr_pip04`, `dr_pip05`, `dr_pip07`, `dr_pip08`, `dr_pip09`, `dr_pip10` | 28 | 45 | 9 |
| ~~85~~ | **Done.** Catacomb saw blades and dwarven spike traps: `ctblad02`, `ctblade`, `dr_spike` | 3 | 43 | 9 |
| ~~86~~ | **Done.** Palace outside: stone buttresses and balconies: `pearmbal`, `pebalcny`, `pekingbt`, `pelwbkbt`, `pelwftbt`, `peshbaly`, `peupbkbt`, `peupftbt` | 8 | 40 | 9 |
| ~~87~~ | **Done.** Dwarven ruin columns outside, whole and broken: `dr_expla`, `dr_explb`, `dr_explc`, `dr_expld`, `dr_exple`, `dr_explf` | 6 | 25 | 9 |
| ~~88~~ | **Done.** Palace outside: walls, towers and domes: `pebgtowr`, `pebkbrbs`, `pebktowr`, `pebkwal0`, `pebkwall`, `pecrnrtw`, `peinwall`, `penhwall`, `pertwall`, `pesmdome` | 10 | 20 | 9 |
| ~~89~~ | **Done.** Tapestries, the tavern's banner and washing on the lines: `hbcloth1`, `hbcloth2`, `hbcloth3`, `hbcloth4`, `hbcloth5`, `tapstry`, `tv_bannr` | 7 | 17 | 9 |
| ~~90~~ | **Done.** Tavern windows set in stone: `window` | 1 | 4 | 9 |
| ~~91~~ | **Done.** Jail front with its steps: `jailfr00` | 1 | 1 | 9 |
| ~~92~~ | **Done.** Catacomb entrance with its grate: `ccgrate` | 1 | 1 | 9 |
| ~~93~~ | **Done.** Dwarven dry fountain: `dr_exfnt` | 1 | 1 | 9 |
| ~~94~~ | **Done.** Stalagmites, 44 to 2,060 units tall: `cv_stl01`, `cv_stl02`, `cv_stl03`, `cv_stl04`, `cv_stl05`, `cv_stl06`, `cv_stl07`, `cv_stl08`, `cv_stl09`, `cv_stl11`, `cv_stl12` | 11 | 80 | 9 |
| ~~95~~ | **Done.** N'Gasta's bone boat, with a skeletal prow: `ncboat` | 1 | 2 | 8 |
| ~~96~~ | **Done.** Catacomb stone seats and torch pillars: `cc#80a`, `cc#80pil` | 2 | 12 | 8 |
| ~~97~~ | **Done.** Water pump: `pump` | 1 | 1 | 8 |
| ~~98~~ | **Done.** Stone crown in the catacombs: `crown` | 1 | 1 | 8 |
| ~~99~~ | **Done.** Dwarven metal banners with a round boss: `dr_bnr1b`, `dr_bnr2a`, `dr_bnr2b` | 3 | 7 | 7 |
| ~~100~~ | **Done.** Dwarven spheres in the palace: `ball0000` | 1 | 3 | 7 |

## <a id="next-150"></a>Fifty more, 2026-12-23

Follows [the next 100](#next-100), from the models that list leaves out, and is scored the same way. Entries 1-51 are done that day: 572 of 1,525 placed models (37.5%) and 4,246 of 6,093 placed objects (69.7%).
With the rest of the next 100: 777 of 1,525 placed models (51.0%) and 4,979 of 6,093 placed objects (81.7%).
With these fifty as well: 1,070 of 1,525 placed models (70.2%) and 5,449 of 6,093 placed objects (89.4%).

**Rooms count now.** The first lists left out one-off rooms as a set rebuild. The furniture, doors and small things in them are remodeled, so the bare
walls round them are what still looks old. The shops, halls and homes the player walks through are in; the catacombs, caverns and dwarven halls are not.

**Carried things are scored by hand.** The uses and distances count objects placed in the world, so a weapon the player holds or an enemy
carries counts as nothing. The weapons (101) were missed that way, but for the one saber lying in the catacombs.

| # | Entry | Models | Uses | Distance | Score |
|---|---|---|---|---|---|
| ~~101~~ | **Done.** Weapons in hand: Cyrus's saber (and its copy lying in the catacombs), the guards', goblins', fire and Dram's sabers, the Soul Sword, the Ogre's Axe: `cyswd1`, `cyswd2`, `gsword1a`, `gsword`, `fireswor`, `drmswrd1`, `atorswrd`, `ogax0000` | 8 | carried | in hand | 5+5+5 = 15 |
| ~~102~~ | **Done.** N'Gasta's ribbed bone chests, loose bones and bone lever: `ncchest`, `ncbone01`, `ncbone02`, `nclevr01` | 4 | 37 | 62 | 5+5+4 = 14 |
| ~~103~~ | **Done.** Mages Guild's rooms: green stone, gilded balconies, rails and iron-strapped doors: `mg_int00`, `mg_dor2`, `mg_rail1`, `mg_rail2`, `mg_dor1a`, `mg_dor1b`, `mg_dor1c`, `mg_dor1` | 8 | 8 | 52 | 3+5+5 = 13 |
| ~~104~~ | **Done.** Tavern's room: timbered plaster walls, stone hearth, arched plank doors and firewood: `tavint`, `tv_hood`, `tv_flogs`, `innwalls`, `inndoor` | 5 | 6 | 3 | 3+5+5 = 13 |
| ~~105~~ | **Done.** Palace throne hall: glass dome, gilded throne platform, column and pit: `railing`, `pithrpit`, `pithrtop`, `pithplt0`, `pithcol0`, `pithroom` | 6 | 6 | 49 | 3+5+5 = 13 |
| ~~106~~ | **Done.** Temple's room under its star dome, with the carved altar, bench and tiered table: `tempint`, `t_tier`, `altarlid`, `altar`, `t_bench` | 5 | 5 | 25 | 3+5+5 = 13 |
| ~~107~~ | **Done.** N'Gasta's bottles and vials (Orc's Blood, Hist Sap, Lich Dust), glass, crystal ball and great red jewel: `ncjewel`, `ncelix02`, `ncitem02`, `ncitem01`, `powdor02`, `potnbl01`, `potnrd01`, `powdwt01`, `potnyl01`, `potngr01`, `ncelix01`, `potngr02`, `xwater1`, `potnbl02`, `potnyl02`, `potnrd02` | 16 | 25 | 117 | 5+4+4 = 13 |
| ~~108~~ | **Done.** Quest items: Dwarven Gear, Monocle, Flask of Lillandril, Flag, Talisman, runes, Izsara's Journal, pouch, key: `xrune`, `xcrowrun`, `xweight`, `xkriskey`, `xcog`, `xtirsign`, `xeyeglas`, `xflag`, `xflask`, `xhunding`, `xpouch`, `xstarrok`, `xiszbook` | 13 | 24 | 113 | 5+4+4 = 13 |
| ~~109~~ | **Done.** Jeffers' bookshop: its room, corner bookcase and carved rails: `bk_jffr`, `bk_rail1`, `bk_rail2`, `jfrbook` | 4 | 10 | 31 | 4+5+4 = 13 |
| ~~110~~ | **Done.** Jail: cells, passages, cell door, wall lights and roof timbers: `jail_rsw`, `jail_rwt`, `jail_rst`, `jail_007`, `jail_000`, `jail_010`, `jail_018`, `jail_011`, `jail_012`, `jail_009`, `jail_013`, `jail_rft`, `jaillite`, `jail_lsw`, `jail_lwt`, `jail_lst`, `jail_005`, `jail_rsb`, `jail_001`, `jail_014`, `jail_016`, `jail_015`, `jail_017`, `jail_002`, `jail_les`, `jail_res`, `jail_004`, `jail_003`, `jailcelldoor`, `jail_lsb`, `jailp1` | 31 | 52 | 47 | 5+5+3 = 13 |
| ~~111~~ | **Done.** Broken bottles, jars and their shards, and the smashed chest: `mg_chst2`, `mg_brok1`, `mg_brok4`, `mg_brok2`, `mg_brok3`, `mg_chst1`, `mg_jar1`, `mg_jar2`, `alcbrok4`, `alcbrok1`, `alcbrok2`, `alcbrok3` | 12 | 30 | 76 | 5+5+3 = 13 |
| ~~112~~ | **Done.** Palace entrance hall and the king's chamber: `pikgchbr`, `pientbas` | 2 | 2 | 2 | 2+5+5 = 12 |
| ~~113~~ | **Done.** N'Gasta's carved stone doors: a horned figure and a winged crest: `ncdoort1`, `ncdoor1` | 2 | 2 | 15 | 2+5+5 = 12 |
| ~~114~~ | **Done.** Carved stone head, and the hexagonal rings and blocks near it: `cthand01`, `cthand02`, `cthead01` | 3 | 10 | 120 | 4+4+4 = 12 |
| ~~115~~ | **Done.** Palace kitchen: brick walls, stone cooking hood, curved plank gallery and stairs: `pikitchn`, `piktstrs`, `piktplat`, `piktplt1`, `picookhd`, `piktrail`, `piktsstr` | 7 | 7 | 4 | 3+5+4 = 12 |
| ~~116~~ | **Done.** Great catacomb doors: planks with iron bands, and halves of a carved sun: `ctdorw01`, `ctdoor86`, `ctdoor73`, `cc#80dr4`, `cc#80dr3`, `cc#80dr1`, `cc#80dr2` | 7 | 7 | 70 | 3+5+4 = 12 |
| ~~117~~ | **Done.** Catacomb dial: its ring of letters, wooden pointer, and the keyhole: `ctdial03`, `ctdial02`, `ctlock01`, `ctdial01` | 4 | 5 | 96 | 3+5+4 = 12 |
| ~~118~~ | **Done.** High-backed red Mages Guild chairs (row 91 of the [list above](#next-50), left out of the next 100): `redcave_mg_chr00`, `redcave_mg_chr01` | 2 | 5 | 62 | 3+5+4 = 12 |
| ~~119~~ | **Done.** Palace armory: timber walls, brick forge and weapon racks: `ar_rack`, `piarmory`, `piswgarm`, `ar_forge` | 4 | 4 | 66 | 3+5+4 = 12 |
| ~~120~~ | **Done.** N'Gasta's altars: a molded slab, a lid covered in carving, stone blocks: `ncblock2`, `ncblock3`, `ncaltar`, `ncaltlid` | 4 | 4 | 34 | 3+5+4 = 12 |
| ~~121~~ | **Done.** Catacomb pressure plates with an eight-pointed star, and the caverns' spike traps: `ctpada1`, `ctpad04`, `ctpad05`, `ctpad02`, `ctpad01`, `cv_trap1` | 6 | 17 | 7 | 4+5+3 = 12 |
| ~~122~~ | **Done.** Observatory furniture: bench, potted plant, quills, brass stands and canister: `ob_ers07`, `ob_ers09`, `ob_ers01`, `ob_ers02`, `ob_ers00`, `ob_ers10`, `ob_ers08`, `ob_ers06` | 8 | 15 | 94 | 4+5+3 = 12 |
| ~~123~~ | **Done.** Pans, pots, bucket, cask tap and grain stacks: `furnpan3`, `grainst1`, `furnpan0`, `furnpan1`, `furnpan2`, `icasktap`, `xbuckete` | 7 | 14 | 64 | 4+5+3 = 12 |
| ~~124~~ | **Done.** Observatory engines: bronze and red bowls, boilers and pistons: `ob_eng31`, `ob_eng16`, `ob_eng30`, `ob_eng27`, `ob_eng32`, `ob_eng06`, `ob_eng15`, `ob_eng35`, `ob_eng03`, `ob_eng34`, `ob_eng12`, `ob_eng11`, `ob_eng13`, `ob_eng01`, `ob_eng36`, `ob_eng33` | 16 | 16 | 414 | 4+2+5 = 11 |
| ~~125~~ | **Done.** Blue mosaic passages between the palace halls: `pibrthrn`, `piktthrn`, `pienthrn` | 3 | 3 | 9 | 2+5+4 = 11 |
| ~~126~~ | **Done.** Harbor tower's rooms: stone and plaster with timber stairs: `ht_001`, `ht_002` | 2 | 2 | 3 | 2+5+4 = 11 |
| ~~127~~ | **Done.** Brennan's cabin in the ship: `boatint`, `boatint2` | 2 | 2 | 29 | 2+5+4 = 11 |
| ~~128~~ | **Done.** Clavicus Vile's cottage, thatched, with the tree stump by it: `vr_house`, `ctre0000` | 2 | 2 | 16 | 2+5+4 = 11 |
| ~~129~~ | **Done.** Dwarven inner doors: bronze-framed quarters, stone leaves, and a jeweled arch: `dr_arch1`, `dr_dorf2`, `dr_dorf1`, `dr_dorb2`, `dr_dorb1`, `dr_dora6`, `dr_dora5`, `dr_dora4`, `dr_dora3`, `dr_dora2`, `dr_dora1`, `dr_edra2`, `dr_edra1`, `dr_xdoo2` | 14 | 14 | 130 | 4+4+3 = 11 |
| ~~130~~ | **Done.** N'Gasta's ingredients: Unicorn's Horn, Daedra Heart, Spriggan's Ear, Amber, Salamander, Pig's Sac, Saint's Hair: `xear`, `xsthair`, `xamber`, `xsally`, `xheart`, `xhorn`, `xpigsac` | 7 | 11 | 114 | 4+4+3 = 11 |
| ~~131~~ | **Done.** Patterned carpets: `mkcarp1` | 1 | 7 | 10 | 3+5+3 = 11 |
| ~~132~~ | **Done.** Dwarven stone bridges and their piers: `dr_brg05`, `dr_brg07`, `dr_brg01`, `dr_brg06`, `dr_brg04`, `dr_brg03`, `dr_brg02` | 7 | 7 | 12 | 3+5+3 = 11 |
| ~~133~~ | **Done.** Goblin rope bridge and its posts: `cv_brdg2`, `cv_brdg1` | 2 | 5 | 38 | 3+5+3 = 11 |
| ~~134~~ | **Done.** Gerrick's, the mapmaker's, Rollo's and the smugglers' den: walls, beams and tile borders: `gr_shop`, `cg_shop`, `sd_den`, `rr_rollo` | 4 | 4 | 4 | 3+5+3 = 11 |
| ~~135~~ | **Done.** Caravan camp: the round puzzle stone, the grave, the knob and the bench: `island_gypbench`, `gypgrave`, `gypknob`, `gyppuzle` | 4 | 4 | 91 | 3+5+3 = 11 |
| ~~136~~ | **Done.** Wanted posters, the mapmaker's third map, the plans and the loose notes: `xwanted`, `xplan`, `ob_ers04`, `ob_ers03`, `cg_map2` | 5 | 11 | 97 | 4+5+2 = 11 |
| ~~137~~ | **Done.** Dwarven light weapon, turning pad and steam pipe: `dr_pulp1`, `dr_stm01`, `dr_laser`, `dr_pad01` | 4 | 4 | 199 | 3+3+4 = 10 |
| ~~138~~ | **Done.** Great iron anchor: `ht_ankor` | 1 | 2 | 155 | 2+4+4 = 10 |
| ~~139~~ | **Done.** Road signs, the alchemist's sign and the jail's, with their lettering: `rdpost`, `rdsign1a`, `rdsign2c`, `alcsign`, `alcsign2`, `rdsign1b`, `rdsign2b`, `jailsign` | 8 | 9 | 138 | 3+4+3 = 10 |
| ~~140~~ | **Done.** Goblin gates: riveted planks and rusted iron frames: `cv_dor06`, `cv_spdr1`, `cv_spdr2`, `cv_dor02`, `cv_dor04`, `cv_dor03`, `cv_dor01` | 7 | 7 | 165 | 3+4+3 = 10 |
| ~~141~~ | **Done.** Goblin machine: cogwheel and three stone claws: `cv_hook2`, `cv_hook1`, `cv_hook3`, `cv_gear1` | 4 | 6 | 156 | 3+4+3 = 10 |
| ~~142~~ | **Done.** Silversmith's shop and back room: `ss_shop`, `ss_room` | 2 | 2 | 5 | 2+5+3 = 10 |
| ~~143~~ | **Done.** N'Gasta's bookcases, straight and bent: `nccase01`, `nccase03` | 2 | 2 | 32 | 2+5+3 = 10 |
| ~~144~~ | **Done.** Burnt rubble of the old quarter: `oq_rubbl` | 1 | 9 | 11 | 3+5+2 = 10 |
| ~~145~~ | **Done.** Gangway, the necromancers' dock and the palace footbridge: `ncdock01`, `gangway`, `pebridge`, `ncdockb1` | 4 | 5 | 25 | 3+5+2 = 10 |
| ~~146~~ | **Done.** Basins of the palace pools: `plpool2`, `plpool` | 2 | 4 | 12 | 3+5+2 = 10 |
| ~~147~~ | **Done.** Observatory telescope, its housing and the control seats: `ob_plt06`, `ob_tel01`, `ob_tel00`, `ob_plt3a`, `ob_plt02`, `ob_plt01`, `ob_plt4a`, `ob_tel03`, `ob_tel02` | 9 | 9 | 486 | 3+1+5 = 9 |
| ~~148~~ | **Done.** N'Gasta's tower rooms and their roof beams: `ncbeams`, `nctowr00` | 2 | 2 | 341 | 2+2+5 = 9 |
| ~~149~~ | **Done.** Catacomb water puzzle: channel, sun plates, pulley and blades: `ct_wtpzl`, `ct_pully`, `ctwtchan`, `ctwblade`, `ct_wtpd1`, `ct_wtpd2`, `ctwtdoor` | 7 | 13 | 3,312 | 4+1+4 = 9 |
| ~~150~~ | **Done.** Goblin huts and lookouts: green hide on yellow poles: `cv_stand`, `cv_roof`, `cv_post2`, `cv_house`, `cv_hous2`, `cv_hous3`, `cv_hous4`, `cv_hous5`, `cv_hous1`, `cv_post1` | 10 | 12 | 1,074 | 4+1+4 = 9 |

**Just missed** (9 points or fewer, most of them far from any path): wrecked ship in the caverns; heaps of gold in the catacombs; Dwarven mine cart, its track and loader; white banded pillars the player jumps between; bell tower's room, with its iron rings, board and ropes; harbor walls of red rock blocks; ring of campfire stones; Catacomb arches, tiled roof rings and fire pans; Dwarven ruin blocks, steps and cannon outside; Dwarven catwalks, rails, steps and chains; Palace district's walls, chimneys and fallen roof pieces; Palace rafters and roof posts.
The bodies of dead people ([creatures](#creatures)), water and falls are left out.

## <a id="next-200"></a>The last fifty, 2026-12-24

Everything the lists above leave out, scored the same way. Done when it was written: 830 of 1,526 placed models (54.4%) and 5,055 of 6,094 placed objects (83.0%).
With the rest of the lists above: 1,471 of 1,526 placed models (96.4%) and 6,021 of 6,094 placed objects (98.8%). With these fifty: 1,471 of 1,526 placed models (96.4%) and 6,021 of 6,094 placed objects (98.8%).

The rest stays as it is: water, falls and pools, which Skyrim's water covers; the bodies of dead people and animals ([creatures](#creatures)); sky and light shells; and test shapes.

| # | Entry | Models | Uses | Distance | Score |
|---|---|---|---|---|---|
| ~~151~~ | **Done.** Dwarven halls: green plates, and the caves under them: `dr_int06`, `dr_int07`, `dr_int08`, `dr_int10`, `dr_int12`, `dr_int13`, `dr_int14`, `dr_int15`, `dr_int21` | 9 | 9 | 3 | 3+5+5 = 13 |
| ~~152~~ | **Done.** Goblin caverns: the deeper halls: `cv_030`, `cv_031`, `cv_032`, `cv_034`, `cv_040`, `cv_041`, `cv_042`, `cv_043` | 8 | 8 | 4 | 3+5+5 = 13 |
| ~~153~~ | **Done.** Dwarven halls: red walls over the lava: `dr_int00`, `dr_int01`, `dr_int02`, `dr_int03`, `dr_int04`, `dr_int05`, `dr_int09`, `dr_int11` | 8 | 8 | 4 | 3+5+5 = 13 |
| ~~154~~ | **Done.** Goblin caverns: the mossy halls near the entrance: `cv_000`, `cv_001`, `cv_012`, `cv_020`, `cv_021`, `cv_022` | 6 | 6 | 3 | 3+5+5 = 13 |
| ~~155~~ | **Done.** Dwarven halls: the ribbed dome, observatory shaft and long hall: `dr_hall1`, `dr_int17`, `dr_int18`, `dr_int19`, `dr_int20` | 5 | 5 | 4 | 3+5+5 = 13 |
| ~~156~~ | **Done.** Catacomb rooms: the great chambers, vents and star floor: `ctroom02`, `ctroom03`, `ctroom04`, `ctroom05` | 4 | 4 | 3 | 3+5+5 = 13 |
| ~~157~~ | **Done.** Catacomb rooms with round roofs and vaults: `ctroom06`, `ctroom07`, `ctroom08`, `ctroom09` | 4 | 4 | 6 | 3+5+5 = 13 |
| ~~158~~ | **Done.** Palace bedrooms: blue and green paneled walls: `pibrmfrp`, `pirm01it`, `pirm01xt`, `pirm02xt`, `pirm03it`, `pirm03xt`, `pirm04it`, `pirm04xt` | 8 | 19 | 22 | 4+5+4 = 13 |
| ~~159~~ | **Done.** Observatory rune tiles, their pointer and the glowing window: `ob_angle`, `ob_run01`, `ob_run02`, `ob_run03`, `ob_run04`, `ob_run05`, `ob_run06`, `ob_run07`, `ob_run08`, `ob_run09`, `ob_run10`, `ob_run11`, `ob_run12`, `ob_win01` | 14 | 15 | 16 | 4+5+4 = 13 |
| ~~160~~ | **Done.** Catacomb halls: ribbed vaults over carved bands: `cthall02`, `cthall03`, `cthall04`, `cthall05`, `cthall06`, `cthall08`, `cthall09` | 7 | 14 | 2 | 4+5+4 = 13 |
| ~~161~~ | **Done.** Catacomb vaults with timbered ridges: `cc#45`, `cc#46`, `cc#47`, `cc#48`, `cc#49`, `cc#50`, `cc#52`, `cc#54`, `cc#56`, `cc#58`, `cc#59`, `cc#81`, `cc#88` | 13 | 14 | 3 | 4+5+4 = 13 |
| ~~162~~ | **Done.** Catacomb tunnels of white stone: `cc#11`, `cc#12`, `cc#13`, `cc#14`, `cc#15`, `cc#16`, `cc#1718`, `cc#20`, `cc#21`, `cc#6`, `cc#7`, `cc#8` | 12 | 13 | 3 | 4+5+4 = 13 |
| ~~163~~ | **Done.** Catacomb caves and round halls of cracked rock: `cc#5`, `cc#51`, `cc#53`, `cc#55`, `cc#57`, `cc#5a`, `cc#5b`, `cc#65`, `cc#84`, `cc#comb` | 10 | 10 | 3 | 4+5+4 = 13 |
| ~~164~~ | **Done.** Observatory halls: floors, gallery and control cases: `ob_int00`, `ob_int01`, `ob_int02`, `ob_int03`, `ob_int04`, `ob_int06`, `ob_int07`, `ob_tel04` | 8 | 10 | 64 | 4+5+4 = 13 |
| ~~165~~ | **Done.** Catacomb domed rooms with painted animals: `cc#31`, `cc#35`, `cc#36`, `cc#37`, `cc#38`, `cc#42`, `cc#43`, `cc#44` | 8 | 9 | 5 | 3+5+4 = 12 |
| ~~166~~ | **Done.** Palace blue room's lattice ceiling and glass roof, and the brick chimney: `piblrmlw`, `piblrmtp`, `pifrshft` | 3 | 9 | 3 | 3+5+4 = 12 |
| ~~167~~ | **Done.** Palace catacomb: white vaults with timber ribs: `picata00`, `picata01`, `picata02`, `picata03`, `picata04`, `picata05`, `picata06`, `picatarm` | 8 | 8 | 3 | 3+5+4 = 12 |
| ~~168~~ | **Done.** Catacomb shafts of brown rock, and the fire tunnels: `cc#22`, `cc#23`, `cc#24`, `cc#25`, `cc#26`, `cc#27`, `cc#28`, `cc#29`, `cc#32`, `cc#33`, `cc#34`, `cc#40`, `cc#41`, `cc#66` | 14 | 17 | 12 | 4+5+3 = 12 |
| ~~169~~ | **Done.** Dwarven floor dials and the black mirror: `dr_flr1`, `dr_flr2`, `dr_flr3`, `dr_flr4`, `dr_flr5`, `dr_mask2` | 6 | 14 | 10 | 4+5+3 = 12 |
| ~~170~~ | **Done.** N'Gasta's caverns: green stone halls and the rock round them: `ncnecr00`, `ncnecr01`, `ncrock`, `ncrock08` | 4 | 4 | 104 | 3+4+4 = 11 |
| ~~171~~ | **Done.** N'Gasta's open book, folded letter and bar: `ncbar01`, `ncbook01`, `ncitem03` | 3 | 3 | 92 | 2+5+4 = 11 |
| ~~172~~ | **Done.** Clavicus Vile's floating island, and the ring of campfire stones: `campfire`, `vr_isl00` | 2 | 2 | 48 | 2+5+4 = 11 |
| ~~173~~ | **Done.** Ropes and chains the player climbs and swings on: `rope_chainlnk_24`, `rope_chainlnk_29`, `rope_chainlnk_30`, `rope_chainlnk_32`, `rope_chainlnk_38`, `rope_chainlnk_42`, `rope_ropelink_120`, `rope_ropelink_28`, `rope_ropelink_32`, `rope_ropelink_36`, `rope_ropelink_40`, `rope_ropelink_42`, `rope_ropelink_45`, `rope_ropelink_46`, `rope_ropelink_51`, `rope_ropelink_56`, `rope_ropelink_60`, `rope_ropelink_80`, `rope_ropelink_96` | 19 | 29 | 256 | 5+3+3 = 11 |
| ~~174~~ | **Done.** Harbor blocks the player climbs: roofs, crates and the ruined corner: `hbbld04`, `hbjump01`, `hbjump02`, `hbjump04`, `stblg01c` | 5 | 5 | 19 | 3+5+3 = 11 |
| ~~175~~ | **Done.** Observatory engine parts: pistons, frames, plates and the great wheel: `ob_eng00`, `ob_eng02`, `ob_eng04`, `ob_eng05`, `ob_eng07`, `ob_eng08`, `ob_eng10`, `ob_eng17`, `ob_eng18`, `ob_eng19`, `ob_eng20`, `ob_eng22`, `ob_eng23`, `ob_eng24`, `ob_eng25`, `ob_eng26`, `ob_eng29` | 17 | 20 | 742 | 5+1+4 = 10 |
| ~~176~~ | **Done.** White banded pillars the player jumps between, their little temple's walls: `cv_a1`, `cv_a21`, `cv_a22`, `cv_a23`, `cv_a24`, `cv_b1`, `cv_b21`, `cv_b22`, `cv_b23`, `cv_c1`, `cv_c21`, `cv_c22`, `cv_c23`, `cv_pilr1`, `cv_pilr2`, `cv_pilr3` | 16 | 31 | 355 | 5+2+3 = 10 |
| ~~177~~ | **Done.** Dwarven ruin blocks, steps, gear and cannon outside: `dr_blc01`, `dr_blc02`, `dr_blc03`, `dr_blc04`, `dr_blc05`, `dr_blc06`, `dr_exgr1`, `dr_exma`, `dr_expad`, `dr_exrb1`, `dr_exrb2`, `dr_exrb3`, `dr_exrb4`, `dr_exst1`, `dr_exst2` | 15 | 20 | 446 | 5+2+3 = 10 |
| ~~178~~ | **Done.** Palace district's walls and chimneys: `jc_chim1`, `jc_chim2`, `jc_wal00`, `jc_wal0a` | 4 | 11 | 257 | 4+3+3 = 10 |
| ~~179~~ | **Done.** Catacomb halls of dark stone, and their hexagon: `cthal73a`, `cthall07`, `cthall10`, `ctledg01`, `ctledg02`, `ctledg03`, `ctledgf1`, `ctledgf2` | 8 | 9 | 135 | 3+4+3 = 10 |
| 180 | Catacomb roof ring of tiles, fire pan, iron brackets, daggers and rope: `ctledge1`, `ctledge2`, `ctledge3`, `ctroof01`, `ctroof02`, `ctrope01`, `ctsupp03` | 7 | 19 | 520 | 4+1+4 = 9 |
| ~~181~~ | **Done.** Wrecked ship in the caverns, its roof and planks: `cv_debr1`, `cv_debr2`, `cv_debr3`, `cv_ship1`, `cv_ship2`, `cv_ship3`, `cv_ship4`, `cv_ship5`, `cv_ship6` | 9 | 19 | 2,264 | 4+1+4 = 9 |
| ~~182~~ | **Done.** Catacomb great shaft: its tower, rings, column and stairs: `cc#72`, `cc#73`, `cc#74`, `cc#75`, `cc#76`, `cc#77`, `cc#78`, `cc#79`, `cc#80`, `cc#83`, `cc#86`, `ctring01` | 12 | 15 | 3,740 | 4+1+4 = 9 |
| ~~183~~ | **Done.** Goblin caverns: the queen's hall, green pools and passages: `cv_050`, `cv_051`, `cv_052`, `cv_053`, `cv_054`, `cv_055`, `cv_056`, `cv_057`, `cv_pass` | 9 | 9 | 390 | 3+2+4 = 9 |
| ~~184~~ | **Done.** Heaps of gold in the catacombs: `cc#gold1`, `cc#gold2`, `cc#gold3`, `cc#gold4`, `cc#gold5` | 5 | 7 | 354 | 3+2+4 = 9 |
| ~~185~~ | **Done.** Dwarven mine cart, its track and loader: `dr_cart`, `dr_load1`, `dr_load2`, `dr_load3`, `dr_trak1`, `dr_trak2`, `dr_trak3` | 7 | 7 | 434 | 3+2+4 = 9 |
| ~~186~~ | **Done.** Dwarven signs, with their lettering: `dr_sign`, `dr_sign2`, `dr_sign3` | 3 | 4 | 342 | 3+2+4 = 9 |
| ~~187~~ | **Done.** Catacomb moving stones, blocks, claws and wedges: `access`, `catador2`, `cavfak01`, `cc#1`, `cc#1a`, `cc#42b`, `cc#44clw`, `cc#9`, `cc#90`, `cc#9192`, `cc#93`, `cc#94`, `cc#95`, `cc#96`, `cc#97`, `ctblock1`, `ctblock2`, `ctscrd01` | 18 | 30 | 510 | 5+1+3 = 9 |
| ~~188~~ | **Done.** Palace roof trusses and posts, and the old plank: `2x4`, `pirafter`, `pirlpost`, `pirlpst2` | 4 | 25 | 770 | 5+1+3 = 9 |
| ~~189~~ | **Done.** Bell tower: its room, iron rings, board and ropes: `bt_board`, `bt_ring`, `bt_rop1`, `bt_rop2`, `bt_rop3`, `bt_rop4`, `bt_towr` | 7 | 11 | 371 | 4+2+3 = 9 |
| ~~190~~ | **Done.** Harbor walls of red rock blocks: `hbwall02`, `hbwall05`, `hbwall06`, `hbwall07`, `hbwall08`, `hbwall09`, `hbwall10` | 7 | 7 | 242 | 3+3+3 = 9 |
| ~~191~~ | **Done.** Palace planter boxes, swamp steps, parrot's perch and chandelier rope: `cg_box`, `gr_bin1`, `gr_bin4`, `perch`, `piswamsp`, `plchnrpe` | 6 | 8 | 100 | 3+4+2 = 9 |
| ~~192~~ | **Done.** Cavern spikes, mossy boulder and roots: `crak0000`, `crak0023`, `crak0024`, `cv_rock1`, `cv_spr1`, `root` | 6 | 14 | 482 | 4+1+3 = 8 |
| ~~193~~ | **Done.** Dwarven catwalk, rails, steps, chain and beam: `dr_beam1`, `dr_catw1`, `dr_chn01`, `dr_rail1`, `dr_rail2`, `dr_step1`, `dr_step2` | 7 | 12 | 476 | 4+1+3 = 8 |
| ~~194~~ | **Done.** Goblin cages on chains: rusted plate and studded bars: `cv_cage3`, `cv_cageb`, `cv_cgchn`, `cv_lite6`, `cv_rope`, `newcage` | 6 | 11 | 471 | 4+1+3 = 8 |
| ~~195~~ | **Done.** Skull chandelier with candles: `ncchand` | 1 | 1 | 866 | 1+1+5 = 7 |
| ~~196~~ | **Done.** Great claws round N'Gasta's tower: `nt_claw3`, `nt_claw4` | 2 | 3 | 1,239 | 2+1+4 = 7 |
| ~~197~~ | **Done.** Palace roofs, domes and bridge outside: `pefrcrbs`, `pefrltbs`, `pefrrtbs`, `peftbrbs`, `pesmtowr` | 5 | 6 | 1,393 | 3+1+3 = 7 |
| ~~198~~ | **Done.** Palace district's fallen roof pieces: `jc_bl09a`, `jc_bl09b`, `jc_bl09c`, `jc_bl09d`, `jc_bl09e`, `jc_bl09f`, `jc_bl09g`, `jc_bl09h`, `jc_bl09i`, `jc_bl09j`, `jc_bl09k`, `jc_bl09l`, `jc_bl09m`, `jc_bl09n`, `jc_bl09o` | 15 | 15 | 744 | 4+1+2 = 7 |
| ~~199~~ | **Done.** Roofed brick well at the palace works: `pewell00` | 1 | 1 | 2,456 | 1+1+4 = 6 |
| ~~200~~ | **Done.** Ship's rope coil and pole, market and hideout lines: `hbline01`, `hi_line1`, `mkrope1`, `ts_ropeh`, `ts_rp` | 5 | 6 | 583 | 3+1+2 = 6 |

## <a id="last-ones"></a>The last ones (12-24)

Every model the export's records name was compared with the files of the pack. These were all that was left to remodel;
with them the list covers the whole game.

| # | Object | Models |
|---:|---|---:|
| ~~201~~ | **Done.** The two bone keys: `rgitem80`, `rgitem81` | 2 |
| ~~202~~ | **Done.** Observatory and ruin pipes and vents: `dr_pip07`-`dr_pip10` | 4 |
| ~~203~~ | **Done.** Observatory engine on its long pipe: `newob_37` | 1 |
| ~~204~~ | **Done.** Dwarven water spouts: `dr_wa01`, `dr_wa02` | 2 |
| ~~205~~ | **Done.** Palace railing: `railing` | 1 |
| ~~206~~ | **Done.** Lake bed on N'Gasta's isle: `nclake01` | 1 |
| ~~207~~ | **Done.** Dead rat (`rat`): left as it is. The only one is sealed inside the observatory telescope's foot, the marker its lift is fastened to (`OB_PLT08`); nobody can see it | 1 |
| ~~208~~ | **Done.** Effects of light: `lasra001`, `beama001`, `efcta001` | 3 |

Not remodeled, and why: the serpents (`x_serpnt`, `serpa001`) and the boatman (`bmana001`) are [rigged models](#creatures); the dead guards
(`gardded1`-`4`), Kithral (`kitha001`) and Voa (`voa0000`) are [dead actors](../commentary/tes4_export_redguard.md#dead-creatures); `RGWater_*` falls, streams and pools are already Skyrim water;
`cv_sky` and `ob_ext13` are flat sky colors; `ob_plt00` and `ob_ory13` are small colored cubes the makers left; the
door and `spot_*` models are triggers with nothing to draw.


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
