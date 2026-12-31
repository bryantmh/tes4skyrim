# Fixes after the Redguard release

## Before you update
- **Back up your saves.**

## Highlights
- The GOG release of Redguard can be converted.
- Skyrim's clothes, cliffs, rocks and dirt look as they should again.
- Nehrim's world map works in Enderal, as a painting or as 3D land.
- People in mods with several plugins no longer turn purple.

## Skyrim
- **Clothes:** the body patch no longer changes any clothing model. Some sleeved clothes, such as Gerdur's dress, tore open.
- **Landscape:** the LOD mod no longer flattens the surface detail of Skyrim's cliffs, rocks and dirt.
- **Start mod:** Unbound's journal and objectives show their text instead of numbers, in your game's language.

## Redguard
- **GOG release:** models, textures, movies and music are all found in a GOG install. Before, the export lost the models and could crash.
- A single missing texture no longer stops the export. It is drawn in a plain color, with a warning.
- Clavicus Vile's doors stand at full height instead of sunk in the ground.
- The Dwarven spike trap and the caverns' ropes are in their proper positions and at full length.
- Redguard Remastered's changes come as a 0.1 MB patch, so the four large downloads stay as they are.

## Oblivion and Nehrim
- Nehrim's distant farmhouses are no longer purple.
- 44 of Nehrim's textures and 2 of Oblivion's that Skyrim refused to load now work.
- Voice packs that replace a game's own lines are converted, such as the recordings in Nehrim's English translation.

## Morrowind
- Quests already open in an older save show their quest markers as soon as it loads.

## Fallout 3 and New Vegas
- Fights no longer tell you to press V for VATS, which converted games don't have.
- Interiors use Fallout's room and portal data, so the game draws only what can be seen from the room you are in. This also clears 922 plugin errors in New Vegas and 774 in Fallout 3.

## Enderal
- **World map:** converted worlds show Skyrim's 3D map, with markers in the right places. For Nehrim, choose its painted map or its 3D land in the MCM.
- **Character sheet:** in the Skyrim design, it fits inside the Hero Menu instead of covering part of it.

## Mods
- **Ground:** a mod that only moves objects no longer undoes the terrain of the mods loaded before it. With Better Imperial City, people in the Arena and Arboretum districts could be buried to the waist.
- **Faces:** converting a mod's second plugin no longer deletes the first one's skins. In Better Cities, 580 of 1,802 faces were purple.
- **Weapons:** weapons that a mod replaces, as in Morrowind Rebirth, are sheathed on the hip and back instead of between the legs.
- **Added archives:** a mod added as an archive is read from that archive, even if its plugin was converted from a Data folder before. New voices in it were being skipped.

## Several games
- **Hair:** NPC hair in Oblivion, Nehrim and Fallout is no longer green with Community Shaders.
- **World map clouds:** building LOD for one world no longer deletes the map clouds of the other games.

## The TESRACT window
- When a newer version is out, TESRACT asks at startup whether to update. You can turn this off in Advanced > TESRACT.
- TESRACT offers to download xWMAEncode the first time it starts.
- If a needed tool is missing, Convert names the tool and the step before you start, instead of stopping partway.

## Behind the scenes
- A new command-line tool in the source code removes a converted plugin from a save.
