"""AI package wiring for converted actors.

TES4 PACK records are now really converted (see pack_converter.py), so an actor
keeps its OWN packages: the PKID list is the TES4 AIPackage list, in TES4 order,
because Skyrim — like Oblivion — runs the first package whose conditions pass.
Order is behaviour, not decoration.

Two things still come from vanilla:

* DPLT — the default package LIST every vanilla actor carries underneath its
  own packages (the fallback that keeps an actor doing *something* when none of
  its own packages apply).
* Creatures — their own packages come first, like an NPC's, then
  DefaultMasterPackageCreature, the one package every vanilla creature carries,
  for when none of their own apply.

Quest packages are NOT in the actor's PKID list: they hang off a QUST reference
alias (ALPC), which is how they outrank the standing schedule.  See pack_aliases.
"""

from ..base.master_export import values_of
from ..base.text_reader import get_formid, get_int

# Vanilla Skyrim.esm records (master index 0 — written unremapped)
PKID_CREATURE_MASTER = 0x0010F2A5   # PACK DefaultMasterPackageCreature
DPLT_CREATURE_LIST = 0x0010F2A6     # FLST DefaultMasterPackageListCreature
PKID_NPC_SANDBOX = 0x000BFB6B       # PACK DefaultSandboxCurrentLocation1024
DPLT_NPC_LIST = 0x00021E81          # FLST DefaultMasterPackageList

CSTY_DEFAULT = 0x0000003D           # CSTY DefaultCombatstyle
CSTY_ANIMAL = 0x00057BE8            # CSTY csWolf (vanilla wolf/dog ZNAM)
CLAS_CREATURE_PREDATOR = 0x000131E6  # CLAS EncClassAnimalPredator (wolf...)
CLAS_CREATURE_CASTER = 0x00039D30    # CLAS EncClassBanditWizard (atronach)

# fid_low24 -> TES4 PKDT.Type, built once per import run (Phase 0g)
_PACK_TYPES = {}

# Packages that belong to a quest and therefore live on a QUST alias (ALPC)
# instead of the actor's PKID list.  Populated from the PackagePlan.
_QUEST_PACKAGES = set()

#: This run's stand-still FLST (stand_still.create_stand_still); [0] until set.
_STAND_STILL = [0]


def set_stand_still_list(fid: int) -> None:
    """Register this run's stand-still FLST."""
    _STAND_STILL[0] = fid


def stand_still_list() -> int:
    """The DPLT that leaves an actor standing where it is."""
    return _STAND_STILL[0]


def load_package_types(by_type: dict, master_export: dict = None) -> None:
    """Phase 0g: index the TES4 PACK records by PKDT.Type.

    `master_export` is the MASTERS' export records ({FormID hex -> record},
    OverrideContext.master_export) and is REQUIRED for a plugin with masters:
    an actor in a dependent plugin routinely carries MASTER-owned packages
    (Morrowind_ob's chargen guard ends on Oblivion.esm's
    aaaDefaultStayAtCurrentLocation).  Indexing only the current plugin leaves
    every such package with type -1, so it can be neither classified nor
    correctly ordered against the actor's own.

    Keys are the REMAPPED FormID, matching `PackagePlan.owner_quest` and the
    actor's converted AIPackage list (both come from get_formid()).
    """
    _PACK_TYPES.clear()
    sources = [by_type.get('PACK', []), values_of(master_export, 'PACK')]
    n_master = 0
    for i, src in enumerate(sources):
        for rec in src:
            try:
                fid = get_formid(rec, 'FormID')
            except ValueError:
                continue
            # The plugin's own record wins when it overrides a master's.
            if i and fid in _PACK_TYPES:
                continue
            _PACK_TYPES[fid] = get_int(rec, 'PKDT.Type', -1)
            n_master += i
    print(f'  Package types: {len(_PACK_TYPES)} TES4 packages indexed'
          + (f' ({n_master} from masters)' if n_master else ''))


def set_quest_packages(pack_fids) -> None:
    """Register the packages that are attached via QUST aliases."""
    _QUEST_PACKAGES.clear()
    _QUEST_PACKAGES.update(pack_fids)


#: quest package fid -> its unowned own-list copy (own_copies.plan_own_copies).
_OWN_COPIES = {}


def set_own_copies(copies: dict) -> None:
    """Register this run's own-list copies of quest packages."""
    _OWN_COPIES.clear()
    _OWN_COPIES.update(copies)


def own_copy(pack_fid: int) -> int:
    """The own-list copy of quest package `pack_fid`, or 0."""
    return _OWN_COPIES.get(pack_fid, 0)


def own_list(pack_fids) -> list:
    """`pack_fids` for an actor's PKID: a quest package as its own-list copy, dropped without one."""
    return [own_copy(f) if f in _QUEST_PACKAGES else f for f in pack_fids
            if f not in _QUEST_PACKAGES or own_copy(f)]


def is_quest_package(pack_fid: int) -> bool:
    """True if this package reaches its actor through a QUST alias (ALPC).

    Such a package must NEVER appear in an NPC's PKID list -- xEdit rejects it
    outright ("package is owned by quest <X> and cannot be assigned to an npc
    record") and the engine wedges at the main menu resolving it.  Read by
    both the normal converter (npc_packages) and the OVERRIDE path
    (override_builder._rebuild_packages), which cannot derive the answer from
    the master for a package the plugin itself newly quest-owns.
    """
    return pack_fid in _QUEST_PACKAGES


# source pack fid -> [chain pack fid, ...]: a hunt expanded into a Follow
# chain (pack_converter.hunt_chain_targets).  The chain runs BEFORE its source
# in every list that carried the source.
_PACKAGE_CHAINS = {}


def set_package_chains(chains: dict) -> None:
    _PACKAGE_CHAINS.clear()
    _PACKAGE_CHAINS.update(chains)


def authored_packages(rec: dict) -> list:
    """The actor's TES4 AIPackage list, in authored order."""
    return [get_formid(rec, f'AIPackage[{i}]')
            for i in range(get_int(rec, 'AIPackageCount'))]


def default_package_list(pack_fids, standing_list: int) -> int:
    """DPLT: hold in place when every authored package is quest-owned, else `standing_list`.

    Oblivion leaves an actor with no valid package standing where it is.
    See: docs/commentary/tes5_import_package.md#quest-only-actors-hold-in-place
    """
    fids = [f for f in pack_fids if f]
    if fids and all(f in _QUEST_PACKAGES for f in fids):
        return stand_still_list()
    return standing_list


def npc_packages(pack_fids) -> list:
    """The PKID list for a converted NPC: its own packages, in TES4 order.

    A quest package reaches the actor through the quest's alias (ALPC); here it
    is its unowned own-list copy, when it has one, in the same place. Compared on
    the full remapped FormID (low 24 bits collided with a master's package).
    See: docs/commentary/tes5_import_package.md#own-list-copies
    """
    out = []
    for f in pack_fids:
        if f in _QUEST_PACKAGES and own_copy(f):
            out.append(own_copy(f))
        if not f or f in _QUEST_PACKAGES:
            continue
        out.extend(c for c in _PACKAGE_CHAINS.get(f, ()) if c not in
                   _QUEST_PACKAGES)
        out.append(f)
    return out
