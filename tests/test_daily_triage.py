"""What the daily triage counts as new on GitHub and Discord.

See: docs/reference/daily_triage.md
"""
from datetime import datetime, timezone

import pytest

from tools.misc import daily_triage as dt

SINCE = datetime(2026, 12, 27, 16, 0, tzinfo=timezone.utc)
OLD, NEW = "2026-12-27T15:59:59Z", "2026-12-28T10:00:00Z"
OTHER = {"login": "someone", "type": "User"}
OWN = {"login": dt.OWN_LOGIN, "type": "User"}
BOT = {"login": "ci[bot]", "type": "Bot"}


def _item(user, created, pull=None):
    """One entry of GitHub's issues endpoint."""
    return {"number": 1, "title": "t", "user": user, "created_at": created, "body": None, "html_url": "u",
            "pull_request": pull}


@pytest.mark.parametrize("item, kinds", [
    (_item(OTHER, NEW), ["new issue"]),
    (_item(OWN, NEW), ["new issue"]),
    (_item(OTHER, OLD), []),
    (_item(OTHER, NEW, {"merged_at": None}), ["new PR"]),
    (_item(OWN, NEW, {"merged_at": None}), []),
    (_item(OWN, OLD, {"merged_at": NEW}), ["PR merged"]),
    (_item(OWN, OLD, {"merged_at": OLD}), []),
])
def test_issues_prs_and_merges(item, kinds):
    """An own PR is news only once merged; an own issue always is."""
    assert [e["kind"] for e in dt.item_events([item], SINCE)] == kinds


def test_only_other_peoples_new_comments_count():
    """The job's own answers must never wake it again."""
    rows = [{"user": u, "created_at": at, "body": "b", "html_url": "u#1"}
            for u, at in ((OTHER, NEW), (OTHER, OLD), (OWN, NEW), (BOT, NEW))]
    assert [e["author"] for e in dt.comment_events(rows, SINCE)] == ["someone"]


def test_new_commits_on_a_known_pr():
    """A PR never seen before is announced as new, not as pushed to."""
    pulls = [{"number": n, "title": "t", "user": OTHER, "updated_at": NEW, "html_url": "u", "head": {"sha": "b"}}
             for n in (1, 2, 3)]
    assert [e["where"] for e in dt.push_events(pulls, {"1": "a", "2": "b"})] == ["PR #1: t"]


def _message(ident, name, at=NEW, bot=False):
    """One Discord message."""
    return {"id": ident, "author": {"username": name, "bot": bot}, "timestamp": at, "content": "c", "attachments": []}


def test_discord_messages():
    """The bot and the maintainer's replies are skipped; a post the maintainer opens is not."""
    rows = [_message("9", dt.OWN_LOGIN), _message("10", dt.OWN_LOGIN), _message("11", "tesract", bot=True),
            _message("12", "player"), _message("13", "player", OLD)]
    news = dt.message_events({"id": "9", "name": "n"}, rows, SINCE)
    assert [(e["kind"], e["author"]) for e in news] == [("new Discord post", dt.OWN_LOGIN), ("Discord reply", "player")]


@pytest.mark.parametrize("news, finished, saved, code", [
    ([], None, True, 0), (["x"], True, True, 0), (["x"], False, False, 1)])
def test_a_run_moves_on_only_when_its_news_is_handled(monkeypatch, tmp_path, news, finished, saved, code):
    """No news starts no session; a failed session leaves its news for the next run."""
    calls, states = [], []
    monkeypatch.setattr(dt, "WORK_DIR", tmp_path)
    monkeypatch.setattr(dt, "publish_mirror", lambda: None)
    monkeypatch.setattr(dt, "collect", lambda: (news, {"since": NEW}))
    monkeypatch.setattr(dt, "run_session", lambda *a: calls.append(a) or finished)
    monkeypatch.setattr(dt, "save_state", states.append)
    assert dt.cmd_run(None) == code
    assert bool(calls) == bool(news) and bool(states) == saved
