"""Statics for the vanilla swap review: Morrowind furniture, containers and lights beside Dragonborn's Dunmer set.

Statics have no in-game names, so candidates pair a source model with every Dragonborn clutter or furniture
model whose record shares an object word with it (`furn_de_p_chair_01` and `DLC2DarkElfChair01` share "chair");
the review then ranks each source model's candidates by look and keeps the best few.
See: docs/plans/vanilla_swaps.md#statics
"""

import re
from collections import defaultdict
from pathlib import Path

from tes5_import.base.text_reader import parse_export_file
from tools.audit.vanilla_swap_records import card, global_id, header_masters, text

ROOT = Path(__file__).resolve().parents[2]
#: Dragonborn record types whose models are placeable clutter or furniture.
POOL_SIGS = ('STAT', 'CONT', 'MSTT', 'FURN', 'MISC')
POOL_FOLDERS = re.compile(r'^dlc02\\(clutter|furniture)\\')
#: Dragonborn models that are not Dunmer furnishings: markers, quest debris, creature dressing.
POOL_SKIP = re.compile(r'invisible|dragonbones|ashpiles|riekling|marker|tentacle')
#: Words that place, colour or describe an object without naming it ("DarkElfTableRound" is a table).
NOT_OBJECTS = frozenset('dlc dlc2 dlc02 dark elf static common furn contain light active act misc the and nif lod '
                        'far small large lg sm in ex mw ob ash wall rock stone left right round square half unique '
                        'load screen food ingredient black marker de'.split())


def object_words(name: str) -> set:
    """Lowercase singular words of an EditorID or file name (camelCase and underscores split), minus `NOT_OBJECTS`."""
    name = re.sub(r'([a-z])([A-Z])', r'\1 \2', name)
    words = {w[:-1] if len(w) > 3 and w.endswith('s') else w for w in re.split(r'[^a-z]+', name.lower())}
    return {w for w in words if len(w) >= 3 and w not in NOT_OBJECTS}


def static_pool() -> list:
    """Dragonborn clutter and furniture: one record per model, each with `_gid`, `_name`, `_master`, `_words`."""
    dump = ROOT / 'references' / 'Dragonborn.esm'
    masters, pool = header_masters(dump), {}
    for sig in POOL_SIGS:
        for rec in parse_export_file(str(dump / f'{sig}.txt')):
            model = text(rec.get('MODL', ''))
            if POOL_FOLDERS.match(model.lower()) and not POOL_SKIP.search(model.lower()):
                rec.update(_gid=global_id(rec['FormID'], masters, 'Dragonborn.esm'), _master='Dragonborn.esm',
                           _name=rec.get('EditorID', ''), _words=object_words(rec.get('EditorID', '')))
                pool.setdefault(model.lower(), rec)
    return list(pool.values())


def source_statics(src: dict) -> dict:
    """{model: [record]} of the plugin's statics, lights and non-respawning containers (respawning ones are plants)."""
    groups = defaultdict(list)
    conts = [r for r in src['CONT'] if not int(r.get('DATA.Flags', 0)) & 2]
    for rec in src['STAT'] + src['LIGH'] + conts:
        model = text(rec.get('Model.MODL', ''))
        if model:
            groups[model].append(rec)
    return groups


def static_cards(plugin: str, src: dict, pool: list) -> list:
    """One card per (source model, Dragonborn model sharing an object word); `look` groups a source model's cards."""
    cards = []
    for model, recs in sorted(source_statics(src).items()):
        words = object_words(model.replace('\\', '/').rsplit('/', 1)[-1][:-4])
        words |= set().union(*(object_words(r.get('EditorID', '')) for r in recs))
        for v in pool:
            if words & v['_words']:
                c = card('static', plugin, [v], recs, text(v['MODL']), model, 'word')
                c.update(source=sorted({r.get('EditorID', '') for r in recs})[:6], look=f'{plugin}:{model.lower()}')
                cards.append(c)
    return cards
