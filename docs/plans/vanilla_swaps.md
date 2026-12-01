# Plan — Vanilla swaps: creatures, ingredients, harvestables, items

**Status: PLAN.** The review tool (`tools/audit/vanilla_swap_review.py`) is
built; the curated table, the ESP builder and the GUI are not.

Supersedes the shipping design in [vanilla_creature_swap.md](vanilla_creature_swap.md)
and [vanilla_item_swap.md](vanilla_item_swap.md), whose analysis (variant
splitting, size gate, rejected rows) still stands. The old
`vanilla-creature-override` branch (one commit, `644d1641`, 714 commits behind
master in 2026-11) holds a working creature-only ESP builder on the old Tk GUI;
its builder, variant split and tests are ported by hand, its GUI and
`nif_preview.py` are not (`tools/nif/nif_render.py` replaces the latter).

## Decisions (user, 2026-11-26)

| Question | Answer |
|---|---|
| Who picks matches | **We curate, like hybrid mode.** The first version ships a fixed, reviewed table; the user does not tick rows |
| Ingredients / items | Model swap (`MODL` + `OBND`) on the converted record; FormID, name, value, effects and scripts stay |
| Harvestables | **Full replacement**: placed plants point at the vanilla `FLOR`, which yields the vanilla ingredient |
| Creature scale | **Source scale** is kept on the swapped actor |
| DLC | Dawnguard.esm and Dragonborn.esm are allowed masters (every SSE install has them); dumps in `references/Dawnguard.esm`, `references/Dragonborn.esm` |

## Mechanism

A separate `<Plugin> - Vanilla Swaps.esp` per plugin overrides the converted
records at their own FormIDs, so the main ESM never changes and there is no
FormID drift. Creatures override `NPC_.RNAM` (vanilla race) and insert `WNAM`
(vanilla skin, which carries coat color). Rows are keyed on the **source mesh
path** (skeleton + base body for creatures, model path for items), so any mod
reusing Oblivion or Morrowind meshes inherits the swap; names only generate
candidates.

## <a id="review-page"></a>Review page

```bash
python -m tools.audit.vanilla_swap_review -f Oblivion.esm -f Morrowind.esm [--kinds creature,ingredient,flora,item]
```

Writes `temp/vanilla_swap/index.html`: one card per (source model, vanilla
model), vanilla on the left and source on the right, both drawn at ONE scale
from two yaws, with each side's bounds and warnings (`size xN` past 2x either way,
`axes differ` when the sorted extents agree but the axes do not).

Two curation passes. Every candidate is first judged by eye and its verdict
stored in `tools/audit/vanilla_swap_verdicts.json` (card key → approve/deny +
reason): denied when the design differs (Skyrim's glazed Nord tableware for
Morrowind or Oblivion ware, a bowl of salts for a loose pile, a wooden spoon
for a silver one, a coat that does not match). The page lists only the
approved pairs, each starting **denied**, for the user to approve with A;
"Download decisions" saves `vanilla_swap_decisions.json`, the input to the
curated table. `candidates.json` keeps every card's source FormIDs and vanilla
global ids. A card whose render changes (renderer fix) must be re-judged.

Candidate rules:

- **Names** compare as word sets after dropping decorations (`Cap`, `Sprig`,
  `Grain`, ...) and plural `s`, or run together (`Bonemeal` = `Bone Meal`), or
  through a tiny alias list (`Mutton` = `Leg of Goat`). A name of qualifiers
  alone (`Silver`, `Clay`, `White`, ...) matches nothing (`White Seed Pod` is
  not `White Cap`). A `~` match is the source name plus one word (`Timber Wolf`
  → Wolf), or the vanilla name plus one qualifier (`Ladle` → Wooden Ladle);
  never the vanilla name plus a noun (`Wraith` is not `Ice Wraith`, `Orange` is
  not `Orange Dartwing`). A source model with any exact match drops its `~` ones.
- **Food crosses record types:** Oblivion and Morrowind file food as INGR,
  Skyrim as ALCH.
- **Harvestables:** an Oblivion `FLOR` by its `PFIG`; a Morrowind plant is a
  respawning `CONT` whose every item is an ingredient directly or through a
  leveled list. The export keeps only the respawn bit of TES3 `CONT` flags and
  drops **organic**, the authored plant flag — the shipping pass should export
  it instead of relying on the respawn+ingredients test.
- **Creatures:** one card set per source *look* (skeleton + body-part set), not
  per skeleton — shared skeletons merged unlike creatures. Names come from
  vanilla `NPC_` that own their race (no traits template) on creature races:
  not playable or child (RACE `DATA` flags at byte 32, bits 0 and 2) and not on
  the human skeleton (`Actors\Character\`), which drops Dremora — the
  `Mehrunes Dagon` exact match was Skyrim's voice-only Dagon on DremoraRace.
  The folder table in `tes5_import/actors/vanilla_creature_swap.py` adds its
  `exact` rows only; its `near` rows (mountain lion → sabre cat, ogre → giant,
  rat → skeever, zombie → draugr) are different creatures.
- **Creature variants:** a matched race expands to every skin (race `WNAM` and
  each non-unique own-race NPC's `WNAM`) and gender (`MOD2`/`MOD3`, one
  `male+female` entry when identical) of every race sharing its mesh or
  skeleton **and** a name word the source creature is itself called — so all
  three bear coats (alternate textures in the armature's `MO2S`/`MO3S`: count,
  then name length, name, TXST id, index) and the Frost Troll's `Troll.nif`
  beside the standard troll's `BlackTroll.nif`, but not the White Stag on the
  deer mesh, and not fox, Ash Spawn or draugr on shared skeletons (taking the
  words of every vanilla NPC let draugr in through the unique "Haknir
  Death-Brand"). A variant is every armature of the skin that dresses the race,
  drawn together (Shadowmere is body + glowing eyes). Every variant is kept,
  ranked by silhouette IoU less mean-color distance (vanilla brightness evened
  by the median vanilla/source ratio: Skyrim textures are authored darker). Card titles lead
  with the skin EditorID: Skyrim's NPC names contradict its coats (the
  `Cave Bear` NPC wears `SkinBearBrown`).
- **Deer:** Skyrim has no antlerless deer — its `Deer` (caribou-like) is one
  antlered model for both genders and the female elk has small antlers — so
  Oblivion's doe has no match.
- **Nehrim** names are German, so name matching does not reach it; its records
  on Oblivion meshes inherit Oblivion's decisions through the mesh key.

Vanilla models come from `references/Skyrim Meshes`, else are read from the
vanilla `Skyrim - Meshes*.bsa` / `Skyrim - Textures*.bsa` into
`temp/vanilla_swap/vanilla/` for rendering only. SSE packs the DLC assets
into those same archives.

Rendering (`tools/nif/nif_render.py`) must match the game or the verdicts are
wrong: Skyrim gems are a grey-noise texture tinted by **vertex colors** (shader
flag `SLSF2_Vertex_Colors`), alpha tests use the property's own threshold (the
troll's is 100, not 128), refraction planes carry a normal map as their "diffuse"
and are skipped, and some authored texture paths carry a build-machine prefix
(`dlc02\build\pc\data\textures\...`). Environment maps are not drawn, so
mirror-like surfaces (diamonds) render darker than in game.

## <a id="sources"></a>Candidate sources beyond names

- **UESP cross-game pairs.** UESP's Lore pages (Bestiary, Flora, cuisine) give
  each thing one entry whose template fields link its page in every game; a
  template-field line linking a Morrowind/Oblivion page and a Skyrim page is
  UESP saying they are the same thing, under any name (Centurion Sphere →
  Dwarven Sphere, Steam Centurion → Dwarven Centurion, Tusked Bristleback →
  Bristleback). `tools/generators/gen_uesp_cross_game_pairs.py` streams the dump
  in `references/UESP` once into `tools/audit/uesp_cross_game_pairs.json`
  (276 rows); prose lines are skipped. A row counts only when both names
  resolve to records, which drops the artifact and dialogue noise. Match
  quality `uesp` ranks between `~` and `=`.
- **Potions.** Morrowind files its drinks (Sujamma, Shein, Flin, Mazte) and
  Oblivion its potions as ALCH; the `potion` kind matches them against vanilla
  ALCH and INGR. Ingredients also match vanilla MISC (Morrowind's Netch Leather
  ingredient is Dragonborn's crafting item).

## <a id="ingredients-by-name"></a>Ingredients: the name is enough (user, 2026-11-28)

An ingredient does not need to look like its source: an identical name, or a
UESP cross-game pair, puts the card on the page regardless of the per-card
verdict (`same_ingredient`). "Identical" drops decoration words from the
source name only (`Fly Amanita Cap` = Fly Amanita, `Wheat Grain` = Wheat),
never from the vanilla one (`Poison` is not Poison Bloom). Cards group source
records by model, and records sharing a model need not share a name
(Morrowind's `Rat Meat` uses the Human Flesh model, `Muffin` the bread's); each
card's `matched` list names the records whose own name matched, and the swap
builder swaps only those. Of Morrowind's 87 ingredients, 23 have a Skyrim
counterpart this way; most of the rest (comberry, marshmerrow, kwama eggs,
saltrice, the lichens, corprusmeat) exist in no Skyrim master.

## <a id="statics"></a>Statics (Morrowind furniture, containers, lights)

Dragonborn's Morrowind look is mostly furniture and lighting, not pottery: the
SSE archives hold one Dunmer pot (`dlc2darkelfurn01.nif`), six Dunmer lanterns,
and Dunmer beds, bench, chair, throne, crates, shelves and tables, plus
Redoran/Telvanni banners (2026-11 census of `Skyrim - Meshes*.bsa`). Statics
have no names, so a Morrowind STAT, LIGH or non-respawning CONT model pairs
with every Dragonborn clutter/furniture record (`dlc02\clutter|furniture`)
sharing an object word between the source file name/EditorID
(`furn_de_p_chair_01`) and the Dragonborn EditorID split on camelCase
(`DLC2DarkElfChair01`), less words that place or describe (`dark`, `elf`,
`round`, `wall`, ...); substring matching on the lowercased archive names
matched "ent" and "ing" everywhere. Each source model keeps its best three by
look. Architecture is left out: modular kit pieces swapped one by one would
stop lining up.

## <a id="placement"></a>Placement: size, turn and origin

A model swap keeps every placed reference's position, rotation and scale, so the
vanilla model must sit like the source one. `fit_tags` compares the two boxes
(min and max xyz in each model's own space): `size` past 1.5x on an axis,
`turned` when the clearly-longest axes differ, `origin <axis>` when the centre
sits a quarter of the size apart relative to the origin. Measured on the first
110 approved pairs: only 12 of 49 items and 3 of 19 ingredients are clean.
Skyrim plates, buckets and tankards have their origin at the base where Oblivion
and Morrowind centre theirs (the swap floats half a plate above the table);
Oblivion's knife, lockpick and spoon lie along another axis; Skyrim's carrot,
wheat and quill stand where the source lies flat (z x9.9, x21, x80). Physics
clutter placed overlapping a surface is pushed out when the cell's Havok wakes.
Creature `turned` tags are mostly bind-pose noise (arms out); actors stand on
their origin.

## Work order

1. Review rounds on the page until every card is decided.
2. Curated table from the decisions (source mesh key → vanilla gid, skin for
   creatures), each FormID checked against the dumps.
3. ESP builder (ported), with a test that FormIDs are unchanged and only the
   swapped fields differ.
4. Harvestable full replacement: re-point placed references (REFR `NAME`) to
   the vanilla `FLOR`.
5. GUI: the ESP builds after import and installs with the plugin.
6. Build, then before/after on the headless test instance.
