"""Scene-graph methods of NIF blocks: tree search, children, controllers, extra data, transforms, palettes, splines.

Ported from PyFFI 2.2.3 (BSD; see PYFFI_LICENSE.rst). `HELPERS` maps each struct name to its methods for
``nifcore``; `self._ns` is the native NifFormat namespace.

See: docs/commentary/asset_convert_nif_core.md#ported-helpers
"""

import logging

#: Spline offsets equal to this mark a channel with no keys.
_NO_KEYS = 65535

# ---------------------------------------------------------------------------
# Tree search
# ---------------------------------------------------------------------------


def _matches(block, block_name, block_type) -> bool:
    """Whether `block` has `block_name` (if given) and is a `block_type` (if given)."""
    if block_type and not isinstance(block, block_type):
        return False
    if block_name:
        try:
            return block_name == block.name
        except AttributeError:
            return False
    return bool(block_type)


def find(self, block_name=None, block_type=None):
    """The first block at or below self (depth first) with `block_name` and/or of `block_type`, or None."""
    if _matches(self, block_name, block_type):
        return self
    for child in self.get_refs():
        found = child.find(block_name, block_type)
        if found:
            return found
    return None


def find_chain(self, block, block_type=None):
    """[self, ..., block] along references (only through `block_type` blocks), or [] when unreachable."""
    if self is block:
        return [self]
    for child in self.get_refs():
        if block_type and not isinstance(child, block_type):
            continue
        chain = child.find_chain(block, block_type)
        if chain:
            return [self] + chain
    return []


# ---------------------------------------------------------------------------
# Children, controllers, extra data
# ---------------------------------------------------------------------------


def add_child(self, child, front=False):
    """Append `child` to the children (or put it first with `front`), unless it is already one."""
    if child in self.children:
        return
    count = self.num_children
    self.num_children = count + 1
    self.children.update_size()
    if not front:
        self.children[count] = child
        return
    for i in range(count, 0, -1):
        self.children[i] = self.children[i - 1]
    self.children[0] = child


def get_children(self):
    """The children as a list."""
    return [child for child in self.children]


def set_children(self, childlist):
    """Replace the children with `childlist`."""
    self.num_children = len(childlist)
    self.children.update_size()
    for i, child in enumerate(childlist):
        self.children[i] = child


def remove_child(self, child):
    """Remove `child` (by identity) from the children."""
    self.set_children([other for other in self.get_children() if other is not child])


def add_controller(self, ctrlblock):
    """Append `ctrlblock` to the controller chain and make self its target."""
    if not self.controller:
        self.controller = ctrlblock
    else:
        last = self.controller
        while last.next_controller:
            last = last.next_controller
        last.next_controller = ctrlblock
    ctrlblock.target = self


def add_extra_data(self, extrablock):
    """Append `extrablock` to the extra data list and to the end of the extra data chain."""
    count = self.num_extra_data_list
    self.num_extra_data_list = count + 1
    self.extra_data_list.update_size()
    self.extra_data_list[count] = extrablock
    if not self.extra_data:
        self.extra_data = extrablock
        return
    last = self.extra_data
    while last.next_extra_data:
        last = last.next_extra_data
    last.next_extra_data = extrablock


def get_extra_datas(self):
    """Every extra data block: the list, then chain members the list lacks."""
    xtras = [xtra for xtra in self.extra_data_list]
    xtra = self.extra_data
    while xtra:
        if xtra not in self.extra_data_list:
            xtras.append(xtra)
        xtra = xtra.next_extra_data
    return xtras


# ---------------------------------------------------------------------------
# Transforms
# ---------------------------------------------------------------------------


def _set_srt(target, mat):
    """Set `target`'s scale, rotation and translation fields from a Matrix44."""
    scale, rotation, translation = mat.get_scale_rotation_translation()
    target.scale = scale
    for f in ('m_11', 'm_12', 'm_13', 'm_21', 'm_22', 'm_23', 'm_31', 'm_32', 'm_33'):
        setattr(target.rotation, f, getattr(rotation, f))
    target.translation.x = translation.x
    target.translation.y = translation.y
    target.translation.z = translation.z


def _srt_matrix(self):
    """Scale, rotation and translation as one Matrix44."""
    mat = self._ns.Matrix44()
    mat.set_scale_rotation_translation(self.scale, self.rotation, self.translation)
    return mat


def av_get_transform(self, relative_to=None):
    """The local transform as a Matrix44, or the transform relative to the ancestor block `relative_to`."""
    m = _srt_matrix(self)
    if not relative_to:
        return m
    chain = relative_to.find_chain(self, block_type=self._ns.NiAVObject)
    if not chain:
        raise ValueError('cannot find a chain of NiAVObject blocks between %s and %s.'
                         % (self.name, relative_to.name))
    for block in reversed(chain[1:-1]):
        m *= block.get_transform()
    return m


def _skin_transform_of(self):
    """The transform of a block's `skin_transform` as a Matrix44."""
    return self.skin_transform.get_transform()


def _set_skin_transform_of(self, mat):
    """Set a block's `skin_transform` from a Matrix44."""
    self.skin_transform.set_transform(mat)


# ---------------------------------------------------------------------------
# Controller links and string palettes
# ---------------------------------------------------------------------------


def _palette_string(self, offset):
    """The string at `offset` in the link's palette; b'' for offset -1 or no palette."""
    if offset == -1 or not self.string_palette:
        return b''
    return self.string_palette.palette.get_string(offset)


def get_node_name(self):
    """The controlled node's name, inline or from the palette."""
    return self.node_name if self.node_name else _palette_string(self, self.node_name_offset)


def get_controller_type(self):
    """The controller type name, inline or from the palette."""
    return self.controller_type if self.controller_type else _palette_string(self, self.controller_type_offset)


def palette_get_string(self, offset):
    """The NUL-terminated string at `offset` (warns when no string starts there)."""
    if offset >= len(self.palette):
        raise ValueError('StringPalette: getting string at %i but palette is only %i long'
                         % (offset, len(self.palette)))
    end = self.palette.find(b'\x00', offset)
    if offset > 0 and self.palette[offset - 1:offset] != b'\x00':
        logging.getLogger('nif.stringpalette').warning(
            'StringPalette: no string starts at offset %i (string is %s, preceeding character is %s)'
            % (offset, self.palette[offset:end], self.palette[offset - 1:offset]))
    return self.palette[offset:end]


def palette_clear(self):
    """Empty the palette."""
    self.palette = b''
    self.length = 0


# ---------------------------------------------------------------------------
# B-spline keys
# ---------------------------------------------------------------------------


def _control_points(data, offset, num_elements, element_size, points):
    """Tuples of `element_size` control points from `offset`."""
    for element in range(num_elements):
        yield tuple(points[offset + element * element_size + i] for i in range(element_size))


def get_float_data(self, offset, num_elements, element_size):
    """The float control points as tuples."""
    return _control_points(self, offset, num_elements, element_size, self.float_control_points)


def get_short_data(self, offset, num_elements, element_size):
    """The short control points as tuples."""
    return _control_points(self, offset, num_elements, element_size, self.short_control_points)


def get_comp_data(self, offset, num_elements, element_size, bias, multiplier):
    """The short control points as floats: bias + x * multiplier / 32767."""
    for key in self.get_short_data(offset, num_elements, element_size):
        yield tuple(bias + x * multiplier / 32767.0 for x in key)


def _spline_keys(self, offset, element_size, compressed=None):
    """The keys of one channel (none when its offset is 65535 or data is missing); `compressed`=(bias, mult)."""
    if offset == _NO_KEYS or not self.basis_data or not self.spline_data:
        return
    count = self.basis_data.num_control_points
    if compressed is None:
        yield from self.spline_data.get_float_data(offset, count, element_size)
    else:
        yield from self.spline_data.get_comp_data(offset, count, element_size, *compressed)


def _channels(compressed):
    """get_translations/get_rotations/get_scales of a (compressed) B-spline transform interpolator."""
    def keys(self, name, size):
        """One channel's keys."""
        extra = (getattr(self, name + '_bias'), getattr(self, name + '_multiplier')) if compressed else None
        return _spline_keys(self, getattr(self, name + '_offset'), size, extra)

    def scales(self):
        """The scale keys as single values."""
        for key in keys(self, 'scale', 1):
            yield key[0]
    return {'get_translations': lambda s: keys(s, 'translation', 3),
            'get_rotations': lambda s: keys(s, 'rotation', 4), 'get_scales': scales}


#: {struct name: {method name: function}} installed by ``nifcore``.
HELPERS = {
    'NiObject': {'find': find, 'find_chain': find_chain},
    'NiNode': {'add_child': add_child, 'get_children': get_children, 'set_children': set_children,
               'remove_child': remove_child},
    'NiObjectNET': {'add_controller': add_controller, 'add_extra_data': add_extra_data,
                    'get_extra_datas': get_extra_datas},
    'NiAVObject': {'get_transform': av_get_transform, 'set_transform': _set_srt},
    'SkinTransform': {'get_transform': _srt_matrix, 'set_transform': _set_srt},
    'SkinData': {'get_transform': _skin_transform_of, 'set_transform': _set_skin_transform_of},
    'NiSkinData': {'get_transform': _skin_transform_of, 'set_transform': _set_skin_transform_of},
    'ControllerLink': {'get_node_name': get_node_name, 'get_controller_type': get_controller_type},
    'StringPalette': {'get_string': palette_get_string, 'clear': palette_clear},
    'NiBSplineData': {'get_float_data': get_float_data, 'get_short_data': get_short_data,
                      'get_comp_data': get_comp_data},
    'NiBSplineTransformInterpolator': _channels(False),
    'NiBSplineCompTransformInterpolator': _channels(True),
}
