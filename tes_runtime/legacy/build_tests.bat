@echo off
REM The headless gates for LegacyRuntime, called by `build.bat test` once the
REM vendored OpenMW has compiled into obj\mw. Each part's test exes land in
REM its own folder, where they read their testdata:
REM   ..\tes\        journal_log_test (the journal record store), alchemy_test
REM                  (the apparatus ratio and its sidecar reader),
REM                  test_runner_test (the quest-case grammar and handshake)
REM   ..\morrowind\  store_test, filter_test, session_test, script_test,
REM                  leveling_test (the Morrowind part)
REM   .\             old_cosave_test (reading an old runtime's co-save records)
REM Expects MWFLAGS, MWINCLUDES, FLAGS, RT, COMMON and MWP from build.bat.

set LEGACY=%~dp0
set MWOBJ=%LEGACY%obj\mw\*.obj

pushd "%RT%\tes"
if not exist objt mkdir objt
echo [build] compiling the shared part's tests...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG ^
   journal_log.cpp journal_log_test.cpp /Fo:objt\ /Fe:journal_log_test.exe
if errorlevel 1 goto tesfail
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I"%COMMON%" ^
   alchemy.cpp alchemy_test.cpp "%COMMON%\json.cpp" /Fo:objt\ /Fe:alchemy_test.exe
if errorlevel 1 goto tesfail
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I"%COMMON%" ^
   test_runner_test.cpp "%COMMON%\test_runner.cpp" "%COMMON%\log.cpp" "%COMMON%\paths.cpp" ^
   /Fo:objt\ /Fe:test_runner_test.exe shell32.lib ole32.lib
if errorlevel 1 goto tesfail
popd
echo [build] OK -^> journal_log_test.exe, alchemy_test.exe, test_runner_test.exe in %RT%\tes

pushd "%RT%\morrowind"
if not exist objt mkdir objt
echo [build] compiling the Morrowind part's tests...
cl %MWFLAGS% %MWINCLUDES% /I"%MWP%" /I"%RT%\legacy" plugin\store.cpp plugin\scope.cpp plugin\filter.cpp ^
   "%RT%\legacy\chargen_tables.cpp" ^
   "%COMMON%\log.cpp" "%COMMON%\paths.cpp" ^
   plugin\session.cpp plugin\store_test.cpp plugin\filter_test.cpp ^
   plugin\session_test.cpp plugin\game_actor.cpp ^
   plugin\dialogue_state.cpp plugin\script_context.cpp ^
   plugin\script_runner.cpp plugin\script_ops_world.cpp ^
   plugin\script_ops_events.cpp plugin\script_ops_sound.cpp ^
   plugin\script_ops_move.cpp plugin\script_ops_ai.cpp ^
   plugin\script_ops_query.cpp plugin\script_ops_stats.cpp ^
   plugin\script_ops_spell.cpp plugin\script_ops_control.cpp plugin\script_ops_anim.cpp ^
   plugin\object_script.cpp plugin\npc_anim.cpp ^
   plugin\object_tick.cpp "%RT%\legacy\test_backend.cpp" "%RT%\legacy\test_engine_stub.cpp" "%COMMON%\test_runner.cpp" plugin\main_thread.cpp "%COMMON%\main_tick.cpp" ^
   "%RT%\legacy\script_tables.cpp" plugin\persuasion.cpp ^
   plugin\travel.cpp plugin\script_test.cpp ^
   "%RT%\legacy\leveling.cpp" plugin\attribute_buffs.cpp "%RT%\legacy\leveling_test.cpp" ^
   "%RT%\legacy\custom_skills.cpp" "%RT%\legacy\perk_trees.cpp" plugin\custom_skills_test.cpp "%RT%\legacy\karma.cpp" "%RT%\legacy\karma_test.cpp" "%COMMON%\peers.cpp" /Fo:objt\
if errorlevel 1 goto mwfail
set BASE=objt\store.obj objt\chargen_tables.obj objt\scope.obj objt\log.obj objt\paths.obj
set SCRIPTS=objt\game_actor.obj objt\dialogue_state.obj objt\script_context.obj ^
     objt\script_runner.obj objt\script_ops_world.obj objt\script_ops_events.obj objt\script_ops_sound.obj ^
     objt\script_ops_move.obj objt\script_ops_ai.obj objt\script_ops_query.obj objt\script_ops_stats.obj ^
     objt\script_ops_spell.obj objt\script_ops_control.obj objt\script_ops_anim.obj ^
     objt\object_script.obj objt\npc_anim.obj objt\object_tick.obj objt\test_runner.obj objt\test_backend.obj ^
     objt\main_thread.obj objt\main_tick.obj objt\persuasion.obj objt\test_engine_stub.obj objt\peers.obj
set LIBS=kernel32.lib user32.lib shell32.lib ole32.lib
link /nologo /OUT:store_test.exe %BASE% objt\script_tables.obj objt\perk_trees.obj objt\store_test.obj %MWOBJ% %LIBS%
if errorlevel 1 goto mwfail
link /nologo /OUT:filter_test.exe %BASE% objt\script_tables.obj objt\perk_trees.obj objt\filter.obj objt\filter_test.obj %MWOBJ% %LIBS%
if errorlevel 1 goto mwfail
link /nologo /OUT:session_test.exe %BASE% objt\script_tables.obj objt\perk_trees.obj objt\filter.obj objt\session.obj ^
     objt\session_test.obj %SCRIPTS% %MWOBJ% %LIBS%
if errorlevel 1 goto mwfail
link /nologo /OUT:script_test.exe %BASE% %SCRIPTS% objt\script_tables.obj objt\perk_trees.obj objt\travel.obj objt\script_test.obj ^
     objt\filter.obj %MWOBJ% %LIBS%
if errorlevel 1 goto mwfail
link /nologo /OUT:leveling_test.exe %BASE% %SCRIPTS% objt\script_tables.obj objt\perk_trees.obj objt\travel.obj ^
     objt\leveling.obj objt\attribute_buffs.obj objt\leveling_test.obj ^
     objt\custom_skills.obj objt\custom_skills_test.obj objt\karma.obj objt\karma_test.obj ^
     objt\filter.obj %MWOBJ% %LIBS%
if errorlevel 1 goto mwfail
popd
echo [build] OK -^> store_test, filter_test, session_test, script_test, leveling_test in %RT%\morrowind

pushd "%LEGACY%"
echo [build] compiling the old co-save reader's test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I"%COMMON%" ^
   old_cosave.cpp old_cosave_test.cpp "%COMMON%\log.cpp" "%COMMON%\paths.cpp" ^
   /Fo:objt\ /Fe:old_cosave_test.exe shell32.lib ole32.lib
if errorlevel 1 (
    popd
    echo [build] ERROR: old_cosave_test failed
    exit /b 1
)
echo [build] compiling the radiation math's test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG radiation_math.cpp radiation_test.cpp /Fo:objt\ /Fe:radiation_test.exe
if errorlevel 1 (
    popd
    echo [build] ERROR: radiation_test failed
    exit /b 1
)
echo [build] compiling Redguard's moves and turns' test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG redguard_motion_math.cpp redguard_motion_test.cpp ^
   /Fo:objt\ /Fe:redguard_motion_test.exe
if errorlevel 1 (
    popd
    echo [build] ERROR: redguard_motion_test failed
    exit /b 1
)
echo [build] compiling weapon condition's test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG condition_math.cpp condition_test.cpp ^
   /Fo:objt\ /Fe:condition_test.exe
if errorlevel 1 (
    popd
    echo [build] ERROR: condition_test failed
    exit /b 1
)
echo [build] compiling spellmaking's test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG spellmaking_math.cpp spellmaking_test.cpp ^
   /Fo:objt\ /Fe:spellmaking_test.exe
if errorlevel 1 (
    popd
    echo [build] ERROR: spellmaking_test failed
    exit /b 1
)
popd
echo [build] OK -^> old_cosave_test.exe, radiation_test.exe, redguard_motion_test.exe, condition_test.exe, spellmaking_test.exe
exit /b 0

:tesfail
popd
echo [build] ERROR: the shared part's tests failed to build
exit /b 1

:mwfail
popd
echo [build] ERROR: the Morrowind part's tests failed to build
exit /b 1
