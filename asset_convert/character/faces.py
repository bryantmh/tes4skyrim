"""The end of an import: race skins repainted and every NPC's face baked against the plugin just written.

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

from pathlib import Path

from asset_convert.character import race_skin_falloutnv
from asset_convert.character.face_stage import bake_faces


def run(rec_dir, plugin, export_root, out_root) -> dict:
    """The import's last act: repaint the plugin's own race skins and bake every NPC's face; `bake_faces`'s stats."""
    race_skin_falloutnv.run(rec_dir, Path(plugin).parent)
    stats = bake_faces(rec_dir, plugin, out_root, export_root)
    print(f"  Faces: {stats['baked']} baked" + (f", {len(stats['skipped'])} left to Skyrim" if stats['skipped'] else ''))
    return stats
