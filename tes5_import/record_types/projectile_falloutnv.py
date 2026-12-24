"""FO3/FNV projectiles and gun sounds: PROJ records, the AMMO's projectile,
and the WEAP's shoot/dry-fire/idle sound links.

A gun names its projectile on `DNAM.Projectile`, its rounds on `NAM0`, and
its sounds on `SNAM`/`XNAM`/`NAM7`/`TNAM`/`UNAM`; the AMMO's own `DAT2`
projectile is usually null. Skyrim launches the AMMO's projectile, so each
FNV PROJ converts to a TES5 PROJ and every AMMO is pointed at the PROJ the
guns firing it name.
See: docs/commentary/tes4_export_falloutnv.md#projectiles
"""

import struct
from collections import Counter

from ..base.master_export import values_of
from ..base.writer import (pack_formid_subrecord, pack_obnd, pack_record,
                      pack_string_subrecord, pack_subrecord)
from .common import get_float, get_formid, get_int, get_str, prefix_path

#: FNV PROJ DATA type Continuous Beam, which TES5 lacks -> TES5 Beam (0x04).
_FNV_TYPE_CONTINUOUS_BEAM = 0x10
#: TES5 PROJ type Beam.
_BEAM = 0x04
#: PROJ flags kept, never Hitscan. See: docs/commentary/tes4_export_falloutnv.md#no-hitscan
_SHARED_FLAGS = 0x02 | 0x04 | 0x08 | 0x20 | 0x40 | 0x80 | 0x100 | 0x200
#: FNV PROJ DATA flag bit 0: the shot is instant, so it flies straight (no gravity).
_FNV_FLAG_HITSCAN = 0x01
#: TES5 WEAP sound subrecords a FNV gun fills, in TES5 order (all SNDR links).
GUN_SOUND_SIGS = ('SNAM', 'XNAM', 'NAM7', 'TNAM', 'UNAM')

#: AMMO FormID (low 24 bits) -> the PROJ its guns name most, built per run.
_AMMO_PROJECTILE = {}
#: FLST FormID (low 24 bits) -> member FormIDs, built per run.
_FORMLISTS = {}
#: AMMO FormIDs (low 24 bits) of the plugin and its masters, built per run.
_AMMO_IDS = set()
#: PROJ FormID (low 24 bits) -> its fuse in seconds, for every fused-only projectile; built per run.
_FUSES = {}
#: PROJ FormID (low 24 bits) -> its explosion's DATA.Damage, for every exploding projectile; built per run.
_BLASTS = {}
#: PROJ FormIDs (low 24 bits) of every lobber, which Skyrim never moves itself; built per run.
_LOBBERS = set()

#: Every mine and charge PROJ record (plugin and masters), which New Vegas's own triggers set off; built per run.
_MINES = []
#: The mine game settings the plugin or its masters author; built per run.
_MINE_SETTINGS = {}
#: GMSTs Projectile::CheckExplosionProximity (FalloutNV.exe 0x009c39e0) reads.
MINE_SETTING_NAMES = ('fMinesDelayMin', 'fMineExteriorRadiusMult', 'iProjectileMineShooterCanTrigger')

#: FO3/FNV PROJ DATA flags Explosion (it explodes) and Alt. Trigger (on its proximity or timer).
_FNV_FLAG_EXPLOSION = 0x02
_FNV_FLAG_EXPLOSION_ALT = _FNV_FLAG_EXPLOSION | 0x04
#: FNV PROJ DATA flag Detonates: with Explosion and no Alt. Trigger, only a detonator sets it off.
_FNV_FLAG_DETONATES = 0x400
#: FO3/FNV PROJ DATA type Lobber (Skyrim's GrenadeProjectile).
_FNV_TYPE_LOBBER = 2
#: A fused-only projectile's proximity: positive stops Skyrim's grenade exploding on contact (tes_runtime_guns#thrown).
FUSE_PROXIMITY = 1.0


def _records(by_type: dict, master_export: dict, sig: str):
    """The plugin's records of `sig`, then its masters'."""
    yield from by_type.get(sig, [])
    yield from values_of(master_export, sig)


def _formlist_members(by_type: dict, master_export: dict) -> dict:
    """{FLST FormID low 24 bits: [member FormIDs]} over plugin and masters."""
    out = {}
    for rec in _records(by_type, master_export, 'FLST'):
        members = []
        while f'LNAM[{len(members)}]' in rec:
            members.append(get_formid(rec, f'LNAM[{len(members)}]'))
        out[get_formid(rec, 'FormID') & 0xFFFFFF] = members
    return out


def index_gun_projectiles(by_type: dict, master_export: dict = None) -> int:
    """Map every ammo to the projectile the guns loading it fire most often.

    A gun's `NAM0` is an AMMO or a FLST of AMMOs; a list votes for each
    member. Reads the plugin's WEAPs and its masters'. Returns the number
    of ammo types indexed.
    See: docs/commentary/tes4_export_falloutnv.md#formlists
    """
    _AMMO_PROJECTILE.clear()
    _FORMLISTS.clear()
    _FUSES.clear()
    projectiles = list(_records(by_type, master_export, 'PROJ'))
    _index_blasts(projectiles, _records(by_type, master_export, 'EXPL'))
    _FUSES.update({get_formid(r, 'FormID') & 0xFFFFFF: get_float(r, 'DATA.AltTriggerTimer')
                   for r in projectiles if is_fused(r)})
    _LOBBERS.clear()
    _LOBBERS.update(get_formid(r, 'FormID') & 0xFFFFFF for r in projectiles
                    if get_int(r, 'DATA.Type') == _FNV_TYPE_LOBBER)
    _MINES[:] = [r for r in projectiles if is_mine(r) or is_charge(r)]
    _MINE_SETTINGS.clear()
    for rec in reversed(list(_records(by_type, master_export, 'GMST'))):
        if rec.get('EditorID') in MINE_SETTING_NAMES:
            _MINE_SETTINGS[rec['EditorID']] = float(rec['DATA.Value'])
    _FORMLISTS.update(_formlist_members(by_type, master_export))
    _AMMO_IDS.clear()
    _AMMO_IDS.update(get_formid(r, 'FormID') & 0xFFFFFF for r in _records(by_type, master_export, 'AMMO'))
    votes = {}
    for rec in _records(by_type, master_export, 'WEAP'):
        proj = get_formid(rec, 'DNAM.Projectile')
        for member in gun_ammo(rec) if proj else ():
            votes.setdefault(member & 0xFFFFFF, Counter())[proj] += 1
    for ammo, c in votes.items():
        _AMMO_PROJECTILE[ammo] = c.most_common(1)[0][0]
    return len(_AMMO_PROJECTILE)


def _index_blasts(projectiles: list, explosions) -> None:
    """Fill `_BLASTS` from each PROJ's DATA.Explosion and that EXPL's damage."""
    damage = {get_formid(r, 'FormID') & 0xFFFFFF: get_float(r, 'DATA.Damage') for r in explosions}
    _BLASTS.clear()
    _BLASTS.update({get_formid(r, 'FormID') & 0xFFFFFF: damage.get(get_formid(r, 'DATA.Explosion') & 0xFFFFFF, 0.0)
                    for r in projectiles if get_formid(r, 'DATA.Explosion')})


def blast_damage(proj: int) -> float:
    """The damage of the explosion a PROJ (plugin or master) sets off, 0 for none."""
    return _BLASTS.get(proj & 0xFFFFFF, 0.0)


def is_fused(rec: dict) -> bool:
    """Whether a PROJ is a lobber that explodes on its timer alone: Explosion and Alt. Trigger, no proximity."""
    flags = get_int(rec, 'DATA.Flags')
    return (get_int(rec, 'DATA.Type') == _FNV_TYPE_LOBBER
            and flags & _FNV_FLAG_EXPLOSION_ALT == _FNV_FLAG_EXPLOSION_ALT
            and get_float(rec, 'DATA.AltTriggerProximity') <= 0.0 < get_float(rec, 'DATA.AltTriggerTimer'))


def is_mine(rec: dict) -> bool:
    """Whether a PROJ waits for an actor in range: Explosion and Alt. Trigger with a proximity (0x009bdf80)."""
    flags = get_int(rec, 'DATA.Flags')
    return (flags & _FNV_FLAG_EXPLOSION_ALT == _FNV_FLAG_EXPLOSION_ALT
            and get_float(rec, 'DATA.AltTriggerProximity') > 0.0)


def is_charge(rec: dict) -> bool:
    """Whether a PROJ lies until its detonator is pressed: Explosion and Detonates, no Alt. Trigger (0x009c3190)."""
    return (get_int(rec, 'DATA.Flags') & (_FNV_FLAG_EXPLOSION_ALT | _FNV_FLAG_DETONATES)
            == _FNV_FLAG_EXPLOSION | _FNV_FLAG_DETONATES)


def mine_block(file_of) -> dict:
    """The guns sidecar's `mines` block: the authored settings and every mine and charge as {id, file, detonated}.
    See: docs/commentary/tes_runtime_guns.md#mines
    """
    return {**_MINE_SETTINGS,
            'projectiles': [_mine_row(rec, file_of) for rec in _MINES]}


def _mine_row(rec: dict, file_of) -> dict:
    """One mine or charge PROJ of the sidecar's `mines` block."""
    fid = get_formid(rec, 'FormID')
    return {'id': f'{fid & 0xFFFFFF:06X}', 'file': file_of(fid), 'detonated': int(is_charge(rec))}


def is_lobber(proj: int) -> bool:
    """Whether a PROJ (plugin or master) is a lobber: Skyrim's grenade, which flies only as a Havok body."""
    return proj & 0xFFFFFF in _LOBBERS


def fuse_seconds(proj: int) -> float:
    """The fuse of a fused-only projectile (plugin or master), 0 for any other."""
    return _FUSES.get(proj & 0xFFFFFF, 0.0)


def gun_ammo(rec: dict) -> list:
    """The AMMO FormIDs a FNV gun loads: its `NAM0`, expanded when a FLST.
    See: docs/commentary/tes4_export_falloutnv.md#formlists
    """
    ammo = get_formid(rec, 'NAM0')
    if not ammo:
        return []
    return _FORMLISTS.get(ammo & 0xFFFFFF, [ammo])


def is_junk_gun(rec: dict) -> bool:
    """Whether a gun throws junk: its ammo list starts with no AMMO (IsRockItLauncher, 0x00474a80).

    See: docs/commentary/tes_runtime_guns.md#junk-gun
    """
    members = _FORMLISTS.get(get_formid(rec, 'NAM0') & 0xFFFFFF)
    return bool(members) and members[0] & 0xFFFFFF not in _AMMO_IDS


def ammo_projectile(rec: dict) -> int:
    """The TES5 projectile of a FNV AMMO: its DAT2 one, else its guns', else 0."""
    own = get_formid(rec, 'DAT2.Projectile')
    if own:
        return own
    return _AMMO_PROJECTILE.get(get_formid(rec, 'FormID') & 0xFFFFFF, 0)


def gun_sound_subs(rec: dict, writer) -> bytes:
    """SNAM/XNAM/NAM7/TNAM/UNAM for a FNV gun, as its SOUNs' companion SNDRs."""
    subs = b''
    for sig in GUN_SOUND_SIGS:
        soun = get_formid(rec, sig)
        if soun:
            subs += pack_formid_subrecord(sig, writer.derive_formid('SNDR', soun))
    return subs


def gun_sheathe_sounds(rec: dict, writer) -> tuple:
    """(draw SNDR, sheathe SNDR) from the gun's NAM9/NAM8, 0 where unset."""
    return tuple(writer.derive_formid('SNDR', fid) if fid else 0
                 for fid in (get_formid(rec, 'NAM9'), get_formid(rec, 'NAM8')))


def convert_PROJ(rec: dict, writer=None) -> bytes:
    """A FNV PROJ as a TES5 PROJ of the same type, flags and flight data.

    TES5 DATA (92 bytes, wbDefinitionsTES5): 0 flags, 2 type, 4 gravity,
    8 speed, 12 range, 16 light, 20 flash light, 24 tracer chance (0),
    28/32 alt-trigger proximity (FUSE_PROXIMITY if fused or a charge)/timer,
    36 explosion, 40 sound, 44 flash time, 48 fade, 52 impact force (0 on a
    beam), 56/60 countdown/disable sound, 72 collision radius, 80 relaunch.
    See: docs/commentary/tes4_export_falloutnv.md#no-tracers
    See: docs/commentary/tes_runtime_guns.md#beam-impact-force
    """
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    subs += pack_obnd(*(get_int(rec, f'OBND.{k}') for k in
                        ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2')))
    if get_str(rec, 'FULL'):
        subs += pack_string_subrecord('FULL', get_str(rec, 'FULL'))
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    fnv_flags = get_int(rec, 'DATA.Flags')
    gravity = (0.0 if fnv_flags & _FNV_FLAG_HITSCAN
               else get_float(rec, 'DATA.Gravity'))
    ptype = get_int(rec, 'DATA.Type', 1)
    if ptype == _FNV_TYPE_CONTINUOUS_BEAM:
        ptype = _BEAM
    data = bytearray(92)
    charge = is_charge(rec)
    struct.pack_into('<HH', data, 0, fnv_flags & _SHARED_FLAGS | (_FNV_FLAG_EXPLOSION_ALT if charge else 0), ptype)
    struct.pack_into('<fff', data, 4, gravity,
                     get_float(rec, 'DATA.Speed', 3600.0),
                     max(get_float(rec, 'DATA.Range'), 60000.0))
    struct.pack_into('<II', data, 16, get_formid(rec, 'DATA.Light'), 0)
    struct.pack_into('<fff', data, 24, 0.0,
                     FUSE_PROXIMITY if is_fused(rec) or charge else get_float(rec, 'DATA.AltTriggerProximity'),
                     get_float(rec, 'DATA.AltTriggerTimer'))
    struct.pack_into('<II', data, 36, get_formid(rec, 'DATA.Explosion'),
                     sndr_of(writer, get_formid(rec, 'DATA.Sound')))
    struct.pack_into('<fff', data, 44,
                     get_float(rec, 'DATA.MuzzleFlashDuration'),
                     get_float(rec, 'DATA.FadeDuration', 0.5),
                     0.0 if ptype == _BEAM else get_float(rec, 'DATA.ImpactForce', 1.0))
    struct.pack_into('<II', data, 56, sndr_of(writer, get_formid(rec, 'DATA.CountdownSound')),
                     sndr_of(writer, get_formid(rec, 'DATA.DisableSound')))
    struct.pack_into('<f', data, 72, 0.5)
    struct.pack_into('<f', data, 80, 0.25)
    subs += pack_subrecord('DATA', bytes(data))
    subs += pack_string_subrecord('NAM1', prefix_path(get_str(rec, 'NAM1')))
    subs += pack_subrecord('VNAM', struct.pack('<I', get_int(rec, 'VNAM', 1)))
    return pack_record('PROJ', get_formid(rec, 'FormID'),
                       get_int(rec, 'RecordFlags'), subs)


def sndr_of(writer, soun: int) -> int:
    """The companion SNDR of a SOUN link, 0 for none."""
    return writer.derive_formid('SNDR', soun) if soun and writer else 0
