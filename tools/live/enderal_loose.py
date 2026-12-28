"""The loose files Enderal Special Edition itself ships, told apart from the mods the player installed over them.

Enderal's menus and many of its animations are loose. Vortex lists what it deployed in `vortex.deployment.json` and
keeps an original it replaced beside it as `<name>.vortex_backup`.
See: docs/commentary/headless_testing.md#enderal-instance
"""
import json
import os

#: The folders of Enderal's own loose content, and the only SKSE plugin files of its own the test game needs.
FOLDERS = ('interface', 'meshes', 'scripts', 'strings', 'textures', 'video')
SKSE_FILES = ('EnderalSE.dll', 'EnderalSE.ini', 'EnderalVersion.ini')
BACKUP = '.vortex_backup'
#: The marker Vortex leaves in each folder it made.
FOLDER_MARKER = '__folder_managed_by_vortex'


def deployed(data: str) -> set:
    """The lowercased relative paths Vortex deployed into `data`; empty without Vortex."""
    try:
        with open(os.path.join(data, 'vortex.deployment.json'), encoding='utf-8') as f:
            return {entry['relPath'].lower() for entry in json.load(f)['files']}
    except (OSError, ValueError, KeyError):
        return set()


def own_files(data: str) -> dict:
    """{relative path the game reads: source file} of every loose file Enderal ships in its Data folder `data`."""
    mods, found = deployed(data), {}
    for top in FOLDERS:
        for folder, _dirs, files in os.walk(os.path.join(data, top)):
            for name in files:
                rel = os.path.relpath(os.path.join(folder, name), data)
                if name != FOLDER_MARKER and rel.lower() not in mods:
                    found[rel.removesuffix(BACKUP)] = os.path.join(folder, name)
    plugins = os.path.join('SKSE', 'Plugins')
    return found | {os.path.join(plugins, name): os.path.join(data, plugins, name) for name in SKSE_FILES}


def link_into(install: str, data: str, link) -> set:
    """Links Enderal's own files from `install` into the instance's `data` with `link(source, target)`, before any
    mod's so a mod wins; the normcased paths linked."""
    files = own_files(install)
    for rel, source in files.items():
        link(source, os.path.join(data, rel))
    print('linked %d loose file(s) of Enderal' % len(files))
    return {os.path.normcase(os.path.join(data, rel)) for rel in files}
