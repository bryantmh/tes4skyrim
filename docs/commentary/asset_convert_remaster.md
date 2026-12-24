# Oblivion Remastered's item models

**Code:** `asset_convert/remaster/` (`install.py`, `package.py`, `game_files.py`, `materials.py`, `item_models.py`), `core/gui/remaster.py`

An option for `Oblivion.esm` and `Nehrim.esm`: their ingredients, potions, misc items and clutter statics are
drawn with the models of the player's own Oblivion Remastered. Off by default. Nothing read from that game may be shipped.

## <a id="step"></a>The step

`--remaster-only`, chosen by `itemModels` (`original`, `remaster`) and `remasterPath` in the config (the window's Change
button; `--item-models` and `--remaster-dir` for one run). It runs after the pack, reads the converted meshes from the
archives, and writes a loose mod for each game, `output/Oblivion Remastered Items` and `output/Nehrim Remastered Items`,
which wins over that game's archives. So turning it on or off never converts the 20,000 other meshes again. Any run with
the Meshes step runs it too, since a redrawn model carries the converted model's collision. With the original models
chosen, the step deletes the mod.

`retoc` unpacks the game (MIT license, `trumank/retoc` 0.1.5). The converter downloads the official release, pinned by
SHA-256 in `retoc.json`, and keeps it in `remaster/`. At first use `retoc` fetches the Oodle library itself and
checks its hash. Each run of it reads the game's whole index (about 3 s), so one run takes many `-f` filters, each a full
package name. The unpacked files are deleted when the step ends.

## <a id="items"></a>Which mesh a model gets

- The remaster's copy of `Oblivion.esm` says which items use which model, so Nehrim's own EditorIDs do not matter. Of
  Nehrim's 410 item models, 363 are at one of those paths, and all but two of those (a retextured Varla stone and a hoe)
  have the same shape and texture as Oblivion's. Its own models have other paths and stay.
- An item's form Blueprint `Forms/**/BP_<EditorID>` names its meshes. Without one, `SM_<file name>` under `Art/`.
- A model gets the mesh that more than half of its items use alone. `potion01` serves 140 potions, one of whose forms adds a
  brandy bottle; `potionpoison` serves 83, 9 with another bottle. The other models with several meshes are put together from
  them (chest and lid, crystal ball and stand, chain doll) and stay.
- Of the statics, only those under a `clutter/` folder.
- Only the drawn shapes change (`render_shapes.replace_geometry`): collision, inventory marker and flags stay byte for
  byte, so records, FormIDs and navmesh are untouched.

What keeps its original model:

- **Anything that moves, burns or glows** (`item_models.still`): the converted model may hold only the block types in `STILL`,
  one Havok body and no constraint. Particles, billboards, effect shaders, controllers, behavior graphs, hinges and shapes
  that give off light all fail it. Redrawn without this rule, candles, wall sconces and candlesticks lost their flames. A
  block type nobody thought of keeps the original too.
- Crystals, liquids, ghosts and layered stone or wood (`M_layered_base`), and recolors that are not read ([below](#colors)).
- Items drawn from several meshes, and remade meshes whose box differs by more than 15% of the model's diagonal
  (garlic, radish), which would float or sink on the converted collision.
- Meshes whose plain LOD lacks a whole part (below).

A model with a two-sided shape is redrawn two-sided: the remade tapestries are single sheets too.

Built 2026-12-24 (models redrawn, of those the game has):

| | Oblivion | Nehrim |
|---|---|---|
| Redrawn | 585 of 911 | 515 of 780 |
| Ingredients, potions, misc items, clutter statics | 119, 15, 207, 264 | 95, 15, 196, 221 |
| Not one color and one normal texture | 182 | 147 |
| Moves, burns or glows | 85 | 66 |
| Another size | 24 | 20 |
| Several meshes, or none | 21 | 19 |
| Recolor not read | 13 | 12 |
| Lacks a part | 1 | 1 |
| Median triangles | 331 to 1283 | 344 to 1263 |
| Size of the mod | 936 MB | 788 MB |

(A model that serves two record types counts in both.)

## <a id="files"></a>Reading the game's files

- **Geometry:** a cooked static mesh holds a plain first LOD (hundreds to a few thousand triangles for an item). NIF =
  (x, -y, z) / 1.42875. A material slot is saved as bytes `00 09` and the material's import number.
- A package can hold a larger export than its mesh (the physics body of the anvil and the shears), so the mesh is the export
  named after the package.
- Mesh sections are not always saved in index order. Together they must draw the whole index buffer. Reading them only in
  order made 143 of 146 complete meshes look as if a part was missing, every planter's pot among them.
- That LOD is Unreal's reduction of the full Nanite mesh and can drop a material slot entirely, so the slots are
  compared with the drawn sections. The full mesh has a median 2.7 times the triangles (260 read), and over 6 times in
  41, mostly flowers and cloth. Reading it needs a decoder for Nanite's packed clusters.
- **Textures:** `_D` is color; `_NNR` is normal x, normal y, roughness; a fourth channel is metal (`M`), glow (`E`),
  translucency (`T`) or scatter (`S`). A texture the material does not set is its parent's. Shine is
  `(1 - roughness) ^ 1.5`; metal reflects a vanilla cubemap.
- **Texture size:** pottery and cutlery share 4096 sheets, so the size limit applies to the part of the sheet a model
  covers. A flat 1024 limit made the clay plates blocky.

## <a id="other-types"></a>What the same converter would redraw of other types

A dry run over `Oblivion.esm`'s other records (2026-12-23), before tints, sections in any order and the rule for models that
move: the counts are a floor for tinted models, and too high for anything animated.

| Type | Models | Would build | What stops the rest |
|---|---|---|---|
| Books | 38 | 36 | one layered material |
| Keys | 7 | 6 | one layered material |
| Flora | 150 | 37 | 96 drawn from two or more meshes |
| Containers | 100 | 15 | 46 recolor their texture |
| Apparatus | 21 | 8 | 10 without a mesh, 3 recolor |
| Furniture statics | 149 | 3 | 82 recolor their texture, 34 another size |
| Furniture | 77 | 0 | 60 another size |
| Weapons | 145 | 14 | their forms name no static mesh; the 14 matched by name |
| Lights | 60 | 2 | recolor, flames, missing parts |
| Soul gems, arrows | 22 | 1 | recolor; no arrow found |

A bound book also needs the remaster's cover on the animated model it is read with (`asset_convert/ui/book_inam.py`); notes
and scrolls only need the shelf model.

## <a id="colors"></a>Recolored materials

- A material instance saves only what it changes, as lists of (name, value, id) with Unreal's unversioned property
  headers; the rest is its parent's, up to a master such as `M_BaseMaterial`. `materials.instance_values` reads them.
- A setting counts only when the shaders the material draws with name it: those saved in the nearest package of the chain
  that has its own. The pewter tableware sets a dark `BaseTint` that its shaders never use.
- `BaseTint` multiplies the texture, in linear light.
- `Base Color Adjustment` is (?, brightness, desaturation, 1), read off the results: the silver nugget is the gold one
  with desaturation 1, and brightness 0.5, 0.6 and 0.3 bring the yarn, digestive slime and grummite eggs to the mean color
  of Oblivion's own textures. What the first number does is not known, so a model whose material changes it (yarn, the
  clannfear claw) keeps its original.
- `ColorVariationDesaturation` only varies placed copies of a plant and is ignored. Any other recolor setting in use
  keeps the original model.
- The color is baked into the texture; one drawn in other colors has a file of its own.
