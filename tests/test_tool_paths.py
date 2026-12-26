"""The bundled tools that read ANSI paths get a folder they can read, whatever the user is called.

See: docs/commentary/performance.md#ansi-tools
"""

import sys

import pytest

from asset_convert.havok import hkx_xml
from core import tool_paths

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows code pages")

#: A folder name no single ANSI code page holds.
FOREIGN = "\u0418\u0432\u0430\u043d \u7528\u6237"


def _small_hkx(folder) -> bool:
    """Whether hkxcmd compiles a tiny file in `folder` and turns it 64-bit."""
    pack = hkx_xml.HkxPackfile()
    root = pack.add("hkRootLevelContainer")
    root.param_structs("namedVariants", [])
    pack.write_xml(str(folder / "a.xml"), root)
    hkx_xml.compile_hkx(str(folder / "a.xml"), str(folder / "a.hkx"))
    hkx_xml.convert_hkx_to_amd64(str(folder / "a.hkx"))
    return (folder / "a.hkx").read_bytes()[0x10] == 8


@pytest.mark.parametrize("name", [FOREIGN, "x" * 100 + "/" + "y" * 100])
def test_hkxcmd_works_in_folders_it_cannot_name(tmp_path, name):
    """Foreign letters and a path past hkxcmd's buffer both convert."""
    folder = tmp_path / name
    folder.mkdir(parents=True)
    assert _small_hkx(folder)


@pytest.mark.parametrize("short_names", [True, False])
def test_the_tools_folder_is_readable_with_and_without_short_names(tmp_path, monkeypatch, short_names):
    """The 8.3 name serves where the drive keeps one, else ProgramData; a plain folder stays itself."""
    monkeypatch.setenv("ProgramData", str(tmp_path / "ProgramData"))
    if not short_names:
        monkeypatch.setattr(tool_paths, "short_name", str)
    tool_paths._readable.cache_clear()
    got = tool_paths.tool_temp(tmp_path / FOREIGN)
    assert tool_paths.ansi(got) and (tmp_path / FOREIGN).is_dir()
    assert tool_paths.tool_temp(tmp_path / "plain") == str(tmp_path / "plain")
    tool_paths._readable.cache_clear()
