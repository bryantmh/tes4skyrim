# Oblivion Remastered's item models

**Code:** `asset_convert/remaster/` (`install.py`, `package.py`, `game_files.py`, `item_models.py`), `core/gui/remaster.py`

An option for `Oblivion.esm` and `Nehrim.esm`: their ingredients and misc items are drawn with the models of the
player's own Oblivion Remastered. Off by default. Nothing read from that game may be shipped.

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
- An item's form Blueprint `Forms/items/*/BP_<EditorID>` names its meshes. Without one, `SM_<file name>` under `Art/`.
  Of the first 265 models built, 264 came from the form; the lockpick matched by name.
- Only the drawn shapes change (`render_shapes.replace_geometry`): collision, inventory marker and flags stay byte for
  byte, so records, FormIDs and navmesh are untouched.

What keeps its original model:

- Materials that recolor their texture (`Tint`, `Adjustment`), crystals, liquids and layered stone. The silver nugget
  is the gold one recolored.
- Items drawn from several meshes, and remade meshes whose box differs by more than 15% of the model's diagonal
  (garlic, radish), which would float or sink on the converted collision.
- Meshes whose plain LOD lacks a whole part (below): ten items, among them every planter but `upperclassplanter03`
  (their pots) and the amber armor mold.

## <a id="files"></a>Reading the game's files

- **Geometry:** a cooked static mesh holds a plain first LOD (hundreds to a few thousand triangles for an item). NIF =
  (x, -y, z) / 1.42875. A material slot is saved as bytes `00 09` and the material's import number.
- That LOD is Unreal's reduction of the full Nanite mesh and can drop a material slot entirely, so the slots are
  compared with the drawn sections. The full mesh has a median 2.7 times the triangles (260 read), and over 6 times in
  41, mostly flowers and cloth. Reading it needs a decoder for Nanite's packed clusters.
- **Textures:** `_D` is color; `_NNR` is normal x, normal y, roughness; a fourth channel is metal (`M`), glow (`E`),
  translucency (`T`) or scatter (`S`). A texture the material does not set is its parent's. Shine is
  `(1 - roughness) ^ 1.5`; metal reflects a vanilla cubemap.
- **Texture size:** pottery and cutlery share 4096 sheets, so the size limit applies to the part of the sheet a model
  covers. A flat 1024 limit made the clay plates blocky.

## <a id="other-types"></a>What the same converter would redraw of other types

A dry run over `Oblivion.esm`'s other records (2026-12-23), none of it seen in game:

| Type | Models | Would build | What stops the rest |
|---|---|---|---|
| Books | 38 | 36 | one layered material |
| Potions | 16 | 11 | recolored glass, two drawn from several meshes |
| Keys | 7 | 6 | one layered material |
| Clutter statics | 486 | 87 | 205 recolor their texture, 136 plain LODs lack a part |
| Flora | 150 | 37 | 96 drawn from two or more meshes |
| Containers | 100 | 15 | 46 recolor their texture |
| Apparatus | 21 | 8 | 10 without a mesh, 3 recolor |
| Furniture statics | 149 | 3 | 82 recolor their texture, 34 another size |
| Furniture | 77 | 0 | 60 another size |
| Weapons | 145 | 14 | their forms name no static mesh; the 14 matched by name |
| Lights | 60 | 2 | recolor, flames, missing parts |
| Soul gems, arrows | 22 | 1 | recolor; no arrow found |

"Recolors its texture" means the material names such a parameter, not that its value changes the color: the values are not
read. Reading them and baking the tint would decide 81 to 95 item models a game, and most clutter, containers and
furniture.
