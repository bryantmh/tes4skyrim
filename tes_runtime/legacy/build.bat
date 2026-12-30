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
   tes_part.cpp crime.cpp ..\legacy\journal_objectives.cpp journal_log.cpp ^
   ..\legacy\crafting.cpp alchemy.cpp ..\legacy\alchemy_hooks.cpp ..\legacy\inventory_use.cpp ..\legacy\condition_ui.cpp ..\legacy\spin.cpp ..\legacy\test_camera.cpp ..\legacy\test_game.cpp ..\legacy\player_voice.cpp ..\legacy\player_sound.cpp ..\legacy\player_remarks.cpp ..\legacy\test_list_locks.cpp ..\legacy\test_menu_clock.cpp ..\legacy\test_path_queue.cpp ..\legacy\test_voices.cpp ..\legacy\anim_playing.cpp exit_hold.cpp ..\legacy\movie.cpp ^
   no_rumors.cpp ..\legacy\item_icons.cpp ..\legacy\movement_queue.cpp ..\legacy\lock_spells.cpp /Fo:"%~dp0obj\tes\\"
set ERR=%errorlevel%
popd
if not "%ERR%"=="0" (
    echo [build] ERROR: the shared part failed to compile
    exit /b 1
)

echo [build] compiling the Fallout part...
pushd "%RT%\fallout"
cl %FLAGS% /I"%RT%\fallout" /I"%RT%\legacy" ^
   ..\legacy\fallout_part.cpp ..\legacy\guns.cpp ..\legacy\fire.cpp ..\legacy\hud.cpp ..\legacy\parts.cpp ..\legacy\zoom.cpp ..\legacy\camera_frame.cpp ..\legacy\gun_scope.cpp ..\legacy\gun_spread.cpp ..\legacy\gun_jam.cpp ..\legacy\gun_npc_aim.cpp ..\legacy\gun_npc_fire.cpp ..\legacy\gun_bash.cpp ..\legacy\gun_casing.cpp ..\legacy\gun_script.cpp ..\legacy\shot_ray.cpp ..\legacy\sleeping_items.cpp ..\legacy\gun_pair.cpp ..\legacy\gun_pair_ammo.cpp ..\legacy\gun_holster.cpp ..\legacy\gun_pitch.cpp ..\legacy\held_collision.cpp ..\legacy\attack_loop.cpp ..\legacy\sever.cpp ..\legacy\sever_effects.cpp ..\legacy\sever_limb.cpp ..\legacy\sever_mesh.cpp ..\legacy\hit_hook.cpp ^
   ..\legacy\terminal.cpp ..\legacy\terminal_hack.cpp ..\legacy\terminal_lock.cpp terminal_sound.cpp ..\legacy\mines.cpp ..\legacy\thrown.cpp ..\legacy\beam.cpp ..\legacy\pipboy.cpp ^
   /Fo:"%~dp0obj\fallout\\"
set ERR=%errorlevel%
popd
if not "%ERR%"=="0" (
    echo [build] ERROR: the Fallout part failed to compile
    exit /b 1
)

echo [build] compiling common...
cl %FLAGS% ^
   ..\common\addresses.cpp ..\common\version_db.cpp ..\common\custom_menu.cpp ..\common\engine.cpp ..\common\gamebryo_sequence.cpp ^
   ..\common\glide.cpp ..\common\hook.cpp ..\common\json.cpp ..\common\log.cpp ..\common\main_tick.cpp ^
   ..\common\mod_event.cpp ..\common\paths.cpp ..\common\peers.cpp ..\common\ref_handle.cpp ^
   ..\common\scaleform_log.cpp ..\common\test_runner.cpp ..\common\ui_message.cpp /Fo:obj\common\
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
   morrowind_part.cpp ..\morrowind\plugin\store.cpp ..\morrowind\plugin\scope.cpp ^
   ..\morrowind\plugin\menu.cpp menu_widgets.cpp ..\morrowind\plugin\attribute_buffs.cpp ^
   karma.cpp stat_tip.cpp stats_sheet.cpp ^
   stat_rows.cpp journal_stats.cpp perks_button.cpp hero_menu.cpp ..\morrowind\plugin\perks_skills.cpp levelup_menu.cpp ^
   chargen_tables.cpp ..\morrowind\plugin\topic_events.cpp ..\morrowind\plugin\skyrim_persuasion.cpp ^
   ..\morrowind\plugin\filter.cpp ..\morrowind\plugin\session.cpp activation.cpp ..\morrowind\plugin\game_actor.cpp ^
   conversation.cpp ..\morrowind\plugin\script_context.cpp ..\morrowind\plugin\dialogue_state.cpp ..\morrowind\plugin\script_runner.cpp ^
   ..\morrowind\plugin\script_ops_world.cpp ..\morrowind\plugin\script_ops_events.cpp ..\morrowind\plugin\script_ops_sound.cpp ^
   ..\morrowind\plugin\script_ops_move.cpp ..\morrowind\plugin\script_ops_ai.cpp ..\morrowind\plugin\script_ops_query.cpp ^
   ..\morrowind\plugin\script_ops_stats.cpp ..\morrowind\plugin\script_ops_spell.cpp ..\morrowind\plugin\script_ops_control.cpp ^
   ..\morrowind\plugin\script_ops_anim.cpp ..\morrowind\plugin\object_script.cpp ..\morrowind\plugin\npc_anim.cpp ..\morrowind\plugin\object_tick.cpp ^
   test_backend.cpp script_tables.cpp ..\morrowind\plugin\persuasion.cpp ^
   ..\morrowind\plugin\conversation_persuasion.cpp ..\morrowind\plugin\conversation_modal.cpp ..\morrowind\plugin\conversation_travel.cpp ^
   ..\morrowind\plugin\travel.cpp game_calls.cpp game_calls_move.cpp game_calls_ai.cpp ^
   game_calls_query.cpp game_calls_spell.cpp game_calls_message.cpp ^
   ..\morrowind\plugin\game_calls_control.cpp ..\morrowind\plugin\game_calls_state.cpp game_calls_crime.cpp ^
   ..\morrowind\plugin\game_calls_combat.cpp game_calls_teleport.cpp game_calls_flight.cpp ^
   game_calls_jump.cpp test_jump.cpp ..\morrowind\plugin\game_calls_still.cpp ^
   ..\morrowind\plugin\game_calls_preload.cpp ..\morrowind\plugin\game_calls_sanctuary.cpp ..\morrowind\plugin\game_calls_anim.cpp ^
   ..\morrowind\plugin\game_calls_owner.cpp game_calls_skills.cpp ^
   ..\morrowind\plugin\game_calls_werewolf.cpp game_calls_brawl.cpp ..\morrowind\plugin\game_calls_weather.cpp ^
   ..\morrowind\plugin\cosave.cpp ..\morrowind\plugin\main_thread.cpp /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: the Morrowind part failed to compile
    exit /b 1
)

REM Sources are named relative to the step's folder: cmd cuts a command at 8191 characters, and an absolute
REM path in each name made the length depend on where the project lies (tests/test_runtime_build.py).
echo [build] compiling radiation and the character sheet's legacy files...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   radiation.cpp radiation_math.cpp radiation_meter.cpp ^
   radiation_water.cpp radiation_burst.cpp ^
   leveling.cpp custom_skills.cpp chargen_menu.cpp ^
   game_calls_attributes.cpp attribute_screen.cpp settings.cpp menu_style.cpp redguard_rope.cpp redguard_bounce.cpp redguard_rope_anim.cpp redguard_rope_prompt.cpp ^
   redguard_motion.cpp redguard_motion_math.cpp redguard_look.cpp traps.cpp ^
   cell_refs.cpp game_calls_detect.cpp game_calls_wear.cpp used_items.cpp ^
   /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: radiation or the character sheet's legacy files failed to compile
    exit /b 1
)

echo [build] compiling weapon condition, quest markers and limbs...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   condition.cpp condition_rules.cpp condition_math.cpp ^
   gun_mods.cpp repair.cpp repair_menu.cpp quest_markers.cpp battle_music.cpp world_map.cpp limbs.cpp test_sunk.cpp limb_page.cpp factions_page.cpp sheet_page.cpp sheet_view.cpp radio.cpp radio_talk.cpp radio_wave.cpp ^
   /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: weapon condition, quest markers or limbs failed to compile
    exit /b 1
)

echo [build] compiling More Perks and the movies' skip prompt...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   more_perks.cpp perk_tiles.cpp perk_trees.cpp perk_powers.cpp living_anatomy.cpp game_calls_perks.cpp perk_menu.cpp perk_ring.cpp vr_perk_hints.cpp held_screen.cpp own_level_tree.cpp ^
   key_names.cpp movie_skip.cpp skip_prompt.cpp player_openers.cpp /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: More Perks failed to compile
    exit /b 1
)

echo [build] compiling spellmaking...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" ^
   spellmaking.cpp spellmaking_forms.cpp spellmaking_math.cpp ^
   spellmaking_menu.cpp enchanting.cpp /Fo:obj\morrowind\
if errorlevel 1 (
    echo [build] ERROR: spellmaking failed to compile
    exit /b 1
)

echo [build] linking...
REM The map (obj\LegacyRuntime.map) names every symbol's address, for a debugger or a test probe.
link /nologo /DLL /OUT:"%RT%\dist\LegacyRuntime.dll" /IMPLIB:obj\LegacyRuntime.lib /MAP:obj\LegacyRuntime.map ^
     obj\legacy\*.obj obj\common\*.obj obj\tes\*.obj obj\fallout\*.obj obj\morrowind\*.obj obj\mw\*.obj ^
     kernel32.lib user32.lib shell32.lib ole32.lib advapi32.lib gdi32.lib gdiplus.lib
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
