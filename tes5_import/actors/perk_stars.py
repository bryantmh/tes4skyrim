"""The stars of the More Perks trees: the skills Skyrim lacks, and what each perk is called, needs and does.

LegacyRuntime.esp holds one perk per rank of every star, which Skyrim's own perk menu shows and sells; a FO3/FNV
plugin holds the perks that move its own weapons, which LegacyRuntime gives the player along with the bought one.

See: docs/plans/more_perks.md#trees
"""

from dataclasses import dataclass

#: Every weapon of a Fallout game, and the creatures its game types a robot and a mutated insect.
ANY_WEAPON, ROBOT, INSECT = 'Weapon', 'Robot', 'Insect'

#: The skill whose tree goes by the character's level.
WASTELANDER = 'Wastelander'

#: `Star.game` of a star only one game has: a weapon list that game alone has.
NEW_VEGAS, FALLOUT_3 = 'Cowboy', 'HitSquad'


@dataclass(frozen=True)
class Star:
    """One perk: its place, the skill each rank needs, the stars that open it (any one), and its text.

    `at` is on a 640 x 495 drawing. `effects` are (kind, weapon group, value per rank) of a FO3/FNV star; `game` is
    the weapon list a plugin must have for the star to exist. `woman` is the key and name of the game's perk for a
    woman where `key` is a man's (no key where the name alone differs), and `karma` the least and most karma it takes.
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
    woman: tuple = ('', '')
    karma: tuple = ()


def _tile(column: float, row: int) -> tuple:
    """A Fallout star's place: seen from the ring of skills, columns and rows of these are evenly spaced."""
    height = (.2, 1.12, 2.37, 4.15)[row]
    return round(320 + 135 * column * (1 + .165 * height)), round(450 - 93 * height)


#: Every star, a skill at a time from its root.
STARS = (
    Star('Unarmored', 'SecondSkin', 'Second Skin', (357, 426), (0, 20, 40, 60, 80), '',
         'Increases armor rating while Unarmored by {0}%.'),
    Star('Unarmored', 'Unencumbered', 'Unencumbered', (364, 310), (30,), 'SecondSkin',
         '25% Armor bonus if wearing no Light or Heavy Armor: head, chest, hands, feet.'),
    Star('Unarmored', 'SureFooting', 'Sure Footing', (404, 238), (50,), 'Unencumbered',
         '50% less stagger when wearing no Light or Heavy Armor.'),
    Star('Unarmored', 'LightLanding', 'Light Landing', (199, 288), (50,), 'SureFooting,Unencumbered',
         'Half damage from falling if wearing no Light or Heavy Armor.'),
    Star('Unarmored', 'WindWalker', 'Wind Walker', (85, 102), (60,), 'LightLanding',
         'Stamina regenerates 50% faster when wearing no Light or Heavy Armor.'),
    Star('Unarmored', 'EmptyHands', 'Empty Hands', (261, 124), (70,), 'SureFooting',
         'Additional 20% Armor bonus if wearing no Light or Heavy Armor and no shield.'),
    Star('Unarmored', 'Untouchable', 'Untouchable', (415, 32), (100,), 'EmptyHands',
         '10% chance of avoiding all damage from an attack while wearing no Light or Heavy Armor.'),
    Star('Unarmored', 'KickBack', 'Kick Back', (572, 217), (100,), 'SureFooting',
         '10% chance to reflect melee damage back to the enemy while wearing no Light or Heavy Armor.'),

    Star('Guns', 'GunNut', 'Gun Nut', _tile(0, 0), (0, 20, 40), '',
         "You're obsessed with using and maintaining a wide variety of conventional firearms. With each rank of the "
         'Gun Nut perk, you gain an additional 5 points to the Guns and Smithing skills.'),
    Star('Guns', 'RapidReload', 'Rapid Reload', _tile(-1, 1), (30,), 'GunNut',
         'Rapid Reload makes all of your weapon reloads 25% faster than normal.'),
    Star('Guns', 'Cowboy', 'Cowboy', _tile(-2, 2), (45,), 'RapidReload',
         'You do 25% more damage when using any revolver, lever-action firearm, dynamite, knife, or hatchet.',
         (('damage', 'Cowboy', (1.25,)),), NEW_VEGAS),
    Star('Guns', 'Finesse', 'Finesse', _tile(-.67, 2), (50,), 'RapidReload',
         'With the Finesse perk, you have a higher chance to score a critical hit on an opponent in combat, equivalent '
         'to 5 extra points of Luck.',
         (('crit', ANY_WEAPON, (5.0,)),)),
    Star('Guns', 'HandLoader', 'Hand Loader', _tile(-2.2, 3), (70,), 'Cowboy',
         "You know your way around a reloading bench and don't let good brass and hulls go to waste. When you use "
         'Guns, you are more likely to recover cases and hulls. You also have all hand load recipes unlocked at the '
         'Reloading Bench.', (), NEW_VEGAS),
    Star('Guns', 'NVDLC01AndStayBack', 'And Stay Back', _tile(2.2, 3), (70,), 'ShotgunSurgeon',
         "You've discovered a Shotgun technique that has a chance to knock an enemy back.", (), 'Shotgun'),
    Star('Guns', 'BetterCriticals', 'Better Criticals', _tile(-.75, 3), (80,), 'Finesse',
         'With the Better Criticals perk, you gain a 50% damage bonus every time a critical hit is scored on an '
         'opponent.', (('critdamage', ANY_WEAPON, (1.5,)),)),

    Star('EnergyWeapons', 'SetLasersForFunPerk', 'Set Lasers for Fun', _tile(0, 0), (0, 20), '',
         "You're laser-crazy and it shows! Minor bonus to critically hit with all laser weapons.",
         (('crit', 'EnergyWeapons', (2.0, 4.0)),)),
    Star('EnergyWeapons', 'RunNGun', "Run 'n Gun", _tile(-1, 1), (45,), 'SetLasersForFunPerk',
         "The Run 'n Gun perk reduces accuracy penalties with one-handed Guns and Energy Weapons while walking or "
         'running.'),
    Star('EnergyWeapons', 'VigilantRecycler', 'Vigilant Recycler', _tile(1, 1), (70,), 'SetLasersForFunPerk',
         'Waste not, want not. When you use Energy Weapons, you are more likely to recover drained ammunition. You '
         'also have more efficient recycling recipes available at the Workbench.', (), NEW_VEGAS),
    Star('EnergyWeapons', 'LaserCommander', 'Laser Commander', _tile(-1, 2), (90,), 'RunNGun',
         'From the humble Laser Pistol to the mighty Gatling Laser, you do +15% damage and have +10% chance to '
         'critically hit with any laser weapon.',
         (('damage', 'Laser', (1.15,)), ('crit', 'Laser', (10.0,))), 'Laser'),

    Star('Explosives', 'DemolitionExpert', 'Demolition Expert', _tile(1.2, 1), (50, 50, 50), 'HeaveHo',
         'With each rank of this perk, all of your explosive weapons do an additional 20% damage.',
         (('damage', 'Explosives', (1.2, 1.4, 1.6)),)),
    Star('Explosives', 'HeaveHo', 'Heave, Ho!', _tile(0, 0), (30,), '',
         "Quite an arm you've got there. All thrown weapons fly farther and faster for you."),
    Star('Explosives', 'LightStep', 'Light Step', _tile(-1.2, 1), (40,), 'HeaveHo',
         "With the Light Step perk, you'll never set off an enemy's mines or floor-based traps."),
    Star('Explosives', 'Pyromaniac', 'Pyromaniac', _tile(0, 2), (60,), 'DemolitionExpert',
         'With the Pyromaniac perk, you do +50% damage with fire-based weapons, like the Flamer and Shishkebab.',
         (('damage', 'Fire', (1.5,)),), 'Fire'),
    Star('Explosives', 'HitTheDeck', 'Hit the Deck', _tile(-1.5, 2), (70,), 'LightStep',
         'Your extensive familiarity with Explosives allows you to ignore a portion of their damage. Your Damage '
         'Threshold is increased by 25 against any and all Explosives -- even your own.'),

    Star('Science', 'DaddysBoy', "Daddy's Boy", _tile(0, 0), (0, 20, 40), '',
         "Just like dear old Dad, you've devoted your time to intellectual pursuits. You gain an additional 5 "
         'points to both the Science and Medicine skills.',
         woman=('', "Daddy's Girl")),
    Star('Science', 'Comprehension', 'Comprehension', _tile(-1, 1), (25,), 'DaddysBoy',
         'With the Comprehension perk, you gain double the bonus from reading magazines and one additional point '
         'from skill books.'),
    Star('Science', 'RoboticsExpert', 'Robotics Expert', _tile(-1, 2), (50,), 'Comprehension',
         'With the Robotics Expert perk, you do an additional 25% damage to any robot. But, even better, sneaking up '
         'on a hostile robot undetected and activating it will put that robot into a permanent shutdown state.',
         (('robot', ANY_WEAPON, (1.25,)), ('shutdown', '', (0.0,)))),
    Star('Science', 'NerdRage', 'Nerd Rage!', _tile(1, 2), (50,), 'Comprehension,Retention',
         "You've been pushed around long enough! With the Nerd Rage! perk, your Strength is raised to 10 and you gain "
         '+15 Damage Threshold whenever your Health drops to 20% or below.'),
    Star('Science', 'Retention', 'Retention', _tile(1, 1), (40,), 'DaddysBoy',
         'With the Retention perk, the bonuses granted by skill magazines last three times as long.'),
    Star('Science', 'ComputerWhiz', 'Computer Whiz', _tile(.6, 3), (70,), 'RoboticsExpert,NerdRage',
         "Fail a hack attempt and get locked out of a computer? Not if you're a Computer Whiz! With this perk, "
         'you can attempt to re-hack any computer you were previously locked out of.'),
    Star('Science', 'NukaChemist', 'Nuka Chemist', _tile(-1.8, 3), (90,), 'RoboticsExpert',
         'You have unraveled some of the greatest mysteries of Pre-War masters: formulas for developing special '
         'Nuka-Colas! This perk unlocks special Nuka-Cola recipes at the Workbench.', (), NEW_VEGAS),

    Star('Medicine', 'FastMetabolism', 'Fast Metabolism', _tile(0, 1), (25,), 'LeadBelly',
         'With the Fast Metabolism perk, you gain a 20% Health bonus when using Stimpaks.'),
    Star('Medicine', 'LeadBelly', 'Lead Belly', _tile(0, 0), (0,), '',
         'With the Lead Belly perk, you take 50% less radiation when consuming irradiated food and drink.'),
    Star('Medicine', 'RadResistance', 'Rad Resistance', _tile(-1.5, 1), (40,), 'LeadBelly',
         'Rad Resistance allows you to -- what else? -- resist radiation. This perk grants an additional 25% to '
         'Radiation Resistance.'),
    Star('Medicine', 'LifeGiver', 'Life Giver', _tile(1.5, 1), (50,), 'LeadBelly',
         'With the Life Giver perk, you gain an additional 30 Health.'),
    Star('Medicine', 'Cyborg', 'Cyborg', _tile(1, 2), (60,), 'LifeGiver',
         "You've made permanent enhancements to your body! The Cyborg perk instantly adds +10% to your Damage, Poison, "
         'and Radiation Resistances, and 10 points to the Energy Weapons skill.'),
    Star('Medicine', 'LivingAnatomy', 'Living Anatomy', _tile(2, 2), (70,), 'LifeGiver',
         'Living Anatomy allows you to see the Health and Damage Threshold of any target. It also gives you a +5% '
         'bonus to damage against Humans and non-feral Ghouls.',
         (('human', ANY_WEAPON, (1.05,)),)),
    Star('Medicine', 'DLC03RadAbsorption', 'Rad Absorption', _tile(-1, 3), (80,), 'RadResistance',
         'With the Rad Absorption perk, your radiation level slowly decreases on its own over time.'),

    Star(WASTELANDER, 'LadyKiller', 'Lady Killer', _tile(0, 0), (2,), '',
         "In combat, you do +10% damage against opponents of the opposite sex. Outside of combat, you'll sometimes "
         'have access to unique dialogue options when dealing with the opposite sex.',
         woman=('BlackWidow', 'Black Widow')),
    Star(WASTELANDER, 'ConfirmedBachelor', 'Confirmed Bachelor', _tile(-2, 1), (2,), 'LadyKiller',
         "In combat, you do +10% damage against opponents of the same sex. Outside of combat, you'll sometimes have "
         'access to unique dialogue options when dealing with the same sex.', (), NEW_VEGAS,
         ('CherchezLaFemme', 'Cherchez La Femme')),
    Star(WASTELANDER, 'ChildAtHeart', 'Child at Heart', _tile(-1, 1), (4,), 'LadyKiller',
         'The Child at Heart perk greatly improves your interactions with children, usually in the form of unique '
         'dialogue choices.'),
    Star(WASTELANDER, 'Entomologist', 'Entomologist', _tile(0, 1), (4,), 'LadyKiller',
         'With the Entomologist perk, you do an additional +50% damage every time you attack a mutated insect, like '
         'the Radroach, Giant Mantis, or Radscorpion.',
         (('insect', '', (1.5,)),)),
    Star(WASTELANDER, 'BloodyMess', 'Bloody Mess', _tile(1, 1), (6,), 'LadyKiller',
         'With the Bloody Mess perk, characters and creatures you kill will often explode into a red, gut-ridden, '
         "eyeball-strewn paste. Fun! Oh, and you'll do 5% extra damage with all weapons."),
    Star(WASTELANDER, 'StrongBack', 'Strong Back', _tile(2, 1), (8,), 'LadyKiller',
         'With the Strong Back perk, you can carry 50 more pounds of equipment.'),
    Star(WASTELANDER, 'NVTerrifyingPresence', 'Terrifying Presence', _tile(-2.5, 2), (8,),
         'ConfirmedBachelor,ChildAtHeart',
         'In some conversations, you gain the ability to initiate combat while terrifying a mob of opponents, '
         'sending them fleeing away for safety.',
         (), NEW_VEGAS),
    Star(WASTELANDER, 'AnimalFriend', 'Animal Friend', _tile(-1.5, 2), (10, 12), 'ChildAtHeart',
         "At the first rank of this perk, animals simply won't attack. At the second rank, they will actually come to "
         'your aid in combat, but never against another animal.',
         (('stage', 'Generic', (20, 30)),)),
    Star(WASTELANDER, 'NVDLC02HomeOnTheRange', 'Home on the Range', _tile(-0.5, 2), (8,), 'Entomologist',
         'Whenever you interact with a campfire, you have the option of sleeping, with all the benefits that '
         'sleep brings.', (), NEW_VEGAS),
    Star(WASTELANDER, 'Lawbringer', 'Lawbringer', _tile(0.5, 2), (14,), 'BloodyMess',
         'Once you have the Lawbringer perk, any evil character you kill will have a finger on their corpse. This '
         'finger can then be sold to a certain person (whose identity is disclosed when you take the perk) for caps '
         'and positive Karma.',
         (('evil', 'LawbringerList', (0.0,)),), FALLOUT_3),
    Star(WASTELANDER, 'ContractKiller', 'Contract Killer', _tile(1.5, 2), (14,), 'BloodyMess',
         'Once you have the Contract Killer perk, any good character you kill will have an ear on their corpse. This '
         'ear can then be sold to a certain person (whose identity is disclosed when you take the perk) for caps and '
         'negative Karma.',
         (('good', 'ContractKillerList', (0.0,)),), FALLOUT_3),
    Star(WASTELANDER, 'AdamantiumSkeleton', 'Adamantium Skeleton', _tile(2.5, 2), (14,), 'StrongBack',
         'With the Adamantium Skeleton perk, your limbs only receive 50% of the damage they normally would.'),
    Star(WASTELANDER, 'RadChild', 'Rad Child', _tile(2.7, 3), (15,), 'AdamantiumSkeleton',
         'You truly are a rad child. As you go through the increasingly devastating stages of radiation sickness, '
         'you will regenerate more and more health.', (), NEW_VEGAS),
    Star(WASTELANDER, 'NVDLC03ThemsGoodEatingPerk', "Them's Good Eatin'", _tile(0, 3), (20,),
         'Entomologist,NVDLC02HomeOnTheRange',
         'Any living creature you kill has a 50% chance to have the potent healing items Thin Red Paste or Blood '
         'Sausage when looted.',
         (('living', 'TES4ThemsGoodEating', (0.0,)),), NEW_VEGAS),
    Star(WASTELANDER, 'DLC03NuclearAnomaly', 'Nuclear Anomaly', _tile(.9, 3), (30,), 'Lawbringer,ContractKiller',
         'With the Nuclear Anomaly perk, whenever your Health is reduced to 20 or less, you will erupt into a '
         'devastating nuclear explosion. Note that any allies in the vicinity will also suffer the effects of the '
         'blast!', (), FALLOUT_3),
    Star(WASTELANDER, 'NVDLC04ThoughtYouForDeadPerk', 'Thought You Died', _tile(-2.7, 3), (50,),
         'NVTerrifyingPresence,AnimalFriend',
         "Your storied past has fallen from memory 'cause everyone thought you died. Your Karma is reset, you "
         'inflict +10% damage, and for every 100 points of Karma, you gain 10 Health. You are also immune to '
         'critical hits. (Requires Good Karma.)', (), NEW_VEGAS, karma=(250, None)),
    Star(WASTELANDER, 'NVDLC04JustLuckyImAlivePerk', "Just Lucky I'm Alive", _tile(-1.8, 3), (50,), 'AnimalFriend',
         "You've had lots of close calls. Whenever you finish a fight with less than 25% Health, your Luck "
         'increases by +4 for 3 minutes. You are also immune to critical hits, and your own critical hits inflict '
         '+50% damage. (Requires Neutral Karma.)', (), NEW_VEGAS, karma=(-249, 249)),
    Star(WASTELANDER, 'NVDLC04AintLikeThatNowPerk', "Ain't Like That Now", _tile(-.9, 3), (50,), 'AnimalFriend',
         "Maybe you were bad once, but you ain't like that now. Your Karma has been reset to 0, you regenerate "
         'Stamina 25% faster, and your attack speed is increased by 20%. You are also immune to critical hits. '
         '(Requires Bad Karma.)', (), NEW_VEGAS, karma=(None, -250)),

    Star('Guns', 'ShotgunSurgeon', 'Shotgun Surgeon', _tile(2, 2), (45,), 'NVDLC01JunkRounds,GunNut',
         'Your precision with a scattergun is something to behold. When using shotguns, regardless of ammunition used, '
         "you ignore an additional 10 points of a target's Damage Threshold.", (), 'Shotgun'),
    Star('Explosives', 'SplashDamage', 'Splash Damage', _tile(1.5, 2), (70,), 'DemolitionExpert',
         "When you're deep in enemy territory, you just start chucking grenades and hope for the best. All "
         'Explosives have a 25% larger area of effect.', (), NEW_VEGAS),
    Star('EnergyWeapons', 'Meltdown', 'Meltdown', _tile(1, 2), (90,), 'VigilantRecycler,RunNGun',
         'Meltdown causes foes killed by your Energy Weapons to give off a corona of harmful energy. Note: this can '
         'cause a chain reaction.', (), NEW_VEGAS),
    Star('Medicine', 'ChemResistant', 'Chem Resistant', _tile(-0.5, 2), (60,), 'FastMetabolism',
         "Having the Chem Resistant perk means you're 50% less likely to develop an addiction to chems, like "
         'Psycho or Jet.'),
    Star('Guns', 'TheProfessional', 'The Professional', _tile(.75, 3), (70,), 'NVDLC02Grunt,Finesse',
         "Up close and personal, that's how you like it. Your Sneak Attack Criticals with pistols, revolvers, and "
         'submachine guns, whether Guns or Energy Weapons, all inflict an additional 20% damage.',
         (('sneak', 'Professional', (1.2,)),), NEW_VEGAS),
    Star('Guns', 'NVDLC01JunkRounds', 'Junk Rounds', _tile(1, 1), (45,), 'GunNut',
         'Survival is the mother of invention! Craft ammo at the Reloading Bench using alternate materials (Scrap '
         'Metal and Tin Cans).', (), NEW_VEGAS),
    Star('Guns', 'NVDLC02Grunt', 'Grunt', _tile(.67, 2), (45,), 'RapidReload',
         'Just good, honest infantry work! You do 25% more damage with 9mm and .45 Auto Pistols and SMGs, Service '
         'Rifles, Assault and Marksman Carbines, Light Machine Guns, Frag Grenades, Grenade Rifles and Launchers, and '
         'Combat Knives.', (('damage', 'Grunt', (1.25,)),), NEW_VEGAS),
    Star(WASTELANDER, 'NVDLC02EyeForEye', 'Eye for Eye', _tile(1.8, 3), (20,), 'AdamantiumSkeleton',
         'For each crippled limb you have, you do an additional 10% damage.', (), NEW_VEGAS),
    Star('Science', 'NVDLC04CertifiedTechPerk', 'Certified Tech', _tile(-.6, 3), (80,), 'RoboticsExpert',
         'Your knowledge of robotic components allows you to break them more easily and salvage their mechanical '
         "corpses. You have a +25% chance to score critical hits against robots, and you'll also find more useful "
         'components on robots you destroy.',
         (('critrobot', ANY_WEAPON, (25.0,)), ('robots', 'TES4CertifiedTech', (0.0,))), NEW_VEGAS),
    Star('Explosives', 'NVDLC05MadBomber', 'Mad Bomber', _tile(0, 1), (45,), 'HeaveHo',
         'Your intimate knowledge of gadgets and explosives have combined to make you... the Mad Bomber! At '
         'Workbenches, you have special Explosives recipes unlocked for use.', (), NEW_VEGAS),
)

#: Star -> the character level and the SPECIAL (1 to 10) its PERK record asks for; Wastelander's levels are `skills`.
ASKS = {
    'GunNut': (2, {'Intelligence': 4, 'Agility': 4}), 'RapidReload': (2, {'Agility': 5}),
    'Cowboy': (8, {}), 'Finesse': (10, {}),
    'HandLoader': (6, {}), 'NVDLC01AndStayBack': (10, {}),
    'BetterCriticals': (16, {'Perception': 6, 'Luck': 6}),
    'RunNGun': (4, {}), 'VigilantRecycler': (6, {}), 'LaserCommander': (22, {}),
    'Meltdown': (16, {}),
    'DemolitionExpert': (6, {}), 'HeaveHo': (2, {'Strength': 5}), 'LightStep': (14, {'Perception': 6, 'Agility': 6}),
    'Pyromaniac': (12, {}), 'HitTheDeck': (12, {}), 'SplashDamage': (12, {}),
    'DaddysBoy': (2, {'Intelligence': 4}), 'Comprehension': (4, {'Intelligence': 4}), 'RoboticsExpert': (12, {}),
    'NerdRage': (10, {'Intelligence': 5}), 'Retention': (2, {'Intelligence': 5}),
    'ComputerWhiz': (18, {'Intelligence': 7}), 'NukaChemist': (22, {}),
    'FastMetabolism': (12, {}), 'LeadBelly': (6, {'Endurance': 5}), 'RadResistance': (8, {'Endurance': 5}),
    'LifeGiver': (12, {'Endurance': 6}), 'Cyborg': (14, {}), 'LivingAnatomy': (8, {}), 'ChemResistant': (16, {}),
    'DLC03RadAbsorption': (28, {'Endurance': 7}), 'ShotgunSurgeon': (6, {}),
    'TheProfessional': (6, {}), 'NVDLC01JunkRounds': (0, {'Luck': 6}), 'NVDLC02Grunt': (8, {}),
    'NVDLC04CertifiedTechPerk': (40, {}), 'NVDLC05MadBomber': (6, {}),
    'ChildAtHeart': (0, {'Charisma': 4}), 'Entomologist': (0, {'Intelligence': 4}),
    'StrongBack': (0, {'Strength': 5, 'Endurance': 5}), 'AnimalFriend': (0, {'Charisma': 6})}


def rank_text(star: Star, rank: int) -> str:
    """What rank `rank` (from 0) of `star` does: the game's own words, one text for every rank but in our own trees."""
    return star.text.format(20 * (rank + 1))
