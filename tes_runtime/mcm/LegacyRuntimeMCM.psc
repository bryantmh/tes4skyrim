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

int[] optionIds

Event OnConfigInit()
	ModName = "Legacy Runtime"
EndEvent

Event OnPageReset(string a_page)
	optionIds = new int[7]
	SetCursorFillMode(TOP_TO_BOTTOM)
	AddHeaderOption("Morrowind character sheet")
	AddSetting(0)
	AddSetting(1)
	AddSetting(2)
	AddHeaderOption("Fallout guns")
	AddSetting(3)
	AddSetting(4)
	AddHeaderOption("Fallout dismemberment")
	AddSetting(5)
	AddHeaderOption("Stability")
	AddSetting(6)
EndEvent

Event OnOptionSelect(int a_option)
	int i = optionIds.Find(a_option)
	if i >= 0 && !IsKey(i)
		SetToggleOptionValue(a_option, WriteSetting(i, 1 - ReadSetting(i)) != 0)
	endif
EndEvent

Event OnOptionKeyMapChange(int a_option, int a_keyCode, string a_conflictControl, string a_conflictName)
	int i = optionIds.Find(a_option)
	if i >= 0
		SetKeyMapOptionValue(a_option, WriteSetting(i, a_keyCode))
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
	return i >= 2 && i <= 4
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
	endif
	return "Prevents a freeze: when more far-away NPCs move at once than Skyrim's 1024 slots hold, the extra ones move a moment later instead of inside an engine lock that one walking near the player can hang on. Off: the engine's own behavior."
EndFunction
