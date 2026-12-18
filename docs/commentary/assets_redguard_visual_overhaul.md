# Redguard Visual Overhaul

**Code:** `assets/redguard/visual_overhaul/` (`overhaul_build.py`, `nif_export.py`, `blender_mesh.py`, one folder
per model family with its `.blend`, `export_blender.py`, `build.py` and README).

## <a id="why"></a>Why it exists

Redguard is a small, simple game: low-polygon models, 8-bit palette textures with no lighting maps, and a few
hundred distinct props. The conversion keeps that look faithfully, which is right for the base mod. Running in
Skyrim, though, the same places can carry far more detail than the 1998 engine could draw. The overhaul is the
**optional** layer that raises the visual fidelity: remodeled meshes with Skyrim's lighting shader (diffuse plus
normal map, specular, glossiness) and new textures, installed over the converted game. Leaving it out gives the
faithful conversion; installing it changes no record, script or placement, only how some models look.

Which models to remodel, and which a vanilla Skyrim mesh should replace instead, is ranked in
[redguard_remodel_priorities.md](../plans/redguard_remodel_priorities.md) (usage times benefit, whole families).

## <a id="how"></a>How a remodel replaces a model

- **Loose overrides.** The overhaul is its own mod, `output/Redguard Visual Overhaul`: loose `meshes/` and
  `textures/` that win over `Redguard.bsa`. It ships no plugin, so it can be added or removed at any time.
- **Same path, new render geometry, original collision.** Each family's `build.py` exports the Blender scene
  (`blender_geometry`), reads the converted NIF from `output/Redguard.esm/Redguard.bsa` (`model_references`), and
  `nif_export.replace_geometry` swaps its render shapes for the remodel while keeping the converted Havok
  collision byte for byte. The player still walks on and bumps into exactly what the conversion built, so
  navmesh and placement stay valid.
- **Textures** go to `textures/redguard/<family>/` (`palm_remodel`, `harbor_boats`, `hunding_overhaul`) with a
  `_n` normal map beside each diffuse; nothing reuses the palette textures.

## <a id="paths"></a>Which paths a remodel writes

The export writes models that draw alike once and keeps the first path
([one copy](tes4_export_redguard.md#one-copy)), so a model's path is not predictable from its scene: after that
change the four palm models live at `redcave/palmtr01`, `redcave/palmtr02`, `island/palmtr03` and
`island/palmtr04`, and `boat3up` only at `island/boat3up`. A build therefore names **models**, not paths:
`model_references` finds every `meshes/redguard/<folder>/<name>.nif` the archive holds for each name and the
build replaces all of them (a model still drawn differently under two palettes keeps two paths, and both get the
remodel). `publish` writes the files and first deletes that family's meshes the archive no longer holds, so a
rebuild after a conversion change leaves no orphaned override behind. Build against a fresh
`Redguard.bsa`: the paths come from it.

## <a id="contents"></a>Contents

| Family | Models | Status |
|---|---|---|
| `palms` | `palmtr01`–`palmtr04` | in the overhaul |
| `boats` | `boat3up` (covered skiff), `boat4up` (red cutter), `boat5` (green cutter) | in the overhaul |
| `hunding` | `hunding` (statue), `hundwl01` (approach wall) | work in progress; builds to `temp/redguard-hunding/wip`, not the overhaul |

## <a id="building"></a>Building

From the repository root, with Blender 4.5 and the project Python:

```powershell
python assets/redguard/visual_overhaul/palms/build.py --blender "C:/path/to/blender.exe"
python assets/redguard/visual_overhaul/boats/build.py --blender "C:/path/to/blender.exe"
```

Install `output/Redguard Visual Overhaul` as a loose mod after the Redguard conversion. `tools.release.vortex_install`
does not list it (it has no plugin: "not an output/ mod").
