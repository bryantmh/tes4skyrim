# More Perks: a perk menu for the skills Skyrim lacks

**Status (2026-12-27):** built, and seen in New Vegas and Morrowind on the test instance (1.6.1170, 1.5.97 and VR
1.4.15).
Builds on the
[custom skills](../commentary/tes_runtime_custom_skills.md) and the
[character sheet](character_sheet.md).

## Decided by the user

- A separate perk menu, opened from a button in the bottom-right corner of Skyrim's perks menu
  (working name MORE PERKS).
- New skills: **Energy Weapons** (split from Guns) and **Medicine**. Survival and Unarmed are not added.
- Unarmored works with only Morrowind installed, and gets a new tree based on Skyrim's Light and Heavy Armor.
- Not every Fallout perk has to be used, but none is dropped for want of critical hits: guns get them.
- Every custom skill, the earlier ones included, levels in line with Skyrim's own.
- Unarmored is a real constellation, one of Morrowind's that Skyrim's perks do not use, perhaps over a real space
  telescope image.

Leaning, not final: Unarmored looks like a constellation and the Fallout skills like a terminal or Pip-Boy; the
Morrowind-like sheet is cut to what Skyrim's menus do not show, and stands out less.

## <a id="menu"></a>The menu

**Decided by the user (2026-12-26): the tree behaves exactly as Skyrim's own, zoom included, without reinventing it.**
A movie of our own was built first and dropped for this.

- LegacyRuntime (`perk_menu.cpp`) has the engine's own `StatsMenu` show our trees, so the camera, the stars and the
  buying are the engine's. `SKSE/Plugins/LegacyPerks/*.json` describes them.
- The menu keeps its skills as a list of actor values. Ours are lent the values from 116 on, which nothing asks for
  while the menu is open, with actor value records and perk trees built in memory; the menu's list, its tree count and
  the player's answers for those values are swapped while the trees are open and given back after.
- `InitSkills` and the description card ask for progress, requirements and the description by call; those calls are
  answered for lent values.
- **No other mod is needed or shipped** (the user, 2026-12-27). A first version ran on Custom Skills Framework, which
  had to be bundled, had no VR build and closed one menu before it opened the other.
- A player may have that framework for other mods. It answers the card's description call itself, so ours is put over
  whatever answers there, and it fills the ring's list without levels it does not know, so ours are written after it.
  Checked with its 3.2.0 on 1.6.1170 and 1.5.97.
- One file per set of installed games (`tools/release/more_perks.py`): Morrowind, Fallout 3, New Vegas, and
  Morrowind with either. A star only New Vegas has is left out for Fallout 3 alone.
- Over our trees the bar holds CHARACTER on the left and SKILLS on the right. SKILLS (M, X on a pad) goes back to
  Skyrim's trees. Esc or B closes the menu, from inside a tree too as in Skyrim's own; Down from the lowest perk goes
  back to the ring. No hint says so: players know Esc closes a menu (the user, 2026-12-27).
- LegacyRuntime (`more_perks.cpp`) writes the levels to globals and picks the file. The trees spend Skyrim's own perk
  points.

### <a id="legendary"></a>Legendary skills

**Decided by the user (2026-12-28): a skill of ours starts over as Skyrim's do, and the menu shows it.** The engine does
it all on a lent tree: the hint at 100, the two questions, taking the tree's perks (`BGSSkillPerkTreeNode`, 52564),
giving their points back, and the number under the name. What it could not do on a lent value is answered for it:

- the player's `SetBaseActorValue` (virtual 4) for a lent value stores the skill's new level (`fLegendarySkillResetValue`),
  empties its progress and counts one more time it was legendary (`customskill|player`, `<skill>.legendary`);
- the games' own perks that came with the tree's go in the same call, before the engine takes ours;
- the engine's own count (41564) is skipped: it writes at the value's place in a table of Skyrim's 18 skills, so a
  lent value would write past its end.

Wastelander goes by the player's level, so its base value reads as 99 at most and it is never offered.

### <a id="transition"></a>From one perks menu to the other

**Decided by the user (2026-12-27): a real transition, and never a delay on a button the player pressed.**

- `ReplacePerksMenu` posts the close (`ForceHide`, which skips the way out) and the opening together, so the engine
  does both in one update.
- The new menu would build a tree a frame, fly in and fade in. `BuildAtOnce` runs all of that in the one frame that
  has its models, so it is whole and at rest when it is first drawn.
- `held_screen.cpp` copies the picture as the perks menu stands, in our bar's own draw call (D3D11), lays it over that
  frame, and dissolves it evenly over 0.4 s. A press during the dissolve starts from the picture on the screen.
- Filmed at 60 fps on 1.6.1170: the picture moves 3 frames after the click and changes by at most 1.9 levels of 255 a
  frame. On 1.5.97 the light goes evenly from one sky's to the other's.
- **Rejected:** the first version held a still picture for a second while one menu closed and the other opened, then
  flashed (up to 12.9 levels a frame) when the new sky faded in from black under the dissolve.
- VR has no flat screen to keep: it fades out and in with the engine's own `FadeOutGame`, as its menu does itself.

### <a id="ring"></a>The ring

`perk_ring.cpp`. The flat menu's ring is made for eighteen trees 20 degrees apart in four places; each is patched only
while our trees are lent:

- the turn divides by one slowness for every menu, so it is scaled by the number of trees. The framework above scales
  it itself, so with it loaded ours leaves it alone. One tree does not turn, and its picture does not fade for a turn;
- the tree in front is worked out from the camera's angle and our own number of trees;
- the movie's `SetAngle` places eighteen names, so ours takes its place: names stand by the number of trees and the
  width of the screen, and those past the last tree are hidden.

VR's menu counts its trees itself.

### <a id="vr"></a>VR

**Decided by the user (2026-12-27): More Perks has to work in VR.** The same `perk_menu.cpp` runs VR's own
`StatsMenu`, whose fields stand elsewhere:

- VR turns a star's far side to the player (its billboard matrix is a reflection), so a tile's layers are put in the
  opposite order. All tiles shared one material there and the unlit frames put out the chosen one's light, so each
  frame gets its own (`SetMaterial`, on every build).
- VR enters a tree by growing the sky from 10 to 30 and moving it past the player, which took the glass beyond the
  room's clip distance. It is held round the player at one size.
- The flat bar is not drawn in VR's perk room. The hints stand in the menu's own bar (`vr_perk_hints.cpp`), scaled to
  its frame: pressing the pointing hand's stick switches the menus, the other hand's opens the sheet. On a Vive, whose
  pad press is also the legendary button, that button wins.
- VR draws flat menus into a square view that a wide plane stretches, so every one of its menus loads its movie with
  the exact-fit scale mode. Ours do too; with show-all each window of ours was squashed.

### <a id="domes"></a>The skies

The camera's flight is an animation in the sky's own mesh (`CameraIntro`, `CameraOutro` and `Idle` move
`CameraPosition`), so each sky is Skyrim's `intperkskydome.nif` with other pictures (`tools/generators/gen_perk_domes.py`):

- `Point00`, `Point01`... hold the stars, one per tree at even angles, 99.3 units out (Skyrim's stand 20 degrees
  apart).
- `cImage00` is the picture that fades in behind Unarmored's tree: Oblivion's Steed.
- `Panarama` carries Unarmored's sky: Webb's near-infrared Cosmic Cliffs in its published colors (credit NASA, ESA,
  CSA, STScI; `weic2205a`), lowered so the Steed stands in the blue above the ridge.
- Fallout's skills have a Pip-Boy's glass: `Glass`, an evenly lit sphere round the camera, then `GlassFacing`, a
  billboard (mode 2, as Skyrim's stars) with the corner shade, the skills' signs and the scan lines. Lines painted on
  any shape round the camera bend toward the screen's edges; on the billboard they stay level, also while turning.
- The glass stands at a fifth of the size it is drawn at, 680 units out: a room's own clip distance (1500 in 102 of
  Fallout 3's 421 rooms, 124 of New Vegas's 388) is the camera's far plane under the menu too, and hid it at 3400.
- None of the glass tests depth: Skyrim's `Panarama` (radius 3376) and the sheets 3000 units off cut through each other.
- With both on the menu, the runtime fades the whole glass by how far Unarmored's name stands from the middle, so the
  sky dissolves in step with the turn. Inside a tree the names stand elsewhere, so there only the tree entered counts. Fading fixed angles of the sky left half a sky beside Guns: the camera sees 44
  degrees to each side and the trees are 60 apart.

### <a id="tiles"></a>Fallout's perks as Pip-Boy pictures

Fallout 3 and New Vegas have one still picture per perk (73 and 147 files) and no animation in the menus that show
them; pictures that move under the cursor are Fallout 4's.

**Code:** `tools/generators/gen_perk_tiles.py`, `tes_runtime/legacy/perk_tiles.cpp`.

A star on a Pip-Boy's screen means nothing, but every Fallout perk was authored with a picture (its PERK `ICON`). So a
perk is a tile with its own picture, a link is a wire, and a skill not turned to is only its Vault Boy sign.

- **Models.** The menu clones one star and one line model for all trees and plays each clone's sequence for its state.
  Ours are Skyrim's two with a hidden tile and wire added to the same sequences: `Locked` is dim, `Unlocked` breathes,
  `Own` flashes and pops, `Owned` is lit with the picture dark on it. A wire is still while locked, and a pulse runs
  up it once open.
- **Getting them in.** The three model names are a table of pointers in the exe's writable data, found by its strings
  (0x2018340 on 1.6.1170; checked on 1.5.97, 1.6.659, 1.7.104 and VR too). LegacyRuntime points two of them at ours
  while a Fallout menu opens, and back when it closes.
- **Which picture.** Each clone has a material of its own, so the runtime moves its texture offset to the perk's cell
  of one atlas. `cells.<menu>.<tree>=` in `legacy_perks.txt` lists the cells in the menu's order.
- **A track names its variable twice:** in the controller and as text (`variable_1`) in the sequence's block, by which
  the engine finds it. With another variable's text the track silently never plays.
- **Moved by the runtime:** a tile's size (larger on the ring; inside a tree the chosen one fits between its name and
  its text), the frame of the chosen perk, a tree unfolding from its root, and the signs. A sign follows its skill's
  name (`SkillText<n>._x` in the menu's movie), which [the ring](#ring) places.

**Which perks show.** A perk that a game has from a DLC shows only when a registered install has it: And Stay Back
(Dead Money); Rad Absorption in Fallout 3 (Broken Steel; New Vegas has it itself). For Fallout 3 alone, a New Vegas perk
uses a picture of Fallout 3's. With both games loaded each perk is sold once and moves each game's own weapons
([records](#records)).

## <a id="records"></a>Where the perks live

`LegacyRuntime.esp` holds a perk per rank of every star, with its conditions (the level global, then the star before
it), so nothing needs a Fallout master. A perk that moves a game's weapons, or that the game's own conditions read,
is that plugin's own record under its source FormID; LegacyRuntime gives it along with the bought one.

## <a id="trees"></a>Trees

`tes5_import/actors/perk_stars.py` is the list: every star's place, skill, wire, text and effect; `ASKS` holds the
character level and SPECIAL each PERK record asks for.

**Faithful or not at all** (decided by the user, 2026-12-28). Every Fallout perk does what its own record does, with its
own ranks, numbers and text; one that cannot is left out, never given another effect. V.A.T.S. does not exist here, so
its perks are out: Commando, Sniper (accuracy in V.A.T.S.) and Plasma Spaz (its Action Points). Where the games differ, New
Vegas's version is used. The FormIDs of the three, and of ranks Gun Nut and Set Lasers for Fun never had, stay empty
(`_RETIRED` in `tools/release/more_perks.py`), so a save's other perks keep theirs.

**The texts are the games' own:** each is the PERK's DESC, or the skill's AVIF DESC, word for word. Only a name Skyrim
has another word for differs (Small Guns is Guns, Repair is Smithing, Action Points are Stamina, Hit Points are Health).
Unarmored's follow Skyrim's armor perks. Wastelander and Medicine have a line of ours: no game has the first, and Medicine
does not make a Stimpak heal more here, as its own text says. `perk_menu.cpp` moves a card's rule and requirements down
10 px, so a second line of text does not touch the rule.

**No Fallout perk asks for another** (decided by the user, 2026-12-27): any tile whose skill, level and attributes are
met can be bought, as in Fallout, where only a perk's own next rank waits for the rank before. The wires and rows stay
as a picture of how much a perk asks: along a wire and from row to row the skill never falls (a test holds this).
Unarmored keeps its real tree, as Skyrim's armor trees have.

SPECIAL is asked of the sheet's attributes, ten to a point (Perception reads Agility, Charisma Personality), through
globals LegacyRuntime sets as the menu opens; with the sheet off they stand at 100. The menu prints "Requires" for
every condition on a global that is some tree's level, so the player's own level has a global apart from Wastelander's.

| Skill | Rows from the root, with the skill each needs |
|---|---|
| Guns | Gun Nut 0-40; Rapid Reload 30, Junk Rounds 45; Cowboy 45, Grunt 45, Shotgun Surgeon 45, Finesse 50; Hand Loader 70, The Professional 70, And Stay Back 70, Better Criticals 80 |
| Energy Weapons | Set Lasers for Fun 0-20; Run 'n Gun 45, Vigilant Recycler 70; Laser Commander 90, Meltdown 90 |
| Explosives | Heave, Ho! 30; Light Step 40, Mad Bomber 45, Demolition Expert 50; Pyromaniac 60, Hit the Deck 70, Splash Damage 70 |
| Science | Daddy's Boy 0-40; Comprehension 25, Retention 40; Robotics Expert 50, Nerd Rage! 50; Computer Whiz 70, Certified Tech 80, Nuka Chemist 90 |
| Medicine | Lead Belly 0; Fast Metabolism 25, Rad Resistance 40, Life Giver 50; Chem Resistant 60, Cyborg 60, Living Anatomy 70; Rad Absorption 80 |
| Wastelander (your own level) | Lady Killer 2; Confirmed Bachelor 2, Child at Heart 4, Entomologist 4, Bloody Mess 6, Strong Back 8; Terrifying Presence 8, Home on the Range 8, Animal Friend 10, Lawbringer 14, Contract Killer 14, Adamantium Skeleton 14; Rad Child 15, Them's Good Eatin' 20, Eye for Eye 20, Nuclear Anomaly 30, the three karma perks 50 |

Where the game asks for no skill, the number is ours, so a tree has a shape: Gun Nut, Finesse, Certified Tech, Better
Criticals, Set Lasers for Fun, Light Step, Daddy's Boy, Comprehension, Retention, Fast Metabolism, Life Giver and Rad
Absorption. Hand Loader (Repair 70), Vigilant Recycler (Science 70), Rad Resistance (Survival 40) and Lead Belly (Survival
40 or Endurance 5) ask for the skill of the tree they stand in, as do Junk Rounds (Repair 45) and The Professional (Sneak 70). A second skill a
record asks for is dropped: Grunt's Explosives 20, Mad Bomber's Repair 45, Cowboy's Melee Weapons 45, Cyborg's Science 60.

Size Matters is out (the user, 2026-12-28): there is no Big Guns skill here.

**A star that only unlocks recipes** (Junk Rounds, Mad Bomber) does nothing without its DLC's records, so the runtime leaves
it out while no loaded game has the perk (`recipes` in the menu's file).

Where an effect lives:

- **Skyrim's perk entries** on keywords (`TES4Perk<group>`) the importer puts on the weapons of the game's own lists.
- **The game's own conditions**, on perks kept under their source FormID: Fast Metabolism, Comprehension, Retention,
  Lead Belly, the recipe perks, and scripts' `HasPerk` (a trap spares Light Step).
- **Robotics Expert's Deactivate** is Skyrim's Add Activate Choice entry with the source's conditions; the script it runs
  (`LegacyRobotShutdown`) is in LegacyRuntime. The robots its record leaves out (`GetIsID`) are left out here.
- **LegacyRuntime**, by star: reload speed, spread, throwing, mines, hacking after a lockout, radiation, the skill points of
  Daddy's Boy, Gun Nut and Cyborg,
  [thresholds](../commentary/tes_runtime_condition.md#perk-threshold), Nerd Rage!'s Strength of 100 at 20% Health or less,
  and [cases](../commentary/tes_runtime_condition.md#cases).
- **And Stay Back** knocks down with New Vegas's own chance (10% a pellet) and speed: `CombatFormulas_GetKnockbackSpeed` is
  (1 - 0.008 x Agility) x (50 + 10 x 5), and `PushActorAway` hands it to the same engine function.

- **Grunt** reads Honest Hearts's weapon list; New Vegas has none, so its own weapons of that list are named in
  `perks_falloutnv.py`, and Honest Hearts tags its own.
- **Certified Tech** adds 25 to the critical chance against robots, as its text says. Its record says 0.25, which New Vegas adds
  to a chance counted in percent, so there it does next to nothing. Its list for robots is Lonesome Road's, built in New
  Vegas from its own parts.
- **Eye for Eye** counts the player's own crippled limbs (head, arms, legs), 1.1 times the damage for each; the runtime keeps
  the count in a global.
- **Run 'n Gun** halves what [moving](../commentary/tes_runtime_guns.md#moving) adds to a one-handed gun's spread.

### <a id="living-anatomy"></a>Living Anatomy

`HUDMainMenu::UpdateEnemyHealth` prints the target's name, then ` HP:%d DT:%.2f`. Skyrim's `EnemyHealth` writes the name
once per target, so `living_anatomy.cpp` follows its update (virtual 1, the same layout on 1.5.97, 1.6, 1.7 and VR) and
writes the second line under the name whenever a number changes.

### <a id="wastelander"></a>Wastelander

**Decided by the user (2026-12-27): Wastelander shows no level, so it is not taken for a skill.** The framework writes
every tree's name with a level and a meter; `own_level_tree.cpp` takes both off, and inside the tree the card reads
LEVEL instead of the tree's name.

**Code:** `tes_runtime/legacy/perk_powers.cpp`, `tes5_import/actors/perks_falloutnv.py`, `perk_goods_falloutnv.py`.

Fallout's perks of no skill, bought with ordinary perk points at a character level. Dropped by the user: Swift
Learner, Toughness, Solar Powered, Fortune Finder, Travel Light, Cannibal, Scrounger. Mysterious Stranger is for later.

- **Lady Killer or Black Widow.** One star; the name and the picture follow the player's sex when the menu opens
  (`sexed.<star>=` in `legacy_perks.txt`), and the game's own perk for that sex is given, which its dialogue asks for.
- **Lists for the dead** (Lawbringer, Contract Killer, Them's Good Eatin'): Skyrim's own entry point 9, with conditions
  on the corpse. Good and evil read the karma faction's rank.
- **Bloody Mess** rolls Fallout's `iMess*` settings on every limb of whom the player kills, through the severing code.
- **Meltdown and Nuclear Anomaly** place the game's own explosion with the player as its cause, so a Meltdown can set
  off the next. The anomaly spares the player, where Fallout heals what the blast is about to take.
- **Splash Damage** widens a blast of the player's as it starts (`Explosion`, virtual 162; 163 on VR).
- **Shotgun Surgeon** ignores 10 points of the target's Damage Threshold, per pellet.
- **Rad Child** heals through the sickness stages' own abilities, 2 to 8 Health a second, as New Vegas has it.
- **The three karma perks** ask for good, neutral or bad karma of 250; the first and last set it back to 0 once.
- **Home on the Range** asks at the campfire's bench whether to craft or sleep. It needs the Activate hook, which is
  otherwise only installed for Morrowind's content.

### <a id="unarmored"></a>Unarmored

Read from the installed Skyrim.esm. "Unarmored" = no light or heavy piece on head, body, hands or feet; clothes are
fine. Names are ours.

**The constellation is the Steed** (Morrowind's `tx_birth_steed`). Skyrim's 18 perk figures
(`intconstellationimages.dds`) are objects and animals such as a bow, a flame and a helmet; none is a birthsign.
The Steed's 8 stars are already a tree: hind hoof, belly, chest, then three branches. The Lady (4 stars in one line)
cannot branch; the Lord and the Atronach have closed loops.

| Star | Skill | Perk | Effect | From |
|---|---:|---|---|---|
| Hind hoof (root) | 0, 20, 40, 60, 80 | Second Skin (5 ranks) | +20% unarmored rating per rank | Agile Defender, Juggernaut |
| Belly | 30 | Unencumbered | +25% rating when wholly unarmored | Custom Fit, Well Fitted |
| Chest | 50 | Sure Footing | half stagger when wholly unarmored | Tower of Strength |
| Tail, middle | 50 | Light Landing | half falling damage when wholly unarmored | Cushioned |
| Tail, end | 60 | Wind Walker | Skyrim's own Wind Walker ability | Wind Walker |
| Mane | 70 | Empty Hands | +20% rating with no shield either | Matching Set |
| Head | 100 | Untouchable | 10% chance to take no damage from a melee hit | Deft Movement |
| Foreleg | 100 | Kick Back | Skyrim's own Reflect Blows ability, when wholly unarmored | Reflect Blows |

**Sky:** see [the skies](#domes). A darkened picture was less than half as bright as Skyrim's own sky (mean 37
against 80). The blue suits the type: Morrowind's SKIL record files Unarmored under Magic.

**Placing stars on the picture:** the menu mirrors a tree's x and looks up at it. At 2560 x 1440, with g = `y`, a star
shows at x = 1280 - 74.5 `x` / (1 + .165 g), y = (721.8 - 6.35 g) / (1 + .165 g) (fitted to eight stars within 3 px).

Unhindered and Conditioning (worn armor weighs nothing) have nothing to act on. The rating perks cannot be Skyrim's
Mod Armor Rating entry, which scales a worn piece: the runtime holds the rating on `DamageResist`, so it applies them
in `HoldUnarmoredArmor`. The rest are ordinary perk entries.

## <a id="skills"></a>The two new skills

Energy Weapons is every weapon authored with actor value 34; Big Guns stays in Guns. Medicine takes over what read
Restoration: dialogue conditions, scripts and the Medicine book.
[Numbers](../commentary/tes_runtime_custom_skills.md#pace).

## <a id="criticals"></a>Critical hits on guns

`CRDT` is exported and written: damage, chance multiplier, on death, effect. Skyrim gives no chance without a perk, so
`TES4PerkCriticals`, which every player holds, gives a Fallout weapon 5%, Fallout's chance at Luck 5; the sheet's Luck
moves it from there.

## <a id="pace"></a>Leveling speed (measured from the records 2026-12-26; built)

All curves already are Skyrim's; what differs is the experience a use brings.

| Skill | Today | Against Skyrim | Proposed |
|---|---|---|---|
| Guns, Energy Weapons | 9.3 x the gun's damage, per hit | Archery pays 9.3 x the bow's damage alone, but the arrow adds as much again: the bow is 43-47% of the hit from Long Bow to Daedric. A gun's damage is all its own, so it earns about 2.2 times Archery's experience for the same harm | 4.2 (9.3 x 0.45) |
| Explosives | 1.35 x the blast's damage, once | a third of the Guns rate above, with far fewer uses | 4.2, for health really taken, at most the blast's damage |
| Science | Lockpicking's rate per hack | all of Skyrim.esm's locks hold 207,590 experience (15 to 100 needs 91,601). All New Vegas terminals: 73, 19,855, Science 15 to 51. All Fallout 3's: 187, 43,990, to 73 | 3 x per hack: about 83 and 100; also paid by Science recipes |
| Medicine | new | Healing pays 2.4 per health point, Fast Healing 2.9 | start at 2.4, then set from a count of the stimpaks in each game: supply is limited, as terminals are |
| Unarmored | the hit's own armor experience at Light Armor's rate | the same | no change |

Each shotgun pellet lands as its own hit and once paid the whole gun's damage (18 New Vegas and Fallout 3 shotguns fire
7 to 14), so a hit now pays the gun's damage divided by its projectiles.

Guns pays per harm done, not per shot, so fire rate does not matter: this replaces the on-hold
[Fallout experience plan](fallout_skill_experience.md).

## <a id="sheet"></a>The character sheet, cut down (built)

- **Keep:** attributes, class, birthsign, factions, and the statistics (fame, reputation, bounties).
- **Drop:** the skill list. Skyrim's skills are in its perks menu, the others in More Perks. What only the list says
  moves: an attribute's tooltip names the skills it governs.
- **Look:** one plain dark Skyrim-style panel at the left edge, over the perks, in place of the framed Morrowind window.

## Order

1. Leveling speed of the skills already shipped.
2. The menu with Unarmored alone, tested with only Morrowind installed.
3. Energy Weapons and critical hits, then the Pip-Boy look with the Guns and Energy Weapons trees.
4. Medicine, then the Explosives, Science and Medicine trees.
5. The sheet, once the skills it lists have a page elsewhere.
