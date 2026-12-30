"""Redguard (1998) as a TES4-vocabulary export: each interior scene a cell with its models and lights.

Reads the install folder or install disc named by `redguardSource` in the config
(redguard_media), writes the record files the import stage reads, and generates
every model as a 4.0.0.2 NIF with its textures under the asset root's
`_generated` folder, which the asset stages serve above any source. Scenes with
terrain (.WLD) are exported in a later step.
See: docs/commentary/tes4_export_redguard.md#export
"""

import hashlib
import re
import shutil
from dataclasses import replace
from collections import defaultdict
from pathlib import Path

from asset_convert.sources.source_registry import asset_root, record_dir
from asset_convert.sources.source_view import GENERATED
from core.plugin_masters import REDGUARD_SOURCE
from core.redguard_options import REDGUARD_NAME, SOURCE_KEY

from .derived_formids import derive_unique
from .export_morrowind import write_export, write_header
from .record_types.common import escape_value
from .redguard_library import ART, FX_ART, RedguardLibrary, art_folder
from .redguard_media import open_redguard
from .redguard_nif import TextureWriter, living_only, model_nif, performing_nif, waving_nif
from .redguard_additions import export_additions
from .redguard_armor import export_armor
from .redguard_armory import export_armory
from .redguard_act_clips import export_act_clips
from .redguard_actors import ACTOR_KIND, export_people, idle_pose, listed, person_doubles, scene_actors
from .redguard_remarks import remarks
from .redguard_weapons import load_table
from .redguard_weather import export_climate
from .redguard_bounce import make_bouncer
from .redguard_attach import SCRIPTS_QUEST, attach_scripts
from .redguard_chests import export_chests
from .redguard_clutter import export_clutter
from .redguard_containers import export_containers
from .redguard_creatures import without_bodies
from .redguard_crime import drop_old_law, export_crime
from .redguard_dialogue import export_dialogue, write_dialogue
from .redguard_doors import export_doors, renew_references
from .redguard_footing import footings, sunk, write_table
from .redguard_grass import grassy_tiles, plant_grass, write_clear_grass
from .redguard_her import HerLines
from .redguard_merchants import export_merchants
from .redguard_furniture import export_furniture
from .redguard_guard_voices import greeting_lines, inn_lines, line_voices, shop_lines
from .redguard_inn import export_inn
from .redguard_items import export_reagents
from .redguard_lighting import RELIT, burns, interior_lines, lit_static, place_flames, place_lights
from .redguard_music import PlaceMusic
from .redguard_oblivion import open_oblivion
from .redguard_overhaul_plugin import OverhaulPlugin
from .redguard_scene import to_skyrim_point
from .redguard_scenery import export_scenery
from .redguard_shelves import place_shelves
from .redguard_shouts import export_shouts
from .redguard_groups import PERFORMERS, clips
from .redguard_hideout import export_hideout
from .redguard_seats import export_seats
from .redguard_stations import export_stations
from .redguard_scripts import export_scripts, write_sources
from .redguard_talkers import export_talkers
from .redguard_script import title_case
from .redguard_treble import load_treble
from .redguard_movement import export_movement
from .redguard_pathgrid import export_pathgrids
from .redguard_trade import export_trade
from .redguard_water import dry_model
from .redguard_world import Site, export_world, ref_lines

#: A FormID written in an id's key: its master byte, then the record's own six digits.
FORM_ID = re.compile(r'\b[0-9A-F]{2}([0-9A-F]{6})\b')
#: MPOB kind of a local light, which carries its own radius and signed color.
LOCAL_LIGHT = 6
#: Light colors round to this step, so lights share LIGH records.
COLOR_STEP = 32
#: A placed light's radius: this share of Redguard's range, clamped and rounded (Skyrim's are bright to the edge).
RADIUS_SHARE, MIN_RADIUS, MAX_RADIUS, RADIUS_STEP = 2 / 3, 256, 1024, 64
#: Farthest from the origin on x or y anything indoors is placed (Skyrim moves references past 30,000).
INTERIOR_REACH = 28000
#: Interiors move to the origin by whole multiples of this.
CENTER_STEP = 256
#: A placement farther than this from the scene's median is parked off the map and left out of its middle.
PARKED = 20000


class RedguardExport:
    """The records of one export run, the models and lights already made, and FormID minting."""

    def __init__(self, library: RedguardLibrary, assets: Path, masters: list = (), oblivion: dict = None):
        """Collect into `assets` (the `_generated` folder) for a plugin with `masters`; `oblivion`: its records' FormIDs."""
        self.library = library
        self.out = defaultdict(list)
        self.taken, self.derived = set(), {}
        self.meshes = assets / 'meshes'
        self.textures = TextureWriter(library, assets / 'textures')
        self.statics, self.stat_meshes, self.lights, self.mesh_paths = {}, {}, {}, {}
        self.missing = set()
        self.table = load_table()
        self.grassy = frozenset()
        self.clothes, self.footings = {}, {}
        self.terrain = frozenset()
        self.masters, self.oblivion = list(masters), oblivion or {}
        self.music = None
        self.overhaul = OverhaulPlugin(self)

    def form_id(self, key: str) -> str:
        """The FormID minted from an authored key; own FormIDs in it count without their master byte."""
        key = FORM_ID.sub(lambda m: f'00{m[1]}' if m[0] in self.taken else m[0], key)
        return derive_unique(key, len(self.masters), self.taken, self.derived)

    def static_for(self, scene: str, palette: str, name: str, script: str = ''):
        """The STAT FormID for a model drawn through `palette`, writing its NIF once; None if absent.

        An actor's body rests in the pose its `script` idles in. See: docs/commentary/tes4_export_redguard.md#idle-pose
        """
        key = (palette.upper(), name.upper())
        if key not in self.statics:
            model = self.library.model(scene, name)
            drawn = dry_model(model) if model and scene in self.terrain else model
            if drawn and script and name.upper() not in {*self.table['waves'], *PERFORMERS}:
                drawn = idle_pose(self.library, scene, script, drawn)
            self.statics[key] = drawn and self.add_static(drawn, palette, name)
            if model is None:
                self.missing.add(name.upper())
        return self.statics[key]

    def write_mesh(self, rel: str, data: bytes) -> str:
        """Write NIF `data` at `rel` below `meshes\\`; the path of identical bytes already written instead, if any."""
        digest = hashlib.sha256(data).digest()
        if digest not in self.mesh_paths:
            path = self.meshes / rel.replace('\\', '/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.mesh_paths[digest] = rel
        return self.mesh_paths[digest]

    def add_static(self, model, palette: str, name: str, collide: bool = True) -> str:
        """Write the model's NIF (with no collision unless `collide`) and its STAT record."""
        if name.upper() in self.footings:
            model = sunk(model, self.footings[name.upper()])
        data = self.mesh_bytes(model, palette, name.upper(), collide)
        rel = self.write_mesh(f'{palette.lower()}\\{name.lower()}.nif', data)
        if name.upper() in PERFORMERS:
            mesh = self.meshes / rel.replace(chr(92), '/')
            mesh.with_name(f'x{mesh.stem}.kf').write_bytes(data)
        return self.static_record(palette, name, rel)

    def mesh_bytes(self, model, palette: str, name: str, collide: bool) -> bytes:
        """The model's NIF: one that moves by itself (`waves`: first frame, last frame and turns each lasts, run by run)
        shows those frames in turn, and a performer has the clips of its script."""
        if name in self.table['waves']:
            shown = [k for first, last, turns in self.table['waves'][name] for k in range(first, last + 1) for _ in range(turns)]
            return waving_nif(model, shown, palette, self.textures, collide)
        if name in PERFORMERS:
            return performing_nif(model, clips(self.library, *PERFORMERS[name]), palette, self.textures, collide)
        return model_nif(model, palette, self.textures, collide, living_only() if name in self.table['pierces'] else None)

    def static_record(self, palette: str, name: str, rel: str) -> str:
        """Write the STAT of the mesh `rel`; its FormID."""
        form_id = self.form_id(f'stat:{palette}:{name}')
        self.stat_meshes[form_id] = rel
        self.out['STAT'].append((form_id, [f'EditorID={editor_id("RG", palette, name)}',
                                           f'Model.MODL={escape_value(rel)}']))
        return form_id

    def light_for(self, rgb: tuple, radius: int, fade: float = 1.0, flags: int = 0) -> str:
        """The LIGH FormID for a color (0..255 each), radius, fade and TES4 flags, made once."""
        key = (rgb, radius, fade, flags)
        if key not in self.lights:
            hex_rgb = '%02X%02X%02X' % rgb
            own = '' if (fade, flags) == (1.0, 0) else f':{fade:g}:{flags}'
            form_id = self.form_id(f'ligh:{hex_rgb}:{radius}:0{own}')
            edid = f'RGLight{hex_rgb}R{radius}' + (f'F{round(fade * 100)}L{flags}' if own else '')
            self.out['LIGH'].append((form_id, light_lines(edid, rgb, radius, fade, flags)))
            self.lights[key] = form_id
        return self.lights[key]


def editor_id(*parts: str) -> str:
    """An EditorID from parts, keeping letters, digits and underscores."""
    return re.sub(r'[^A-Za-z0-9_]', '', '_'.join(p for p in parts if p))


def light_lines(edid: str, rgb: tuple, radius: int, fade: float = 1.0, flags: int = 0) -> list:
    """A placed light's LIGH keys: never carried, so no time, value or weight."""
    return [f'EditorID={edid}', 'DATA.Time=-1', f'DATA.Radius={radius}',
            f'DATA.Color.R={rgb[0]}', f'DATA.Color.G={rgb[1]}', f'DATA.Color.B={rgb[2]}',
            f'DATA.Flags={flags}', 'DATA.FalloffExponent=1.0',
            'DATA.FOV=90.0', 'DATA.Value=0', 'DATA.Weight=0.0', f'FNAM.Fade={fade}']


def adding_light(color: tuple, reach: int):
    """(rgb, radius) of a signed Redguard light's adding part; None when it only darkens.

    See: docs/commentary/tes4_export_redguard.md#lights
    """
    rgb = tuple(min((max(c, 0) + COLOR_STEP // 2) // COLOR_STEP * COLOR_STEP, 255) for c in color)
    radius = min(max(int(reach * RADIUS_SHARE), MIN_RADIUS), MAX_RADIUS)
    return (rgb, (radius + RADIUS_STEP // 2 - 1) // RADIUS_STEP * RADIUS_STEP) if any(rgb) else None


def interior_offset(data) -> tuple:
    """The move that puts the middle of an indoor scene at Skyrim's origin (TamrielMerge's CentreInteriors).

    See: docs/commentary/tes4_export_redguard.md#interior-origin
    """
    pts = [to_skyrim_point(o.position) for o in data.statics + data.objects]
    if not pts:
        return (0.0, 0.0, 0.0)
    mx, my = (sorted(p[k] for p in pts)[len(pts) // 2] for k in (0, 1))
    body = [p for p in pts if abs(p[0] - mx) < PARKED and abs(p[1] - my) < PARKED]
    cx, cy = ((min(p[k] for p in body) + max(p[k] for p in body)) / 2 for k in (0, 1))
    return (-round(cx / CENTER_STEP) * CENTER_STEP, -round(cy / CENTER_STEP) * CENTER_STEP, 0.0)


def _rgb(text: str):
    """The first three numbers of a WORLD.INI color (`36,36,36`), clamped to 0..255; None if absent."""
    values = [int(v) for v in re.findall(r'-?\d+', text or '')][:3]
    return tuple(min(max(v, 0), 255) for v in values) if len(values) == 3 else None


def cell_lines(scene: str, settings: dict, music: str = None) -> list:
    """An interior cell's keys: its `music` type, and its lighting from WORLD.INI's ambient, sun and fog colors."""
    lines = [f'EditorID=RG{scene}', f'FULL={escape_value(title_case(scene))}', 'DATA.Flags=1']
    for key, ini in (('Ambient', 'ambientrgb'), ('Directional', 'sunrgb'), ('Fog', 'fogrgb')):
        rgb = _rgb(settings.get(ini))
        if rgb:
            lines.extend(f'XCLL.{key}{c}={v}' for c, v in zip('RGB', rgb))
    return lines + interior_lines(scene) + ([f'XCMO.Music={music}'] if music else [])


def export_interior(run: RedguardExport, scene: str, settings: dict) -> Site:
    """One indoor scene: its cell, centered on the origin, and everything it places; the Site it went into."""
    form_id = run.form_id(f'cell:{scene}')
    run.out['CELL'].append((form_id, cell_lines(scene, settings, run.music.for_scene(scene, settings))))
    site = Site(lambda _p: form_id, interior_offset(run.library.scene(scene)), INTERIOR_REACH)
    place_scene(run, scene, site)
    return site


def place_scene(run: RedguardExport, scene: str, site: Site) -> None:
    """Every placed model and light of a scene, as references in `site`."""
    data = run.library.scene(scene)
    palette = run.library.scene_palette(scene)
    bodies = body_models(run, scene)
    lights = []
    for kind, placed in (('mpso', data.statics), ('mpob', data.objects)):
        for index, item in enumerate(placed):
            model = without_bodies(run.table, body_model(item, bodies))
            script = item.script.upper() if model.model != item.model else ''
            _place_model(run, scene, palette, site, f'{scene}:{kind}:{index}', model, script)
            if kind == 'mpob':
                make_bouncer(run, scene, f'{scene}:{kind}:{index}', model)
            if kind == 'mpob' and item.kind == LOCAL_LIGHT:
                _, radius, *color = item.light
                lights.append((f'{scene}:mpob-light:{index}', color, radius, item.position))
    place_shelves(run, scene, palette, site)
    lights += [(f'{scene}:mpsl:{index}', color, radius, position)
               for index, (color, position, radius) in enumerate(data.lights)]
    if scene in RELIT:
        place_lights(run, scene, site, lights)
        place_flames(run, scene, site)
        return
    for light in lights:
        _place_light(run, site, *light)


def body_models(run: RedguardExport, scene: str) -> dict:
    """{script (upper): RAAN body} of the scene's actors the people table does not place.
    See: docs/commentary/tes4_export_redguard.md#creatures"""
    table = run.table
    actors = scene_actors(run.library.files.read(f'maps/{scene}.RGM'), run.library.scene(scene).sections)
    return {script: actor.body for script, actor in actors.items() if actor.body and not listed(table, script)}


def body_model(item, bodies: dict):
    """An actor the people table does not place as a prop of its body; any other object as it is."""
    body = bodies.get(item.script.upper()) if item.kind == ACTOR_KIND and not item.model else None
    return replace(item, model=f'{body}.3DC') if body else item


def _place_model(run: RedguardExport, scene: str, palette: str, site: Site, key: str, item, script: str) -> None:
    """A placed static or object, as a reference to its model's STAT; `script` names the actor whose body it is, if any."""
    name = item.model.split('.')[0]
    if scene in RELIT and burns(run.library.scene(scene), item):
        base = lit_static(run, scene, palette)
    else:
        base = name and run.static_for(scene, palette, name, script)
    if base:
        run.out['REFR'].append((run.form_id(key), ref_lines(base, site, item.position, item.rotation)))


def _place_light(run: RedguardExport, site: Site, key: str, color, radius: int, position: tuple) -> None:
    """A signed light's adding part as a placed light; nothing when it only darkens."""
    found = adding_light(tuple(color), radius)
    if found:
        run.out['REFR'].append((run.form_id(f'{key}:0'), ref_lines(run.light_for(*found), site, position)))


def scenes_by_kind(library: RedguardLibrary) -> tuple:
    """({indoor scene: settings}, {terrain scene: its lowest map entry}), each scene by its lowest map id."""
    by_scene = defaultdict(list)
    for entry in sorted(library.world_ini.maps.values(), key=lambda m: m.map_id):
        by_scene[entry.scene].append(entry)
    worlds = {scene: next(e for e in entries if e.world) for scene, entries in by_scene.items()
              if any(e.world for e in entries)}
    return {s: e[0].settings for s, e in by_scene.items() if s not in worlds}, worlds


def _export_goods(run, people, dialogue, attach, voices: dict) -> None:
    """The added items, the shops' stock, what there is to search, use and sleep in, and the talk of it (`voices`)."""
    export_additions(run)
    export_reagents(run)
    export_armory(run)
    export_armor(run)
    export_merchants(run, people, dialogue)
    export_containers(run)
    export_chests(run, attach, dialogue)
    export_stations(run)
    export_crime(run, dialogue, voices)
    export_shouts(run, people)
    export_inn(run, people, inn_lines(), voices)
    export_trade(run, people, dialogue, shop_lines(), voices)
    export_hideout(run, people, greeting_lines(), voices)
    export_furniture(run)
    export_seats(run, people)
    export_act_clips(run)
    export_clutter(run, attach.replaced)


def _export_speakers(run, sites: dict):
    """The people, and the things that talk among them."""
    people = export_people(run, sites)
    export_talkers(run, people, sites)
    return people


def _write_run(run, island: Site, scripts, out_dir: str) -> dict:
    """Write the run's records, scripts and header to `out_dir`, and the overhaul's plugin below it; the record counts."""
    renew_references(run)
    export_scenery(run, island)
    counts = write_export(run.out, out_dir)
    write_sources(scripts, out_dir)
    run.overhaul.write(out_dir, REDGUARD_NAME)
    write_header(out_dir, run.masters, sum(counts.values()), 'The Elder Scrolls Adventures: Redguard', 1, REDGUARD_SOURCE)
    return counts


def _open_run(files, config: dict, export_dir: str, assets: Path) -> RedguardExport:
    """A new export run over `files`, with its music read from the play disc."""
    run = RedguardExport(RedguardLibrary(files, load_treble(config, record_dir(export_dir, REDGUARD_NAME))),
                         assets, *open_oblivion(config, export_dir))
    run.music = PlaceMusic(run, config[SOURCE_KEY], assets)
    return run


def _open_source(source: str):
    """Redguard's files at `source`; None, with the reason printed, when there is no game there to export."""
    if not source or not Path(source).exists():
        print(f'[{REDGUARD_NAME}] ERROR: set "{SOURCE_KEY}" in conversion_config.json to the Redguard '
              f'install folder or install disc (.cue); got {source!r}')
        return None
    files = open_redguard(source)
    if art_folder(files) is None:
        print(f'[{REDGUARD_NAME}] ERROR: {source} has no models: neither a {ART} nor an {FX_ART} folder with .ROB files')
        files.close()
        return None
    return files


def run_redguard_export(export_dir: str, config: dict) -> bool:
    """Export Redguard from `config[SOURCE_KEY]`; False (with the reason printed) on failure."""
    source = _open_source(config.get(SOURCE_KEY))
    if source is None:
        return False
    assets = asset_root(export_dir, REDGUARD_NAME) / GENERATED
    shutil.rmtree(assets, ignore_errors=True)
    with source as files:
        run = _open_run(files, config, export_dir, assets)
        interiors, worlds = scenes_by_kind(run.library)
        drop_old_law(run.library, [*interiors, *worlds])
        run.table['doubles'] |= person_doubles(run.table, [scene_actors(run.library.files.read(f'maps/{s}.RGM'),
                                                                    run.library.scene(s).sections)
                                                       for s in [*interiors, *worlds]])
        sites = {scene: export_interior(run, scene, settings) for scene, settings in interiors.items()}
        grounds = write_clear_grass(assets)
        run.grassy = grassy_tiles(grounds)
        run.terrain = frozenset(worlds)
        for scene, entry in worlds.items():
            sites[scene] = export_world(run, scene, entry, export_climate(run, scene))
            run.footings.update(footings(run.library, scene, sites[scene].land))
            place_scene(run, scene, sites[scene])
        plant_grass(run, grounds)
        write_table(assets, run.footings)
        export_doors(run, sites)
        export_movement(run, sites, run.form_id(f'qust:{SCRIPTS_QUEST}'))
        people = _export_speakers(run, sites)
        dialogue = export_dialogue(run, people, sites)
        scripts = export_scripts(run, people, dialogue, sites)
        attach = attach_scripts(scripts)
        _export_goods(run, people, dialogue, attach,
                      line_voices(run.library, config, record_dir(export_dir, REDGUARD_NAME)))
        export_pathgrids(run, sites)
        out = record_dir(export_dir, REDGUARD_NAME)
        write_dialogue(dialogue, HerLines(run, people.nouns, config, out), remarks(run, people, scripts.items), out)
    counts = _write_run(run, sites['ISLAND'], scripts, str(out))
    print(f'[{REDGUARD_NAME}] Exported {counts}; models missing: {sorted(run.missing) or "none"}')
    return True
