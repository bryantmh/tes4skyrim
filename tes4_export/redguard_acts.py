"""What Redguard's people are seen to do: the character graph's event for an animation group a script plays or idles in.

redguard_acts.json lists them by person and group, each as the event that begins it and the one that ends it ('' for one
that ends by itself): `holds` for the group attribute 44 names, `plays` for PushAnimation's and a spoken line's. `meets`
is the group its script sets as it opens a conversation with Cyrus, `rolls` the event of one whose machine drives.
See: docs/commentary/tes4_export_redguard.md#acts
"""

import json
from pathlib import Path

#: The events by person and group.
ACTS = json.loads(Path(__file__).with_name('redguard_acts.json').read_text(encoding='utf-8'))


def held(actor: str, group):
    """(begin, end) of the pose `actor` idles in with `group` ('' in any other group); None for one who has none."""
    poses = ACTS['holds'].get(actor.upper())
    return poses and tuple(poses.get(str(group), ('', '')))


def met(actor: str):
    """(begin, end) of the pose `actor` talks with Cyrus in, or None."""
    group = ACTS['meets'].get(actor.upper())
    return None if group is None else held(actor, group)


def shown(actor: str, group):
    """(begin, end) of what `actor` does with a pushed `group`, or None."""
    return ACTS['plays'].get(actor.upper(), {}).get(str(group))
