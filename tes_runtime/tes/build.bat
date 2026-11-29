@echo off
REM Build TESRuntime.dll into ..\dist, and the headless gates:
REM journal_log_test.exe (the journal record store), alchemy_test.exe (the
REM apparatus ratio and its sidecar reader) and test_runner_test.exe (the
REM quest-case grammar and harness handshake).
REM
REM Standalone: no SKSE source tree, no CMake. Everything the plugin needs from
REM the game resolves at runtime through the Address Library, so the only
REM inputs are MSVC and the Windows SDK.

setlocal
call "%~dp0..\common\msvc.bat"
if errorlevel 1 exit /b 1

cd /d "%~dp0"
if not exist obj mkdir obj
if not exist objt mkdir objt
del /q obj\*.obj 2>nul

echo [build] compiling TESRuntime...
cl /nologo /c /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I..\common ^
   plugin.cpp crime.cpp journal_objectives.cpp journal_log.cpp ^
   crafting.cpp alchemy.cpp alchemy_hooks.cpp spin.cpp test_game.cpp anim_playing.cpp exit_hold.cpp movie.cpp no_rumors.cpp item_icons.cpp ^
   ..\common\addresses.cpp ..\common\engine.cpp ..\common\glide.cpp ..\common\gamebryo_sequence.cpp ^
   ..\common\test_runner.cpp ^
   ..\common\hook.cpp ..\common\main_tick.cpp ^
   ..\common\json.cpp ..\common\log.cpp ..\common\paths.cpp ^
   ..\common\mod_event.cpp ..\common\ui_message.cpp ..\common\ref_handle.cpp /Fo:obj\
if errorlevel 1 (
    echo [build] ERROR: TESRuntime compilation failed
    exit /b 1
)
link /nologo /DLL /OUT:..\dist\TESRuntime.dll /IMPLIB:obj\TESRuntime.lib obj\*.obj ^
     kernel32.lib user32.lib shell32.lib ole32.lib
if errorlevel 1 (
    echo [build] ERROR: TESRuntime link failed
    exit /b 1
)
echo [build] OK -^> %~dp0..\dist\TESRuntime.dll

echo [build] compiling journal_log_test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG ^
   journal_log.cpp journal_log_test.cpp /Fo:objt\ /Fe:journal_log_test.exe
if errorlevel 1 (
    echo [build] ERROR: journal_log_test failed
    exit /b 1
)
echo [build] OK -^> %~dp0journal_log_test.exe

echo [build] compiling alchemy_test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I..\common ^
   alchemy.cpp alchemy_test.cpp ..\common\json.cpp /Fo:objt\ /Fe:alchemy_test.exe
if errorlevel 1 (
    echo [build] ERROR: alchemy_test failed
    exit /b 1
)
echo [build] OK -^> %~dp0alchemy_test.exe

echo [build] compiling test_runner_test...
cl /nologo /EHa /std:c++17 /O2 /MD /W3 /DNDEBUG /I..\common ^
   test_runner_test.cpp ..\common\test_runner.cpp ..\common\log.cpp ..\common\paths.cpp ^
   /Fo:objt\ /Fe:test_runner_test.exe shell32.lib ole32.lib
if errorlevel 1 (
    echo [build] ERROR: test_runner_test failed
    exit /b 1
)
echo [build] OK -^> %~dp0test_runner_test.exe

endlocal
