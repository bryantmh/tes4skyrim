# Hunding harbor statue and approach

**Status: work in progress.** The statue and wall are excluded from Redguard Visual Overhaul.

The **Redguard · Hunding game meshes** scene contains two local-origin collections. The figure, goblin-head support, rear landing, and hollow talisman chamber are in **hunding**. The sandstone approach and marker pier are in **hundwl01**. The Blender file contains the render meshes, UVs, materials, and ten packed textures. The gallery instances both collections using the conversion placements.

Rebuild from the repository root with Blender 4.5 and the project Python environment. The build uses the converted Redguard.bsa for the two NIF roots and their original Havok collision.

```powershell
python assets/redguard/visual_overhaul/hunding/build.py --blender "C:/path/to/blender.exe"
```

The default destination is **temp/redguard-hunding/wip**. The export checks the approach seam, chamber floor, ceiling and doorway, and the sightline to the talisman. The game loads the talisman as its own separately placed asset.
