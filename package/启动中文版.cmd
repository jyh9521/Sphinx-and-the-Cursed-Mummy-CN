@echo off
rem Keep this file ASCII only: cmd misparses UTF-8 on some system code pages.
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
set "SYS=%SystemRoot%\System32"
set "MOD=%~dp0Sphinx/Binary/_bin_PC/"
set "MOD=%MOD:\=/%"
set "GAME="
if not exist "%~dp0Sphinx\Binary\_bin_PC\BuildData\Filelist.bin" goto missing

rem Drag SphinxD_GL.exe onto this file to choose the game manually.
if /i "%~nx1"=="SphinxD_GL.exe" (
  set "GAME=%~1"
  goto run
)

for /f "tokens=2*" %%a in ('%SYS%\reg.exe query "HKLM\SOFTWARE\GOG.com\Games\1118073204" /v exe /reg:32 2^>nul') do if exist "%%b" set "GAME=%%b"
if defined GAME goto run

set "STEAM="
for /f "tokens=2*" %%a in ('%SYS%\reg.exe query "HKLM\SOFTWARE\Valve\Steam" /v InstallPath /reg:32 2^>nul') do if exist "%%b" set "STEAM=%%b"
if not defined STEAM goto missing
if not exist "%STEAM%\steamapps\libraryfolders.vdf" goto missing
for /f "usebackq tokens=1,2*" %%a in ("%STEAM%\steamapps\libraryfolders.vdf") do if "%%~a"=="path" (
  set "LIB=%%~b"
  if not "%%c"=="" set "LIB=%%~b %%c"
  set "LIB=!LIB:"=!"
  set "LIB=!LIB:\\=\!"
  if exist "!LIB!\steamapps\common\Sphinx and the Cursed Mummy\SphinxD_GL.exe" set "GAME=!LIB!\steamapps\common\Sphinx and the Cursed Mummy\SphinxD_GL.exe"
)
if defined GAME goto run

:missing
type "%~dp0Sphinx\launch-help.txt"
pause
exit /b 1

:run
if defined SPHINX_CN_DRYRUN (
  echo "%GAME%" -dev -lang zh-Hans -mod "%MOD%"
  exit /b 0
)
for %%g in ("%GAME%") do start "" /d "%%~dpg" "%GAME%" -dev -lang zh-Hans -mod "%MOD%"
