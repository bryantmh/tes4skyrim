# Redguard grass

The plants of Stros M'Kai, a family of the visual overhaul. Design, sources and the ground table:
[tes4_export_redguard.md](../../../../docs/commentary/tes4_export_redguard.md#grass).

- `plants.json`: each plant's generator species, seed, scale, tint, clumps a model, how far they spread (units) and
  how far the cards lean out (degrees). Which ground grows which, and how densely (%), is
  `tes4_export/redguard_grass.json`, since the plugin holds those records.
- `grow.mjs`: grows them with [ProcThreeTree](https://github.com/SamG-Coder/ProcThreeTree) (MIT, `LICENSE.txt`).
- `bake.py`: paints a big-leaf plant's full model onto crossed cards.
- `build.py`: writes the finished models and textures into `output/Redguard Visual Overhaul`.

```powershell
npm install --prefix assets/redguard/visual_overhaul/grass --ignore-scripts
python assets/redguard/visual_overhaul/grass/build.py
```

Then pack the overhaul ([packs](../../../../docs/commentary/assets_redguard_visual_overhaul.md#choosing)).
