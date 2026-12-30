"""Films a free-camera move in a test instance, frame by frame, into a video that plays at an even 60 fps.

The game runs as a player's does: on its ordinary clock, capped at 60 frames a second by SSE Display Tweaks, with the
picture settings of the user's own INI files. The bridge's `film` command sets the camera for each frame, so two runs
of one move match frame for frame. A take with a frame that came late is reported and must be filmed again.

Usage:
    python -m tools.live.film launch --instance N --token T [--size 3440x1440]
    python -m tools.live.film shot --instance N --token T --view VIEW.json --out still.png [--at 0.5]
    python -m tools.live.film take --instance N --token T --view VIEW.json --out clip.mp4

VIEW.json: {"world": "RGISLAND", "hour": 10, "weather": "0123ABCD" (optional), "seconds": 8, "fov": 75,
"stand": [x, y, z] (where the unseen player waits), "setup": [[console line, its reference], ...] (optional),
"keys": [[ex, ey, ez, tx, ty, tz], ...]}: the eye and what it looks at, in world units, at even times through the move.

See: docs/commentary/headless_testing.md#filming
"""
import argparse
import json
import os
import re
import shutil
import struct
import sys
import time

from tools.live import look, test_instance
from tools.live.game_bridge import Bridge
from tools.script.papyrus_tail import documents_dir

FPS = 60
#: Frames held on the first pose before filming: time-averaged shadows, ambient light and grass settle in them.
WARMUP = 180
CELL = 4096
#: A frame this long after the last was a visible stutter (one frame lasts 16.7 ms).
LATE_MS = 25.0
#: An encoder for the bridge's raw frames: nearly lossless, for editing.
ENCODER = ('ffmpeg -y -loglevel error -f rawvideo -pix_fmt %s -s %dx%d -r 60 -i - -an -c:v hevc_nvenc -preset p5 '
           '-rc constqp -qp 12 -vf scale=out_color_matrix=bt709 -pix_fmt yuv420p -color_primaries bt709 '
           '-color_trc bt709 -colorspace bt709 -tag:v hvc1 "%s"')
#: The INI sections that hold picture settings.
PICTURE = {'Display', 'Grass', 'LOD', 'TerrainManager', 'Water', 'Imagespace', 'Trees', 'Decals', 'LightingShader', 'Clouds'}
#: Settings of those sections the instance keeps its own values of.
OWN_KEYS = {'bfull screen', 'bborderless', 'isize w', 'isize h', 'ivsyncpresentinterval'}


def user_settings(name: str) -> tuple:
    """(section, key, value) of each picture setting in the user's INI file `name`."""
    path = os.path.join(str(documents_dir()), 'My Games', 'Skyrim Special Edition', name)
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = [line.strip() for line in f]
    section, found = '', []
    for line in lines:
        if line.startswith('['):
            section = line.strip('[]')
        key, equals, value = line.partition('=')
        if equals and section in PICTURE and key.strip().lower() not in OWN_KEYS:
            found.append((section, key.strip(), value.strip()))
    return tuple(found)


def cap_frames(plugins: str) -> None:
    """Copies SSE Display Tweaks from the user's game into the instance's `plugins`, with its cap at FPS."""
    theirs = os.path.join(test_instance.steam_dir(), 'Data', 'SKSE', 'Plugins')
    shutil.copyfile(os.path.join(theirs, 'SSEDisplayTweaks.dll'), os.path.join(plugins, 'SSEDisplayTweaks.dll'))
    with open(os.path.join(theirs, 'SSEDisplayTweaks.ini'), encoding='utf-8', errors='replace') as f:
        text = re.sub(r'(?m)^FramerateLimit=.*$', 'FramerateLimit=%d' % FPS, f.read())
    with open(os.path.join(plugins, 'SSEDisplayTweaks.ini'), 'w', encoding='utf-8') as f:
        f.write(text)


def launch(size: tuple) -> None:
    """Starts the instance at `size` with the user's picture settings, capped at 60 by the user's SSE Display Tweaks."""
    window = (('Display', 'iSize W', str(size[0])), ('Display', 'iSize H', str(size[1])))
    cap_frames(os.path.join(test_instance.INSTANCE, 'Data', 'SKSE', 'Plugins'))
    test_instance.write_prefs(test_instance.INSTANCE, 'Ultra.ini', window)
    test_instance.launch(prefs=user_settings('SkyrimPrefs.ini') + window, skyrim=user_settings('Skyrim.ini'))


def smooth(keys: list, at: float) -> list:
    """The point `at` (0 to 1) of the way along `keys`: a Catmull-Rom curve through them."""
    if len(keys) == 1:
        return keys[0]
    along = min(max(at, 0.0), 1.0) * (len(keys) - 1)
    i = min(int(along), len(keys) - 2)
    t = along - i
    before = keys[i - 1] if i else [2 * a - b for a, b in zip(keys[0], keys[1])]
    after = keys[i + 2] if i + 2 < len(keys) else [2 * a - b for a, b in zip(keys[-1], keys[-2])]
    return [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
            for a, b, c, d in zip(before, keys[i], keys[i + 1], after)]


def pose_at(view: dict, at: float) -> tuple:
    """The camera's (x, y, z, pitch, yaw) `at` (0 to 1) of the way through `view`."""
    point = smooth(view['keys'], at)
    return look.facing_point(tuple(point[:3]), tuple(point[3:]))


def answer_boxes(bridge: Bridge) -> None:
    """Answers message boxes until none has opened for two seconds: one holds the sky still and darkens the picture."""
    quiet = 0
    while quiet < 4:
        quiet = 0 if test_instance.dismiss_popups(bridge) else quiet + 1
        time.sleep(0.5)


def go(bridge: Bridge, view: dict) -> None:
    """Loads the view's place, sets its hour and weather, frees the camera from the player and keeps blood off it."""
    look.release(bridge)
    x, y, z = view['stand']
    bridge.console('cow %s %d %d' % (view['world'], x // CELL, y // CELL))
    bridge.wait_ready(60000)
    answer_boxes(bridge)
    test_instance.god_mode_on(bridge)
    lines = ['setini "bBloodSplatterEnabled:ScreenSplatter" 0', 'set timescale to 0', 'set gamehour to %s' % view['hour'],
             'player.setpos x %s' % x, 'player.setpos y %s' % y, 'player.setpos z %s' % z]
    if view.get('weather'):
        lines.append('fw %s' % view['weather'])
    for line in lines:
        bridge.console(line)
    look.free_camera(bridge, False)
    bridge.console('fov %s' % view.get('fov', 75))


def hide_hud(bridge: Bridge) -> None:
    """Turns the menus' drawing off (`tm`), whatever it was; the console's answer says which way it went."""
    if 'off' not in bridge.console('tm').lower():
        bridge.console('tm')


def wait_filmed(bridge: Bridge, count: int) -> float:
    """Waits for the last of `count` frames; the longest time between two, in ms. Exits when none comes for a minute."""
    last, moved = count, time.time()
    while last:
        time.sleep(1)
        left = int(bridge.request('film')['left'])
        if left != last:
            last, moved = left, time.time()
        elif time.time() - moved > 60:
            sys.exit('no frame filmed for a minute; %d left' % left)
    return bridge.request('film')['slowest_ms']


def take(bridge: Bridge, view: dict, out: str, size: tuple, pixels: str) -> None:
    """Films `view` into `out`."""
    count = round(view['seconds'] * FPS)
    out = os.path.abspath(out)
    poses = out + '.poses'
    with open(poses, 'wb') as f:
        for i in range(count):
            f.write(struct.pack('<5f', *pose_at(view, i / max(count - 1, 1))))
    camera = look.u64(bridge, look.u64(bridge, id=look.PLAYER_CAMERA) + look.OFF_STATE) + look.OFF_POSE
    started = time.time()
    bridge.request('film', encoder=ENCODER % (pixels, *size, out), poses=poses, camera='0x%X' % camera, warmup=WARMUP)
    slowest = wait_filmed(bridge, count)
    os.remove(poses)
    print('%s: %d frames in %.0f s, slowest %.1f ms%s' % (out, count, time.time() - started, slowest,
                                                         ' -- LATE, film it again' if slowest > LATE_MS else ''))


def parse_args():
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('cmd', choices=('launch', 'shot', 'take'))
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--token', required=True, help="the instance's lease token")
    parser.add_argument('--size', default='3440x1440')
    parser.add_argument('--view', help='the view file')
    parser.add_argument('--out', help='the picture or video to write')
    parser.add_argument('--at', type=float, action='append', help='shot: how far through the move, 0 to 1 (repeatable)')
    parser.add_argument('--stay', action='store_true', help='the place is already loaded: move the camera only')
    parser.add_argument('--pixels', default='rgb0', help="the back buffer's byte order for ffmpeg (rgb0 or bgr0)")
    return parser.parse_args()


def main() -> None:
    """Command-line entry point."""
    args = parse_args()
    test_instance.instance_lock.require(test_instance.FIRST_INSTANCE, args.instance, args.token)
    test_instance.use_instance(args.instance)
    size = tuple(int(v) for v in args.size.split('x'))
    if args.cmd == 'launch':
        launch(size)
        return
    with open(args.view, encoding='utf-8') as f:
        view = json.load(f)
    bridge = Bridge(pipe=test_instance.PIPE).connect(retries=60)
    if not args.stay:
        go(bridge, view)
        time.sleep(view.get('settle', 5))
    for line, ref in view.get('setup', []):
        bridge.console(line, ref=ref)
    hide_hud(bridge)
    if args.cmd == 'take':
        take(bridge, view, args.out, size, args.pixels)
        return
    stem, ext = os.path.splitext(args.out)
    for at in args.at or [0.0]:
        look.place(bridge, pose_at(view, at))
        time.sleep(1.5)
        frame = os.path.abspath('%s_%03d.bmp' % (stem, round(at * 100)))
        bridge.frame(frame)
        test_instance.Image.open(frame).save(frame[:-4] + ext)
        os.remove(frame)


if __name__ == '__main__':
    main()
