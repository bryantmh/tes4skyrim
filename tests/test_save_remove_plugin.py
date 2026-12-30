"""Cutting a plugin's scripts out of a save's Papyrus block and co-save."""

import struct

from tools.esm.save_papyrus_block import PapyrusBlock, u32
from tools.esm.save_remove_plugin import clean_cosave

#: String table of the test block, by index.
NAMES = ('',) * 300 + ('KeptScript', 'GoneScript', 'GoneUnused', 'Form', '::a_var')
KEPT_CLASS, GONE_CLASS, UNLISTED_CLASS, PARENT, MEMBER = range(300, 305)
#: RefIDs of the form that stays and the one that goes.
KEPT, GONE = 0x400001, 0x400002


def _s(index):
    """A u32 string reference."""
    return u32(index)


def _instance(sid, name, refid):
    """An instance table entry."""
    return struct.pack('<Q', sid) + _s(name) + bytes(4) + refid.to_bytes(3, 'big') + b'\1'


def _data(sid, name, variable):
    """The data of an instance with one variable."""
    return struct.pack('<QB', sid, 0) + _s(name) + bytes(4) + u32(1) + variable


def _timer(refid):
    """An update registration."""
    return b'\1' + u32(5) + u32(9) + bytes(2) + b'\xff\xff' + refid.to_bytes(3, 'big')


def _block(kept_variable):
    """A block with a kept and a removed script; the kept one holds `kept_variable`."""
    strings = b''.join(struct.pack('<H', len(n)) + n.encode() for n in NAMES)
    scripts = b''.join(_s(n) + _s(PARENT) + u32(1) + _s(MEMBER) + _s(PARENT)
                      for n in (KEPT_CLASS, GONE_CLASS))
    return b''.join((
        b'\5\0', u32(len(NAMES)), strings, u32(2), scripts,
        u32(2), _instance(16, KEPT_CLASS, KEPT), _instance(32, GONE_CLASS, GONE),
        u32(0), u32(0), u32(7), u32(0),
        _data(16, KEPT_CLASS, kept_variable), _data(32, GONE_CLASS, b'\3' + u32(1)),
        u32(0) * 5, u32(0), struct.pack('<H', 5), u32(0) * 3,
        u32(2), _timer(KEPT), _timer(GONE), u32(0), u32(0),
        bytes(20), u32(0), u32(0), u32(0), bytes(8)))


def _object(name, sid):
    """An object variable."""
    return b'\1' + _s(name) + struct.pack('<Q', sid)


def _cut(kept_variable):
    """The test block with GONE removed, read back from its bytes."""
    block = PapyrusBlock(_block(kept_variable))
    block.remove(lambda refid: refid == GONE)
    return PapyrusBlock(block.build())


def test_an_untouched_block_comes_back_byte_for_byte():
    """Reading and building changes nothing."""
    data = _block(_object(KEPT_CLASS, 16))
    assert PapyrusBlock(data).build() == data


def test_a_removed_script_takes_its_data_class_and_timer():
    """Only the kept script is left, everywhere."""
    block = _cut(_object(KEPT_CLASS, 16))
    assert [r.key for r in block.instances] == [16]
    assert [r.key for r in block.instance_data] == [16]
    assert [r.key for r in block.scripts] == [KEPT_CLASS]
    assert [r.key for r in block.timers[0]] == [KEPT]


def test_a_class_a_kept_variable_names_keeps_its_entry():
    """The game refuses a save whose variable is of a class it cannot find."""
    block = _cut(_object(GONE_CLASS, 32))
    assert [r.key for r in block.scripts] == [KEPT_CLASS, GONE_CLASS]
    assert block.instance_data[0].refs == []
    assert block.unlisted_types() == []


def test_a_variable_of_an_unlisted_class_is_reported():
    """An empty variable of a class without an entry is what refuses a save."""
    assert _cut(_object(UNLISTED_CLASS, 0)).unlisted_types() == ['GoneUnused']


def test_the_cosave_loses_only_the_lines_about_the_plugin():
    """Other lines and other plugins' records stay, lengths included."""
    def cosave(text):
        """A co-save with one text record and one binary one."""
        first = b'TSWM' + u32(1) + u32(len(text)) + text
        other = b'RHTO' + u32(1) + u32(3) + b'\1\2\3'
        return (bytes(16) + u32(2) + b'TRWM' + u32(1) + u32(len(first)) + first
                + b'REHT' + u32(1) + u32(len(other)) + other)
    before = b'MWSTATE\t2\nL\tkarma|\tFoo.esm|14\t0\nL\tkarma|player\tvalue\t0'
    after = b'MWSTATE\t2\nL\tkarma|player\tvalue\t0'
    assert clean_cosave(cosave(before), ['foo.esm']) == cosave(after)
