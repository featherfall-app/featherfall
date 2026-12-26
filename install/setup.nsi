; Builds Featherfall-Setup.exe: the same files as here, a normal setup window around them, and an entry under Settings > Apps.
; On any PC with NSIS 3:   makensis install\setup.nsi      -> install\Featherfall-Setup.exe
Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "FileFunc.nsh"

!define NAME "Featherfall"
!define VERSION "1.0 beta"
!define SITE "https://github.com/featherfall-app/featherfall"
!ifndef LICENSE_FILE
  !define LICENSE_FILE "LICENSE"
!endif
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Featherfall"
!define PY "$INSTDIR\.venv\Scripts\pythonw.exe"

Name "${NAME}"
OutFile "Featherfall-Setup.exe"
BrandingText "${NAME} ${VERSION} · free and open source"
SetCompressor /SOLID lzma
; Normal rights on purpose: whatever Featherfall opens has the same rights as Featherfall. As administrator, one wrong click could change the whole PC.
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\Featherfall"
InstallDirRegKey HKCU "${KEY}" "InstallLocation"
ShowInstDetails nevershow
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "FileDescription" "${NAME} Setup"
VIAddVersionKey "FileVersion" "1.0.0.0"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT license"

!define MUI_ICON "..\src\assets\featherfall.ico"
!define MUI_UNICON "..\src\assets\featherfall.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "setup-side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "setup-side.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "setup-top.bmp"
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TITLE "Run your PC by voice"
!define MUI_WELCOMEPAGE_TEXT "This installs Featherfall for you only. It needs no administrator rights.$\r$\n$\r$\nYou need:$\r$\n  •  Windows 10 or 11 (64-bit) and 8 GB of memory$\r$\n  •  3.5 GB of free space and a microphone$\r$\n  •  your own AI key. It asks for it at the first start$\r$\n$\r$\nIt downloads about 1.2 GB, mostly the speech models that run on your own PC. That takes 5 to 15 minutes."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\${LICENSE_FILE}"
!define MUI_COMPONENTSPAGE_SMALLDESC
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Featherfall is installed"
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Featherfall is ready"
!define MUI_FINISHPAGE_TEXT "Paste your AI key into the window that opens. Then say:$\r$\n$\r$\n        “Featherfall, open Notepad.”$\r$\n$\r$\nTo stop everything, say “stop” or press Esc twice. To quit, press Ctrl+Shift+Q."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Start Featherfall"
!define MUI_FINISHPAGE_RUN_FUNCTION Start
!define MUI_FINISHPAGE_LINK "How it works, and where to report a problem"
!define MUI_FINISHPAGE_LINK_LOCATION "${SITE}"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Featherfall needs a 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "Featherfall needs Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
  UserInfo::GetAccountType
  Pop $0
  ${If} $0 == "Admin"
    MessageBox MB_ICONEXCLAMATION|MB_YESNO|MB_DEFBUTTON2 "You started this setup as administrator. Featherfall doesn't need that, and it's safer without: every program it opens would get administrator rights too.$\r$\n$\r$\nGo on anyway?" /SD IDYES IDYES +2
    Abort
  ${EndIf}
FunctionEnd

Function Start
  SetOutPath "$INSTDIR\brain"
  Exec '"${PY}" "$INSTDIR\brain\featherfall.py"'
FunctionEnd

; An open Featherfall holds its files: ask to quit it first
!macro StillOpen un
Function ${un}StillOpen
  again:
  IfFileExists "${PY}" 0 fine
  ClearErrors
  FileOpen $0 "$INSTDIR\.venv\Scripts\pythonw.exe" a
  IfErrors 0 shut
    MessageBox MB_ICONINFORMATION|MB_RETRYCANCEL "Featherfall is still running. Press Ctrl+Shift+Q to quit it, then click Retry." /SD IDCANCEL IDRETRY again
    Abort
  shut:
  FileClose $0
  fine:
FunctionEnd
!macroend
!insertmacro StillOpen ""
!insertmacro StillOpen "un."

Section "Featherfall" MAIN
  SectionIn RO
  Call StillOpen
  SetOutPath "$INSTDIR"
  File /r /x .git /x .gitignore /x .gitattributes /x .github /x dist /x node_modules /x runtime /x .venv /x models /x __pycache__ /x *.pyc /x *.log /x setup-side.bmp /x setup-top.bmp /x Featherfall-Setup.exe /x media "..\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "Publisher" "featherfall-app"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\src\assets\featherfall.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "${SITE}"
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" 2500000
SectionEnd

Section "Strong ears (recommended)" EARS
  StrCpy $1 "strong"
SectionEnd

Section "-Parts" PARTS
  ; Python, the packages, the drawing part and the speech models. Install.bat does the same when it's double-clicked, and shows how far it is
  StrCpy $3 "1"
  IfSilent 0 +2
  StrCpy $3 "silent"
  System::Call 'Kernel32::SetEnvironmentVariable(t "FEATHERFALL_SETUP", t r3)i'
  StrCpy $2 "-NoStart"
  StrCmp $1 "strong" +2
  StrCpy $2 "-NoStart -Small"
  SetDetailsPrint both
  DetailPrint "Getting the parts. The other window shows how far it is."
  ${DisableX64FSRedirection}          ; this setup is a 32-bit program: without this line it would start the 32-bit PowerShell, which doesn't see every Python
  ExecWait '"$SYSDIR\cmd.exe" /c ""$INSTDIR\Install.bat" $2"' $0
  ${EnableX64FSRedirection}
  ${If} $0 != 0
    DetailPrint "Not finished (code $0)."
    MessageBox MB_ICONEXCLAMATION "Some parts are still missing. Mostly that's the internet connection.$\r$\n$\r$\nRun this setup again: it goes on where it stopped." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${MAIN} "Everything Featherfall needs."
  !insertmacro MUI_DESCRIPTION_TEXT ${EARS} "Two more speech models that run on your PC. It mishears far less with them. 500 MB more to download."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Call un.StillOpen
  ; the shortcuts and the saved AI keys
  System::Call 'Kernel32::SetEnvironmentVariable(t "FEATHERFALL_SETUP", t "1")i'
  ${DisableX64FSRedirection}
  ExecWait '"$SYSDIR\cmd.exe" /c ""$INSTDIR\Uninstall.bat""'
  ${EnableX64FSRedirection}
  ; only what belongs to Featherfall, never the whole folder: somebody may have chosen one that holds other things
  RMDir /r "$INSTDIR\.venv"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\brain"
  RMDir /r "$INSTDIR\src"
  RMDir /r "$INSTDIR\chrome"
  RMDir /r "$INSTDIR\install"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\tools"
  Delete "$INSTDIR\Install.bat"
  Delete "$INSTDIR\Uninstall.bat"
  Delete "$INSTDIR\Check.bat"
  Delete "$INSTDIR\Start with log.bat"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\NOTICE.md"
  Delete "$INSTDIR\PRIVACY.md"
  Delete "$INSTDIR\CONTRIBUTING.md"
  Delete "$INSTDIR\package.json"
  Delete "$INSTDIR\package-lock.json"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
