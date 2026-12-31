"""The question at startup whether to update TESRACT.

See: docs/commentary/core_gui.md#update-question
"""
from types import SimpleNamespace

import pytest

from core.gui import dependencies_view
from core.gui.session import UPDATE_CHECK_CONFIG_KEY, Session

#: What the check returns when a newer release exists.
NEWER = {"available": True, "latest": "0.999", "reachable": True}


@pytest.fixture
def view():
    """A Dependencies screen whose window records its questions, with nothing open or running."""
    asked = []
    run = SimpleNamespace(busy=lambda: False, tasks=SimpleNamespace(active=lambda: False))
    ctx = SimpleNamespace(ui=SimpleNamespace(dialog="", version="0.700", update_version=""), busy=0, asked=asked,
                          screens={"convert": run}, confirm=lambda *args: asked.append(args))
    return dependencies_view.DependenciesView(ctx)


@pytest.mark.parametrize("compiled, yes", [(True, "Update"), (False, "Open download page")])
def test_a_newer_release_is_asked_about_once(view, monkeypatch, compiled, yes):
    """One question a start; from source it leads to the download page."""
    monkeypatch.setattr(dependencies_view.exe_update, "can_update", lambda: compiled)
    view.update_found(NEWER)
    view.ask_update()
    view.ask_update()
    assert [a[:4] for a in view.ctx.asked] == [
        ("Update available", "TESRACT 0.999 is available. Would you like to update now?", yes, "Not now")]


def test_the_question_waits_for_dialogs_and_work(view):
    """Another question, a job or a run holds it back; it comes once they end."""
    view.update_found(NEWER)
    run = view.ctx.screens["convert"]
    for owner, name, held, free in ((view.ctx.ui, "dialog", "pick", ""), (view.ctx, "busy", 1, 0),
                                    (run, "busy", lambda: True, lambda: False),
                                    (run.tasks, "active", lambda: True, lambda: False)):
        setattr(owner, name, held)
        view.ask_update()
        assert not view.ctx.asked
        setattr(owner, name, free)
    view.ask_update()
    assert len(view.ctx.asked) == 1


def test_nothing_is_asked_without_a_newer_release(view):
    """The newest version, or GitHub out of reach, stays silent."""
    view.update_found({"available": False, "latest": None, "reachable": False})
    view.ask_update()
    assert not view.ctx.asked and view.ctx.ui.update_version == ""


def test_the_check_is_on_until_turned_off():
    """Settings saved before the switch existed keep the check."""
    assert Session({}).update_check and not Session({UPDATE_CHECK_CONFIG_KEY: False}).update_check
