"""Record helpers shared by the vanilla swap review and its statics search: dump values, FormIDs, review cards.

See: docs/plans/vanilla_swaps.md#review-page
"""

import re
from pathlib import Path


def text(value) -> str:
    """A dump value as written; the first entry when the key repeated."""
    return str(value[0] if isinstance(value, list) else value)


def first(value) -> str:
    """A dump value's first token (a FormID without its decoded suffix); the first entry when the key repeated."""
    value = text(value)
    return value.split()[0] if value.strip() else ''


def all_values(rec: dict, key: str) -> list:
    """Every value of a key that may repeat, each cut to its first token."""
    value = rec.get(key, [])
    return [first(v) for v in (value if isinstance(value, list) else [value])]


def global_id(value: str, masters: list, own: str) -> str:
    """'<plugin>:<6 hex>' for a FormID as written in `own` (whose master list is `masters`)."""
    raw = int(value, 16)
    idx = raw >> 24
    return f'{masters[idx] if idx < len(masters) else own}:{raw & 0xFFFFFF:06X}'


def header_masters(dump: Path) -> list:
    """The MAST entries of a dump's _HEADER.txt, in order."""
    header = (dump / '_HEADER.txt').read_text(encoding='utf-8', errors='replace')
    return re.findall(r'^MAST=(.+)$', header, re.M)


def card(kind, plugin, vanilla_recs, source_recs, van_models, src_models, quality) -> dict:
    """One review card's data; models are data-relative paths, several joined by '|'."""
    v = vanilla_recs[0]
    return {'kind': kind, 'plugin': plugin, 'quality': quality,
            'vanilla': v['_name'] or v.get('EditorID', ''), 'vanilla_edid': v.get('EditorID', ''),
            'vanilla_master': v['_master'], 'vanilla_gid': v['_gid'], 'vanilla_model': van_models,
            'source': sorted({r.get('FULL', '') for r in source_recs})[:6],
            'source_edids': sorted({r.get('EditorID', '') for r in source_recs}),
            'source_ids': sorted({r['FormID'] for r in source_recs}), 'source_model': src_models,
            'key': f'{kind}:{plugin}:{src_models.lower()}>{van_models.lower()}'}
