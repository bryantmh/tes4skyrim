"""New Vegas's reputations: what each faction thinks of the player.

Skyrim has nothing like a REPU record. Each becomes a running quest, `TES4<EditorID>`,
whose script TES4_Reputation holds the rules, over five globals of its own: fame, infamy
and the answers to GetReputationThreshold's three questions, which conditions read.
Two Story Manager quests turn the player's killings and thefts into infamy.

See: docs/commentary/tes5_import_reputation_falloutnv.md
"""

import struct

from script_convert.pipeline import build_vmad_quest_script

from ..base.conditions import build_ctda
from ..base.conditions_falloutnv import set_reputation_globals
from ..base.owned_records import adopt_or_write, global_record, owner_row
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.writer import (pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord,
                           pack_uint32_subrecord)
from ..packages.aliases import master_records
from .combat_style import game_settings

#: The exe's numbers, which a plugin's GMST overrides. See: docs/commentary/tes5_import_reputation_falloutnv.md#rules
_THRESHOLDS = {'fReputationThresholdOne': 0.15, 'fReputationThresholdTwo': 0.5, 'fReputationThresholdThree': 1.0}
_BUMPS = {'fReputationBumpVeryMinor': 1.0, 'fReputationBumpMinor': 2.0, 'fReputationBumpAverage': 4.0,
          'fReputationBumpMajor': 7.0, 'fReputationBumpVeryMajor': 12.0}
_CRIMES = {'fReputationMinorCrimeNeg': 2.0, 'fReputationMajorCrimeNeg': 30.0}

#: The notices, in the order TES4_Reputation picks them.
_NOTICES = {'sRepPositiveGain': 'Reputation Gain', 'sRepPositiveLoss': 'Reputation Loss',
            'sRepNegativeGain': 'Reputation Loss', 'sRepNegativeLoss': 'Reputation Gain'}

#: The exe's title and description by infamy rank, then fame rank.
_TITLES = (
    ('Neutral', "People don't know enough about you to form an opinion."),
    ('Accepted', 'Folks have come to accept you for your helpful nature.'),
    ('Liked', 'Enough news of your good works has been passed around that people like you.'),
    ('Idolized', 'Renowned for your extensive support and goodwill, you are idolized by the community.'),
    ('Shunned', "You've left a poor impression on the community and may be shunned as a result."),
    ('Mixed', "A little bit good mixed with a little bit bad, people haven't figured you out yet."),
    ('Smiling Troublemaker', "People know you're good at heart even though you're occasionally a troublemaker."),
    ('Good Natured Rascal', 'Your reputation as a good-natured friend of the community manages to outshine your '
                            'dark side.'),
    ('Hated', "Now that folks know you're bad, most people outright hate you."),
    ('Sneering Punk', "Even though you've done some good for the community, people still think you're a punk."),
    ('Unpredictable', "No one's sure what to make of your unpredictable nature, but you've left a strong "
                      'impression.'),
    ('Dark Hero', "Folks still think you're some kind of hero, but you sure can be nasty sometimes."),
    ('Vilified', 'For your overwhelmingly monstrous behavior, you have become vilified by the community.'),
    ('Merciful Thug', 'Despite your reputation as a thug, you are known to occasionally show a charitable side.'),
    ('Soft-Hearted Devil', "Most people say you're the devil himself, but most admit you've also done a world of "
                           'good.'),
    ('Wild Child', 'Your wild, seemingly capricious behavior leaves people scratching their heads in confusion and '
                   'avoiding close contact.'),
)
_RANKS = ('None', 'One', 'Two', 'Three')

#: The five globals: script property and EditorID ending, GetReputation's types then GetReputationThreshold's modes.
_VALUES = ('Infamy', 'Fame', 'Mixed', 'Good', 'Bad')

#: GetReputationThreshold's answers before anyone has heard of the player.
_START = {'Mixed': 1.0, 'Good': 1.0, 'Bad': 1.0}

_SCRIPT, _KILL_QUEST, _THEFT_QUEST = 'TES4_Reputation', 'TES4ReputationKill', 'TES4ReputationTheft'

#: FACT DATA.Flags2 Track Crime: only such a faction's people report a crime.
_TRACK_CRIME = 0x01

#: Skyrim.esm's Story Manager nodes for its Kill Actor and Crime Gold events.
_KILL_NODE, _CRIME_GOLD_NODE = 0x00013010, 0x0005B5DA

#: SMQN flag Shares Event: the nodes after it still see the event.
_SHARES_EVENT = 0x00020000

#: Condition Run On Event Data, and the Kill Actor event's killer.
_RUN_ON_EVENT, _KILLER = 7, struct.unpack('<i', b'R2\0\0')[0]
_GET_DETECTED, _GET_DEAD, _GET_IS_ID, _GET_TEAMMATE, _IS_HOSTILE = 45, 46, 72, 453, 719
_PLAYER, _PLAYER_REF = 0x7, 0x14

#: Alias flags Optional and Matching Reference In Loaded Area.
_WITNESS_FLAGS = 0x02 | 0x20

#: This run's reputations ('rows': EditorID, name, max, {value: global}) and the texts in effect.
_state: dict = {}


def _quest(fid: int, edid: str, vmad: bytes, event: bytes = b'', aliases: bytes = b'') -> bytes:
    """A QUST with one script: started with the game, or by the Story Manager's `event`."""
    subs = pack_string_subrecord('EDID', edid) + pack_subrecord('VMAD', vmad)
    subs += pack_subrecord('DNAM', struct.pack('<HBBII', 0 if event else 0x0011, 0, 0, 0, 0))
    subs += pack_subrecord('ENAM', event) if event else b''
    subs += pack_subrecord('NEXT', b'') + pack_uint32_subrecord('ANAM', bool(aliases)) + aliases
    return pack_record('QUST', fid, 0, subs)


def _node(fid: int, edid: str, parent: int, quest: int, conditions: list) -> bytes:
    """The Story Manager node starting `quest` on `parent`'s event, first in line and sharing it."""
    subs = pack_string_subrecord('EDID', edid) + pack_formid_subrecord('PNAM', parent)
    subs += pack_formid_subrecord('SNAM', 0) + pack_uint32_subrecord('CITC', len(conditions))
    subs += b''.join(pack_subrecord('CTDA', ctda) for ctda in conditions)
    subs += pack_uint32_subrecord('DNAM', _SHARES_EVENT) + pack_uint32_subrecord('XNAM', 0)
    subs += pack_uint32_subrecord('QNAM', 1) + pack_formid_subrecord('NNAM', quest)
    return pack_record('SMQN', fid, 0, subs)


def _witness_alias() -> bytes:
    """Alias 0 of the kill quest: anyone near who is alive, the player's enemy and sees the player."""
    subs = pack_uint32_subrecord('ALST', 0) + pack_string_subrecord('ALID', 'Witness')
    subs += pack_uint32_subrecord('FNAM', _WITNESS_FLAGS)
    for ctda in (build_ctda(_GET_DEAD, comp_value=0.0), build_ctda(_IS_HOSTILE, _PLAYER_REF),
                 build_ctda(_GET_DETECTED, _PLAYER_REF)):
        subs += pack_subrecord('CTDA', ctda)
    return subs + pack_formid_subrecord('VTCK', 0) + pack_subrecord('ALED', b'')


def _crime_quest(writer, edid: str, event: bytes, parent: int, conditions: list, aliases: bytes, props: dict) -> None:
    """Write one crime quest with its script and Story Manager node."""
    quest = writer.derive_formid('QUST', edid)
    script = edid.replace('TES4', 'TES4_', 1)
    writer.add_record('QUST', _quest(quest, edid, build_vmad_quest_script(script, props), event, aliases))
    node = edid + 'Node'
    writer.add_record('SMQN', _node(writer.derive_formid('SMQN', node), node, parent, quest, conditions))


def _create_crimes(writer, by_type: dict, quests: dict) -> None:
    """The quests that turn a crime against this plugin's own factions into infamy."""
    pairs = [(get_formid(rec, 'FormID'), quests[rep]) for rec in by_type.get('FACT', ())
             if get_int(rec, 'DATA.Flags2') & _TRACK_CRIME and (rep := get_formid(rec, 'WMI1')) in quests]
    if not pairs:
        return
    props = {'Factions': ('objects', [faction for faction, _ in pairs]),
             'Reputations': ('objects', [quest for _, quest in pairs])}
    killer = [build_ctda(_GET_IS_ID, _PLAYER, is_or=True, run_on=_RUN_ON_EVENT, param3=_KILLER),
              build_ctda(_GET_TEAMMATE, run_on=_RUN_ON_EVENT, param3=_KILLER)]
    _crime_quest(writer, _KILL_QUEST, b'KILL', _KILL_NODE, killer, _witness_alias(), props)
    _crime_quest(writer, _THEFT_QUEST, b'ADCR', _CRIME_GOLD_NODE, [], b'', props)


def _texts(by_type: dict, master_export: dict) -> tuple:
    """(notices, titles, descriptions): the exe's own, under the masters' GMSTs and then this plugin's."""
    told = {get_str(rec, 'EditorID'): get_str(rec, 'DATA.Value')
            for rec in [r for _, r in master_records(master_export, 'GMST')] + list(by_type.get('GMST', ()))}
    names = [f'sRepTitlePos{good}Neg{bad}' for bad in _RANKS for good in _RANKS]
    return ([told.get(name, text) for name, text in _NOTICES.items()],
            [told.get(name, title) for name, (title, _) in zip(names, _TITLES)],
            [told.get(name + 'Desc', desc) for name, (_, desc) in zip(names, _TITLES)])


def _shared_properties(by_type: dict, master_export: dict) -> dict:
    """The script properties every reputation has alike: numbers, texts and sounds."""
    settings = game_settings(by_type, master_export, {**_THRESHOLDS, **_BUMPS, **_CRIMES})[0]
    notices, titles, descriptions = _texts(by_type, master_export)
    _state.update(titles=titles, descriptions=descriptions, thresholds=[settings[name] for name in _THRESHOLDS])
    props = {'Thresholds': ('floats', _state['thresholds']), 'Bumps': ('floats', [settings[name] for name in _BUMPS]),
             'Crimes': ('floats', [settings[name] for name in _CRIMES]), 'Notices': ('strings', notices),
             'Titles': ('strings', titles), 'Descriptions': ('strings', descriptions)}
    sounds = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('SOUN', ())}
    for prop, edid in (('Better', 'UIRepGood'), ('Worse', 'UIRepBad')):
        if edid in sounds:
            props[prop] = ('object', sounds[edid])
    return props


def _own_globals(writer, master_index, edid: str) -> dict:
    """{value: global} of reputation `edid`, a master's adopted."""
    out = {}
    for value in _VALUES:
        name = f'TES4{edid}{value}'
        out[value] = adopt_or_write(writer, master_index, 'GLOB', name,
                                    lambda fid, n=name, v=value: global_record(fid, n, 'f', _START.get(v, 0.0)))[0]
    return out


def create_reputation_records(writer, master_index, by_type: dict, master_export: dict) -> dict:
    """{TES4<EditorID>: FormID} of every reputation's quest, a master's adopted; {} without REPU records."""
    _state.clear()
    set_reputation_globals({})
    records = list(master_records(master_export, 'REPU'))
    records += [(get_formid(rec, 'FormID'), rec) for rec in by_type.get('REPU', ())]
    if not records:
        return {}
    shared = _shared_properties(by_type, master_export)
    rows, quests, answers = [], {}, {}
    for fid, rec in records:
        edid, name, most = get_str(rec, 'EditorID'), get_str(rec, 'FULL'), get_float(rec, 'DATA.Max')
        own = _own_globals(writer, master_index, edid)
        vmad = build_vmad_quest_script(_SCRIPT, {**{value: ('object', glob) for value, glob in own.items()},
                                                 'Called': ('string', name), 'Most': ('float', most), **shared})
        quests[fid] = adopt_or_write(writer, master_index, 'QUST', f'TES4{edid}',
                                     lambda f, e=edid, v=vmad: _quest(f, f'TES4{e}', v))[0]
        answers[fid] = tuple(own.values())
        rows.append((edid, name, most, own))
    set_reputation_globals(answers)
    _create_crimes(writer, by_type, quests)
    _state['rows'] = rows
    return {f'TES4{row[0]}': quest for row, quest in zip(rows, quests.values())}


def reputation_rows(plugin: str, masters: list, field) -> list:
    """LegacyRuntime's rows for its Factions page: each reputation's globals, name and maximum, then the
    thresholds, titles and descriptions; [] when this run made none."""
    out = []
    for edid, name, most, own in _state.get('rows', ()):
        out += [owner_row(f'reputation.fame.{edid}', own['Fame'], plugin, masters),
                owner_row(f'reputation.infamy.{edid}', own['Infamy'], plugin, masters),
                f'reputation.name.{edid}={field(name)}', f'reputation.max.{edid}={most:g}']
    if out:
        out += [f'reputation.threshold.{i}={value:g}' for i, value in enumerate(_state['thresholds'])]
        out += [f'reputation.title.{i}={field(text)}' for i, text in enumerate(_state['titles'])]
        out += [f'reputation.desc.{i}={field(text)}' for i, text in enumerate(_state['descriptions'])]
    return out
