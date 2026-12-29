"""End every skippable movie of a test run at once.

Skyrim's `Game.PlayBink` freezes the main thread and with it the bridge, so the
flag the movie player looks at is written from outside, twice a second (a player
holds a key: LegacyRuntime's movie_skip.cpp). A movie played without
`abInterruptible` ignores it, as it ignores the
player. `questtest --movies` leaves the movies alone.
See: docs/commentary/headless_testing.md#movies-are-skipped
"""
import contextlib
import ctypes
import threading
from ctypes import wintypes

from tools.live.game_bridge import Bridge

#: The movie player's class name and, from its input sink, the byte its ProcessEvent sets on Activate (1.6.1170).
PLAYER_CLASS, SKIP_FLAG = '.?AVBGSMoviePlayer@@', 0x60
#: OpenProcess rights: PROCESS_VM_OPERATION | PROCESS_VM_WRITE.
WRITE_ACCESS = 0x28
#: Seconds between two writes.
EVERY = 0.5

_K32 = ctypes.WinDLL('kernel32', use_last_error=True)
_K32.OpenProcess.restype = wintypes.HANDLE
_K32.WriteProcessMemory.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p)
_K32.CloseHandle.argtypes = (wintypes.HANDLE,)


def movie_player(bridge: Bridge) -> int:
    """The movie player among the game's input sinks, 0 when it is not there.

    Imported here: attack_button imports test_instance, which imports this module.
    """
    from tools.live import attack_button as buttons
    base = bridge.resolve(id=buttons.PLAYER_CONTROLS_ID)['module_base']
    for _source, sink, _process in buttons.input_sinks(bridge):
        if buttons.rtti_name(bridge, base, buttons.read_u64(bridge, sink)) == PLAYER_CLASS:
            return sink
    return 0


def _press(pid: int, player: int, ended: threading.Event) -> None:
    """Set the skip flag of `player` in process `pid` until `ended`."""
    handle = _K32.OpenProcess(WRITE_ACCESS, False, pid)
    while handle and not ended.wait(EVERY):
        if not _K32.WriteProcessMemory(handle, player + SKIP_FLAG, b'\1', 1, None):
            break
    if handle:
        _K32.CloseHandle(handle)


@contextlib.contextmanager
def skipping(bridge: Bridge, pid: int, wanted: bool):
    """Skip the movies of the game `pid` inside the block, when `wanted`."""
    player = movie_player(bridge) if wanted else 0
    if wanted:
        print('movies: %s' % ('skipped as they start' if player else 'no movie player found, played whole'), flush=True)
    ended = threading.Event()
    presser = threading.Thread(target=_press, args=(pid, player, ended), daemon=True)
    if player:
        presser.start()
    try:
        yield
    finally:
        ended.set()
        if player:
            presser.join()
