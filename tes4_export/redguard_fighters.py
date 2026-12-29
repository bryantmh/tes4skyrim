"""How strong Redguard's fighters are in Skyrim: a level from what Redguard authors, the rest from Skyrim's bandits.

See: docs/commentary/tes4_export_redguard.md#fighters
"""

import re
from bisect import bisect_right
from statistics import mean

#: The attributes naming a fighter's attacks on a standing foe (COMBAT.INI [attackNN]).
ATTACKS = ('attr_attack_single', 'attr_attack_double', 'attr_attack_triple', 'attr_attack_thrust', 'attr_attack_lunge')
#: Health times damage a blow that makes one Skyrim level: at Redguard's usual blow (10), 10 health a level.
THREAT_PER_LEVEL = 100
#: Redguard's usual blow, for a fighter with no attack of these (N'Gasta casts).
USUAL_BLOW = 10
#: What a tier authors, in TIERS' order.
STATS = ('DATA.Health', 'ACBS.Fatigue', 'DATA.Blade', 'DATA.Block', 'DATA.LightArmor', 'DATA.HeavyArmor')
#: Skyrim.esm's sword bandits, {level: STATS}: EncBandit01, 02, 03, 05 and 06TemplateMelee, then EncBandit06Boss1HNordM.
TIERS = {1: (35, 70, 20, 20, 20, 15), 5: (109, 86, 28, 26, 26, 18), 9: (238, 107, 37, 32, 32, 21),
         19: (398, 172, 59, 46, 46, 28), 25: (489, 246, 72, 55, 55, 33), 28: (497, 258, 79, 59, 59, 35)}
#: The combat style those bandits and their bosses fight by, from the level it first appears at.
STYLES = {1: '0003BE1B', 5: '00068848', 9: '00068849', 10: '00068847', 16: '00086F4F', 21: '0003DECE'}


def combat_sections(text: str, kind: str) -> dict:
    """{index: {key: value}} of COMBAT.INI's `[<kind>NN]` sections, comments cut."""
    return {int(index): dict(re.findall(r'(?m)^\s*(\w+)\s*=\s*([^;\s]+)', body))
            for index, body in re.findall(rf'(?ims)^\[{kind}(\d+)\](.*?)(?=^\[|\Z)', text)}


def blows(attacks: dict, index: int) -> list:
    """The damage of each blow of attack `index` that can hurt, a combination's parts in turn."""
    attack = attacks.get(index, {})
    if 'num_attacks' in attack:
        return [b for key, part in attack.items() if re.fullmatch(r'attack\d+', key) for b in blows(attacks, int(part))]
    return [damage for damage in (int(attack.get('damage', 0)),) if damage]


def level_of(health: int, damages: list) -> int:
    """The Skyrim level of a fighter with Redguard's `health` whose blows do `damages` ([] for blows that do none)."""
    return max(1, round(health * mean(damages or [0]) / THREAT_PER_LEVEL))


def stat_lines(level: int) -> list:
    """The level, stats and combat style keys of Skyrim's bandits at `level`; between two of them, in proportion."""
    levels = list(TIERS)
    at = min(max(level, levels[0]), levels[-1])
    low = levels[bisect_right(levels, at) - 1]
    high = next((tier for tier in levels if tier > low), low)
    share = (at - low) / (high - low) if high > low else 0
    stats = [round(a + (b - a) * share) for a, b in zip(TIERS[low], TIERS[high])]
    return [f'ACBS.Level={level}', *(f'{key}={value}' for key, value in zip(STATS, stats)),
            f'SkyrimCombatStyle={STYLES[max(tier for tier in STYLES if tier <= max(level, 1))]}']


def fighter_level(people, script: str) -> int:
    """The level of the person `script` at their strongest, whatever scene or double has it; 0 if they never fight."""
    versions = [(people.value(actor, 'attr_health'), [i for i in (people.value(actor, name) for name in ATTACKS) if i])
                for actors in people.scenes.values() for name, actor in actors.items()
                if people.table['doubles'].get(name, name) == script and people.value(actor, 'attr_health')]
    return max((level_of(health, [b for i in attacks for b in blows(people.attacks, i)] if attacks else [USUAL_BLOW])
                for health, attacks in versions), default=0)
