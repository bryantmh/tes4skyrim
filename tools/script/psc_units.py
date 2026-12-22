"""Papyrus sources split into functions and events, each with a fingerprint and the functions it calls.

`parse(text)` reads one script: its name, parent, imports, script-level variables (type and declaration
fingerprint) and its units, keyed `<state>.<name>` (state '' outside any state), each with a fingerprint of its
comment-free text, the identifiers it uses, and its calls as `[receiver, function]`. A receiver names the script it
calls into wherever the source declares it: a parameter, local or script variable's type, a cast, or a script name
itself; '' is a bare call, 'parent' a call to the parent's version. `scan(folder)` parses every `.psc` of an output
folder, loose or archived.
See: docs/plans/e2e_blast_radius_and_proof.md#3-run-exactly-the-cases-a-change-reaches
"""
import hashlib
import os
import re
from concurrent.futures import ProcessPoolExecutor

from asset_convert.sources import output_files

SCRIPTNAME = re.compile(r'^scriptname\s+(\w+)(?:\s+extends\s+(\w+))?', re.I)
IMPORT = re.compile(r'^import\s+(\w+)', re.I)
STATE = re.compile(r'^(?:auto\s+)?state\s+(\w+)', re.I)
END_STATE = re.compile(r'^endstate\b', re.I)
UNIT = re.compile(r'^(?:\w+(?:\[\])?\s+)?(function|event)\s+(\w+)\s*\(([^)]*)\)(.*)$', re.I)
END_UNIT = re.compile(r'^end(?:function|event)\b', re.I)
NATIVE = re.compile(r'\bnative\b', re.I)
#: A declaration `Type name ...` (a property's `Property` word skipped).
DECLARE = re.compile(r'^(\w+)(?:\[\])?\s+(?:property\s+)?(\w+)\b', re.I)
CALL = re.compile(r'(?<![\w.])(?:([A-Za-z_]\w*)\s*\.\s*)?([A-Za-z_]\w*)\s*\(')
CAST_CALL = re.compile(r'\bas\s+(\w+)\s*\)\s*\.\s*(\w+)\s*\(', re.I)
IDENT = re.compile(r'[A-Za-z_]\w*')
STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
#: A string literal (kept) or a `;` line comment (dropped).
COMMENT = re.compile(r'("(?:[^"\\]|\\.)*")|;.*')
#: Words that look like a declaration's type or a call but are neither.
KEYWORDS = frozenset({'if', 'elseif', 'else', 'endif', 'while', 'endwhile', 'return', 'property', 'function',
                      'event', 'endfunction', 'endevent', 'as', 'new', 'not', 'self', 'parent', 'none', 'true',
                      'false', 'state', 'endstate', 'import', 'scriptname'})


def code_lines(text: str) -> list:
    """The script's lines without comments (`;`, `;/.../;`, `{...}`) or blanks, whitespace collapsed."""
    text = re.sub(r'\{[^}]*\}', ' ', re.sub(r';/.*?/;', ' ', text, flags=re.S))
    lines = (' '.join(COMMENT.sub(lambda m: m.group(1) or '', raw).split()) for raw in text.split('\n'))
    return [line for line in lines if line]


def declared(text: str) -> dict:
    """{name: type} of a `Type name` declaration in `text`, lowercase; {} when it is none."""
    found = DECLARE.match(text)
    if not found or found.group(1).lower() in KEYWORDS:
        return {}
    return {found.group(2).lower(): found.group(1).lower()}


def unit_calls(lines: list, params: str, script_vars: dict) -> list:
    """`[receiver, function]` of every call in a unit's `lines`, receivers resolved through declared types."""
    types = dict(script_vars)
    for param in params.split(','):
        types.update(declared(param.strip()))
    calls = []
    for line in lines:
        types.update(declared(line))
        bare = STRING.sub('""', line)
        calls += [[cast.lower(), name.lower()] for cast, name in CAST_CALL.findall(bare)]
        calls += [['' if r.lower() == 'self' else types.get(r.lower(), r.lower()), n.lower()]
                  for r, n in CALL.findall(bare) if n.lower() not in KEYWORDS]
    return calls


def fingerprint(lines: list) -> str:
    """A short hash of normalized lines."""
    return hashlib.sha1('\n'.join(lines).lower().encode('utf-8')).hexdigest()[:16]


def parse(text: str) -> dict:
    """One script's name, parent, imports, variables and units (see the module doc)."""
    script = {'name': '', 'parent': '', 'imports': [], 'vars': {}, 'units': {}}
    state, unit, body = '', None, []
    for line in code_lines(text):
        if unit is None:
            unit, state = header_line(script, line, state)
        elif END_UNIT.match(line):
            finish_unit(script, unit, body)
            unit, body = None, []
        else:
            body.append(line)
    return script


def header_line(script: dict, line: str, state: str) -> tuple:
    """Reads one line outside any unit: (the unit it opens or None, the state now in force)."""
    opened = UNIT.match(line)
    if opened:
        unit = {'key': '%s.%s' % (state, opened.group(2).lower()), 'params': opened.group(3), 'line': line}
        if not NATIVE.search(opened.group(4)):
            return unit, state
        finish_unit(script, unit, [])
        return None, state
    if STATE.match(line):
        return None, STATE.match(line).group(1).lower()
    if END_STATE.match(line):
        return None, ''
    named = SCRIPTNAME.match(line)
    if named:
        script['name'], script['parent'] = named.group(1).lower(), (named.group(2) or '').lower()
    elif IMPORT.match(line):
        script['imports'].append(IMPORT.match(line).group(1).lower())
    else:
        script['vars'].update({name: [kind, fingerprint([line])] for name, kind in declared(line).items()})
    return None, state


def finish_unit(script: dict, unit: dict, body: list) -> None:
    """Stores one unit's fingerprint, identifiers and calls."""
    types = {name: kind for name, (kind, _hash) in script['vars'].items()}
    script['units'][unit['key']] = {
        'hash': fingerprint([unit['line']] + body),
        'names': sorted({w.lower() for line in body for w in IDENT.findall(STRING.sub('""', line))}),
        'calls': unit_calls(body, unit['params'], types),
    }


def unit_name(key: str) -> str:
    """The function or event name of a unit key `<state>.<name>`."""
    return key.split('.', 1)[1]


def changed_units(old: dict, new: dict) -> set:
    """(script, function) pairs that differ between two scans; (script, '') when the script itself changed.

    A unit changes when its fingerprint does or a script variable it uses was redeclared; a script whose parent or
    imports changed, or that is new or gone, changes in every unit.
    """
    out = set()
    for name in old.keys() | new.keys():
        was, now = old.get(name), new.get(name)
        if not was or not now or (was['parent'], was['imports']) != (now['parent'], now['imports']):
            keys = set((was or {}).get('units', {})) | set((now or {}).get('units', {}))
            out |= {(name, '')} | {(name, unit_name(k)) for k in keys}
            continue
        redeclared = {v for v in was['vars'].keys() | now['vars'].keys() if was['vars'].get(v) != now['vars'].get(v)}
        out |= {(name, '')} if redeclared else set()
        for key in was['units'].keys() | now['units'].keys():
            before, after = was['units'].get(key), now['units'].get(key)
            if (before or {}).get('hash') != (after or {}).get('hash') or redeclared & set((after or before)['names']):
                out.add((name, unit_name(key)))
    return out


def lineage(scripts: dict, name: str) -> list:
    """`name` and its ancestors among `scripts`, nearest first."""
    chain = []
    while name in scripts and name not in chain:
        chain.append(name)
        name = scripts[name]['parent']
    return chain


def target(scripts: dict, defines: dict, caller: str, receiver: str, function: str) -> str:
    """The script whose `function` a call in `caller` runs; '' when it is none of `scripts`."""
    if receiver == '':
        chain = lineage(scripts, caller) + scripts[caller]['imports']
    elif receiver == 'parent':
        chain = lineage(scripts, caller)[1:]
    else:
        chain = lineage(scripts, receiver)
    return next((name for name in chain if function in defines.get(name, ())), '')


def reached_scripts(scripts: dict, changed: set) -> set:
    """Scripts that run changed code: each changed pair's script, every caller of a changed function, transitively,
    and each descendant that inherits a changed function without overriding it."""
    defines = {name: {unit_name(k) for k in s['units']} for name, s in scripts.items()}
    callers, children = {}, {}
    for name, script in scripts.items():
        children.setdefault(script['parent'], []).append(name)
        for key, unit in script['units'].items():
            for receiver, function in unit['calls']:
                found = target(scripts, defines, name, receiver, function)
                callers.setdefault((found, function), set()).add((name, unit_name(key)))
    seen, todo = set(), list(changed)
    while todo:
        pair = todo.pop()
        if pair in seen:
            continue
        seen.add(pair)
        todo += callers.get(pair, ())
        todo += [(child, pair[1]) for child in children.get(pair[0], ()) if pair[1] not in defines.get(child, ())]
    return {name for name, _function in seen}


def parse_source(src) -> dict:
    """`parse` of one `output_files` source."""
    return parse(output_files.read_source(src).decode('utf-8', errors='replace'))


def scan(folder) -> dict:
    """{script name: parse} for every `.psc` under output folder `folder`, loose or archived."""
    sources = list(output_files.files_under(folder, '.psc').values())
    if not sources:
        return {}
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
        parsed = list(pool.map(parse_source, sources, chunksize=64))
    return {script['name']: script for script in parsed if script['name']}
