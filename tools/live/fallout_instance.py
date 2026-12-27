"""Fallout 3 and New Vegas themselves, headless: the original game beside its Skyrim conversion.

    python -m tools.live.fallout_instance checkout --who "<task>"       # then -i N -t T on every command
    python -m tools.live.fallout_instance -i N -t T -g fnv build [--vanilla] [--plugin DeadMoney.esm ...]
    python -m tools.live.fallout_instance -i N -t T -g fnv launch [--cell Goodsprings]
    python -m tools.live.fallout_instance -i N -t T -g fnv console "player.additem 0000434f 1"
    python -m tools.live.fallout_instance -i N -t T -g fnv run "button 0 1" "@3 button 0 0" "@5 shot temp/x.png"
    python -m tools.live.fallout_instance -i N -t T -g fnv shot temp/x.png
    python -m tools.live.fallout_instance -i N -t T -g fnv status | stop
    python -m tools.live.fallout_instance -i N -t T checkin

Each instance holds hard links to the game's own files only, DXVK (Direct3D 9
does not start on a hidden desktop) and TESFalloutDriver, which keeps the game
to its sandbox profile, synthetic input and hidden window.

See: docs/commentary/headless_fallout.md
"""
import argparse
import ctypes
import dataclasses
import json
import os
import shutil
import struct
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image

from asset_convert.sources import source_registry
from tools.live import hidden_launch, instance_lock
from tools.live.test_instance import link, set_ini

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(r'C:\Other Games\Fallout Test')
SLOTS = (1, 2)
TOOL = 'python -m tools.live.fallout_instance'
DRIVER = REPO / 'game_bridge' / 'fallout_driver' / 'dinput8.dll'
#: DXVK's 32-bit Direct3D 9 (github.com/doitsujin/dxvk release, x32), copied into every instance.
DXVK = ROOT / '_dxvk' / 'd3d9.dll'
#: The Vortex mod whose plugins and archives count as New Vegas's own (the install is Tale of Two Wastelands).
TTW_SOURCE = 'ttw'
#: TTW's archive that overrides the base ones; it alone holds 26 character animations, the pistol's shot among them.
TTW_ARCHIVE = 'TaleOfTwoWastelands - Main.bsa'
#: An archive the exe opens by itself, so it is in no archive list.
UPDATE_ARCHIVE = 'Update.bsa'
#: Files of the game folder the shipped game uses; a game lists those it lacks nowhere else.
ROOT_FILES = ('Fallout_default.ini', 'VeryHigh.ini', 'High.ini', 'Medium.ini', 'Low.ini', 'binkw32.dll', 'libogg.dll',
              'libvorbis.dll', 'libvorbisfile.dll', 'steam_api.dll', 'atimgpud.dll', 'MainTitle.wav')
#: Subfolders of Data linked whole (shader packages, music); videos are left out, so none delays a start.
DATA_FOLDERS = ('Shaders', 'Music')
#: A monitor's frame rate: uncapped, a hidden desktop runs the game at over 100 frames/s.
DXVK_CONF = 'd3d9.maxFrameRate = 60\n'
WIDTH, HEIGHT = 1280, 720
#: Fallout.ini and FalloutPrefs.ini lines of every instance: a fixed window that runs unfocused, no films or autosaves.
INI = (('Display', 'bFull Screen', '0'), ('Display', 'iSize W', str(WIDTH)), ('Display', 'iSize H', str(HEIGHT)),
       ('Display', 'iLocation X', '0'), ('Display', 'iLocation Y', '0'), ('General', 'SIntroSequence', ''),
       ('General', 'sIntroMovie', ''), ('General', 'SMainMenuMovieIntro', ''), ('General', 'bAlwaysActive', '1'),
       ('GamePlay', 'bSaveOnRest', '0'), ('GamePlay', 'bSaveOnTravel', '0'), ('GamePlay', 'bSaveOnWait', '0'))
#: A request's reply that has not come in this long means a hung game.
REPLY_SECONDS = 90
#: Bytes from a reference's rotation (then position, then scale) to its parent cell; a form's id.
ROTATION_TO_CELL, FORM_ID = 0x1C, 0x0C
#: InterfaceManager's current mode: 1 in play, 2 or more in a menu.
INTERFACE_MODE = 0x0C
#: Clicks a one-button message box: the cursor starts just above its OK. Keys do not answer these boxes.
CLICK_OK = ('look 0 18', '@5 button 0 1', '@9 button 0 0', '@30')
#: How long a start must go without a menu before the game counts as in play.
CALM_SECONDS = 6
IMAGE_BASE = 0x400000


@dataclasses.dataclass(frozen=True)
class Game:
    """One of the two games: its files, profile folder and the addresses Python reads at image base 0x400000."""
    key: str
    plugin: str
    exe: str
    profile: str
    archives: tuple
    player: int
    interface: int
    rotation: int


GAMES = {g.key: g for g in (
    Game('fnv', 'FalloutNV.esm', 'FalloutNV.exe', 'FalloutNV',
         ('Fallout - Textures.bsa', 'Fallout - Textures2.bsa', 'Fallout - Meshes.bsa', 'Fallout - Voices1.bsa',
          'Fallout - Sound.bsa', 'Fallout - Misc.bsa', UPDATE_ARCHIVE), 0x11DEA3C, 0x11D8A80, 0x24),
    Game('fo3', 'Fallout3.esm', 'Fallout3.exe', 'Fallout3',
         ('Fallout - Textures.bsa', 'Fallout - Meshes.bsa', 'Fallout - Voices.bsa', 'Fallout - Sound.bsa',
          'Fallout - MenuVoices.bsa', 'Fallout - Misc.bsa'), 0x123C674, 0x1239CA4, 0x20))}


def deployed_files(folder: Path) -> dict:
    """Lower-case relative path -> the mod that deployed it, for every file Vortex put in `folder`."""
    found = {}
    for manifest in folder.glob('vortex.deployment*.json'):
        for entry in json.loads(manifest.read_text(encoding='utf-8'))['files']:
            found[entry['relPath'].replace('\\', '/').lower()] = entry['source']
    return found


def own_file(folder: Path, rel: str, deployed: dict, vanilla: bool):
    """The game's own file for `rel` in `folder`, or None when only a mod provides it.

    TTW's copy is the game's own unless `vanilla`, which takes the shipped file Vortex set aside.
    """
    source = deployed.get(rel.replace('\\', '/').lower())
    path, backup = folder / rel, folder / (rel + '.vortex_backup')
    if source is None or (source == TTW_SOURCE and not vanilla):
        return path if path.is_file() else None
    return backup if backup.is_file() else None


@dataclasses.dataclass
class Instance:
    """Test instance `slot` of `game`: its folder, profile, pipe and hidden desktop."""
    game: Game
    slot: int

    @property
    def root(self) -> Path:
        """The game folder."""
        return ROOT / str(self.slot) / self.game.profile

    @property
    def documents(self) -> Path:
        """The sandbox's Documents folder."""
        return self.root / '_profile' / 'Documents'

    @property
    def local_appdata(self) -> Path:
        """The sandbox's LocalAppData folder."""
        return self.root / '_profile' / 'LocalAppData'

    @property
    def my_games(self) -> Path:
        """Where the game keeps its INIs and saves."""
        return self.documents / 'My Games' / self.game.profile

    @property
    def desktop(self) -> str:
        """The hidden desktop's name."""
        return 'TESFallout%s%d' % (self.game.key, self.slot)

    @property
    def pipe(self) -> str:
        """The driver's pipe."""
        return r'\\.\pipe\tes_%s_%d' % (self.game.key, self.slot)

    def pid(self) -> int:
        """The running game's pid, or 0."""
        record = self.root / '_profile' / 'pid.txt'
        if not record.is_file():
            return 0
        pid = int(record.read_text())
        image = hidden_launch.process_image(pid)
        return pid if os.path.normcase(image).startswith(os.path.normcase(str(self.root))) else 0

    def request(self, lines, seconds: float = REPLY_SECONDS) -> str:
        """Run the driver script `lines` in the game; its output. Exits when the game does not answer."""
        result = []
        worker = threading.Thread(target=lambda: result.append(_exchange(self.pipe, '\n'.join(lines))), daemon=True)
        worker.start()
        worker.join(seconds)
        if not result:
            sys.exit('%s did not answer within %.0f s (running pid: %d)' % (self.game.exe, seconds, self.pid()))
        if isinstance(result[0], OSError):
            sys.exit('%s pipe: %s (running pid: %d)' % (self.game.exe, result[0], self.pid()))
        return result[0]

    def read(self, address: int, size: int) -> bytes:
        """`size` bytes of the game's memory, b'' when unreadable."""
        text = self.request(['read %x %d' % (address, size)]).strip()
        return b'' if text == '-' else bytes.fromhex(text)

    def pointer(self, address: int) -> int:
        """The 32-bit value at `address`, 0 when unreadable."""
        raw = self.read(address, 4)
        return struct.unpack('<I', raw)[0] if raw else 0

    def rebase(self, address: int) -> int:
        """`address` (at the preferred base) where the exe actually loaded; Fallout 3's base is randomized."""
        base = int(self.request(['status']).split()[-1], 16)
        return address - IMAGE_BASE + base

    def where(self) -> dict:
        """The player's cell form id, position, rotation (radians) and the menu mode, {} before a game runs."""
        player = self.pointer(self.rebase(self.game.player))
        raw = self.read(player + self.game.rotation, ROTATION_TO_CELL + 4) if player else b''
        if not raw:
            return {}
        values = struct.unpack('<6f', raw[:24])
        cell = struct.unpack_from('<I', raw, ROTATION_TO_CELL)[0]
        interface = self.pointer(self.rebase(self.game.interface))
        return {'rot': values[:3], 'pos': values[3:], 'cell': self.pointer(cell + FORM_ID) if cell else 0,
                'mode': self.pointer(interface + INTERFACE_MODE) if interface else 0}


def _exchange(pipe: str, text: str):
    """Send one request down `pipe` and return its reply (an OSError when it broke)."""
    payload = text.encode('cp1252')
    try:
        with open(pipe, 'r+b', buffering=0) as f:
            f.write(struct.pack('<I', len(payload)) + payload)
            size = struct.unpack('<I', _read_exact(f, 4))[0]
            return _read_exact(f, size).decode('cp1252', 'replace')
    except OSError as error:
        return error


def _read_exact(stream, size: int) -> bytes:
    """`size` bytes of `stream`; OSError when it ends first."""
    data = b''
    while len(data) < size:
        part = stream.read(size - len(data))
        if not part:
            raise OSError('the game closed the pipe')
        data += part
    return data


def game_data(game: Game) -> Path:
    """The Data folder the conversion reads `game`'s plugin from."""
    home = source_registry.home_directory(REPO / 'export', game.plugin)
    if not home:
        sys.exit('no Data folder is registered for %s' % game.plugin)
    return Path(home)


def _plugin_files(data: Path, plugin: str) -> list:
    """`plugin` and the archives of `data` named after it."""
    return [plugin] + sorted(p.name for p in data.glob(Path(plugin).stem + ' - *.bsa'))


def build(inst: Instance, plugins: list, vanilla: bool) -> None:
    """Create or refresh the instance: the game's own files as hard links, DXVK, the driver and the profile."""
    data, game = game_data(inst.game), inst.game
    for needed, where in ((DRIVER, 'game_bridge/fallout_driver/build.bat'), (DXVK, 'a DXVK release, x32/d3d9.dll')):
        if not needed.is_file():
            sys.exit('%s is missing (%s)' % (needed, where))
    names = list(game.archives) + ([] if vanilla or game.key != 'fnv' else [TTW_ARCHIVE])
    for plugin in [game.plugin] + plugins:
        names += _plugin_files(data, plugin)
    deployed = deployed_files(data)
    for folder in DATA_FOLDERS:
        names += [p.relative_to(data).as_posix() for p in (data / folder).rglob('*') if p.is_file()]
    wanted = {}
    for name in names:
        source = own_file(data, name, deployed, vanilla)
        if source and not name.endswith('.vortex_backup'):
            wanted[inst.root / 'Data' / name] = source
        elif name in game.archives or name in plugins or name == game.plugin:
            sys.exit("%s: only a mod's copy of it is installed" % name)
    root_deployed = deployed_files(data.parent)
    for name in (game.exe,) + ROOT_FILES:
        source = own_file(data.parent, name, root_deployed, vanilla)
        if source:
            wanted[inst.root / name] = source
    _sync(inst, wanted)
    write_profile(inst, [game.plugin] + plugins)
    print('%s: %d files linked, plugins %s' % (inst.root, len(wanted), ', '.join([game.plugin] + plugins)))


def _sync(inst: Instance, wanted: dict) -> None:
    """Make the instance hold exactly `wanted` (destination -> source), plus the driver and DXVK copies."""
    for path in (inst.root / 'Data').rglob('*'):
        if path.is_file() and path not in wanted:
            path.unlink()
    for dst, src in wanted.items():
        link(str(src), str(dst))
    shutil.copyfile(DRIVER, inst.root / 'dinput8.dll')
    shutil.copyfile(DXVK, inst.root / 'd3d9.dll')
    (inst.root / 'dxvk.conf').write_text(DXVK_CONF)


class _DisplayDevice(ctypes.Structure):
    """DISPLAY_DEVICEW."""
    _fields_ = (('cb', wintypes.DWORD), ('DeviceName', wintypes.WCHAR * 32), ('DeviceString', wintypes.WCHAR * 128),
                ('StateFlags', wintypes.DWORD), ('DeviceID', wintypes.WCHAR * 128),
                ('DeviceKey', wintypes.WCHAR * 128))


def adapter_name() -> str:
    """The primary display adapter's name, as Direct3D reports it."""
    device = _DisplayDevice(cb=ctypes.sizeof(_DisplayDevice))
    ctypes.WinDLL('user32').EnumDisplayDevicesW(None, 0, ctypes.byref(device), 0)
    return device.DeviceString


def write_profile(inst: Instance, plugins: list) -> None:
    """The sandbox's INIs (the game's defaults at its VeryHigh preset, the linked archives) and plugins.txt.

    Without the adapter's own name in sD3DDevice the game opens its launcher and quits.
    """
    inst.my_games.mkdir(parents=True, exist_ok=True)
    archives = [a for a in (TTW_ARCHIVE,) + inst.game.archives
                if a != UPDATE_ARCHIVE and (inst.root / 'Data' / a).is_file()]
    own = (('Display', 'sD3DDevice', '"%s"' % adapter_name()), ('Archive', 'SArchiveList', ', '.join(archives)))
    for name, base in (('Fallout.ini', 'Fallout_default.ini'), ('FalloutPrefs.ini', 'VeryHigh.ini')):
        text = (inst.root / base).read_text(encoding='cp1252')
        (inst.my_games / name).write_text(set_ini(text, INI + own), encoding='cp1252')
    folder = inst.local_appdata / inst.game.profile
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'plugins.txt').write_text(''.join(p + '\n' for p in plugins), encoding='cp1252')


def launch(inst: Instance, cell: str, seconds: float) -> None:
    """Start the game on its hidden desktop and wait for the driver; with `cell`, go there and wait to be in play.

    A lease is one game: the slot's other game is stopped first.
    See: docs/commentary/headless_testing.md#five-in-total
    """
    for game in GAMES.values():
        stop(Instance(game, inst.slot))
    write_profile(inst, (inst.local_appdata / inst.game.profile / 'plugins.txt').read_text().split('\n')[:-1])
    env = {'TES_FALLOUT_PIPE': inst.pipe, 'TES_SANDBOX_DOCUMENTS': str(inst.documents), 'TES_SANDBOX_MUTE': '1',
           'TES_SANDBOX_LOCALAPPDATA': str(inst.local_appdata), 'DXVK_STATE_CACHE_PATH': str(inst.root),
           'DXVK_LOG_PATH': str(inst.root)}
    pid = hidden_launch.launch(str(inst.root / inst.game.exe), str(inst.root), inst.desktop, [], env)
    (inst.root / '_profile' / 'pid.txt').write_text(str(pid))
    print('launched pid %d on %s' % (pid, inst.desktop))
    deadline = time.time() + seconds
    while isinstance(_exchange(inst.pipe, 'status'), OSError):
        if time.time() > deadline or not inst.pid():
            sys.exit('%s: no driver (see %s)' % (inst.game.exe, inst.documents / 'TESFalloutDriver.log'))
        time.sleep(0.5)
    print(inst.request(['status'], seconds).strip())
    if cell:
        print(inst.request(['console coc ' + cell], seconds).strip())
        wait_ready(inst, seconds)
    print(describe(inst.where()))


def wait_ready(inst: Instance, seconds: float) -> None:
    """Wait until the player is in a cell and no menu has been up for CALM_SECONDS; exits when that never comes.

    A start's message boxes open seconds after the load and stop the world; each is clicked away (CLICK_OK).
    """
    deadline = time.time() + seconds
    calm = None
    while time.time() < deadline:
        place = inst.where()
        if not place.get('cell') or place['mode'] != 1:
            calm = None
            if place.get('cell'):
                inst.request(CLICK_OK)
        elif calm is None:
            calm = time.time()
        elif time.time() - calm > CALM_SECONDS:
            return
        time.sleep(0.5)
    sys.exit('not in play after %.0f s: %s' % (seconds, describe(inst.where())))


def describe(place: dict) -> str:
    """One line for `where`'s answer."""
    if not place:
        return 'no player'
    return 'cell %08X pos %.1f %.1f %.1f rot %.3f %.3f %.3f mode %d' % (
        (place['cell'],) + place['pos'] + place['rot'] + (place['mode'],))


def run(inst: Instance, lines: list, seconds: float = REPLY_SECONDS) -> str:
    """Run driver script `lines`; a `shot` to a .png is saved as one. The reply."""
    sent, shots = [], []
    for line in lines:
        head, verb, path = line.rpartition('shot ')
        if verb and path.lower().endswith('.png'):
            target = Path(path).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            shots.append(target)
            line = head + verb + str(target.with_suffix('.bmp'))
        sent.append(line)
    reply = inst.request(sent, seconds)
    for target in shots:
        bmp = target.with_suffix('.bmp')
        if not bmp.is_file():
            sys.exit('%s was not captured (see %s)' % (target, inst.documents / 'TESFalloutDriver.log'))
        with Image.open(bmp) as image:
            image.convert('RGB').save(target)
        bmp.unlink()
    return reply


def stop(inst: Instance) -> None:
    """Kill the instance's game, if it runs."""
    pid = inst.pid()
    if pid:
        print('stopped pid %d' % pid if hidden_launch.terminate(pid, str(inst.root)) else 'kill refused')


def slot_running(slot: int) -> bool:
    """Whether either game of `slot` runs."""
    return any(Instance(game, slot).pid() for game in GAMES.values())


def parse_args():
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('-i', '--instance', type=int, default=1, choices=SLOTS)
    ap.add_argument('-t', '--token', help='the lease token `checkout` printed')
    ap.add_argument('-g', '--game', choices=sorted(GAMES), default='fnv')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('checkout').add_argument('--who', required=True)
    b = sub.add_parser('build')
    b.add_argument('--vanilla', action='store_true', help="New Vegas: the shipped files, not TTW's")
    b.add_argument('--plugin', action='append', default=[], help='a further plugin, with its archives')
    start = sub.add_parser('launch')
    start.add_argument('--cell', default='', help='interior EditorID to coc to; the main menu without it')
    start.add_argument('--seconds', type=float, default=110)
    sub.add_parser('console').add_argument('lines', nargs='+')
    sub.add_parser('run').add_argument('lines', nargs='+')
    sub.add_parser('shot').add_argument('path')
    for name in ('checkouts', 'checkin', 'status', 'stop'):
        sub.add_parser(name)
    return ap.parse_args()


def main() -> int:
    """Command-line entry point."""
    args = parse_args()
    lease = str(ROOT)
    if args.cmd == 'checkout':
        return instance_lock.checkout(lease, args.who, slot_running, SLOTS, TOOL)
    if args.cmd == 'checkouts':
        return instance_lock.print_leases(lease, SLOTS) or 0
    instance_lock.require(lease, args.instance, args.token, TOOL)
    if args.cmd == 'checkin':
        for game in GAMES.values():
            stop(Instance(game, args.instance))
        return instance_lock.checkin(lease, args.instance) or 0
    inst = Instance(GAMES[args.game], args.instance)
    actions = {'build': lambda: build(inst, args.plugin, args.vanilla),
               'launch': lambda: launch(inst, args.cell, args.seconds),
               'console': lambda: print(run(inst, ['console ' + line for line in args.lines]), end=''),
               'run': lambda: print(run(inst, args.lines), end=''),
               'shot': lambda: run(inst, ['shot ' + args.path]), 'stop': lambda: stop(inst),
               'status': lambda: print('running pid %d; %s' % (inst.pid(), describe(inst.where()))
                                       if inst.pid() else 'not running')}
    actions[args.cmd]()
    return 0


if __name__ == '__main__':
    sys.exit(main())
