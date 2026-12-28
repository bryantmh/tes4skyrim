# Harbor town

The 34 buildings of the harbor town, with the tavern, the mages' guild, the harbor's houses and towers, the bell tower and the two arches: raised timbers, tiled roofs, built doors, windows
and trim, and scanned stone, plaster, wood and iron in the source's colors
([houses](../../../../docs/commentary/assets_redguard_visual_overhaul.md#houses),
[materials](../../../../docs/commentary/assets_redguard_visual_overhaul.md#scanned-materials)). `pages.py` traces what each source
page shows; `build.py` lists the models.

`hbbridge` and `twnbrdg` are the town's bridges, `ccgrate` the grated mouth of the crypt.

```powershell
python assets/redguard/visual_overhaul/town/build.py
python assets/redguard/visual_overhaul/town/build.py --models tavern --meshes-only
```
