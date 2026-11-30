@echo off
rem Builds Streaminc-<version>.msi (Java included) on a Windows PC with a Java 17+ JDK installed.
cd /d "%~dp0\.."
call gradlew.bat :desktop:packageMsi
if errorlevel 1 (
  echo.
  echo Build failed. You need a Java 17+ JDK ^(e.g. Temurin 21 JDK from https://adoptium.net^).
  pause
  exit /b 1
)
echo.
echo Done: the installer is in desktop\build\compose\binaries\main\msi
explorer "%~dp0build\compose\binaries\main\msi"
pause
