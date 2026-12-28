"""Judges one creature's traced fight: did it get stuck, reach and hurt the player, use its own weapons and spells.

See: docs/commentary/headless_testing.md#creature-sweep
"""
import math

#: Attack states (Actor state word 1, top four bits): idle, and the bow's draw to release.
NO_ATTACK, BOW = 0, range(8, 14)
#: A caster at or past this state is charging, holding or releasing a spell.
CASTING = 1
#: Game seconds: standing without acting, and holding one attack or cast state, past which a creature is stuck.
INERT, HELD = 8.0, 8.0
#: World units a creature moves between samples it counts as standing, and how near it must come beyond its reach.
STILL_SPEED, NEAR = 15.0, 220.0
#: The share of the chase distance even a slow creature closes in the time it gets.
CLOSED = 0.5
#: The bare-hands weapon.
UNARMED = 0x1F4


def attack_state(sample: dict) -> int:
    """The engine's attack state."""
    return sample['state'][0] >> 28


def distance(sample: dict) -> float:
    """Creature to player."""
    return math.dist(sample['pos'], sample['player'])


def longest(samples: list, holds) -> tuple:
    """(game seconds, start) of the longest run of samples whose `holds` key stays equal and not None."""
    best, begun, key = (0.0, 0.0), 0.0, None
    for sample in samples:
        now = holds(sample)
        if now != key:
            begun, key = sample['t'], now
        if key is not None and sample['t'] - begun > best[0]:
            best = (round(sample['t'] - begun, 1), round(begun - samples[0]['t'], 1))
    return best


def entries(samples: list, active) -> int:
    """How many times `active` turned true."""
    flags = [bool(active(sample)) for sample in samples]
    return sum(1 for before, now in zip([False] + flags, flags) if now and not before)


def mark_speed(samples: list, window: float = 0.5) -> None:
    """Writes each sample's ground speed over the last `window` game seconds."""
    first = 0
    for sample in samples:
        while samples[first]['t'] < sample['t'] - window:
            first += 1
        past = samples[first]
        span = sample['t'] - past['t']
        sample['speed'] = math.dist(sample['pos'][:2], past['pos'][:2]) / span if span > 0.1 else STILL_SPEED


def inert(sample: dict):
    """True for a creature standing still that neither attacks nor casts, else None."""
    busy = attack_state(sample) or max(sample['cast']) >= CASTING or sample['speed'] >= STILL_SPEED
    return None if busy else True


def held_still(sample: dict, state: int):
    """`state` while the creature stands in it, else None: one walking with its bow drawn is not stuck."""
    return state if state and sample['speed'] < STILL_SPEED else None


def judge(row: dict, fought: dict, spells: dict) -> dict:
    """The measured facts of a fight and the list of what looks wrong in it."""
    samples = fought['samples']
    if len(samples) < 20:
        return {'verdict': ['NO SAMPLES'], 'summary': '%d samples' % len(samples)}
    mark_speed(samples)
    chase = [s for s in samples if s['t'] > fought['moved'] + 1]
    swings = entries(samples, lambda s: attack_state(s) in (2, 3))
    shots = entries(samples, lambda s: attack_state(s) in (11, 12))
    fired = [entries(samples, lambda s, h=hand: s['cast'][h] >= 4) for hand in (0, 1)]
    cast = sorted({'%06X' % (spells[s['spell'][h]] & 0xFFFFFF) for s in samples for h in (0, 1)
                   if s['spell'][h] and s['cast'][h] >= 3})
    held = sorted({'%06X' % (form & 0xFFFFFF) for s in samples for form in s['hands'] if form not in (0, UNARMED)})
    facts = {'swings': swings, 'shots': shots, 'casts': sum(fired), 'cast_spells': cast, 'held': held,
             'lost': [round(v) for v in fought['lost']],
             'nearest': [round(min(map(distance, part), default=-1)) for part in (samples, chase)],
             'chased': [round(distance(s)) for s in (chase[:1] + chase[-1:])],
             'inert': longest(samples, inert),
             'stuck_attack': longest(samples, lambda s: held_still(s, attack_state(s))),
             'stuck_cast': longest(samples, lambda s: held_still(s, next((c for c in s['cast'] if c), 0))),
             'top_speed': round(max(s['speed'] for s in samples))}
    facts['verdict'] = problems(row, facts)
    facts['summary'] = 'sw%d sh%d ca%d lost%s near%s inert%s' % (
        swings, shots, facts['casts'], facts['lost'], facts['nearest'], facts['inert'][0])
    return facts


def problems(row: dict, facts: dict) -> list:
    """What a player would call wrong in `facts`, against what the source gives the creature; a coward may just flee."""
    found = []
    if row['coward'] and not (facts['swings'] or facts['shots'] or facts['casts']):
        return found
    offensive = {fid for fid, kinds in row['spells'].items() if set(kinds) - {'Self'}}
    if not (facts['swings'] or facts['shots'] or facts['casts']):
        found.append('NEVER ATTACKS')
    elif not sum(facts['lost']):
        found.append('NEVER HURTS')
    if facts['inert'][0] > INERT:
        found.append('INERT %.0fs' % facts['inert'][0])
    for name in ('stuck_attack', 'stuck_cast'):
        if facts[name][0] > HELD:
            found.append('%s %.0fs' % (name.upper(), facts[name][0]))
    far = facts['chased'] and facts['nearest'][1] > max(row['reach'] + NEAR, facts['chased'][0] * (1 - CLOSED))
    if far and not (facts['shots'] or facts['casts']):
        found.append('NO CHASE')
    if any('Target' in row['spells'][fid] for fid in offensive) and not facts['casts']:
        found.append('NEVER CASTS')
    if row['weapons'] and not facts['held']:
        found.append('UNARMED')
    own = {*row['weapons'], *row['shields'], *row['spells']}
    foreign = [form for form in facts['held'] if form not in own]
    if foreign:
        found.append('FOREIGN ITEM %s' % ' '.join(foreign))
    strange = [form for form in facts['cast_spells'] if form not in row['spells']]
    if strange:
        found.append('FOREIGN SPELL %s' % ' '.join(strange))
    return found
