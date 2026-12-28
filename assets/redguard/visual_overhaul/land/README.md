# The land's textures

One painted page for each ground of Stros M'Kai and each of its twins. Design:
[assets_redguard_visual_overhaul.md](../../../../docs/commentary/assets_redguard_visual_overhaul.md#land).

- `grounds.py`: the pages, and which ground shows which.
- `build.py`: paints them and writes them wherever the export's LTEX records point.

```powershell
python assets/redguard/visual_overhaul/land/build.py              # all, about 5 minutes
python assets/redguard/visual_overhaul/land/build.py meadow rim   # only these pages
```

The scans are ambientCG's (CC0), downloaded to `temp/redguard_remodels/scans2k` on first use.
