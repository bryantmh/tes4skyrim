# Redguard grass

The plants a Redguard export grows on Stros M'Kai. Design, sources and the ground table:
[tes4_export_redguard.md](../../../docs/commentary/tes4_export_redguard.md#grass).

- `plants.json`: each plant's generator species, seed, scale, tint, clumps a model, how far they spread (units) and
  how far the cards lean out (degrees); each ground's tiles and densities (%).
- `grow.mjs`: grows them with [ProcThreeTree](https://github.com/SamG-Coder/ProcThreeTree) (MIT).
- `bake.py`: paints a big-leaf plant's full model onto crossed cards.
- `build.py`: writes the NIFs, textures and ground table into `redguard_grass/redguard_grass.zip`, and that zip's
  hash into `tes4_export/redguard_grass.json`.

```powershell
npm install --prefix assets/redguard/grass --ignore-scripts
python assets/redguard/grass/build.py
```

An export downloads the zip from the release `redguard_grass.json` names. `build.py` picks a new release name when that
one is taken, and pushing the commit to master uploads the zip
([pack releases](../../../docs/commentary/core_gui.md#pack-releases)).
