// LegacyRuntime.ini's settings, each applied the moment it changes. The MCM
// page (LegacyRuntime.esp) reads and writes them through two mod events sent
// from the setting's own GlobalVariable: the DLL fills that global with the
// setting's value, or writes the ini, applies the new value and fills it.
// See: docs/commentary/tes_runtime_settings.md

#pragma once

#include "menu_style.h"
#include "skse_abi.h"

namespace tesruntime {

// 1 while the player character is male (player_voice.cpp).
int PlayerIsMale();

// 1 while a converted Fallout game is installed (fallout_part.cpp).
int FalloutInstalled();

// One ini setting: its [section] and key, the value it has when unset, and
// whether it is a key (a virtual-key code in the ini, a DirectInput scan code
// in the MCM). With `unset`, that is asked for the unset value instead.
struct IniSetting {
    const char* section;
    const char* key;
    int fallback;
    bool keyCode;
    int (*unset)() = nullptr;
};

inline constexpr IniSetting kSheetEnabled{"CharacterSheet", "Enabled", 1, false};
inline constexpr IniSetting kSheetSkillCap{"CharacterSheet", "SkillCap", 1, false};
inline constexpr IniSetting kSheetHotkey{"CharacterSheet", "Hotkey", 'C', true};
inline constexpr IniSetting kGunsReloadKey{"Guns", "ReloadKey", 0x05, true};  // VK_XBUTTON1
inline constexpr IniSetting kGunsZoomKey{"Guns", "ZoomKey", 0x02, true};      // VK_RBUTTON
inline constexpr IniSetting kGunsBashKey{"Guns", "BashKey", 'V', true};
inline constexpr IniSetting kDismembermentEnabled{"Dismemberment", "Enabled", 1, false, FalloutInstalled};
inline constexpr IniSetting kLimbsEnabled{"Limbs", "Enabled", 1, false, FalloutInstalled};
inline constexpr IniSetting kLimbsNotices{"Limbs", "Notices", 1, false};
inline constexpr IniSetting kDeferredMovement{"Stability", "DeferredMovement", 0, false};
inline constexpr IniSetting kQuestMarkers{"QuestMarkers", "Enabled", 0, false};
inline constexpr IniSetting kPlayerVoice{"PlayerVoice", "Enabled", 1, false, PlayerIsMale};
inline constexpr IniSetting kRopeHints{"Redguard", "RopeHints", 1, false};
inline constexpr IniSetting kConditionEnabled{"Condition", "Enabled", 1, false};
inline constexpr IniSetting kConditionSkyrim{"Condition", "SkyrimWeapons", 0, false};
inline constexpr IniSetting kConditionRepairKey{"Condition", "RepairKey", 'X', true};
inline constexpr IniSetting kMenuStyle{"Menus", "Style", 0, false, DefaultMenuStyle};
inline constexpr IniSetting kMenuIcons{"Menus", "Icons", 0, false, DefaultMenuIcons};
inline constexpr IniSetting kChargenMenus{"Menus", "ClassAndBirthsign", 1, false, DefaultChargenMenus};
inline constexpr IniSetting kBattleMusicByLand{"Music", "BattleByLand", 1, false};
inline constexpr IniSetting kJournalStageText{"Journal", "StageText", 1, false};
// Never in the ini: which looks and icon sets the MCM may offer, a bit each.
inline constexpr IniSetting kMenuStylesShipped{"Menus", "StylesShipped", 0, false, MenuStylesShipped};
inline constexpr IniSetting kMenuIconsShipped{"Menus", "IconsShipped", 0, false, MenuIconsShipped};

// The setting's value in the ini; unset, what the converter's window chose, else its fallback.
int SettingValue(const IniSetting& setting);

// Calls `apply` with the setting's value now, and again with each value the
// MCM sets. One `apply` per setting; it runs on the Papyrus thread.
void WatchSetting(const IniSetting& setting, void (*apply)(int value));

// Registers the mod-event sink the MCM talks to. False, logged, without one.
bool InstallSettingsEvents(SKSEMessagingInterface* messaging);

}  // namespace tesruntime
