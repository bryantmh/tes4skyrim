"""Redguard's sound effects (sound/MAIN.SFX) as the sounds its scripts play, and the tables TMRgState finds them by.

Ported from TamrielMerge's RgSfx (RgRtx.cs) and BuildSounds (RgScripts.cs), permission granted. MAIN.SFX is "FXHD"
(big-endian length) then "FXDT" holding effects one after another, each a 27-byte header and its PCM: type at 0 (0/1
mono 8/16-bit, 2/3 stereo), the 16-bit flag at 4, rate at 8, base volume at 0x0C, loop at 0x0D (0 once, 0xFF until
stopped, else a count), data length at 0x16. Every effect a script names gets a base entry (FlatSound(n, 0, 0): heard
centered at its own volume); each other way a script plays one (Sound and AmbientSound placed, with their volume offset
as distance attenuation; FlatSound at another volume or rate) its own sound, keyed as TMRgState.SoundKey makes it.
See: docs/commentary/tes4_export_redguard.md#sound-effects
"""

import math
import struct
from dataclasses import dataclass

import numpy as np

from .record_types.common import escape_value
from .redguard_ambience import mixed

#: Under `sound\`, where the effects' WAVs go.
SFX_FOLDER = 'fx\\rg\\sfx\\'
HEADER = 27
#: Redguard's sound radius (sound_distance x 36) and its attenuation divisor (engine/sound.html "Volume and pan").
RADIUS, DIVISOR = 2304.0, 3640.0
FLAT, PLACED = 1, 0
#: Papyrus arrays hold 128 entries.
ARRAY_MAX = 128
#: Redguard's loop byte for "until stopped".
LOOP_FOREVER = 0xFF
#: TES4 SNDX.Flags: loop, 2D.
LOOP_FLAG, FLAG_2D = 0x10, 0x40
MIN_RATE, MAX_RATE = 512, 44000


# ----------------------------------------------------------------------------
# MAIN.SFX
# ----------------------------------------------------------------------------

@dataclass
class Effect:
    """One MAIN.SFX effect: its PCM's place, format and Redguard's volume and loop bytes."""
    kind: int
    bits: int
    rate: int
    offset: int
    length: int
    volume: int
    loop: int

    def seconds(self, rate: int = 0) -> float:
        """One play's length at `rate` (its own when 0)."""
        channels = 2 if self.kind >= 2 else 1
        return self.length / (self.bits // 8 * channels) / (rate or max(1, self.rate))


def load_sfx(b: bytes) -> list:
    """MAIN.SFX's effects in index order ([] when the file is not a sound bank)."""
    if len(b) < 16 or b[:4] != b'FXHD':
        return []
    p = 8 + struct.unpack_from('>i', b, 4)[0]
    if p + 8 > len(b) or b[p:p + 4] != b'FXDT':
        return []
    end, p = min(len(b), p + 8 + struct.unpack_from('>i', b, p + 4)[0]), p + 8
    effects = []
    while p + HEADER <= end:
        length = struct.unpack_from('<i', b, p + 0x16)[0]
        if length < 0 or p + HEADER + length > end:
            break
        kind, wide, rate = struct.unpack_from('<iii', b, p)
        effects.append(Effect(kind, 16 if wide == 1 else 8, rate, p + HEADER, length, b[p + 0x0C], b[p + 0x0D]))
        p += HEADER + length
    return effects


def sfx_wav(b: bytes, e: Effect, rate: int = 0) -> bytes:
    """An effect as a mono WAV (a stereo one's channels averaged) played at `rate` (its own when 0); b'' if empty."""
    if e.length <= 0 or e.rate <= 0:
        return b''
    size = e.bits // 8
    pcm = b[e.offset:e.offset + e.length]
    if e.kind >= 2:
        fmt = '<h' if size == 2 else '<B'
        pcm = b''.join(struct.pack(fmt, (struct.unpack_from(fmt, pcm, i)[0] + struct.unpack_from(fmt, pcm, i + size)[0])
                                   // 2) for i in range(0, len(pcm) - 2 * size + 1, 2 * size))
    hz = rate or e.rate
    return _wav(pcm, hz, e.bits)


def _wav(pcm: bytes, hz: int, bits: int) -> bytes:
    """Mono PCM as a WAV."""
    size = bits // 8
    return (b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, hz, hz * size,
                                                                                    size, bits)
            + b'data' + struct.pack('<I', len(pcm)) + pcm)


def sound_key(kind: int, effect: int, off: int) -> int:
    """A variant's key as TMRgState.SoundKey makes it."""
    return (kind * 128 + effect) * 1024 + min(max(off, -512), 511) + 512


# ----------------------------------------------------------------------------
# The sounds the scripts play
# ----------------------------------------------------------------------------

def played(run) -> tuple:
    """({effects named}, {(kind, effect, offset, rate) variants}, any play by a variable)."""
    names = {run.library.function_id(n): n for n in ('Sound', 'FlatSound', 'AmbientSound')}
    used, variants, by_variable = set(), set(), False
    for scene in sorted({m.scene for m in run.library.world_ini.maps.values()}):
        for c in (c for c in run.library.calls(scene) if c.function in names):
            kind = FLAT if names[c.function] == 'FlatSound' else PLACED
            n = c.args[0] if c.args else None
            by_variable |= n is None or None in c.args[1:3]
            if n is None or n < 0:
                continue
            used.add(n)
            off, rate = (c.args[i] if len(c.args) > i and c.args[i] is not None else 0 for i in (1, 2))
            if kind == PLACED:
                variants.add((kind, n, 0, 0))
            if kind == PLACED or off or rate:
                variants.add((kind, n, off, rate))
    return used, variants, by_variable


class SoundWriter:
    """The SOUN records and WAVs of the effects, and the tables TMRgState reads."""

    def __init__(self, run, form_list):
        """`form_list(edid, members)` makes a FLST and returns its FormID."""
        self.run, self.form_list = run, form_list
        self.data = run.library.files.read('sound/main.sfx')
        self.effects = load_sfx(self.data)
        self.folder = run.meshes.parent.joinpath('sound', *SFX_FOLDER.split('\\')[:-1])
        self.made = {}

    def sound(self, index: int, kind: int, off: int, rate_off: int):
        """(SOUN FormID, seconds, reach, loops) of one way to play effect `index`; None when it is never heard."""
        key = (index, kind, off, rate_off)
        if key not in self.made:
            self.made[key] = self._sound(*key)
        return self.made[key]

    def placed(self, index: int, off: int, rate_off: int) -> str:
        """The SOUN of an effect played in the world."""
        return self.sound(index, PLACED, off, rate_off)[0]

    def recording(self, name: str, off: int, plays: list, seconds: float) -> str:
        """The SOUN of several effects as one looping recording: `plays` [(second, effect)] over `seconds`."""
        rate = self.effects[plays[0][1]].rate
        self._write(name.lower(), _wav(mixed(plays, seconds, rate, lambda i: self._samples(i, rate)), rate, 16))
        return self._record(f'RGAmbience{name}', name.lower(), PLACED, off, True)[0]

    def _samples(self, index: int, rate: int):
        """An effect's samples at `rate`, 16-bit."""
        e = self.effects[index]
        pcm = sfx_wav(self.data, e)[44:]
        wide = np.frombuffer(pcm, '<i2') if e.bits == 16 else (np.frombuffer(pcm, np.uint8).astype(np.int32) - 128) * 256
        return np.interp(np.arange(0, len(wide), e.rate / rate), np.arange(len(wide)), wide).astype(np.int32)

    def _write(self, name: str, wav: bytes) -> None:
        """A WAV of the effects' folder."""
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f'{name}.wav').write_bytes(wav)

    def _sound(self, index: int, kind: int, off: int, rate_off: int):
        """`sound`, made now."""
        e = self.effects[index]
        hz = e.rate if not rate_off else min(max(e.rate + rate_off, MIN_RATE), MAX_RATE)
        wav = sfx_wav(self.data, e, hz)
        if (e.volume if kind == FLAT else 127) + off <= 0 or not wav:
            return None
        name = f'sfx{index:03d}' + ('' if not rate_off else f'_{hz}hz')
        self._write(name, wav)
        edid = (f'RGSfx{index:03d}{"Flat" if kind == FLAT else ""}{"Minus" if off < 0 else "Plus" if off else ""}'
                f'{abs(off) or ""}{f"At{hz}" if rate_off else ""}')
        loops = 0.0 if e.loop == LOOP_FOREVER else e.seconds(hz) * max(1, e.loop)
        fid, reach = self._record(edid, name, kind, off, bool(e.loop), e.volume)
        return fid, loops, reach, 1 if e.loop else 0

    def _record(self, edid: str, name: str, kind: int, off: int, loop: bool, volume: int = 127) -> tuple:
        """(FormID, reach) of a new SOUN of the WAV `name`; a flat sound plays at its effect's `volume`."""
        top = min((volume if kind == FLAT else 127) + off, 127)
        reach = 0.0 if kind == FLAT else min(RADIUS, (127 + off) * 65536.0 / DIVISOR)
        lines = [f'EditorID={edid}', f'FNAM.Filename={escape_value(SFX_FOLDER + name)}.wav',
                 f'SNDX.Flags={(LOOP_FLAG if loop else 0) | (FLAG_2D if kind == FLAT else 0)}',
                 f'SNDX.StaticAttenuation={round(20 * math.log10(127 / top) * 100)}']
        if kind == PLACED:
            lines += [f'SNDX.MinAttDist={round(max(0, off) * 65536.0 / DIVISOR / 5)}',
                      f'SNDX.MaxAttDist={max(1, round(reach / 100))}']
        fid = self.run.form_id(f'soun:{edid}')
        self.run.out['SOUN'].append((fid, lines))
        return fid, reach

    def properties(self, xmarker: str) -> list:
        """TMRgState's sound properties: the Sounds list (base entries by index, then variants) and its tables."""
        used, variants, by_variable = played(self.run)
        members, base_seconds, base_loops = [], [], []
        for i, e in enumerate(self.effects):
            made = self.sound(i, FLAT, 0, 0) if i in used or (by_variable and e.length > 0) else None
            members.append(made[0] if made else xmarker)
            base_seconds.append(made[1] if made else 0.0)
            base_loops.append(made[3] if made else 0)
        table = [[], [], [], [], []]
        for kind, i, off, rate in sorted(variants):
            made = self.sound(i, kind, off, rate) if i < len(self.effects) else None
            if made:
                members.append(made[0])
                for column, value in zip(table, (sound_key(kind, i, off), rate, made[1], made[2], made[3])):
                    column.append(value)
        keys, rates, seconds, reach, loops = table
        return [('Sounds', 'object', self.form_list('RGSounds', members)),
                ('EffectSeconds', 'floats', _join(base_seconds)), ('EffectLoops', 'ints', _join(base_loops)),
                ('SoundKeys', 'ints', _join(keys)), ('SoundRates', 'ints', _join(rates)),
                ('SoundSeconds', 'floats', _join(seconds)), ('SoundReach', 'floats', _join(reach)),
                ('SoundLoops', 'ints', _join(loops))]


def _join(values: list) -> str:
    """A table as a property value, at most a Papyrus array's 128."""
    return ','.join(f'{v:.3f}' if isinstance(v, float) else str(v) for v in values[:ARRAY_MAX])
