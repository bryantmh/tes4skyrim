"""Redguard scripts: SOUP programs as Papyrus blocks, the export's ready-made Papyrus, and `Papyrus.*` keys as VMAD."""

import struct

from script_convert.context_setup import EXPORT_PAPYRUS, deploy_export_papyrus
from tes4_export.redguard_attach import does_something
from tes4_export.redguard_menus import Menus
from tes4_export.redguard_model import Face, Model
from tes4_export.redguard_movement import Surfaces, ledges, rope_model
from tes4_export.redguard_pictures import read_gxa
from tes4_export.redguard_script import papyrus_lines
from tes4_export.redguard_papyrus import Translator, load_library
from tes4_export.redguard_soup import TASK, AssignStmt, CallStmt, Flag, IfStmt, JumpStmt, Num, Program
from tes5_import.base.object_scripts import authored_vmad
from tes5_import.base.text_reader import get_formid

NAMES = ['NullFunction', 'Wait', 'Light']
WAIT, LIGHT = 1, 2
LIBRARY = 'Float Function S_Wait(Int t)\nInt Function S_Light(Int a, Int b)\n'


# ----------------------------------------------------------------------------
# Translation and attachment
# ----------------------------------------------------------------------------

class _Context:
    """The context a translation asks; these programs ask nothing of it."""
    acts_on_player = False


def _translate(body: list) -> str:
    """The Papyrus source of a program of `body`."""
    tr = Translator(NAMES, {'wait'}, [], load_library(LIBRARY))
    return tr.translate('TMRgTest_A', 'test', Program('A', body, [], [5], 0), _Context(), False, ()).source


def test_a_wait_ends_its_block_and_names_the_next():
    """A task the script waits on ends its block with the task's time and the next block; a goto names its target."""
    source = _translate([CallStmt(0, WAIT, (Num(24),), kind=TASK),
                         AssignStmt(4, Flag(2), [(Num(1), 0)]),
                         JumpStmt(8, 'goto', 0)])
    assert 'ScriptName TMRgTest_A extends TMRgSoup' in source and 'Int v0 = 5' in source
    b0 = source[source.index('Function B0()'):source.index('Function B1()')]
    b1 = source[source.index('Function B1()'):]
    assert 'Task(S_Wait(24), 1)' in b0
    assert 'SetFlag(2, 1)' in b1 and 'Go(0)' in b1


def test_a_flag_stepping_itself_is_one_locked_step():
    """`f = f + d`, `f = f - d` and `f++` become ModFlag; any other formula stays a plain SetFlag."""
    source = _translate([AssignStmt(0, Flag(362), [(Flag(362), 1), (Num(1), 0)]),
                         AssignStmt(4, Flag(5), [(Flag(5), 2), (Num(3), 0)]),
                         AssignStmt(8, Flag(6), [(Flag(6), 10)]),
                         AssignStmt(12, Flag(7), [(Flag(8), 1), (Num(1), 0)])])
    assert 'ModFlag(362, 1)' in source and 'ModFlag(5, -(3))' in source and 'ModFlag(6, 1)' in source
    assert 'SetFlag(7, (Flag(8) + 1))' in source


class _Speakers(_Context):
    """A context recording who each line is asked for."""

    def __init__(self):
        """No lines asked yet."""
        self.asked = []

    def line(self, tag: int, cyrus: bool, other: str = '') -> tuple:
        """Records the request; every line is index 0."""
        self.asked.append((tag, cyrus, other))
        return 0, 'Cyrus!', 1.0


def test_a_line_said_on_another_object_names_it():
    """`sbrennan.RTX(...)` from SCENEST asks for the line of SBRENNAN, not of SCENEST itself."""
    names = ['NullFunction', 'RTX']
    ctx = _Speakers()
    tr = Translator(names, set(), [], load_library(LIBRARY))
    body = [CallStmt(0, 1, (Num(1680947042),), target='string:0')]
    tr.translate('TMRgTest_B', 'test', Program('B', body, ['sbrennan'], [], 0), ctx, False, ())
    assert ctx.asked == [(1680947042, False, 'sbrennan')]


def test_an_if_goes_to_its_body_or_past_it():
    """A condition's true side is the next instruction, its false side the one after its body."""
    source = _translate([IfStmt(0, [(Flag(1), 0, Num(1), 0)], [CallStmt(4, LIGHT, (Num(2), Num(3)))]),
                         CallStmt(8, LIGHT, (Num(4), Num(5)))])
    assert 'If (Flag(1) == 1)\n    Go(1)\n  Else\n    Go(2)' in source
    assert 'S_Light(2, 3)' in source and 'S_Light(4, 5)' in source


def test_does_something():
    """A program with a call or an assignment anywhere, nested in ifs too, does something; one of jumps does not."""
    nested = Program('A', [IfStmt(0, [], [CallStmt(4, LIGHT, ())])], [], [], 0)
    assert does_something(nested)
    assert not does_something(Program('A', [JumpStmt(0, 'goto', 0)], [], [], 0))
    assert not does_something(None)


def test_export_papyrus_ships_as_written(tmp_path):
    """The export's `papyrus` sources are copied to the scripts folder and named as the plugin's own."""
    (tmp_path / 'export' / EXPORT_PAPYRUS).mkdir(parents=True)
    (tmp_path / 'export' / EXPORT_PAPYRUS / 'TMRgSoup.psc').write_text('ScriptName TMRgSoup', encoding='utf-8')
    (tmp_path / 'out').mkdir()
    assert deploy_export_papyrus(str(tmp_path / 'export'), str(tmp_path / 'out')) == ['TMRgSoup']
    assert (tmp_path / 'out' / 'TMRgSoup.psc').read_text(encoding='utf-8') == 'ScriptName TMRgSoup'
    assert deploy_export_papyrus(str(tmp_path / 'out'), str(tmp_path / 'out')) == []


def _record(props: list) -> dict:
    """An export record carrying `TMRgTest` with `props`."""
    return dict(line.split('=', 1) for line in papyrus_lines('TMRgTest', props))


def test_authored_vmad_packs_every_type():
    """Ints, floats, bools, objects (Skyrim.esm's by `Skyrim:`) and arrays of each pack in order."""
    vmad = authored_vmad(_record([('A', 'int', '7'), ('B', 'floats', '1.5,-2.0'), ('C', 'object', 'Skyrim:0E4242'),
                                  ('D', 'strings', 'x|yz'), ('E', 'bool', '1'), ('F', 'objects', '0,Skyrim:00003B')]))
    assert vmad[:4] == b'VMAD'
    body = vmad[6:]
    assert struct.unpack_from('<hhH', body) == (5, 2, 1)
    assert body.find(b'\x01\x00A\x03\x01' + struct.pack('<i', 7)) > 0
    assert body.find(b'\x01\x00B\x0e\x01' + struct.pack('<Iff', 2, 1.5, -2.0)) > 0
    assert body.find(b'\x01\x00C\x01\x01' + struct.pack('<HhI', 0, -1, 0x0E4242)) > 0
    assert body.find(b'\x01\x00D\x0c\x01' + struct.pack('<I', 2) + b'\x01\x00x\x02\x00yz') > 0
    assert body.find(b'\x01\x00E\x05\x01\x01') > 0
    assert body.endswith(b'\x01\x00F\x0b\x01' + struct.pack('<IHhIHhI', 2, 0, -1, 0, 0, -1, 0x3B))


def test_authored_quest_vmad_has_empty_fragments():
    """A quest's authored script is followed by an empty fragment section and no alias scripts."""
    vmad = authored_vmad(_record([('A', 'int', '1')]), quest=True)
    assert vmad.endswith(struct.pack('<bH', 2, 0) + b'\x00\x00' + struct.pack('<h', 0))
    assert authored_vmad({}) == b''


def test_skyrim_form_values():
    """`Skyrim:<hex>` is Skyrim.esm's FormID; any other text that is no FormID is the default."""
    assert get_formid({'a': 'Skyrim:0E4242'}, 'a') == 0x0E4242
    assert get_formid({'a': 'nonsense'}, 'a', 5) == 5


# ----------------------------------------------------------------------------
# Engine parts: pictures, menus, movement
# ----------------------------------------------------------------------------

def _chunk(tag: bytes, body: bytes) -> bytes:
    """A GXlib chunk: tag, big-endian length, body."""
    return tag + struct.pack('>I', len(body)) + body


def test_gxa_first_frame_through_its_palette():
    """BPAL's 6-bit colors scale to 8 bits; BBMP's pixels (after the 18-byte header) index them."""
    pal = bytes([0, 0, 0, 63, 0, 0]) + bytes(3 * 254)
    frame = struct.pack('<HHH', 0, 2, 1) + bytes(12) + bytes([1, 0])
    rgba = read_gxa(_chunk(b'BMHD', bytes(4)) + _chunk(b'BPAL', pal) + _chunk(b'BBMP', frame) + _chunk(b'END ', b''))
    assert rgba.shape == (1, 2, 4)
    assert list(rgba[0, 0]) == [255, 0, 0, 255] and list(rgba[0, 1]) == [0, 0, 0, 255]


class _Run:
    """Just enough of a run for the menus: FormIDs by key and the output lists."""

    def __init__(self):
        """Empty output."""
        self.out = {'MESG': []}

    def form_id(self, key: str) -> str:
        """A FormID per key."""
        return f'{abs(hash(key)) % 0xFFFFFF:08X}'


class _Dialogue:
    """No text for any tag."""
    items, rtx = {}, {}

    def text(self, _tag):
        """No RTX text."""
        return None


def test_menu_pages_of_nine_with_more():
    """Ten items make two pages: nine buttons and "More..." (its RGMenuShow9 condition), then one; a page is made once."""
    run = _Run()
    menus = Menus(run, _Dialogue(), {}, [f'{i:08X}' for i in range(10)])
    tags = list(range(0x61616161, 0x61616161 + 10))
    pages = menus.menu(tags)
    assert len(pages) == 2 and menus.menu(tags) == pages and len(run.out['MESG']) == 2
    first = run.out['MESG'][0][1]
    assert 'Button[9].Text=More...' in first and not any(ln.startswith('Button[10]') for ln in first)
    assert sum(ln.startswith('Button[') and '.Text=' in ln for ln in run.out['MESG'][1][1]) == 1


def test_rope_links_stack_downwards():
    """Each link sits its own height below the last, from the top down (Redguard's y is down)."""
    link = Model('v', [(0, -2, 0), (1, 8, 0), (0, 8, 1)], [Face([0, 1, 2], True)])
    model, length = rope_model(link, 3)
    assert length == 30 and len(model.vertices) == 9 and len(model.faces) == 3
    assert min(v[1] for v in model.vertices) == 0 and max(v[1] for v in model.vertices) == 30
    assert model.faces[2].vertices == [6, 7, 8]


def _floor(s: Surfaces, x0: float, x1: float, z: float) -> None:
    """A flat walkable square from x0 to x1 (y -200..200) at height z."""
    a, b, c, d = (x0, -200, z), (x1, -200, z), (x1, 200, z), (x0, 200, z)
    s.add((a, b, c))
    s.add((a, c, d))


def test_a_step_too_high_to_jump_is_a_ledge():
    """A platform 150 over the ground has ledge markers on its edge; one 40 over (a step) has none."""
    high, low = Surfaces(), Surfaces()
    for s, z in ((high, 150.0), (low, 40.0)):
        _floor(s, -400, 0, 0.0)
        _floor(s, 0, 400, z)
    found = ledges(high)
    assert found and all(abs(top[0] - 14) < 1e-6 and top[2] == 150.0 for top, _ in found.values())
    assert not ledges(low)

