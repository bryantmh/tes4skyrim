# LegacyRuntime settings and their MCM page

**Code:** `tes_runtime/legacy/settings.{h,cpp}`, `tes_runtime/mcm/LegacyRuntimeMCM.psc`,
`tools/release/make_runtime_mcm.py`, `tools/release/package_runtime_dll.py`.

`LegacyRuntime.ini` (`SKSE\Plugins\LegacyRuntime\`) holds the settings: `[Menus]` `Style` and `Icons`, `[CharacterSheet]`
`Enabled`, `SkillCap` and `Hotkey`, `[Guns]` `ReloadKey`, `ZoomKey` and `BashKey`, `[Dismemberment]`
`Enabled`, `[Condition]` `Enabled`, `SkyrimWeapons` and `RepairKey`, `[Stability]`
`DeferredMovement`, `[Journal]` `StageText`, `[QuestMarkers]` `Enabled`, `[PlayerVoice]` `Enabled`, and `[Redguard]` `RopeHints`. `settings.h` names each once, with the value it has when unset, and every reader goes
through it.

## <a id="mcm-page"></a>The MCM page

`TESRuntime` ships `LegacyRuntime.esp` (master `Skyrim.esm`, no ESL flag, as TESGameSelect)
with one GLOB per setting and a Start Game Enabled quest, listed in `Seq\LegacyRuntime.seq` so
it starts on an existing save too. The quest runs `LegacyRuntimeMCM` (extends SkyUI's
`SKI_ConfigBase`) and holds a Player alias running SkyUI's `SKI_PlayerLoadGameAlias`, the
pattern every SkyUI MCM uses. SkyUI is recommended, not required: without it neither script
binds, the page never appears, and the runtime runs on the ini as before.

The page has no copy of any value. Papyrus cannot read the ini and the DLL registers no
native functions, so the script talks to the DLL through SKSE mod events, which the DLL
already receives (`mod_event.h`). `Form.SendModEvent` makes the form it is called on the
event's sender, and SKSE dispatches it synchronously (`PapyrusForm.cpp`
`g_modCallbackEventDispatcher.SendEvent`), so a setting's own global is the reply slot:

- `LegacyRuntimeReadSetting`, string `"Section.Key"`: the DLL writes the ini's value into the
  sending global (TESGlobal value at +0x34; form type 9 checked first);
- `LegacyRuntimeWriteSetting`, the same string and the new value: the DLL writes the ini
  (`WritePrivateProfileString`, so its comments stay), applies the value, then fills the
  global as a read does.

When `SendModEvent` returns, the script reads the global. The page re-reads every value each
time it opens, so a hand-edited ini shows as it is.

The page is two columns. Left, what reaches every game: Gameplay, then Interface. Right, what one game alone
has: Fallout, then Redguard, with Other below them. In a category the settings come first and the keys last. A new
setting joins one of these; it does not get a header of its own.

`Menus.StylesShipped` and `Menus.IconsShipped` are read the same way and are never in the ini: a
bit for each look and icon set the package holds, from which the page fills its two drop-down lists.
Skyrim pools strings ignoring case, so a label can come back in the case some other mod or the
engine used first: "Morrowind" showed as "morrowind", and "Other" as "OTHER". Those two labels end in a space, which no
other string does.

Keys are virtual-key codes in the ini (as documented there) and DirectInput scan codes in
SkyUI's key-map option. The DLL converts: mouse buttons map to SkyUI's 256-260 (left, right,
middle, then the side buttons, `VK_XBUTTON1` = 259); keyboard keys go through
`MapVirtualKey`, an `0xE0`-prefixed scan code becoming the `0x80` bit. A gamepad button has no
virtual-key code: the DLL refuses it and the page shows the old key again.

The script compiles at packaging time against `tes_runtime/mcm/headers/SKI_ConfigBase.psc`,
a compile-only stub declaring just the API calls the page makes with SkyUI's own signatures.
SkyUI's repository grants no license for its headers, so they are not vendored. The stub is
an import path only, never compiled or shipped: SkyUI's real script runs in game.

## <a id="converter-choices"></a>What the converter's window chooses

`CharacterSheet.SkillCap`, `Condition.Enabled`, `Condition.SkyrimWeapons` and `QuestMarkers.Enabled` ship commented out.
Unset, a setting reads `menu_default.txt` beside the ini (`ConverterChoice`), which packaging writes from the window's
Settings step, then `settings.h`'s fallback. A value in the ini, so any the MCM wrote, wins.

An install keeps the player's ini, and older ones had these lines set. `install._free_defaults` comments out a kept line
that only repeats the default, so the converter's choice reaches that player. It does so once: a line below its own
commented one was written by the MCM since, and stays.

## <a id="applied-live"></a>Applied the moment it changes

A feature registers each setting it reads with `WatchSetting`, which applies the value at
load and again whenever the MCM writes one, on the Papyrus thread:

| Setting | Applied |
|---|---|
| `Menus.Style`, `Menus.Icons` | the look and icon set of the shared menus, when each next opens; with no value in the ini, the converter's choice ([menu variants](morrowind_runtime.md#menu-variants)) |
| `CharacterSheet.Enabled` | `SetSheetEnabled`; the windows install either way. Off closes an open sheet, hides the perks button and takes no chargen request ([sheet off](morrowind_runtime.md#sheet-off)) |
| `CharacterSheet.SkillCap` | the cap, still only while the windows and the tick run |
| `CharacterSheet.Hotkey` | the key the tick polls and the perks button's key cap (next time it shows) |
| `Guns.ReloadKey`, `Guns.ZoomKey`, `Guns.BashKey` | the keys the key thread polls |
| `Dismemberment.Enabled` | with no value in the ini, on when a converted Fallout game is installed; the hooks install either way; off, nothing severs and a 3D load re-severs nothing; back on, loaded actors get their severed parts back ([dismemberment](asset_convert_falloutnv.md#setting)) |
| `Condition.Enabled`, `Condition.SkyrimWeapons` | read by every hook; off, no weapon or armor wears, every damage, rating and price is the engine's, and the smiths' Repair topics go away. Conditions already worn are kept ([weapon and armor condition](tes_runtime_condition.md)) |
| `Condition.RepairKey` | the key polled while the inventory is open |
| `QuestMarkers.Enabled` | written into every loaded `TES4QuestMarkers` global, which the markers are gated on ([quest markers](tes_runtime_quest_markers.md)) |
| `PlayerVoice.Enabled` | read at every pick and remark, and each second for the scripts' `RGCyrusSilent`; with no value in the ini, on for a male character and off for a female one, asked anew each time ([the player's voice](tes_runtime_player_voice.md#setting)) |
| `Limbs.Enabled` | read at every hit, fall and tick; switched off (in play, or in the ini before a save is loaded beside a converted Fallout game), the player's limbs are healed and every slowed actor walks freely again; with no value in the ini, on when a converted Fallout game is installed ([crippled limbs](tes_runtime_limbs.md)) |
| `Limbs.Notices` | read as each limb is crippled ([the notices](tes_runtime_limbs.md#notices)) |
| `Redguard.RopeHints` | read each time the hints are drawn ([key hints](tes4_export_redguard.md#rope-prompt)) |
| `Journal.StageText` | read at every click; the script is loaded into the next journal opened with it on ([script movie](tes_runtime_journal.md#script-movie)) |
| `Music.BattleByLand` | read twice a second; the lists change before the next fight, never under a playing one ([battle music](tes_runtime_battle_music.md#setting)) |
| `Stability.DeferredMovement` | the hooks install either way; off, a far-away actor the full movement pool turns away runs inline as the engine does ([movement queue](tes_runtime_movement_queue.md#the-fix)) |

A setting whose feature is not installed (no Morrowind game loaded, so no sheet) still reads
and writes the ini, and takes effect the next time the feature installs.

## <a id="verified"></a>Verified (2026-12-12)

Headless AE 1.6.1170, Morrowind.esm + SkyUI 5.2 SE: the page lists all six settings with the
ini's values (C, M4, M2, toggles on); setting the sheet key to K wrote `Hotkey=75` and the perks
button read K at once, and K opened the sheet; switching the sheet off wrote `Enabled=0` and the
perks button was gone at once. The `[Guns]` keys and `Dismemberment` were not exercised in game
(no Fallout plugin loaded), nor were SE 1.5.97 and VR (no new addresses; the GLOB value offset is
the one every build already uses).

Before this page the sheet installed nothing when `Enabled=0`, so script calls that only
the chargen install wires (`menuOpen`, `boundKeyName`, `closeMenu`) were missing with the sheet off.
They now work either way.
