"""UserPromptSubmit: a request for status gets the session's digest since the user's previous message, and the rules.

The digest comes from the transcript (tools/live/status_digest.py), so work from before every compaction is in it.

See: docs/plans/e2e_blast_radius_and_proof.md#9-status-reports-cover-everything-since-the-users-last-message
"""
import json
import re
import sys

from tools.live import status_digest

#: A prompt asking what the session has done.
ASKS = re.compile(r'\bstatus\b|\bprogress\b|where are (?:we|you)\b|catch me up|what have you (?:done|been doing)|'
                  r'since my last message', re.IGNORECASE)
#: Longest prompt still read as a status request (a long prompt is a task that mentions status).
MAX_PROMPT = 400
#: What the report must be.
RULES = ('STATUS REPORT RULES: the user has NOT followed along -- this work is autonomous. Report EVERYTHING in the '
         'digest below since their previous message, every compaction included, as one list grouped by bug or '
         'change (never by compaction or by time). Lead with converter/runtime fixes: what was wrong, the fix, how '
         'it was verified (case pass counts, proof compare links). Then open problems and what runs now. Name '
         'cases, files and numbers; explain each item so it stands alone. Harness and case edits come last.')


def main() -> int:
    """Prints the rules and the digest for a status request; nothing for any other prompt."""
    event = json.load(sys.stdin)
    prompt = event.get('prompt', '')
    if len(prompt) > MAX_PROMPT or not ASKS.search(prompt) or not event.get('transcript_path'):
        return 0
    lines = [RULES] + status_digest.digest(event['transcript_path'], prompt)
    sys.stdout.buffer.write(('\n'.join(lines) + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
