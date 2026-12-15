"""FO3/FNV shapes that fade through their material alpha blend without an NiAlphaProperty.

See: docs/commentary/asset_convert_falloutnv.md#material-alpha-blend
"""

from asset_convert.nif.nifcore import NifFormat

#: NiAlphaProperty flags: blending on, SRC_ALPHA (6) source, INV_SRC_ALPHA (7) destination.
FADE_BLEND_FLAGS = 0x00ED


def _controllers(prop):
    """Every controller on `prop`'s chain."""
    ctrl = prop.controller
    while ctrl is not None:
        yield ctrl
        ctrl = ctrl.next_controller


def _fades(material) -> bool:
    """True when the material's alpha is below 1 or an NiAlphaController animates it."""
    return material.alpha < 1.0 or any(isinstance(c, NifFormat.NiAlphaController) for c in _controllers(material))


def _add_property(shape, prop) -> None:
    """Append `prop` to the shape's property list."""
    shape.num_properties += 1
    shape.properties.update_size()
    shape.properties[shape.num_properties - 1] = prop


def blend_faded_shapes(data) -> int:
    """Give every unblended shape whose material alpha fades the blend the Fallout engine draws it with.

    Returns the number of shapes changed.
    """
    added = 0
    for root in data.roots:
        for shape in (b for b in (root.tree() if root else ()) if isinstance(b, NifFormat.NiGeometry)):
            props = [p for p in shape.properties if p is not None]
            material = next((p for p in props if isinstance(p, NifFormat.NiMaterialProperty)), None)
            if material is None or any(isinstance(p, NifFormat.NiAlphaProperty) for p in props):
                continue
            if _fades(material):
                alpha = NifFormat.NiAlphaProperty()
                alpha.flags = FADE_BLEND_FLAGS
                _add_property(shape, alpha)
                added += 1
    return added
