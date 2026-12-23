# The gypsies' wagons and tents

`gypcart` is the wooden caravan: a [house](../../../../docs/commentary/assets_redguard_visual_overhaul.md) of framed planks with a
shingled roof, its wheels (`gypwheel`) and shutters (`gypshutr`) placed as objects of their own. `bwaga001` is the ox wagon under a
carpet, and `gyptent` and `mktent1` are the striped tents.

- **Cloth** ([cloth.py](cloth.py)): the source draws each tent's cloth as two sheets back to back. `single` keeps the outer one,
  which then sags between the seams and hems it is tied to. Stripes take each row's middle color from the source's page.
- **Doors**: the slit the source paints on a tent's door flap is a real opening, with a dark sheet behind it.
- **The ox wagon's carpet** has broken texture coordinates in the source, so one carpet is laid over the whole roof.

```powershell
python assets/redguard/visual_overhaul/wagons/build.py [--models gyptent]
```
