"""Which remade meshes draw each of a game's models, read off Oblivion Remastered's own records and forms.

See: docs/commentary/asset_convert_remaster.md#items
"""
import mmap
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from asset_convert.remaster import blueprints
from asset_convert.remaster.assembly import PICKED, SCABBARD, Part
from asset_convert.remaster.game_files import Remaster
from asset_convert.remaster.package import Package
from tes4_export.tes4_reader import detect_header_size, get_string, get_subrecord, read_group_records

#: The record types redrawn, and what a model's path must hold: of the statics, only clutter, furniture and tables.
TYPES = {b'INGR': '', b'MISC': '', b'ALCH': '', b'KEYM': '', b'LIGH': '', b'WEAP': '', b'FURN': '', b'CONT': '', b'FLOR': '',
         b'SLGM': '', b'APPA': '',
         b'STAT': '^clutter/|/clutter/|^furniture/|/furniture/|(?<!s)table'}
#: The group of `install.GROUPS` each record type is in; a static is furniture by its path, else clutter.
GROUP_OF = {b'WEAP': 'weapons', b'CONT': 'containers', b'FURN': 'furniture', b'FLOR': 'plants', b'INGR': 'ingredients',
            b'ALCH': 'alchemy', b'APPA': 'alchemy', b'SLGM': 'alchemy'}
STATIC_FURNITURE = '^furniture/|/furniture/|(?<!s)table'
#: The blueprint every opening container comes from, below those of its kinds.
CHEST = 'dev/interactibleobjects/bp_vchest'
#: Where a container form's own parent is, and a weapon's form.
CHESTS, WEAPONS = 'interactibleobjects/chestparents/', 'forms/items/weapons/'


# ----------------------------------------------------------------------------
#  The items of a game
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Users:
    """The items a model draws: their record types and their EditorIDs in lower case."""

    kinds: frozenset
    editors: tuple


def item_models(master: Path) -> dict:
    """{model path (lower case, below meshes): Users} of the items of the plugin `master`."""
    found = {}
    with open(master, 'rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for kind, where in TYPES.items():
            for record in read_group_records(data, len(data), detect_header_size(data), kind):
                path = re.sub(r'[\\/]+', '/', get_string(get_subrecord(record, 'MODL'))).lower()
                if path.endswith('.nif') and re.search(where, path):
                    found.setdefault(path, []).append((kind, get_string(get_subrecord(record, 'EDID')).lower()))
    return {path: Users(frozenset(kind for kind, _ in users), tuple(e for _, e in users))
            for path, users in sorted(found.items())}


def in_groups(models: dict, groups: set) -> dict:
    """Those of `models` that draw an item of one of the `groups`."""
    def group(kind, path):
        """The group of the items of a record type that a model draws."""
        static = 'furniture' if kind == b'STAT' and re.search(STATIC_FURNITURE, path) else 'clutter'
        return GROUP_OF.get(kind, static)

    return {path: users for path, users in models.items() if groups & {group(kind, path) for kind in users.kinds}}


# ----------------------------------------------------------------------------
#  What the game's forms draw
# ----------------------------------------------------------------------------

class Plans:
    """The parts each model is made of, by the game's forms."""

    def __init__(self, remaster: Remaster):
        """Index the forms `remaster` lists."""
        self.remaster, self.read = remaster, {}
        self.forms = {name.rsplit('/bp_', 1)[1]: name for name in remaster.packages
                      if name.startswith('forms/') and '/bp_' in name}
        self.weapons = {name.removeprefix(WEAPONS): name for name in remaster.packages
                        if name.startswith(WEAPONS) and '/bp_' not in name}

    def of(self, models: dict) -> dict:
        """{model: its Parts}: what more than half of its items' forms draw, or without such forms the remade mesh of
        its name; a model whose forms agree on nothing, or put together what this cannot, is left out.
        """
        forms = self._forms_of(models)
        self._unpack_parents(forms)
        out = {}
        for model, users in models.items():
            drawn = [parts for parts in (self._parts(form) for form in forms[model]) if parts is not None]
            parts = most_drawn(drawn)
            if not drawn and (named := self.remaster.remade.get(Path(model).stem)):
                parts = [Part(named)]
            if parts:
                out[model] = parts
        return out

    def _forms_of(self, models: dict) -> dict:
        """{model: the blueprints of its items' forms}, unpacked."""
        wanted = {e for users in models.values() for e in users.editors}
        records = {e: self.weapons[e] for e in wanted if e in self.weapons}
        self.remaster.unpack(records.values())
        worn = {e: self._blueprint(name) for e, name in records.items()}
        forms = {model: [b for b in (worn.get(e) or self.forms.get(e) for e in users.editors) if b]
                 for model, users in models.items()}
        self.remaster.unpack({b for bs in forms.values() for b in bs})
        return forms

    def _blueprint(self, name: str) -> str:
        """The blueprint the weapon record `name` is drawn with, '' without one."""
        named = [n.removeprefix('/Game/').lower() for n in Package(self.remaster.path(name)).names if '/BP_' in n]
        return next((n for n in named if n in self.remaster.packages), '')

    def _unpack_parents(self, forms: dict) -> None:
        """Unpack the container blueprints that `forms` descend from, and theirs."""
        wanted = {n for bs in forms.values() for b in bs for n in self.remaster.references(b)
                  if CHESTS in n.lower() or f'{CHEST}_' in n.lower()}
        self.remaster.unpack(wanted | {CHEST})
        self.remaster.unpack({n for name in wanted for n in self.remaster.references(name) if f'{CHEST}_' in n.lower()})

    def _parts(self, form: str):
        """What the blueprint `form` draws, as Parts; [] when it is more than this can put together, None for nothing."""
        if form not in self.read:
            names = self.remaster.references(form)
            chest = next((n for n in names if CHESTS in n.lower()), '') or (form if self._kind(form) else '')
            meshes = sorted({n for n in names if '/sm_' in n.lower()}, key=len)
            self.read[form] = self._container(chest) if chest else pieces(meshes) if meshes else None
        return self.read[form]

    def _kind(self, name: str) -> str:
        """The blueprint of the kind of container that the blueprint `name` is, '' for one that does not open."""
        return next((n for n in self.remaster.references(name) if f'{CHEST}_' in n.lower()), '')

    def _container(self, name: str) -> list:
        """The parts of the container blueprint `name`, parents before what hangs on them; [] when it cannot be read."""
        kind = self._kind(name)
        chain = [Package(self.remaster.path(n)) for n in (name, kind, CHEST) if n]
        try:
            drawn = {n: c for n, c in blueprints.components(chain[0]).items() if 'padlock' not in (n + c.mesh).lower()}
            openings = blueprints.openings(chain) if kind else {}
        except ValueError:
            return []
        hangs = blueprints.attachments(chain)
        parts = [Part(c.mesh, '', c.materials, c.place, c.rotation, hangs.get(n, '') if hangs.get(n) in drawn else '', n,
                      openings.get(n)) for n, c in drawn.items()]
        depth = {p.name: p.parent for p in parts}
        return sorted(parts, key=lambda p: 0 if not p.parent else 1 if not depth[p.parent] else 2)


# ----------------------------------------------------------------------------
#  Parts from mesh names
# ----------------------------------------------------------------------------

def pieces(meshes: list) -> list:
    """The Parts of a form that names `meshes`, shortest name first: one mesh, a weapon and its scabbard, or a plant and
    its picked look, whose base and fruit are saved once more by themselves; [] for any other set."""
    names = [m.rsplit('/', 1)[1].lower() for m in meshes]
    if len(meshes) == 1:
        return [Part(meshes[0])]
    if len(meshes) == 2 and names[1].endswith('_scabbard'):
        return [Part(meshes[0]), Part(meshes[1], SCABBARD)]
    empty = [m for m, n in zip(meshes, names) if re.fullmatch(re.escape(names[0]) + r'_empty\d?', n)]
    if len(empty) == 1 and all(n.startswith(names[0]) for n in names):
        return [Part(meshes[0]), Part(empty[0], PICKED)]
    return []


def most_drawn(drawn: list) -> list:
    """The Parts more than half of the lists `drawn` agree on, by their meshes; [] without such. A container that opens goes before what
    else is drawn with its model."""
    drawn = [parts for parts in drawn if any(p.opening for p in parts)] or drawn
    if not drawn:
        return []
    keys = [tuple(p.mesh for p in parts) for parts in drawn]
    key, count = Counter(keys).most_common(1)[0]
    return drawn[keys.index(key)] if count * 2 > len(drawn) else []
