Scriptname LegacyRuntimeMCM extends SKI_ConfigBase
{The Legacy Runtime's MCM page: every LegacyRuntime.ini setting. Each is read from and written
through LegacyRuntime.dll, which keeps the ini and applies a change at once, by a mod event sent
from the setting's own global (settings.h in tes_runtime/legacy).}

GlobalVariable Property SheetEnabled Auto
GlobalVariable Property SheetSkillCap Auto
GlobalVariable Property SheetHotkey Auto
GlobalVariable Property GunsReloadKey Auto
GlobalVariable Property GunsZoomKey Auto
GlobalVariable Property DismembermentEnabled Auto
GlobalVariable Property DeferredMovement Auto
GlobalVariable Property ConditionEnabled Auto
GlobalVariable Property ConditionSkyrim Auto
GlobalVariable Property ConditionRepairKey Auto
GlobalVariable Property GunsBashKey Auto
GlobalVariable Property QuestMarkers Auto
GlobalVariable Property PlayerVoice Auto
GlobalVariable Property RopeHints Auto
GlobalVariable Property LimbsEnabled Auto
GlobalVariable Property MenuStyle Auto
GlobalVariable Property MenuIcons Auto
GlobalVariable Property BattleMusicByLand Auto

int[] optionIds

Event OnConfigInit()
	ModName = "Legacy Runtime"
EndEvent

Event OnPageReset(string a_page)
	optionIds = new int[18]
	SetCursorFillMode(TOP_TO_BOTTOM)
	AddHeaderOption("Menus")
	AddSetting(15)
	AddSetting(16)
	AddHeaderOption("Morrowind character sheet")
	AddSetting(0)
	AddSetting(1)
	AddSetting(2)
	AddHeaderOption("Morrowind and Redguard quests")
	AddSetting(11)
	AddHeaderOption("Music")
	AddSetting(17)
	AddHeaderOption("Redguard")
	AddSetting(12)
	AddSetting(13)
	AddHeaderOption("Fallout guns")
	AddSetting(3)
	AddSetting(4)
	AddSetting(10)
	AddHeaderOption("Fallout limbs")
	AddSetting(5)
	AddSetting(14)
	AddHeaderOption("Weapon and armor condition")
	AddSetting(7)
	AddSetting(8)
	AddSetting(9)
	AddHeaderOption("Stability")
	AddSetting(6)
EndEvent

Event OnOptionSelect(int a_option)
	int i = optionIds.Find(a_option)
	if i >= 0 && !IsKey(i) && !IsList(i)
		SetToggleOptionValue(a_option, WriteSetting(i, 1 - ReadSetting(i)) != 0)
	endif
EndEvent

Event OnOptionKeyMapChange(int a_option, int a_keyCode, string a_conflictControl, string a_conflictName)
	int i = optionIds.Find(a_option)
	if i >= 0
		SetKeyMapOptionValue(a_option, WriteSetting(i, a_keyCode))
	endif
EndEvent

Event OnOptionMenuOpen(int a_option)
	int i = optionIds.Find(a_option)
	if i < 0 || !IsList(i)
		return
	endif
	int shipped = ReadShipped(i)
	int current = ReadSetting(i)
	int start = 0
	string[] names = Utility.CreateStringArray(CountChoices(shipped))
	int n = 0
	while n < names.Length
		int value = ChoiceAt(shipped, n)
		names[n] = ChoiceName(i, value)
		if value == current
			start = n
		endif
		n += 1
	endwhile
	SetMenuDialogOptions(names)
	SetMenuDialogStartIndex(start)
	SetMenuDialogDefaultIndex(start)
EndEvent

Event OnOptionMenuAccept(int a_option, int a_index)
	int i = optionIds.Find(a_option)
	if i >= 0 && a_index >= 0
		int value = ChoiceAt(ReadShipped(i), a_index)
		if value >= 0
			SetMenuOptionValue(a_option, ChoiceName(i, WriteSetting(i, value)))
		endif
	endif
EndEvent

Event OnOptionHighlight(int a_option)
	int i = optionIds.Find(a_option)
	if i >= 0
		SetInfoText(SettingInfo(i))
	endif
EndEvent

Function AddSetting(int i)
	if IsKey(i)
		optionIds[i] = AddKeyMapOption(SettingLabel(i), ReadSetting(i))
	elseif IsList(i)
		int flags = OPTION_FLAG_NONE
		if CountChoices(ReadShipped(i)) < 2
			flags = OPTION_FLAG_DISABLED
		endif
		optionIds[i] = AddMenuOption(SettingLabel(i), ChoiceName(i, ReadSetting(i)), flags)
	else
		optionIds[i] = AddToggleOption(SettingLabel(i), ReadSetting(i) != 0)
	endif
EndFunction

int Function ReadSetting(int i)
	GlobalVariable setting = SettingGlobal(i)
	setting.SendModEvent("LegacyRuntimeReadSetting", SettingName(i))
	return setting.GetValueInt()
EndFunction

int Function WriteSetting(int i, int value)
	GlobalVariable setting = SettingGlobal(i)
	setting.SendModEvent("LegacyRuntimeWriteSetting", SettingName(i), value as float)
	return setting.GetValueInt()
EndFunction

bool Function IsKey(int i)
	return (i >= 2 && i <= 4) || i == 9 || i == 10
EndFunction

bool Function IsList(int i)
	return i == 15 || i == 16
EndFunction

; The looks or icon sets installed for list setting i, a bit each.
int Function ReadShipped(int i)
	GlobalVariable setting = SettingGlobal(i)
	if i == 15
		setting.SendModEvent("LegacyRuntimeReadSetting", "Menus.StylesShipped")
	else
		setting.SendModEvent("LegacyRuntimeReadSetting", "Menus.IconsShipped")
	endif
	return setting.GetValueInt()
EndFunction

int Function CountChoices(int shipped)
	int count = 0
	while shipped > 0
		count += shipped % 2
		shipped = shipped / 2
	endwhile
	return count
EndFunction

; The value of the nth installed choice, from 0; -1 past the last.
int Function ChoiceAt(int shipped, int n)
	int value = 0
	while shipped > 0
		if shipped % 2 == 1
			if n == 0
				return value
			endif
			n -= 1
		endif
		shipped = shipped / 2
		value += 1
	endwhile
	return -1
EndFunction

; A look's or icon set's name, in the order of menu_style.cpp.
; The space ends Morrowind's so that Skyrim, which pools strings ignoring case, cannot answer "morrowind".
string Function ChoiceName(int i, int value)
	if value == 0
		return "Morrowind "
	elseif value == 1
		return "Oblivion"
	elseif i == 16
		return "Fallout"
	elseif value == 2
		return "Skyrim"
	elseif value == 3
		return "Fallout 3 (green)"
	elseif value == 4
		return "New Vegas (amber)"
	endif
	return "Fallout (white)"
EndFunction

GlobalVariable Function SettingGlobal(int i)
	if i == 0
		return SheetEnabled
	elseif i == 1
		return SheetSkillCap
	elseif i == 2
		return SheetHotkey
	elseif i == 3
		return GunsReloadKey
	elseif i == 4
		return GunsZoomKey
	elseif i == 5
		return DismembermentEnabled
	elseif i == 7
		return ConditionEnabled
	elseif i == 8
		return ConditionSkyrim
	elseif i == 9
		return ConditionRepairKey
	elseif i == 10
		return GunsBashKey
	elseif i == 11
		return QuestMarkers
	elseif i == 12
		return PlayerVoice
	elseif i == 13
		return RopeHints
	elseif i == 14
		return LimbsEnabled
	elseif i == 15
		return MenuStyle
	elseif i == 16
		return MenuIcons
	elseif i == 17
		return BattleMusicByLand
	endif
	return DeferredMovement
EndFunction

string Function SettingName(int i)
	if i == 0
		return "CharacterSheet.Enabled"
	elseif i == 1
		return "CharacterSheet.SkillCap"
	elseif i == 2
		return "CharacterSheet.Hotkey"
	elseif i == 3
		return "Guns.ReloadKey"
	elseif i == 4
		return "Guns.ZoomKey"
	elseif i == 5
		return "Dismemberment.Enabled"
	elseif i == 7
		return "Condition.Enabled"
	elseif i == 8
		return "Condition.SkyrimWeapons"
	elseif i == 9
		return "Condition.RepairKey"
	elseif i == 10
		return "Guns.BashKey"
	elseif i == 11
		return "QuestMarkers.Enabled"
	elseif i == 12
		return "PlayerVoice.Enabled"
	elseif i == 13
		return "Redguard.RopeHints"
	elseif i == 14
		return "Limbs.Enabled"
	elseif i == 15
		return "Menus.Style"
	elseif i == 16
		return "Menus.Icons"
	elseif i == 17
		return "Music.BattleByLand"
	endif
	return "Stability.DeferredMovement"
EndFunction

string Function SettingLabel(int i)
	if i == 0
		return "Character sheet"
	elseif i == 1
		return "Skill cap"
	elseif i == 2
		return "Character sheet key"
	elseif i == 3
		return "Reload key"
	elseif i == 4
		return "Aim key"
	elseif i == 5
		return "Dismemberment"
	elseif i == 7
		return "Weapons and armor wear out"
	elseif i == 8
		return "Skyrim's own too"
	elseif i == 9
		return "Repair key"
	elseif i == 10
		return "Bash key"
	elseif i == 11
		return "Quest markers"
	elseif i == 12
		return "Cyrus speaks"
	elseif i == 13
		return "Rope control hints"
	elseif i == 14
		return "Crippled limbs"
	elseif i == 15
		return "Look"
	elseif i == 16
		return "Icons"
	elseif i == 17
		return "Battle music by land"
	endif
	return "Deferred far-away movement"
EndFunction

string Function SettingInfo(int i)
	if i == 0
		return "Morrowind's character sheet: its stats window, its level-up screen and the attributes' buffs. Off: every attribute reads 100 and Skyrim plays as vanilla."
	elseif i == 1
		return "A skill cannot rise above its governing attribute through use or a trainer, as Morrowind's trainers refuse. Books and quest rewards still raise it. Only with the character sheet on."
	elseif i == 2
		return "Opens the character sheet from Skyrim's perks menu."
	elseif i == 3
		return "Reloads the Fallout gun in your hands."
	elseif i == 4
		return "Held to aim a Fallout gun down its sights."
	elseif i == 5
		return "A killing blow from a Fallout weapon can sever or blow off the limb it struck, as the weapon allows. Off: bodies stay whole."
	elseif i == 7
		return "Weapons and armor of converted games wear with use, deal or protect less and sell for less, and break at 0 until repaired with a hammer, parts, a spare or by a smith. Tempering is separate and unchanged."
	elseif i == 8
		return "Skyrim's own weapons and armor wear as well, by Oblivion's rules. A repair hammer or a blacksmith mends them."
	elseif i == 9
		return "Opens your repairs from the inventory. Using a repair hammer there does the same."
	elseif i == 10
		return "Bashes with the Fallout gun in your hands; held, a power bash."
	elseif i == 11
		return "Shows where an objective leads on the compass and the map, in the games that never had quest markers: Redguard, Morrowind and its mods. Other games' markers always show."
	elseif i == 12
		return "The line you pick is said aloud in Cyrus's own voice before the answer. Skipping ends your line first, then the answer. On from the start for a male character, off for a female one."
	elseif i == 13
		return "Shows which keys or controller buttons take hold of a rope, swing, climb, leap off and let go. They are the ones you have bound in Skyrim's own controls."
	elseif i == 14
		return "Hits and falls wear your limbs down, and everyone else's. A crippled leg slows, an arm weakens blows and spoils aim, a head brings concussions. Sleep, limb medicine, or healing at full health mends them."
	elseif i == 15
		return "The look of the menus every converted game shares: dialogue, level-up, class and birthsign, repairs and spellmaking. The next menu you open has it."
	elseif i == 16
		return "Whose icons and pictures those menus and the character sheet show. The next menu you open has them."
	elseif i == 17
		return "Off: every game's battle music takes turns in every fight, Skyrim's own included. On: a fight plays only the battle music of the game whose land you are in. The next fight has it."
	endif
	return "Prevents a freeze: when more far-away NPCs move at once than Skyrim's 1024 slots hold, the extra ones move a moment later instead of inside an engine lock that one walking near the player can hang on. Off: the engine's own behavior."
EndFunction
