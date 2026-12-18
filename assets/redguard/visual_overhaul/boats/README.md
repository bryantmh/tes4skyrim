# Redguard harbor boats

The **Redguard · Boat game meshes** scene contains three local-origin models. **boat3up** is the covered lateen boat. **boat4up** is the red cutter, and **boat5** is the green cutter. The build replaces every archive path of each model, found by name; each NIF retains the collision from its own converted mesh (see `docs/commentary/assets_redguard_visual_overhaul.md`). The cutters share the sail layout found in both reference meshes. The skiff has dedicated hull, rudder, and sail textures.

The Blender file contains the boards, rigging, UVs, and packed material maps. Build from the repository root with Blender 4.5, the project Python environment, and the converted **output/Redguard.esm/Redguard.bsa**.

```powershell
python assets/redguard/visual_overhaul/boats/build.py --blender "C:/path/to/blender.exe"
```

The default build writes the relevant files under **output/Redguard Visual Overhaul**.
