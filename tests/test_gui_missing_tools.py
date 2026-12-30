"""A missing tool: Convert names it, and xWMAEncode is offered once.

See: docs/commentary/core_gui.md#missing-tools
"""
from types import SimpleNamespace

import pytest

from core.gui import checks
from core.gui.dependencies_view import XWMA_ASKED_KEY, DependenciesView


@pytest.fixture
def view():
    """A Dependencies screen whose window records its questions and quiet jobs."""
    cfg, asked, ran = {}, [], []
    run = SimpleNamespace(start_task=lambda title, fn, done: ran.append(fn))
    ctx = SimpleNamespace(ui=SimpleNamespace(), screens={"convert": run}, asked=asked, ran=ran,
                          session=SimpleNamespace(cfg=cfg, save=cfg.__setitem__),
                          confirm=lambda *args: asked.append(args))
    screen = DependenciesView(ctx)
    screen.missing = {"xWMAEncode.exe": ("voices", "download it", ["Sounds"])}
    return screen


def test_convert_names_the_step_and_its_missing_tool(view):
    """Only a step that would run can stop Convert."""
    assert view.lacks(["import_", "sounds"]) == "Voices and sounds needs xWMAEncode.exe: see Dependencies"
    assert view.lacks(["import_", "meshes"]) == ""


def test_a_tool_import_needs_stops_the_import_step(view):
    """The step's key is `import_`, the phase's `import`."""
    view.missing = {"numpy": ("", "", ["Import"])}
    assert view.lacks(["import_"]) == "Build the Skyrim plugin needs numpy: see Dependencies"


def test_xwmaencode_is_offered_once_and_downloaded_only_on_yes(view):
    """The question comes once for good; nothing is downloaded before the answer."""
    view.offer_xwma()
    view.offer_xwma()
    assert len(view.ctx.asked) == 1 and view.ctx.session.cfg[XWMA_ASKED_KEY] and not view.ctx.ran
    view.ctx.asked[0][-1]()
    assert view.ctx.ran == [checks.fetch_xwma]


def test_nothing_is_asked_when_xwmaencode_is_there(view):
    """And the question stays open for a later loss of the tool."""
    view.missing = {}
    view.offer_xwma()
    assert not view.ctx.asked and XWMA_ASKED_KEY not in view.ctx.session.cfg
