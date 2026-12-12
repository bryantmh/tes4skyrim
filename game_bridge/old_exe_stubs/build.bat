@echo off
REM Build the test instances' binkw64.dll and steam_api64.dll stubs (SE 1.5.97 / VR 1.4.15 import them).
REM See docs/commentary/headless_testing.md#pre-ae-exes

setlocal
set VS=C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
if errorlevel 1 (
    echo [build] ERROR: could not initialise MSVC x64 environment
    exit /b 1
)
cd /d "%~dp0"
if not exist obj mkdir obj
for %%S in (binkw64 steam_api64) do (
    cl /nologo /c /O2 /MD /W3 /DNDEBUG %%S.cpp /Fo:obj\
    if errorlevel 1 (
        echo [build] ERROR: compilation of %%S failed
        exit /b 1
    )
    link /nologo /DLL /OUT:%%S.dll /IMPLIB:obj\%%S.lib obj\%%S.obj
    if errorlevel 1 (
        echo [build] ERROR: link of %%S failed
        exit /b 1
    )
    echo [build] OK -^> %~dp0%%S.dll
)
endlocal
