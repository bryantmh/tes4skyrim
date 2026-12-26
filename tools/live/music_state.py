#!/usr/bin/env python3
"""Read which music a running game plays: every active music type, its current track, and whether that is a silence.

    python -m tools.live.music_state --instance N [--watch SECONDS --every S]

A BGSMusicType holds its engine side at +0x20: the current track's index at +0x34 of the form, the track list at +0x50
and a status at +0x68 (1 playing, 2 paused, 3 finishing, 4 finished). Read-only but for form lookups.
See: docs/commentary/asset_convert_audio.md#reading-the-playing-music
"""
import argparse
import time
from typing import NamedTuple

from tools.live import test_instance
from tools.live.game_bridge import Bridge

#: Address Library ids: the data handler's pointer and TESForm::LookupByID.
DATA_HANDLER, LOOKUP_BY_ID = 400269, 14617
#: The data handler's form arrays, one per form type, each this long.
FORM_ARRAYS, ARRAY_SIZE = 0x10, 0x18
#: Skyrim's MUSTownTest, whose form type byte is every music type's, and its 30 seconds of silence.
A_MUSIC_TYPE, A_SILENCE = 0x0002C3CA, 0x000137FA
#: Offsets in a form: FormID, form type; in a music type: track index, track list, status; in a track form: its track.
FORM_ID, FORM_TYPE, INDEX, TRACKS, STATUS, TRACK = 0x14, 0x1A, 0x34, 0x50, 0x68, 0x30
#: A track list points this far into each track form.
INNER = 0x20
PLAYING, PAUSED, FINISHING = 1, 2, 3
#: A form's list of plugins (the first made it), and a plugin's file name in its own record.
FILES, FILE_NAME = 0x08, 0x58


class Playing(NamedTuple):
    """One active music type: its FormID, status, current track's FormID and plugin, and whether it is a silence."""

    form_id: int
    status: int
    track: int
    plugin: str
    silent: bool


class MusicReader:
    """The music types of one running game, found once and read as often as asked."""

    def __init__(self, bridge: Bridge):
        """Find every loaded music type through `bridge`."""
        self.bridge = bridge
        kind = self._word(self._form(A_MUSIC_TYPE) + FORM_TYPE, 1)
        array = self._word(int(bridge.resolve(id=DATA_HANDLER)['address']), 8) + FORM_ARRAYS + kind * ARRAY_SIZE
        data, count = self._word(array, 8), self._word(array + 0x10, 4)
        self.types = [self._word(data + 8 * i, 8) for i in range(count)]
        self.silence = self._word(self._word(self._form(A_SILENCE) + TRACK, 8), 8)

    def _word(self, address: int, size: int) -> int:
        """A little-endian number of `size` bytes in the game."""
        return int.from_bytes(bytes.fromhex(self.bridge.readmem(address=address, length=size)['hex'].replace(' ', '')),
                              'little')

    def _form(self, form_id: int) -> int:
        """The address of the form `form_id`."""
        return int(self.bridge.call(id=LOOKUP_BY_ID, args_=[form_id])['result'])

    def _plugin(self, form: int) -> str:
        """The file name of the plugin that made `form`."""
        file = self._word(self._word(self._word(form + FILES, 8), 8), 8)
        return self.bridge.readmem(address=file + FILE_NAME, as_string=True)['string']

    def playing(self) -> list:
        """Every music type that is playing, paused or finishing now."""
        found = []
        for form in self.types:
            status = self._word(form + STATUS, 4)
            if status not in (PLAYING, PAUSED, FINISHING):
                continue
            track = self._word(self._word(form + TRACKS, 8) + 8 * self._word(form + INDEX, 4), 8) - INNER
            found.append(Playing(self._word(form + FORM_ID, 4), status, self._word(track + FORM_ID, 4), self._plugin(track),
                                 self._word(self._word(track + TRACK, 8), 8) == self.silence))
        return found

    def heard(self, plugin: str) -> int:
        """How many music types are playing a track of `plugin` that is not a silence."""
        return sum(p.status == PLAYING and not p.silent and p.plugin.lower() == plugin.lower() for p in self.playing())


def main() -> int:
    """Print the active music of an instance, once or every `--every` seconds for `--watch`."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--watch', type=float, default=0.0)
    parser.add_argument('--every', type=float, default=2.0)
    args = parser.parse_args()
    test_instance.use_instance(args.instance)
    started = time.time()
    with Bridge(pipe=test_instance.PIPE) as bridge:
        reader = MusicReader(bridge)
        print(f'{len(reader.types)} music types loaded')
        while True:
            rows = [f'{p.form_id:08X} status {p.status} track {p.track:08X} of {p.plugin}{" (silence)" if p.silent else ""}'
                    for p in reader.playing()]
            print(f'{time.time() - started:5.1f}s  ' + (' | '.join(rows) or 'no music'), flush=True)
            if time.time() - started >= args.watch:
                return 0
            time.sleep(args.every)


if __name__ == '__main__':
    raise SystemExit(main())
