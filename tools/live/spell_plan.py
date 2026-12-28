"""The magic effects a spell sweep casts: one row per source effect, delivery and set of visuals of each plugin.

    python -m tools.live.spell_plan Oblivion.esm Nehrim.esm --out temp/<task>/plan.json

A row names the MGEF, its art (projectile, casting and hit art, hit shader, explosion) and what is wrong with it on
paper: art whose record or mesh is not there, an aimed effect without a missile. A look already seen with the same
delivery is cast without stills. Constant effects (worn and innate) are not cast and are counted.
See: docs/commentary/headless_testing.md#spell-sweep
"""
import argparse
import collections
import json
import os
import struct
import sys

from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import find_skyrim_data, has_asset
from tools.esm.tes5_esm_reader import read_tes5_file

#: DATA offsets of the visuals, by the name a row gives them.
ART = {'shader': 32, 'projectile': 72, 'explosion': 76, 'cast_art': 92, 'hit_art': 96}
#: DATA offsets of what the effect does and how it is cast.
OFF_ARCHETYPE, OFF_VALUE, OFF_CAST, OFF_DELIVERY = 64, 68, 80, 84
#: Records that name an effect in an EFID, and the ones the art lives in.
OWNERS, ART_TYPES = ('SPEL', 'ENCH', 'ALCH', 'SCRL', 'INGR'), ('ARTO', 'PROJ', 'EXPL', 'EFSH')
#: Casting type Constant Effect, delivery Aimed, and the keyword every copy of a source effect carries.
CONSTANT, AIMED, FAMILY = 0, 2, 'TES4FX_'
#: One effect slot of a spell, potion, scroll, enchantment or ingredient.
Use = collections.namedtuple('Use', 'owner magnitude area duration')


def text(data: bytes) -> str:
    """A zero-terminated string."""
    return data.split(b'\0')[0].decode('cp1252', 'replace')


class Plugin:
    """One plugin's magic effects, their uses, and the art records of it and Skyrim.esm by FormID."""

    def __init__(self, name: str, vanilla: dict):
        """Reads output/<name>/<name>; `vanilla` is Skyrim.esm's art."""
        self.name, self.effects, self.uses = name, {}, collections.defaultdict(list)
        self.art, self.keywords = dict(vanilla), {}
        wanted = {'MGEF', 'KYWD', *OWNERS, *ART_TYPES}
        for record in read_tes5_file(os.path.join('output', name, name), parse_types=wanted)[1]:
            self.take(record)

    def take(self, record) -> None:
        """Files one record under its kind."""
        if record.type == 'MGEF':
            self.effects[record.form_id] = record
        elif record.type == 'KYWD':
            self.keywords[record.form_id] = text(record.subrecords[0].data)
        elif record.type in ART_TYPES:
            self.art[record.form_id] = art_row(record)
        elif record.type in OWNERS:
            self.add_uses(record)

    def add_uses(self, record) -> None:
        """Every effect slot of one spell, enchantment, potion, scroll or ingredient."""
        effect, owner = 0, ''
        for sub in record.subrecords:
            if sub.type == 'EDID':
                owner = text(sub.data)
            elif sub.type == 'EFID':
                effect = struct.unpack('<I', sub.data)[0]
            elif sub.type == 'EFIT' and effect:
                self.uses[effect].append(Use('%s %s' % (record.type, owner), *struct.unpack('<fII', sub.data[:12])))

    def family(self, fields: dict, edid: str) -> str:
        """The source effect a record is a copy of: its family keyword, else its own EditorID."""
        keys = fields.get('KWDA', b'')
        names = (self.keywords.get(form, '') for form in struct.unpack('<%dI' % (len(keys) // 4), keys))
        return next((name for name in names if name.startswith(FAMILY)), edid)


def art_row(record) -> dict:
    """An art record's EditorID and mesh."""
    fields = {sub.type: sub.data for sub in record.subrecords}
    return {'edid': text(fields.get('EDID', b'')), 'mesh': text(fields.get('MODL', b''))}


def vanilla_art() -> dict:
    """Skyrim.esm's art records by FormID."""
    records = read_tes5_file(os.path.join(find_skyrim_data(), 'Skyrim.esm'), parse_types=set(ART_TYPES))[1]
    return {record.form_id: art_row(record) for record in records if record.type in ART_TYPES}


def paper_faults(plugin: Plugin, row: dict, forms: dict) -> list:
    """What the records alone show to be wrong."""
    faults = ['NO %s RECORD %08X' % (kind.upper(), form) for kind, form in forms.items()
              if form and form not in plugin.art]
    for kind, form in forms.items():
        mesh = plugin.art.get(form, {}).get('mesh', '')
        shipped = output_files.exists(os.path.join('output', plugin.name, 'meshes', mesh))
        if form >> 24 and mesh and not shipped and not has_asset('meshes/' + mesh):
            faults.append('NO MESH %s %s' % (kind, mesh))
    if row['delivery'] == AIMED and not forms['projectile']:
        faults.append('AIMED WITHOUT PROJECTILE')
    return faults


def effect_row(plugin: Plugin, form: int, uses: list) -> dict:
    """The plan row of one effect; `use` is its strongest slot."""
    fields = {sub.type: sub.data for sub in plugin.effects[form].subrecords}
    data, edid = fields['DATA'], text(fields['EDID'])

    def u32(offset: int) -> int:
        """One 32-bit field of DATA."""
        return struct.unpack_from('<I', data, offset)[0]
    forms = {kind: u32(offset) for kind, offset in ART.items()}
    use = max(uses, key=lambda u: (u.duration > 0, u.magnitude * max(1, u.duration)))
    row = {'plugin': plugin.name, 'id': '%06X' % (form & 0xFFFFFF), 'edid': edid, 'name': text(fields.get('FULL', b'')),
           'family': plugin.family(fields, edid), 'flags': u32(0), 'archetype': u32(OFF_ARCHETYPE),
           'value': struct.unpack_from('<i', data, OFF_VALUE)[0], 'cast': u32(OFF_CAST), 'delivery': u32(OFF_DELIVERY),
           'scripted': 'VMAD' in fields, 'use': use._asdict(),
           'art': {kind: plugin.art.get(f, {}).get('edid', '') for kind, f in forms.items() if f}}
    row['faults'] = paper_faults(plugin, row, forms)
    return row


def plugin_rows(plugin: Plugin) -> list:
    """Every effect of the plugin's own that something casts, drinks or wears."""
    own = max(form >> 24 for form in plugin.effects)
    return [effect_row(plugin, form, plugin.uses[form]) for form in sorted(plugin.effects)
            if form >> 24 == own and plugin.uses[form]]


def chosen(rows: list) -> list:
    """One row per source effect, delivery and look; `stills` only where the look and delivery are new."""
    seen, looks, out = set(), set(), []
    for row in rows:
        look = (row['cast'], row['delivery'], *(row['art'].get(kind, '') for kind in ART))
        key = (row['family'], row['archetype'], row['flags'] & 0x7, *look)
        if row['cast'] == CONSTANT or key in seen:
            continue
        seen.add(key)
        out.append(dict(row, stills=look not in looks))
        looks.add(look)
    return out


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('plugins', nargs='+')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    vanilla, rows = vanilla_art(), []
    for name in args.plugins:
        every = plugin_rows(Plugin(name, vanilla))
        picked = chosen(every)
        rows += picked
        print('%s: %d used effects, %d constant, %d to cast, %d with stills, %d with a fault on paper' % (
            name, len(every), sum(r['cast'] == CONSTANT for r in every), len(picked),
            sum(r['stills'] for r in picked), sum(bool(r['faults']) for r in picked)))
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
