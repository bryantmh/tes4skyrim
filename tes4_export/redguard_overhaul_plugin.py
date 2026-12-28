"""The export of the visual overhaul's own plugin: its clothes, who wears, sells and starts with them, and its scenery.

Redguard.esm dresses everybody in Skyrim's outfits. What the overhaul adds to it is written beside its records, in a
folder of its own: the garments and their recipes as record files, and `CHANGES`, a JSON file naming the records of
Redguard.esm it changes: `outfits` ({actor: garments}), `stock` ({chest: {garment: count}}), `lists` ({FLST: forms}),
`trees` ({STAT: the TREE that stands in its place everywhere}) and `models` ({ACTI: the model it shows instead}).
See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-plugin
"""
from collections import defaultdict
import json
from pathlib import Path

from .export_morrowind import write_export, write_header

#: The plugin, in the overhaul's own mod folder.
PLUGIN = 'Redguard Visual Overhaul.esp'
#: The file naming what the plugin changes in Redguard.esm.
CHANGES = '_CHANGES.json'


class OverhaulPlugin:
    """The records and changes of the overhaul's plugin, collected during one export of Redguard."""

    def __init__(self, run):
        """`run` mints the ids; the plugin's masters are Redguard.esm's, then Redguard.esm."""
        self.run, self.out = run, defaultdict(list)
        self.outfits, self.stock, self.lists, self.trees, self.models = {}, {}, {}, {}, {}

    def form_id(self, key: str) -> str:
        """A FormID of the plugin's own, minted among Redguard.esm's so that neither file's ids depend on the other's."""
        return f'{len(self.run.masters) + 1:02X}{self.run.form_id(key)[2:]}'

    def write(self, records: Path, own: str) -> None:
        """Write the plugin's export below Redguard.esm's `records`; `own` is Redguard.esm's name."""
        folder = Path(records) / PLUGIN
        counts = write_export(self.out, str(folder))
        write_header(str(folder), [*self.run.masters, own], sum(counts.values()), 'Redguard Visual Overhaul', 0, 'TES4')
        changes = {'outfits': self.outfits, 'stock': self.stock, 'lists': self.lists, 'trees': self.trees,
                   'models': self.models}
        (folder / CHANGES).write_text(json.dumps(changes, indent=1), 'utf-8')
        print(f'[{PLUGIN}] Exported {counts}; {len(self.outfits)} people dressed, {len(self.stock)} shops stocked')
