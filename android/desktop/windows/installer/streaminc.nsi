; Streaminc for Windows: Streaminc-Setup.exe
; Installs for this Windows user only (no administrator needed) into %LOCALAPPDATA%\Programs\Streaminc:
;   Streaminc.exe (starts the app), app\Streaminc.jar, runtime\ (the Java it needs), streaminc.ico
; Start menu + desktop shortcuts, and an entry in Settings > Apps to uninstall it.
; Your settings and pairing (%APPDATA%\Streaminc) are never touched, not even by the uninstaller.
;
; Silent update (what the app does when the bridge has a newer version):  Streaminc-Setup.exe /S /UPDATE
;   waits until Streaminc has closed, installs over it and starts it again.
;
; Built by build-installer.sh:  makensis -DVERSION=x.y.z -DSRC=<folder with the files> -DOUT=<setup.exe> streaminc.nsi

Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user

!ifndef VERSION
  !define VERSION "0.0.0"
!endif

Name "streaminc"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Streaminc"
InstallDirRegKey HKCU "Software\Streaminc" "InstallDir"
BrandingText "streaminc ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Streaminc"
VIAddVersionKey "FileDescription" "Streaminc setup"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Streaminc"
VIAddVersionKey "LegalCopyright" "Streaminc"

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"

!define MUI_ICON "${SRC}\streaminc.ico"
!define MUI_UNICON "${SRC}\streaminc.ico"
!define MUI_WELCOMEPAGE_TITLE "streaminc ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Your movies, series, music and Live TV from your Streaminc bridge, on this PC.$\r$\n$\r$\nStreaminc plays video with VLC media player (64-bit). If it isn't on this PC yet, get it from videolan.org.$\r$\n$\r$\nClick Next to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Streaminc.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Start streaminc"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Streaminc"

Var Update

Function .onInit
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $Update "1"
  ${EndIf}
FunctionEnd

; Streaminc keeps app\Streaminc.jar open while it runs: wait until it has closed (an update closes it itself).
Function WaitForClose
  StrCpy $R0 0
  ${DoWhile} ${FileExists} "$INSTDIR\app\Streaminc.jar"
    ClearErrors
    Delete "$INSTDIR\app\Streaminc.jar"
    ${IfNot} ${Errors}
      ${Break}
    ${EndIf}
    IntOp $R0 $R0 + 1
    ${If} $R0 > 30
      ${If} ${Silent}
        Abort "Streaminc is still running."
      ${EndIf}
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Please close Streaminc, then click Retry." IDRETRY +2
      Abort "Streaminc is still running."
      StrCpy $R0 0
    ${EndIf}
    Sleep 1000
  ${Loop}
FunctionEnd

Section "Streaminc" Main
  SectionIn RO
  SetOutPath "$INSTDIR"
  Call WaitForClose
  ; A fresh copy of the program files (never your settings: those are in %APPDATA%\Streaminc).
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\app"
  File "${SRC}\Streaminc.exe"
  File "${SRC}\streaminc.ico"
  SetOutPath "$INSTDIR\app"
  File "${SRC}\app\Streaminc.jar"
  SetOutPath "$INSTDIR\runtime"
  File /r "${SRC}\runtime\*"
  SetOutPath "$INSTDIR"

  WriteUninstaller "$INSTDIR\Uninstall Streaminc.exe"
  CreateShortcut "$SMPROGRAMS\streaminc.lnk" "$INSTDIR\Streaminc.exe" "" "$INSTDIR\streaminc.ico"
  ${If} $Update != "1"
    CreateShortcut "$DESKTOP\streaminc.lnk" "$INSTDIR\Streaminc.exe" "" "$INSTDIR\streaminc.ico"
  ${EndIf}

  WriteRegStr HKCU "Software\Streaminc" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "streaminc"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "Streaminc"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\streaminc.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall Streaminc.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall Streaminc.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"

  ; Updated from inside the app: start it again.
  ${If} $Update == "1"
    Exec '"$INSTDIR\Streaminc.exe"'
  ${EndIf}
SectionEnd

Section "Uninstall"
  ; Only the program: your settings and pairing in %APPDATA%\Streaminc stay (reinstalling picks them up again).
  Delete "$INSTDIR\Streaminc.exe"
  Delete "$INSTDIR\streaminc.ico"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  Delete "$INSTDIR\Uninstall Streaminc.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\streaminc.lnk"
  Delete "$DESKTOP\streaminc.lnk"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\Streaminc"
SectionEnd
