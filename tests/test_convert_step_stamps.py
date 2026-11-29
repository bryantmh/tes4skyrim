"""A run records each finished step at once, and a step that raises fails alone.

Before this, a crash in Meshes (the book-art template lookup) killed convert.py
before any step was stamped, so Export and Extract read as owed again.
"""
from types import SimpleNamespace

import convert


def _run_with(monkeypatch, runners):
    """Run `runners` ({step: fn}) over one plugin; return (stamped keys, step_ok, success)."""
    stamped = []
    monkeypatch.setattr(convert, "hold_heavy_lock", lambda *a, **k: None)
    monkeypatch.setattr(convert, "_work", lambda *a, **k: {})
    monkeypatch.setattr(convert, "_forget_summaries", lambda *a, **k: None)
    monkeypatch.setattr(convert, "is_asset_only", lambda *a, **k: False)
    monkeypatch.setattr(convert, "_phase_runners", lambda run: runners)
    monkeypatch.setattr(convert._version, "record_step_run",
                        lambda key, fn, data_path=None: stamped.append(key))
    run = SimpleNamespace(args=SimpleNamespace(mesh_subdirs=None), tes4_data="", export_dir="", output_dir="")
    step_ok, success = convert._run_steps(list(runners), ["A.esp"], run)
    return stamped, step_ok, success


def test_a_raising_step_fails_alone_and_earlier_steps_stay_stamped(monkeypatch):
    """Export and Extract are stamped even though Meshes raises after them."""
    def boom(_fn):
        """Stand in for the book-art crash."""
        raise FileNotFoundError("book INAM template not found")
    runners = {"export": lambda fn: True, "extract": lambda fn: True, "meshes": boom, "speedtrees": lambda fn: True}
    stamped, step_ok, success = _run_with(monkeypatch, runners)
    assert stamped == ["export", "extract", "speedtrees"]
    assert step_ok["meshes"] == {"A.esp": False}
    assert success is False


def test_a_failed_step_is_not_stamped(monkeypatch):
    """A step returning False stays owed."""
    stamped, _ok, success = _run_with(monkeypatch, {"export": lambda fn: False})
    assert stamped == [] and success is False
