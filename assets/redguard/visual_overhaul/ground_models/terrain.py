"""The converted land round a model: its heights, and how much each ground texture shows at every point.

See: docs/commentary/assets_redguard_visual_overhaul.md#ground-models
"""
from pathlib import PureWindowsPath
import re

import numpy as np
from scipy.ndimage import map_coordinates

from tes4_export.morrowind_land import HEIGHT_SCALE

#: Units between land vertices, vertices along a cell's side, and along a quadrant's.
STEP, SIDE, QUAD = 128.0, 33, 17
CELL = STEP * (SIDE - 1)
LAYER = re.compile(r"Layer\[(\d+)\]\.(.+?)=(.*)")
VERTEX = re.compile(r"Layer\[(\d+)\]\.VT\[\d+\]\.Pos=(\d+)\nLayer\[\d+\]\.VT\[\d+\]\.Opacity=([\d.]+)")
#: What parts the folders of an exported path.
SLASHES = chr(92) * 2
#: What the name of every ground record of the island starts with.
LAND = "RGLandISLAND"


def records(export, kind):
    """The text of each record in the export's `kind` file."""
    return (export / f"{kind}.txt").read_text("utf-8").split("---RECORD_BEGIN---\n")[1:]


def fields(record):
    """{key: value} of a record's plain lines."""
    return dict(line.split("=", 1) for line in record.splitlines() if "=" in line)


def model_name(path):
    """The bare lower-case name of an exported model path."""
    return PureWindowsPath(path.replace(SLASHES, "/")).stem.lower()


def placements(export, names):
    """{model name: (cell, position, turn about z)} of the `names`, each of which stands in one place outdoors."""
    bases = {}
    for kind in ("STAT", "ACTI"):
        for record in records(export, kind):
            own = fields(record)
            if model_name(own.get("Model.MODL", "")) in names:
                bases[own["FormID"]] = model_name(own["Model.MODL"])
    out = {}
    for record in records(export, "REFR"):
        own = fields(record)
        if own.get("NAME") in bases:
            spot = np.array([float(own[f"Pos{axis}"]) for axis in "XYZ"])
            out.setdefault(bases[own["NAME"]], (own["ParentCELL"], spot, float(own["RotZ"])))
    return out


def height_grid(text):
    """33 x 33 heights of a TES4 VHGT: an offset, then steps along the first column and each row."""
    raw = bytes.fromhex(text)
    steps = np.frombuffer(raw, np.int8, SIDE * SIDE, 4).reshape(SIDE, SIDE).astype(float)
    first = np.frombuffer(raw, "<f4", 1)[0] + np.cumsum(steps[:, 0])
    steps[:, 0] = first
    return np.cumsum(steps, 1) * HEIGHT_SCALE


class Terrain:
    """One world's land over the cells a box touches."""

    def __init__(self, export, cell, low, high):
        """Read the world of `cell` between the corners `low` and `high` (x, y)."""
        cells = {own["FormID"]: own for own in map(fields, records(export, "CELL")) if "XCLC.X" in own}
        world = cells[cell]["ParentWRLD"]
        first, last = (np.floor(np.asarray(spot[:2]) / CELL).astype(int) for spot in (low, high))
        self.origin, count = first * CELL, (last - first + 1) * (SIDE - 1) + 1
        self.heights, self.grounds = np.zeros((count[1], count[0])), {}
        icons = {own["FormID"]: own["ICON"].split(SLASHES, 1)[1].replace(SLASHES, "/")[:-4]
                 for own in map(fields, records(export, "LTEX"))}
        self.named = {own["EditorID"].removeprefix(LAND): icons[own["FormID"]]
                      for own in map(fields, records(export, "LTEX")) if own["EditorID"].startswith(LAND)}
        near = {f"ParentCELL={key}" for key, own in cells.items() if own["ParentWRLD"] == world
                and all(first[i] <= int(own[f"XCLC.{axis}"]) <= last[i] for i, axis in enumerate("XY"))}
        for record in records(export, "LAND"):
            found = next((name for name in near if name in record), None)
            if found:
                own = cells[found.split("=")[1]]
                at = (np.array([int(own["XCLC.Y"]), int(own["XCLC.X"])]) - first[::-1]) * (SIDE - 1)
                self.heights[at[0]:at[0] + SIDE, at[1]:at[1] + SIDE] = height_grid(re.search("VHGT=(.*)", record)[1])
                self._lay(record, at, icons)

    def _lay(self, record, at, icons):
        """Add a cell's texture layers to the ground shares, its first vertex being `at` (row, column)."""
        layers, alphas = {}, {}
        for number, key, value in LAYER.findall(record):
            if ".VT[" not in f".{key}":
                layers.setdefault(number, {})[key] = value
        for number, spot, opacity in VERTEX.findall(record):
            alphas.setdefault(number, np.zeros(QUAD * QUAD))[int(spot)] = float(opacity)
        for quadrant in "0123":
            row, col = at + np.array([int(quadrant) >> 1, int(quadrant) & 1]) * (QUAD - 1)
            left = np.ones(QUAD * QUAD)
            for number, layer in sorted(layers.items(), key=lambda item: item[1]["Type"] == "BASE"):
                if (layer.get("ATXT.Quadrant") or layer.get("BTXT.Quadrant")) != quadrant:
                    continue
                base = layer["Type"] == "BASE"
                share = left if base else alphas[number]
                left = left if base else np.maximum(left - share, 0)
                icon = icons[layer["BTXT.Texture" if base else "ATXT.Texture"]]
                field = self.grounds.setdefault(icon, np.zeros_like(self.heights))
                field[row:row + QUAD, col:col + QUAD] = np.maximum(field[row:row + QUAD, col:col + QUAD],
                                                                   share.reshape(QUAD, QUAD))

    def icon(self, name):
        """The texture of a ground by tile and twin ('37edge'); its tile's own where the land has no such twin."""
        tile = name.rstrip("abcdefghijklmnopqrstuvwxyz")
        return self.named.get(tile + name[len(tile):].title(), self.named[tile])

    def _at(self, field, spots):
        """A vertex field at world points (n, 2+), bilinear."""
        place = (np.asarray(spots)[:, :2] - self.origin) / STEP
        return map_coordinates(field, place[:, ::-1].T, order=1, mode="nearest")

    def height(self, spots):
        """The land's height at world points."""
        return self._at(self.heights, spots)

    def shares(self, spots):
        """{ground texture: its share at world points}, for the grounds that show at any of them."""
        found = {icon: self._at(field, spots) for icon, field in self.grounds.items()}
        total = np.maximum(sum(found.values()), 1e-6)
        return {icon: share / total for icon, share in found.items() if share.max() > .01}
