"""A leveled creature list a script names gets a shell NPC_ its script properties bind to.

See: docs/commentary/tes5_import_actors.md#a-script-spawned-leveled-list
"""

from tes5_import.actors.leveled_actors import plan_spawned_shells, spawned_shell


class _Writer:
    """Records each derive_formid site; the id is the key plus a per-site offset."""

    def __init__(self):
        """No sites asked for yet."""
        self.sites = []

    def derive_formid(self, site, key):
        """A distinct id per (site, key)."""
        self.sites.append(site)
        return key + (0x100000 if site == 'LVLN_SPAWN_SHELL' else 0x200000)


def test_script_named_lists_get_shells_on_their_own_site():
    """Placed lists keep the placed-shell site; spawn-only lists use their own, so no id moves."""
    by_type = {
        'SCPT': [{'FormID': '00000900', 'SCRO[0]': '00000A01', 'SCRO[1]': '00000A02'}],
        'REFR': [{'FormID': '00000B00', 'NAME': '00000A01'}],
        'LVLC': [{'FormID': '00000A01'}, {'FormID': '00000A02'}, {'FormID': '00000A03'}],
    }
    writer = _Writer()
    assert plan_spawned_shells(by_type, writer) == 2
    assert writer.sites == ['LVLN_SHELL', 'LVLN_SPAWN_SHELL']
    assert spawned_shell(0xA01) == 0x200A01 and spawned_shell(0xA02) == 0x100A02
    assert spawned_shell(0xA03) is None
