"""An `evp` whose block then changes a variable the actor's packages test picks before the block goes on.

See: docs/commentary/script_convert.md#evp-picks-before-the-script-goes-on
"""
import re
import struct

from tes5_import.base.text_reader import unescape_value

#: CTDA function indices whose first parameter owns a script variable: GetScriptVariable (ref), GetQuestVariable (quest).
_VAR_FUNCS = (53, 79)
#: A converted evp on a named actor: `X.EvaluatePackage()` or `(X as Actor).EvaluatePackage()`.
_EVP = re.compile(r'^(?P<pad>\s*)(?:\((?P<cast>\w+) as Actor\)|(?P<name>\w+))\.EvaluatePackage\(\)\s*$')
#: A plain write to a variable of the script.
_WRITE = re.compile(r'^(?P<pad>\s*)(?P<var>\w+) = ')
#: Lines that close the block an evp sits in.
_BLOCK_ENDS = ('endif', 'else', 'elseif', 'endwhile', 'endevent', 'endfunction')


# ---------------------------------------------------------------------------
# What each package tests
# ---------------------------------------------------------------------------

def _var_tables(scripts: list) -> dict:
    """SCPT FormID (upper hex) -> {variable index: lowercase name}."""
    out = {}
    for rec in scripts:
        table, i = {}, 0
        while f'Variable[{i}].Index' in rec:
            name = rec.get(f'Variable[{i}].Name')
            if name:
                table[int(rec[f'Variable[{i}].Index'])] = name.lower()
            i += 1
        out[rec.get('FormID', '').upper()] = table
    return out


def owner_script(xref, owner: str) -> str:
    """FormID of the script a GetScriptVariable ref or GetQuestVariable quest runs."""
    return xref.record_scri.get(xref.record_base.get(owner, owner), '').upper()


def _pack_tests(rec: dict, xref, tables: dict) -> set:
    """(script EditorID, variable), lowercase, that the package's conditions read."""
    tests, i = set(), 0
    while (raw := rec.get(f'Condition[{i}].Raw')) is not None:
        i += 1
        data = bytes.fromhex(raw)
        if len(data) < 20 or struct.unpack_from('<H', data, 8)[0] not in _VAR_FUNCS:
            continue
        owner, index = struct.unpack_from('<II', data, 12)
        script = owner_script(xref, f'{owner:08X}')
        name = tables.get(script, {}).get(index)
        if name:
            tests.add((xref.script_formid_to_edid.get(script, '').lower(), name))
    return tests


def package_tests(packs: list, scripts: list, xref) -> dict:
    """PACK FormID -> {(script EditorID, variable)} its conditions read; packages that read none are left out."""
    tables = _var_tables(scripts)
    out = {}
    for rec in packs:
        tests = _pack_tests(rec, xref, tables)
        if tests:
            out[rec['FormID'].upper()] = tests
    return out


def tested_vars(xref, script_edid: str, actor: str) -> set:
    """Variables of `script_edid` (lowercase) that the packages of the actor named `actor` test."""
    script = script_edid.lower()
    packs = xref.actor_packages.get(xref.actor_formid(actor), ())
    return {var for pack in packs for owner, var in xref.package_tests.get(pack.upper(), ())
            if owner == script}


# ---------------------------------------------------------------------------
# The converted evp picks at once
# ---------------------------------------------------------------------------

def _block_writes(lines: list, start: int, depth: int, tested: set) -> bool:
    """Whether a line from `start` on, in the same block at indent `depth`, writes one of `tested`."""
    for line in lines[start:]:
        words = line.split()
        pad = len(line) - len(line.lstrip())
        if words and (pad < depth or (pad == depth and words[0].lower() in _BLOCK_ENDS)):
            return False
        write = _WRITE.match(line)
        if write and len(write.group('pad')) == depth and write.group('var').lower() in tested:
            return True
    return False


def pick_before_flip(lines: list, xref, script_edid: str) -> list:
    """`lines` with each evp the same block follows with a write its actor's packages test made `EvaluateNow`.

    Skyrim's EvaluatePackage only flags the actor's next AI update, so a pick
    that needs the value before the write would never see it.
    See: docs/commentary/script_convert.md#evp-picks-before-the-script-goes-on
    """
    out = list(lines)
    for i, line in enumerate(lines):
        evp = _EVP.match(line)
        if not evp:
            continue
        name = evp.group('cast') or evp.group('name')
        tested = tested_vars(xref, script_edid, name)
        if tested and _block_writes(lines, i + 1, len(evp.group('pad')), tested):
            arg = f'{name} as Actor' if evp.group('cast') else name
            out[i] = f"{evp.group('pad')}TES4Polyfill.EvaluateNow({arg})"
    return out


# ---------------------------------------------------------------------------
# The picked package runs to its end
# ---------------------------------------------------------------------------

#: A TES4 `Ref.evp` / `Ref.EvaluatePackage` line; group 1 is the reference.
_SRC_EVP = re.compile(r'^\s*(\w+)\.(?:evp|evaluatepackage)\b', re.I)
#: A TES4 `set var to` of the script's own variable; group 1 is the variable.
_SRC_SET = re.compile(r'^\s*set\s+(\w+)\s+to\b', re.I)
#: TES4 lines that end the block a statement sits in, at its own depth.
_SRC_ENDS = re.compile(r'^\s*(?:else|elseif|end)\b', re.I)
#: TES4 PKDT.Type of a Travel, which completes on arrival.
_TRAVEL = 6


def _depth_step(line: str, depth: int) -> int:
    """`depth` after `line`: +1 on `if`, -1 on `endif`, -1 too when an `else`/`elseif`/`end` closes depth 0."""
    if re.match(r'^\s*if\b', line, re.I):
        return depth + 1
    if re.match(r'^\s*endif\b', line, re.I) or (not depth and _SRC_ENDS.match(line)):
        return depth - 1
    return depth


def _block_sets(lines: list, start: int) -> list:
    """Own variables the lines from `start` on set before their block ends, nested blocks included."""
    depth, sets = 0, []
    for line in lines[start:]:
        depth = _depth_step(line, depth)
        if depth < 0:
            break
        write = _SRC_SET.match(line)
        if write:
            sets.append(write.group(1).lower())
    return sets


def evp_flips(scripts: list) -> set:
    """(script EditorID, reference, variable), lowercase, for each TES4 `Ref.evp` its block follows with `set variable`."""
    out = set()
    for rec in scripts:
        edid = rec.get('EditorID', '').lower()
        lines = [line.split(';', 1)[0] for line in unescape_value(rec.get('SCTX', '')).splitlines()]
        for i, line in enumerate(lines):
            evp = _SRC_EVP.match(line)
            if evp:
                out.update((edid, evp.group(1).lower(), var) for var in _block_sets(lines, i + 1))
    return out


def held_picks(packs: list, scripts: list, xref) -> set:
    """Low-24 FormIDs of the packages an evp picks just before its block flips a variable they test.

    Oblivion keeps a picked package until it completes; Skyrim drops it when a
    condition turns false, so these are written Must Complete. Travels only: they
    complete on arrival, where a Follow or Wander would hold the actor for good.
    See: docs/commentary/script_convert.md#evp-picks-before-the-script-goes-on
    """
    tests = package_tests(packs, scripts, xref)
    held = set()
    for script, ref, var in evp_flips(scripts):
        for pack in xref.actor_packages.get(xref.actor_formid(ref), ()):
            if (script, var) in tests.get(pack.upper(), ()) and xref.pack_type.get(pack) == _TRAVEL:
                held.add(int(pack, 16) & 0xFFFFFF)
    return held
