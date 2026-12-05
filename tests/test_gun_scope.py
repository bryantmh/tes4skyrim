"""FO3/FNV scoped guns and heavy guns: which WEAPs get a scope picture, where it ships, the host movie that loads
it, and the Handle (2 Hand) anim type counting as a gun."""

from asset_convert.ui import swf
from asset_convert.ui.scope_falloutnv import HOST_MOVIE, host_movie, model_key, scope_movie_path
from tes5_import.record_types.equipment_falloutnv import is_gun, refine_anim_type
from tes5_import.base.equivalents import WEAPON_ANIM_CROSSBOW
from tes5_import.record_types.scope_falloutnv import scope_model


class TestScopeNames:
    def test_model_key_is_the_archive_key(self):
        """Authored model paths become lowercase single-backslash keys under meshes."""
        assert model_key('Interface\\\\HUD\\\\MilDotScope.NIF') == 'meshes\\interface\\hud\\mildotscope.nif'
        assert model_key('meshes/Interface/HUD/x.nif') == 'meshes\\interface\\hud\\x.nif'

    def test_picture_ships_per_plugin(self):
        """Each plugin ships its own copy, so two games' same-named scopes never overwrite each other."""
        assert scope_movie_path('FalloutNV.esm', 'Interface\\HUD\\MilDotScope.NIF') == \
            'TESRuntime/Scopes/FalloutNV/mildotscope.swf'

    def test_only_a_has_scope_gun_names_its_model(self):
        """Flags1 bit 0x04 (Has Scope) decides; MOD3 alone does not."""
        assert scope_model({'DNAM.Flags1': '68', 'MOD3': 'Interface\\HUD\\MilDotScope.NIF'})
        assert scope_model({'DNAM.Flags1': '64', 'MOD3': 'Interface\\HUD\\MilDotScope.NIF'}) == ''


class TestHostMovie:
    def test_host_loads_the_variable_it_watches(self):
        """The host's script loads `_root.scopeMovie` into `holder` when it changes."""
        movie = swf.Swf.parse(host_movie())
        actions = b''.join(t.data for t in movie.tags if t.code == swf.TAG_DO_ACTION)
        for name in (b'scopeMovie', b'loadMovie', b'holder', b'onEnterFrame'):
            assert name in actions
        assert HOST_MOVIE == 'fallout_scope.swf'


class TestHeavyGuns:
    def test_handle_two_hand_is_a_gun(self):
        """Anim type 8 (Handle, the flamer and minigun) converts as a crossbow like every other gun class."""
        rec = {'DNAM.FalloutAnimType': '8'}
        assert is_gun(rec)
        assert refine_anim_type(rec, 5) == WEAPON_ANIM_CROSSBOW

    def test_melee_is_not_a_gun(self):
        """Hand to hand and melee keep their own type."""
        assert not is_gun({'DNAM.FalloutAnimType': '2'})
        assert refine_anim_type({'DNAM.FalloutAnimType': '2'}, 5) == 5
