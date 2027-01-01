"""What is new in every release after the installed one, as the update question shows it.

A release's notes are Markdown with `## ` headings and `- ` bullets; one without headings is a list of commits, of
which the features and fixes are shown.
See: docs/commentary/core_gui.md#update-question
"""

import re

import version as version_info

#: The heading whose lines the user must read before updating.
BEFORE = "Before you update"
#: Headings of a release that lists commits only, by the commits' type.
COMMIT_HEADINGS = (("feat", "New"), ("fix", "Fixed"))
#: A commit line of such a release: "  6970fb9e  fix(redguard): key script-moved statics".
_COMMIT = re.compile(r"\s*[0-9a-f]{7,40}\s+(\w+)(?:\([^)]*\))?!?: (.+)")
#: Markdown a line of text shows without: bold, code and links' addresses.
_BOLD, _CODE, _LINK = re.compile(r"\*\*(.+?)\*\*"), re.compile(r"`([^`]*)`"), re.compile(r"\[([^\]]+)\]\([^)]+\)")
#: How each kind of line is written, tried in order; bold text alone heads the bullets under it.
_LINES = (("heading", re.compile(r"## (.+)")), ("item", re.compile(r"[-*] (.+)")),
          ("sub", re.compile(r"\*\*([^*]+)\*\*")), ("text", re.compile(r"(.+)")))


def _row(kind: str, text: str) -> dict:
    """One line of the notes, its Markdown removed."""
    return {"kind": kind, "text": _LINK.sub(r"\1", _CODE.sub(r"\1", _BOLD.sub(r"\1", text))).strip()}


def _line(text: str) -> dict:
    """The row of one Markdown line."""
    kind, hit = next((kind, hit) for kind, rule in _LINES if (hit := rule.fullmatch(text)))
    return _row("before" if kind == "heading" and hit.group(1) == BEFORE else kind, hit.group(1))


def _curated(body: str) -> list:
    """The rows of notes written with `## ` headings, from the first to the folded commit list."""
    lines = [line.strip() for line in body.split("<details>", 1)[0].splitlines()]
    first = next((i for i, line in enumerate(lines) if line.startswith("## ")), len(lines))
    return [_line(line) for line in lines[first:] if line]


def _commits(body: str) -> list:
    """The rows of a release that only lists its commits: its features, then its fixes."""
    found = [hit.groups() for hit in map(_COMMIT.match, body.splitlines()) if hit]
    rows = []
    for kind, heading in COMMIT_HEADINGS:
        texts = [text[:1].upper() + text[1:] for name, text in found if name == kind]
        rows += [_row("heading", heading), *(_row("item", text) for text in texts)] if texts else []
    return rows


def _newer(release: dict, here) -> tuple | None:
    """The version key of a published release newer than the key `here`, else None."""
    key = version_info.version_key(str(release.get("tag_name", "")))
    if not key or release.get("draft") or release.get("prerelease"):
        return None
    return key if here is None or key > here else None


def rows(releases: list, installed: str) -> list:
    """{kind, text} lines for each release in `releases` (GitHub's answer) newer than `installed`, newest first."""
    here = version_info.version_key(installed)
    newer = [(key, release) for release in releases if (key := _newer(release, here))]
    out = []
    for _key, release in sorted(newer, key=lambda pair: pair[0], reverse=True):
        body = release.get("body") or ""
        out += [_row("divider", "")] if out else []
        out += [_row("version", release["tag_name"]), *(_curated(body) or _commits(body))]
    return out


def fetch(installed: str, timeout: int = 8) -> list:
    """`rows` of GitHub's releases, [] when it cannot be reached (NETWORK CALL)."""
    try:
        return rows(version_info.get_json(version_info.RELEASES_API, timeout), installed)
    except (OSError, ValueError):
        return []
