# Oblivion Remastered's item models

**Code:** `asset_convert/remaster/` (`install.py`, `package.py`, `game_files.py`, `virtual_texture.py`, `materials.py`, `layers.py`,
`bake.py`, `metal.py`, `crystal.py`, `crystal_paint.py`, `blueprints.py`, `plans.py`, `assembly.py`, `item_models.py`), `core/gui/remaster.py`

An option for `Oblivion.esm` and `Nehrim.esm`: their ingredients, potions, apparatus, soul gems, keys, misc items, weapons, containers,
furniture, tables, plants that can be picked, and clutter statics are drawn with the models of the player's own Oblivion Remastered. Off by default. Nothing read from that game may be shipped.

## <a id="step"></a>The step

`--remaster-only`, chosen by `itemModels` ({plugin: `original` or `remaster`}) and `remasterPath` in the config (the window's
[question or menu](core_gui.md#item-models); `--item-models` and `--remaster-dir` for one run). It runs after the pack, reads the converted meshes from the
archives, and writes a mod for each game, [packed with a dummy plugin](asset_convert_bsa.md#shared-mods), `output/Oblivion Remastered Items` and `output/Nehrim Remastered Items`,
which wins over that game's archives. So turning it on or off never converts the 20,000 other meshes again. Any run with
the Meshes step runs it too, since a redrawn model carries the converted model's collision. With the original models
chosen, the step deletes the mod.

`remasterGroups` in the config ({plugin: groups}; boxes in the same menu; `--remaster-groups` for one run) limits it to groups of items
(`install.GROUPS`): `weapons`, `containers`, `furniture`, `plants`, `ingredients`, `alchemy`, `clutter`. Without the setting, all. A
model that items of several groups share is redrawn when any of them is ticked. Of 1534 models, 2026-12-24: 145, 101, 165,
150, 145, 42 and 823.

`retoc` unpacks the game (MIT license, `trumank/retoc` 0.1.5). The converter downloads the official release, pinned by
SHA-256 in `retoc.json`, and keeps it in `remaster/`. At first use `retoc` fetches the Oodle library itself and
checks its hash. Each run of it reads the game's whole index (about 3 s), so one run takes many `-f` filters, each a full
package name. The unpacked files are deleted when the step ends.

## <a id="items"></a>Which mesh a model gets

- The remaster's copy of `Oblivion.esm` says which items use which model, so Nehrim's own EditorIDs do not matter. Of
  Nehrim's 410 item models, 363 are at one of those paths, and all but two of those (a retextured Varla stone and a hoe)
  have the same shape and texture as Oblivion's. Its own models have other paths and stay.
- An item's form Blueprint `Forms/**/BP_<EditorID>` names its meshes. Without one, `SM_<file name>` under `Art/`.
- A model gets the meshes that more than half of its items' forms are drawn with. `potion01` serves 140 potions, one of whose forms adds a
  brandy bottle; `potionpoison` serves 83, 9 with another bottle.
  Several meshes are put together when it is known what each is ([below](#blueprints)); others (crystal ball and stand,
  chain doll) stay.
- Of the statics, only those under a `clutter/` or `furniture/` folder and tables elsewhere (`plans.TYPES`).
- Only the drawn shapes change (`assembly.rebuilt`): collision, inventory marker and flags stay byte for
  byte, so records, FormIDs and navmesh are untouched.

What keeps its original model:

- **Anything that moves or burns** (`item_models.still`): the converted model may hold only the block types in `STILL`,
  one Havok body and no constraint. Particles, billboards, effect shaders, controllers, behavior graphs and hinges
  all fail it. The harrada roots and the spiddal stick that attack are animated, so they stay whole (seen lashing out in game). Redrawn without this rule, candles, wall sconces and candlesticks lost their flames. A
  block type nobody thought of keeps the original too.
- Liquids, ghosts, fur, panes that are seen through, and layers or recolors that are not read ([below](#layers)).
- What glows where its remade look does not ([below](#glow)).
- Items drawn from several meshes, and remade meshes whose box differs by more than 15% of the model's diagonal
  (garlic, radish), which would float or sink on the converted collision.
- Meshes whose plain LOD lacks a whole part (below).

A model with a two-sided shape is redrawn two-sided: the remade tapestries are single sheets too.

Built 2026-12-24 (models redrawn, of those the game has):

| | Oblivion | Nehrim |
|---|---|---|
| Redrawn | 1165 of 1526 | 999 of 1286 |
| Ingredients, potions, keys, misc items | 123, 15, 6, 229 | 95, 15, 4, 214 |
| Weapons, containers, furniture, plants, statics | 116, 74, 61, 75, 528 | 96, 65, 52, 55, 453 |
| Soul gems, apparatus | 5 of 5, 11 of 21 | 5 of 5, 11 of 21 |
| Containers that open; plants with a picked look | 47; 32 | 44; 26 |
| Moves or burns | 107 | 96 |
| Glows, its remade look does not | 24 | 12 |
| Not drawn with one set of meshes | 74 | 57 |
| Another size | 58 | 39 |
| Not one color and one normal texture; seen through | 20; 4 | 11; 3 |
| Layers, or a recolor, not read | 30, 9 | 29, 7 |
| Lacks a part | 26 | 25 |
| A crystal that flickers, or without its textures | 2, 2 | 2, 2 |
| Collision came out changed; no drawn shape | 2; 3 | 2; 2 |
| Median triangles | 408 to 2137 | 416 to 2000 |
| Size of the mod | 2888 MB | 2419 MB |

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
- <a id="lost-parts"></a>**Lost small parts:** the reduction shrinks petals, tufts of fur and tassels until one triangle is
  left of each (209 of the 280 pieces of `floralavender01`, whose flowers were gone in game). A mesh with more than 20 such
  strays that are also over a tenth of its pieces keeps the original. 992 of 1095 redrawn models had none; most others
  had one to twelve (nails, tassels) and stay redrawn.
- **Textures:** `_D` is color; `_NNR` is normal x, normal y, roughness; a fourth channel is metal (`M`), glow (`E`),
  translucency (`T`) or scatter (`S`). A texture the material does not set is its parent's. Shine is
  `(1 - roughness) ^ 1.5`; metal reflects a vanilla cubemap.
- **Texture size:** pottery and cutlery share 4096 sheets, so the size limit applies to the part of the sheet a model
  covers. A flat 1024 limit made the clay plates blocky.

## <a id="other-types"></a>What is not redrawn

- **Apparatus with glass:** alembics and retorts are put together from a stand and a pane.
- **Lights:** 52 of the 60 burn. The other 8 are drawn from several meshes in the remaster.
- **Bows:** skinned to the bones that bend them.
- **Books:** reading one uses the old cover on the animated model (`asset_convert/ui/book_inam.py`), so a remade shelf model
  would change into another book in the hand.
- **Potion liquids** and panes of glass (lanterns, glazed counters): seen through, which the plain look is not.

## <a id="colors"></a>Recolored materials

- A material instance saves only what it changes, as lists of (name, value, id) with Unreal's unversioned property
  headers; the rest is its parent's, up to a master such as `M_BaseMaterial`. `materials.instance_values` reads them.
- A setting counts only when the shaders the material draws with name it: those saved in the nearest package of the chain
  that has its own. The pewter tableware sets a dark `BaseTint` that its shaders never use.
- `BaseTint` is laid over the texture as an image editor's overlay, in linear light: `c >= 0.5 ? 1 - 2(1-c)(1-t) : 2ct`.
  A tint the shaders read and nobody set is white.
- `Base Color Adjustment` is (share of the tint, brightness, desaturation, 1), applied in that order. The first number does
  nothing without a tint. Both read off the compiled shaders ([how](#layers)); until 2026-12-24 the tint was multiplied.
- `ColorVariationDesaturation` only varies placed copies of a plant and is ignored. Any other recolor setting in use
  keeps the original model.
- The color is baked into the texture; one drawn in other colors has a file of its own.

## <a id="metal"></a>Metal

- What a normal texture's fourth channel means is said by the slot the material puts it in, not by its file name. In the slot
  `NNRM Map` it is metal, between `MetalicMin` and `MetalicMax` when the shaders read those, else `Metallic` is the whole surface's.
  In `NNRE Map` it is glow. The daedric dagger and mace have their metal map saved as `_NNRE`; read by its name, the dagger glowed all over.
  Roughness lies between `RoughnessMin` and `RoughnessMax`.
- Unreal's metal has no color of its own: its texture is the share of the surroundings it reflects. Skyrim lights the paint
  and adds a picture of surroundings as it is. Painted as is, hilts came out nearly white; painted at 0.55 under vanilla's
  `shinydull_e.dds` (mean 37 of 255, gray), metal looked like pale clay, and black ebony gray. So `metal.py`:
  - paints metal at 0.32 of its color (`PAINT`);
  - gives each metal material its own cube map (`<key>_e.dds`, 4 KB): a painted bright horizon, darker sky and dark ground,
    in the metal's own color, since the shader reads only one channel of the mask;
  - reflects as much as the metal is bright and smooth, so grooves stay dark, with a sharper highlight in its color.
  A material with two metals (elven: green-gold and steel) reflects gray, and the metal of the other color keeps 0.7 of its
  paint; with one tint the steel blade turned gold. Compared 2026-12-24 with UESP's renders of the remaster's battle axes.
- Skyrim's cube maps have `+Z` up (checked with a colored one). Judge metal indoors under lamps: outdoors on a test
  instance no direct sunlight arrived, and Skyrim's own axes looked like ghosts too.

## <a id="crystal"></a>Crystals

**Code:** `crystal.py` (the settings), `crystal_paint.py` (the painting)

Gems, soul gems, glass blades, daedric inlays and amber are drawn by one master material, `m_prop_crystal`. It is opaque
and gives off no light: up to three layers of colored noise lie at different depths below the surface. Read off the compiled
shaders, with every color as linear light, `n` the cosine between view and surface and `c(v, k) = clamp(v(1 + 2k) - k)`:

- `base = color texture * BC_ColorTint`
- A layer's noise `t` is one channel of a tiling texture, turned and repeated by `X_Rotation` and `X_TilingOffset`. It covers
  `m = c(t, X_Contrast) * (1 - c(0.04 + 0.96(1-n)^X_FresnelExponent, X_FresnelContrast))` of what is above it with
  `lerp(X_ColorA, X_ColorB, m * X_Intensity) * EmissiveLayers_Intensity`.
- The layer is seen shifted by `X_HeightRatioInput * (X_BumpHeight * t - 0.5)` along the view. A third layer with
  `ThirdHeightRatio` lies at one depth, 0.3 times that.
- `Silhouette_*` adds a color at the edge; `Fuzzy*` darkens the middle; `LayerColorAdjustment` multiplies it all.
- `OpacityMin` and `OpacityMax` are not transparency: by the color texture's alpha they mix crystal and plain surface, such as
  a blade and its grip.
- Two more noise textures bend the surface's bumps.

Skyrim has the same idea: shader type 11, multi-layer parallax, which its Blackreach crystals use. It shows an inner texture below
the surface, shifted along the view by its alpha times a thickness, and mixes it in by `n * (1 - outer alpha)`. So:

- That mix is a straight line over `n`. The outer and inner textures are the line nearest to what the game draws at ten angles.
  Over the 60 crystals read, the mean error at `n = 0.8` is under 4 of 255 for 53. The worst are the soul gems (10 to 13), whose
  bright core fades faster than a line, and Garridan's Tears and Hrormir's ice (12 to 16, more toward the edge), whose edge turns white.
- The inner layer covers at least as much as the front color needs. By the layers' own cover alone the soul gems lost their core.
- The inner texture's alpha is the depth of the layers, by how much each covers.
- **Not carried over:** the slow drift of the soul gems' layers (Skyrim's shader cannot move only the inner texture; Oblivion's gems
  are still too), and light scattered below the surface.
- A material whose stone flickers (`CustomEmissiveIntensity`: the white Welkynd stone, Agarmir's sword) or whose noise is named nowhere
  (Thornblade, the Imperial throne, the Skull of Corruption) keeps the original.
- **sRGB or not** is saved with each texture: property 15 is there only when its bytes are plain numbers (none of 193 color maps, all
  164 normal maps). Four of the noise textures are sRGB. `game_files.is_linear` reads it for every painted texture.
- The compiled material's image does not start at a fixed place after its names (79 bytes for layered ones, 73 for crystals);
  `layers.settings` finds it where the image's lists follow one another.

## <a id="glow"></a>Glow

- A plain material glows by the fourth channel of an `NNRE` texture: `Emissive_Intensity * lerp(z, w, channel)` times its own color, or
  times `EmissiveColor` when the shaders read one (z and w are the last two of `Opacity & Emissive Adjustment`). An `NNRE` texture whose
  shaders do not read that setting does not glow; most do not.
- Skyrim's glow map (`_g`) does the same: surface color times map times a strength. It works on displayed values, so the light
  is raised to 1/2.2.
- **A model glows only the way its remade material does**; nothing is taken from the original's glow. Where the original visibly
  glows (evenly by 0.5 or more, or a map that lights its brightest tenth by 0.1) and the remade materials neither glow nor are
  crystals, the model keeps its original: nirnroot and most glowing mushrooms. A fainter glow is left out.

## <a id="blueprints"></a>Models put together from parts

**Code:** `plans.py` (which parts), `blueprints.py` (reading them), `assembly.py` (building the NIF)

- **The space a mesh is saved in** is that of the node the original's shapes hang on, not of the model: a chair is saved
  around its seat, 46.6 units up. `item_models.placed` tries the root and each such node, takes the one where the original's
  points lie nearest the mesh, and only then compares sizes. Without this 56 of 77 furniture models were "another size".
- **Weapons:** the record `Forms/items/weapons/<EditorID>` names its Blueprint as text, not as an import. `SM_X_Scabbard`
  goes on the node `Scb`, which the engine hides and shows by itself.
- **Plants:** `SM_X_Empty` is the plant once picked. Vanilla Skyrim keeps both looks under one `NiSwitchNode` (flags 3)
  below the root: first the whole plant, then the picked one. The engine turns it. Oblivion had no picked look. `_Base` and
  `_Egg` are the whole plant once more in two pieces.
- **Containers:** a form names `BP_Chest_X`, whose class comes from `BP_VChest_<kind>` and that from `BP_VChest`. The
  components are saved with numbered properties: 4 mesh, 33 materials that replace the mesh's (0 = its own), 127 physics
  body, 151 place, 152 rotation (pitch, yaw, roll), 153 scale. The open pose of each part is a default of the class.
  The padlock is left out: the remaster shows it only while a container is locked.

  | Kind | Lid1 | Lid2 | Lid3 |
  |---|---|---|---|
  | `1Rotation`, `1Translation`, `1RotationTranslation` | after | | |
  | `1RotationInclude1Rotation` (a clasp on a lid) | after | before | |
  | `2Rotation`, `2Translation` | before | after | |
  | `3Translation` (drawers) | before | after | third |

  Opening, the third part starts at 0.0 s and takes 0.4 s, "before" 0.1 and 0.35, "after" 0.3 and 0.35. Closing: "after" 0
  and 0.5, "before" 0.3 and 0.5, the third 0.7 and 0.5. All of them ease in and out.
- **In Skyrim** a container plays the sequences `Open` and `Close` of a `NiControllerManager` on its root, with BSXFlags bit 0
  set. The parts hang on nodes of their own, a clasp's on its lid's. The added blocks come before the collision ones and
  shift the numbers these refer to, so `_collision_alone` compares the collision with the animation taken off.
- An even glow (no glow map, the same on every shape) is copied to the new shapes.

## <a id="layers"></a>Layered materials

**Code:** `layers.py` (what is painted), `bake.py` (painting it), `virtual_texture.py` (the masks)

`M_Layered_Base` draws nearly all furniture, chests, crates, rugs and paintings: 79 materials on 332 of the models. It is a
stack of layers. Each is a tiling texture or a flat color, put on what is below through a channel of a mask made for the
furniture set. `bake.painted` does the same arithmetic once per mesh and writes ordinary textures.

- **Where the arithmetic comes from:** the game's own compiled pixel shaders. `retoc get` fetches the shader library's index
  and single shader groups, Oodle unpacks them, and the Windows SDK's `dxc -dumpbin` prints them. The surface capture shader
  (three render targets) is the short one. The numbers it reads are computed by a small postfix program saved in the
  material's compiled image, which names the settings.
- **Color of a layer:** texture, then tint (overlay, by `BaseColor_TintAmount`), then `BaseColorMultiply`, then desaturation.
- **Mask:** `opacity * sat(power * sat(lerp(-contrast, 1 + contrast, dot(mask, Channel))))`. A detail texture is laid over it
  as an overlay and cut at `ThresholdAlpha`; a breakup texture is squared and multiplied or added. `UseOpacity` multiplies
  the channel by the layer texture's own alpha first.
- **`MLB_Base`** mixes the layer in. **`MLB_Dirt`** mixes in `lerp(layer, below * layer, Blend_Amount)`, or an overlay of the
  two with the switch `Overlay`, multiplies the roughness and leaves bumps and metal alone.
- Blend k puts layer k+1 on. An `ML_AddMask` layer paints nothing: its `Blendmask` serves the blends after it.
- `Gradient_ToTop` darkens by height above the middle of the thing. `Variation` changes the color by where the thing
  stands, so its mean is used. `Fuzzy` is taken as seen from the front.
- **Which settings count** is read from the compiled image, 79 bytes after its table of names: at 144 and 160 the lists of
  numbers and textures the shaders read (28 bytes each: name, layer, whose, type, place of the default), at 360 the
  defaults. The names are patched in from a list after the image. Default textures are numbers into the package's list.
- **Masks are virtual textures**, up to 20480 x 12288 with one square of the uv map for each piece of furniture. They are saved
  as tiles of 128 pixels with a border of 4, in Morton order, with missing tiles left out. Read as an ordinary texture
  one comes out black, which is plain wood without dirt, metal or worn edges and looks plausible.
- **The page:** the second uv map puts all furniture of a set on one sheet, 75 to 90% of it empty for one mesh and parts of
  it shared. Each mesh gets its patches laid out anew at one scale (6 pixels a unit, at most 1024 a side). Bumps are turned
  to the new directions.
- **Refused:** anything placed by the world (`WA_Tiling`, `Breakup_WA_Tiling`), moving or giving off light (`layers.UNREAD`):
  14 materials on 25 models.
