"""Redguard's text: SOUP386.DEF's function and flag tables, ENGLISH.RTX's lines with their recordings, title case.

Ported from TamrielMerge's RgScript.cs (the tables) and RgRtx.cs (the RTX reader and WAV writer), permission granted.
ENGLISH.RTX ends in an RNAV index (index offset, count; 12-byte entries: tag, payload offset, size); a payload is
kind (u8), voiced (u8, 1 for a recorded line), text length (u16), u16, the text, then for a recorded line a 27-byte
audio header (the 16-bit flag at 4, sample rate at 8, data length at 0x16) and its mono PCM.
See: docs/commentary/tes4_export_redguard.md#scripts
"""

import re
import struct
from collections import defaultdict
from dataclasses import dataclass

#: Bytes of an RTX recording's header before its PCM.
AUDIO_HEADER = 27
#: Skyrim's ore vein DEST: nothing breaks by it, but Skyrim tells only such an object's script of blows.
TELLS_BLOWS = ('DEST.Health=100', 'DEST.Stage[0].Health=50', 'DEST.Stage[0].Flags=9')
#: Words TamrielMerge keeps capitalized in sentence case besides the people's names and those learned from the RTX.
FIXED_NOUNS = ('Cyrus', 'Stros', "M'Kai", 'Iszara', 'Hammerfell', 'Redguard', 'Redguards', 'Imperial', 'Imperials',
               'Empire', 'Tamriel', 'Richton', 'League', 'Tobias', 'Siona', 'Brennan', "N'Gasta", 'Draggin', 'Tale',
               'Hunding', 'Arkay', 'Dwemer', 'Akavir', 'Yokuda', 'Yokudan', 'Forebear', 'Forebears', 'Crown', 'Crowns',
               'Daggerfall', 'Sentinel', 'Clavicus', 'Vile', 'Cyrodiil', 'Tiber', 'Septim')
_WORD = re.compile(r"[A-Za-z][A-Za-z']*")
_TOKEN = re.compile(r"[A-Za-z][A-Za-z']*|[^A-Za-z]+")
_PRONOUNS = ("i", "i'm", "i'll", "i'd", "i've")


@dataclass(frozen=True)
class RtxEntry:
    """One RTX line: its text and, when recorded, its PCM's rate, bits, offset in the file and length."""
    text: str
    rate: int = 0
    bits: int = 0
    audio_at: int = 0
    audio_len: int = 0


def function_names(def_text: str) -> list:
    """SOUP function names by id (0 the null function), from SOUP386.DEF's [functions] section."""
    names, inside = ['NullFunction'], False
    for raw in def_text.splitlines():
        line = raw.strip()
        if line == '[functions]':
            inside = True
        elif line == '[refs]':
            break
        elif inside and line and not line.startswith(';') and len(line.split()) >= 2:
            names.append(line.split()[1])
    return names

def flag_table(def_text: str) -> list:
    """SOUP386.DEF's [flags] as [(name, starting value)] in index order (true is 1, a missing value 0)."""
    flags, inside = [], False
    for raw in def_text.splitlines():
        line = raw.strip()
        if line == '[flags]':
            inside = True
            continue
        parts = line.split(';')[0].split()
        if inside and len(parts) >= 2:
            value = parts[2] if len(parts) > 2 else '0'
            flags.append((parts[1], 1 if value.lower() == 'true' else int(value) if value.lstrip('-').isdigit() else 0))
    return flags


#: Two-word verbs a label can start with (LabelOf); otherwise its first word is the verb.
VERBS = ('Talk to', 'Look at', 'Pick up', 'Put in', 'Put on', 'Climb up', 'Climb down', 'Go to', 'Look in',
         'Look through', 'Knock on')
#: The label a script shows while the player holds a key.
KEY_LABEL = 'PUT KEY'
#: A Roman numeral of two letters or more, with a title's closing quote.
NUMERAL = re.compile("[ivx]{2,}'?")
#: Redguard's names with a capital after the apostrophe; the upper-case RTX text cannot tell them from J'ffer.
APOSTROPHE_CAPS = {"m'kai": "M'Kai", "n'gasta": "N'Gasta", "n'gasta's": "N'Gasta's"}


def tag_string(value: int) -> str:
    """A 4-character RTX tag from its little-endian number."""
    return struct.pack('<i', value).decode('latin1')


def load_rtx(b: bytes) -> dict:
    """{tag: RtxEntry} of ENGLISH.RTX."""
    if len(b) < 12 or b[-12:-8] != b'RNAV':
        return {}
    index, count = struct.unpack_from('<ii', b, len(b) - 8)
    out = {}
    for i in range(count):
        o = index + i * 12
        at, size = struct.unpack_from('<ii', b, o + 4)
        if 0 <= at and at + size <= len(b) and size >= 6:
            out[b[o:o + 4].decode('latin1')] = _rtx_entry(b, at, size)
    return out


def _rtx_entry(b: bytes, at: int, size: int) -> RtxEntry:
    """The entry whose payload is `size` bytes at `at`."""
    length = struct.unpack_from('<H', b, at + 2)[0]
    text = b[at + 6:at + 6 + min(length, size - 6)].decode('latin1').rstrip(chr(0))
    head = at + 6 + length
    if b[at + 1] != 1 or 6 + length + AUDIO_HEADER > size:
        return RtxEntry(text)
    bits = 16 if struct.unpack_from('<i', b, head + 4)[0] == 1 else 8
    rate, data = struct.unpack_from('<i', b, head + 8)[0], head + AUDIO_HEADER
    return RtxEntry(text, rate, bits, data, max(0, min(struct.unpack_from('<i', b, head + 0x16)[0], at + size - data)))


def wav_bytes(b: bytes, entry: RtxEntry) -> bytes:
    """A recorded entry's PCM (from the RTX bytes `b`) as a mono .wav; b'' when it has none."""
    if entry.audio_len <= 0 or entry.rate <= 0:
        return b''
    width = entry.bits // 8
    fmt = struct.pack('<HHIIHH', 1, 1, entry.rate, entry.rate * width, width, entry.bits)
    pcm = b[entry.audio_at:entry.audio_at + entry.audio_len]
    return b''.join((b'RIFF', struct.pack('<I', 36 + len(pcm)), b'WAVEfmt ', struct.pack('<I', 16), fmt,
                     b'data', struct.pack('<I', len(pcm)), pcm))


def title_case(text: str) -> str:
    """Redguard's upper-case labels in title case: small words lower, a letter after an apostrophe lower
    except in APOSTROPHE_CAPS (J'ffer's, M'Kai), a quoted word's first letter and a numeral upper ('Elven Artifacts VIII')."""
    small = {'of', 'the', 'a', 'an', 'and', 'to', 'in', 'with', 'from'}
    words = text.strip().lower().split()
    for i, word in enumerate(words):
        if i and word in small:
            continue
        at = 1 if word[0] == "'" else 0
        plain = word[:at] + word[at:at + 1].upper() + word[at + 1:]
        words[i] = word.upper() if NUMERAL.fullmatch(word) else APOSTROPHE_CAPS.get(word, plain)
    return ' '.join(words)


def activate_labels(library, scene: str, actor: str) -> list:
    """The ENGLISH.RTX text of every ACTIVATE("$xyz") in an actor's script, in script order."""
    activate, rtx = library.function_id('ACTIVATE'), library.rtx_entries()
    tags = (tag_string(c.args[0]) for c in library.calls(scene) if c.actor.upper() == actor.upper()
            and c.function == activate and c.args and c.args[0] is not None)
    return [rtx[tag].text for tag in tags if tag in rtx and rtx[tag].text]


def thing_named(labels: list):
    """What a script's ACTIVATE labels act on, without the verb: the first's, a lock's only where there is no other."""
    if not labels:
        return None
    label = title_case(next((text for text in labels if not text.upper().startswith(KEY_LABEL)), labels[0]))
    verb = next((v for v in VERBS if label.lower().startswith(v.lower() + ' ')), None)
    if verb:
        return label[len(verb) + 1:]
    return label.split(' ', 1)[1] if ' ' in label else label


def proper_nouns(texts, names) -> set:
    """Lower-case words more often capitalized than not mid-sentence in the mixed-case texts, the names' words and
    FIXED_NOUNS."""
    counts = defaultdict(lambda: [0, 0])
    for text in texts:
        if not any(c.islower() for c in text):
            continue
        for m in _WORD.finditer(text):
            before = text[:m.start()].rstrip()
            if before and before[-1] not in '.!?"':
                counts[m.group().lower()][0 if m.group()[0].isupper() else 1] += 1
    nouns = {w for w, (upper, lower) in counts.items() if upper > lower}
    return nouns | {w.lower() for n in names for w in n.split()} | {w.lower() for w in FIXED_NOUNS}


def sentence_case(text: str, nouns: set) -> str:
    """An all-capitals line in sentence case: sentences start capitalized, "I" and proper nouns stay; mixed-case
    text is kept."""
    if any(c.islower() for c in text):
        return text.strip()
    out, start = [], True
    for tok in _TOKEN.findall(text):
        if not tok[0].isalpha():
            out.append(tok)
            start = start or any(c in tok for c in '.!?')
            continue
        word = tok.lower()
        if word in nouns or word in _PRONOUNS or (word.endswith("'s") and word[:-2] in nouns):
            word = APOSTROPHE_CAPS.get(word, word[:1].upper() + word[1:])
        out.append(word[:1].upper() + word[1:] if start else word)
        start = False
    return ''.join(out).replace(' ,', ',').strip()


def papyrus_lines(script: str, props: list) -> list:
    """The export keys attaching `script` with `props` [(name, type, value)].

    See: docs/commentary/script_convert.md#export-papyrus
    """
    lines = [f'Papyrus.Script={script}']
    for i, (name, kind, value) in enumerate(props):
        lines += [f'Papyrus.Prop[{i}].Name={name}', f'Papyrus.Prop[{i}].Type={kind}', f'Papyrus.Prop[{i}].Value={value}']
    return lines
