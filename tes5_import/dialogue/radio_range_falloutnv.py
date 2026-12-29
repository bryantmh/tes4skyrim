"""Each Fallout radio station for LegacyRuntime: who hears it, what it says, and the world's radios on it.

Fallout walks the doors between the player and the station whenever it asks. The doors never move, so
the walk is done here once: a station's rows name the worldspace and the interiors that hear it.

See: docs/commentary/tes5_import_radio_falloutnv.md#range
"""

import heapq
import math

from ..base.master_export import with_masters
from ..base.owned_records import owner_row
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..record_types.sound import get_sndr_for_soun, sound_output_model, sound_path
from ..record_types.sound_falloutnv import RADIO_CLICK_SOUND
from .radio_falloutnv import stations
from .radio_lines_falloutnv import radio_state, recording_name

#: XRDO's range types.
_RADIUS, _EVERYWHERE, _WORLDSPACE, _INTERIORS, _CELL = range(5)

#: The sounds of finding and losing a station (FalloutRadio::UpdateStations, PipboyUpdate) and of clicking one, by row.
_PLAYER_SOUNDS = {'found': 'UIRadioSignalFound', 'lost': 'UIRadioSignalLost', 'click': RADIO_CLICK_SOUND}

#: The loop heard over a weak signal.
_STATIC_SOUND = 'UIRadioStaticLP'

#: The outer percent of a radius where the signal is weak, unless XRDO says (fRadioStaticAtOuterRadiusPct).
_STATIC_PCT = 10.0

#: The sound a world radio's distances and loudness are, unless its station names one (FalloutRadio::Update).
_SPEAKER_SOUND = 'AMLRadio'

#: XACT action flag Open by Default: a world radio placed switched on.
_STARTS_ON = 0x08

#: CELL DATA flag Is Interior.
_INTERIOR = 0x01


def _spot(ref: dict) -> tuple:
    """A reference's position."""
    return tuple(get_float(ref, axis) for axis in ('PosX', 'PosY', 'PosZ'))


class Doors:
    """The teleport doors of one plugin, by the space each stands in: an interior cell or a worldspace."""

    def __init__(self, by_type: dict):
        """Index the cells and doors of `by_type`."""
        self.inside = {rec['FormID'] for rec in by_type.get('CELL', ()) if get_int(rec, 'DATA.Flags') & _INTERIOR}
        self.world = {rec['FormID']: rec.get('ParentWRLD', '') for rec in by_type.get('CELL', ())}
        self.doors = {ref['FormID']: ref for ref in by_type.get('REFR', ()) if 'XTEL.Door' in ref}
        self.of = {}
        for ref in self.doors.values():
            self.of.setdefault(self.space(ref), []).append(ref)

    def space(self, ref: dict) -> str:
        """The interior cell or the worldspace a reference stands in; a master's cell is no interior here."""
        cell = ref.get('ParentCELL', '')
        return cell if cell in self.inside else self.world.get(cell) or ref.get('ParentWRLD', '')

    def heard_in(self, start: dict, limit: float, worlds) -> dict:
        """The interiors whose way in from `start` is shorter than `limit` and enters no worldspace but `worlds`
        (None: any): {interior: {where a way comes in: its length}}, without the ways another makes needless."""
        heard, best = {}, {}
        todo = [(0.0, 0, self.space(start), _spot(start))]
        turn = 1
        while todo:
            walked, _turn, space, here = heapq.heappop(todo)
            if space in self.inside:
                ways = heard.setdefault(space, {})
                if all(walked < length + math.dist(here, spot) for spot, length in ways.items()):
                    ways[here] = walked
            for door in self.of.get(space, ()):
                far = self.doors.get(door['XTEL.Door'])
                length = walked + (math.dist(here, _spot(door)) if limit < math.inf else 0.0)
                if far is None or length >= min(limit, best.get(door['FormID'], math.inf)):
                    continue
                best[door['FormID']] = length
                beyond = self.space(far)
                if beyond in self.inside or worlds is None or beyond in worlds:
                    heapq.heappush(todo, (length, turn, beyond, _spot(far)))
                    turn += 1
        return heard


def _reach(ref: dict, doors: Doors, refs: dict) -> dict:
    """{'world', 'place', 'radius', 'cells'} hearing a station of any range but Everywhere; only with a radius does
    `cells` give the ways in."""
    kind, own = get_int(ref, 'XRDO.Range'), doors.space(ref)
    if kind == _CELL:
        return {'cells': {own} & doors.inside}
    if kind == _INTERIORS:
        return {'cells': doors.heard_in(ref, math.inf, ())}
    if kind == _WORLDSPACE:
        return {'world': own, 'cells': doors.heard_in(ref, math.inf, (own,))}
    place = refs.get(ref.get('XRDO.Position'), ref)
    radius = get_float(ref, 'XRDO.Radius')
    return {'world': doors.space(place), 'place': _spot(place), 'radius': radius,
            'cells': doors.heard_in(ref, radius, None)}


def _numbers(*values) -> str:
    """`values` as a row lists them."""
    return ','.join(f'{n:g}' for n in values)


def reach_rows(at: str, ref: dict, doors: Doors, refs: dict, own) -> list:
    """The rows of who hears the station at `ref`."""
    if get_int(ref, 'XRDO.Range') == _EVERYWHERE:
        return [f'{at}.everywhere=1']
    reach, rows = _reach(ref, doors, refs), []
    if reach.get('world') and reach['world'] not in doors.inside:
        rows.append(own(f'{at}.world', reach['world']))
    if 'place' in reach:
        rows += [f'{at}.place={_numbers(*reach['place'], reach['radius'])}',
                 f"{at}.static={get_float(ref, 'XRDO.Static') or _STATIC_PCT:g}"]
        rows += [f'{at}.way.{i}=' + ';'.join(_numbers(*spot, walked) for spot, walked in reach['cells'][cell].items())
                 for i, cell in enumerate(sorted(reach['cells']))]
    return rows + [own(f'{at}.cell.{i}', cell) for i, cell in enumerate(sorted(reach['cells']))]


def _volume(sound: dict, size: str) -> float:
    """A SOUN's loudness by its static attenuation, 1 at none."""
    return 10.0 ** (get_int(sound, f'{size}.StaticAttenuation') / -2000.0)


def _size(sound: dict) -> str:
    """Which of its data subrecords a SOUN has."""
    return 'SNDD' if 'SNDD.StaticAttenuation' in sound else 'SNDX'


def _static_row(sound: dict) -> str:
    """The static's file under Data and its loudness."""
    path = sound_path(get_str(sound, 'FNAM.Filename')).replace(chr(92), '/')
    return f'radio.static=sound/{path}|{_volume(sound, _size(sound)):.4f}'


def _speaker_sound_rows(at: str, sound: dict, writer, plugin: str) -> list:
    """How a world radio on the station sounds: its output model, how far it carries, its volume."""
    size = _size(sound)
    near, far = get_int(sound, f'{size}.MinAttDist') * 5.0, get_int(sound, f'{size}.MaxAttDist') * 100.0
    return [owner_row(f'{at}.model', sound_output_model(writer, False, near, far), plugin, writer.masters),
            f'{at}.sound={far:g},{_volume(sound, size):.4f}']


def _world_radios(by_type: dict, masters) -> dict:
    """{station TACT: [(the activator this plugin places on it, whether it starts switched on)]}."""
    bases = {fid: rec['RNAM.RadioStation'] for fid, rec in with_masters(by_type, masters, 'ACTI').items()
             if 'RNAM.RadioStation' in rec}
    out = {}
    for ref in by_type.get('REFR', ()):
        if ref.get('NAME') in bases:
            starts_on = bool(get_int(ref, 'XACT.ActionFlag') & _STARTS_ON)
            out.setdefault(bases[ref['NAME']], []).append((ref['FormID'], starts_on))
    return out


def _line_rows() -> list:
    """`radio.line.<INFO>=<its files>|<its response numbers, a song's marked s>|<the topics that may follow>`."""
    return [f"radio.line.{fid:06x}={recording_name(fid)}|{'+'.join(f'{n}s' if song else str(n) for n, song in said)}|"
            + ','.join(f'{int(link, 16) & 0xFFFFFF:06x}' for link in radio_state['links'][fid])
            for fid, said in sorted(radio_state['responses'].items())]


def _station_rows(number: int, station: dict, writer, plugin: str, field) -> list:
    """What a station is called, where it stands, what it says first and whether it broadcasts."""
    at = f'radio.{number}'
    forms = {'ref': get_formid(station['ref'], 'FormID'), 'on': station['on'], 'hello': station['hello']}
    return [f"{at}.name={field(get_str(station['rec'], 'FULL'))}",
            *(owner_row(f'{at}.{key}', form, plugin, writer.masters) for key, form in forms.items()),
            *(owner_row(f'{at}.start.{name}', form, plugin, writer.masters) for name, form in station['starts'].items()),
            f"{at}.endless={station['endless']}", f"{at}.hidden={int(station['hidden'])}"]


def radio_rows(by_type: dict, plugin: str, writer, field, masters=None) -> list:
    """`radio.<station number>.<key>=value` and `radio.line.<INFO>=...` for LegacyRuntime; [] with no station.

    `masters`: the masters' export records.
    See: docs/commentary/tes5_import_radio_falloutnv.md#playing
    """
    found, tuned, last = stations()
    if not found:
        return []

    def own(key: str, form: str) -> str:
        """The row of a source form."""
        return owner_row(key, get_formid({'FormID': form}, 'FormID'), plugin, writer.masters)

    doors = Doors(by_type)
    refs = {ref['FormID']: ref for sig in ('REFR', 'ACHR', 'ACRE') for ref in by_type.get(sig, ())}
    sounds = with_masters(by_type, masters, 'SOUN')
    named = {get_str(rec, 'EditorID'): rec for rec in by_type.get('SOUN', ())}
    speaker = next((rec for rec in sounds.values() if get_str(rec, 'EditorID') == _SPEAKER_SOUND), None)
    radios = _world_radios(by_type, masters)
    rows = [owner_row(f'radio.{key}', form, plugin, writer.masters) for key, form in (('tuned', tuned), ('last', last))]
    heard = {key: get_sndr_for_soun(get_formid(named[edid], 'FormID'))
             for key, edid in _PLAYER_SOUNDS.items() if edid in named}
    rows += [owner_row(f'radio.{key}', form, plugin, writer.masters) for key, form in heard.items() if form]
    if _STATIC_SOUND in named:
        rows.append(_static_row(named[_STATIC_SOUND]))
    for number, station in enumerate(found, 1):
        rec, at = station['rec'], f'radio.{number}'
        rows += _station_rows(number, station, writer, plugin, field)
        rows += reach_rows(at, station['ref'], doors, refs, own)
        sound = sounds.get(rec.get('INAM')) or speaker
        if rec['FormID'] in radios and sound:
            rows += _speaker_sound_rows(at, sound, writer, plugin)
            rows += [own(f"{at}.{'playing' if on else 'speaker'}.{i}", radio)
                     for i, (radio, on) in enumerate(radios[rec['FormID']])]
    return rows + _line_rows()
