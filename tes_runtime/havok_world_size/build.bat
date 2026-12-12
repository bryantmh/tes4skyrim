@echo off
REM Build HavokWorldSize.dll into ..\dist.
REM
REM It needs neither the Address Library nor any engine contract; it shares
REM only the common log (log.cpp, and paths.cpp for the SKSE log folder).

setlocal
call "%~dp0..\common\msvc.bat"
if errorlevel 1 exit /b 1

cd /d "%~dp0"
if not exist obj mkdir obj

echo [build] compiling HavokWorldSize...
cl /nologo /LD /EHsc /std:c++17 /O2 /MD /W3 /DNDEBUG /I"%~dp0..\common" ^
   havok_world_size.cpp "%~dp0..\common\log.cpp" "%~dp0..\common\paths.cpp" ^
   /Fo:obj\ /Fe:..\dist\HavokWorldSize.dll ^
   /link /IMPLIB:obj\HavokWorldSize.lib /OPT:REF /OPT:ICF shell32.lib ole32.lib
if errorlevel 1 (
    echo [build] ERROR: HavokWorldSize failed
    exit /b 1
)
echo [build] OK -^> %~dp0..\dist\HavokWorldSize.dll

endlocal
