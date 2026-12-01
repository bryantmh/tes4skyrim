"""A player topic a Fallout conversation scene copies holds its originals in a Shared Info topic."""

import struct

from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import pack_subrecord
from tes5_import.dialogue import conversation_scenes_falloutnv as cs
from tes5_import.dialogue.arrest import info_records
from tes5_import.record_types.common import pack_record


class _Writer:
    """Derives FormIDs from their keys, as the plugin writer does, deterministically."""

    def derive_formid(self, site, key):
        """A FormID unique per (site, key)."""
        return 0x01800000 + (hash((site, str(key))) & 0xFFFF)


def _dials(blob: bytes) -> list:
    """[(FormID, EditorID, SNAM, [(INFO FormID, DNAM)])] of the DIALs and their INFO groups in `blob`."""
    out, pos = [], 0
    while pos < len(blob):
        sig, size = blob[pos:pos + 4], struct.unpack_from('<I', blob, pos + 4)[0]
        if sig == b'GRUP':
            for fid, _flags, body in info_records(blob[pos + 24:pos + size]):
                dnam = dict(subrecords(body)).get(b'DNAM')
                out[-1][3].append((fid, struct.unpack('<I', dnam)[0] if dnam else None))
            pos += size
            continue
        fid = struct.unpack_from('<I', blob, pos + 12)[0]
        subs = dict(subrecords(blob[pos + 24:pos + 24 + size]))
        out.append((fid, subs[b'EDID'].rstrip(b'\0').decode(), subs[b'SNAM'], []))
        pos += 24 + size
    return out


def test_a_scene_copied_player_topic_moves_its_originals_to_shared_info():
    """Bully lines: originals keep their FormIDs in an IDAT topic named as before; the topic keeps its FormID."""
    infos = [{'FormID': '010854F7'}]
    children = pack_record('INFO', 0x010854F7, 0x2000, pack_subrecord('CTDA', bytes(32)))
    src = {'FormID': '010854F6', 'EditorID': 'CG03BullyIntroConv', 'FULL': 'CG03BullyIntroConv'}
    cs.LINE_SCENES.clear()
    assert cs.conversation_held(_Writer(), src, (0x010854F6, 'CG03BullyIntroConv'), 0x01014E85,
                                (0, 0, b'CUST'), 0x01ECBD7F, infos, children) is None
    cs.LINE_SCENES[0x010854F7] = {0x0165D9CC}
    blob = cs.conversation_held(_Writer(), src, (0x010854F6, 'CG03BullyIntroConv'), 0x01014E85,
                                (0, 0, b'CUST'), 0x01ECBD7F, infos, children)
    cs.LINE_SCENES.clear()
    (held, held_edid, held_snam, held_infos), (topic, edid, snam, said) = _dials(blob)
    assert (held_edid, held_snam, held_infos) == ('CG03BullyIntroConv', b'IDAT', [(0x010854F7, None)])
    assert held != 0x010854F6
    assert (topic, edid, snam) == (0x010854F6, 'CG03BullyIntroConv_Said', b'CUST')
    assert [dnam for _fid, dnam in said] == [0x010854F7]
