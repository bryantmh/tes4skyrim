"""The stars of the More Perks trees: the skills Skyrim lacks, and what each perk is called, needs and does.

LegacyRuntime.esp holds one perk per rank of every star, which Skyrim's own perk menu shows and sells; a FO3/FNV
plugin holds the perks that move its own weapons, which LegacyRuntime gives the player along with the bought one.

See: docs/plans/more_perks.md#trees
"""

from dataclasses import dataclass

#: Every weapon of a Fallout game, and a creature its game types a robot.
ANY_WEAPON, ROBOT = 'Weapon', 'Robot'


@dataclass(frozen=True)
class Star:
    """One perk: its place, the skill each rank needs, the stars that open it (any one), and its text.

    `at` is on a 640 x 495 drawing. `effects` are (kind, weapon group, value per rank) of a FO3/FNV star; `game` is
    the weapon list a plugin must have for the star to exist.
    """

    skill: str
    key: str
    name: str
    at: tuple
    skills: tuple
    after: str
    text: str
    effects: tuple = ()
    game: str = ''


def _tile(column: float, row: int) -> tuple:
    """A Fallout star's place: seen from the ring of skills, columns and rows of these are evenly spaced."""
    height = (.2, 1.12, 2.37, 4.15)[row]
    return round(320 + 135 * column * (1 + .165 * height)), round(450 - 93 * height)


_FIVE, _FIFTHS = (0, 20, 40, 60, 80), (1.2, 1.4, 1.6, 1.8, 2.0)

#: Every star, a skill at a time from its root.
STARS = (
    Star('Unarmored', 'SecondSkin', 'Second Skin', (357, 426), (0, 20, 40, 60, 80), '',
         'Your skill at going without armor protects you {0}% better.'),
    Star('Unarmored', 'Unencumbered', 'Unencumbered', (364, 310), (30,), 'SecondSkin',
         '25% more protection with no armor on your head, chest, hands or feet.'),
    Star('Unarmored', 'SureFooting', 'Sure Footing', (404, 238), (50,), 'Unencumbered',
         '50% less stagger while wearing no light or heavy armor.'),
    Star('Unarmored', 'LightLanding', 'Light Landing', (199, 288), (50,), 'SureFooting,Unencumbered',
         'Half damage from falling while wearing no light or heavy armor.'),
    Star('Unarmored', 'WindWalker', 'Wind Walker', (85, 102), (60,), 'LightLanding',
         'Stamina regenerates 50% faster while wearing no light or heavy armor.'),
    Star('Unarmored', 'EmptyHands', 'Empty Hands', (261, 124), (70,), 'SureFooting',
         '20% more protection with no armor on and no shield in hand.'),
    Star('Unarmored', 'Untouchable', 'Untouchable', (415, 32), (100,), 'EmptyHands',
         '10% chance of avoiding all damage from an attack while wearing no light or heavy armor.'),
    Star('Unarmored', 'KickBack', 'Kick Back', (572, 217), (100,), 'SureFooting',
         '10% chance to reflect melee damage back to the enemy while wearing no light or heavy armor.'),

    Star('Guns', 'GunNut', 'Gun Nut', _tile(0, 0), _FIVE, '', 'Guns do {0}% more damage.',
         (('damage', 'Guns', _FIFTHS),)),
    Star('Guns', 'RapidReload', 'Rapid Reload', _tile(-1.5, 1), (30,), 'GunNut', 'You reload 25% faster.'),
    Star('Guns', 'Commando', 'Commando', _tile(0, 1), (40,), 'GunNut', 'Two-handed guns are 25% more accurate.'),
    Star('Guns', 'SizeMatters', 'Size Matters', _tile(1.5, 1), (40, 55, 70), 'GunNut', 'Big guns do {1}% more damage.',
         (('damage', 'BigGuns', (1.15, 1.3, 1.45)),)),
    Star('Guns', 'Cowboy', 'Cowboy', _tile(-2.5, 2), (45,), 'RapidReload',
         '25% more damage with revolvers, lever-action guns, dynamite, knives and hatchets.',
         (('damage', 'Cowboy', (1.25,)),), 'Cowboy'),
    Star('Guns', 'Finesse', 'Finesse', _tile(0.75, 2), (50,), 'Commando,SizeMatters',
         'Your chance of a critical hit rises by 5%.', (('crit', ANY_WEAPON, (5.0,)),)),
    Star('Guns', 'Sniper', 'Sniper', _tile(-0.5, 2), (60,), 'Commando',
         'Guns are 25% more accurate while you aim down the sights.'),
    Star('Guns', 'HandLoader', 'Hand Loader', _tile(-1.5, 2), (70,), 'RapidReload',
         'Every hand load recipe is yours at the reloading bench.', (), 'Cowboy'),
    Star('Guns', 'NVDLC01AndStayBack', 'And Stay Back', _tile(2.5, 2), (70,), 'SizeMatters',
         'Shotguns have a 10% chance to stagger an enemy.', (('stagger', 'Shotgun', (1.0,)),), 'Shotgun'),
    Star('Guns', 'BetterCriticals', 'Better Criticals', _tile(0.75, 3), (80,), 'Finesse',
         'Critical hits do 50% more damage.', (('critdamage', ANY_WEAPON, (1.5,)),)),

    Star('EnergyWeapons', 'SetLasersForFunPerk', 'Set Lasers for Fun', _tile(0, 0), _FIVE, '',
         'Energy weapons do {0}% more damage.', (('damage', 'EnergyWeapons', _FIFTHS),)),
    Star('EnergyWeapons', 'RunNGun', "Run 'n Gun", _tile(-1, 1), (45,), 'SetLasersForFunPerk',
         'One-handed guns and energy weapons stay accurate while you run.'),
    Star('EnergyWeapons', 'PlasmaSpaz', 'Plasma Spaz', _tile(1, 1), (70,), 'SetLasersForFunPerk',
         'Plasma weapons do 20% more damage.', (('damage', 'Plasma', (1.2,)),), 'Plasma'),
    Star('EnergyWeapons', 'VigilantRecycler', 'Vigilant Recycler', _tile(-1.5, 2), (70,), 'RunNGun',
         'You know better recipes for recycling drained ammunition at the workbench.', (), 'Plasma'),
    Star('EnergyWeapons', 'LaserCommander', 'Laser Commander', _tile(0, 2), (90,), 'PlasmaSpaz,RunNGun',
         'Laser weapons do 15% more damage and are 10% likelier to hit critically.',
         (('damage', 'Laser', (1.15,)), ('crit', 'Laser', (10.0,))), 'Laser'),

    Star('Explosives', 'DemolitionExpert', 'Demolition Expert', _tile(0, 0), (0, 30, 60), '',
         'Explosives do {0}% more damage.', (('damage', 'Explosives', (1.2, 1.4, 1.6)),)),
    Star('Explosives', 'HeaveHo', 'Heave, Ho!', _tile(-1.5, 1), (30,), 'DemolitionExpert',
         'Everything you throw flies half again as fast, and farther.'),
    Star('Explosives', 'LightStep', 'Light Step', _tile(0, 1), (40,), 'DemolitionExpert',
         "You never set off an enemy's mines."),
    Star('Explosives', 'Pyromaniac', 'Pyromaniac', _tile(1.5, 1), (60,), 'DemolitionExpert',
         '50% more damage with weapons of fire, like the Flamer and the Shishkebab.',
         (('damage', 'Fire', (1.5,)),), 'Fire'),
    Star('Explosives', 'HitTheDeck', 'Hit the Deck', _tile(0, 2), (70,), 'LightStep',
         'Explosives do 25% less damage to you, even your own.', (('incoming', 'Explosives', (0.75,)),)),

    Star('Science', 'DaddysBoy', "Daddy's Boy/Girl", _tile(0, 0), (0, 20, 40), '',
         'Science and Medicine are {2} points higher.'),
    Star('Science', 'Comprehension', 'Comprehension', _tile(-1.5, 1), (25,), 'DaddysBoy',
         'Skill magazines give twice the bonus, and skill books one more point.'),
    Star('Science', 'RoboticsExpert', 'Robotics Expert', _tile(0, 1), (50,), 'DaddysBoy',
         '25% more damage against robots.', (('robot', ANY_WEAPON, (1.25,)),)),
    Star('Science', 'NerdRage', 'Nerd Rage!', _tile(1.5, 1), (50,), 'DaddysBoy',
         'You take half damage while your Health is below 20%.'),
    Star('Science', 'Retention', 'Retention', _tile(-1.5, 2), (40,), 'Comprehension',
         'The bonuses of skill magazines last three times as long.'),
    Star('Science', 'ComputerWhiz', 'Computer Whiz', _tile(0, 2), (70,), 'RoboticsExpert',
         'You can hack a terminal again after it has locked you out.'),
    Star('Science', 'NukaChemist', 'Nuka Chemist', _tile(0.75, 3), (90,), 'ComputerWhiz,NerdRage',
         'You know the recipes for special Nuka-Colas at the workbench.', (), 'Cowboy'),

    Star('Medicine', 'FastMetabolism', 'Fast Metabolism', _tile(0, 0), (0,), '', 'Stimpaks restore 20% more Health.'),
    Star('Medicine', 'LeadBelly', 'Lead Belly', _tile(-1.5, 1), (25,), 'FastMetabolism',
         'Irradiated water gives you half the radiation.'),
    Star('Medicine', 'RadResistance', 'Rad Resistance', _tile(-1.5, 2), (40,), 'LeadBelly',
         'Your resistance to radiation is 25% higher.'),
    Star('Medicine', 'LifeGiver', 'Life Giver', _tile(0, 1), (50,), 'FastMetabolism', '30 more Health.'),
    Star('Medicine', 'Cyborg', 'Cyborg', _tile(0, 2), (60,), 'LifeGiver',
         'Your resistances to damage, poison and radiation are 10% higher.'),
    Star('Medicine', 'LivingAnatomy', 'Living Anatomy', _tile(1.5, 1), (70,), 'FastMetabolism,LifeGiver',
         '5% more damage against people.', (('human', ANY_WEAPON, (1.05,)),)),
    Star('Medicine', 'DLC03RadAbsorption', 'Rad Absorption', _tile(-1.5, 3), (80,), 'RadResistance',
         'Your radiation slowly falls on its own.'),
)


def rank_text(star: Star, rank: int) -> str:
    """What rank `rank` (from 0) of `star` does."""
    step = rank + 1
    return star.text.format(20 * step, 15 * step, 5 * step)
