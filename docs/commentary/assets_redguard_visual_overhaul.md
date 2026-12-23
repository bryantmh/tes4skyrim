# Redguard Visual Overhaul

**Code:** `assets/redguard/visual_overhaul/`: `remodel.py` (the shared build), `refine.py`, `skins.py`, `parts.py`,
`foliage.py`, `review.py`, and one folder per model family with its `build.py` and README.

## <a id="why"></a>Why it exists

Redguard is a small, simple game: low-polygon models, 8-bit palette textures with no lighting maps, and a few
hundred distinct props. The conversion keeps that look faithfully, which is right for the base mod. Running in
Skyrim, though, the same places can carry far more detail than the 1998 engine could draw. The overhaul is the
**optional** layer that raises the visual fidelity: remodeled meshes with Skyrim's lighting shader (diffuse plus
normal map, specular, glossiness) and new textures, installed over the converted game. Leaving it out gives the
faithful conversion; installing it changes no record, script or placement, only how some models look.

Which models to remodel, and which a vanilla Skyrim mesh should replace instead, is ranked in
[redguard_remodel_priorities.md](../plans/redguard_remodel_priorities.md) (usage times benefit, whole families).

## <a id="how"></a>How a remodel replaces a model

- **Loose overrides.** The overhaul is its own mod, `output/Redguard Visual Overhaul`: loose `meshes/` and
  `textures/` that win over `Redguard.bsa`. It ships no plugin, so it can be added or removed at any time.
- **Same path, new render geometry, original collision.** Each family's `build.py` reads the converted NIF from
  `output/Redguard.esm/Redguard.bsa` (`model_references`) as its base form, and `nif_export.replace_geometry` swaps
  its render shapes for the remodel while keeping the converted Havok collision byte for byte. The player still
  walks on and bumps into exactly what the conversion built, so navmesh and placement stay valid.
- **Textures** go to `textures/redguard/<family>/` (`palm_remodel`, `harbor_boats`, `island_plants`,
  `rope_bridge`, `harbor_wall`, `hunding_overhaul`) with a
  `_n` normal map beside each diffuse; nothing reuses the palette textures.

## <a id="paths"></a>Which paths a remodel writes

The export writes models that draw alike once and keeps the first path
([one copy](tes4_export_redguard.md#one-copy)), so a model's path is not predictable from its scene: after that
change the four palm models live at `redcave/palmtr01`, `redcave/palmtr02`, `island/palmtr03` and
`island/palmtr04`, and `boat3up` only at `island/boat3up`. A build therefore names **models**, not paths:
`model_references` finds every `meshes/redguard/<folder>/<name>.nif` the archive holds for each name and the
build replaces all of them (a model still drawn differently under two palettes keeps two paths, and both get the
remodel). `publish` writes the files and first deletes that family's meshes the archive no longer holds, so a
rebuild after a conversion change leaves no orphaned override behind. Build against a fresh
`Redguard.bsa`: the paths come from it.

## <a id="contents"></a>Contents

| Family | Models | Status |
|---|---|---|
| `palms` | `palmtr01`–`palmtr04` | in the overhaul, [refined](#foliage) |
| `boats` | `boat3up` (covered skiff), `boat4up` (red cutter), `boat5` (green cutter) | in the overhaul, [refined](#refining) |
| `plants` | `plant000`–`plant004` | in the overhaul, [refined](#foliage) |
| `bridge` | `ncplak01`, `ncpole01`, `nc_rope`, `nc_ropek` (swamp rope bridge) | in the overhaul, [refined](#refining) |
| `harbor_wall` | `hundwl01` (approach wall beside Hunding) | in the overhaul, [refined](#refining) |
| `hunding` | `hunding` (statue with its chamber) | in the overhaul, by [cage sculpting](#cage-sculpting); its piece of the approach wall is refined |

## <a id="refining"></a>Refining: the source's own triangles, split and rounded

**Code:** `refine.py`, `skins.py`, `parts.py`, `remodel.py`, `ao_blender.py`.

Like cage sculpting, a refined model starts from the source mesh, so its outline is the source's. It differs in the
skin: the source UVs are kept and the skins tile. One baked 4096 atlas over a 1,700-unit boat holds about 1.5 texels per
unit, which is soft underfoot on a deck; a redrawn 128-pixel source page at 1024 holds about 5.

1. **Form.** `Shell.rounded` splits the source triangles and bulges them into the curve their neighbors suggest; edges
   sharper than the crease angle stay. Shared edges split alike, so nothing cracks.
2. <a id="redrawn-textures"></a>**Redrawn textures.** `skins.redraw` sorts each source pixel into the materials the page
   paints (red paint, ochre, gilt, glass), draws every material's outline again smoothly at 8x, and fills it with its own
   grain, height and gloss. `plank` cuts boards, butt joints and nails; `wear_paint` and `grime` age it. Thin painted
   seams break the outlines up, so a small median filter (`clean`) removes them first. Where a pattern is too coarse
   to trace (the cutters' chevrons), it is drawn on the source's own spacing instead.
3. **Laid parts.** `Shell.locate` inverts the UV mapping, so window bars, scrolls, frames and hinges stand as geometry
   exactly where the page paints them. `Shell.border` gives the line where two pages meet (rails, wales) and
   `Shell.contour` a line at any texture value (the skiff's waterline and hoops).
4. **Occlusion** is baked by Blender into vertex colors, because tiling skins cannot hold it.

## <a id="foliage"></a>Foliage: every source leaf regrown on its own outline

**Code:** `foliage.py`, `palms/build.py`, `plants/build.py`.

A source leaf is two to ten flat triangles per side, and each side has its own page. `read_leaf` turns the outline into a
left edge, a right edge and a midrib from base to tip, and `leaf_rows` fills them with a smooth folded leaf.
`frond_rows` runs leaflets from the midrib to the same edges instead. The two sides sit 0.6 units apart: when they
coincided, the occlusion bake darkened both, and they would flicker against each other in game.

Leaf skins use soft lighting (`Look.through`): the diffuse map again in texture slot 2 and `lighting_effect_1` 3.0, copied
from vanilla `reachfern01.nif`. Without it, leaves between the player and the sun rendered nearly black.

## <a id="cage-sculpting"></a>Cage sculpting: the source mesh is the base form

**Code:** `cage_sculpt.py`, `surface_nets.py`, `bake_blender.py`, `hunding/sculpt/`.

A remodel must keep the source's silhouette, so the source model can stand in as its distant LOD and nothing about the
design is invented. The first Hunding model was built from primitives and drifted from the source everywhere
(helmet, robe, goblin, chamber). Cage sculpting starts from the source mesh instead:

1. **Form.** The converted NIF's triangles, capped where they are open, become a signed distance field (`Cage`).
   Blurring that field rounds the boxes into limbs and cloth; each region has its own radius.
2. **Detail.** Redguard's sculpting is in its textures, and their UVs are planar projections (fit error 0.00 on the
   cuirass, greaves, goblin and shield). So a feature traced on the texture has an exact world position. Plates
   are traced as groove lines (`relief.py`); faces, fingers and trims are blended strokes (`Clay`).
3. **Game mesh.** The field is meshed twice (`surface_nets.py`). The coarse mesh is reduced and cut into charts that each
   face one way, projected flat, and any chart that covers itself is split (overlaps bake as dark flecks). The fine mesh
   bakes the normal, color and gloss maps onto it.
4. **Chamber.** A room inside a model is a cage of its own, sculpted from outside it (`room.py`). The figure's skin is
   kept at least 9 units thick around it; without that the robe's folds cut 4 units into the chamber.

Measured on Hunding: 537 source triangles became 72,010; silhouettes overlap the source by 95.0-98.5% over five views.

## <a id="choosing"></a>Choosing it, and the pack users download

**Code:** `tes4_export/redguard_overhaul.py`, `core/gui/redguard.py`, `pack.py`, `core/release_assets.py` (`pinned_pack`).

Users never build the remodels: that takes Blender and an already converted Redguard. The window asks for Vanilla or
Visual overhaul (`redguardModels` in `conversion_config.json`; `--redguard-models` for one run), and Redguard's Meshes
step then does the work:

- **Overhaul:** downloads `redguard_overhaul.zip` from the release named in `tes4_export/redguard_overhaul.json` into
  `redguard_overhaul/`, checks its SHA-256, and unpacks it into `output/Redguard Visual Overhaul`. Each model goes to every
  folder this export holds it in ([paths](#paths)). When the pack cannot be had, the step fails and stays owed, rather
  than passing Redguard's own models off as the overhaul. Choosing the overhaul is the consent to download, so the
  navmesh cache's download setting does not apply; `TESCONV_NO_CACHE_DOWNLOAD` does.
- **Vanilla:** removes the files a pack put there, by the list the unpack recorded. Files put there by hand stay.
- **No answer yet:** touches nothing, so a command-line build keeps a locally built overhaul.

[Grass](tes4_export_redguard.md#grass) belongs to both.

After a family changes, build it, run `python assets/redguard/visual_overhaul/pack.py`, and commit the pin with the
sources. Pushing that commit to master uploads the pack ([pack releases](core_gui.md#pack-releases)).

The first from-scratch models (`Harbor Boats.blend`, `Redguard Palms.blend`, `Hunding Statue.blend`, 77 MB) are ignored by
git: no build reads them.

## <a id="building"></a>Building

From the repository root (Blender 4.5 is found in `temp/blender-4.5.17-windows-x64`, or pass `--blender`):

```powershell
python assets/redguard/visual_overhaul/<family>/build.py        # palms, boats, plants, bridge, harbor_wall, hunding
python assets/redguard/visual_overhaul/boats/build.py --models boat4up --meshes-only
python assets/redguard/visual_overhaul/review.py boat4up palmtr01 --out temp/review   # source above, remodel below
python assets/redguard/visual_overhaul/review.py boat4up --only-new --focus 0,760,170,420 --views 215:10
```

`review.py` reads the shipped NIF and textures, not the build's memory, and prints how much of the outline is shared.
Boats score 86-93%, the wall and the statue 95-98%, the bridge parts 74-96%. Palms (51-66%) and plants (63-86%) score lower because
feathered and curved leaves cover the flat facets only in part.

Install with `python -m tools.release.vortex_install "Redguard Visual Overhaul"`; it loads after the Redguard conversion.
The mod has no plugin, so `ROLES` in `core/gui/install_mods.py` names it.
