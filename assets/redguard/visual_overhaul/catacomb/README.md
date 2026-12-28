# Catacomb pillars

The fifteen `ctpill*` models: tiled and carved bases, round columns, sandstone jambs and the two grave gates. `pages.py`
redraws every patterned page (lattice, zigzags, blind arches, tiles, beads, panels) as shapes with their own height, since
the source's pixels are too coarse to enlarge. The painted oval stones are real domed stones in raised bezels.
`urns.py` turns the seven urn pillars' many-sided shafts round and tears the broken ones' ends.

```powershell
python assets/redguard/visual_overhaul/catacomb/build.py [--models ctpill01]
```
