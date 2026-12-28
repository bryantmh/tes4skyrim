Scriptname SKI_ConfigBase extends Quest Hidden
{Compile-only interface: the part of SkyUI's MCM API (API version 3) LegacyRuntimeMCM calls,
declared with SkyUI's own signatures. Never compiled or shipped; SkyUI's own script runs in game.}

int Property TOP_TO_BOTTOM = 2 AutoReadOnly
int Property OPTION_FLAG_NONE = 0 AutoReadOnly
int Property OPTION_FLAG_DISABLED = 1 AutoReadOnly

string Property ModName Auto

Event OnConfigInit()
EndEvent

Event OnPageReset(string a_page)
EndEvent

Event OnOptionHighlight(int a_option)
EndEvent

Event OnOptionSelect(int a_option)
EndEvent

Event OnOptionKeyMapChange(int a_option, int a_keyCode, string a_conflictControl, string a_conflictName)
EndEvent

Event OnOptionMenuOpen(int a_option)
EndEvent

Event OnOptionMenuAccept(int a_option, int a_index)
EndEvent

Function SetInfoText(string a_text)
EndFunction

Function SetCursorFillMode(int a_fillMode)
EndFunction

Function SetCursorPosition(int a_position)
EndFunction

int Function AddHeaderOption(string a_text, int a_flags = 0)
	return 0
EndFunction

int Function AddToggleOption(string a_text, bool a_checked, int a_flags = 0)
	return 0
EndFunction

int Function AddKeyMapOption(string a_text, int a_keyCode, int a_flags = 0)
	return 0
EndFunction

Function SetToggleOptionValue(int a_option, bool a_checked, bool a_noUpdate = false)
EndFunction

Function SetKeyMapOptionValue(int a_option, int a_keyCode, bool a_noUpdate = false)
EndFunction

int Function AddMenuOption(string a_text, string a_value, int a_flags = 0)
	return 0
EndFunction

Function SetMenuOptionValue(int a_option, string a_value, bool a_noUpdate = false)
EndFunction

Function SetMenuDialogOptions(string[] a_options)
EndFunction

Function SetMenuDialogStartIndex(int a_value)
EndFunction

Function SetMenuDialogDefaultIndex(int a_value)
EndFunction
