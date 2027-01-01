"""What users' PCs do to our files: damaged settings and records, other programs' encodings, huge and MO2 load orders.

See: docs/commentary/core_gui.md#odd-setups
"""

import http.server
import json
import os
import stat
import threading
import time
import zipfile
from pathlib import Path

import pytest

import convert_pipeline
import papyrus_compile
import version
from asset_convert.audio import audio_converter
from asset_convert.sources import source_registry
from asset_convert.sources.load_order_files import loaded_sources
from core import json_files, load_order, release_assets, settings_file
from core.gui import choose_view, config, disk, games, path_room
from core.mo2 import find_mo2
from core.python_cmd import names_args, read_names
from core.user_files import qt_value, read_ini
from tools.creature.patch_records import master_map

BACK = chr(92)

# ---------------------------------------------------------------------------
#  Settings and records
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("raw", [b"", b"\0" * 40, b'{"tes4DataPath": "C:/Ga', b"[1, 2]", b"\xff\xfe\x01"])
def test_a_damaged_file_reads_as_empty_and_is_kept(tmp_path, raw):
    """Reading never fails; the next write keeps the damaged copy beside the new file."""
    path = tmp_path / "s.json"
    path.write_bytes(raw)
    assert json_files.read_object(path) == {}
    json_files.write_object(path, {"a": 1})
    assert json_files.read_object(path) == {"a": 1}
    assert (tmp_path / "s.json.damaged").is_file() == bool(raw)


def test_a_settings_file_saved_by_notepad_or_read_only_still_works(tmp_path):
    """A byte order mark is read past, and a read-only mark is cleared by a write."""
    path = tmp_path / "s.json"
    path.write_bytes(b"\xef\xbb\xbf" + b'{"theme": "dark", "files": "Oblivion.esm"}')
    assert settings_file.load(path) == {"theme": "dark"}
    os.chmod(path, stat.S_IREAD)
    json_files.write_object(path, {"theme": "light"})
    assert settings_file.load(path) == {"theme": "light"}


def test_settings_damaged_while_the_window_is_open_are_written_back(tmp_path, monkeypatch):
    """The open window still knows every setting, so changing one restores them all."""
    path = tmp_path / "c.json"
    path.write_text('{"tes4DataPath": "C:/Ga', encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", path)
    config.save_setting("theme", "dark", {"tes4DataPath": "D:/Oblivion", "theme": "dark"})
    assert json_files.read_object(path) == {"tes4DataPath": "D:/Oblivion", "theme": "dark"}
    config.save_setting("workers", 2, {"tes4DataPath": "stale"})
    assert json_files.read_object(path)["tes4DataPath"] == "D:/Oblivion"


def test_two_writers_never_lose_each_others_changes(tmp_path):
    """Threads adding their own keys to one file at once all keep them."""
    path = tmp_path / "s.json"

    def add(name):
        """Add ten keys, one write each."""
        for i in range(10):
            with json_files.changing(path) as data:
                data[f"{name}{i}"] = i

    threads = [threading.Thread(target=add, args=(name,)) for name in "abcd"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(json_files.read_object(path)) == 40


def test_records_of_the_wrong_shape_are_dropped_not_fatal(tmp_path, monkeypatch):
    """A record of another type is ignored, its healthy neighbors kept."""
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"steps": {"a.esp": 4, "b.esp": {"export": "0.5"}}, "sources": []}), encoding="utf-8")
    monkeypatch.setattr(version, "STATE_FILE", path)
    version.record_step_run("meshes", "B.esp", "0.6", "D:/Data")
    saved = json_files.read_object(path)
    assert saved["steps"]["b.esp"] == {"export": "0.5", "meshes": "0.6"} and saved["sources"] == {"b.esp": "D:/Data"}


def test_a_damaged_mod_list_still_takes_a_new_folder(tmp_path):
    """Parts of the added-mods list with another type are dropped, and the rest stays usable."""
    (tmp_path / "sources.json").write_text('{"sources": {"A.esp": 4}, "directories": {"x": 1}, "homes": []}',
                                           encoding="utf-8")
    game = tmp_path / "Data"
    game.mkdir()
    assert source_registry.add_directory(tmp_path, str(game))
    assert source_registry.load(tmp_path)["sources"] == {}

# ---------------------------------------------------------------------------
#  Mod Organizer 2 and load orders
# ---------------------------------------------------------------------------


def _mo2(root, extra=""):
    """A portable MO2 whose profile switches on two mods over the game in `root`/Skyrim."""
    data = root / "Skyrim" / "Data"
    data.mkdir(parents=True)
    (data / "Skyrim.esm").write_bytes(b"")
    mo2 = root / "MO2"
    for mod, name in (("High", "A.esp"), ("Low", "a.esp"), ("Off", "Off.esp")):
        (mo2 / "mods" / mod / "Interface").mkdir(parents=True)
        (mo2 / "mods" / mod / name).write_bytes(mod.encode())
        (mo2 / "mods" / mod / "Interface" / "menu.swf").write_bytes(mod.encode())
    profile = mo2 / "profiles" / "Default"
    profile.mkdir(parents=True)
    (profile / "modlist.txt").write_text("+High\n+Low\n-Off\n", encoding="utf-8")
    (profile / "plugins.txt").write_bytes("*A.esp\nCaf\xe9.esp\n".encode("cp1252"))
    (mo2 / "ModOrganizer.exe").write_bytes(b"")
    game = str(data.parent).replace(BACK, BACK * 2)
    (mo2 / "ModOrganizer.ini").write_text(f"[General]\ngameName=Skyrim Special Edition\ngamePath=@ByteArray({game})\n"
                                          + extra, encoding="utf-8")
    return mo2, data


def test_mo2_values_lose_their_qt_escapes():
    """Accents, doubled backslashes and quotes read as the text they stand for; a single backslash survives."""
    assert qt_value("@ByteArray(Zo" + BACK + "xc3" + BACK + "xab)") == "Zo\xeb"
    assert qt_value("@ByteArray(C:" + BACK * 2 + "Mods)") == "C:" + BACK + "Mods" == qt_value("C:" + BACK + "Mods")
    assert qt_value('"a, b"') == "a, b" and qt_value(None) == ""


def test_an_ini_of_garbage_reads_as_what_is_left_of_it(tmp_path):
    """Lines that are neither a section nor a value are skipped, whatever the encoding."""
    path = tmp_path / "x.ini"
    path.write_bytes(b"\x81\x00junk\n===\n[General]\nsLanguage=GERMAN\nname=caf\xe9\n")
    assert read_ini(path)["general"] == {"slanguage": "GERMAN", "name": "caf\xe9"}


def test_the_load_order_comes_from_the_mo2_profile(tmp_path, monkeypatch):
    """Plugins, their files and loose files come from the switched-on mods, the higher one winning."""
    mo2, data = _mo2(tmp_path)
    monkeypatch.setattr(settings_file, "load", lambda path=None: {"mo2Path": str(mo2)})
    assert load_order.plugins_txt() == [("A.esp", True), ("Caf\xe9.esp", False)]
    folders = load_order.data_folders(data)
    files = load_order.plugin_files(folders)
    assert sorted(files) == ["a.esp", "skyrim.esm"] and open(files["a.esp"], "rb").read() == b"High"
    rel = "Interface/menu.swf"
    assert open(loaded_sources(folders, ["Skyrim.esm"], [rel])[rel], "rb").read() == b"High"
    assert load_order.data_folders(tmp_path) == [tmp_path]


def test_vortex_users_keep_the_games_own_load_order(tmp_path, monkeypatch):
    """An MO2 left on the PC of someone installing with Vortex is not asked."""
    mo2, data = _mo2(tmp_path)
    monkeypatch.setattr(settings_file, "load", lambda path=None: {"mo2Path": str(mo2), "modManager": "vortex"})
    assert load_order.managing_mo2() is None and load_order.data_folders(data) == [data]


def test_the_picked_mo2_instance_is_the_one_used(tmp_path):
    """An instance folder without ModOrganizer.exe in it (a global instance) is used when the user picks it."""
    mo2, _data = _mo2(tmp_path)
    (mo2 / "ModOrganizer.exe").unlink()
    assert find_mo2(str(mo2)).dir == mo2


def _sources(folder, names):
    """Empty script sources `names` in `folder`, whose path is returned as text."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / f"{name}.psc").write_bytes(b"")
    return str(folder)


SKSE_SET, VANILLA_SET = ("UI", "SKSE", "StringUtil"), ("Debug", "Actor", "ObjectReference")


@pytest.mark.parametrize("way", ["mo2", "vortex", "manual"])
def test_script_sources_kept_in_mo2_are_found(tmp_path, way):
    """SKSE's sources in a switched-on mod and the Creation Kit's in Overwrite are found, however mods are installed."""
    mo2, data = _mo2(tmp_path)
    cfg = {"tes5DataPath": str(data), "mo2Path": str(mo2), "modManager": way}
    _sources(mo2 / "mods" / "Off" / "Scripts" / "Source", SKSE_SET)
    _sources(mo2 / "mods" / "High" / "Scripts" / "Source", ("UI", "Debug"))
    assert papyrus_compile.find_skse_source_scripts(cfg) == papyrus_compile.find_skyrim_source_scripts(cfg) == ""
    skse = _sources(mo2 / "mods" / "Low" / "Scripts" / "Source", SKSE_SET)
    vanilla = _sources(mo2 / "overwrite" / "Source" / "Scripts", VANILLA_SET)
    assert papyrus_compile.find_skse_source_scripts(cfg) == skse
    assert papyrus_compile.find_skyrim_source_scripts(cfg) == vanilla
    own = _sources(data / "Source" / "Scripts", SKSE_SET + VANILLA_SET)
    assert papyrus_compile.find_skse_source_scripts(cfg) == papyrus_compile.find_skyrim_source_scripts(cfg) == own


def test_script_sources_of_the_game_copy_mo2_starts_are_found(tmp_path):
    """A mod list with its own copy of Skyrim has the sources there, zipped or loose, not in the Steam install."""
    mo2, copy = _mo2(tmp_path)
    steam = tmp_path / "Steam" / "Data"
    steam.mkdir(parents=True)
    with zipfile.ZipFile(copy / "Scripts.zip", "w") as zf:
        for name in VANILLA_SET:
            zf.writestr(f"Source/Scripts/{name}.psc", "")
    cfg = {"tes5DataPath": str(steam), "mo2Path": str(mo2)}
    assert papyrus_compile.find_skyrim_source_scripts(cfg) == str(copy / "Source" / "Scripts")
    assert list(steam.iterdir()) == []


def test_thousands_of_plugins_fit_a_command_line(tmp_path):
    """A list Windows would refuse goes through a file; a short one stays on the line."""
    names = [f"Some Mod With A Long Name {i}.esp" for i in range(3000)]
    args = names_args(names, tmp_path / "names.txt")
    assert len(args) == 1 and read_names(args) == names
    assert names_args(["A.esp"], tmp_path / "x.txt") == ["A.esp"] == read_names(["A.esp"])


def test_one_master_spelled_in_two_letter_cases_is_one_master():
    """hearthfires.esm and HearthFires.esm are the same file."""
    assert master_map(["hearthfires.esm", "Mod.esp"], ["Skyrim.esm", "HearthFires.esm", "Mod.esp"]) == {0: 1, 1: 2}

# ---------------------------------------------------------------------------
#  Choose
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("owed, idle, status", [(["creatures"], {"creatures"}, "ok"), (["creatures"], set(), "out"),
                                                (["import_", "creatures"], {"creatures"}, "out")])
def test_a_plugin_owing_only_steps_with_nothing_to_do_is_up_to_date(tmp_path, monkeypatch, owed, idle, status):
    """Such a step never runs, so it never gets a record; it must not keep the plugin out of date."""
    monkeypatch.setattr(games, "_plan_status", lambda plugin: ("out", owed))
    monkeypatch.setattr(games.gauntlet_option, "owed", lambda *_a: [])
    monkeypatch.setattr(games, "idle_steps", lambda plugin: idle)
    monkeypatch.setattr(games, "_IDLE", {})
    (tmp_path / "X.esp").mkdir()
    row = games._row("X.esp", "", "", None, False, False, False, cfg={"outputDir": str(tmp_path)})
    assert row["status"] == status


def test_the_navmesh_editor_can_rerun_import(monkeypatch):
    """Its button starts one conversion of the plugin with Import alone."""
    started = []

    class Run:
        """A run screen that only notes what it is told to start."""

        busy = staticmethod(lambda: False)
        start_conversion = staticmethod(lambda groups, *_a: started.extend(groups))

    view = choose_view.ChooseView.__new__(choose_view.ChooseView)
    monkeypatch.setattr(choose_view.ChooseView, "run", Run, raising=False)
    view.ctx = type("Ctx", (), {"session": type("S", (), {"two_sided_on": staticmethod(lambda _p: False)})})
    view.run_import_for("X.esp")
    assert started == [(["X.esp"], ["import_"], False)]

# ---------------------------------------------------------------------------
#  Downloads
# ---------------------------------------------------------------------------


@pytest.fixture
def bad_server(monkeypatch):
    """A local server of 1 MB whose connections act as `plan` says: 'stall', 'drop', 'refuse' or 'fine'."""
    body, plan, asked = os.urandom(1 << 20), [], []

    class Handler(http.server.BaseHTTPRequestHandler):
        """Serves the rest of the body the Range asks for, up to where the plan breaks off."""

        def do_GET(self):
            """One connection, following the next entry of the plan."""
            act, start = plan.pop(0), int((self.headers.get("Range") or "bytes=0-")[6:-1])
            asked.append(start)
            self.send_response(404 if act == "refuse" else 206 if start else 200)
            self.send_header("Content-Length", str(len(body) - start))
            self.end_headers()
            self.wfile.write(body[start:] if act == "fine" else body[start:start + 300000])
            self.wfile.flush()
            for _ in range(40 if act == "stall" else 0):
                time.sleep(0.05)
                self.wfile.write(body[:1])

        def log_message(self, *_args):
            """Print nothing."""

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(release_assets, "STALL_SECONDS", 0.3)
    monkeypatch.setattr(release_assets, "RETRY_WAIT", 0)
    yield f"http://127.0.0.1:{server.server_port}/x", body, plan, asked
    server.shutdown()


def test_a_stalled_or_dropped_download_goes_on_where_it_stopped(bad_server, tmp_path):
    """A trickling connection and one that ends early are both replaced, and the file is whole."""
    url, body, plan, asked = bad_server
    plan += ["drop", "stall", "fine"]
    said = []
    release_assets.fetch(url, tmp_path / "f", lambda *_: None, said.append, timeout=5)
    assert (tmp_path / "f").read_bytes()[:300000] == body[:300000] and len(asked) == 3 == len(said) + 1
    assert asked[1] == 300000 and not (tmp_path / "f.part").exists()


def test_a_refused_download_ends_at_once(bad_server, tmp_path):
    """A missing file is not asked for again, and nothing is left behind."""
    url, _body, plan, asked = bad_server
    plan += ["refuse", "fine"]
    assert release_assets.download(url, str(tmp_path / "f"), "x", quiet=True) is False
    assert len(asked) == 1 and not list(tmp_path.iterdir())


def test_a_plugin_whose_output_was_deleted_reads_not_converted(tmp_path, monkeypatch):
    """The records alone do not make it converted; with its output folder there they do."""
    monkeypatch.setattr(games, "_plan_status", lambda plugin: ("ok", []))
    monkeypatch.setattr(games.gauntlet_option, "owed", lambda *_a: [])
    cfg = {"outputDir": str(tmp_path)}
    assert games._row("X.esp", "", "", None, False, False, False, cfg=cfg)["status"] == "new"
    (tmp_path / "X.esp").mkdir()
    assert games._row("X.esp", "", "", None, False, False, False, cfg=cfg)["status"] == "ok"


@pytest.mark.parametrize("free, whole, asks", [(25, True, False), (12, True, True), (12, False, False), (1, False, True)])
def test_a_conversion_that_may_not_fit_is_asked_about(monkeypatch, tmp_path, free, whole, asks):
    """A whole game needs far more than a mod."""
    monkeypatch.setattr(disk, "free_gb", lambda _path: free)
    monkeypatch.setattr(disk, "DATA_ROOT", tmp_path)
    assert bool(disk.too_little(tmp_path / "output", whole)) is asks
    assert bool(disk.full_text(tmp_path / "output")) is False
    monkeypatch.setattr(disk, "free_gb", lambda _path: 0.1)
    assert "disk is full" in disk.full_text(tmp_path / "output")


@pytest.mark.parametrize("folder, names, masters, output", [
    ("Oblivion.esm", [r"meshes\oblivion\architecture\citadel\interior\citadelsmalltower\oblivionsmalltowergroundplate02.nif"], [],
     158),
    ("Arktwend_English.esm", [], [], 170),
    ("Morrowind-Morroblivion-Compatibility.esp", [], ["Oblivion.esm"], 208)])
def test_path_needs_cover_what_conversions_really_wrote(folder, names, masters, output):
    """The bounds reach the longest path each real conversion wrote, and stay near it."""
    assert output <= path_room.longest(folder, names, masters)[1] <= output + 30


def test_a_folder_too_deep_is_asked_about_only_where_windows_limits_paths(monkeypatch, tmp_path):
    """The limit counts, what to do depends on which folder is deep, and a PC with long paths on is never asked."""
    monkeypatch.setattr(path_room, "EXPORT_DIR", tmp_path / "export")
    needs, deep = {"X.esp": (20, 200)}, tmp_path / "output" / ("d" * 200)
    monkeypatch.setattr(path_room, "limited", lambda: False)
    assert path_room.too_deep(needs, deep) == ""
    monkeypatch.setattr(path_room, "limited", lambda: True)
    assert "Move TESRACT" in path_room.too_deep(needs, deep)
    assert "shorter output folder" in path_room.too_deep(needs, "Z:/" + "d" * 200)
    assert path_room.too_deep(needs, "Z:/out") == ""


@pytest.mark.parametrize("place", ["external/xwmaencode", "external", "app/external/xwmaencode", "app/external", "."])
def test_xwmaencode_is_found_where_people_put_it(monkeypatch, tmp_path, place):
    """Every folder a user has dropped it in works."""
    monkeypatch.setattr(audio_converter.paths, "XWMAENCODE", tmp_path / "external" / "xwmaencode" / "xWMAEncode.exe")
    monkeypatch.setattr(audio_converter.paths, "EXTERNAL", tmp_path / "app" / "external")
    exe = tmp_path / place / "xWMAEncode.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"")
    assert Path(audio_converter.find_xwmaencode()) == exe


def test_a_folder_that_cannot_be_made_is_explained(tmp_path):
    """A file in the way is named, at any depth; folders that can be made say nothing."""
    (tmp_path / "output").write_text("oops", encoding="utf-8")
    assert "is a file" in convert_pipeline._make_folders(tmp_path / "export", tmp_path / "output" / "deep")
    assert (tmp_path / "export").is_dir() and convert_pipeline._make_folders(tmp_path / "export") == ""
