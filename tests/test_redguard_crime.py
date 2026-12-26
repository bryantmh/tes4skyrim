"""Redguard's old law dropped from its programs, and the jail, guards and arrest talk that stand in for it."""

import struct
import wave
from collections import defaultdict
from io import BytesIO
from types import SimpleNamespace

from tes4_export import redguard_crime as crime
from tes4_export import redguard_guard_voices as guard_voices
from tes4_export.redguard_additions import line_value
from tes4_export.redguard_guard_voices import PAUSE, without
from tes4_export.redguard_soup import CallStmt, Flag, FnValue, IfStmt, Num, OtherStmt

HELD, ATTACK = 7, 9


def _attack_if(*conditions) -> IfStmt:
    """An if around the guard's attack."""
    return IfStmt(0, list(conditions), [CallStmt(4, ATTACK, ())])


def test_a_drawn_weapon_and_the_escape_no_longer_count():
    """`IsHoldingWeapon() = 1 or escaped = 1` is answered no at any depth; other flags and statements stay."""
    test = _attack_if((FnValue(HELD, (), 'Player'), 0, Num(1), 2), (Flag(crime.ESCAPED), 0, Num(1), 0))
    other = IfStmt(8, [(Flag(108), 0, Num(0), 0)], [test])
    end = OtherStmt(12, 'return')
    body = crime.settled([other, end], crime.SETTLED['GUARD01'], HELD)
    assert body[1] is end and body[0].conditions == other.conditions
    assert [(lhs, rhs) for lhs, _, rhs, _ in body[0].body[0].conditions] == [(Num(0), Num(1)), (Num(0), Num(1))]


def test_only_the_guards_and_the_jails_dram_are_settled():
    """The palace's Dram and the soldiers who hunt Cyrus keep their programs; the jail's Dram leaves a prisoner be."""
    def program():
        """A program attacking until Cyrus is out of the catacombs."""
        return SimpleNamespace(body=[_attack_if((Flag(crime.ESCAPED), 0, Num(0), 0))])

    scenes = {'JAILINT': {'DRAM': program(), 'GUARDJL2': program()}, 'PALACE': {'DRAM': program(), 'GUARDTS2': program()}}
    library = SimpleNamespace(function_id=lambda name: HELD, scripts=lambda scene: (scenes[scene], []))
    crime.drop_old_law(library, scenes)
    asked = {(s, a): p.body[0].conditions[0][0] for s, actors in scenes.items() for a, p in actors.items()}
    assert asked == {('JAILINT', 'DRAM'): Num(1), ('JAILINT', 'GUARDJL2'): Flag(crime.ESCAPED),
                     ('PALACE', 'DRAM'): Flag(crime.ESCAPED), ('PALACE', 'GUARDTS2'): Flag(crime.ESCAPED)}


def _jail(tmp_path) -> SimpleNamespace:
    """An export with the jail's cell door, another door of its model, its scripted lock and the way out."""
    out = defaultdict(list)
    cell = f'cell:{crime.JAIL}'

    def at(name, x, y, *more):
        """A reference in the jail."""
        return [f'NAME={name}', f'ParentCELL={cell}', f'PosX={x}', f'PosY={y}', 'PosZ=-344', *more]

    out['STAT'] = [('stat:door', ['Model.MODL=necro\\\\jaildor1.nif'])]
    out['CONT'] = [('cont:chest', ['Model.MODL=island\\\\rr_lidded.nif'])]
    out['REFR'] = [
        ('near', at('stat:door', -152, -832)), ('far', at('stat:door', 576, -280)),
        ('lock', at('marker', -113, -768, f'Papyrus.Script={crime.LOCKED_SCRIPT}')),
        ('other lock', at('marker', 504, -246, f'Papyrus.Script={crime.LOCKED_SCRIPT}')),
        ('exit', at('door', -832, 288, 'XTEL.Door=street', 'XTEL.PosX=10', 'XTEL.PosY=20', 'XTEL.PosZ=30', 'XTEL.RotZ=1')),
        ('street', ['NAME=door', 'ParentCELL=town', 'PosX=0', 'PosY=0', 'PosZ=0'])]
    (tmp_path / 'necro').mkdir()
    (tmp_path / 'necro' / 'jaildor1.nif').write_bytes(b'door')
    return SimpleNamespace(out=out, form_id=lambda key: '0100ABCD' if key == crime.GUARD_CLASS else key,
                           meshes=tmp_path)


def _dialogue() -> SimpleNamespace:
    """A dialogue whose one town guard is an Imperial man."""
    return SimpleNamespace(quest='quest', people=SimpleNamespace(voices={'GUARD01': ('imperial', False)}))


def test_the_jail_gets_a_locked_cell_and_paired_markers(tmp_path):
    """The empty cell's door is a pickable DOOR with its own mesh, its script gone; the markers lead to each other."""
    run = _jail(tmp_path)
    crime.export_crime(run, _dialogue(), {})
    refs = dict(run.out['REFR'])
    assert line_value(refs['near'], 'NAME') == 'door:jail cell' and line_value(refs['far'], 'NAME') == 'stat:door'
    assert int(line_value(refs['near'], 'XLOC.Level')) < 100
    assert 'lock' not in refs and 'other lock' in refs
    assert (tmp_path / 'redguard' / 'jailcelldoor.nif').read_bytes() == b'door'
    outside, inside = refs['jail:outside'], refs['jail:inside']
    assert line_value(outside, 'ParentCELL') == 'town' and line_value(outside, 'PosX') == '10.0'
    assert (line_value(outside, 'XTEL.Door'), line_value(inside, 'XTEL.Door')) == ('jail:inside', 'jail:outside')
    assert any(line_value(lines, 'EditorID') == 'StolenGoods' for _, lines in run.out['CONT'])


def test_a_fine_is_offered_only_to_one_who_can_pay(tmp_path):
    """Both challenges ask for a town guard and a bounty; the one for an empty purse leaves out the fine. They outrank
    Oblivion's Crime quest (90), whose guards are Imperials too."""
    run = _jail(tmp_path)
    crime.export_crime(run, _dialogue(), {})
    infos, quests = dict(run.out['INFO']), dict(run.out['QUST'])
    assert int(line_value(quests[line_value(infos['info:arrest:1'], 'QSTI.Quest')], 'DATA.Priority')) > 90
    for able, choices in ((1, 3), (0, 2)):
        lines = infos[f'info:arrest:{able}']
        asked = [struct.unpack_from('<H', bytes.fromhex(line_value(lines, f'Condition[{i}].Raw')), 8)[0] for i in range(3)]
        assert asked == [crime.GET_IS_CLASS, crime.GET_CRIME_GOLD, crime.CAN_PAY]
        assert line_value(lines, 'ChoiceCount') == str(choices)


def test_a_voiced_line_gets_its_file_and_the_rest_are_subtitles(tmp_path):
    """A line with a voice has the file its response names; one without is a Silent subtitle."""
    run = SimpleNamespace(out=defaultdict(list), form_id=lambda key: '0100ABCD' if key == crime.GUARD_CLASS else key.replace(':', '-'), meshes=tmp_path / 'meshes')
    talk = crime.guard_talk(run, _dialogue(), {'steal_1': b'thief'})
    for key in ('steal_1', 'steal_2'):
        talk.say(key, key, ('Steal', 'topic'), 0, [])
    folder = tmp_path / 'sound' / 'voice' / 'Redguard.esm' / 'Imperial' / 'm'
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == {'RGCrime_Steal_steal_1_1.wav': b'thief'}
    assert [('Response[0].Silent=1' in lines) for _, lines in run.out['INFO']] == [False, True]


def test_no_crime_line_assumes_the_players_race_or_sex():
    """The player is any race and either sex."""
    words = ' '.join(line['text'] for line in crime.crime_lines()).lower().split()
    assert not {'redguard', 'redguard.', 'cyrus', 'man', 'man.', 'sir', 'woman', 'lad', 'son'} & set(words)


def test_a_word_left_out_of_a_recording_becomes_a_pause():
    """The seconds named go, a short silence stands there, and both sides keep their sound, at either sample size."""
    for width, loud, silence in ((2, (1000).to_bytes(2, 'little'), bytes(2)), (1, b'\xa0', b'\x80')):
        with wave.open(clip := BytesIO(), 'wb') as out:
            out.setparams((1, width, 1000, 0, 'NONE', ''))
            out.writeframes(loud * 1000)
        with wave.open(BytesIO(without(clip.getvalue(), 0.4, 0.7))) as cut:
            sound = cut.readframes(cut.getnframes())
        pause = int(PAUSE * 1000)
        assert len(sound) == width * (700 + pause)
        assert sound[400 * width:(400 + pause) * width] == silence * pause
        assert sound[:width] == loud and sound[-width:] == loud


def test_changed_guard_lines_change_the_voice_note(tmp_path, monkeypatch):
    """The sounds stage remakes voices when the note changes: another recording changes it, the same one does not."""
    monkeypatch.setattr(guard_voices, 'pinned_pack', lambda *_: None)
    monkeypatch.setattr(guard_voices, 'crime_lines', lambda: [{'key': 'attack_1', 'text': 'Halt!', 'recorded': 'zb34'}])
    notes = []
    for sound in (b'one', b'one', b'two'):
        (tmp_path / 'voice_source.json').write_text('"treble"', 'utf-8')
        library = SimpleNamespace(recording=lambda tag, sound=sound: sound)
        assert guard_voices.line_voices(library, {}, tmp_path) == {'attack_1': sound}
        notes.append((tmp_path / 'voice_source.json').read_text('utf-8'))
    assert notes[0] == notes[1] != notes[2] and notes[0].startswith('"treble" ')
