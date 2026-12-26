# Hunding harbor statue

The converted low-polygon statue is the base form: `sculpt/` turns the source mesh into a signed distance field, rounds it and sculpts detail onto it at the places the source textures paint it. The build then reduces the sculpt to a game mesh, bakes its maps and writes `hunding.nif` with the original Havok collision and the original wall shape. Method: [cage sculpting](../../../../docs/commentary/assets_redguard_visual_overhaul.md#cage-sculpting).

| File | Holds |
|---|---|
| `sculpt/source_cage.py` | the source mesh split into regions, and how much each is rounded |
| `sculpt/relief.py` | cuirass, back and greave designs traced from the source textures |
| `sculpt/heads.py`, `arms.py`, `limbs.py`, `figure.py` | face, helm and goblin; sword and shield; arms, legs and hands; robe, collar and the whole |
| `sculpt/room.py` | the walk-in chamber: ribbed plates, floor plates, gold emblem panel |

```powershell
python assets/redguard/visual_overhaul/hunding/build.py --blender "C:/path/to/blender.exe"
```

`--parts figure` or `--parts room` sculpts only that part again; `--parts` alone repacks the last bake (`temp/hunding_build`), and `--keep-sculpt` bakes the last sculpts again.

`Hunding Statue.blend` (kept out of git) is the earlier from-scratch model; the build does not use it. The approach wall (`hundwl01`) is built by [`harbor_wall`](../harbor_wall/README.md).
