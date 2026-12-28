@echo off
REM Build LegacyRuntime.dll into ..\dist: the shared part (..\tes), the Fallout
REM part (..\fallout), the Morrowind part (..\morrowind\plugin) with the
REM vendored OpenMW it runs scripts on, and ..\common, linked into one DLL.
REM Each part compiles with the flags it was written for: OpenMW and the
REM Morrowind part are C++20, the rest C++17 with /EHa. Objects go to one
REM folder per part, since every part has a file of the same name.
REM
REM Standalone: no SKSE source tree, no CMake, no vcpkg. Everything from the
REM game resolves at runtime through the Address Library, so the only inputs
REM are MSVC and the Windows SDK.
REM
REM Usage:  build.bat          the DLL -> ..\dist\LegacyRuntime.dll
REM         build.bat test     the headless gates: the shared part's
REM                            (..\tes\*_test.exe), the Morrowind part's
REM                            (..\morrowind\*_test.exe) and the old co-save
REM                            reader's (old_cosave_test.exe)

setlocal
call "%~dp0..\common\msvc.bat"
if errorlevel 1 exit /b 1

set RT=%~dp0..
set MW=%RT%\..\external\openmw
set COMMON=%RT%\common
set MWP=%RT%\morrowind\plugin

REM OpenMW is C++20 upstream. /permissive- and /Zc:__cplusplus are required for
REM the standard-conformance the sources assume; /EHsc because the interpreter
REM uses exceptions for script errors. /DNOMINMAX: windows.h defines min/max as
REM MACROS, which breaks every std::min / std::max the vendored OpenMW headers
REM use the moment a translation unit includes both. See esm/esmcommon.hpp:52.
set MWFLAGS=/nologo /c /EHsc /std:c++20 /permissive- /Zc:__cplusplus /O2 /MD /W3 /DNDEBUG /DNOMINMAX
set MWINCLUDES=/I"%MW%" /I"%MW%\apps" /I"%COMMON%"
set FLAGS=/nologo /c /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I"%COMMON%"

cd /d "%~dp0"
for %%D in (obj obj\mw obj\morrowind obj\tes obj\fallout obj\common obj\legacy objt) do (
    if not exist %%D mkdir %%D
)

REM misc/strings and esm4 are header-only in this closure; esm/ contributes the
REM RefId translation units refid.hpp pulls in.
echo [build] compiling vendored OpenMW (interpreter + compiler + keyword search)...
cl %MWFLAGS% %MWINCLUDES% ^
   "%MW%\components\interpreter\*.cpp" ^
   "%MW%\components\compiler\*.cpp" ^
   "%MW%\components\esm\*.cpp" ^
   "%MW%\components\debug\debuglog.cpp" ^
   "%MW%\components\files\conversion.cpp" ^
   "%MW%\components\files\collections.cpp" ^
   "%MW%\components\files\multidircollection.cpp" ^
   "%MW%\components\misc\*.cpp" ^
   "%MW%\components\toutf8\toutf8.cpp" ^
   "%MW%\components\translation\translation.cpp" ^
   "%MW%\apps\openmw\mwdialogue\keywordsearch.cpp" ^
   /Fo:obj\mw\
if errorlevel 1 (
    echo [build] ERROR: vendored OpenMW failed to compile
    exit /b 1
)

if /i "%~1"=="test" goto tests

for %%D in (morrowind tes fallout common legacy) do del /q obj\%%D\*.obj 2>nul

echo [build] compiling the shared part...
pushd "%RT%\tes"
cl %FLAGS% /I"%RT%\tes" /I"%RT%\legacy" ^
   tes_part.cpp crime.cpp "%RT%\legacy\journal_objectives.cpp" journal_log.cpp ^
   "%RT%\legacy\crafting.cpp" alchemy.cpp "%RT%\legacy\alchemy_hooks.cpp" "%RT%\legacy\inventory_use.cpp" "%RT%\legacy\condition_ui.cpp" "%RT%\legacy\spin.cpp" "%RT%\legacy\test_camera.cpp" "%RT%\legacy\test_game.cpp" "%RT%\legacy\player_voice.cpp" "%RT%\legacy\player_sound.cpp" "%RT%\legacy\player_remarks.cpp" "%RT%\legacy\test_list_locks.cpp" "%RT%\legacy\test_menu_clock.cpp" "%RT%\legacy\test_path_queue.cpp" "%RT%\legacy\test_voices.cpp" "%RT%\legacy\anim_playing.cpp" exit_hold.cpp "%RT%\legacy\movie.cpp" ^
   no_rumors.cpp "%RT%\legacy\item_icons.cpp" "%RT%\legacy\movement_queue.cpp" "%RT%\legacy\lock_spells.cpp" /Fo:"%~dp0obj\tes\\"
set ERR=%errorlevel%
popd
if not "%ERR%"=="0" (
    echo [build] ERROR: the shared part failed to compile
    exit /b 1
)

echo [build] compiling the Fallout part...
pushd "%RT%\fallout"
cl %FLAGS% /I"%RT%\fallout" /I"%RT%\legacy" ^
   "%RT%\legacy\fallout_part.cpp" "%RT%\legacy\guns.cpp" "%RT%\legacy\fire.cpp" "%RT%\legacy\hud.cpp" "%RT%\legacy\parts.cpp" "%RT%\legacy\zoom.cpp" "%RT%\legacy\camera_frame.cpp" "%RT%\legacy\gun_scope.cpp" "%RT%\legacy\gun_spread.cpp" "%RT%\legacy\gun_jam.cpp" "%RT%\legacy\gun_npc_aim.cpp" "%RT%\legacy\gun_npc_fire.cpp" "%RT%\legacy\gun_bash.cpp" "%RT%\legacy\gun_casing.cpp" "%RT%\legacy\gun_script.cpp" "%RT%\legacy\shot_ray.cpp" "%RT%\legacy\sleeping_items.cpp" "%RT%\legacy\gun_pair.cpp" "%RT%\legacy\gun_pair_ammo.cpp" "%RT%\legacy\gun_holster.cpp" "%RT%\legacy\gun_pitch.cpp" "%RT%\legacy\held_collision.cpp" "%RT%\legacy\attack_loop.cpp" "%RT%\legacy\sever.cpp" "%RT%\legacy\sever_effects.cpp" "%RT%\legacy\sever_limb.cpp" "%RT%\legacy\sever_mesh.cpp" "%RT%\legacy\hit_hook.cpp" ^
   "%RT%\legacy\terminal.cpp" "%RT%\legacy\terminal_hack.cpp" "%RT%\legacy\terminal_lock.cpp" terminal_sound.cpp "%RT%\legacy\mines.cpp" "%RT%\legacy\thrown.cpp" "%RT%\legacy\beam.cpp" "%RT%\legacy\pipboy.cpp" ^
   /Fo:"%~dp0obj\fallout\\"
set ERR=%errorlevel%
popd
if not "%ERR%"=="0" (
    echo [build] ERROR: the Fallout part failed to compile
    exit /b 1
)

echo [build] compiling common...
cl %FLAGS% ^
   "%COMMON%\addresses.cpp" "%COMMON%\version_db.cpp" "%COMMON%\custom_menu.cpp" "%COMMON%\engine.cpp" "%COMMON%\gamebryo_sequence.cpp" ^
   "%COMMON%\glide.cpp" "%COMMON%\hook.cpp" "%COMMON%\json.cpp" "%COMMON%\log.cpp" "%COMMON%\main_tick.cpp" ^
   "%COMMON%\mod_event.cpp" "%COMMON%\paths.cpp" "%COMMON%\peers.cpp" "%COMMON%\ref_handle.cpp" ^
   "%COMMON%\scaleform_log.cpp" "%COMMON%\test_runner.cpp" "%COMMON%\ui_message.cpp" /Fo:obj\common\
if errorlevel 1 (
    echo [build] ERROR: common failed to compile
    exit /b 1
)

echo [build] compiling the entry point...
cl %FLAGS% plugin.cpp old_cosave.cpp karma_notice.cpp /Fo:obj\legacy\
if errorlevel 1 (
    echo [build] ERROR: the entry point failed to compile
    exit /b 1
)

REM Named rather than *.cpp: the *_test.cpp files carry a main() and are built
REM only by `build.bat test`.
echo [build] compiling the Morrowind part...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   "%RT%\legacy\morrowind_part.cpp" "%MWP%\store.cpp" "%MWP%\scope.cpp" ^
   "%MWP%\menu.cpp" "%RT%\legacy\menu_widgets.cpp" "%MWP%\attribute_buffs.cpp" ^
   "%RT%\legacy\karma.cpp" "%RT%\legacy\stat_tip.cpp" "%RT%\legacy\stats_sheet.cpp" ^
   "%RT%\legacy\stat_rows.cpp" "%RT%\legacy\journal_stats.cpp" "%RT%\legacy\perks_button.cpp" "%RT%\legacy\hero_menu.cpp" "%MWP%\perks_skills.cpp" "%RT%\legacy\levelup_menu.cpp" ^
   "%MWP%\chargen_tables.cpp" "%MWP%\topic_events.cpp" "%MWP%\skyrim_persuasion.cpp" ^
   "%MWP%\filter.cpp" "%MWP%\session.cpp" "%RT%\legacy\activation.cpp" "%MWP%\game_actor.cpp" ^
   "%RT%\legacy\conversation.cpp" "%MWP%\script_context.cpp" "%MWP%\dialogue_state.cpp" "%MWP%\script_runner.cpp" ^
   "%MWP%\script_ops_world.cpp" "%MWP%\script_ops_events.cpp" "%MWP%\script_ops_sound.cpp" ^
   "%MWP%\script_ops_move.cpp" "%MWP%\script_ops_ai.cpp" "%MWP%\script_ops_query.cpp" ^
   "%MWP%\script_ops_stats.cpp" "%MWP%\script_ops_spell.cpp" "%MWP%\script_ops_control.cpp" ^
   "%MWP%\script_ops_anim.cpp" "%MWP%\object_script.cpp" "%MWP%\npc_anim.cpp" "%MWP%\object_tick.cpp" ^
   "%RT%\legacy\test_backend.cpp" "%RT%\legacy\script_tables.cpp" "%MWP%\persuasion.cpp" ^
   "%MWP%\conversation_persuasion.cpp" "%MWP%\conversation_modal.cpp" "%MWP%\conversation_travel.cpp" ^
   "%MWP%\travel.cpp" "%RT%\legacy\game_calls.cpp" "%RT%\legacy\game_calls_move.cpp" "%RT%\legacy\game_calls_ai.cpp" ^
   "%RT%\legacy\game_calls_query.cpp" "%RT%\legacy\game_calls_spell.cpp" "%RT%\legacy\game_calls_message.cpp" ^
   "%MWP%\game_calls_control.cpp" "%MWP%\game_calls_state.cpp" "%RT%\legacy\game_calls_crime.cpp" ^
   "%MWP%\game_calls_combat.cpp" "%RT%\legacy\game_calls_teleport.cpp" "%RT%\legacy\game_calls_flight.cpp" ^
   "%RT%\legacy\game_calls_jump.cpp" "%RT%\legacy\test_jump.cpp" "%MWP%\game_calls_still.cpp" ^
   "%MWP%\game_calls_preload.cpp" "%MWP%\game_calls_sanctuary.cpp" "%MWP%\game_calls_anim.cpp" ^
   "%MWP%\game_calls_owner.cpp" "%RT%\legacy\game_calls_skills.cpp" ^
   "%MWP%\game_calls_werewolf.cpp" "%RT%\legacy\game_calls_brawl.cpp" "%MWP%\game_calls_weather.cpp" ^
   "%MWP%\cosave.cpp" "%MWP%\main_thread.cpp" /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: the Morrowind part failed to compile
    exit /b 1
)

REM Its own step: one more file on the list above passes cmd's 8191-character line limit.
echo [build] compiling radiation and the character sheet's legacy files...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   "%RT%\legacy\radiation.cpp" "%RT%\legacy\radiation_math.cpp" "%RT%\legacy\radiation_meter.cpp" ^
   "%RT%\legacy\radiation_water.cpp" "%RT%\legacy\radiation_burst.cpp" ^
   "%RT%\legacy\leveling.cpp" "%RT%\legacy\custom_skills.cpp" "%RT%\legacy\chargen_menu.cpp" ^
   "%RT%\legacy\game_calls_attributes.cpp" "%RT%\legacy\attribute_screen.cpp" "%RT%\legacy\settings.cpp" "%RT%\legacy\menu_style.cpp" "%RT%\legacy\redguard_rope.cpp" "%RT%\legacy\redguard_bounce.cpp" "%RT%\legacy\redguard_rope_anim.cpp" "%RT%\legacy\redguard_rope_prompt.cpp" ^
   "%RT%\legacy\redguard_motion.cpp" "%RT%\legacy\redguard_motion_math.cpp" "%RT%\legacy\traps.cpp" ^
   "%RT%\legacy\cell_refs.cpp" "%RT%\legacy\game_calls_detect.cpp" "%RT%\legacy\game_calls_wear.cpp" "%RT%\legacy\used_items.cpp" ^
   /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: radiation or the character sheet's legacy files failed to compile
    exit /b 1
)

echo [build] compiling weapon condition, quest markers and limbs...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   "%RT%\legacy\condition.cpp" "%RT%\legacy\condition_rules.cpp" "%RT%\legacy\condition_math.cpp" ^
   "%RT%\legacy\gun_mods.cpp" "%RT%\legacy\repair.cpp" "%RT%\legacy\repair_menu.cpp" "%RT%\legacy\quest_markers.cpp" "%RT%\legacy\battle_music.cpp" "%RT%\legacy\limbs.cpp" "%RT%\legacy\limb_page.cpp" "%RT%\legacy\factions_page.cpp" "%RT%\legacy\sheet_page.cpp" "%RT%\legacy\sheet_view.cpp" "%RT%\legacy\radio.cpp" "%RT%\legacy\radio_talk.cpp" "%RT%\legacy\radio_wave.cpp" ^
   /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: weapon condition, quest markers or limbs failed to compile
    exit /b 1
)

echo [build] compiling More Perks...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   "%RT%\legacy\more_perks.cpp" "%RT%\legacy\perk_tiles.cpp" "%RT%\legacy\perk_trees.cpp" "%RT%\legacy\perk_powers.cpp" "%RT%\legacy\living_anatomy.cpp" "%RT%\legacy\game_calls_perks.cpp" "%RT%\legacy\perk_menu.cpp" "%RT%\legacy\perk_ring.cpp" "%RT%\legacy\vr_perk_hints.cpp" "%RT%\legacy\held_screen.cpp" "%RT%\legacy\own_level_tree.cpp" /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: More Perks failed to compile
    exit /b 1
)

echo [build] compiling spellmaking...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   "%RT%\legacy\spellmaking.cpp" "%RT%\legacy\spellmaking_forms.cpp" "%RT%\legacy\spellmaking_math.cpp" ^
   "%RT%\legacy\spellmaking_menu.cpp" "%RT%\legacy\enchanting.cpp" /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: spellmaking failed to compile
    exit /b 1
)

echo [build] linking...
REM The map (obj\LegacyRuntime.map) names every symbol's address, for a debugger or a test probe.
link /nologo /DLL /OUT:"%RT%\dist\LegacyRuntime.dll" /IMPLIB:obj\LegacyRuntime.lib /MAP:obj\LegacyRuntime.map ^
     obj\legacy\*.obj obj\common\*.obj obj\tes\*.obj obj\fallout\*.obj obj\morrowind\*.obj obj\mw\*.obj ^
     kernel32.lib user32.lib shell32.lib ole32.lib advapi32.lib
if errorlevel 1 (
    echo [build] ERROR: link failed
    exit /b 1
)
echo [build] OK -^> %RT%\dist\LegacyRuntime.dll
goto done

:tests
call "%~dp0build_tests.bat"
if errorlevel 1 exit /b 1

:done
endlocal
