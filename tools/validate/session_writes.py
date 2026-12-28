"""Which `.py` files are a session's own: the names its tool calls mention, and the files it wrote this turn.

Sessions share the tree, so a file that changed while a command ran may be another session's.
See: docs/reference/script_convert_architecture.md#a-command-answers-only-for-its-own-files
"""
import os
import re
import tempfile

#: Holds each session's `<id>.txt` (files written this turn) and `<id>.names` (every name mentioned).
RECORDS = os.path.join(tempfile.gettempdir(), 'claude_doc_rules_gate')
#: A Python file, with the folders it is written with, inside a command, a path or a script's text.
NAME = re.compile(r'(?:[\w.:-]{0,80}[/\\]+)*[\w-]{1,80}\.py\b', re.IGNORECASE)
#: The repository's folder name: what comes before it in a path is spelled differently by each shell.
REPO = os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))).lower()


def record_path(session: str, suffix: str = '.txt') -> str:
    """The session's record file."""
    return os.path.join(RECORDS, os.path.basename(str(session or 'default')) + suffix)


def lines(path: str) -> set:
    """The distinct lines of a record; empty when there is none."""
    try:
        with open(path, encoding='utf-8') as fh:
            return {line.strip() for line in fh if line.strip()}
    except OSError:
        return set()


def append(path: str, items) -> None:
    """Adds the `items` the record lacks."""
    new = sorted(set(items) - lines(path))
    if new:
        os.makedirs(RECORDS, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.writelines(item + '\n' for item in new)


def remember(session: str, paths: list) -> None:
    """Records files the session wrote, for the turn-end gate."""
    append(record_path(session), [os.path.realpath(p) for p in paths])


def plain(name: str) -> str:
    """`name` in lower case, `/` between folders, from the repository's folder on, no leading dots."""
    name = re.sub(r'[/\\]+', '/', name.lower()).rpartition('/%s/' % REPO)[2]
    return re.sub(r'^(?:\.{0,2}/)+', '', name)


def note_names(session: str, text: str) -> None:
    """Records every Python file name in `text` as one the session works with."""
    append(record_path(session, '.names'), [plain(name) for name in NAME.findall(text)])


def split_own(session: str, paths: list) -> tuple:
    """(the session's own files, the others) of `paths`; without a session every file is its own."""
    if not session:
        return list(paths), []
    ends = tuple('/' + name for name in lines(record_path(session, '.names')))
    own = [p for p in paths if ('/' + plain(str(p))).endswith(ends)]
    return own, [p for p in paths if p not in own]
