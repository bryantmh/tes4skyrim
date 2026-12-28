# Dwarven armor of the observatory

`dr_statu` (the figure), its arms `dr_rtaro`, `dr_lfari` and `dr_lfaro`, and the sword `dr_swor1`: [statues](../../../../docs/commentary/assets_redguard_visual_overhaul.md#statues)
sculpted on their source meshes. `body.py` holds the armor plates, `head.py` the tusked mask, helmet and horns, `arms.py`
the three arms and the blade. The arms are separate models so the armor can move; their shoulders keep the source's place.

```powershell
python assets/redguard/visual_overhaul/dwarf_statue/build.py [--models dr_statu]
```
