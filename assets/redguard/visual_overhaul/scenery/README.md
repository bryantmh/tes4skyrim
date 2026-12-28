# Scenery

What Stros M'Kai never had: cliffs, the masonry of the palace moat, a rock canyon round the rest of it, and aloe to pick. Design:
[assets_redguard_visual_overhaul.md](../../../../docs/commentary/assets_redguard_visual_overhaul.md#scenery).

- `cliffs.py`: fits Skyrim's cliffs (`scenery` in `tes4_export/redguard_swaps.json`) to the steep land and the canyon's banks. `sandstone.py`: the pictures of their rock. `moat_lines.json`: the moat's walls, drawn;
  `moat.py`: their plan and what is solid of them. `grade.py`: the ground dug out under them and level behind them. `moat_water.py`: the water widened to them. `routes.py`: where people walk on them, for the navmesh. `ashlar.py`: cuts and lays blocks of stone. `stonework.py`: the stones of
  the walls, towers, buttresses, stairs and the drawbridge's two heads. `bridge.py`: what is solid of those heads. `aloe.py`: the plants, whole and picked.
- `climbs.py`: sets boulders as steps up the canyon's banks, where `moat_lines.json` says.
- `build.py`: writes the models into `output/Redguard Visual Overhaul`, and `moat.json`, where each piece of wall goes.
- `place.py`: lays everything out and writes `tes4_export/redguard_scenery.json`, which the export places as it is.
- `holes.py`: looks at that layout from all round with Blender and fails if anything can be seen through.

```powershell
python assets/redguard/visual_overhaul/scenery/build.py            # --only moat aloe sandstone
python assets/redguard/visual_overhaul/scenery/place.py            # --only moat cliff climb canyon aloe
python assets/redguard/visual_overhaul/scenery/holes.py --sheet temp/look/holes.png
python tools/cellview/world_pic.py --plugins Redguard.esm "Redguard Visual Overhaul.esp" --world RGISLAND --out temp/look --extra tes4_export/redguard_scenery.json --view "cliffs:-11469,-12698,500:-13926,-9011,900"
```

Then export and import Redguard, and bake its LOD (`python tools/release/create_lod.py --worldspaces RGISLAND`).
