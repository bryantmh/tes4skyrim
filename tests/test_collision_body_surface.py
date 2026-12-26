"""A moving body keeps the friction and bounce its author set (docs/commentary/asset_convert_collision.md#authored-damping)."""
import pytest

from asset_convert.collision import collision


@pytest.mark.parametrize('authored, written', [(0.3, 0.5), (0.30000001, 0.5), (1.0, 1.0), (0.05, 0.05)])
def test_only_the_exporter_default_becomes_the_standard(authored, written):
    """0.3 is what the exporter leaves; any other value was chosen."""
    assert collision._authored_surface(authored, 0.5) == written
