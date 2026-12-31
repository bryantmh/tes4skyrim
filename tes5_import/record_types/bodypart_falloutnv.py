"""FO3/FNV body part data (BPTD), weapon On Hit and debris for the dismemberment runtime.

No BPTD record is written: TES5 keeps a BPTD's parts in a six-slot array keyed by
its own part types (measured in SkyrimSE.exe), so FNV's limbs cannot live in one.
Every part, with its gore models, effects and chances, goes to the sidecar the
SKSE plugin severs from. A humanoid's parts are keyed by Skyrim's own
DefaultBodyPartData (0x1D, FNV's id too); a creature's by the BPTD its generated
race names (creature_body_parts), as an alias of its authored record.
See: docs/commentary/asset_convert_falloutnv.md#dismemberment
"""

import json
import os
import struct

from asset_convert.character.skyrim_overrides_falloutnv import bone_map_for
from asset_convert.character.wearable_plan_falloutnv import cap_bodies
from asset_convert.havok.hkx_skeleton import BONE_RENAMES
from core.runtime_paths import SIDECAR_DIR

from ..actors.radiation_falloutnv import radiation_sidecar
from ..base.text_reader import get_float, get_formid, get_int, get_str, remap_formid
from ..base.writer import pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from .common import prefix_path
from .scope_falloutnv import write_scope_movies
from .sound import get_sndr_for_soun
from .world_falloutnv import is_fallout_source

#: Skyrim.esm's DefaultBodyPartData; FNV's is the same id (0x1C is the player's).
DEFAULT_BODY_PART_DATA = 0x1D
HUMAN_BODY_PART_DATA = frozenset({0x1C, DEFAULT_BODY_PART_DATA})

#: The SOUN New Vegas plays by name as a concussion strikes.
_CONCUSSION_SOUND = 'FXCrippleHead'

#: FNV wbBodyLocationEnum values -> their names (-1 is None).
FNV_PART_TYPES = {
    0: 'Torso', 1: 'Head1', 2: 'Head2', 3: 'LeftArm1', 4: 'LeftArm2',
    5: 'RightArm1', 6: 'RightArm2', 7: 'LeftLeg1', 8: 'LeftLeg2',
    9: 'LeftLeg3', 10: 'RightLeg1', 11: 'RightLeg2', 12: 'RightLeg3',
    13: 'Brain', 14: 'Weapon',
}

#: The sidecar layout the runtime reads (tes_runtime/legacy/sever.cpp kSidecarVersion).
SIDECAR_VERSION = 5

#: BPND flag bits (shared by both games); 0x40 makes the explode chance absolute.
BPND_SEVERABLE, BPND_EXPLODABLE, BPND_EXPLODE_ABSOLUTE = 0x01, 0x08, 0x40

_MODT = bytes.fromhex('020000000000000000000000')


def part_node_name(name: str, humanoid: bool) -> str:
    """An FNV bone name as the converted skeleton spells it."""
    if not name:
        return name
    if humanoid:
        return bone_map_for({name: None}).get(name, name)
    return BONE_RENAMES.get(name, name)


def bptd_parts(rec: dict) -> list:
    """The exported parts of a BPTD as dicts (fields as exported)."""
    out = []
    for i in range(get_int(rec, 'PartCount', 0)):
        p = {k: get_str(rec, f'Part[{i}].{k}')
             for k in ('Name', 'Node', 'Target', 'IKStart',
                       'LimbReplacementModel', 'GoreTargetBone')}
        p['BPND'] = bytes.fromhex(get_str(rec, f'Part[{i}].BPND'))
        out.append(p)
    return out


def impact_sets(records: list) -> set:
    """The converted FormIDs of every impact set the parts of these BPTDs bleed by."""
    raw = {struct.unpack_from('<I', p['BPND'], layout[4])[0] for rec in records for p in bptd_parts(rec)
           for layout in (_SEVER_EFFECTS, _EXPLODE_EFFECTS)}
    return {remap_formid(fid) for fid in raw if fid}


def record_formid(rec: dict, key: str = 'FormID') -> int:
    """A BPTD FormID field converted: Skyrim's own 0x1D for DefaultBodyPartData, 0 when absent."""
    raw_fid = int(rec.get(key, '0'), 16)
    return (DEFAULT_BODY_PART_DATA if raw_fid == DEFAULT_BODY_PART_DATA
            else get_formid(rec, key))


def limb_model(p: dict) -> str:
    """A part's severed-limb model as the converted mesh path ('' if none)."""
    return (prefix_path(p['LimbReplacementModel'])
            if p['LimbReplacementModel'] else '')


def limb_models(records: list) -> list:
    """Every distinct limb replacement model the BPTDs name, sorted."""
    return sorted({limb_model(p) for rec in records for p in bptd_parts(rec)
                   if p['LimbReplacementModel']}, key=str.lower)


def limb_static(writer, model: str) -> tuple:
    """(FormID, MSTT bytes) of the loose limb the SKSE plugin drops.

    A movable static carries the gore mesh's own havok, so PlaceAtMe gives a
    limb that falls and settles like any other physics object; its id is
    derived from the authored model path.
    """
    fid = writer.derive_formid('BPTD_LIMB', model.lower())
    stem = os.path.splitext(os.path.basename(model))[0]
    subs = pack_string_subrecord('EDID', f'TES4Limb{stem}')
    subs += pack_obnd()
    subs += pack_string_subrecord('MODL', model)
    subs += pack_subrecord('MODT', _MODT)
    subs += pack_subrecord('DATA', b'\0')
    return fid, pack_record('MSTT', fid, 0, subs)


def limb_statics(writer, models) -> dict:
    """{model as spelled: MSTT FormID}, one record written per mesh however its path is spelled."""
    out, written = {}, set()
    for model in sorted(set(models), key=lambda m: (m.lower(), m)):
        out[model], record = limb_static(writer, model)
        if out[model] not in written:
            written.add(out[model])
            writer.add_record('MSTT', record)
    return out


def source_file(fid: int, plugin_name: str, masters) -> str:
    """The file a converted FormID belongs to: `masters[index]`, Skyrim.esm for index 0 without them."""
    index = fid >> 24
    if index < len(masters):
        return masters[index]
    return 'Skyrim.esm' if index == 0 else os.path.basename(plugin_name)


def form_ref(fid: int, plugin_name: str, masters) -> str:
    """A converted FormID as the `File.esm:LLLLLL` key the runtime resolves; '' for none."""
    return f'{source_file(fid, plugin_name, masters)}:{fid & 0xFFFFFF:06X}' if fid else ''


def form_row(fid: int, plugin_name: str, masters) -> dict:
    """A converted FormID as a sidecar row: its plugin-local id and owning file."""
    return {'id': f'{fid & 0xFFFFFF:06X}', 'file': source_file(fid, plugin_name, masters)}


def _effects(b: bytes, layout: tuple, plugin_name: str, masters) -> dict:
    """One gore effect set of a BPND: explosion, debris (count, scale) and impact data set refs, decal count.

    `layout` is the (explosion, debris, count offset and format, scale, impact, decal count) offsets.
    """
    expl, debris, (count_at, count_fmt), scale, impact, decals = layout

    def ref(at: int) -> str:
        raw = struct.unpack_from('<I', b, at)[0]
        return form_ref(remap_formid(raw), plugin_name, masters) if raw else ''
    return {'explosion': ref(expl), 'debris': ref(debris),
            'debris_count': struct.unpack_from(count_fmt, b, count_at)[0],
            'debris_scale': struct.unpack_from('<f', b, scale)[0], 'impact': ref(impact),
            'decals': b[decals]}


#: The GMSTs of a kill's dismemberment, and of Bloody Mess's -> their sidecar keys.
_CHANCE_SETTINGS = {'iCombatDismemberPartChance': 'dismember_chance',
                    'iCombatExplodePartChance': 'explode_chance', 'iMessTorsoExplodeChance': 'mess_torso',
                    'iMessTargetedLimbExplodeBonus': 'mess_struck_bonus',
                    'iMessCrippledLimbExplodeBonus': 'mess_crippled_bonus',
                    'iMessIntactLimbDismemberChance': 'mess_intact',
                    'iMessIntactLimbExplodeBonus': 'mess_intact_bonus'}

#: BPND offsets of the explodable and the severable effect sets (wbBodyPartData, FNV and FO3).
_EXPLODE_EFFECTS = (16, 12, (10, '<H'), 24, 72, 77)
_SEVER_EFFECTS = (36, 32, (28, '<i'), 40, 68, 76)


def bptd_sidecar(rec: dict, plugin_name: str, limb_forms: dict, masters=()) -> dict:
    """The authored gore data the SKSE plugin severs with, for one BPTD.

    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    raw_fid = int(rec.get('FormID', '0'), 16)
    humanoid = raw_fid in HUMAN_BODY_PART_DATA
    parts = []
    for p in bptd_parts(rec):
        b = p['BPND']
        fnv_type = struct.unpack_from('<b', b, 5)[0]
        parts.append({
            'name': p['Name'], 'type': fnv_type,
            'type_name': FNV_PART_TYPES.get(fnv_type, 'None'),
            'node': part_node_name(p['Node'], humanoid),
            'target': part_node_name(p['Target'], humanoid),
            'severable': bool(b[4] & BPND_SEVERABLE),
            'explodable': bool(b[4] & BPND_EXPLODABLE),
            'health_percent': b[6],
            'damage_mult': struct.unpack_from('<f', b, 0)[0],
            'limb_model': limb_model(p),
            'limb_local': limb_forms.get(limb_model(p), 0) & 0xFFFFFF,
            'limb_scale': struct.unpack_from('<f', b, 80)[0],
            'gore_bone': part_node_name(p['GoreTargetBone'], humanoid),
            'gore_offset': list(struct.unpack_from('<6f', b, 44)),
            'actor_value': struct.unpack_from('<b', b, 7)[0],
            'explode_chance': b[9],
            'explode_absolute': bool(b[4] & BPND_EXPLODE_ABSOLUTE),
            'explode_effects': _effects(b, _EXPLODE_EFFECTS, plugin_name, masters),
            'sever_effects': _effects(b, _SEVER_EFFECTS, plugin_name, masters),
        })
    fid = record_formid(rec)
    return {'formid': f'{fid:08X}', 'local': fid & 0xFFFFFF,
            'file': source_file(fid, plugin_name, masters),
            'edid': get_str(rec, 'EditorID'), 'humanoid': humanoid,
            'is_form': fid == DEFAULT_BODY_PART_DATA, 'parts': parts}


#: DNAM animation types TESObjectWEAP::IsMeleeWeapon counts as melee: hand to hand, one- and two-handed melee.
_MELEE_ANIM_TYPES = frozenset({0, 1, 2})


def _limb_damage_mult(rec: dict) -> float:
    """DNAM Limb Dmg Mult as TESObjectWEAP::Load keeps it: 1.0 when absent or not positive."""
    mult = get_float(rec, 'DNAM.LimbDmgMult', 1.0)
    return mult if mult > 0 else 1.0


def weapon_hits(weapons: list, plugin_name: str, masters) -> list:
    """Every WEAP's authored On Hit (DNAM 52), Limb Dmg Mult (DNAM 116) and melee type, by local FormID and file.

    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    out = []
    for rec in weapons:
        fid = get_formid(rec, 'FormID')
        out.append({'local': fid & 0xFFFFFF, 'file': source_file(fid, plugin_name, masters),
                    'on_hit': get_int(rec, 'DNAM.OnHit', 0),
                    'limb_damage_mult': _limb_damage_mult(rec),
                    'melee': get_int(rec, 'DNAM.FalloutAnimType', 0) in _MELEE_ANIM_TYPES})
    return out


def debris_sidecar(debris: list, limb_forms: dict, plugin_name: str, masters) -> dict:
    """{DEBR ref: [{percent, collision, local}]}: each debris model as the MSTT minted for it.

    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    out = {}
    for rec in debris:
        models = [{'percent': get_int(rec, f'Model[{i}].Percentage'),
                   'collision': bool(get_int(rec, f'Model[{i}].Flags') & 1),
                   'local': limb_forms[prefix_path(get_str(rec, f'Model[{i}].Path'))] & 0xFFFFFF}
                  for i in range(get_int(rec, 'ModelCount'))]
        out[form_ref(get_formid(rec, 'FormID'), plugin_name, masters)] = models
    return out


def debris_models(debris: list) -> list:
    """Every DEBR model path as the converted mesh path."""
    return [prefix_path(get_str(rec, f'Model[{i}].Path'))
            for rec in debris for i in range(get_int(rec, 'ModelCount'))]


def chance_settings(gmsts: list) -> dict:
    """The dismember and explode chance GMSTs this plugin sets, by sidecar key.

    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    return {_CHANCE_SETTINGS[get_str(r, 'EditorID')]: get_int(r, 'DATA.Value')
            for r in gmsts if get_str(r, 'EditorID') in _CHANCE_SETTINGS}


def concussion_sound(sounds) -> int:
    """The SNDR of the sound a crippled head makes, 0 when this plugin has none."""
    return next((get_sndr_for_soun(get_formid(rec, 'FormID')) for rec in sounds
                 if get_str(rec, 'EditorID') == _CONCUSSION_SOUND), 0)


def write_sidecar(records: list, plugin_out_dir: str, plugin_name: str,
                  limb_forms: dict = None, weapons: list = (), debris: list = (), masters=(),
                  gmsts: list = (), races: list = (), impacts: dict = None,
                  concussion: str = '') -> str:
    """Write every BPTD's gore data, DEBR model, blood spray, WEAP On Hit and cap bodies for the SKSE plugin; the path.

    Records carry their plugin-local FormID and owning file; the plugin
    resolves them through the engine's own load order at DataLoaded.
    `limb_forms` maps limb and debris model -> the MSTT FormID limb_static minted.
    """
    path = sidecar_path(plugin_out_dir, plugin_name)
    side = [bptd_sidecar(r, plugin_name, limb_forms or {}, masters) for r in records]
    data = {'version': SIDECAR_VERSION, 'source': os.path.basename(plugin_name),
            'limb_file': os.path.basename(plugin_name),
            'bodyparts': {s['formid']: s for s in side},
            'weapons': weapon_hits(weapons, plugin_name, masters),
            'debris': debris_sidecar(debris, limb_forms or {}, plugin_name, masters),
            'impacts': impacts or {}, 'concussion_sound': concussion, 'settings': chance_settings(gmsts), 'aliases': [],
            'cap_bodies': dict(zip(('male', 'female'), (m and prefix_path(m) for m in cap_bodies(races))))}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    return path


def sidecar_path(plugin_out_dir: str, plugin_name: str) -> str:
    """`<out>/<sidecar dir>/<stem>.bodyparts.json`, its folder created."""
    stem = os.path.splitext(os.path.basename(plugin_name))[0]
    out_dir = os.path.join(plugin_out_dir, SIDECAR_DIR)
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, f'{stem}.bodyparts.json')


def write_body_part_aliases(output_path: str, sources: dict, masters) -> int:
    """Add each generated creature BPTD to the sidecar as an alias of its authored one; the count.

    The generated record is what a creature's race names, so the runtime looks its limbs up
    under it. The authored record may live in a master's sidecar.
    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    if not sources or not is_fallout_source():
        return 0
    plugin = os.path.basename(output_path)
    path = sidecar_path(os.path.dirname(output_path), plugin)
    data = {'version': SIDECAR_VERSION, 'source': plugin, 'limb_file': plugin,
            'bodyparts': {}, 'weapons': []}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    data['aliases'] = [{'local': gen & 0xFFFFFF, 'file': source_file(gen, plugin, masters),
                        'of_local': src & 0xFFFFFF, 'of_file': source_file(src, plugin, masters)}
                       for gen, src in sorted(sources.items())]
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=1)
    return len(data['aliases'])


def write_falloutnv_sidecars(by_type: dict, writer, output_path: str, export_dir: str = '') -> None:
    """FO3/FNV limb and gun data the TES5 records cannot hold, for FalloutRuntime.

    Mints one MSTT per gore model so a severed limb has something to place. The impact, gun and
    armor writers import late: each reaches this module through its own imports.
    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    out_dir = os.path.dirname(output_path)
    plugin = os.path.basename(output_path)
    if not is_fallout_source():
        return
    from .impact_falloutnv import gore_sprays
    bptd, weapons, debris = (by_type.get(t, []) for t in ('BPTD', 'WEAP', 'DEBR'))
    if bptd or weapons or debris:
        limb_forms = limb_statics(writer, limb_models(bptd) + debris_models(debris))
        sprays = gore_sprays(by_type, impact_sets(bptd), writer, lambda fid: form_ref(fid, plugin, writer.masters))
        side = write_sidecar(bptd, out_dir, plugin, limb_forms, weapons, debris, writer.masters,
                             by_type.get('GMST', []), by_type.get('RACE', []), sprays,
                             form_ref(concussion_sound(by_type.get('SOUN', ())), plugin, writer.masters))
        print(f"  Body part sidecar: {len(bptd)} records, {len(weapons)} weapons, {len(debris)} debris, "
              f"{len(limb_forms)} limb and debris statics -> {os.path.relpath(side, out_dir)}")
    from .equipment import unclaimed_addon_slots
    from .equipment_falloutnv import write_armor_sidecar, write_gun_sidecar, write_runtime_sidecar
    scopes = write_scope_movies(by_type.get('WEAP', []), export_dir, output_path, writer.masters)
    radiation = radiation_sidecar(by_type, lambda fid: form_row(fid, plugin, writer.masters))
    for side in (write_gun_sidecar(by_type.get('WEAP', []), out_dir, plugin, writer, scopes),
                 write_armor_sidecar(by_type.get('ARMO', []), out_dir, plugin, writer.masters, unclaimed_addon_slots),
                 radiation and write_runtime_sidecar(out_dir, plugin, 'radiation', radiation)):
        if side:
            print(f"  FalloutRuntime sidecar -> {os.path.relpath(side, out_dir)}")
