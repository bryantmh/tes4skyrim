"""SharedRecord behaves like the dict it was made from, and placed references parse into it."""
import copy
import pickle

from tes5_import.base import text_reader as tr
from tes5_import.base.record import SharedRecord

SOURCE = {'Signature': 'REFR', 'FormID': '0001A2B3', 'NAME': '00000007', 'PosX': '1.5', 'Item': ['a', 'b']}


def test_reads_like_the_dict():
    """Lookups, membership, length, order, views and equality match the dict."""
    rec = SharedRecord(SOURCE)
    assert rec['PosX'] == '1.5' and rec.get('PosY') is None and rec.get('PosY', '0') == '0'
    assert 'NAME' in rec and 'XSCL.Scale' not in rec
    assert len(rec) == len(SOURCE) and list(rec) == list(SOURCE)
    assert list(rec.keys()) == list(SOURCE.keys())
    assert list(rec.items()) == list(SOURCE.items()) and list(rec.items()) == list(rec.items())
    assert list(rec.values()) == list(SOURCE.values())
    assert rec == SOURCE and dict(rec) == SOURCE and {**rec} == SOURCE


def test_changes_like_the_dict():
    """Setting, adding, deleting, pop and setdefault keep the dict's values and order; the source is untouched."""
    rec, ref = SharedRecord(SOURCE), dict(SOURCE)
    for target in (rec, ref):
        target['PosX'] = '2.0'
        target['XSCL.Scale'] = '1.25'
        del target['NAME']
        target.pop('FormID')
        target.setdefault('Flags', '0x1')
    assert list(rec.items()) == list(ref.items())
    assert SharedRecord(SOURCE) == SOURCE


def test_records_of_one_shape_share_a_layout_and_copies_are_independent():
    """Two records with one key order share a layout; a copy changes alone."""
    a, b = SharedRecord(SOURCE), SharedRecord(dict(SOURCE, PosX='9'))
    assert a._index is b._index
    c = a.copy()
    c['PosX'] = '3'
    assert a['PosX'] == '1.5' and c['PosX'] == '3'
    d = copy.deepcopy(a)
    d['Item'].append('c')
    assert a['Item'] == ['a', 'b']


def test_pickles_into_an_equal_record_on_the_same_layout():
    """A pickled record comes back equal, with the shared layout."""
    rec = SharedRecord(SOURCE)
    back = pickle.loads(pickle.dumps([rec, SharedRecord(SOURCE)]))
    assert back[0] == SOURCE and isinstance(back[0], SharedRecord)
    assert back[0]._index is back[1]._index is rec._index


def test_placed_references_parse_into_shared_records(tmp_path):
    """REFR, ACHR and ACRE blocks come back as SharedRecord with the same contents; others stay dicts."""
    blocks = []
    for sig in ('REFR', 'ACHR', 'ACRE', 'STAT'):
        blocks.append(f'---RECORD_BEGIN---\nSignature={sig}\nFormID=00000A01\nPosX=1.0\n---RECORD_END---\n')
    path = tmp_path / 'X.txt'
    path.write_text(''.join(blocks), encoding='utf-8')
    recs = tr.parse_export_file(str(path))
    assert [type(r).__name__ for r in recs] == ['SharedRecord'] * 3 + ['dict']
    assert [dict(r) for r in recs][0] == {'Signature': 'REFR', 'FormID': '00000A01', 'PosX': '1.0'}
