# The islanders' clothes

Every garment Redguard's people wear, as items for either sex, with folded ground models and first-person copies. See
[how they are made](../../../../docs/commentary/assets_redguard_visual_overhaul.md#wardrobe).

- `figure.py`: Skyrim's bodies as something to sculpt over, and the fit of a garment onto each of them.
- `tailor.py`: cloth, leather, hems, seams, folds and their paint. `cuts.py`: shirts, coats, robes, trousers, boots, gloves.
- `cyrus.py`, `dram.py`, `guard.py`, `sailors.py`, `townsfolk.py`, `robes.py`, `rags.py`, `trinkets.py`: what each person wears.
- `folded.py`: a garment as it lies on the ground. `build.py`: the list of garments, their fit, and the skin they leave bare.

```powershell
python assets/redguard/visual_overhaul/wardrobe/build.py --only cyrus_top [--assemble]
```

`tes4_export/redguard_wardrobe.json` holds their names, prices and wearers.
