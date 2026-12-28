"""What a test instance changes in its own copy of the runtime's settings."""

import os
import re

#: The setting of Cyrus's voice, with the value line it may have.
PLAYER_VOICE = re.compile(r'(?m)^(\[PlayerVoice\]\n)(?:Enabled=\d\n)?')


def silence_player(data: str) -> None:
    """Turn Cyrus's voice off below the instance's `data` folder: his lines last real seconds in a fast run.

    See: docs/commentary/headless_testing.md#cyrus-is-silent
    """
    path = os.path.join(data, 'SKSE', 'Plugins', 'LegacyRuntime', 'LegacyRuntime.ini')
    if not os.path.isfile(path):
        return
    with open(path, encoding='utf-8') as f:
        text = f.read()
    with open(path, 'w', encoding='utf-8') as f:
        f.write(PLAYER_VOICE.sub(r'\1Enabled=0\n', text))
