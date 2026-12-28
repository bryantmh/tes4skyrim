"""Each game gets the distant LOD of the mods that go into it, from the one LOD mod.

See: docs/commentary/core_gui.md#lod-per-game
"""

import json

import pytest

from asset_convert.lod.bake_record import BAKE_RECORD_NAME
from core.gui import install, lod_share
from core.gui import install_mods as mods
from core.gui.destinations import ENDERAL, SKYRIM
from core.gui.install_view import names_here, read_rows, restatus

#: Plugin -> the worldspaces its converted ESM defines.
WORLDS = {"Nehrim.esm": {"NehrimWorldspace"}, "Oblivion.esm": {"TES4Tamriel", "SEWorld"}, "Knights.esp": {"TES4Tamriel"}}
#: Where each game is played.
PLACES = {"nehrim.esm": {ENDERAL}, "oblivion.esm": {SKYRIM}, "knights.esp": {SKYRIM}}
#: What Nehrim's worldspace and models take of the LOD mod, and the folder nobody claims.
NEHRIM = {"LODSettings/NehrimWorldspace.lod", "meshes/nehrim/a_far.nif", "meshes/terrain/NehrimWorldspace/Objects/a.bto",
          "textures/landscape/shared.dds", "textures/terrain/NehrimWorldspace/a.dds"}


@pytest.fixture
def out(tmp_path, monkeypatch):
    """An output folder: three games' mods and the LOD of their worldspaces, one of them known only to the bake record."""
    monkeypatch.setattr(lod_share, "defined_edids", lambda esm: frozenset(WORLDS.get(esm.name, ())))
    monkeypatch.setattr(lod_share, "namespace_for", lambda d: "nehrim" if d.name == "Nehrim.esm" else "tes4")
    root = tmp_path / "output"
    lod = [*NEHRIM, "meshes/tes4/a_far.nif", "meshes/tes4/worldmapclouds/tes4tamriel.nif", "meshes/terrain/OnlyBaked/a.btr"]
    for world in ("TES4Tamriel", "SEWorld"):
        lod += [f"LODSettings/{world}.lod", f"meshes/terrain/{world}/a.btr", f"textures/terrain/{world}/a.dds"]
    for rel in [*(f"{p}/{p}" for p in WORLDS), *(f"AutoConvertLOD/{f}" for f in lod)]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"x")
    (root / "AutoConvertLOD" / BAKE_RECORD_NAME).write_text(json.dumps({"OnlyBaked": {"used": ["Oblivion.esm"]}}))
    return root


def _lod(rows):
    """The LOD mod's row."""
    return next(r for r in rows if r.mod.name == "AutoConvertLOD")


def _names(mod) -> set:
    """The files a mod installs."""
    return {e[0] for e in mods.files(mod)}


def test_each_game_gets_only_the_lod_of_the_games_played_there(out):
    """Enderal gets Nehrim's and Skyrim gets the rest; what nobody claims goes to both."""
    enderal, skyrim = (_lod(read_rows(out, "zips", "", game, PLACES)) for game in (ENDERAL, SKYRIM))
    assert _names(enderal.mod) == NEHRIM and enderal.summary["count"] == len(NEHRIM)
    everything = _names(next(m for m in mods.list_mods(out) if m.name == "AutoConvertLOD"))
    assert _names(skyrim.mod) == everything - NEHRIM | {"textures/landscape/shared.dds"}
    assert enderal.mod.zip.name == "AutoConvertLOD (Enderal).zip" and skyrim.mod.zip.name == "AutoConvertLOD.zip"


def test_the_morroblivion_patch_goes_where_morroblivion_is_played(tmp_path):
    """Choose does not list the patch, so it follows Morrowind_ob.esm instead of going everywhere."""
    for name in ("Nehrim.esm", "Morrowind_ob.esm", mods.MORROBLIVION_PATCH):
        (tmp_path / name).mkdir()
        (tmp_path / name / name).write_bytes(b"x")
    places = {"nehrim.esm": {ENDERAL}, "morrowind_ob.esm": {SKYRIM}}
    assert names_here(read_rows(tmp_path, "zips", "", ENDERAL, places), ENDERAL, places) == {"Nehrim.esm"}


def test_with_every_game_played_there_the_lod_mod_is_whole(out):
    """Nothing is left out, so its summary is the one saved before this rule."""
    row = _lod(read_rows(out, "zips", "", SKYRIM, {p.lower(): {SKYRIM} for p in WORLDS}))
    assert row.mod.skip == frozenset() and "meshes/terrain/OnlyBaked/a.btr" in _names(row.mod)


def test_a_game_added_later_makes_the_lod_an_update_that_brings_its_worldspaces(out, tmp_path):
    """Installed with Nehrim alone it reads Installed; with Oblivion installed there too, Update, then Installed."""
    staging = tmp_path / "staging"

    def _put(rows, *names):
        """Install the named rows' mods."""
        install.install_all(staging, [(r.mod, mods.files(r.mod)) for r in rows if r.mod.name in names], out, lambda _l: None)

    rows = read_rows(out, "vortex", str(staging), ENDERAL, PLACES)
    _put(rows, "Nehrim.esm", "AutoConvertLOD")
    rows = restatus(rows, "vortex", str(staging), ENDERAL, PLACES)
    assert _lod(rows).status == "installed"
    _put(rows, "Oblivion.esm")
    rows = restatus(rows, "vortex", str(staging), ENDERAL, PLACES)
    assert _lod(rows).status == "update"
    _put(rows, "AutoConvertLOD")
    assert (staging / "AutoConvertLOD" / "meshes" / "terrain" / "SEWorld" / "a.btr").is_file()
    assert _lod(restatus(rows, "vortex", str(staging), ENDERAL, PLACES)).status == "installed"


def test_reinstalling_drops_the_lod_an_older_install_put_there(out, tmp_path):
    """An Enderal that got the whole LOD mod loses the other games' files, and only the links go."""
    whole = next(m for m in mods.list_mods(out) if m.name == "AutoConvertLOD")
    install.install_all(tmp_path / "s", [(whole, mods.files(whole))], out, lambda _l: None)
    row = _lod(read_rows(out, "vortex", str(tmp_path / "s"), ENDERAL, PLACES))
    assert row.status == "update"
    install.install_all(tmp_path / "s", [(row.mod, mods.files(row.mod))], out, lambda _l: None)
    assert not (tmp_path / "s" / "AutoConvertLOD" / "meshes" / "terrain" / "TES4Tamriel").exists()
    assert (out / "AutoConvertLOD" / "meshes" / "terrain" / "TES4Tamriel" / "a.btr").is_file()


def test_the_shares_and_the_whole_mod_keep_their_summaries_apart(out, monkeypatch):
    """Each is read from the folder once; later reads use what was saved."""
    whole = next(m for m in mods.list_mods(out) if m.name == "AutoConvertLOD")
    share = _lod(read_rows(out, "zips", "", ENDERAL, PLACES)).mod
    first = [mods.summary(whole), mods.summary(share)]
    monkeypatch.setattr(mods, "files", lambda _mod: pytest.fail("the folder was read again"))
    assert [mods.summary(whole), mods.summary(share)] == first and first[0]["count"] > first[1]["count"]
