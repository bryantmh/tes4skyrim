"""Redguard scripts: SOUP programs as Papyrus blocks, the export's ready-made Papyrus, and `Papyrus.*` keys as VMAD."""

import struct
from collections import defaultdict
from types import SimpleNamespace

from script_convert.context_setup import EXPORT_PAPYRUS, deploy_export_papyrus
from tes4_export import redguard_menus, redguard_scripts, redguard_talkers
from tes4_export.redguard_ambience import mixed, schedule, sounding
from tes4_export.redguard_attach import does_something, start_angles
from tes4_export.redguard_door_faces import door_sound
from tes4_export.redguard_menus import Menus
from tes4_export.redguard_doors import renew_references
from tes4_export.redguard_talkers import export_talkers
from tes4_export.redguard_model import Face, Model
from tes4_export.redguard_movement import rope_model
from tes4_export.redguard_pictures import read_gxa
from tes4_export.redguard_scene import Placed
from tes4_export.redguard_script import papyrus_lines
from tes4_export.redguard_events import ENGINE, own_events
from tes4_export.redguard_papyrus import Translator, load_library, of_opening
from tes4_export.redguard_scripts import SceneContext
from tes4_export.redguard_sealed import ASKS, never_opens
from tes4_export.redguard_strokes import early
from tes4_export.redguard_soup import TASK, AssignStmt, CallStmt, Flag, FnValue, IfStmt, JumpStmt, Num, Other, Program
from tes5_import.base.object_scripts import authored_vmad
from tes5_import.base.obstacles import LEADS_NOWHERE
from tes5_import.base.owned_records import WELL_KNOWN_PROPERTIES
from tes5_import.dialogue.say_topics import build_force_greet_slots
from tes5_import.base.text_reader import get_formid
from tes5_import.pipeline_records import without_marker_doors

NAMES = ['NullFunction', 'Wait', 'Light']
WAIT, LIGHT = 1, 2
LIBRARY = 'Float Function S_Wait(Int t)\nInt Function S_Light(Int a, Int b)\n'


# ----------------------------------------------------------------------------
# Translation and attachment
# ----------------------------------------------------------------------------

class _Context:
    """The context a translation asks; these programs ask nothing of it."""
    acts_on_player = False

    def log_mark(self, _function):
        """No call of theirs marks a quest."""
        return None


def _translate(body: list) -> str:
    """The Papyrus source of a program of `body`."""
    tr = Translator(NAMES, {'wait'}, [], load_library(LIBRARY))
    return tr.translate('TMRgTest_A', 'test', Program('A', body, [], [5], 0), _Context(), False, ()).source


def _speaks(*more) -> bool:
    """`never_opens` of a script that waits, says "It's locked." and does `more`."""
    names = ['NullFunction', 'Wait', 'RTXp', 'LoadWorld']
    body = [CallStmt(0, 2, (Num(int.from_bytes(b'cloc', 'little')),)), *more]
    calls = [SimpleNamespace(actor='Door', function=st.function, args=tuple(n.v for n in st.args))
             for st in body if isinstance(st, CallStmt)]
    known = names + [name for name in ASKS if name not in names]
    library = SimpleNamespace(function_id=known.index, calls=lambda _scene: calls,
                              scripts=lambda _scene: ({'DOOR': Program('DOOR', body, [], [], 0)}, calls))
    return never_opens(library, 'TOWN', 'DOOR')


def test_a_door_that_only_says_it_is_locked_never_opens():
    """One that also loads a map, or sets a flag, is some other door."""
    assert _speaks() and _speaks(CallStmt(4, 1, (Num(8),)))
    assert not _speaks(CallStmt(4, 3, (Num(2),))) and not _speaks(AssignStmt(4, Flag(2), [(Num(1), 0)]))


def test_a_door_leading_nowhere_is_no_door_for_the_navmesh():
    """Its base is left out of the navmesh build's doors; a real one stays."""
    doors = [{'FormID': '01000801', 'EditorID': 'Way'}, {'FormID': '01000802', 'EditorID': 'Wall', LEADS_NOWHERE: '1'}]
    refs = [{'NAME': '01000801', 'XTEL.Door': 'x'}, {'NAME': '01000802'}]
    seen = without_marker_doors({'DOOR': doors, 'REFR': refs})
    assert seen['DOOR'] == doors[:1] and seen['REFR'] == refs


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


def test_a_wait_that_only_keeps_a_shot_up_is_a_hold():
    """A Wait after a camera shot is S_Hold, through a lockout; after a line of code to see, or the camera's return, a Wait."""
    names = [*NAMES, 'showObj', 'lockoutPlayer', 'showPlayer']
    library = LIBRARY + 'Int Function S_lockoutPlayer(Int on)\nFloat Function S_Hold(Int t)\n'
    calls = [(1, 12), (3,), (4, 1), (1, 18), (2, 1, 1), (1, 30), (3,), (5,), (1, 24)]
    body = [CallStmt(i * 4, f, tuple(map(Num, a)), kind=TASK) for i, (f, *a) in enumerate(calls)]
    translator = Translator(names, {'wait', 'showobj', 'showplayer'}, [], load_library(library))
    out = translator.translate('TMRgTest_A', 'test', Program('A', body, [], [5], 0), _Context(), False, ()).source
    assert [w for w in ('S_Wait(12)', 'S_Hold(18)', 'S_Wait(30)', 'S_Wait(24)') if w in out] == [
        'S_Wait(12)', 'S_Hold(18)', 'S_Wait(30)', 'S_Wait(24)']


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


class _Shells(_Context):
    """A scene holding only the program `loadball`."""

    def shell(self, program: str) -> int:
        """Shell 3 for `loadball`, else none."""
        return 3 if program == 'loadball' else -1


def test_a_shot_runs_its_projectile_program():
    """shootPlayer('loadball', ...) opens that program as a shell; a shot naming no program stays the spell."""
    names = ['NullFunction', 'shootPlayer']
    tr = Translator(names, set(), [], load_library('Int Function S_shootPlayer(Int a, Int b, Int c, Int d)\n'))
    body = [CallStmt(0, 1, (Other('string0'), Num(0), Num(0), Num(16384))),
            CallStmt(4, 1, (Other('string1'), Num(0), Num(0), Num(16384)))]
    source = tr.translate('TMRgTest_C', 'test', Program('C', body, ['loadball', 'nothing'], [], 0), _Shells(),
                          False, ()).source
    assert 'S_OpenShell(3)' in source and 'S_shootPlayer(' in source


def _pushes(actor: str, group: int, kind: int = 0) -> str:
    """The source of `actor`'s program that only pushes `group`: a task it waits on, or a multitask (`kind` 1)."""
    context = SceneContext(SimpleNamespace(use_scripts=(), dialogue=SimpleNamespace(log=SimpleNamespace(script_mark=lambda *_: None)),
                                          people=SimpleNamespace(made={'AVIK': 1, 'KRISAND': 2}), run=SimpleNamespace(library=None)), 'SCENE', actor, None)
    tr = Translator(['NullFunction', 'PushAnimation'], {'pushanimation'}, [], load_library(''))
    return tr.translate(f'TMRgSCENE_{actor}', 'test', Program('P', [CallStmt(0, 1, (Num(group), Num(3)), kind)], [], [], 0),
                        context, False, ()).source


def test_a_script_waits_for_a_persons_unseen_animation(monkeypatch):
    """A group goes round 3 times (6 frames), Avik's shown; a multitask, a group he has not, and a thing's do not wait."""
    monkeypatch.setattr(redguard_scripts, 'held_by', lambda *_: {1: [(0, 35), (0, 36), (3, 17), (2, 0), (1, 0)]})
    assert 'Task(S_ActAnimation(0.49), ' in _pushes('KRISAND', 1)
    assert 'Task(S_Act(0.49, "RGActAvikPlay", ""), ' in _pushes('AVIK', 1)
    for source in (_pushes('KRISAND', 1, 1), _pushes('AVIK', 7), _pushes('FLAG', 1)):
        assert 'S_ActAnimation' not in source and 'S_None() ; PushAnimation' in source


def test_only_those_with_motions_of_their_own_play_a_pushed_group(monkeypatch):
    """The boatman plays the clip, N'Gasta casts with his casting group alone, and nobody else acts."""
    monkeypatch.setattr(redguard_scripts, 'clips', lambda *_: {'Push157x3': SimpleNamespace(seconds=2.5)})
    assert 'S_PushAnimation("Push157x3", 2.50)' in _pushes('BOATMAN', 157)
    assert 'S_PushCast(-1)' in _pushes('NGASTATW', 102)
    assert 'S_None() ; PushAnimation' in _pushes('NGASTATW', 5) and 'S_None() ; PushAnimation' in _pushes('DRAM', 102)


def test_a_person_casts_with_the_group_he_changes_cyrus_with():
    """The archmage's spell is the group pushed just before PushPlayer (13), not his gesture on entering (10)."""
    assert 'S_PushCast(0)' in _pushes('JAGANVIR', 13) and 'S_PushCast' not in _pushes('JAGANVIR', 10)
    assert 'S_PushCast(1)' in _pushes('DRAM', 10)


def _blocks(*bodies: str) -> list:
    """A script's blocks, each of these lines."""
    return [line for n, body in enumerate(bodies) for line in (f'Function B{n}()', *body.split('|'), 'EndFunction', '')]


def test_how_long_before_its_time_a_block_may_run():
    """One that only moves, 2.5 s; one that sounds, a quarter; one that touches anything else, or a variable the other
    thread sets, not at all."""
    move, sound = '  Task(S_MoveObjectAxis(2, 131072, v2), 1)', '  S_Sound(1, 127, 0)|  EndTo(0)'
    assert early(_blocks(move, sound), 0)[1:7] == ['  If b == 0', '    Return 2.5', '  EndIf', '  If b == 1',
                                                   '    Return 0.25', '  EndIf']
    assert '  If b == 0' in early(_blocks(move, '  S_ShowMe()|  EndTo(0)'), 0)
    assert early(_blocks('  S_ShowMe()|  EndTo(0)'), 0) == []
    assert early(_blocks('  v2 = 1', move), 1) == []


def test_every_script_declares_the_engines_events():
    """Each converted script has every event of the engine as its own, so a save never goes on with one of a script that
    is gone."""
    declared = {line.split('(')[0] for line in own_events() if line.startswith('Event ')}
    engine = (ENGINE / 'TMRgSoup.psc').read_text(encoding='utf-8').splitlines()
    assert declared == {line.split('(')[0] for line in engine if line.startswith('Event ')} and 'Event OnUpdate' in declared
    out = Translator(NAMES, set(), [], load_library(LIBRARY)).translate(
        'TMRgTest_E', 'test', Program('E', [CallStmt(0, WAIT, (Num(5),))], [], [], 0), _Context(), False, ()).source
    assert all(line in out for line in own_events()) and '  Parent.OnActivate(akActionRef)' in out


def test_a_talker_opens_its_own_conversation_and_follows_the_picks():
    """A talker's own line-up opens the conversation; its menu waits for the dialogue's pick; an item its response
    gives is not given again."""
    tr = Translator(['NullFunction', 'PlayerLineUp', 'menuNew', 'menuProc', 'AddItem'], set(), [], load_library(''))
    body = [CallStmt(0, 1, ()), CallStmt(4, 2, ()), CallStmt(8, 3, ()), CallStmt(12, 4, (Num(11), Num(1)))]
    out = tr.translate('TMRgTest_T', 'test', Program('T', body, [], [], 0), _Context(), True, ())
    assert 'S_Converse()' in out.source and 'S_TalkMenu(0)' in out.source and out.talk_menus == [4]
    assert 'AddItem: its response does it' in out.source


def test_only_the_landing_belongs_to_the_opening():
    """The script that sets boatarrived waits for the opening; one that reads it, or sets another flag, does not."""
    assert 'Bool Function OfOpening()' in of_opening(['Function B22()', '  SetFlag(338, 1)', 'EndFunction'])
    assert not of_opening(['  If (Flag(338) == 1)', '  SetFlag(330, 1)', '  SetFlag(338, 0)'])


def test_a_menu_is_never_a_message_box():
    """A menu no talk reaches still waits for the dialogue's pick; one of a script without a talk does nothing."""
    names = ['NullFunction', 'menuNew', 'menuAddItem', 'menuProc']
    body = [CallStmt(0, 1, ()), CallStmt(4, 2, (Num(5), Num(0), Num(0))), CallStmt(8, 3, ())]
    talker, other = (Translator(names, set(), [], load_library('')).translate(
        'TMRgTest_M', 'test', Program('M', body, [], [], 0), _Context(), talks, ()).source for talks in (True, False))
    assert 'S_TalkMenu(0)' in talker and 'S_TalkMenu' not in other
    assert 'S_None() ; menuNew' in other and 'S_None() ; menuProc' in other


def test_a_prop_with_a_menu_becomes_a_talking_activator(monkeypatch):
    """The parrot's prop stands on a TACT of its model that the dialogue knows as a speaker; a mute prop stays."""
    monkeypatch.setattr(redguard_talkers, 'activate_labels', lambda *_: ['TALK TO PARROT'])
    model = f'Model.MODL=g{chr(92) * 2}prrta001.nif'
    out = defaultdict(list, REFR=[('r0', ['NAME=stat']), ('r1', ['NAME=stat'])], STAT=[('stat', [model])])
    library = SimpleNamespace(
        function_id=lambda name: 7, calls=lambda _s: [SimpleNamespace(actor='Parrot', function=7)],
        scene=lambda _s: SimpleNamespace(objects=[SimpleNamespace(script='PARROT'), SimpleNamespace(script='BOX')]))
    run = SimpleNamespace(out=out, library=library, derived={'shop:mpob:0': 'r0', 'shop:mpob:1': 'r1'}, form_id=lambda key: key)
    people = SimpleNamespace(made={}, voices={})
    export_talkers(run, people, ['SHOP'])
    assert people.made == {'PARROT': 'tact:PARROT'} and people.voices['PARROT'] == ('redguard', False)
    assert out['REFR'] == [('talk:SHOP:PARROT', ['NAME=tact:PARROT']), ('r1', ['NAME=stat'])]
    assert run.derived['shop:mpob:0'] == 'talk:SHOP:PARROT'
    assert out['TACT'][0][1][1:3] == ['FULL=Parrot', model]


def test_a_renewed_reference_is_followed_by_all_that_names_it():
    """The door back and a script's property name the new FormID; the other references keep theirs."""
    out = {'REFR': [('01AA0001', ['NAME=01BB0000']), ('01AA0002', ['XTEL.Door=01AA0001', 'Papyrus.Prop[0].Value=01AA0002,01AA0001'])]}
    renew_references(SimpleNamespace(out=out, renewed={'01AA0001': 'load-door:X'}, form_id=lambda key: '01CC0003'))
    assert out['REFR'] == [('01CC0003', ['NAME=01BB0000']),
                           ('01AA0002', ['XTEL.Door=01CC0003', 'Papyrus.Prop[0].Value=01AA0002,01CC0003'])]


def test_a_door_sounds_like_what_it_is_made_of():
    """Cloth and stone replace the wooden sound, a silent plank door gets it, and a script's own effect stays."""
    assert door_sound('133/4', {35}).startswith('Skyrim:') and door_sound('191/0', {35}) == 17
    assert door_sound('133/3', set()) == 35 and door_sound('133/3', {35}) is None
    assert door_sound('191/0', {17}) is None and door_sound('133/6', {35}) is None and door_sound(None, set()) is None


def test_a_generated_value_names_the_importers_record(monkeypatch):
    """`Generated:<EditorID>` is the record the importer made; an export quest naming the force-greet pool gets it a
    greeting slot."""
    monkeypatch.setitem(WELL_KNOWN_PROPERTIES, 'TES4ForceGreets', 0x123)
    assert authored_vmad(_record([('Q', 'object', 'Generated:TES4ForceGreets')])).endswith(
        struct.pack('<HhI', 0, -1, 0x123))
    quest = _record([('Greeters', 'object', 'Generated:TES4ForceGreets')])
    assert build_force_greet_slots({'QUST': [quest]}) == {'': (0, 1)}
    assert build_force_greet_slots({'QUST': [_record([('A', 'int', '1')])]}) == {}


def test_an_if_goes_to_its_body_or_past_it():
    """A condition's true side is the next instruction, its false side the one after its body."""
    source = _translate([IfStmt(0, [(Flag(1), 0, Num(1), 0)], [CallStmt(4, LIGHT, (Num(2), Num(3)))]),
                         CallStmt(8, LIGHT, (Num(4), Num(5)))])
    assert 'If (Flag(1) == 1)\n    Go(1)\n  Else\n    Go(2)' in source
    assert 'S_Light(2, 3)' in source and 'S_Light(4, 5)' in source


def _count_test(cmp: int, limit: int, body: list, after: list) -> str:
    """The first condition of a program testing `HaveItem(2) <cmp> <limit>` over `body`, then `after`."""
    names = ['NullFunction', 'HaveItem', 'RTXp', 'AddItem']
    context = SimpleNamespace(acts_on_player=False, log_mark=lambda _f: None, line=lambda *_a: (0, 'Said.', 1.0))
    tr = Translator(names, {'rtxp'}, [], load_library('Int Function S_HaveItem(Int n)\nInt Function S_AddItem(Int n, Int c)\n'))
    test = IfStmt(0, [(FnValue(1, (Num(2),)), cmp, Num(limit), 0)], body)
    source = tr.translate('TMRgTest_A', 'test', Program('A', [test, *after], [], [], 0), context, False, ()).source
    return source.split('Function B0()', 1)[1].split('  If ', 1)[1].split('\n', 1)[0]


def test_a_carry_limit_always_lets_him_take_it_and_a_price_stays():
    """A count whose one side only has Cyrus refuse goes the other way; one with another line there is asked."""
    refusal = CallStmt(4, 2, (Num(struct.unpack('<i', b'cxgp')[0]),), kind=TASK)
    remark = CallStmt(4, 2, (Num(struct.unpack('<i', b'cmg3')[0]),), kind=TASK)
    give = [CallStmt(4, 3, (Num(2), Num(5))), JumpStmt(6, 'end', 0)]
    later = [CallStmt(8, refusal.function, refusal.args, kind=TASK)]
    assert _count_test(2, 496, give, later) == 'True'
    assert _count_test(5, 500, [refusal], give) == 'False'
    assert _count_test(5, 500, [remark], give) == '(S_HaveItem(2) >= 500)'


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


def test_use_menu_pages_of_nine_with_more(monkeypatch):
    """Ten items make two pages: nine buttons and "More...", then one and "Nothing"; a set of items is asked once."""
    run, dialogue = _Run(), SimpleNamespace(items={i: (f'{i:08X}', '') for i in range(10)}, rtx={})
    monkeypatch.setattr(redguard_menus, 'item_names', lambda *_: {i: f'Rune {i}' for i in range(10)})
    menus, asked = Menus(run, dialogue, {}), list(range(10))
    pages = menus.use_menus(asked)
    assert len(pages) == 2 and menus.use_menus(asked) == pages and len(run.out['MESG']) == 2
    first = run.out['MESG'][0][1]
    assert 'Button[9].Text=More...' in first and not any(ln.startswith('Button[10]') for ln in first)
    assert sum(ln.startswith('Button[') and '.Text=' in ln for ln in run.out['MESG'][1][1]) == 2


def test_rope_links_stack_downwards():
    """Each link sits its own height below the last, from the top down (Redguard's y is down)."""
    link = Model('v', [(0, -2, 0), (1, 8, 0), (0, 8, 1)], [Face([0, 1, 2], True)])
    model, length = rope_model(link, 3)
    assert length == 30 and len(model.vertices) == 9 and len(model.faces) == 3
    assert min(v[1] for v in model.vertices) == 0 and max(v[1] for v in model.vertices) == 30
    assert model.faces[2].vertices == [6, 7, 8] and model.piece == 2


def test_an_object_carries_its_redguard_angles_when_the_placed_ones_are_ambiguous():
    """One angle reads back from the placed reference; two, or an upside-down pitch, do not."""
    def placed(*angles):
        """An object with these angles, in 2048ths."""
        return Placed('A', 'B', (0, 0, 0), (), False, angles=angles)
    assert start_angles(placed(0, 512, 0)) == []
    assert start_angles(placed(128, 0, 0)) == []
    assert start_angles(placed(1024, 0, 0)) == [('Angles', 'floats', '180.0000,0.0000,0.0000')]
    assert start_angles(placed(15, 192, 0)) == [('Angles', 'floats', '2.6367,33.7500,0.0000')]


# ----------------------------------------------------------------------------
# Scenery that only sounds
# ----------------------------------------------------------------------------

def _scenery(body: list, others: dict = None):
    """A library of one scene whose script WATER has `body`; functions 1 AmbientSound, 2 Sound, 3 Wait, 4 other."""
    ids = {'AmbientSound': 1, 'Sound': 2, 'Wait': 3}
    programs = {'WATER': Program('WATER', body, [], [], 0), **(others or {})}
    return SimpleNamespace(function_id=lambda name: ids.get(name, -1), scripts=lambda _scene: (programs, []))


def test_only_a_script_that_just_sounds_loses_it():
    """An if, another call, or another script naming the object keeps the script."""
    end = JumpStmt(9, 'end', 0)
    sound = CallStmt(0, 1, (Num(3), Num(-70), Num(0)))
    assert sounding(_scenery([sound, end]), 'S', 'WATER').loops == [(3, -70, 0)]
    assert sounding(_scenery([sound, CallStmt(1, 4, ()), end]), 'S', 'WATER') is None
    assert sounding(_scenery([IfStmt(1, [], [sound]), end]), 'S', 'WATER') is None
    namer = {'LEVER': Program('LEVER', [], ['water'], [], 0)}
    assert sounding(_scenery([sound, end], namer), 'S', 'WATER') is None


def test_a_cycle_of_sounds_is_one_seamless_recording():
    """The waits place each sound, and one that outlasts the cycle goes on at its start."""
    body = [CallStmt(0, 2, (Num(5), Num(0), Num(0))), CallStmt(1, 3, (Num(10),)), CallStmt(2, 2, (Num(6), Num(0), Num(0))),
            CallStmt(3, 3, (Num(10),)), JumpStmt(9, 'end', 0)]
    library = _scenery(body)
    plays, seconds = schedule(library, library.scripts('S')[0]['WATER'], 0.0, None)
    assert (plays, seconds) == ([(0.0, 5), (1.0, 6)], 2.0)
    pcm = mixed(plays, seconds, 2, lambda effect: [effect] * 3)
    assert struct.unpack('<4h', pcm) == (5 + 6, 5, 5 + 6, 6)
