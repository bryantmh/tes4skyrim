"""Write Bink 1 (`BIKi`) movies: the container around the packets of the native encoder (`native/src/bink/`).

See: docs/commentary/asset_convert_redguard_movies.md#bink-encoder
"""
import math
import struct
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import NamedTuple

#: A track's flags: 16-bit samples, coded with the DCT; and the bit a stereo track adds.
AUDIO_FLAGS, AUDIO_STEREO = 0x5000, 0x2000
#: Seconds of sound a player must hold ahead of the picture, as RAD's own encoder writes it.
AUDIO_LEAD = 0.75


class Sound(NamedTuple):
    """A movie's one audio track: a packet per audio block, each adding `block` samples per channel."""

    packets: list
    block: int
    rate: int
    channels: int

    @property
    def lead(self) -> int:
        """Audio blocks the first frame carries."""
        return math.ceil(AUDIO_LEAD * self.rate / self.block)

    def block_bytes(self) -> int:
        """The decoded size of one block."""
        return self.block * self.channels * 2

    def by_frame(self, frame_seconds: float) -> Iterator[bytes]:
        """Each frame's audio packet, always `lead` blocks ahead of the picture; empty once the track ends."""
        sent = frame = 0
        while True:
            due = self.lead + math.ceil(frame * frame_seconds * self.rate / self.block)
            blocks = self.packets[sent:due]
            sent, frame = sent + len(blocks), frame + 1
            body = b''.join(blocks)
            yield struct.pack('<I', len(blocks) * self.block_bytes()) + body if blocks else b''


def write_bink(path: Path, size: tuple, frames: int, rate: tuple, pictures: Iterable, sound: Sound | None) -> int:
    """Write `frames` video packets as a movie of `rate` (numerator, denominator) pictures a second; its bytes.

    `size` is (width, height). The frame table is filled in at the end, so packets are never held in memory.
    """
    tracks = 1 if sound else 0
    table_at = 44 + 12 * tracks
    offsets, largest = [table_at + 4 * (frames + 1)], 0
    audio = sound.by_frame(rate[1] / rate[0]) if sound else None
    with open(path, 'wb') as out:
        out.seek(offsets[0])
        for picture in pictures:
            sounds = next(audio) if audio else b''
            packet = (struct.pack('<I', len(sounds)) if sound else b'') + sounds + picture
            out.write(packet)
            largest = max(largest, len(packet))
            offsets.append(offsets[-1] + len(packet))
        if len(offsets) != frames + 1:
            raise ValueError(f'{path.name}: {len(offsets) - 1} pictures, not the {frames} its header states')
        out.seek(0)
        out.write(struct.pack('<4s10I', b'BIKi', offsets[-1] - 8, frames, largest, frames, *size, *rate, 0, tracks))
        if sound:
            flags = AUDIO_FLAGS | (AUDIO_STEREO if sound.channels == 2 else 0)
            out.write(struct.pack('<IHHI', sound.lead * sound.block_bytes(), sound.rate, flags, 0))
        out.write(struct.pack(f'<{frames + 1}I', offsets[0] | 1, *offsets[1:]))
    return offsets[-1]
