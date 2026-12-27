# More Perks: a perk menu for the skills Skyrim lacks

**Status (2026-12-26):** built, and seen in New Vegas and Morrowind on the test instance (1.6.1170).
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

- [Custom Skills Framework](https://github.com/Exit-9B/CustomSkills) (Parapets, MIT) runs `StatsMenu` itself on
  trees described by `SKSE/Plugins/CustomSkills/*.json`: the camera, the turning, the stars and the buying are the
  engine's. It is a requirement, not shipped with us: 3.2.0 covers AE 1.6 and 1.7,
  [Fuzzlesz's build](https://github.com/Fuzzlesz/CustomSkills-1.5) SE 1.5.97 and
  [Domek97's](https://github.com/Domek97/CustomSkillsVR) VR; all three read the same files. Without it the button
  says so, and the skills still level.
- One file per set of installed games (`tools/release/more_perks.py`): Morrowind, Fallout 3, New Vegas, and
  Morrowind with either. A star only New Vegas has is left out for Fallout 3 alone.
- LegacyRuntime (`more_perks.cpp`) writes the levels to globals, raises that file's `showMenu` global and closes the
  perks menu; the framework opens it again on the trees. They spend Skyrim's own perk points.

### <a id="domes"></a>The skies

The camera's flight is an animation in the sky's own mesh (`CameraIntro`, `CameraOutro` and `Idle` move
`CameraPosition`), so each sky is Skyrim's `intperkskydome.nif` with other pictures (`tools/generators/gen_perk_domes.py`):

- `Point00`, `Point01`... hold the stars, one per tree at even angles, 99.3 units out (Skyrim's stand 20 degrees
  apart). The camera takes the point 20 degrees over as its right (`cameraRightPoint`), so one more point follows
  the trees'.
- `cImage00` is the picture that fades in behind Unarmored's tree: Oblivion's Steed.
- `Panarama` carries Unarmored's sky: Webb's near-infrared Cosmic Cliffs in its published colors (credit NASA, ESA,
  CSA, STScI; `weic2205a`), lowered so the Steed stands in the blue above the ridge.
- Fallout's skills have a Pip-Boy's glass: `Glass`, an evenly lit sphere round the camera, then `GlassFacing`, a
  billboard (mode 2, as Skyrim's stars) with the corner shade, the skills' signs and the scan lines. Lines painted on
  any shape round the camera bend toward the screen's edges; on the billboard they stay level, also while turning.
- None of the glass tests depth: Skyrim's `Panarama` (radius 3376) and the sheets 3000 units off cut through each other.
- With both on the menu, the runtime fades the whole glass by how far Unarmored's name stands from the middle, so the
  sky dissolves in step with the turn. Fading fixed angles of the sky left half a sky beside Guns: the camera sees 44
  degrees to each side and the trees are 60 apart.

### <a id="tiles"></a>Fallout's perks as Pip-Boy pictures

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
  name (`SkillText<n>._x` in the menu's movie), which Custom Skills Framework spaces by the number of skills and the
  width of the screen.

**Which perks show.** Fallout 3 has 27, New Vegas and TTW 34. A perk that a game has from a DLC shows only when a
registered install has it: And Stay Back (Dead Money); Nuka Chemist and Rad Absorption in Fallout 3 (Broken Steel;
New Vegas has both itself). All three end a branch. For Fallout 3 alone, a New Vegas perk uses a picture of Fallout 3's.
With both games loaded each perk is sold once and moves each game's own weapons ([records](#records)).

**Coverage** (playable perks by name, traits left out, 2026-12-26): Fallout 3 with DLC 20 of 78, New Vegas with DLC 30
of 122, both together 34 of 151 (23%).

## <a id="records"></a>Where the perks live

`LegacyRuntime.esp` holds a perk per rank of every star, with its conditions (the level global, then the star before
it), so nothing needs a Fallout master. A perk that moves a game's weapons, or that the game's own conditions read,
is that plugin's own record under its source FormID; LegacyRuntime gives it along with the bought one.

## <a id="trees"></a>Trees

`tes5_import/actors/perk_stars.py` is the list: every star's place, skill, prerequisites, text and effect. Root perks
of the weapon skills are Skyrim's five ranks of +20% damage; other Fallout perks keep their authored numbers. SPECIAL
and character-level requirements are dropped, and V.A.T.S. perks have a real-time version (Sniper: aiming down sights).

| Skill | Stars, with the skill each needs |
|---|---|
| Guns | Gun Nut 0-80; Rapid Reload 30 > Cowboy 45, Hand Loader 70; Commando 40 > Sniper 60; Size Matters 40-70 > And Stay Back 70; Finesse 50 > Better Criticals 80 |
| Energy Weapons | Set Lasers for Fun 0-80; Run 'n Gun 45 > Vigilant Recycler 70; Plasma Spaz 70 > Laser Commander 90 |
| Explosives | Demolition Expert 0-60; Heave, Ho! 30; Light Step 40 > Hit the Deck 70; Pyromaniac 60 |
| Science | Daddy's Boy 0-40; Comprehension 25 > Retention 40; Robotics Expert 50 > Computer Whiz 70 > Nuka Chemist 90; Nerd Rage! 50 |
| Medicine | Fast Metabolism 0; Lead Belly 25 > Rad Resistance 40 > Rad Absorption 80; Life Giver 50 > Cyborg 60; Living Anatomy 70 |

Fallout 3 alone lacks the weapon lists of Cowboy, And Stay Back, Plasma Spaz and Laser Commander, and the recipes of
Hand Loader, Vigilant Recycler and Nuka Chemist. Where an effect lives:

- **Skyrim's perk entries** on keywords (`TES4Perk<group>`) the importer puts on the weapons of the game's own lists.
- **The game's own conditions**, on perks kept under their source FormID: Fast Metabolism, Comprehension, Retention,
  the recipe perks, and scripts' `HasPerk` (a trap spares Light Step).
- **LegacyRuntime**, by star: reload speed, spread, throwing, mines, hacking after a lockout, radiation, Daddy's Boy.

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
