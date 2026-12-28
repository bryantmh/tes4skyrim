# Redguard grass

The plants of Stros M'Kai, a family of the visual overhaul. Design, sources and the ground table:
[tes4_export_redguard.md](../../../../docs/commentary/tes4_export_redguard.md#grass).

- `plants.json`: the [Poly Haven](https://polyhaven.com) scan (CC0) each plant is made of, which of its parts, how many tufts a
  picture and how `tall` (shares of the card), how dry, its average color; and the model's scale, clumps, how far they spread
  (units) and how far the cards lean out (degrees). Which ground grows which, and how densely (%), is
  `tes4_export/redguard_grass.json`, since the plugin holds those records.
- `cards.json`: each plant's three crossed cards.
- `render_blender.py`: photographs the clumps in Blender. `bake.py`: makes the four pictures one atlas with its mip levels.
- `build.py`: downloads the scans once, and writes the finished models and textures into `output/Redguard Visual Overhaul`.

```powershell
python assets/redguard/visual_overhaul/grass/build.py              # --only bostonfern bracken
```

Then pack the overhaul ([packs](../../../../docs/commentary/assets_redguard_visual_overhaul.md#choosing)).
