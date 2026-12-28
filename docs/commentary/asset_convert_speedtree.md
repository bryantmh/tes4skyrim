# SpeedTree conversion (.spt to NIF)

**Code:** `asset_convert/speedtree/` (`spt_parser.py` reads the file, `spt_native.py` calls the generator,
`spt_geometry.py` and `spt_leaves.py` turn its output into world geometry, `spt_converter.py` writes the NIF),
`native/src/speedtree/` (the generator)

- [The native generator](#native-generator)
- [Rounding](#rounding)
- [Where the code is in Oblivion.exe](#oblivion-addresses)
- [What the .spt stores](#spt-sections)
- [Seeds](#seed-0-uses-the-spt-seed)
- [Tubes the strips leave out](#missing-strips)
- [Bark UV offsets](#bark-uv-offset)
- [Leaf cards](#leaf-cards)
- [Leaf textures](#leaf-textures)
- [Which trees are solid](#which-trees-are-solid)
- [The NIF](#nif)
- [Master-shipped .spt files](#master-shipped-spt)

## <a id="native-generator"></a>The native generator

`_speedtree_native` is SpeedTreeRT 4.x's tree generation, copied from the Fallout: New Vegas decompilation
(`references/fnv_decomp/src/speedtree/`) and reduced to what a converted tree needs: branch geometry, triangle
strips, leaf positions and the bare trunk length. Wind, billboards, fronds and the farther levels of detail are left
out, but every random draw they make is kept, because the whole tree shares one random stream. Each C++ function names
the FNV address it came from.

It reproduces what Oblivion.exe builds, bit for bit. Measured 2026-12-25 against 551 geometry dumps Oblivion.exe itself
had made (Oblivion.esm, Nehrim.esm, Fallout3.esm): positions, normals, texture coordinates, strips, leaf positions and
trunk length are identical in all 551. All 514 tree NIFs of the eight exported mods with trees came out byte for byte
as before. `tests/test_spt_convert.py` keeps digests of seven of those dumps.

It replaced two things, both deleted on 2026-12-25:

- **`spt_engine_dump.exe`**, a 32-bit program that mapped the user's Oblivion.exe into its own memory and called the
  SpeedTree code inside. It needed an Oblivion install, and mapping one exe into another is what malware does: Defender
  quarantined a build of it as `Wacatac.B!ml` on 2026-09-23.
- **`spt_generator.py`**, a Python approximation used when that program could not run. Its trees had other branches.

Its cached dumps (`export/<mod>/spt_engine_dumps/`) are deleted when the mod's trees next convert.

The Oblivion decompilation (`references/tes4decomp/src/SpeedTree/`) served only to look up differences between the two
games. Its files carry the SpeedTree vendor's notice, so none of its code is copied.

## <a id="rounding"></a>Rounding

The generator repeats operations in the engine's order, and three rules made the last bits agree:

- **Tree building rounds every operation to float.** `Compute` ran with the x87 unit at 24-bit precision, as in a
  Direct3D game. Plain `float` arithmetic does the same.
- **Curve tables are built in double.** They are made while the file loads, at 53-bit precision, and only each stored
  value is rounded (`table_lerp`). A curve's tangent is divided by its length there; the 3D vectors are multiplied by
  the reciprocal.
- **`pow` and `acos` are the runtime's own.** `sin`, `cos` and `sqrt` switch to full precision, but `pow` adds twice at
  24 bits between its transcendental steps, and `acos` takes `sqrt((1 + a) * (1 - a))` at 24 bits (`0x985bcd`,
  `0x986188`). Calling the C library's versions moved every vertex a trunk flare touches by one or two last bits.

One last bit is not cosmetic: it also decided which of two equally large branches is drawn first.

## <a id="oblivion-addresses"></a>Where the code is in Oblivion.exe

For `tools/disasm/oblivion_disasm.py` (`--fpu <address>` prints each x87 store as an expression):

| Address | Function | Address | Function |
|---|---|---|---|
| `0x78df90` | `CSpeedTreeRT::LoadTree` | `0x78cca0` | `CSpeedTreeRT::Compute` |
| `0x7925b0` | `CIdvBranch::Compute` | `0x78feb0` | `BuildCrossSection` |
| `0x791e80` | `ComputeFlareEntries` | `0x78f2c0` | `SIdvBranchFlare::Distance` |
| `0x78f7a0` | `ComputeBranchNormals` | `0x79a000` | leaf attachment |
| `0x78f050` | `RotateAxis` | `0x78f160` | `RotateAxisFromIdentity` |
| `0x78ef60` | `RotateYZ` | `0x78edd0` | matrix product |
| `0x784210` | `CIdvBezierSpline::Evaluate` | `0x784370` | `ScaledVariance` |
| `0x7860d0` | `AddControlPoint` | `0x786350` | `CreateEvenlySpacedPoints` |
| `0x7a6fd0` | `Random::Next` | `0x78ea30` | `CIdvRandom::Reseed` |
| `0x7a4f81` | section loop | `0x7a7900` | one level's 6000-6017 block |

Section ids do not appear as compare immediates: the switches subtract and jump through tables.

## <a id="spt-sections"></a>What the .spt stores

A flat stream of `<int32 id> <payload>`, documented in `references/spttools-master/FORMAT`. The parser consumes every
section and raises on an unknown id. Level 0 is the trunk, the last level the leaves; a level's 6010-6012 (first, last,
frequency) place the children of the next one.

- **Groups come in level order.** The flare (16002), texture (15002) and roughness (26002) sections name no level: the
  n-th group belongs to level n. Inside the roots block (40000-40001) they belong to the roots and are not counted. Later
  SpeedTreeCAD versions write that pair reversed (15003, 15002) there: 183 of 547 exported trees, all from the Tamriel
  Landscape Pack.
- **50000 holds texture layers**, seven per level plus seven for the roots: 28, 35 or 42 for 3, 4 or 5 levels in all 183
  files.
- **7000 is followed by a count** when a file has billboard-leaf groups, which the parser refuses. Only Nehrim's
  `meshes/trees/tree1.spt` and `treetest4.spt` do, and no TREE record names them.
- **A tree with no trunk flare seed or level-of-detail sections** takes the engine's defaults: seed 444, 6 levels, full
  volume, no fuzziness, large-branch share 0.05.

## <a id="seed-0-uses-the-spt-seed"></a>Seeds

A TREE record's seed picks the tree. Seed 1 means "keep the seed in the `.spt`" (section 2005), as in the engine.

**A record seed of 0 converts with the `.spt`'s own seed.** Oblivion rolls a new seed each session for such a tree, so
any one is faithful, and the authored one is the only reproducible choice. Two Oblivion records have none,
`TestToddTree02` (`TreeSugarMapleForestSU`, 2,972 references) and `TestToddTree03` (`ShrubVineMapleSU`, 1,220).
Speedtree collision enters the navmesh keys, so a random roll gave every downloader cache misses around them.

## <a id="missing-strips"></a>Tubes the strips leave out

The generator's strips do not reach every vertex: SpeedTree lists branches until they hold the `.spt`'s share of the
tree's volume (section 9012; cottonwood 0.9 gives 32 of 47 branches, the forest oak 0.4 gives 20 of 1,024). On
`treecottonwoodsu` 560 of 2,044 vertices are in no strip, among them vertices 0 to 167, the flared trunk base. Left out,
the tree stands on a stick.

`orphan_ring_triangles` stitches such runs back into tubes. The ring size of a run is inferred, so the result is bounded:

- **Nothing longer than 10% of the tree's diagonal is kept.** Three ways of scoring the ring size each chose wrongly on
  some tree and drew 118 to 361 triangles across up to 46% of it.
- **A run is kept when 60% of its faces agree with the generator's normals.** At 60%, swamp cypress sheds 1,619
  mis-stitched triangles (85.8% to 90.5% agreement, then flat to 85%); white pine keeps 99.5% of its geometry.
- **Nothing is repaired when the strips reach less than half the vertices.** 73 of 202 trees would otherwise have been
  mostly repair, worst `shrubmugopine` at 98.2%.
- **A ring is not wrapped closed**, as the engine repeats its first vertex where a tube closes. The winding comes from
  the tube's axis, not from an assumption.

## <a id="bark-uv-offset"></a>Bark UV offsets

The engine's bark V starts far from 0 (cottonwood -827 to -819, one elm 1,640 to 1,651). Only the fraction matters to the
texture, but the whole tiles cost float precision between vertices: at 1,641 a trunk ring resolves to 459 distinct
values, near 0 to 27.6 million, and the difference shows as bands up the trunk. `rebase_uvs` takes whole tiles off per
connected part. One shift for the whole tree made the elm twice as bad, because its lowest value sits on a far branch.

## <a id="leaf-cards"></a>Leaf cards

The engine draws each leaf as one quad that turns to the camera, which Skyrim cannot do, so each leaf position becomes
two crossed quads. This is the one intended difference from the source geometry. Positions and count are the engine's.
Which of the tree's textures a leaf gets, and how its card is turned, come from our own random stream.

A tree whose leaf level grows nothing ships no leaves: `dtree01`, `dtree02`, `dtree04`, `dtree10`, `treekvatchburnt`.

<a id="leaf-card-size"></a>**Card size** is section 4006, the size the CAD tool stored as 4005 times the tree's size.
It is stale in a minority of shrubs (263 of 465 maps are within 1%), so where the two disagree the product is used.

**Composite quads** (section 10002) give the corners in the order top right, top left, bottom left, bottom right with V
running up, so the texture is sampled at `1 - v`. Read as they are, the dogwood showed flowers where its leaves belong.

## <a id="leaf-textures"></a>Leaf textures

A `.spt` names the artist's `.tga`, not the shipped `.dds`. The authored answer is the TREE record's ICON, which resolved
literally in all 354 records of Oblivion and Nehrim. A leaf map whose own texture ships keeps it. `match_tex_stem` also
drops a trailing `c` and a leaf-map number (`TreeMS14CanvasLeaves01SU` to `treems14canvasleavessu`); over 662 tree
variants that changed 8, and widening it helps only trees no record names. Audit with
`tools/lod/spt_leaf_tex_audit.py`, which searches the masters' textures too: without them, one dependent plugin read as
0 of 58 resolved when all 58 were.

## <a id="which-trees-are-solid"></a>Which trees are solid

**Code:** `asset_convert/speedtree/spt_solid.py`. The source game (Oblivion.exe `0x5637de`; FNV
`BSTreeModel::CreateGeometry` 0x00667190) takes a tree's collision from `Data\Meshes\Trees\<spt stem>.nif` when that
file exists. Otherwise it builds one trunk capsule, and only when `CSpeedTreeRT::GetTrunkLength()` exceeds **64.0**
(`0x5638d8`). A tree that fails both has no collision.

**"Trunk length" is the bare trunk below the lowest branch**, not the whole trunk: the branch builder stores
`level0[+8] * length` (`0x792dc0`), and `+8` is the trunk's `child_first`. Measured 2026-12-22 on all 162 distinct
`.spt` files of Oblivion and Nehrim: the engine returns 0 for exactly the 52 whose trunk has `child_first` 0. All 17
converted trees that ship their own collision NIF fail the 64 test, and Bethesda placed
`LandscapeTreeEnglishOakUnique01Collision` at Chorrol's Great Oak, which also reads 0.

We use the rule only to decide **whether** a tree is solid. A solid tree's collision is the triangles of every branch
with a radius of 5 or more, which is better than the source's pole. A tree that is not solid ships no collision and no
`BSXFlags`, like all 57 vanilla `BSLeafAnimNode` landscape plants without collision.

| | Tree variants losing collision | Placed references | Cells |
|---|---|---|---|
| Nehrim.esm | 93 of 245 | 32,212 of 94,582 | 2,206 |
| Oblivion.esm | 48 of 142 | 40,467 of 141,612 | 4,819 |

Before this, every tree was solid, so plants the player walks through in the source blocked them and the test walks
(Arktwend, cell 001B38DE).

## <a id="nif"></a>The NIF

One NIF per TREE record, named by its lowercase EditorID, because records sharing an `.spt` differ in seed and ICON. The
structure is vanilla's (`florasnowberry01.nif`, `wrtempletree01.nif`): a `BSLeafAnimNode` root with flags 14 and, when
solid, `BSXFlags` 130; one bark shape; leaf shapes with alpha flags 0x92EC, threshold 128, tree animation, two sides and
vertex alpha as wind weight. SpeedTree units times 10 are game units, as in ck-cmd's `SetTreeSize(fSize * 10)`.

<a id="wind"></a>**Wind** is the TREE record's CNAM (`TREE_CNAM`), 12 floats: trunk flexibility, branch flexibility, trunk
amplitude, front, back and side amplitude, front, back and side frequency, leaf flexibility, leaf amplitude, leaf
frequency. Every converted tree gets vanilla's TreeReachTree01's, a moderate sway that suits full-size trees.

<a id="shape-limit"></a>**A shape holds 65,535 vertices and as many triangles**: both counts are 16-bit. TamRes' `valenwoodtree01.spt` has a
shape of 79,296, and the whole tree failed with `value out of range (79296)` (reported 2026-12-16). `make_shapes` cuts such
geometry along its triangle list into several shapes with the same look; a tree within the limit is written as before.

## <a id="master-shipped-spt"></a>Master-shipped .spt files

**Code:** `_borrow_master_spts` in `asset_convert/speedtree/spt_converter.py`

A dependent plugin's TREE records can name `.spt` files that its MASTER ships: the record is authored in
the plugin, the art is not. Searching only the plugin's own `trees/` folder left those records pointing at
a NIF nobody wrote. Measured on TWMP_Valenwood_Elsweyr: 4 TREE records name shrubelderberry, shrubboxwood,
shrubvinemaplesu and shrubgenericbuckthornsu, all of which live in Oblivion.esm's `trees/`. They account
for 21,877 placements concentrated in cells X -53..-12, Y -57..-4, so a whole region of forest had no mesh
to draw. The converter now searches the masters' `trees/` folders (first master first) for every stem the
records name and the plugin does not ship, and indexes those masters' tree textures for the leaf lookup.
For an imported mod, the records and masters of every member are searched together
([one set per mod](asset_convert_stage_stamps.md#speedtrees-one-set-per-mod)).
