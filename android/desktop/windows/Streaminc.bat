@echo off
rem Streaminc for Windows: needs Java 17+ and VLC media player (64-bit).
cd /d "%~dp0"
where javaw >nul 2>nul
if errorlevel 1 (
  echo Streaminc needs Java 17 or newer.
  echo Install "Temurin 21 JRE" for Windows x64 ^(MSI^) from https://adoptium.net, then run this again.
  pause
  exit /b 1
)
start "" javaw -Xmx1g -jar "%~dp0Streaminc.jar"
