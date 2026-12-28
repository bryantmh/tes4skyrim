"""Stop / SessionEnd: cleans up after test runs and sessions (tools/live/cleanup.py), at most once an hour.

See: docs/commentary/headless_testing.md#cleanup
"""
import json
import os
import time

import session_state
from tools.live import cleanup

#: Touched by each cleanup; every session shares it.
STAMP = os.path.join(session_state.STATE_DIR, 'cleanup.stamp')


def due() -> bool:
    """Whether no session cleaned in the last hour; claims this hour's cleanup."""
    if os.path.exists(STAMP) and time.time() - os.path.getmtime(STAMP) < cleanup.HOUR:
        return False
    os.makedirs(session_state.STATE_DIR, exist_ok=True)
    with open(STAMP, 'w', encoding='utf-8') as f:
        f.write(str(time.time()))
    return True


def main() -> int:
    """Cleans when due and says what went."""
    lines = cleanup.run() if due() else []
    if lines:
        print(json.dumps({'systemMessage': 'Cleaned up ' + '; '.join(lines)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
