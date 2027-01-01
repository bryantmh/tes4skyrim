"""The question whether to update TESRACT, and the patch notes it shows.

See: docs/commentary/core_gui.md#update-question
"""
from types import SimpleNamespace

import pytest

from core.gui import dependencies_view, patch_notes
from core.gui.session import UPDATE_CHECK_CONFIG_KEY, Session

#: What the check returns when a newer release exists.
NEWER = {"available": True, "latest": "0.999", "reachable": True, "notes": [{"kind": "version", "text": "0.999"}]}
#: A release's notes as they are written, down to the folded commit list.
CURATED = """Release 0.999

Lines added: 3. Lines removed: 1. Files changed: 2.

# A title

## Before you update
- **Back up your saves.**

## Redguard

**Voices and music**
- **GOG:** see [the guide](https://example.com) and `x.ini`.

Thanks to everyone.

<details>
<summary>Changes</summary>
- hidden
"""


@pytest.fixture
def view():
    """A Dependencies screen with nothing open or running."""
    run = SimpleNamespace(busy=lambda: False, tasks=SimpleNamespace(active=lambda: False))
    ctx = SimpleNamespace(ui=SimpleNamespace(dialog="", version="0.700", update_version=""), busy=0,
                          screens={"convert": run})
    return dependencies_view.DependenciesView(ctx)


def release(tag, body="", **more):
    """One release as GitHub returns it."""
    return {"tag_name": tag, "body": body, **more}


@pytest.mark.parametrize("compiled, button", [(True, "Update"), (False, "Open download page")])
def test_the_button_says_what_it_does(monkeypatch, view, compiled, button):
    """From source there is nothing to replace, so it leads to the download page."""
    monkeypatch.setattr(dependencies_view.exe_update, "can_update", lambda: compiled)
    assert dependencies_view.DependenciesView(view.ctx).ctx.ui.update_button == button


def test_a_newer_release_is_asked_about_once(view):
    """One question for each check that finds one, with its notes."""
    view.update_found(NEWER)
    view.ask_update()
    assert view.ctx.ui.dialog == "update" and view.ctx.ui.update_version == "0.999"
    assert [row["text"] for row in view.ctx.ui.update_notes] == ["0.999"]
    view.ctx.ui.dialog = ""
    view.ask_update()
    assert view.ctx.ui.dialog == ""


def test_the_question_waits_for_dialogs_and_work(view):
    """Another question, a job or a run holds it back; it comes once they end."""
    view.update_found(NEWER)
    run = view.ctx.screens["convert"]
    for owner, name, held, free in ((view.ctx.ui, "dialog", "pick", ""), (view.ctx, "busy", 1, 0),
                                    (run, "busy", lambda: True, lambda: False),
                                    (run.tasks, "active", lambda: True, lambda: False)):
        setattr(owner, name, held)
        view.ask_update()
        assert view.ctx.ui.dialog != "update"
        setattr(owner, name, free)
    view.ask_update()
    assert view.ctx.ui.dialog == "update"


def test_nothing_is_asked_without_a_newer_release(view):
    """The newest version, or GitHub out of reach, stays silent."""
    view.update_found({"available": False, "latest": None, "reachable": False, "notes": []})
    view.ask_update()
    assert view.ctx.ui.dialog == "" and view.ctx.ui.update_version == ""


def test_the_check_is_on_until_turned_off():
    """Settings saved before the switch existed keep the check."""
    assert Session({}).update_check and not Session({UPDATE_CHECK_CONFIG_KEY: False}).update_check


def test_notes_keep_headings_and_lines_without_markdown():
    """The title, the counts and the commit list are left out; bold, code and links become plain text."""
    rows = patch_notes.rows([release("0.999", CURATED)], "0.700")
    assert [(row["kind"], row["text"]) for row in rows] == [
        ("version", "0.999"), ("before", "Before you update"), ("item", "Back up your saves."), ("heading", "Redguard"),
        ("sub", "Voices and music"), ("item", "GOG: see the guide and x.ini."), ("text", "Thanks to everyone.")]


def test_every_release_since_the_installed_one_is_shown():
    """Newest first, whatever GitHub's order; drafts, pre-releases, asset packs and older ones are not."""
    found = [release("0.701"), release("0.703"), release("redguard-voices-1", prerelease=True), release("0.702"),
             release("0.704", draft=True), release("navmesh-cache-0.700+"), release("0.700"), release("0.699")]
    rows = patch_notes.rows(found, "0.700+gabcdef0")
    assert [row["text"] or row["kind"] for row in rows] == ["0.703", "divider", "0.702", "divider", "0.701"]


def test_a_release_of_commits_shows_its_features_and_fixes():
    """Notes nobody wrote: the checklist and other commits say nothing to a user."""
    body = ("Changes since 0.698 (3 commits):\n\n  6970fb9e  fix(redguard): key statics\n  0567b94d  feat: a button\n"
            "  0567b94e  chore: tidy\n\nSteps to re-run in the GUI:\n\n  [x] 1. Export\n")
    assert [row["text"] for row in patch_notes.rows([release("0.702", body)], "0.701")] == [
        "0.702", "New", "A button", "Fixed", "Key statics"]


def test_github_out_of_reach_leaves_the_question_without_notes(monkeypatch):
    """The update can still be installed."""
    def _fail(_url, _timeout):
        """No connection."""
        raise OSError("offline")

    monkeypatch.setattr(patch_notes.version_info, "get_json", _fail)
    assert patch_notes.fetch("0.700") == []
