# Redguard Visual Overhaul palms

Edit the four palms in the **Redguard · Game meshes (local origins)** scene in `Redguard Palms.blend`. The gallery links to the same mesh data. The file contains the render meshes, UVs, material assignments, and all four packed texture maps. The exporter reads the local meshes at 70 game units per Blender unit.

Rebuild from the repository root with Blender 4.5 and the project Python environment. The exporter uses the converted `output/Redguard.esm/Redguard.bsa` for the replacement paths and original Havok collision.

```powershell
python assets/redguard/visual_overhaul/palms/build.py --blender "C:/path/to/blender.exe"
```

The default destination is `output/Redguard Visual Overhaul`. Install its `meshes/` and `textures/` directories as loose overrides for the Redguard conversion.
