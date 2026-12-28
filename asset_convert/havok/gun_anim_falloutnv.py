"""FO3/FNV gun animations: the player's clips retargeted onto the Skyrim body.

The binding between a gun and its clips is AUTHORED on the WEAP record:
`DNAM.FalloutAnimType` names the class (`1hp` pistol, `2hr` rifle, `2ha`
automatic, `2hh` handle, `2hl` launcher), `DNAM.ReloadAnim` the reload letter
and `DNAM.AttackAnim` the attack, so `<class>reload<letter>` is the exact clip
a gun reloads with. Clip stems decompose as
`[sneak|pa|pasneak] <class> <action> [letter] [is] [up|down]`; the
locomotion set (`<class>forward`, `<class>fastleft`, `<class>turnright`) is
named the same way.

Every selected clip is retargeted (clip_retarget) onto the humanoid
skeleton.hkx bone order and written 64-bit under the plugin-independent
`meshes\\actors\\character\\animations\\<game>guns\\` (one corpus, one
humanoid graph), with a `guns_manifest.json` beside them for the graph and
cache stages (gun_graph_falloutnv).
See: docs/commentary/asset_convert_falloutnv.md#gun-animations
"""

from asset_convert.game_paths import current_namespace
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor, as_completed

from asset_convert import paths
from asset_convert.character.skyrim_overrides_falloutnv import bone_map_for
from asset_convert.sources import output_files, source_files
from asset_convert.havok.clip_retarget import (source_locals, TRANSLATED_BONES, VERBATIM_BONES, Skeleton,
                                               fill_missing_tracks,
                                               first_frame_pose,
                                               load_pose_deltas,
                                               retarget_clip,
                                               hold_track, lay_over, retarget_error)
from asset_convert.havok.gun_masters_falloutnv import (characters_dir, converted_clips, gun_sources,
                                                       set_precedence, source_meshes, split_plan)
from asset_convert.havok.gun_pair_falloutnv import PairComposer, lower_and_raise, pair_stems, single_stem
from asset_convert.havok.gun_sprint_falloutnv import sprint_clip
from asset_convert.havok.creature_sounds import foot_enum_map
from asset_convert.havok.gun_vocabulary_falloutnv import (ANIM_TYPE_CLASS,
                                                          ATTACK_ACTIONS,
                                                          ATTACK_ANIMS,
                                                          FIRST_PERSON_PART_SUFFIX,
                                                          LOOP_ACTION,
                                                          PART_PREFIX,
                                                          RELOAD_LETTERS)
from asset_convert.havok.hkx_anim import (ROT_QUANT_48, decode_clip, event_annotations,
                                          parse_kf_events, verify_hkx,
                                          write_clip_hkx)
from asset_convert.havok.hkx_xml import convert_hkx_to_amd64
from tes5_import.base.text_reader import parse_export_file
from core.worker_budget import worker_count

#: Actions every gun of a class plays, regardless of its DNAM.
SHARED_ACTIONS = frozenset({'aim', 'equip', 'unequip', 'holster', 'idle'})

#: The locomotion actions (meshes\\characters\\_male\\locomotion and turns).
LOCO_ACTIONS = ('forward', 'backward', 'left', 'right', 'fastforward',
                'fastbackward', 'fastleft', 'fastright', 'turnleft',
                'turnright')

_STEM = re.compile(r'^(?P<prefix>pasneak|sneak|pa)?'
                   r'(?P<cls>1hp|2hr|2ha|2hh|2hl|1gt|1lm|1md|2gr|2gl|2gb)(?P<rest>[a-z0-9]+)$')
_ACTION = re.compile(
    r'^(?P<action>aim|attack(?:left|right|loop|spin2|spin|throw[0-9]?|[0-9])'
    r'|reload|equip|unequip|holster|idle|jam|placemine[0-9]?'
    r'|fastforward|fastbackward|fastleft|fastright|forward|backward|left'
    r'|right|turnleft|turnright|sprint)'
    r'(?P<letter>[a-z])?(?P<start>start)?$')

GUN_MANIFEST = 'guns_manifest.json'

#: FNV's sneaking base layer: a class without a sneak set of its own plays its clips over it.
SNEAK_LAYER = 'sneakmtidle'
#: The actions a sneaking stance plays: these take SNEAK_LAYER when the class has no sneak set.
SNEAK_STANCE_ACTIONS = frozenset({'aim', 'reload', 'jam', 'equip', 'unequip', 'holster', 'turnleft', 'turnright',
                                  *ATTACK_ACTIONS})

#: (source clip folder under characters, project subfolder, manifest key).
VIEWS = (('_male', '', 'clips'), ('_1stperson', '_1stperson', 'first_person'))

#: Animated bones the skin map hangs on another Skyrim bone (a pauldron on its clavicle); each drives its own.
ANIM_BONE_MAP = {'Bip01 LPauldron': 'NPC L Pauldron', 'Bip01 RPauldron': 'NPC R Pauldron'}
#: The bone only the FNV first-person skeleton has; it selects the rig below.
FIRST_PERSON_MARKER = 'Bip01 Looking'
#: First-person map on top of the body map; None drops a body-map entry.
FIRST_PERSON_BONE_MAP = {
    'Bip01 Looking': 'NPC LookNode [Look]',
    'Bip01 Translate': 'NPC Translate [Pos ]',
    'Bip01 Rotate': 'NPC Rotate [Rot ]',
    'Bip': 'NPC COM [COM ]', 'Camera1st': 'Camera1st [Cam1]',
    'Bip01 NonAccum': None}
#: Target bones that follow the source's camera-relative position.
FIRST_PERSON_TRANSLATED = ('NPC LookNode [Look]', 'NPC COM [COM ]',
                           'Camera1st [Cam1]')
FIRST_PERSON_ANCHOR = ('Bip01 Looking', 'NPC LookNode [Look]')
#: The source bone mapped onto the one Skyrim's first-person camera sits on (FirstPersonState +0x58).
FIRST_PERSON_CAMERA = 'Camera1st'
#: Arms whose hands reach FNV's camera-relative hand positions (IK).
FIRST_PERSON_ARMS = tuple((f'Bip01 {s} UpperArm', f'Bip01 {s} Forearm',
                           f'Bip01 {s} Hand') for s in 'RL')
#: The left arm reaching FNV's left-hand place on the held weapon (IK against the Weapon bone).
SUPPORT_ARM = ('Bip01 L UpperArm', 'Bip01 L Forearm', 'Bip01 L Hand', 'Weapon')


# ---------------------------------------------------------------------------
# Classification and selection
# ---------------------------------------------------------------------------

def anim_prefix() -> str:
    """Clip folder relative to the PROJECT folder (clip generators)."""
    return 'Animations\\' + current_namespace().upper() + 'Guns\\'


def clip_file(stem: str) -> str:
    """A clip's file name, game first: Skyrim binds animations by file name alone.

    See: docs/commentary/asset_convert_falloutnv.md#clip-file-names
    """
    return f'{current_namespace().lower()}_{stem}'


def classify_stem(stem: str) -> dict:
    """Decompose a clip stem, or None when it is not a gun clip.

    Returns {'stem', 'prefix', 'cls', 'action', 'letter', 'start', 'iron',
    'pitch'}; `letter` is the reload/jam letter, `iron` the iron-sight
    variant, `pitch` 'up'/'down' or None.
    """
    m = _STEM.match(stem.lower())
    if not m:
        return None
    rest, pitch, iron = m['rest'], None, False
    for p in ('up', 'down'):
        if rest.endswith(p):
            pitch, rest = p, rest[:-len(p)]
            break
    if rest.endswith('is'):
        iron, rest = True, rest[:-2]
    a = _ACTION.match(rest)
    if not a or (a['letter'] and a['action'] not in ('reload', 'jam')):
        return None
    return {'stem': stem.lower(), 'prefix': m['prefix'] or '',
            'cls': m['cls'], 'action': a['action'], 'letter': a['letter'],
            'start': bool(a['start']), 'iron': iron, 'pitch': pitch}


def weapon_bindings(export_dir: str) -> list:
    """Every gun WEAP's authored clip binding, from the export."""
    weap = os.path.join(export_dir, 'WEAP.txt')
    if not os.path.exists(weap):
        return []
    out = []
    for rec in parse_export_file(weap):
        cls = ANIM_TYPE_CLASS.get(int(rec.get('DNAM.FalloutAnimType', -1)
                                      or 0))
        if not cls:
            continue
        reload = int(rec.get('DNAM.ReloadAnim', 0) or 0)
        out.append({
            'formid': rec.get('FormID'), 'edid': rec.get('EditorID'),
            'cls': cls,
            'reload': (RELOAD_LETTERS[reload]
                       if 0 <= reload < len(RELOAD_LETTERS) else 'a'),
            'attack': ATTACK_ANIMS.get(int(rec.get('DNAM.AttackAnim', 255)
                                           or 255)),
            'clip_size': int(rec.get('DATA.ClipSize', 0) or 0),
            'automatic': bool(int(rec.get('DNAM.Flags1', 0) or 0) & 0x02),
        })
    return out


def _wanted(c: dict, classes, reloads, attacks, any_default) -> bool:
    """Whether one classified stem belongs to the selected set."""
    if c['prefix'].startswith('pa') or c['cls'] not in classes:
        return False
    act = c['action']
    attack = act in ATTACK_ACTIONS
    if c['iron'] and not (act == 'aim' or attack):
        return False
    if act in SHARED_ACTIONS or act in LOCO_ACTIONS:
        return True
    if act in ('reload', 'jam'):
        return (c['cls'], c['letter']) in reloads
    return attack and ((c['cls'], act) in attacks or c['cls'] in any_default)


def select_stems(bindings: list, stems) -> list:
    """The clip stems the exported guns actually name (sneak set included).

    Power-armor (`pa`) sets are skipped: Skyrim has no power armor; of the
    iron-sight (`is`) variants the aim poses and the attacks come, for the
    zoom key.
    A gun whose attack is DEFAULT takes every attack of its class;
    every pitch and `<letter>start` variant of a wanted action comes along.
    """
    classes = {b['cls'] for b in bindings}
    reloads = {(b['cls'], b['reload']) for b in bindings}
    attacks = {(b['cls'], b['attack']) for b in bindings if b['attack']}
    any_default = {b['cls'] for b in bindings if not b['attack']}
    reloads |= _reload_fallbacks(reloads, stems)
    out = []
    for stem in stems:
        c = classify_stem(stem)
        if c and _wanted(c, classes, reloads, attacks, any_default):
            out.append(stem)
    return sorted(out)


def _reload_fallbacks(reloads, stems) -> set:
    """The class' first available reload, for a letter the corpus lacks.

    See: docs/commentary/asset_convert_falloutnv.md#gun-animations
    """
    have = {}
    for stem in stems:
        c = classify_stem(stem)
        if c and c['action'] == 'reload' and not c['prefix'] and c['letter']:
            have.setdefault(c['cls'], set()).add(c['letter'])
    out = set()
    for cls, letter in reloads:
        avail = have.get(cls)
        if avail and letter not in avail:
            out.add((cls, sorted(avail)[0]))
    return out


def clip_corpus(kf_dir: str) -> dict:
    """{stem: kf path} over the body clips and the locomotion folder."""
    out = {}
    for sub in ('', 'locomotion'):
        d = os.path.join(kf_dir, sub) if sub else kf_dir
        if not source_files.is_dir(d):
            continue
        for f in source_files.listdir(d):
            if f.lower().endswith('.kf'):
                out.setdefault(os.path.splitext(f)[0].lower(),
                               os.path.join(d, f))
    return out


# ---------------------------------------------------------------------------
# Per-clip conversion (runs in a worker process)
# ---------------------------------------------------------------------------

_RIG = {}


def gun_rig(skeleton_nif: str) -> dict:
    """Source/target skeletons, bone map, deltas and translation rule, once.

    The first-person skeleton (`Bip01 Looking`) targets the first-person
    hkx rig with the camera-relative translation rule. The bone map names
    Skyrim's NIF nodes (`WEAPON`); the Havok skeleton spells the same bone
    `Weapon`, so targets resolve case-insensitively.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    """
    if skeleton_nif not in _RIG:
        src = Skeleton.from_nif(skeleton_nif)
        first = FIRST_PERSON_MARKER in src.index
        gen = paths.REPO / 'asset_convert' / 'generated'
        dst = Skeleton.from_hkx_json(str(gen / (
            'skeleton_hkx_skyrim_1stperson.json' if first
            else 'skeleton_hkx_skyrim_male.json')))
        bone_map = {**bone_map_for({n: None for n in src.names}), **ANIM_BONE_MAP}
        if first:
            bone_map = {**bone_map, **FIRST_PERSON_BONE_MAP}
        hkx_name = {n.lower(): n for n in dst.names}
        _RIG[skeleton_nif] = dict(
            src=src, dst=dst, dst_bones=dst.bones(),
            bone_map={s: hkx_name.get(d.lower(), d)
                      for s, d in bone_map.items() if d},
            deltas=load_pose_deltas(str(
                gen / 'best_animation_pose_falloutnv.json')),
            translated=FIRST_PERSON_TRANSLATED if first else TRANSLATED_BONES,
            anchor=FIRST_PERSON_ANCHOR if first else None,
            ik=FIRST_PERSON_ARMS if first else ())
    return _RIG[skeleton_nif]


def retarget_gun_clip(kf_path: str, skeleton_nif: str, fps: float = 30.0,
                      fills=(), pose: bool = False, grip: str = None, layer: dict = None):
    """(source clip, retargeted clip, motion, annotations, events) for one .kf.

    Hit keys are the clip's FIRE frame (arrowRelease triggers, never
    HitFrame). Bones the clip leaves out take frame 0 of the first `fills`
    kf that has them, else (weapon) `held_kf` of the clip or its fills.
    `pose` keeps only the first frame, looping; `grip` (a hand-grip kf) holds
    the fingers where it outranks the clip; `layer` composes a stance (see compose_layer).
    See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
    """
    rig = gun_rig(skeleton_nif)
    clip, motion = decode_clip(kf_path, fps)
    if pose:
        clip, motion = first_frame_pose(clip, fps), None
    for kf in fills:
        fill_missing_tracks(clip, decode_clip(kf, fps)[0])
    held = next((h for h in map(held_kf, (kf_path, *fills)) if h), None)
    if held:
        fill_missing_tracks(clip, decode_clip(held, fps)[0], -1, VERBATIM_BONES)
    compose_layer(clip, layer or {}, rig['src'], fps)
    if grip:
        lay_over(clip, decode_clip(grip, fps)[0])
    events = parse_kf_events(clip.text_keys, foot_enum_map({0: '', 1: ''}))
    out = retarget_clip(clip, rig['src'], rig['dst'], rig['bone_map'],
                        rig['deltas'], translated=rig['translated'],
                        anchor=rig['anchor'], ik_chains=arm_chains(rig, kf_path))
    if layer and layer.get('pair'):
        out = pair_clip(out, layer['pair'], skeleton_nif, fps)
    return clip, out, motion, event_annotations(events, False), events


def pair_clip(clip, pair: dict, skeleton_nif: str, fps: float):
    """The retargeted one-handed `clip` for a gun in each hand (gun_pair_falloutnv.pair_stems' `pair` entry).

    See: docs/commentary/asset_convert_falloutnv.md#gun-pair
    """
    rig = gun_rig(skeleton_nif)
    aim_local = None
    if pair.get('aim'):
        kf, fills, layer = pair['aim']
        aim_local = source_locals(retarget_gun_clip(kf, skeleton_nif, fps, fills, layer=layer)[1], rig['dst'], 0)
    composer = PairComposer(rig['dst'], rig['anchor'] is not None, aim_local)
    if 'draws' not in pair:
        return composer.pair(clip, pair['moves'])
    lower, lift = (composer.pair(retarget_gun_clip(kf, skeleton_nif, fps, fills, layer=layer)[1])
                   for kf, fills, layer in pair['draws'])
    return lower_and_raise(lower, lift, clip.duration)


def compose_layer(clip, layer: dict, src: Skeleton, fps: float) -> None:
    """Compose `clip` (source names) as FNV's layers do: `layer['with']`, a kf whose first frame plays beside the
    clip by block priority (equal priorities half and half), then `layer['sprint']` makes it a sprint.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    if layer.get('with'):
        lay_over(clip, decode_clip(layer['with'], fps)[0], blend_ties=True)
    if layer.get('sprint'):
        sprint_clip(clip, src, layer.get('bob') and decode_clip(layer['bob'], fps)[0])


def held_kf(kf_path: str):
    """The draw clip beside a gun clip (its stance's `equip`, else the standing one), or None.

    FNV leaves a bone no clip keys where the last clip put it, so a drawn gun holds the draw's last frame.
    See: docs/commentary/asset_convert_falloutnv.md#held-weapon-bone
    """
    c = classify_stem(os.path.splitext(os.path.basename(kf_path))[0])
    if c is None:
        return None
    folder = os.path.dirname(kf_path)
    return next((p for p in (os.path.join(folder, f'{pre}{c["cls"]}equip.kf') for pre in (c['prefix'], ''))
                 if source_files.exists(p)), None)


def arm_chains(rig: dict, kf_path: str) -> tuple:
    """The rig's IK chains for one clip: the left arm on the weapon when the clip holds it two-handed
    (a two-handed class, or iron sights).

    See: docs/commentary/asset_convert_falloutnv.md#support-hand-on-the-gun
    """
    c = classify_stem(os.path.splitext(os.path.basename(kf_path))[0])
    if not c or not (c['cls'].startswith('2h') or c['iron']):
        return rig['ik']
    return (*(arm for arm in rig['ik'] if arm[0] != SUPPORT_ARM[0]), SUPPORT_ARM)


#: The bones the offline check measures: where a gun's motion lives.
CHECK_BONES = ('Bip01 R Hand', 'Bip01 L Hand', 'Bip01 R Forearm',
               'Bip01 L Forearm', 'Bip01 Head', 'Bip01 Pelvis')


def key_times(clip, names) -> dict:
    """{key name lower: first time} for the FNV text keys named; an `a:`
    key (the next attack allowed) is recorded as `next`."""
    out = {}
    for t, s in clip.text_keys:
        k = s.strip().lower()
        if k.startswith('a:'):
            k = 'next'
        if (k in names or k == 'next') and k not in out:
            out[k] = float(t)
    return out


#: FNV's blend text keys count frames at this rate (Animation::BlendOut divides by 30).
BLEND_KEY_FPS = 30.0


def _blend_times(clip) -> dict:
    """FNV's crossfade seconds into (`in`) and out of (`out`) a clip, from its `Blend`, `BlendIn` and `BlendOut`
    text keys; None where it keys neither (FNV then takes fAnimationDefaultBlend).

    See: docs/commentary/asset_convert_falloutnv.md#authored-blends
    """
    frames = {}
    for _t, s in clip.text_keys:
        key, _, value = s.partition(':')
        key = key.strip().lower()
        if key in ('blend', 'blendin', 'blendout') and value.strip():
            frames[key] = max(frames.get(key, 0.0), float(value))
    seconds = {side: max(frames.get('blend', 0.0), frames.get('blend' + side, 0.0)) / BLEND_KEY_FPS
               for side in ('in', 'out')}
    return {side: s or None for side, s in seconds.items()}


def _part_tracks(src_clip, stem: str) -> list:
    """The weapon-part nodes a clip animates, the aim's included: a drawn gun's
    parts take the aim pose, never their mesh rest.
    See: docs/commentary/asset_convert_falloutnv.md#gun-part-aim
    """
    if classify_stem(stem) is None:
        return []
    return sorted(t.bone for t in src_clip.tracks if t.bone.startswith(PART_PREFIX))


def convert_one(kf_path: str, out_hkx: str, skeleton_nif: str,
                verify: bool = False, fps: float = 30.0,
                fills=(), stem: str = None,
                pose: bool = False, hold=None, grip: str = None, layer: dict = None) -> dict:
    """Retarget one clip to a 64-bit hkx; the manifest entry for it. `hold` (4x4) seats the held model on the
    weapon bone, `grip` (a hand-grip kf) holds the fingers, `layer` composes a stance (see compose_layer)."""
    rig = gun_rig(skeleton_nif)
    src_clip, clip, motion, annotations, events = retarget_gun_clip(
        kf_path, skeleton_nif, fps, fills, pose, grip, layer)
    if hold is not None:
        weapon = rig['dst'].index[VERBATIM_BONES[0]]
        hold_track(clip, VERBATIM_BONES[0], hold, rig['dst'].local[weapon][3, :3])
    stem = stem or os.path.splitext(os.path.basename(kf_path))[0].lower()
    write_clip_hkx(clip, rig['dst_bones'], out_hkx, annotations, rot_quant=ROT_QUANT_48)
    entry = {
        'stem': stem, 'file': clip_file(stem), 'anim': f'{anim_prefix()}{clip_file(stem)}.hkx',
        'duration': float(clip.duration), 'frames': len(clip.times),
        'tracks': len(clip.tracks), 'sounds': events['sounds'],
        'feet': events['feet'], 'hits': events['hits'],
        'keys': key_times(src_clip, {'attach', 'detach', 'release', 'fire', 'loop', 'eject'}),
        'blend': _blend_times(src_clip),
        'parts': [] if layer and 'draws' in layer.get('pair', ()) else _part_tracks(src_clip, stem),
        'part_event': single_stem(stem) + (FIRST_PERSON_PART_SUFFIX if rig['anchor'] else ''),
        'motion': None if motion is None else {
            'bone': motion['bone'], 'times': motion['times'].tolist(),
            'translations': (motion['translations'].tolist()
                             if motion['translations'] is not None else None),
            'rotations': (motion['rotations'].tolist()
                          if motion['rotations'] is not None else None)},
    }
    if verify:
        entry['verify'] = verify_hkx(out_hkx, clip, rig['dst'].names)
        entry['verify']['bones'] = retarget_error(
            src_clip, clip, rig['src'], rig['dst'], rig['bone_map'],
            CHECK_BONES)
    convert_hkx_to_amd64(out_hkx)
    return entry


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def drop_stale_clips(folder: str, stems) -> int:
    """Remove the folder's `.hkx` clips, loose or archived, this run does not write (an older build's names)."""
    keep = {clip_file(s).lower() + '.hkx' for s in stems}
    stale = [os.path.join(folder, k) for k in output_files.files_under(folder, '.hkx')
             if '\\' not in k and k not in keep]
    return sum(output_files.discard(p) for p in stale)


def gun_layout(out_meshes_dir: str, sub: str = '') -> dict:
    """Output dir plus the data-relative animation folder (plugin-independent).

    `sub` is the project subfolder (`_1stperson`): a project's animation
    names resolve relative to its own folder.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    """
    project = ['actors', 'character'] + ([sub] if sub else [])
    leaf = current_namespace() + 'guns'
    return {'dir': os.path.join(out_meshes_dir, *project, 'animations',
                                leaf),
            'anim_dir': '\\'.join(['meshes', *project, 'animations', leaf])}


def read_manifest(out_meshes_dir: str) -> dict:
    """The plugin's gun manifest, loose or archived, or {} when it has none."""
    path = os.path.join(gun_layout(out_meshes_dir)['dir'], GUN_MANIFEST)
    return json.loads(output_files.read_bytes(path).decode('utf-8')) if output_files.exists(path) else {}


def _level_aim(corpus: dict, prefix: str, cls: str, iron: str = ''):
    """The kf holding the class' level aim pose in this stance (`iron` is
    'is' for the sights): its `aim` clip, else its first attack clip
    (frame 0 is the aim pose), else None.
    See: docs/commentary/asset_convert_falloutnv.md#level-aim-from-the-fire-clip
    """
    return corpus.get(f'{prefix}{cls}aim{iron}') or next(
        (corpus[f'{prefix}{cls}{a}{iron}'] for a in ATTACK_ACTIONS
         if f'{prefix}{cls}{a}{iron}' in corpus), None)


def _fill_clips(corpus: dict, stem: str) -> tuple:
    """The level aim kfs a partial clip is composed over, first wins: an
    iron-sight clip's own stance before the hip aim. A hip aim has none.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-hands-spread
    """
    c = classify_stem(stem)
    if c is None or (c['action'] == 'aim' and not c['iron']):
        return ()
    irons = ('is', '') if c['iron'] else ('',)
    kfs = (_level_aim(corpus, p, c['cls'], i)
           for i in irons for p in (c['prefix'], ''))
    return tuple(dict.fromkeys(k for k in kfs if k))


def _synthesized_aims(corpus: dict, classes) -> list:
    """[(aim stem, attack kf)] for every stance with no level aim clip:
    the attack clip's first frame stands in as the level aim (a hip stance
    only when it has pitched aims; an iron-sight stance whenever it has a
    fire clip, since the first-person set ships no pitched sights).
    See: docs/commentary/asset_convert_falloutnv.md#level-aim-from-the-fire-clip
    """
    out = []
    for cls in classes:
        for prefix in ('', 'sneak'):
            for iron in ('', 'is'):
                stem = f'{prefix}{cls}aim{iron}'
                pitched = f'{prefix}{cls}aim{iron}down' in corpus
                if stem in corpus or not (pitched or iron):
                    continue
                kf = _level_aim(corpus, prefix, cls, iron)
                if kf:
                    out.append((stem, kf))
    return out


def _synthesized_loops(bindings, corpus: dict) -> list:
    """[(loop stem, aim kf)] for a class whose guns fire in a loop but that
    ships no loop clip at any pitch (FNV's first-person `1hp`): the class'
    level aim pose, hip and iron sights, is the loop.
    See: docs/commentary/asset_convert_falloutnv.md#automatic-fire-rate
    """
    out = []
    for cls in sorted({b['cls'] for b in bindings if b['attack'] == LOOP_ACTION}):
        for iron in ('', 'is'):
            stem = f'{cls}{LOOP_ACTION}{iron}'
            kf = _level_aim(corpus, '', cls, iron)
            if kf and not any(stem + p in corpus for p in ('', 'up', 'down')):
                out.append((stem, kf))
    return out


def _mt_stand_ins(corpus: dict, classes) -> list:
    """The base `mt` locomotion standing in for a class with none of its own (FNV overlays it on the class aim, so it
    is filled with that aim).
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    """
    out = []
    for cls in classes:
        aim = _level_aim(corpus, '', cls)
        if f'{cls}forward' in corpus or not aim:
            continue
        out += [(f'{cls}{d}', corpus[f'mt{d}'], (aim,), False, None)
                for d in LOCO_ACTIONS if f'mt{d}' in corpus]
    return out


def _sneak_walks(corpus: dict, cls: str) -> list:
    """`sneak<class><direction>` for a class without its own: `sneakmt<direction>` with the class's sneak (else
    standing) level aim laid over it.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    aim = _level_aim(corpus, 'sneak', cls) or _level_aim(corpus, '', cls)
    if f'sneak{cls}forward' in corpus or not aim:
        return []
    return [(f'sneak{cls}{d}', corpus[f'sneakmt{d}'], (), False, {'with': aim})
            for d in LOCO_ACTIONS if f'sneakmt{d}' in corpus]


def _sneak_plan(corpus: dict, classes, plan) -> list:
    """The sneak walks, and for a class with no sneak set of its own a `sneak<stem>` of each stance clip planned,
    with SNEAK_LAYER laid under it.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    out = []
    for cls in classes:
        out += _sneak_walks(corpus, cls)
        if SNEAK_LAYER not in corpus or any(s.startswith(f'sneak{cls}aim') for s in corpus):
            continue
        for stem, kf, fill, pose, _ in plan:
            c = classify_stem(stem)
            if c and c['cls'] == cls and not c['prefix'] and c['action'] in SNEAK_STANCE_ACTIONS:
                out.append((f'sneak{stem}', kf, fill, pose, {'with': corpus[SNEAK_LAYER]}))
    return out


def _sprint_plan(plan, corpus: dict, classes) -> list:
    """`<class>sprint` from each planned standing run clip, with the first class' own run clip as the bob donor.
    See: docs/commentary/asset_convert_falloutnv.md#sprint-clips
    """
    bob = next((corpus[f'{c}fastforward'] for c in classes if f'{c}fastforward' in corpus), None)
    out = []
    for stem, kf, fill, _pose, layer in plan:
        c = classify_stem(stem)
        if c and not c['prefix'] and c['action'] == 'fastforward':
            out.append((f'{c["cls"]}sprint', kf, fill, False, {**(layer or {}), 'sprint': True, 'bob': bob}))
    return out


def _plan_view(bindings, corpus: dict, names) -> list:
    """[(stem, kf, fill kfs, pose only, layer)] to convert: the selected clips, the level aims synthesized from an
    attack clip, the `mt` locomotion stand-ins, the sneak layers and the sprints. A stem planned twice keeps its
    first source: each stem is one output file.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    """
    wanted = ([s.lower() for s in names] if names
              else select_stems(bindings, corpus))
    plan = [(s, corpus[s], _fill_clips(corpus, s), False, None) for s in wanted
            if s in corpus]
    if names:
        return plan
    classes = sorted({b['cls'] for b in bindings})
    plan += [(s, kf, _fill_clips(corpus, s), True, None)
             for s, kf in (_synthesized_aims(corpus, classes)
                           + _synthesized_loops(bindings, corpus))]
    plan += _mt_stand_ins(corpus, classes)
    plan += _sneak_plan(corpus, classes, plan)
    plan += _sprint_plan(plan, corpus, classes)
    plan += pair_stems(plan, classify_stem)
    return list({p[0]: p for p in reversed(plan)}.values())[::-1]


def _view_sources(sources, chars_dir: str, view) -> tuple:
    """(skeleton or None, {stem: kf} of every source and the plugin itself, the later winning, the kfs no master
    holds) of one view; the root master's skeleton is the one every clip is read on."""
    folders = [(os.path.join(chars, view[0]), is_master) for chars, _manifest, is_master in sources]
    folders.append((os.path.join(chars_dir, view[0]), False))
    skeletons = (os.path.join(folder, 'skeleton.nif') for folder, _m in folders)
    corpus, unshipped = {}, set()
    for folder, is_master in folders:
        own = clip_corpus(folder)
        corpus.update(own)
        unshipped |= set() if is_master else set(own.values())
    return next((s for s in skeletons if source_files.exists(s)), None), corpus, unshipped


def convert_gun_view(bindings, chars_dir: str, out_meshes_dir: str, view,
                     names, workers, verify, log, hold=None, grip: str = None, sources=()) -> dict:
    """Retarget one view's clips, the held model seated by `hold` and the fingers held by the view's `grip`
    clip (a stem); its manifest section (None without clips). `sources` are the plugins whose guns the set holds
    too, as (characters folder, manifest, whether a master)."""
    folder, sub, key = view
    skeleton, corpus, unshipped = _view_sources(sources, chars_dir, view)
    if not skeleton:
        return None
    sections = [m if key == 'clips' else m.get(key) for _chars, m, is_master in sources if m and is_master]
    plan, reused = split_plan(_plan_view(bindings, corpus, names), converted_clips([s for s in sections if s]),
                              unshipped)
    grip = corpus.get(grip) if grip else None
    layout = gun_layout(out_meshes_dir, sub)
    os.makedirs(layout['dir'], exist_ok=True)
    log(f'  Retargeting {len(plan)} {folder} gun clips for '
        f'{len(bindings)} guns ({workers or worker_count()} workers)...')
    clips, failures = [], []
    if not names:
        drop_stale_clips(layout['dir'], [s for s, *_ in plan])
    with ProcessPoolExecutor(max_workers=workers or worker_count()) as pool:
        futs = {pool.submit(convert_one, kf,
                            os.path.join(layout['dir'], clip_file(s) + '.hkx'),
                            skeleton, verify, 30.0, fill, s, pose, hold, grip, layer): s
                for s, kf, fill, pose, layer in plan}
        for fut in as_completed(futs):
            stem = futs[fut]
            try:
                clips.append(fut.result())
            except Exception as e:
                failures.append((stem, f'{type(e).__name__}: {e}'))
                log(f'  [FAIL] {folder} {stem}: {failures[-1][1]}')
    converted = sorted(c['stem'] for c in clips)
    clips = sorted(clips + reused, key=lambda c: c['stem'])
    log(f'  Gun clips: {len(converted)} written, {len(reused)} kept from masters, {len(failures)} failed -> '
        f'{layout["anim_dir"]}')
    rig = gun_rig(skeleton)
    camera = rig['bone_map'].get(FIRST_PERSON_CAMERA)
    return {'anim_dir': layout['anim_dir'], 'clips': clips, 'converted': converted,
            'classes': {c['stem']: classify_stem(c['stem']) for c in clips},
            'failures': failures,
            'camera_bone': rig['dst'].index.get(camera) if rig['anchor'] else None}


def convert_gun_clips(export_dir: str, out_meshes_dir: str, names=None,
                      workers: int = None, verify: bool = False,
                      log=print) -> dict:
    """Retarget every gun clip the plugin's WEAPs name; writes the manifest.

    The third-person clips are the manifest's top level, the first-person
    set its `first_person` section. Returns the manifest ({} when the
    plugin has no guns). A plugin with masters gets their guns too.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    See: docs/commentary/asset_convert_falloutnv.md#gun-set-of-a-dlc
    """
    bindings = weapon_bindings(export_dir)
    if not bindings:
        return {}
    found = gun_sources(export_dir)
    bindings = [b for _name, folder, _m in found for b in weapon_bindings(folder)] + bindings
    sources = [(characters_dir(folder), read_manifest(source_meshes(export_dir, out_meshes_dir, name)), is_master)
               for name, folder, is_master in found]
    manifest = {'weapons': bindings}
    claim = {'precedence': set_precedence(export_dir, current_namespace())}
    for view in VIEWS:
        section = convert_gun_view(bindings, characters_dir(export_dir), out_meshes_dir, view,
                                names, workers, verify, log, sources=sources)
        if section is None:
            continue
        section.update(claim)
        if view[2] == 'clips':
            manifest.update(section)
        else:
            manifest[view[2]] = section
    if 'clips' not in manifest:
        return {}
    with open(os.path.join(gun_layout(out_meshes_dir)['dir'], GUN_MANIFEST),
              'w', encoding='utf-8') as f:
        json.dump(manifest, f)
    return manifest


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(
        description='Retarget FO3/FNV gun clips onto the Skyrim skeleton')
    ap.add_argument('export_dir', help='export/<plugin> record dir')
    ap.add_argument('out_meshes_dir', help='output/<plugin>/meshes')
    ap.add_argument('--names', nargs='+', help='only these clip stems')
    ap.add_argument('--workers', type=int)
    ap.add_argument('--verify', action='store_true',
                    help='read each hkx back and report rest distances')
    args = ap.parse_args()
    m = convert_gun_clips(args.export_dir, args.out_meshes_dir,
                          names=args.names, workers=args.workers,
                          verify=args.verify)
    for c in m.get('clips', []) + m.get('first_person', {}).get('clips', []):
        line = (f"{c['stem']}: {c['frames']} frames, {c['tracks']} tracks, "
                f"{c['duration']:.3f}s")
        if 'verify' in c:
            v = c['verify']
            line += (f", err trans {v['max_trans_err']:.4f} rot "
                     f"{v['max_rot_err_deg']:.3f}deg; src->dst "
                     + ', '.join(f'{k[6:]} {d:.1f}'
                                 for k, d in v['bones'].items()))
        print(line)
