"""Redguard's inland water and shore: where it runs, how it falls, and the land under it."""

import io
from types import SimpleNamespace

import numpy as np

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.water_surface import Surface, volume_nif, water_nif
from asset_convert.nif.waterfall import waterfall_nif
from tes4_export.redguard_falls import CHURN, CHURN_WIDTH, fall_effects, falling_rows, foam_ribbon, ground_at, model_fall
from tes4_export.redguard_foam import Rock, stream_foam
from tes4_export.redguard_formats import HEIGHT_TABLE, WLD_SIZE
from tes4_export.redguard_ground import WATER_KEY, whole_shares
from tes4_export.redguard_model import Face, Model
from tes4_export.redguard_shore import SEA_FLOOR, SHOAL, sea_share, shape_shore, shoals, vertex_heights
from tes4_export.redguard_springs import LIP, spring
from tes4_export.redguard_streams import DEEP, Streams, finer_land, ground_grid
from tes4_export.redguard_water import BASIN, SAME_LEVEL, WaterExport, dry_model, lay_bed

ROCK, WATER = 4, 0


def _world(channel: dict, bank: int = 1000):
    """A WLD of rock at `bank` with water squares {(row, column): height of its corners}."""
    height = np.full((WLD_SIZE, WLD_SIZE), HEIGHT_TABLE.index(bank), np.uint8)
    tile = np.full((WLD_SIZE, WLD_SIZE), ROCK, np.uint8)
    for (z, x), level in channel.items():
        height[z:z + 2, x:x + 2] = HEIGHT_TABLE.index(level)
        tile[z, x] = WATER
    return SimpleNamespace(height=bytearray(height.tobytes()), texture=bytearray(tile.tobytes()))


def _stream():
    """A stream running west down from 400 to 200, a step a square, then level."""
    levels = {x: 400 - 40 * max(0, 65 - x) for x in range(60, 80)}
    return Streams(_world({(50, x): level for x, level in sorted(levels.items(), reverse=True)}))


def test_a_stream_runs_downhill_along_its_texture():
    """Every node's flow points west, and the texture's V rises that way."""
    streams = _stream()
    land = streams.cut_bed(np.full((513, 513), 1000.0))
    reach, = streams.reaches(land)
    middle = [node for _, x, node in reach.squares if 62 <= x <= 77]
    assert (reach.flow[middle, 0] < -0.95).all()
    assert (np.diff(reach.uvs[middle, 1]) < 0).all()
    assert (np.diff(reach.points[middle, 2]) > -0.5).all()


def _crest():
    """A stream level at 400 that falls to the sea at its east end and runs down to it in the west."""
    levels = {**{(50, x): 400 for x in range(66, 71)}, **{(50, x): 400 - 40 * (66 - x) for x in range(57, 66)}}
    return Streams(_world({(50, 71): 0, (50, 72): 0, (50, 56): 0, (50, 55): 0, **levels}))


def test_water_parts_only_at_a_spring():
    """On a crest between two outlets every square runs away from the spring, whose rocks and water stand beside it."""
    streams = _crest()
    land = streams.cut_bed(np.full((513, 513), 1000.0))
    reach, = streams.reaches(land)
    at = reach.spring[1]
    ways = {x: reach.flow[node, 0] for _, x, node in reach.squares if x != at}
    assert all(way > 0.9 if x > at else way < -0.9 for x, way in ways.items())
    rocks, fall = spring(reach, finer_land(land[::-1]))
    assert len(rocks) > 3 and np.isclose(fall.lip[2] - fall.foot, LIP)


def test_a_blind_channel_is_the_source():
    """Water comes in at the blind end of a channel and needs no spring, whichever ways it then parts."""
    level = {**{(50, x): 400 for x in range(56, 71)}, **{(z, 63): 400 for z in range(45, 50)}}
    streams = Streams(_world({(50, 71): 0, (50, 72): 0, (50, 55): 0, (50, 54): 0, **level}))
    reach, = streams.reaches(streams.cut_bed(np.full((513, 513), 1000.0)))
    assert reach.spring is None
    assert all(reach.flow[node, 1] < -0.9 for z, x, node in reach.squares if z < 49)


def test_a_streams_depth_is_in_its_alpha():
    """The shader takes depth from the vertices: none at the banks and never over Skyrim's own deepest."""
    streams = _stream()
    reach, = streams.reaches(streams.cut_bed(np.full((513, 513), 1000.0)))
    middle = [node for _, x, node in reach.squares if 62 <= x <= 77]
    assert np.allclose(reach.alpha[middle], DEEP, atol=0.02) and reach.alpha.min() == 0


def test_a_rock_leaves_a_wake_downstream():
    """The water is white round a rock and behind it, and not as far before it; the foam ends at nothing on every side."""
    streams = _stream()
    reach, = streams.reaches(streams.cut_bed(np.full((513, 513), 1000.0)))
    node = next(node for _, x, node in reach.squares if x == 70)
    x, y = reach.points[node, :2]
    foam = stream_foam(reach, [Rock(np.array([x, y]), 40.0)])

    def white(dx):
        """The whitest foam near a point `dx` east of the rock."""
        return foam.white[np.abs(foam.points[:, :2] - (x + dx, y)).max(1) < 20].max(initial=0)
    assert white(-90) > 0.2 and white(-90) > 5 * white(110)
    sides = np.sort(np.concatenate([foam.quads[:, [k, (k + 1) % 4]] for k in range(4)]), 1)
    pairs, count = np.unique(sides, axis=0, return_counts=True)
    assert foam.white[pairs[count == 1]].max() < 0.1


def test_the_texture_is_never_mirrored():
    """Where a level ring's flow divides, both arms keep the one handedness of Skyrim's water.

    A quad where two arms meet at a bank may have no texture slope at all, never a mirrored one."""
    ring = [(z, x) for z in range(50, 61) for x in range(50, 71) if z in (50, 60) or x in (50, 70)]
    out = {(55, 71): 360, (55, 72): 320, (55, 73): 280, (55, 74): 0, (55, 49): 360, (55, 48): 320, (55, 46): 0}
    streams = Streams(_world({**{square: 400 for square in ring}, (55, 47): 280, **out}))
    reach, = streams.reaches(np.full((513, 513), -1000.0))
    corner, uv = reach.points[reach.quads][..., :2], reach.uvs[reach.quads]
    sides = np.stack([corner[:, 1] - corner[:, 0], corner[:, 3] - corner[:, 0]], 1)
    turned = np.linalg.det(np.linalg.solve(sides, np.stack([uv[:, 1] - uv[:, 0], uv[:, 3] - uv[:, 0]], 1)))
    assert len(reach.falls) == 2
    assert np.median(turned) < 0
    assert turned.max() < -np.median(turned) / 100


def test_the_bed_is_cut_inside_the_stream_only():
    """The middle of a straight stream goes under its water; its banks and the land beyond stay."""
    streams = _stream()
    land = vertex_heights(ground_grid(_world({(50, x): 400 - 40 * max(0, 65 - x) for x in range(79, 59, -1)}))[0])
    cut = streams.cut_bed(land)[::-1]
    reach, = streams.solved
    along = np.arange(126, 154)
    assert (cut[101, along] < reach.surface[202, 2 * along] - 40).all()
    assert (cut[98, along] == land[::-1][98, along]).all()


def test_a_stream_falls_into_the_sea():
    """The ground past a stream's lip at the sea is under it one vertex out, and the lip itself stays."""
    streams = Streams(_world({(50, 61): 0, (50, 60): 0, **{(50, x): 160 for x in range(70, 61, -1)}}))
    land = streams.cut_bed(np.full((513, 513), 500.0))
    north, (reach,) = land[::-1], streams.reaches(land)
    assert len(reach.falls) == 1
    assert (north[100:103, 122:124] < -100).all() and (north[100:103, 124] > 0).all()


def test_a_fall_is_the_streams_own_water():
    """A fall starts at every point of its stream's edge, over its whole width, and both its sides end in the ground."""
    levels = {(z, x): 160 for z in (50, 51) for x in range(70, 61, -1)}
    world = _world({(51, 61): 0, (51, 60): 0, (50, 60): 0, (50, 61): 0, **levels})
    world.texture[50 * WLD_SIZE + 61] = world.texture[50 * WLD_SIZE + 60] = ROCK
    streams = Streams(world)
    land = streams.cut_bed(np.full((513, 513), 500.0))
    reach, = streams.reaches(land)
    (fall, rows), = reach.falls
    lip = 62 * 256 - 32768
    edge = {tuple(p) for p in reach.points[np.unique(reach.quads)].tolist() if p[0] == lip}
    assert edge == {tuple(p) for p in fall.edge.tolist()}
    assert np.ptp(fall.edge[1:-1, 1]) >= 512
    assert rows.met.all()
    ground = ground_at(finer_land(land[::-1]), rows.points[1:, [0, -1], :2])
    assert (ground >= rows.points[1:, [0, -1], 2]).all()
    assert rows.points[-1, :, 2].max() < fall.foot
    down = reach.quads[(reach.points[reach.quads][..., 0] < lip - 1).any(1)]
    assert len(down) == (len(rows.points) - 1) * (len(fall.edge) - 1)


def test_a_lake_does_not_fall_over_its_whole_shore():
    """A fall takes in the squares beside it whose ground touches the drop, and the high banks past them stay."""
    levels = {(z, x): 160 for z in range(48, 55) for x in range(70, 61, -1)}
    streams = Streams(_world({(51, 61): 0, (51, 60): 0, **levels}))
    assert np.argwhere(streams.sea & ~streams.water).tolist() == [[50, 61], [52, 61]]


def test_a_fall_with_no_bank_gets_one():
    """Where low ground lies beside a fall, land is raised for its water to meet all the way down."""
    channel = {(50, 61): 0, (50, 60): 0, **{(50, x): 160 for x in range(70, 61, -1)}}
    streams = Streams(_world(channel))
    land = np.full((513, 513), 500.0)
    land[:, :124] = 0
    (_, rows), = streams.reaches(streams.cut_bed(land))[0].falls
    assert rows.met.all()


def test_a_waterfalls_foam_comes_and_goes():
    """The foam starts and ends at nothing, is whitest at the foot, and its texture runs down over all layers."""
    fall = model_fall([np.array([(0, 0, 100), (0, 128, 100), (90, 128, 0), (90, 0, 0.0)])])
    ground = np.full((1025, 1025), -50.0)
    ribbon = foam_ribbon(fall, falling_rows(fall, ground), ground)
    assert ribbon.foam[:, [0, -1]].max() == 0
    assert ribbon.foam[[0, -1]].max() == 0 and 6 <= ribbon.foam[:, 2].argmax() <= 13
    assert (np.diff(ribbon.along, axis=0) > 0).all()
    data = NifFormat.Data()
    data.read(io.BytesIO(waterfall_nif(ribbon)))
    shapes = [b for b in data.roots[0].tree() if isinstance(b, NifFormat.NiTriShape)]
    assert [shape.bs_properties[0].controller.target is shape.bs_properties[0] for shape in shapes] == [True] * 3


def test_a_fall_lands_in_the_water_below():
    """The pool runs in under the fall over both its steep squares, and the cliff stands at the lip."""
    pool = {(50, x): 40 for x in range(52, 60)}
    top = {(50, x): 680 for x in range(70, 61, -1)}
    streams = Streams(_world({**pool, (50, 60): 40, (50, 61): 360, **top}))
    land = streams.cut_bed(np.full((513, 513), 900.0))
    north, (fall,) = land[::-1], [fall for reach in streams.reaches(land) for fall, _ in reach.falls]
    assert streams.steep[50, 60:62].all() and fall.foot == 48
    assert (north[101, 121:124] < 0).all() and north[101, 124] > 600


def test_water_does_not_surface_past_a_bank():
    """Low ground beyond a stream's bank stays dry."""
    streams = _stream()
    land = np.full((513, 513), 1000.0)
    land[::-1][104:107] = 0
    reach, = streams.reaches(streams.cut_bed(land))
    assert reach.points[np.unique(reach.quads[(reach.alpha[reach.quads] > 0).any(1)]), 1].min() > 32768 - 51.5 * 256


def test_no_grass_stands_in_a_stream():
    """The land under a stream and a vertex round it is marked, and land farther off is not."""
    streams = _stream()
    under = streams.under_water(streams.cut_bed(np.full((513, 513), 1000.0)))[::-1]
    assert under[100:103, 126:154].all()
    assert not under[:95].any() and not under[108:].any()


def test_a_stepped_bank_is_rounded():
    """Water passes where a stream's squares only touch at a corner, and the step's outer corner is dry."""
    steps = {(50 + (x > 70), x): 400 for x in range(60, 80)}
    world = _world(steps)
    streams = Streams(world)
    land = vertex_heights(ground_grid(world)[0])
    cut = streams.cut_bed(land)[::-1]
    water = streams.solved[0].surface[204, 284]
    assert cut[102, 142] < water - 10
    assert cut[100, 142] >= water


def test_low_water_joined_to_high_is_inland():
    """A stream's last squares at 40 belong to it; the same water alone by the sea does not."""
    joined = Streams(_world({(50, 60): 120, (50, 61): 80, (50, 62): 40}))
    alone = Streams(_world({(50, 62): 40}))
    assert joined.inland.sum() > alone.inland.sum() == 0


def test_a_square_is_split_from_northwest_to_southeast():
    """One low corner to the northeast leaves the southwest half of its square flat; one to the northwest does not."""
    grid = np.zeros((WLD_SIZE + 1, WLD_SIZE + 1))
    grid[10, 11] = grid[20, 20] = -400
    north = vertex_heights(grid)[::-1]
    assert north[21, 21] == 0
    assert north[41, 41] == -200


def test_the_shore_crosses_the_sea_level_and_cliffs_stay():
    """A beach at the sea's own level slopes through it; a cliff at the water keeps its height."""
    sea = np.zeros((WLD_SIZE, WLD_SIZE), bool)
    sea[:, 100:] = True
    land = np.zeros((513, 513))
    land[:, 201:] = SEA_FLOOR
    land[300:, :201] = 480.0
    shaped = shape_shore(land, sea_share(sea), np.zeros(land.shape, bool))
    assert shaped[100, 198] > 0 > shaped[100, 202]
    assert shaped[100, 260] == SEA_FLOOR
    assert (shaped[300:, :201] == 480.0).all()


def _box(x: float, y: float, size: float, bottom: float) -> tuple:
    """(faces, points) of an upright square tube, its lower edge at `bottom`."""
    ring = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
    points = [(*p, z) for z in (bottom, bottom + 300) for p in ring]
    return [SimpleNamespace(vertices=[i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i]) for i in range(4)], points


def test_the_sea_is_shallow_only_under_what_stands_in_it():
    """A post lifts the floor of its own square, a rock all of its inside; a plank over the water or a fish in it, none."""
    post, rock, plank = _box(32, 32, 64, 4), _box(2048, 0, 1000, 4), _box(-4096, 0, 64, 90)
    under = shoals([post, rock, plank, _box(-8192, 0, 64, -900)])
    assert under[256:258, 256:258].all() and under[:, 250:264].sum() == 4
    assert under[256:264, 272:280].all()
    assert not under[:, :250].any()
    sea = np.ones((WLD_SIZE, WLD_SIZE), bool)
    shaped = shape_shore(np.full(under.shape, SEA_FLOOR), sea_share(sea), under)
    assert (shaped[under] == SHOAL).all() and (shaped[~under] == SEA_FLOOR).all()


def test_painted_water_becomes_the_bank_ground():
    """The bed takes the commonest ground at the water's edge that grows no grass."""
    shares = np.zeros((64, 9, 9), np.float32)
    shares[2, :, :5] = 1
    shares[7, :3, 5], shares[WATER_KEY, 3:, 5], shares[WATER_KEY, :, 6:] = 1, 1, 1
    shares[7, 3:, 5], shares[WATER_KEY, 3:, 5] = 0.5, 0.5
    under = np.zeros(shares.shape[1:], bool)
    under[0, 0] = True
    lay_bed(shares, {2}, under)
    assert not shares[WATER_KEY].any()
    assert (shares[2, 0, 0], shares[7, 0, 0]) == (0, 1)
    shares[2, 0, 0], shares[7, 0, 0] = 1, 0
    assert (shares[7, :, 6:] == 1).all() and (shares[2, :, :5] == 1).all()


def test_no_ground_shows_by_rounding():
    """Blends fill all 255 parts, so a base of no share shows nowhere, and it takes what the others leave."""
    whole = whole_shares(np.array([[0.0, 0.0, 0.2], [1 / 3, 0.5, 0.3], [1 / 3, 0.5, 0.1], [1 / 3, 0.0, 0.0]]))
    assert (whole.sum(0) == 255).all()
    assert whole[0].tolist() == [0, 0, 153]


def _model(*pictures):
    """A model of one flat square face per picture."""
    faces = [Face([0, 1, 2, 3], False, 0, *p, raw=[], uv=[(0, 0)] * 4) for p in pictures]
    return Model('v4.0', [(0, 0, 0), (9, 0, 0), (9, 0, 9), (0, 0, 9)], faces)


def test_model_water_sinks_and_falls_go():
    """Standing water becomes a floor of the model's own stone below it, falling water goes, dry models stay as is."""
    pool = dry_model(_model((119, 16), (134, 6)))
    floor = pool.faces[1]
    assert (floor.bank, floor.image) == (119, 16)
    assert {pool.vertices[v][1] for v in floor.vertices} == {BASIN}
    assert dry_model(_model((3, 0), (3, 1))) is None
    dry = _model((119, 16))
    assert dry_model(dry) is dry


def test_a_stream_rock_stands_on_the_bed():
    """The foam painted round a rock becomes its stone, its outer edge down on the bed and its inner one in place."""
    rock = Face([0, 1, 2], False, 0, 310, 4, [(0.0, 0.0)] * 3, [(0.0, 0.0)] * 3)
    ring = Face([1, 2, 3], False, 0, 311, 0, [(0.0, 0.0)] * 3, [(0.0, 0.0)] * 3)
    model = Model('ROCK', [(0, -8, 0), (20, 8, 0), (0, 8, 20), (30, 10, 30)], [rock, ring])
    rooted = dry_model(model)
    assert {(face.bank, face.image) for face in rooted.faces} == {(310, 4)}
    assert [y for _, y, _ in rooted.vertices] == [-8, 8, 8, 70]


def test_a_waterfall_model_gives_its_fall():
    """The falling faces' top is the lip, their foot the landing; foam lies along the whole landing."""
    sheet = [np.array([(0, 0, 800), (0, 250, 800), (50, 250, 760), (50, 0, 760.0)]),
             np.array([(50, 0, 760), (50, 250, 760), (90, 250, 200), (90, 0, 200.0)])]
    fall = model_fall(sheet)
    assert (fall.lip[2], fall.foot) == (800, 200)
    assert fall.heading[0] > 0.99
    assert fall.edge[:, 0].max() < 1 and np.ptp(fall.edge[:, 1]) == 250
    splashes = [e for e in fall_effects(fall, falling_rows(fall, np.zeros((1025, 1025)))) if e.form == CHURN]
    assert len(splashes) * splashes[0].scale * CHURN_WIDTH >= 250


def test_a_sloping_stream_stands_at_its_highest_water():
    """The game measures depth from a water mesh's origin: a lower one shows the stream's upper end as clear."""
    placed, reach = [], _stream().reaches(np.full((513, 513), -1000.0))[0]
    export = WaterExport(None, 'ISLAND', None, None)
    export._surface = lambda key, surface, at: placed.append((surface.points[:, 2].max(), at[2]))
    export._square = lambda z, x, level: None
    export._stream(reach)
    assert max(abs(top) for top, _ in placed) < 1e-6
    assert abs(max(z for _, z in placed) - reach.points[reach.quads][..., 2].max()) < 1e-6


def test_nobody_swims_on_a_slope():
    """The game takes how deep a swimmer is from where a volume's reference stands: every square has one, none of them
    over the water drawn there."""
    levels, reach = {}, _stream().reaches(np.full((513, 513), -1000.0))[0]
    export = WaterExport(None, 'ISLAND', None, None)

    def surface(_key, drawn, at):
        """Keep the level of each square in the mesh's volume."""
        levels.update({(round(at[0] + x), round(at[1] + y)): at[2] for x, y, *_ in drawn.boxes})

    export._surface = surface
    export._square = lambda z, x, level: levels.update({(x * 256 + 128 - 32768, 32768 - z * 256 - 128): level})
    export._stream(reach)
    assert len(levels) == len(reach.squares)
    points = reach.points[np.unique(reach.quads[:reach.level])]
    for (x, y), level in levels.items():
        drawn = points[(np.abs(points[:, :2] - (x, y)) <= 128).all(1), 2]
        assert level <= drawn.min() + SAME_LEVEL


def test_a_water_mesh_is_little_endian():
    """The game misreads a Skyrim NIF whose header says big endian, and crashes on loading it."""
    square = np.array([[0, 0, 0], [100, 0, 0], [100, 100, 0], [0, 100, 0.0]])
    raw = water_nif(Surface(square, square[:, :2] / 100, np.ones(4), np.array([[0, 1, 2], [0, 2, 3]]),
                            [(50, 50, 0, 50, 50, 60)]))
    data = NifFormat.Data()
    data.read(io.BytesIO(raw))
    assert data.header.endian_type == 1
    assert any(isinstance(b, NifFormat.BSWaterShaderProperty) for b in data.roots[0].tree())


def test_a_bare_volume_has_a_child():
    """The game reads a placed water's first child unchecked, so a volume with none crashes it."""
    data = NifFormat.Data()
    data.read(io.BytesIO(volume_nif((0.0, 0.0, 0.0, 128.0, 128.0, 60.0))))
    root = data.roots[0]
    assert root.num_children == 1 and root.children[0] is not None
    assert root.collision_object.body.shape.num_sub_shapes == 1
