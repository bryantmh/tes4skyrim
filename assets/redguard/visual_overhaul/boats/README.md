# Redguard harbor boats

`boat3up` (the covered skiff), `boat4up` (the red cutter) and `boat5` (the green cutter), [refined](../../../../docs/commentary/assets_redguard_visual_overhaul.md#refining) from their own source meshes.

| File | Holds |
|---|---|
| `paint.py` | every hull, sail and spar page of the source redrawn as planking, cloth, glass, iron and gilding |
| `hull.py` | the rounded hulls, and the rails, frames, window bars, scrolls and hinges laid where the pages paint them |
| `rig.py` | round masts and yards on the source's axes, sails on the source's outlines, shrouds and stays |

```powershell
python assets/redguard/visual_overhaul/boats/build.py [--models boat4up] [--meshes-only]
```

`Harbor Boats.blend` (kept out of git) is the earlier from-scratch model; the build does not use it.
