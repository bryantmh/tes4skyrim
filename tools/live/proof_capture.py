"""What `proof` captures from a running test instance: frames, bursts, clips and game-data samples.

Every capture reads the game's own back buffer or console through the instance's bridge, so its source is the
game and nothing else. Clips are low-resolution animated GIFs at the instance's normal window size.

See: docs/plans/e2e_blast_radius_and_proof.md#4-proof-that-is-easy-to-take
"""
import math
import os
import re
import textwrap
import time

from matplotlib.figure import Figure
from PIL import Image

from tools.live import look, runtime_input, sound_level
from tools.live.game_bridge import Bridge, BridgeError
from tools.live.music_state import MusicReader

#: A number in a console answer (`GetPos: Z >> 6976.10`).
NUMBER = re.compile(r'(?:>>|state:)\s*(-?[\d.]+)')
#: The read that is no console line: `music <plugin>`, how many music types play a track of that plugin.
MUSIC = 'music '
#: The other read that is no console line: the loudest the game sounds for `SOUND_SECONDS`, in dB below full scale.
SOUND = 'sound level'
SOUND_SECONDS = 0.4
#: What counts as silence, in dB.
SILENCE = -80.0


def frame(bridge: Bridge, path: str) -> str:
    """Saves the game's next frame as PNG `path`; `path`."""
    bmp = os.path.abspath(path) + '.bmp'
    bridge.frame(bmp)
    with Image.open(bmp) as image:
        image.save(path)
    os.remove(bmp)
    return path


def framed(bridge: Bridge, path: str, subject: tuple) -> str:
    """Saves one frame of `subject` (ref, view, dist) with the world frozen while the camera is placed; `path`.

    The first frame asked for can be one drawn before the camera moved, so the second is kept."""
    look.show_body(bridge, subject[0], True)
    look.free_camera(bridge, freeze=True)
    try:
        look.aim(bridge, *subject)
        frame(bridge, path)
        return frame(bridge, path)
    finally:
        look.release(bridge)
        look.show_body(bridge, subject[0], False)


def burst(bridge: Bridge, stem: str, count: int, every: float, subject: tuple = None) -> list:
    """`count` frames `every` seconds apart as `<stem>_<i>.png`, the camera on `subject` (ref, view, dist) when
    given (the world runs); their paths."""
    paths = []
    if subject:
        look.show_body(bridge, subject[0], True)
        look.free_camera(bridge, freeze=False)
    try:
        if subject:
            look.aim(bridge, *subject)
            frame(bridge, stem + '_0.png')
        for i in range(count):
            started = time.time()
            if subject:
                look.aim(bridge, *subject)
            paths.append(frame(bridge, '%s_%d.png' % (stem, i)))
            time.sleep(max(0.0, every - (time.time() - started)))
    finally:
        if subject:
            look.release(bridge)
            look.show_body(bridge, subject[0], False)
    return paths


def in_view(bridge: Bridge, subject: tuple, may_leave: bool) -> bool:
    """Aims the camera at `subject`; False once it `may_leave` and is gone (a scene took the player elsewhere)."""
    try:
        look.aim(bridge, *subject)
    except look.NotInView:
        if not may_leave:
            raise
        return False
    return True


def clip(bridge: Bridge, path: str, seconds: float, fps: float, subject: tuple = None) -> dict:
    """Records about `seconds` of frames at up to `fps` into animated GIF `path`, the camera re-aimed at `subject`
    (ref, view, dist) before each frame when given (the world runs), over when it is gone; frame count and achieved fps."""
    folder = path + '.frames'
    os.makedirs(folder, exist_ok=True)
    started, stamps, frames = time.time(), [], []
    if subject:
        look.show_body(bridge, subject[0], True)
        look.free_camera(bridge, freeze=False)
    while time.time() - started < seconds:
        tick = time.time()
        if subject and not in_view(bridge, subject, bool(frames)):
            break
        frames.append(frame(bridge, os.path.join(folder, '%04d.png' % len(frames))))
        stamps.append(tick - started)
        time.sleep(max(0.0, 1.0 / fps - (time.time() - tick)))
    if subject:
        look.release(bridge)
        look.show_body(bridge, subject[0], False)
    write_gif(frames, stamps, path)
    for name in frames:
        os.remove(name)
    os.rmdir(folder)
    return {'frames': len(frames), 'fps': round(len(frames) / max(stamps[-1], 1e-3), 1) if stamps else 0.0}


def write_gif(frames: list, stamps: list, path: str) -> None:
    """Writes PNG `frames` taken at `stamps` seconds as an animated GIF that plays in real time."""
    durations = [int(1000 * (b - a)) for a, b in zip(stamps, stamps[1:])] or [100]
    durations.append(durations[-1])
    images = [Image.open(name).convert('RGB') for name in frames]
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0)
    for image in images:
        image.close()


def game_pid(bridge: Bridge) -> int:
    """The process id of the game behind `bridge`."""
    return runtime_input.in_game(bridge, 'kernel32', b'GetCurrentProcessId') & 0xffffffff


def decibels(peak: float) -> float:
    """A peak of 0 to 1 in dB below full scale, no lower than SILENCE."""
    return max(SILENCE, 20.0 * math.log10(peak)) if peak > 0 else SILENCE


def read_value(bridge: Bridge, ref: str, read: str):
    """The number console line `read` answers on `ref` (`player` or a FormID), or None; for MUSIC the types heard."""
    if read == SOUND:
        return decibels(sound_level.level(sound_level.meters(game_pid(bridge)), SOUND_SECONDS))
    if read.startswith(MUSIC):
        return MusicReader(bridge).heard(read[len(MUSIC):])
    target = None if ref.lower() == 'player' else int(ref, 16)
    text = bridge.console(('player.' + read) if target is None else read, ref=target)
    found = NUMBER.search(text)
    return float(found.group(1)) if found else None


def sample(bridge: Bridge, ref: str, reads: list, seconds: float, every: float, answer=None) -> list:
    """Each `read` on `ref` every `every` seconds for `seconds`: rows of {'t': s, <read>: value}.

    `answer(bridge, button)` clicks the first button of a message box open after a read, as the player would.
    A game that dies ends the rows early, once it has answered at all.
    """
    rows, started = [], time.time()
    while time.time() - started < seconds:
        tick = time.time()
        row = {'t': round(tick - started, 3)}
        try:
            row.update({read: read_value(bridge, ref, read) for read in reads})
            if answer:
                answer(bridge, 0)
        except (BridgeError, OSError):
            if not rows:
                raise
            break
        rows.append(row)
        time.sleep(max(0.0, every - (time.time() - tick)))
    return rows


def plot(rows: list, path: str, title: str, seconds: float) -> str:
    """Draws sampled `rows` (one line per read, x = the `seconds` asked for) as PNG `path`; `path`."""
    figure = Figure(figsize=(6.4, 3.6), dpi=100)
    axes = figure.subplots()
    for read in [key for key in rows[0] if key != 't'] if rows else []:
        axes.plot([row['t'] for row in rows], [row[read] for row in rows], marker='.', label=read)
    if rows and rows[-1]['t'] < 0.8 * seconds:
        axes.axvline(rows[-1]['t'], color='red', linestyle='--', label='the game died')
    axes.set_xlim(0, seconds)
    if rows and set(rows[0]) == {'t', SOUND}:
        axes.set_ylim(SILENCE - 5, 0)
        axes.set_ylabel('dB (%d = silent)' % SILENCE)
    axes.set_xlabel('real seconds')
    axes.set_title(textwrap.fill(title, 95), fontsize=9)
    axes.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(path)
    return path
