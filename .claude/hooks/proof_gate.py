#!/usr/bin/env python3
"""Stop gate: a turn cannot end without showing the user the proof images it made or claims.

Blocks (exit 2, reason on stderr) when, in the current turn (everything since the user's last prompt):
- `tools.live.proof check` printed a `compare_*.png` link that no assistant text of the turn repeats, or
  whose file no longer exists;
- assistant text links an image file that does not exist.

See: .claude/skills/proof/SKILL.md
"""
import json
import os
import re
import sys

#: The repository root; image links in replies are workspace-relative to it.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: A markdown link to an image file: group 1 is the target path.
IMAGE_LINK = re.compile(r'\]\(([^)\s]+\.(?:png|jpe?g|gif|bmp|webp))(?:#[^)]*)?\)', re.IGNORECASE)
#: A comparison sheet link as `proof check` prints it.
COMPARE_LINK = re.compile(r'\]\((temp/[^)\s]+/proof/compare_[^)\s]+\.png)\)')


def entries(path: str) -> list:
    """The transcript's JSON lines, oldest first; [] when unreadable."""
    try:
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def is_prompt(entry: dict) -> bool:
    """Whether a transcript entry is a prompt the user typed (not a tool result or meta line)."""
    if entry.get('type') != 'user' or entry.get('isMeta'):
        return False
    content = entry.get('message', {}).get('content')
    return isinstance(content, str) or (isinstance(content, list)
                                        and not any(b.get('type') == 'tool_result' for b in content))


def result_text(block: dict) -> str:
    """The text of one tool_result block."""
    content = block.get('content')
    if isinstance(content, list):
        return '\n'.join(part.get('text', '') for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ''


def current_turn(transcript: list) -> tuple:
    """(assistant text, tool output text) of the entries after the last user prompt."""
    start = max([i for i, e in enumerate(transcript) if is_prompt(e)], default=-1) + 1
    said, output = [], []
    for entry in transcript[start:]:
        content = entry.get('message', {}).get('content')
        if not isinstance(content, list):
            continue
        for block in content:
            if entry.get('type') == 'assistant' and block.get('type') == 'text':
                said.append(block.get('text', ''))
            elif entry.get('type') == 'user' and block.get('type') == 'tool_result':
                output.append(result_text(block))
    return '\n'.join(said), '\n'.join(output)


def problems(said: str, output: str) -> list:
    """What the turn failed to show; [] when it may end."""
    found = []
    for link in sorted(set(COMPARE_LINK.findall(output))):
        if link not in said:
            found.append('`proof check` made %s but your reply never links it' % link)
    for link in sorted(set(IMAGE_LINK.findall(said)) | set(COMPARE_LINK.findall(output))):
        if not os.path.isfile(os.path.join(ROOT, link)):
            found.append('%s does not exist (deleted, or a wrong path)' % link)
    return found


def main() -> int:
    """Reads the Stop payload and blocks a turn that hides or breaks its proof images."""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    said, output = current_turn(entries(payload.get('transcript_path', '')))
    said += '\n' + (payload.get('last_assistant_message') or '')
    found = problems(said, output)
    if not found:
        return 0
    sys.stderr.write('Proof images are not shown to the user:\n  %s\nLink every image as a workspace-relative '
                     'markdown link in your reply (and send it with SendUserFile); regenerate any you deleted.\n'
                     % '\n  '.join(found))
    return 2


if __name__ == '__main__':
    sys.exit(main())
