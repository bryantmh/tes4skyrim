# The giant dwarven crossbow

The walking crossbow `dr_xbow`, the parts of it lying at the camps (`campw1` foot, `campw2` housing, `campw6` bow arm), its
bolts (`dr_arrow`) and the broken pillar stones beside them (`campw3`-`5`).

`pages.py` traces every plate, rim, stud and sunken panel of eight pages once, in the pages' own pixels. The mesh is cut along
them ([houses](../../../../docs/commentary/assets_redguard_visual_overhaul.md#houses), `fit`) and the textures are drawn from them, so both agree. The first
try traced the metal by color instead (`inlaid`); on pages this small it made blotches, not plates. The whole machine
models only its holes, rims and bosses, and leaves plates and studs to the normal map: 22,400 triangles instead of 31,000.

```powershell
python assets/redguard/visual_overhaul/crossbow/build.py [--models campw1] [--meshes-only]
```
