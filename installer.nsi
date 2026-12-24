; 只裝到目前的使用者，不需要系統管理員。解除安裝時會留下設定、配對、相簿和影片。
Unicode true
!include "MUI2.nsh"
Name "MuseAlive"
OutFile "dist\MuseAlive-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\MuseAlive"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "desktop\icons\icon.ico"
!define MUI_UNICON "desktop\icons\icon.ico"
!define UN "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseAlive"
!insertmacro MUI_PAGE_LICENSE "LICENSE"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckFolder
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\README.md"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "TradChinese"
!insertmacro MUI_LANGUAGE "English"

; 正在執行的程式不能改寫，用這個判斷有沒有開著
!macro Busy file label
  IfFileExists "${file}" 0 +5
  ClearErrors
  FileOpen $0 "${file}" a
  IfErrors ${label}
  FileClose $0
!macroend

; 選到放了別的東西的資料夾就不裝，免得蓋掉或以後解除安裝時刪錯
Function CheckFolder
  IfFileExists "$INSTDIR\musealive.py" good
  FindFirst $0 $1 "$INSTDIR\*"
  loop:
    StrCmp $1 "" empty
    StrCmp $1 "." next
    StrCmp $1 ".." next
    FindClose $0
    MessageBox MB_ICONEXCLAMATION "這個資料夾裡已經有別的東西。請選一個空的資料夾，或用原本的位置。"
    Abort
  next:
    FindNext $0 $1
    Goto loop
  empty:
    FindClose $0
  good:
FunctionEnd

Section
  check:
  !insertmacro Busy "$INSTDIR\MuseAlive.exe" busy
  !insertmacro Busy "$INSTDIR\.venv\Scripts\python.exe" busy
  Goto free
  busy:
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "MuseAlive 還開著。請在右下角的圖示按右鍵，選「完全結束」，再按重試。" /SD IDCANCEL IDRETRY check
    Abort
  free:
  SetOutPath "$INSTDIR"
  File MuseAlive.exe musealive.py winfix.py remote_voice.py page.html pill.html tip.html start.bat setup.bat autostart.ps1 pair.sh LICENSE NOTICE THIRD_PARTY.txt README.md
  File /r /x __pycache__ musegadget
  SetOutPath "$INSTDIR\images"
  File images\put_pictures_here.txt
  SetOutPath "$INSTDIR\videos"
  File videos\影片說明書.txt
  SetOutPath "$INSTDIR"
  CreateDirectory "$INSTDIR\state"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\MuseAlive.lnk" "$INSTDIR\MuseAlive.exe"
  WriteRegStr HKCU "${UN}" "DisplayName" "MuseAlive"
  WriteRegStr HKCU "${UN}" "DisplayIcon" "$INSTDIR\MuseAlive.exe"
  WriteRegStr HKCU "${UN}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UN}" "InstallLocation" "$INSTDIR"
  IfSilent +2
  ExecWait '"$INSTDIR\setup.bat"'
SectionEnd

Section "Uninstall"
  check:
  !insertmacro Busy "$INSTDIR\MuseAlive.exe" busy
  !insertmacro Busy "$INSTDIR\.venv\Scripts\python.exe" busy
  Goto free
  busy:
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "MuseAlive 還開著。請在右下角的圖示按右鍵，選「完全結束」，再按重試。" /SD IDCANCEL IDRETRY check
    Abort
  free:
  nsExec::Exec 'powershell -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\autostart.ps1" -Off'
  Delete "$SMPROGRAMS\MuseAlive.lnk"
  Delete "$INSTDIR\MuseAlive.exe"
  Delete "$INSTDIR\musealive.py"
  Delete "$INSTDIR\winfix.py"
  Delete "$INSTDIR\remote_voice.py"
  Delete "$INSTDIR\page.html"
  Delete "$INSTDIR\pill.html"
  Delete "$INSTDIR\tip.html"
  Delete "$INSTDIR\start.bat"
  Delete "$INSTDIR\setup.bat"
  Delete "$INSTDIR\autostart.ps1"
  Delete "$INSTDIR\pair.sh"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\NOTICE"
  Delete "$INSTDIR\THIRD_PARTY.txt"
  Delete "$INSTDIR\README.md"
  RMDir /r "$INSTDIR\musegadget"
  RMDir /r "$INSTDIR\__pycache__"
  RMDir /r "$INSTDIR\.venv"
  Delete "$INSTDIR\images\put_pictures_here.txt"
  Delete "$INSTDIR\videos\影片說明書.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR\images"
  RMDir "$INSTDIR\videos"
  RMDir "$INSTDIR\state"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UN}"
  IfFileExists "$INSTDIR\*.*" 0 +2
  MessageBox MB_ICONINFORMATION "你自己的東西還留在這裡：$\r$\n$INSTDIR$\r$\n$\r$\n包括設定、配對鑰匙、token、相簿和影片。不要了的話，請自己刪掉這個資料夾。" /SD IDOK
SectionEnd
