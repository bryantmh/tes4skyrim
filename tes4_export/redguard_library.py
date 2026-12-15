"""Redguard's art by name: models per scene, palettes, texture banks, image colors.

One `RedguardLibrary` per run caches what it parses, so every reader asks it
instead of re-reading archives. A scene's model name resolves as Redguard does:
the scene's own .ROB segment (embedded, or naming a loose .3DC), else a loose
3dart .3D/.3DC file. See: docs/commentary/tes4_export_redguard.md#library
"""

from .redguard_formats import (ROB_EXTERNAL, load_palette, load_rob,
                               load_texture_bank, load_world, load_world_ini)
from .redguard_model import load_model
from .redguard_scene import load_scene
from .redguard_script import function_names, load_calls, load_rtx_text

ART = '3dart'


class RedguardLibrary:
    """Cached access to Redguard's parsed files over a `RedguardFiles` source."""

    def __init__(self, files):
        """Wrap `files` (see redguard_media.open_redguard)."""
        self.files = files
        self._robs, self._models, self._palettes, self._banks, self._scenes = {}, {}, {}, {}, {}
        self.world_ini = load_world_ini(files.read('WORLD.INI').decode('latin1'))
        self._calls, self._rtx, self._functions = {}, None, None

    def rob(self, scene: str) -> tuple:
        """(segments by upper name, archive bytes) of 3dart/<scene>.ROB; ({}, b'') when absent."""
        key = scene.upper()
        if key not in self._robs:
            path = f'{ART}/{key}.ROB'
            data = self.files.read(path) if self.files.exists(path) else b''
            self._robs[key] = ({s.name.upper(): s for s in load_rob(data)}, data)
        return self._robs[key]

    def model(self, scene: str, name: str):
        """The Model `name` as `scene` draws it, or None when no source holds one."""
        key = (scene.upper(), name.upper())
        if key not in self._models:
            self._models[key] = self._find_model(*key)
        return self._models[key]

    def _find_model(self, scene: str, name: str):
        """Resolve a model through the scene's ROB, then loose files."""
        segments, data = self.rob(scene)
        segment = segments.get(name)
        if segment is not None and segment.kind != ROB_EXTERNAL:
            return load_model(data, segment.offset)
        for ext in ('.3DC', '.3D'):
            path = f'{ART}/{name}{ext}'
            if self.files.exists(path):
                return load_model(self.files.read(path))
        return None

    def palette(self, name: str) -> list:
        """The 256 (r, g, b) of 3dart/<name>.COL."""
        key = name.upper()
        if key not in self._palettes:
            self._palettes[key] = load_palette(self.files.read(f'{ART}/{key}.COL'))
        return self._palettes[key]

    def bank(self, bank_id: int) -> dict:
        """{image: BankImage} of 3dart/TEXTURE.<id>; {} when the bank does not exist."""
        if bank_id not in self._banks:
            path = f'{ART}/TEXTURE.{bank_id:03d}'
            self._banks[bank_id] = load_texture_bank(self.files.read(path)) if self.files.exists(path) else {}
        return self._banks[bank_id]

    def image_rgba(self, bank_id: int, image: int, palette: str):
        """(width, height, RGBA bytes) of a bank image through a palette (index 0 clear); None if absent."""
        img = self.bank(bank_id).get(image)
        if img is None:
            return None
        colors = self.palette(palette)
        rgba = bytearray(img.width * img.height * 4)
        for i, index in enumerate(img.pixels):
            if index:
                rgba[i * 4:i * 4 + 4] = bytes(colors[index]) + b'\xff'
        return img.width, img.height, bytes(rgba)

    def scene(self, name: str):
        """The parsed maps/<name>.RGM."""
        key = name.upper()
        if key not in self._scenes:
            self._scenes[key] = load_scene(self.files.read(f'maps/{key}.RGM'))
        return self._scenes[key]

    def world(self, name: str):
        """The parsed maps/<name>.WLD, or None when absent."""
        path = f'maps/{name.upper()}.WLD'
        return load_world(self.files.read(path)) if self.files.exists(path) else None

    def scene_palette(self, scene: str) -> str:
        """The palette WORLD.INI names for a scene's first map id."""
        entries = sorted((m for m in self.world_ini.maps.values() if m.scene == scene.upper()),
                         key=lambda m: m.map_id)
        return entries[0].palette if entries else 'REDGUARD'

    def calls(self, scene: str) -> list:
        """Every call the scene's actor scripts make (redguard_script.Call)."""
        key = scene.upper()
        if key not in self._calls:
            self._calls[key] = load_calls(self.files.read(f'maps/{key}.RGM'), self.scene(key).sections)
        return self._calls[key]

    def function_id(self, name: str) -> int:
        """A SOUP function's id by name, from soup386/SOUP386.DEF."""
        if self._functions is None:
            self._functions = function_names(self.files.read('soup386/soup386.def').decode('latin1'))
        return self._functions.index(name)

    def rtx(self) -> dict:
        """{tag: text} of ENGLISH.RTX."""
        if self._rtx is None:
            self._rtx = load_rtx_text(self.files.read('english.rtx'))
        return self._rtx
