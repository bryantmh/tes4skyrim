@echo off
REM Build every runtime DLL into dist\: LegacyRuntime, ArchiveLoader,
REM CreatureRuntime and HavokWorldSize. Each project also builds alone with its
REM own build.bat.
REM
REM A failed project does not stop the others; the exit code is 1 when any
REM failed, and the failures are listed at the end.

setlocal EnableDelayedExpansion
call "%~dp0common\msvc.bat"
if errorlevel 1 exit /b 1
if not exist "%~dp0dist" mkdir "%~dp0dist"

set FAILED=
for %%P in (legacy archive_loader creature havok_world_size) do (
    echo.
    echo [build] ==== %%P ====
    call "%~dp0%%P\build.bat"
    if errorlevel 1 set FAILED=!FAILED! %%P
)

echo.
if defined FAILED (
    echo [build] FAILED:!FAILED!
    exit /b 1
)
echo [build] all runtimes built -^> %~dp0dist
endlocal
