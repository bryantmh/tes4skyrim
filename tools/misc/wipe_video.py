"""Joins two films of one camera move into a before/after wipe with labels.

A thin line crosses from right to left, holding at the middle: the first film is on its left, the second on its
right. A label rides on each side of the line, and an optional place name stands at the lower left.

Usage:
    python tools/misc/wipe_video.py BEFORE.mp4 AFTER.mp4 OUT.mp4 --labels "1998 models" "Remastered" [--place "Harbor"]

See: docs/commentary/headless_testing.md#filming
"""
import argparse
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core.subprocess_flags import POPEN_FLAGS

FONT = 'C:/Windows/Fonts/georgia.ttf'
SAND = (246, 232, 204)
FPS = 60
#: The line's place across the picture (1 = right edge) at these shares of the film.
LINE = ((0.0, 1.0), (0.14, 1.0), (0.34, 0.5), (0.58, 0.5), (0.78, 0.0), (1.0, 0.0))
SHADOW = 14


def picture_size(path: str) -> tuple:
    """(width, height) of the video at `path`."""
    said = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                           '-of', 'csv=p=0', path], capture_output=True, text=True, check=True, **POPEN_FLAGS).stdout
    return tuple(int(v) for v in said.strip().split(',')[:2])


def text_image(text: str, size: int) -> tuple:
    """`text` in the sand-colored serif over its soft shadow, as (color, opacity) arrays."""
    text = text.replace("'", chr(0x2019))
    font = ImageFont.truetype(FONT, size)
    left, top, right, bottom = font.getbbox(text)
    pad = SHADOW * 3
    box = (right - left + 2 * pad, bottom - top + 2 * pad)
    letters = Image.new('L', box)
    ImageDraw.Draw(letters).text((pad - left, pad - top), text, 255, font)
    ink = np.asarray(letters, np.float32)[..., None] / 255
    dark = np.asarray(letters.filter(ImageFilter.GaussianBlur(SHADOW)), np.float32)[..., None] / 255
    dark = np.minimum(dark * 2.0, 0.85) * (1 - ink)
    opacity = ink + dark
    return np.float32(SAND) * ink / np.maximum(opacity, 1e-6), opacity


def lay(frame: np.ndarray, image: tuple, x: int, y: int, strength: float) -> None:
    """Lays `image` on `frame` with its corner at x, y, cut off at the frame's sides."""
    color, opacity = image
    x0, x1 = max(x, 0), min(x + color.shape[1], frame.shape[1])
    if strength <= 0 or x0 >= x1:
        return
    part = slice(x0 - x, x1 - x)
    under = frame[y:y + color.shape[0], x0:x1]
    a = opacity[:, part] * strength
    under[:] = under * (1 - a) + color[:, part] * a


def eased(points: tuple, at: float) -> float:
    """The value at `at` along (time, value) `points`, starting and stopping gently between them."""
    for (t0, a), (t1, b) in zip(points, points[1:]):
        if at <= t1:
            s = (at - t0) / (t1 - t0)
            return a + (b - a) * s * s * (3 - 2 * s)
    return points[-1][1]


def fade(value: float, start: float, length: float) -> float:
    """0 below `start`, 1 above `start + length`."""
    return min(max((value - start) / length, 0.0), 1.0)


def compose(before: np.ndarray, after: np.ndarray, at: float, labels: list, place: tuple) -> np.ndarray:
    """The wipe's frame `at` (0 to 1) of the way through."""
    height, width = before.shape[:2]
    line = eased(LINE, at)
    x = round(line * width)
    out = np.concatenate((before[:, :x], after[:, x:]), axis=1)
    if 0 < x < width:
        out[:, max(x - 2, 0):x + 2] = SAND
    shown = fade(line, 0.02, 0.12) * fade(1 - line, 0.02, 0.12)
    y = round(height * 0.80)
    gap = round(height * 0.005)
    lay(out, labels[0], x - gap - labels[0][0].shape[1], y, shown)
    lay(out, labels[1], x + gap, y, shown)
    if place:
        lay(out, place, round(width * 0.03), y, fade(at, 0.80, 0.05))
    return out


def frames(path: str, size: tuple):
    """Each frame of the video at `path`, as an RGB array."""
    decoder = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                               stdout=subprocess.PIPE, **POPEN_FLAGS)
    count = size[0] * size[1] * 3
    while len(data := decoder.stdout.read(count)) == count:
        yield np.frombuffer(data, np.uint8).reshape(size[1], size[0], 3)
    decoder.wait()


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('before')
    parser.add_argument('after')
    parser.add_argument('out')
    parser.add_argument('--labels', nargs=2, default=['Before', 'After'])
    parser.add_argument('--place', help='a place name shown at the lower left once the wipe is over')
    parser.add_argument('--seconds', type=float, default=8.0, help="the films' length")
    args = parser.parse_args()
    size = picture_size(args.before)
    text = round(size[1] * 0.06)
    labels = [text_image(label, text) for label in args.labels]
    place = text_image(args.place, text) if args.place else ()
    encoder = subprocess.Popen(
        ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % size, '-r', str(FPS),
         '-i', '-', '-vf', 'scale=out_color_matrix=bt709', '-c:v', 'h264_nvenc', '-preset', 'p6', '-rc', 'vbr', '-cq', '17',
         '-b:v', '0', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
         '-movflags', '+faststart', args.out], stdin=subprocess.PIPE, **POPEN_FLAGS)
    last = max(round(args.seconds * FPS) - 1, 1)
    for i, (before, after) in enumerate(zip(frames(args.before, size), frames(args.after, size))):
        encoder.stdin.write(compose(before, after, i / last, labels, place).astype(np.uint8).tobytes())
    encoder.stdin.close()
    encoder.wait()


if __name__ == '__main__':
    main()
