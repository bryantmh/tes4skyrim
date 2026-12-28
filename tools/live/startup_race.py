"""A launch lost to FaceGenFixes.dll, which patches the renderer's code while the renderer runs it, is started again.

See: docs/commentary/headless_testing.md#startup-race
"""
import re
import subprocess
import time

from core.subprocess_flags import POPEN_FLAGS
from tools.live.game_bridge import BridgeError

#: Where 1.6.1170 faults when the render thread runs the half-written hook, as the Windows event log names it.
FAULT_OFFSET = '0x00000000014ddb9d'
#: Prints the messages of the game's crashes since a number of seconds ago.
QUERY = ("Get-WinEvent -FilterHashtable @{LogName='Application'; ProviderName='Application Error'; "
         "StartTime=(Get-Date).AddSeconds(-%d)} -ErrorAction SilentlyContinue | ForEach-Object { $_.Message }")


def struck(since: float) -> bool:
    """Whether the event log holds the race's crash since time `since`; the log lags the exit by a moment."""
    for _ in range(5):
        out = subprocess.run(['powershell', '-NoProfile', '-Command', QUERY % (time.time() - since + 1)],
                             capture_output=True, text=True, errors='replace', **POPEN_FLAGS).stdout
        if 'SkyrimSE.exe' in out:
            return FAULT_OFFSET in out
        time.sleep(1)
    return False


def captured(log: str) -> bool:
    """Whether the fault in crash-capture log `log` is the race's, which the second launch made good."""
    with open(log, encoding='utf-8', errors='replace') as handle:
        return re.search(r'ExceptionAddress: .*\(SkyrimSE\+%s\)' % FAULT_OFFSET, handle.read()) is not None


def entered(start, connect):
    """The bridge `connect` opens once `start` has launched the game; launched a second time when the race took it."""
    began = time.time()
    start()
    try:
        return connect()
    except BridgeError as err:
        if err.code != 'E_EXITED' or not struck(began):
            raise
    print('launch lost to the FaceGenFixes startup race (SkyrimSE+%s): started again' % FAULT_OFFSET)
    start()
    return connect()
