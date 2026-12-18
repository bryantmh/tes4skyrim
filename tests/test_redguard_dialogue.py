"""Redguard dialogue: RTX recordings, sentence case, following SOUP code into routes, and cutting routes into
responses."""

import struct

from tes4_export.redguard_dialogue import Dialogue, route_segments
from tes4_export.redguard_routes import EQ, NE, Cursor, Talk, follow, menu_items, talk_starts
from tes4_export.redguard_script import load_rtx, sentence_case, wav_bytes
from tes4_export.redguard_soup import AssignStmt, CallStmt, Flag, FnValue, IfStmt, JumpStmt, Local, Num, Program
from script_convert.pipeline import scan_say_topic_fids
from tes5_import.base import object_scripts
from tes5_import.dialogue import speak_as

NAMES = ['NullFunction', 'RTX', 'RTXp', 'menuNew', 'menuAddItem', 'menuProc', 'menuSelection', 'PlayerLineUp',
         'AddLog']
RTX, RTXP, MENU_NEW, MENU_ADD, MENU_PROC, MENU_SEL, LINE_UP, ADD_LOG = range(1, 9)


def _rtx(entries: list) -> bytes:
    """An RTX file of (tag, text, pcm or None) entries, 8-bit 11025 Hz when recorded."""
    body, index = b'', b''
    for tag, text, pcm in entries:
        payload = struct.pack('<BBHH', 0, 1 if pcm else 0, len(text), 0) + text.encode('latin1')
        if pcm:
            header = bytearray(27)
            struct.pack_into('<i', header, 8, 11025)
            struct.pack_into('<i', header, 0x16, len(pcm))
            payload += bytes(header) + pcm
        index += tag.encode('latin1') + struct.pack('<ii', len(body), len(payload))
        body += payload
    return body + index + b'RNAV' + struct.pack('<ii', len(body), len(entries))


def test_rtx_recording_is_a_wav():
    """A recorded entry keeps its text and its PCM, written as a mono 8-bit WAV; a text entry has none."""
    data = _rtx([('ab1c', 'HELLO.', b'\x80\x81\x82'), ('ab2c', 'BYE.', None)])
    entries = load_rtx(data)
    assert entries['ab1c'].text == 'HELLO.' and entries['ab1c'].rate == 11025 and entries['ab1c'].bits == 8
    wav = wav_bytes(data, entries['ab1c'])
    assert wav[:4] == b'RIFF' and wav[-3:] == b'\x80\x81\x82' and struct.unpack_from('<HH', wav, 20) == (1, 1)
    assert wav_bytes(data, entries['ab2c']) == b''


def test_sentence_case():
    """Sentences start capitalized; "I", proper nouns and their possessives keep capitals; mixed case is kept."""
    nouns = {'hunding', "j'ffer", 'iszara'}
    assert sentence_case("I'D LIKE TO SEE HUNDING'S STATUE. ISZARA IS GONE.", nouns) == \
        "I'd like to see Hunding's statue. Iszara is gone."
    assert sentence_case("HELLO, J'FFER.", nouns) == "Hello, J'ffer."
    assert sentence_case('Already Mixed case.', nouns) == 'Already Mixed case.'


def _talk(body: list) -> Talk:
    """A Talk over one actor's statements."""
    return Talk(NAMES, 'ACTOR', Program('ACTOR', body, [], [0, 0], 0))


def test_unknown_flag_splits_the_route():
    """An if on a flag the path does not know gives two routes, each keeping its side of the condition."""
    body = [CallStmt(0, LINE_UP, ()),
            IfStmt(4, [(Flag(3), EQ, Num(1), 0)], [CallStmt(8, RTX, (Num(7),))]),
            CallStmt(12, MENU_NEW, ())]
    talk = _talk(body)
    routes = follow(talk, Cursor(talk.index.at[0]), {}, [])
    sides = sorted((r.conditions[0][0].cmp, [e[0] for e in r.events]) for r in routes)
    assert sides == [(EQ, ['npc', 'menu']), (NE, ['menu'])]


def test_a_talk_without_a_line_up_starts_after_its_idle_loop():
    """No PlayerLineUp: the talk starts at the last jump target before the first menu, and a route jumping back
    before it ends the talk (the catacomb prisoner's EndTo(37), then EndTo(13))."""
    body = [CallStmt(0, RTX, (Num(1),)), JumpStmt(4, 'end', 0), JumpStmt(8, 'end', 12),
            CallStmt(12, RTXP, (Num(2),)), CallStmt(16, RTX, (Num(3),)), CallStmt(20, ADD_LOG, (Num(9),)),
            JumpStmt(24, 'end', 0), CallStmt(28, MENU_NEW, ())]
    assert talk_starts(body, LINE_UP, MENU_NEW) == [12]
    assert talk_starts([CallStmt(0, LINE_UP, ())] + body[1:], LINE_UP, MENU_NEW) == [0]
    talk = _talk(body)
    assert talk.loose and talk.starts == [12]
    [route] = follow(talk, Cursor(talk.index.at[12]), {}, [])
    assert route.events == [('player', 2), ('npc', 3), ('log', 9), ('bye',)]


def test_menu_items_and_their_routes():
    """A menu's items with their if's conditions; a selection's route sets a variable, writes the log and goes back
    to the menu."""
    menu = [CallStmt(0, MENU_NEW, ()),
            CallStmt(4, MENU_ADD, (Num(11), Num(0), Num(1))),
            IfStmt(8, [(Local(1), EQ, Num(1), 0)], [CallStmt(12, MENU_ADD, (Num(22), Num(0), Num(2)))]),
            CallStmt(16, MENU_PROC, ()),
            AssignStmt(20, Local(0), [(FnValue(MENU_SEL, ()), 0)]),
            IfStmt(24, [(Local(0), EQ, Num(1), 0)], [CallStmt(28, RTXP, (Num(5),)), CallStmt(32, RTX, (Num(6),)),
                                                     AssignStmt(36, Local(1), [(Num(1), 0)]),
                                                     CallStmt(40, ADD_LOG, (Num(9),)), JumpStmt(44, 'goto', 0)])]
    talk = _talk(menu)
    items = menu_items(talk, 0)
    assert [(i.tag, i.index, [[a.key for a in c] for c in i.conditions]) for i in items] == \
        [(11, 1, []), (22, 2, [['L:ACTOR:1']])]
    (route,) = follow(talk, items[0].after.clone(), {items[0].selection_key: 1}, [], 0)
    assert route.events == [('player', 5), ('npc', 6), ('set', 'L:ACTOR:1', 1), ('log', 9), ('menu', 0)]


def test_segments_split_at_later_player_lines():
    """A later line of Cyrus's after the speaker answered starts a new segment; effects stay with their segment."""
    events = [('player', 1), ('npc', 2), ('set', 'F1', 1), ('player', 3), ('npc', 4), ('bye',)]
    assert route_segments(events) == [[1, [2], [('set', 'F1', 1)]], [3, [4], []]]
    assert route_segments([('npc', 2), ('bye',)]) == [[None, [2], []]]


def test_log_stage_is_the_rtx_place():
    """A log stage comes from the entry's place in the RTX index, whatever order the export asks in."""
    def stages(order):
        """{tag: stage} asked for in `order` from a fresh three-entry RTX."""
        d =Dialogue.__new__(Dialogue)
        d.rtx_order, d.stages = {'aaaa': 0, 'bbbb': 1, 'cccc': 2}, {}
        return {t: d.log_stage(struct.unpack('<i', t.encode('latin1'))[0]) for t in order}
    assert stages(['cccc', 'aaaa']) == {'cccc': 30, 'aaaa': 10}
    assert stages(['aaaa', 'cccc']) == {'aaaa': 10, 'cccc': 30}
    assert stages(['zzzz']) == {'zzzz': 0}


def test_a_topic_declares_its_speak_as_sites():
    """A DIAL's `SpeakAs[k]=emitter|voice|in_head` is a call site like Oblivion's `emitter.Say topic 1 voice 1`."""
    by_type = {'DIAL': [{'EditorID': 'RGLineb71d0062CYRUS', 'SpeakAs[0]': 'RGSpeaker00EF9C8A|RGCYRUS|1'}],
               'NPC_': [{'EditorID': 'RGCYRUS'}]}
    assert speak_as.scan_speak_as_calls(by_type) == [('rgspeaker00ef9c8a', 'rgcyrus', 'rglineb71d0062cyrus', True)]


def test_a_speak_as_value_is_the_scene_made_for_it():
    """`SpeakAs:<emitter>|<voice>|<topic>` in an authored property is the scene the import minted for that site."""
    speak_as.reset()
    speak_as._SCENES[('rgspeaker1', 'rgcyrus', 'rgline1')] = 0x123456
    assert object_scripts._authored_form('SpeakAs:RGSpeaker1|RGCYRUS|RGLine1') == 0x123456
    speak_as.reset()


def test_a_marked_line_topic_is_script_said():
    """`ScriptSaid=1` (Redguard's line topics) gets the LineBegan/LineEnded fragments SayLine waits on."""
    by_type = {'DIAL': [{'EditorID': 'RGLineb72a3762BRENNAN', 'FormID': '00AFDED8', 'ScriptSaid': '1'},
                        {'EditorID': 'RGTalkOther', 'FormID': '00000AAA'}]}
    assert scan_say_topic_fids(by_type) == {'00AFDED8'}


def test_a_speaker_clone_drops_the_emitters_script():
    """The speak-as clone of a script carrier copies no Papyrus keys, so the carrier's program runs once."""
    assert 'Papyrus.Script'.startswith(speak_as._CLONE_DROP_PREFIXES)
    assert 'ScriptMoved'.startswith(speak_as._CLONE_DROP_PREFIXES)
