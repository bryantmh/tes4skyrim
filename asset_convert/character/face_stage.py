"""The faces step: a prebuilt head for every converted NPC whose source record carries FaceGen coefficients.

Runs after the import: the finished plugin says which head parts, texture set,
hair color and skin tint each NPC has, the export says its face.

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

import struct
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path, PureWindowsPath

import numpy as np

from asset_convert.character import face_bake, face_paint, face_range, race_parts
from asset_convert.character.face_heads import converted_mesh, has_face, head_transfer, ships, target_head, uv_box, worn_shapes
from asset_convert.character.face_stage_falloutnv import resolved_people
from asset_convert.character.facegen_ctl import load_age_axis
from asset_convert.character.facegen_shape import HeadTransfer
from asset_convert.character.hair_plan import ENDS, iter_records
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import find_skyrim_data
from asset_convert.texture.texture_prune import texture_refs_in
from core.plugin_masters import master_dirs, masters_from_export_header
from core.worker_budget import free_memory_mb, memory_workers, worker_count
from output_layout import paths
from tes5_import.base.tes5_reader import masters, records, zstr
from tes5_import.record_types.world_falloutnv import is_fallout_export_dir

MODES = 80
_FACE_DIR = 'actors/character/facegendata'
_FEMALE = 1

#: The head morph that thins the neck, applied in full at weight 0.
_THIN_MORPH = 'skinnymorph'

#: FaceGen texture coefficients in an FGTS.
_TONES = 50

#: The eyes the older engines give a face whose record names none.
_PLAIN_EYES = 'characters/eyes/eyedefault.dds'

#: Skyrim races whose heads keep their own skin: no source face fits them.
_BEASTS = ('khajiit', 'argonian', 'orc')


# ---------------------------------------------------------------------------
# The source game's faces (export text)
# ---------------------------------------------------------------------------

def _vector(rec: dict, prefix: str = ''):
    """The (80,) shape coefficients of a record, or None."""
    raw = bytes.fromhex(rec.get(prefix + 'FGGS') or '') + bytes.fromhex(rec.get(prefix + 'FGGA') or '')
    return np.frombuffer(raw, '<f4').astype(np.float64) if len(raw) == MODES * 4 else None


def _tone(rec: dict, prefix: str = '') -> np.ndarray:
    """The (50,) texture coefficients of a record, zero without any."""
    raw = bytes.fromhex(rec.get(prefix + 'FGTS') or '')
    return np.frombuffer(raw, '<f4').astype(np.float64) if len(raw) == _TONES * 4 else np.zeros(_TONES)


def slashed(path: str) -> str:
    """An export text path with forward slashes."""
    return path.replace('\\\\', '/').replace('\\', '/')


def _low(text: str) -> int:
    """The low 24 bits of an export FormID."""
    return int(text or '0', 16) & 0x00FFFFFF


def source_races(dirs: list) -> dict:
    """{race id: {'heads': (male, female), 'means': (male, female), 'paired'}} over export `dirs`, later winning."""
    found = {}
    for folder in dirs:
        for rec in iter_records(str(Path(folder) / 'RACE.txt')):
            mean, female = _vector(rec), _vector(rec, 'Female.')
            shared = rec.get('FacePart[0].Model')
            heads = tuple(slashed(shared or rec.get(k) or '')
                          for k in ('MalePart[0].Model', 'FemalePart[0].Model'))
            if mean is not None and all(heads):
                faces = tuple(slashed(shared and rec.get('FacePart[0].Texture') or rec.get(k) or '')
                              for k in ('MalePart[0].Texture', 'FemalePart[0].Texture'))
                tone = _tone(rec)
                found[_low(rec['FormID'])] = {'heads': heads, 'means': (mean, mean if female is None else female),
                                              'paired': female is not None, 'dir': str(folder), 'faces': faces,
                                              'ball': slashed(rec.get('FacePart[7].Model') or rec.get('MalePart[6].Model') or ''),
                                              'ears': tuple(slashed(rec.get(f'FacePart[{i}].Model') or '') for i in (1, 2)),
                                              'tones': (tone, tone if female is None else _tone(rec, 'Female.'))}
    return found


def _wardrobe(dirs: list) -> tuple:
    """Over export `dirs`: ({eye id: texture}, {hair id: (model, texture)}, {head part id: (lowercase EditorID, model)},
    {race id: [such a pair for each part it wears]})."""
    eyes, hairs, parts, races = {}, {}, {}, {}
    for folder in dirs:
        read = lambda name: ((_low(rec['FormID']), rec) for rec in iter_records(str(Path(folder) / name)))
        eyes.update({fid: slashed(rec.get('ICON') or '') for fid, rec in read('EYES.txt')})
        hairs.update({fid: (slashed(rec.get('Model.MODL') or ''), slashed(rec.get('ICON') or '')) for fid, rec in read('HAIR.txt')})
        parts.update({fid: (rec.get('EditorID', '').lower(), slashed(rec.get('Model.MODL') or '')) for fid, rec in read('HDPT.txt')})
        races.update({race: [(part.edid.lower(), part.model) for part in worn]
                      for race, worn in race_parts.worn_parts(folder).items()})
    return eyes, hairs, parts, races


def _worn(rec: dict, wardrobe: tuple) -> dict:
    """What an NPC wears on its head: 'eyes' texture, hair 'length' and texture 'strands', 'parts' {HAIR or lowercase EditorID: model}."""
    eyes, hairs, parts, races = wardrobe
    own = dict(parts[_low(v)] for k, v in rec.items() if k.startswith('HeadPart[') and _low(v) in parts)
    own.update(races.get(_low(rec.get('RNAM.Race')), ()))
    own[face_bake.HAIR], strands = hairs.get(_low(rec.get('HNAM.Hair')), ('', ''))
    return {'strands': strands, 'eyes': eyes.get(_low(rec.get('ENAM.Eyes'))) or _PLAIN_EYES, 'length': float(rec.get('LNAM.HairLength') or 0), 'parts': own}


def _people(export_dir, races: dict, wardrobe: tuple = ({}, {}, {}, {})) -> list:
    """[(NPC (owning plugin, low id), race entry, female, shape, tone, worn)] of one export; the plugin itself is ''."""
    load, out = [*map(str.lower, masters_from_export_header(str(export_dir))), ''], []
    fallout = is_fallout_export_dir(str(export_dir))
    for rec in resolved_people(export_dir) if fallout else iter_records(str(Path(export_dir) / 'NPC_.txt')):
        own, race, fid = _vector(rec), races.get(_low(rec.get('RNAM.Race'))), int(rec['FormID'], 16)
        if own is not None and race is not None:
            owner = load[min(fid >> 24, len(load) - 1)]
            female = int(rec.get('ACBS.Flags') or 0) & _FEMALE
            out.append(((owner, fid & 0x00FFFFFF), race, female, own, race['tones'][female] + _tone(rec), _worn(rec, wardrobe)))
    return out


def source_faces(export_dir) -> dict:
    """{(owning plugin, low id): (race entry, female, shape to carry, texture coefficients, age, worn)} of a plugin's NPCs.

    Fallout's face is race plus NPC. Oblivion's races are caricatures, so there an NPC carries only what
    sets it apart from its race and gender's average over the plugin and its masters.
    """
    masters_first = master_dirs(export_dir)
    races = source_races([*masters_first, export_dir])
    people, groups = _people(export_dir, races, _wardrobe([*masters_first, export_dir])), {}
    crowd = [] if all(race['paired'] for race in races.values()) else [p for d in masters_first for p in _people(d, races)]
    for _npc, race, female, own, *_rest in [*crowd, *people]:
        groups.setdefault((id(race), female), []).append(own)
    average = {k: np.mean(v, axis=0) for k, v in groups.items()}
    weights, youngest = load_age_axis([*masters_first, export_dir]) or (np.zeros(50), -1.0)
    out = {}
    for npc, race, female, own, tone, worn in people:
        whole = own + race['means'][female]
        out[npc] = race, female, (whole, own - average[id(race), female]), tone, youngest + weights @ whole[:len(weights)], worn
    return out


# ---------------------------------------------------------------------------
# The finished plugin
# ---------------------------------------------------------------------------

class Converted:
    """The records a bake reads from a converted plugin and everything it loads, keyed (plugin name, low id)."""

    def __init__(self, plugin: Path, export_root: str, out_root: str):
        """Read the plugin and its masters; `folders` is where each converted one's output is."""
        self.parts, self.races, self.colors, self.sets, self.people = {}, {}, {}, {}, {}
        self.name = plugin.name
        raw = plugin.read_bytes()
        self.masters, self.folders = masters(raw), [str(plugin.parent)]
        for master in self.masters:
            path = Path(paths(master, export_root, out_root).esm)
            if path.is_file():
                self.folders.append(str(path.parent))
            else:
                path = Path(find_skyrim_data()) / master
            data = path.read_bytes()
            self._read(master, masters(data), data)
        self._read(plugin.name, self.masters, raw, people=True)

    def _read(self, name: str, needs: list, raw: bytes, people: bool = False) -> None:
        """Index one plugin's head parts, races, hair colors and texture sets, and its NPCs with `people`."""
        load = [*needs, name]
        key = lambda fid: (load[min(fid >> 24, len(load) - 1)].lower(), fid & 0x00FFFFFF)
        tables = {b'HDPT': self.parts, b'RACE': self.races, b'CLFM': self.colors, b'TXST': self.sets}
        if people:
            tables[b'NPC_'] = self.people
        for rec in records(raw, *tables):
            tables[rec.sig][key(rec.form_id)] = [(tag, key(struct.unpack('<I', d)[0]) if tag in _LINKS[rec.sig]
                                                  and len(d) == 4 else d) for tag, d in rec.subs()]


#: Subrecords holding a FormID, per record type, resolved to (plugin, id) as they are read.
_LINKS = {b'HDPT': {b'HNAM', b'TNAM'}, b'RACE': {b'HEAD', b'DFTM', b'DFTF'}, b'CLFM': set(), b'TXST': set(),
          b'NPC_': {b'RNAM', b'PNAM', b'HCLF', b'FTST'}}


def _all(subs: list, tag: bytes) -> list:
    """Every value of `tag` in a record."""
    return [d for t, d in subs if t == tag]


def _one(subs: list, tag: bytes):
    """The first value of `tag`, or None."""
    return next((d for t, d in subs if t == tag), None)


def _number(data: bytes) -> int:
    """A 4-byte unsigned field."""
    return struct.unpack('<I', data)[0]


def _race_parts(subs: list, female: int) -> list:
    """The race's default head parts for a gender: HEAD entries of its NAM0 blocks."""
    out, inside, gender = [], False, None
    for tag, data in subs:
        inside = inside or tag == b'NAM0'
        if tag in (b'MNAM', b'FNAM'):
            gender = int(tag == b'FNAM')
        elif tag == b'HEAD' and inside and gender == female:
            out.append(data)
    return out


def head_parts(world: Converted, npc: list, race: list, female: int) -> list:
    """The NPC's drawn head part records: its own, the race's default for each type it lacks, and their extra parts."""
    chosen, queue = {}, _all(npc, b'PNAM') + _race_parts(race, female)
    for key in queue:
        part = world.parts.get(key)
        if part:
            chosen.setdefault(_number(_one(part, b'PNAM')), part)
    drawn = [part for part in chosen.values() if _one(part, b'MODL')]
    out = list(drawn)
    for part in drawn:
        out += [world.parts[k] for k in _all(part, b'HNAM') if k in world.parts and _one(world.parts[k], b'MODL')]
    return out


# ---------------------------------------------------------------------------
# Baking (worker process)
# ---------------------------------------------------------------------------

def _race_morph(job: dict):
    """What the race morph of the job's head adds to each vertex; 0 without one."""
    file = next(part[3] for part in job['parts'] if part[1] == face_bake.HEAD)
    morph = target_head(file, job['out']).moved.get(job['race']) if file else None
    return 0.0 if morph is None else morph


def head_offsets(transfer: HeadTransfer, job: dict) -> np.ndarray:
    """The face's own shape, plus the neck thinned to the NPC's weight as the game does for the body.

    See: docs/commentary/asset_convert_facegen.md#neck-weight
    """
    thin = transfer.target.moved.get(_THIN_MORPH)
    shape = transfer.whole(job['face'], _race_morph(job)) if job['whole'] else transfer.offsets(job['face'])
    reach = 1 - transfer.strength if job['whole'] else 1.0
    return shape if thin is None else shape + thin * reach * (1.0 - job['weight'] / 100.0)


def _stands(job: dict, transfer: HeadTransfer, edid: str, kind: int, moved: np.ndarray) -> list:
    """[(UVs, vertices)] where the source face wears a part; on a head that keeps its own skin, moved as that skin is."""
    model = job['worn'].get(kind if kind == face_bake.HAIR else edid.removesuffix(ENDS).lower())
    if not model:
        return []
    shapes = worn_shapes(job['source'][0], model, job['face'] * job['whole'], job['length'], job['source'][1:3])
    if job['whole']:
        return [(uvs, transfer.stood(verts)) for uvs, verts in shapes]
    return [(uvs, transfer.seated(verts, moved)) for uvs, verts in shapes]


def _held(job: dict, transfer: HeadTransfer) -> tuple:
    """(the head's offsets held to Skyrim's range, and as the source's face has them, which its parts are worn on)."""
    first = head_offsets(transfer, job)
    return face_range.held(transfer, first, job['source'][2], _race_morph(job)) if job['whole'] else first, first


def _layers(parts: list) -> list:
    """[(part, `Part.ends`)]: a hair or beard whose extra part repeats its mesh is drawn as two.

    See: docs/commentary/asset_convert_facegen.md#hair-layers
    """
    extra = {part[2] for part in parts if part[1] == face_bake.EXTRA}
    twice = {part[2]: part[1] for part in parts if part[1] in (face_bake.HAIR, face_bake.BEARD) and part[2] in extra}
    return [((part[0], twice[part[2]], *part[2:]), part[1] == face_bake.EXTRA) if part[2] in twice else (part, None) for part in parts]


def _bake(job: dict) -> tuple:
    """(NPC id, FaceGeom bytes, FaceTint bytes), or (NPC id, reason, None) when it cannot be built."""
    transfer = head_transfer(*job['source'])
    if transfer is None:
        return job['id'], 'no FaceGen face in ' + job['source'][1], None
    parts, (moved, first) = [], _held(job, transfer)
    under = transfer.target.verts + first, transfer.target.faces, moved - first
    for (edid, kind, model, race_tri, textures), ends in _layers(job['parts']):
        mesh = converted_mesh(model, job['out'])
        if kind == face_bake.HEAD and job['skin']:
            textures = {**textures, **job['skin'].textures()}
        if kind == face_bake.EYES and job['eyes']:
            textures = {**textures, face_paint.DIFFUSE: job['eyes'].stem + '.dds'}
        if kind == face_bake.HAIR:
            textures = {**textures, **face_paint.hair_textures(job['strands'], job['out'])}
        if mesh:
            morph = target_head(race_tri, job['out']).moved.get(job['race']) if race_tri else None
            stands = face_range.followed(_stands(job, transfer, edid, kind, first), *under)
            parts.append(face_bake.Part(edid, kind, mesh, morph, textures, stands, ends))
    look = face_bake.Look(job['tint'], job['hair'], *((transfer.own, job['painted']) if job['whole'] else ()))
    nif = face_bake.bake_head('%08X.NIF' % job['id'][1], parts, moved, look)
    tint = face_paint.face_tint(job['skin'], job['tone'], job['body']) if job['skin'] else face_bake.flat_tint(job['body'])
    return job['id'], nif, tint


# ---------------------------------------------------------------------------
# The step
# ---------------------------------------------------------------------------

#: TXST field -> mesh texture slot, for a head (diffuse, normal, skin, detail, specular) and for every other part.
_HEAD_SLOTS = {b'TX00': 0, b'TX01': 1, b'TX03': 2, b'TX04': 3, b'TX07': 7}
_PART_SLOTS = {b'TX00': 0, b'TX01': 1, b'TX02': 5, b'TX05': 4}


def _textures(world: Converted, sets: tuple, slots: dict) -> dict:
    """{texture slot: path} of the first of the texture `sets` that exists."""
    found = next((world.sets[key] for key in sets if key in world.sets), ())
    return {slots[tag]: zstr(d) for tag, d in found if tag in slots and zstr(d)}


def _part_job(world: Converted, part: list, skins: tuple) -> tuple:
    """(EditorID, type, model, race morph file, textures) of a head part; a head tries the texture sets `skins` first."""
    kinds = list(map(_number, _all(part, b'NAM0')))
    files = dict(zip(kinds, map(zstr, _all(part, b'NAM1'))))
    kind = _number(_one(part, b'PNAM'))
    own = (_one(part, b'TNAM'),)
    textures = (_textures(world, skins + own, _HEAD_SLOTS) if kind == face_bake.HEAD
                else _textures(world, own, _PART_SLOTS))
    return zstr(_one(part, b'EDID')), kind, zstr(_one(part, b'MODL')), files.get(0), textures


def _skin(entry: dict, female: int, age: float, head: tuple, part: tuple, race: str):
    """The `face_paint.Skin` a face of `race` shows on `head` (`head_transfer`'s arguments); None on a beast, without a texture or without a face."""
    texture = entry['faces'][female]
    if (any(name in race for name in _BEASTS) or not texture or not ships(entry['dir'], 'textures', texture)
            or not has_face(*head[:3])):
        return None
    shown = {**face_bake.head_textures(converted_mesh(part[2], head[4])), **part[4]}
    decade = int(min(max(age, -1), 100) // 10)
    return face_paint.Skin(head, texture.lower(), decade, *(shown.get(slot, '') for slot in (face_paint.DIFFUSE, face_paint.NORMAL, face_paint.SPECULAR)))


def _job(world: Converted, who: tuple, face: tuple, out: str):
    """One NPC's bake job, or None when the converted record has no usable head."""
    owner, fid = who[0] or world.name.lower(), who[1]
    npc = world.people.get((owner, fid))
    race = world.races.get(_one(npc, b'RNAM')) if npc else None
    qnam = _one(npc, b'QNAM') if npc else None
    if not race or not qnam:
        return None
    entry, female, coefficients, tone, age, wears = face
    parts = head_parts(world, npc, race, female)
    head = next((p for p in parts if _number(_one(p, b'PNAM')) == face_bake.HEAD), None)
    morphs = dict(zip(map(_number, _all(head or [], b'NAM0')), map(zstr, _all(head or [], b'NAM1'))))
    if not morphs.get(1):
        return None
    hair = world.colors.get(_one(npc, b'HCLF'))
    skins = (_one(npc, b'FTST'), _one(race, b'DFTF' if female else b'DFTM'))
    source = entry['dir'], entry['heads'][female], female, morphs[1], out, entry['ears'][female]
    jobs = [_part_job(world, p, skins) for p in parts]
    skin = _skin(entry, female, age, source, next(p for p in jobs if p[1] == face_bake.HEAD), zstr(_one(race, b'EDID')).lower())
    eye = next((face_bake.head_textures(converted_mesh(p[2], out)).get(face_paint.DIFFUSE) for p in jobs if p[1] == face_bake.EYES), None)
    eyes = face_paint.Eyes(entry['dir'], wears['eyes'], entry['paired'], entry['ball'], eye) if skin and eye and uv_box(entry['dir'], entry['ball']) else None
    return {'id': who, 'eyes': eyes, 'worn': wears['parts'], 'length': wears['length'], 'strands': wears['strands'], 'source': source, 'out': out, 'skin': skin, 'whole': bool(skin),
            'painted': () if entry['paired'] else (face_bake.BROWS,),
            'face': coefficients[not skin], 'race': zstr(_one(race, b'EDID')).lower(),
            'weight': struct.unpack('<f', _one(npc, b'NAM7'))[0],
            'parts': jobs, 'tone': tone,
            'hair': tuple(c / 255.0 for c in _one(hair, b'CNAM')[:3]) if hair else None,
            'body': tuple(255.0 * v for v in struct.unpack('<3f', qnam)),
            'tint': 'data\\Textures\\Actors\\Character\\FaceGenData\\FaceTint\\%s\\%08X.dds' % (owner, fid)}


def _toned(jobs: list) -> list:
    """The jobs, each skin given the usual tone of all the faces that wear it, so every one's own tint has room."""
    tones = {}
    for job in jobs:
        tones.setdefault(job['skin'], []).append((job['tone'], job['body']))
    mean = lambda found: tuple(np.mean(found, axis=0).round(2).tolist())
    usual = {skin: skin and replace(skin, tone=mean([t for t, _b in found]), body=mean([b for _t, b in found]))
             for skin, found in tones.items()}
    return [{**job, 'skin': usual[job['skin']]} for job in jobs]


#: MB the faces' workers may always hold together (the import's own peak is higher), and what one needs.
_POOL_MB, _SKIN_MB, _FACE_MB = 3600, 480, 440

#: The share of the free memory they may hold when that is more. See: docs/commentary/asset_convert_facegen.md#face-memory
_POOL_SHARE = 1 / 4

#: Fewest skins worth splitting off a head's others. See: docs/commentary/asset_convert_facegen.md#face-speed
_SKINS_A_JOB = 4


def _workers(each: int) -> int:
    """How many workers of `each` MB the faces may use on this PC now."""
    return max(1, min(worker_count(), int(max(_POOL_MB, free_memory_mb() * _POOL_SHARE)) // each))


def _batch(work, jobs: list) -> list:
    """`work`'s results for a few jobs (worker process)."""
    return [work(job) for job in jobs]


def _results(work, jobs: list, share: int, each: int):
    """Yield `work`'s result for each job as it is done, `share` to a worker of `each` MB at a time; in this process
    when there are too few to be worth starting workers for (a job handed out alone is a long one).

    See: docs/commentary/asset_convert_facegen.md#face-memory
    """
    if len(jobs) < (2 if share == 1 else 4 * share):
        yield from map(work, jobs)
        return
    with ProcessPoolExecutor(memory_workers(min(_workers(each), len(jobs)), each)) as pool:
        for done in as_completed([pool.submit(_batch, work, jobs[i:i + share]) for i in range(0, len(jobs), share)]):
            yield from done.result()


def _run(work, jobs: list, share: int, each: int, what: str = ''):
    """`_results`, printing a `done/total` line of `what` about 50 times; the window times the step by it."""
    every = -(-len(jobs) // 50)
    for done, result in enumerate(_results(work, jobs, share, each), 1):
        yield result
        if what and (done % every == 0 or done == len(jobs)):
            print(f'  {done}/{len(jobs)} {what}', flush=True)


def _share_textures(jobs: list, dest: Path) -> set:
    """Write the skins and eyes the jobs share; their file names without extension."""
    heads, eyes = {}, sorted({job['eyes'] for job in jobs if job['eyes']}, key=str)
    for skin in sorted({job['skin'] for job in jobs if job['skin']}, key=str):
        heads.setdefault(skin.head, []).append(skin)
    total = sum(map(len, heads.values()))
    size = max(_SKINS_A_JOB, -(-total // _workers(_SKIN_MB)))
    groups = [group[i:i + size] for group in heads.values() for i in range(0, len(group), size)]
    skins = [(group, str(dest)) for group in sorted(groups, key=len, reverse=True)]
    if skins:
        print(f'  Painting {total} face skins...', flush=True)
    done = [*_run(face_paint.make_shared, skins, 1, _SKIN_MB, 'groups of face skins'),
            *_run(face_paint.make_eyes, [(eye, str(dest)) for eye in eyes], 8, _FACE_MB)]
    return {Path(stem).name for stems in done for stem in stems}


def prune_shared(dest: Path, made: set, baked: set) -> None:
    """Drop the shared textures under `dest` that no face there uses, and the older faces whose own is gone.

    Faces `baked` just now (paths under the FaceGeom folder) use those `made`; the rest are a sibling plugin's.
    See: docs/commentary/asset_convert_facegen.md#shared-by-siblings
    """
    output_files.forget(dest)
    folder, heads = dest / 'textures' / face_paint.shared_folder(), dest / 'meshes' / _FACE_DIR / 'facegeom'
    held, used = {name: _shared_name(name) for name in output_files.files_under(folder)}, set(made)
    for rel, src in output_files.files_under(heads, '.nif').items():
        if rel in baked:
            continue
        worn = {_shared_name(ref) for ref in _shared_refs(output_files.read_source(src))}
        if worn <= set(held.values()):
            used |= worn
            continue
        output_files.discard(heads / rel)
        output_files.discard(dest / 'textures' / _FACE_DIR / 'facetint' / (rel[:-4] + '.dds'))
    for name, stem in held.items():
        if stem not in used:
            output_files.discard(folder / name)


def _shared_refs(nif: bytes) -> list:
    """The shared face textures a baked head names."""
    paths = (ref.decode('latin-1').lower().replace(chr(92), '/') for ref in texture_refs_in(nif))
    return [path for path in paths if f'{face_paint.shared_folder()}/'.lower() in path]


def _shared_name(path: str) -> str:
    """The name a shared texture's color and normal map have in common, lowercase."""
    return PureWindowsPath(path.lower()).stem.removesuffix('_n')


def bake_faces(export_dir, plugin, out_root, export_root=None, dest=None, only=None) -> dict:
    """Bake every NPC of the converted `plugin` (or the ids in `only`) into `dest`; {'baked', 'skipped': {NPC: why}}."""
    plugin, dest = Path(plugin), Path(dest or Path(plugin).parent)
    world = Converted(plugin, str(export_root or Path(export_dir).parent), str(out_root))
    out = '|'.join(world.folders)
    faces = source_faces(export_dir)
    jobs = _toned([j for j in (_job(world, fid, face, out) for fid, face in faces.items()) if j])
    if only is not None:
        faces, jobs = {fid: f for fid, f in faces.items() if fid[1] in only}, [j for j in jobs if j['id'][1] in only]
    stats = {'baked': 0, 'skipped': {fid: 'no converted head' for fid in set(faces) - {j['id'] for j in jobs}}}
    made, baked = _share_textures(jobs, dest), set()
    print(f'  Baking {len(jobs)} faces...', flush=True)
    for fid, nif, tint in _run(_bake, sorted(jobs, key=lambda job: (str(job['skin']), job['id'])), 8, _FACE_MB, 'faces'):
        if tint is None:
            stats['skipped'][fid] = nif
            continue
        for kind, ext, data in (('meshes', 'facegeom', nif), ('textures', 'facetint', tint)):
            name = '%08x.%s' % (fid[1], 'nif' if kind == 'meshes' else 'dds')
            output_files.write_output(dest / kind / _FACE_DIR / ext / (fid[0] or plugin.name.lower()) / name, data)
        baked.add(output_files.rel_key(f'{fid[0] or plugin.name}/{fid[1]:08x}.nif'))
    stats['baked'] = len(baked)
    if only is None:
        prune_shared(dest, made, baked)
    return stats
