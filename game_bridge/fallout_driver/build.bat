@echo off
REM Build the 32-bit dinput8.dll a headless Fallout 3 / New Vegas instance loads.
REM Never shipped. See docs/commentary/headless_fallout.md#driver

setlocal
set VS=C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars32.bat" >nul 2>&1
if errorlevel 1 (
    echo [build] ERROR: could not initialise MSVC x86 environment
    exit /b 1
)

cd /d "%~dp0"
if not exist obj mkdir obj
cl /nologo /c /EHsc /std:c++17 /O2 /MT /W3 /DNDEBUG driver.cpp engine.cpp input.cpp session.cpp video.cpp /Fo:obj\
if errorlevel 1 (
    echo [build] ERROR: compilation failed
    exit /b 1
)
link /nologo /DLL /OUT:dinput8.dll /IMPLIB:obj\dinput8.lib /DEF:dinput8.def obj\driver.obj obj\engine.obj obj\input.obj ^
     obj\session.obj obj\video.obj kernel32.lib user32.lib shell32.lib ole32.lib uuid.lib dxguid.lib
if errorlevel 1 (
    echo [build] ERROR: link failed
    exit /b 1
)
echo [build] OK -^> %~dp0dinput8.dll

endlocal
