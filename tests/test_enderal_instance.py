"""The Enderal build of a test instance: only Enderal's own files, and never left behind for the next session."""

import json
import os

from tools.live import enderal_loose, exe_builds


def _write(path, text="x"):
    """Write one file, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_a_replaced_original_is_read_from_its_backup_and_mods_are_left_out(tmp_path):
    """What Vortex deployed is skipped; the original it kept takes its place."""
    for rel in ("Interface/map.swf", "Interface/map.swf.vortex_backup", "Interface/titles.swf", "meshes/mod/a.nif",
                "meshes/mod/__folder_managed_by_vortex", "SKSE/Plugins/EnderalSE.dll", "SKSE/Plugins/Other.dll"):
        _write(tmp_path / rel)
    entries = [{"relPath": "interface\\map.swf"}, {"relPath": "meshes\\mod\\a.nif"}]
    _write(tmp_path / "vortex.deployment.json", json.dumps({"files": entries}).replace("\\\\", json.dumps(os.sep)[1:-1]))
    found = {rel.lower(): os.path.basename(src) for rel, src in enderal_loose.own_files(str(tmp_path)).items()}
    menus = {k: v for k, v in found.items() if k.startswith("interface")}
    assert menus == {os.path.join("interface", "map.swf"): "map.swf.vortex_backup",
                     os.path.join("interface", "titles.swf"): "titles.swf"}
    assert not any("mod" in rel or "other.dll" in rel for rel in found)


def test_enderal_lasts_one_build_and_the_other_builds_stay(tmp_path):
    """A build without --exe turns Enderal back into AE; SE is remembered; launching changes nothing."""
    slot = str(tmp_path)
    exe_builds.settle(slot, "enderal", True)
    exe_builds.settle(slot, None, False)
    assert exe_builds.chosen(slot).key == "enderal"
    exe_builds.settle(slot, None, True)
    assert exe_builds.chosen(slot).key == "ae"
    exe_builds.settle(slot, "se", True)
    exe_builds.settle(slot, None, True)
    assert exe_builds.chosen(slot).key == "se"


def test_archives_are_the_games_own_and_each_plugins(tmp_path):
    """Enderal's own archives are linked beside Skyrim's; another plugin's only when it is asked for."""
    for name in ("Skyrim - Misc.bsa", "E - Misc.bsa", "L - Voices.bsa", "Mod.bsa", "Mod - Textures.bsa"):
        _write(tmp_path / name)
    enderal, ae = exe_builds.BUILDS["enderal"], exe_builds.BUILDS["ae"]
    assert exe_builds.archives(enderal, str(tmp_path), []) == ["Skyrim - Misc.bsa", "E - Misc.bsa", "L - Voices.bsa"]
    assert exe_builds.archives(ae, str(tmp_path), ["Mod.esp"]) == ["Skyrim - Misc.bsa", "Mod.bsa", "Mod - Textures.bsa"]
