# The smugglers' hideout

The seventeen `hi_bld*` models, and what stands among them and shares their pages (the cavern `hi_int00`-`01`, the quay
`hi_dock1`, catwalks, mooring posts, ramp, hoist and buoy): [houses](../../../../docs/commentary/assets_redguard_visual_overhaul.md#houses) on stilts in the
cave, with their plank walks, stairs, roofs, barn gate and louvered shutters. Doors, windows, roof tiles and dark wood are the
[harbor town](../town/README.md)'s pages. [pages.py](pages.py) adds what only the hideout has: mossy planks and cracked plaster in
timber frames, the planks showing where the plaster has fallen, posts in studded iron bands, and the shutters.

Planks lie on a base set behind them, flush with the source's walking surface; the cavern's walls are hollowed only into the
rock, so nothing leaves the collision, which stays the source's.

The backs of `hi_bld4` and `hi_bld7` are open in the source, for they stand against the cave wall, and stay open.

```powershell
python assets/redguard/visual_overhaul/hideout/build.py [--models hi_bld1]
```
