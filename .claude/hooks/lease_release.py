"""Stop / SessionEnd: checks in every test instance the session still holds, closing its game.

An instance is the session's for one turn: a lease left behind kept other sessions waiting for hours. The leases
come from session_state.py (it records each `checkout` and `checkin` and warns the agent at checkout); only a
lease whose token is still the session's is released, through `test_instance checkin` (stops the game).

See: docs/plans/e2e_blast_radius_and_proof.md#10-an-instance-is-held-for-one-turn
"""
import json
import subprocess
import sys

import session_state
from core.subprocess_flags import POPEN_FLAGS
from tools.live import instance_lock, test_instance

#: Seconds one checkin (stopping the game) may take.
CHECKIN_SECONDS = 60


def release(session: str) -> list:
    """Checks in each instance the session holds; a line per instance."""
    state = session_state.load(session)
    done = []
    for slot, token in sorted(state.get('leases', {}).items()):
        if instance_lock.read(test_instance.FIRST_INSTANCE, int(slot)).get('token') == token:
            subprocess.run([sys.executable, '-m', 'tools.live.test_instance', '--instance', slot, '--token', token,
                            'checkin'], cwd=session_state.ROOT, capture_output=True, timeout=CHECKIN_SECONDS,
                           check=False, **POPEN_FLAGS)
            done.append('instance %s checked in and its game closed (turn ended)' % slot)
    state['leases'] = {}
    session_state.save(session, state)
    return done


def main() -> int:
    """Releases the session's instances and says so."""
    event = json.load(sys.stdin)
    done = release(event.get('session_id', ''))
    if done:
        print(json.dumps({'systemMessage': '; '.join(done) + '. Check one out again to continue.'}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
