"""Trigger boxes only an actor sets off take a mesh twin no spell touches."""

import io

import pytest

from asset_convert.nif import trigger_volume
from asset_convert.nif.nifcore import NifFormat
from tes5_import.base import actor_triggers

ACTORS = {'player', 'playerref', 'mq08guardref'}


def _volume(layer=12, drawn=None, body=False):
    """A one-phantom mesh, with an optional drawn shape and rigid body."""
    data = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    root = NifFormat.NiNode()
    holder = NifFormat.bhkSPCollisionObject()
    holder.body = NifFormat.bhkSimpleShapePhantom()
    holder.body.havok_col_filter.layer = layer
    holder.body.shape = NifFormat.bhkBoxShape()
    holder.target = root
    root.collision_object = holder
    children = []
    if drawn:
        shape = NifFormat.NiTriShape()
        shape.name = drawn
        children.append(shape)
    if body:
        node = NifFormat.NiNode()
        node.collision_object = NifFormat.bhkCollisionObject()
        node.collision_object.body = NifFormat.bhkRigidBody()
        children.append(node)
    root.num_children = len(children)
    root.children.update_size()
    for i, child in enumerate(children):
        root.children[i] = child
    data.roots = [root]
    data.blocks = list(root.tree())
    return data


@pytest.mark.parametrize('kwargs, expected', [
    ({}, True), ({'drawn': b'EditorMarker:0'}, True), ({'drawn': b'Fire'}, False),
    ({'body': True}, False), ({'layer': 14}, False)])
def test_trigger_volume(kwargs, expected):
    """Only an undrawn, bodiless mesh on the trigger layer is a volume."""
    assert trigger_volume.is_trigger_volume(_volume(**kwargs)) is expected


def test_twin_moves_only_its_own_layer(tmp_path):
    """The twin is on the actor zone; the mesh keeps the trigger layer."""
    data = _volume()
    assert trigger_volume.write_actor_twin(data, str(tmp_path / 'trigzone01.nif'))
    twin = NifFormat.Data()
    twin.read(io.BytesIO((tmp_path / 'trigzone01_actorzone.nif').read_bytes()))
    layers = [[int(b.havok_col_filter.layer) for b in d.blocks if isinstance(b, NifFormat.bhkSimpleShapePhantom)]
              for d in (data, twin)]
    assert layers == [[12], [22]]


@pytest.mark.parametrize('script, expected', [
    ('begin OnTrigger player\nend', True),
    ('Begin OnTriggerActor\nend', True),
    ('begin onTriggerMob\nend\nbegin GameMode\nend', True),
    ('begin OnTrigger MQ08GuardRef\nend\nbegin OnTrigger, Player\nend', True),
    ('begin OnTrigger\nend', False),
    ('begin OnTrigger CrystalRef\nend', False),
    ('begin OnTrigger player\nend\nbegin OnMagicEffectHit\nend', False),
    ('begin OnHitWith\nend', False),
    ('begin GameMode\nend', False),
    (';begin OnTrigger player\nbegin OnActivate\nend', False)])
def test_fires_for_actors_only(script, expected):
    """A script qualifies when an actor raises every trigger block it has."""
    assert actor_triggers.fires_for_actors_only(script, ACTORS) is expected


def test_index_points_the_activator_at_the_twin(monkeypatch):
    """The base with the player's script takes the twin, one that reacts to anything keeps its mesh."""
    monkeypatch.setattr(actor_triggers, '_mesh_is',
                        lambda test, model, roots: test is actor_triggers.is_trigger_volume_nif)
    by_type = {'SCPT': [{'FormID': '0000000A', 'SCTX': 'begin OnTrigger player\nend'},
                        {'FormID': '0000000B', 'SCTX': 'begin OnTrigger\nend'}],
               'ACTI': [{'FormID': f'0000000{i}', 'SCRI': f'0000000{s}', 'Model.MODL': 'T/zone.nif'}
                        for i, s in ((1, 'A'), (2, 'B'))]}
    assert actor_triggers.index_actor_triggers(by_type, None, []) == 1
    assert [actor_triggers.trigger_model(r) for r in by_type['ACTI']] == ['T/zone_actorzone.nif', 'T/zone.nif']
