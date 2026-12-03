"""Morrowind carried lights: which models a hand holds, and how one sits in Skyrim's.

Morrowind hangs a carried light on the shield's own `Shield Bone` (OpenMW
`npcanimation.cpp`, `PRT_Shield`), shifted by its `BoneOffset` node so the
model's origin lands at the knuckles, and the light points along +Z. Skyrim
holds a light on `SHIELD`, origin at the knuckles too, pointing along +Y
(vanilla `torch.nif`, and Oblivion's torches). The one model is also the
placed and dropped light, so its placements turn back by the same rotation.
See: docs/commentary/asset_convert_armor.md#morrowind-held-lights
"""

import json
from pathlib import Path

import numpy as np

from asset_convert import paths
from asset_convert.character.wearable_plan import iter_records, norm_model_path
from core.plugin_masters import export_source

#: LIGH DATA flag Can Be Carried (TES3, TES4 and TES5 agree).
CAN_CARRY = 0x2

#: The Morrowind node a carried light hangs on, written as the mesh's Prn.
HELD_LIGHT_PRN = 'Shield Bone'

#: The held light's axis in Skyrim's SHIELD frame (vanilla torch.nif's flame direction).
_SKYRIM_LIGHT_AXIS = np.array([0.0, 1.0, 0.0])

_ROTATION: list = []


def can_carry(rec: dict) -> bool:
    """Whether a LIGH record is a light the player can pick up."""
    return bool(int(rec.get('DATA.Flags', '0') or 0) & CAN_CARRY)


def held_light_models(export_dir) -> set:
    """Mesh-relative paths of every carriable LIGH model of a TES3 export; empty for any other."""
    if export_source(str(export_dir)) != 'TES3':
        return set()
    return {norm_model_path(model) for rec in iter_records(Path(export_dir) / 'LIGH.txt')
            if can_carry(rec) and (model := rec.get('Model.MODL', '').strip())}


def held_light_rotation() -> np.ndarray:
    """3x3 row-vector rotation from a Morrowind light's frame onto Skyrim's SHIELD frame.

    Rows are where Morrowind's X, Y, Z land: Z (the light's axis) onto
    Skyrim's light axis, and X (hand to elbow in `Shield Bone`'s frame) onto
    Skyrim's hand-to-elbow direction, measured from the skeleton.
    See: docs/commentary/asset_convert_armor.md#morrowind-held-lights
    """
    if not _ROTATION:
        with open(paths.GENERATED / 'skeleton_bones_skyrim_male.json') as f:
            bones = {k: np.array(v, dtype=np.float64) for k, v in json.load(f).items()}
        elbow = ((bones['NPC L Forearm [LLar]'][3, :3] - bones['NPC L Hand [LHnd]'][3, :3])
                 @ np.linalg.inv(bones['SHIELD'][:3, :3]))
        elbow -= (elbow @ _SKYRIM_LIGHT_AXIS) * _SKYRIM_LIGHT_AXIS
        elbow /= np.linalg.norm(elbow)
        _ROTATION.append(np.stack([elbow, np.cross(_SKYRIM_LIGHT_AXIS, elbow), _SKYRIM_LIGHT_AXIS]))
    return _ROTATION[0]
