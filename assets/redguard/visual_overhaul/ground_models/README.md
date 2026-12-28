# Ground models

The models that stand in for land: the cave mouth, the catacomb pit, the dwarven hill and cliffs, the mill's fall, and
the boulders. Design:
[assets_redguard_visual_overhaul.md](../../../../docs/commentary/assets_redguard_visual_overhaul.md#ground-models).

- `build.py`: the models and their settings.
- `works.py`: their shape, and what each point of them shows.
- `terrain.py`: the converted land round a model, read from the export.
- `tufts.py`: the plants on them.

```powershell
python assets/redguard/visual_overhaul/ground_models/build.py --models cave cavfak
```

Run it again after an export that changes the land: each model's foot copies the land's blend where it stands. The
textures are the land's own (`../land/build.py`).
