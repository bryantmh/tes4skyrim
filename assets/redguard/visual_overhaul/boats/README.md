# Redguard harbor boats and large ships

`boat3up` (the covered skiff), `boat4up` (the red cutter) `boat5` (the green cutter), `boat1` and `boat1upr` (the striped lateen ship) and `boat2` and `boat2up` (the square-rigged ship), [refined](../../../../docs/commentary/assets_redguard_visual_overhaul.md#refining) from their own source meshes.

| File | Holds |
|---|---|
| `paint.py` | every hull, sail and spar page of the source in scanned timber, canvas and metal under its own paint |
| `timber.py` | boards, whole timbers and worn paint, from scanned wood |
| `drawings.py` | what the pages show: rails, posts, windows, bands, the eagle |
| `hull.py` | the rounded hulls, and the rails, frames, window bars, scrolls and hinges laid where the pages paint them |
| `ship.py` | the two large ships: hull, sails with bolt ropes, shrouds with ratlines |
| `rig.py` | round masts and yards on the source's axes, sails on the source's outlines, shrouds and stays |

```powershell
python assets/redguard/visual_overhaul/boats/build.py [--models boat4up] [--meshes-only]
```

`Harbor Boats.blend` (kept out of git) is the earlier from-scratch model; the build does not use it.
