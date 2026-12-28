# Palace district

The ten larger houses `jc_bl000`-`jc_bl007`, `jc_bl009` and `jc_bl010`. Their pages paint whole fronts, so the models build what
the pages show: blind arches, shutters, curtained and boarded windows, pointed doorways with tile pictures, cornices, sills,
lattices, corner stones, and holes in the plaster ([houses](../../../../docs/commentary/assets_redguard_visual_overhaul.md#houses),
[materials](../../../../docs/commentary/assets_redguard_visual_overhaul.md#scanned-materials)). `pages.py` traces each page once,
for its texture and for its model.

`ruins.py` builds the burnt old quarter: `oq_ruin`, `oq_ruin2` and the charred `oq_beam`.

`jailfr00` is the front of the jail.

```powershell
python assets/redguard/visual_overhaul/quarter/build.py
python assets/redguard/visual_overhaul/quarter/build.py --models jc_bl000 --meshes-only
```
