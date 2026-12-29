"""Fallout's radio stations: each one's talk with itself, which LegacyRuntime plays.

A station's lines are told apart by quest, so before any topic converts, each station gets topics of
its own holding only its own lines, owned by the quest `TES4Radio`. LegacyRuntime picks a topic's line,
plays its recording and goes on to one of the topics it links to.

See: docs/commentary/tes5_import_radio_falloutnv.md
"""

import re
import struct

from script_convert import pipeline as scripts

from ..base.master_export import records_of, values_of, with_masters
from ..base.owned_records import emit_global
from ..base.text_reader import export_formid, get_formid, get_int, get_str
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord, pack_uint32_subrecord
from .radio_lines_falloutnv import RADIO_QUEST, RADIO_SONGS, radio_state

#: TACT record flags Radio Station, Non-Pipboy and Continuous Broadcast.
_STATION, _HIDDEN, _ENDLESS = 0x20000, 0x10000000, 0x40000000

#: The topic every station starts from.
_HELLO = '00000126'

#: Condition function GetIsID.
_GET_IS_ID = 72

#: A script starting a station on a topic it names, and the global that says whether a station broadcasts.
_STARTS, ON_AIR = re.compile(r'(\w+)\.StartRadioConversation[\s,]+"?(\w+)', re.I), 'TES4RadioOn'

TUNED_GLOBAL, LAST_GLOBAL = 'TES4RadioTuned', 'TES4RadioLast'


def _conditions(rec: dict) -> list:
    """The raw source conditions of a record, as hex."""
    return [rec[f'Condition[{i}].Raw'] for i in range(get_int(rec, 'ConditionCount'))
            if f'Condition[{i}].Raw' in rec]


def _names(raw: str) -> str:
    """The FormID a `GetIsID(x) == 1` condition names, '' for any other condition."""
    data = bytes.fromhex(raw)
    kind, value, func, param = data[0], *struct.unpack_from('<fH2xI', data, 4)
    return f'{param:08X}' if func == _GET_IS_ID and value == 1.0 and not kind >> 5 else ''


def _forget_station(rec: dict, station: str) -> None:
    """Drop the conditions of `rec` naming `station`: whose line it is was settled here."""
    kept = [raw for raw in _conditions(rec) if _names(raw) != station]
    for i in range(get_int(rec, 'ConditionCount')):
        rec.pop(f'Condition[{i}].Raw', None)
    rec.update({f'Condition[{i}].Raw': raw for i, raw in enumerate(kept)}, ConditionCount=str(len(kept)))


def _links(info: dict) -> tuple:
    """The topics a line links to."""
    return tuple(info[f'Choice[{i}]'] for i in range(get_int(info, 'ChoiceCount')) if f'Choice[{i}]' in info)


def _masters_speak(masters) -> set:
    """The low ids of the stations the masters give a first line."""
    quests = {rec['FormID'][2:]: rec for rec in values_of(masters, 'QUST')}
    firsts = [info for info in values_of(masters, 'INFO') if info.get('ParentDIAL') == _HELLO]
    asked = firsts + [quests[quest] for quest in {info.get('QSTI.Quest', '')[2:] for info in firsts} if quest in quests]
    return {name[2:] for rec in asked for name in map(_names, _conditions(rec)) if name}


def _placed_stations(by_type: dict, masters) -> list:
    """[(TACT, its placed references)] of every radio station placed with who hears it, but those the masters speak for.

    See: docs/commentary/tes5_import_radio_falloutnv.md#masters-stations
    """
    placed, spoken = {}, _masters_speak(masters)
    for ref in with_masters(by_type, masters, 'REFR').values():
        if 'XRDO.Range' in ref and ref.get('NAME', '')[2:] not in spoken:
            placed.setdefault(ref.get('NAME'), []).append(ref)
    return [(rec, placed[fid]) for fid, rec in with_masters(by_type, masters, 'TACT').items()
            if get_int(rec, 'RecordFlags') & _STATION and fid in placed]


def _started_topics(by_type: dict, dials: dict) -> dict:
    """{a station reference's EditorID, lowercase: {EditorID, lowercase: topic} but RadioHello scripts start it on}."""
    topics = {get_str(rec, 'EditorID').lower(): fid for fid, rec in dials.items()}
    out = {}
    for text in scripts.script_texts(by_type):
        for line in text.splitlines() if 'startradioconversation' in text.lower() else ():
            for ref, topic in _STARTS.findall(line.split(';', 1)[0]):
                if topics.get(topic.lower(), _HELLO) != _HELLO:
                    out.setdefault(ref.lower(), {})[topic.lower()] = topics[topic.lower()]
    return out


def _own_topics(station: str, lines: dict, quests: dict, started: list) -> tuple:
    """({topic: this station's lines}, its quests): from RadioHello and the `started` topics along the links.

    RadioHello's lines name the station, a started topic's no other speaker, and the rest are of those lines' quests.
    See: docs/commentary/tes5_import_radio_falloutnv.md#started-topics
    """
    def named(info):
        """The speakers a line and its quest ask for."""
        quest = quests.get(info.get('QSTI.Quest'), {})
        return {name for rec in (info, quest) for name in map(_names, _conditions(rec)) if name}

    found = {_HELLO: [info for info in lines.get(_HELLO, ()) if station in named(info)],
             **{topic: [info for info in lines.get(topic, ()) if named(info) <= {station}] for topic in started}}
    own = {info.get('QSTI.Quest') for infos in found.values() for info in infos}
    todo = [link for infos in found.values() for info in infos for link in _links(info)]
    while todo:
        topic = todo.pop()
        if topic not in found:
            found[topic] = [info for info in lines.get(topic, ()) if info.get('QSTI.Quest') in own]
            todo += [link for info in found[topic] for link in _links(info)]
    return {topic: infos for topic, infos in found.items() if infos}, own


def _give_topic(writer, station: dict, topic: dict, infos: list) -> dict:
    """A topic of `station`'s own holding `infos`, moved there from the shared `topic`."""
    name = f"{RADIO_QUEST}{get_str(station, 'EditorID')}{get_str(topic, 'EditorID')}"
    fid = export_formid(writer.derive_formid('RADIO_DIAL', name))
    for info in infos:
        info['ParentDIAL'] = fid
    return {'Signature': 'DIAL', 'FormID': fid, 'EditorID': name, 'RecordFlags': '0', 'QuestCount': '1',
            'Quest[0]': infos[0]['QSTI.Quest'], 'DATA.Type': '0', 'DATA.Flags': '0'}


def _claim_lines(writer, station: dict, topics: dict, dials: dict, shared: set) -> tuple:
    """(the station's topics {source topic: DIAL record}, the new ones), its lines freed of conditions on it."""
    own, new = {}, []
    for topic, infos in topics.items():
        if topic in shared:
            own[topic] = _give_topic(writer, station, dials[topic], infos)
            new.append(own[topic])
        else:
            own[topic] = dials[topic]
            own[topic]['DATA.Type'] = '0'
    for info in (info for infos in topics.values() for info in infos):
        _forget_station(info, station['FormID'])
        links = tuple(own[link]['FormID'] for link in _links(info) if link in own)
        fid = get_formid(info, 'FormID') & 0xFFFFFF
        radio_state['links'][fid] = links
        radio_state['responses'][fid] = [(get_int(info, f'Response[{i}].ResponseNumber') or i + 1,
                                          radio_state['sounds'].get(info.get(f'Response[{i}].Sound')))
                                         for i in range(get_int(info, 'ResponseCount'))]
        for i in range(get_int(info, 'ChoiceCount')):
            info.pop(f'Choice[{i}]', None)
        info['ChoiceCount'] = '0'
        _blank_song_text(info)
    return own, new


def _blank_song_text(info: dict) -> None:
    """A song's response text is a note to Fallout's writers: a blank, so the line still plays."""
    for i in range(get_int(info, 'ResponseCount')):
        if f'Response[{i}].Sound' in info:
            info[f'Response[{i}].ResponseText'] = ' '


def _write_quest(writer, quest: int, found: list) -> None:
    """The start-game quest `TES4Radio`, which owns the stations' topics and answers the scripts' commands."""
    props = {'Tuned': ('object', radio_state['tuned']), 'Last': ('object', radio_state['last']),
             'Stations': ('objects', [get_formid(s['ref'], 'FormID') for s in found]),
             'OnAir': ('objects', [s['on'] for s in found])}
    subs = pack_string_subrecord('EDID', RADIO_QUEST)
    subs += pack_subrecord('VMAD', scripts.build_vmad_quest_script('TES4_Radio', props))
    subs += pack_subrecord('DNAM', struct.pack('<HBBII', 0x0011, 0, 0, 0, 0)) + pack_subrecord('NEXT', b'')
    subs += pack_uint32_subrecord('ANAM', 0)
    writer.add_record('QUST', pack_record('QUST', quest, 0, subs))


def _build_station(writer, rec: dict, refs: list, own: dict, started: dict) -> list:
    """The rows of station `rec`, whose topics are `own`, one per placed reference."""
    flags, edid = get_int(rec, 'RecordFlags'), get_str(rec, 'EditorID')
    endless = int(bool(flags & _ENDLESS))
    radio_state['topics'] |= {get_formid(dial, 'FormID') & 0xFFFFFF for dial in own.values()}
    return [{'rec': rec, 'ref': ref, 'on': emit_global(writer, f'{ON_AIR}{edid}{i or ""}', 's', endless),
             'starts': {name: get_formid(own[topic], 'FormID') for name, topic in _starts(ref, started).items() if topic in own},
             'endless': endless, 'hello': get_formid(own[_HELLO], 'FormID'), 'hidden': bool(flags & _HIDDEN)}
            for i, ref in enumerate(refs)]


def _starts(ref: dict, started: dict) -> dict:
    """The topics scripts start the station placed as `ref` on, by EditorID."""
    return started.get(get_str(ref, 'EditorID').lower(), {})


def _masters_stations(masters, master_index) -> dict:
    """{property name: FormID} of the globals saying whether the masters' stations broadcast."""
    names = (ON_AIR + get_str(rec, 'EditorID') for _key, rec in records_of(masters, 'TACT')
             if get_int(rec, 'RecordFlags') & _STATION)
    found = {name: master_index.find_by_edid(b'GLOB', name) for name in names}
    return {name: fid for name, fid in found.items() if fid}


def _find_stations(by_type: dict, masters, dials: dict, quests: dict, started: dict) -> list:
    """[(TACT, its references, its topics' lines, its quests)] of the stations with something to say."""
    lines = {}
    for info in by_type.get('INFO', ()):
        if info['FormID'] not in masters:
            lines.setdefault(info.get('ParentDIAL'), []).append(info)
    found = [(rec, refs, *_own_topics(rec['FormID'], lines, quests, [t for ref in refs for t in _starts(ref, started).values()]))
             for rec, refs in _placed_stations(by_type, masters)]
    return [row for row in found if _HELLO in row[2]]


def build_radio(by_type: dict, writer, ctx=None) -> dict:
    """{property name: FormID} of the radio's quest and the masters' stations; its own stations' lines are split.

    Changes `by_type`: a topic two stations share, RadioHello above all, or a master's is split into one per station.
    `ctx`: the plugin's OverrideContext.
    See: docs/commentary/tes5_import_radio_falloutnv.md#playing
    """
    masters = ctx.master_export if ctx else {}
    radio_state.update(quest=0, topics=set(), links={}, responses={}, stations=[],
                       sounds={fid: get_str(rec, 'FNAM.Filename')
                               for fid, rec in with_masters(by_type, masters, 'SOUN').items()})
    RADIO_SONGS.clear()
    dials, quests = with_masters(by_type, masters, 'DIAL'), with_masters(by_type, masters, 'QUST')
    started = _started_topics(by_type, dials)
    found = _find_stations(by_type, masters, dials, quests, started)
    props = _masters_stations(masters, ctx.master_index) if ctx else {}
    if not found:
        return props
    uses = [topic for _rec, _refs, topics, _own in found for topic in topics]
    shared = {_HELLO} | {topic for topic in uses if uses.count(topic) > 1 or topic in masters}
    radio_state.update(quest=writer.derive_formid('SYNTH_QUST', RADIO_QUEST),
                       tuned=emit_global(writer, TUNED_GLOBAL, 's'), last=emit_global(writer, LAST_GLOBAL, 's'))
    for rec, refs, topics, own_quests in found:
        own, new = _claim_lines(writer, rec, topics, dials, shared)
        by_type['DIAL'].extend(new)
        for source in own_quests:
            _forget_station(quests.get(source, {}), rec['FormID'])
        radio_state['stations'] += _build_station(writer, rec, refs, own, started)
    _write_quest(writer, radio_state['quest'], radio_state['stations'])
    print(f"  Radio: {len(radio_state['stations'])} stations, {len(radio_state['links'])} lines in "
          f"{len(radio_state['topics'])} topics")
    return {**props, RADIO_QUEST: radio_state['quest']}


def stations() -> tuple:
    """(this run's stations, the globals naming the one heard and the one heard last)."""
    return radio_state['stations'], radio_state.get('tuned', 0), radio_state.get('last', 0)
