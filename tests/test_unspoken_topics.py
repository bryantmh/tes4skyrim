"""A plugin's topic without a line is never written, so no choice may lead to it.

See: docs/commentary/tes5_import_dialogue.md#info-tclt-choice-filter
"""

from tes5_import.base.text_reader import set_formid_index_offset
from tes5_import.dialogue.converter import UNEMITTED_DIAL_FIDS, set_unemitted_topics


class _Master:
    """A converted master in slot 01 that wrote topic 010000FD."""

    def owns(self, fid):
        """Whether the id is in the master's slot."""
        return fid >> 24 == 1

    def __contains__(self, fid):
        """Whether the master wrote it."""
        return fid == 0x010000FD


def test_own_topic_without_a_line_is_unemitted():
    """The spoken topic and the master's overridden one stay; the empty one goes."""
    dials = [{'FormID': fid, 'EditorID': edid, 'DATA.Type': '0'}
             for fid, edid in (('01000001', 'Spoken'), ('01000002', 'Empty'), ('000000FD', 'Master'))]
    set_formid_index_offset(1)
    try:
        set_unemitted_topics({'DIAL': dials, 'INFO': [{'FormID': '01000003', 'ParentDIAL': '01000001'}]}, _Master())
        assert UNEMITTED_DIAL_FIDS == {0x02000002}
    finally:
        set_unemitted_topics({}, None)
        set_formid_index_offset(0)
