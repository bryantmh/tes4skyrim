"""`GetCurrentAIPackage <op> <type-code>`: the source returns the running package's type; Papyrus only the package.

See: docs/commentary/script_convert.md#package-type-tests
"""

from script_convert import resolve_name as _resolve_name
from script_convert.constants import safe_property_name

#: The source engine's Dialogue package type: both people in a conversation run one.
DIALOGUE_PACKAGE_TYPE = 15


def packages_of_type(sc, xref, ref_name: str, pkg_type: int) -> list:
    """PACK EditorIDs of type `pkg_type` the named actor (or a bare call's script owners) lists; [] if unresolved."""
    if not xref:
        return []
    if ref_name and not _resolve_name.names_self(sc, ref_name):
        return xref.get_actor_packages_of_type(ref_name, pkg_type)
    if sc.edid:
        return xref.get_script_owner_packages_of_type(sc.edid, pkg_type)
    return []


def package_type_test(sc, xref, recv, actor: str, op: str, code: int):
    """The test over the actor's own packages of type `code` (`==` ORs, `!=` ANDs); None if it has none.

    An actor in a scene runs no package of its own, as a source conversation
    gave both its people a Dialogue package.
    See: docs/commentary/script_convert.md#package-type-tests
    """
    packs = packages_of_type(sc, xref, recv, code)
    if not packs:
        return None
    terms = []
    for edid in packs:
        prop = safe_property_name(edid)
        sc.property_refs[prop] = 'Package'
        terms.append(f'{actor}.GetCurrentPackage() {op} {prop}')
    chain = '(' + (' || ' if op == '==' else ' && ').join(terms) + ')'
    scene = f'{actor}.GetCurrentScene()'
    if (op == '==') == (code == DIALOGUE_PACKAGE_TYPE):
        return f'({scene} || {chain})'
    return f'(!{scene} && {chain})'
