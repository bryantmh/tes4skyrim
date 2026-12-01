"""FO3/FNV sounds the engine plays itself, from its menus, with no record naming them.

See: docs/commentary/tes_runtime_terminals.md#sounds
"""

#: The SOUN each terminal and hacking sound plays, by role (FalloutNV.exe ComputersMenu, HackingMenu).
TERMINAL_SOUNDS = {
    'hum': 'UIHackingFanHumLP', 'scroll': 'UIHackingCharScroll', 'enter': 'UIHackingCharEnter',
    'single': 'UIHackingCharSingle', 'good': 'UIHackingPassGood', 'bad': 'UIHackingPassBad',
    'off': 'OBJComputerTerminalPowerDown',
}

#: EditorIDs of SOUNs only a menu plays: their SNDR is a flat (2D) UI sound.
MENU_SOUNDS = frozenset(TERMINAL_SOUNDS.values())
