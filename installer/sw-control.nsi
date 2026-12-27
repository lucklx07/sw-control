Unicode true

!define APP_NAME        "sw-control"
!ifndef APP_VERSION
  !define APP_VERSION   "3.0.2"
!endif
!define APP_EXE         "sw-control.exe"
!define APP_PUBLISHER   "sw-control"
!define APP_ID          "sw-control"
!define APP_REG         "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"

!define SRC             "..\dist\sw-control"   ; PyInstaller 产物：exe 与 _internal 目录
!define ICON            "icon.ico"

Name "${APP_NAME} ${APP_VERSION}"
BrandingText "${APP_NAME} ${APP_VERSION}"
OutFile "out\sw-control-setup-v${APP_VERSION}.exe"
InstallDir "C:\sw-control"
InstallDirRegKey HKCU "Software\${APP_ID}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=2052 "ProductName"     "${APP_NAME}"
VIAddVersionKey /LANG=2052 "CompanyName"     "${APP_PUBLISHER}"
VIAddVersionKey /LANG=2052 "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey /LANG=2052 "FileVersion"     "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "LegalCopyright"  "${APP_PUBLISHER}"

!include "MUI2.nsh"
!include "FileFunc.nsh"

!define MUI_ICON   "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEFINISHPAGE_BITMAP "welcome.bmp"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 ${APP_NAME}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENSE_utf16.txt"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

!macro _IsRunning out
  nsExec::ExecToStack 'cmd /c tasklist /FI "IMAGENAME eq ${APP_EXE}" /NH | find /I "${APP_EXE}" >nul'
  Pop ${out}
  Pop $0
!macroend

Function .onInit
  ReadRegStr $0 HKCU "Software\${APP_ID}" "InstallDir"
  StrCmp $0 "" +2 0        ; 空 → 跳过下一行，保留默认 C://sw-control
  StrCpy $INSTDIR $0

  ClearErrors
  CreateDirectory "$INSTDIR"
  FileOpen $0 "$INSTDIR\.write_test" w
  IfErrors 0 writable
    StrCpy $INSTDIR "$LOCALAPPDATA\${APP_NAME}"
    MessageBox MB_OK|MB_ICONINFORMATION \
      "原目录没有写入权限（可能属于管理员安装），$\r$\n已改为安装到：$\r$\n$INSTDIR"
    Goto writable
  writable:
  FileClose $0
  Delete "$INSTDIR\.write_test"

  !insertmacro _IsRunning $R0
  StrCmp $R0 "0" 0 done
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION \
    "${APP_NAME} 正在运行，请先退出再继续安装。$\r$\n（点「重试」重新检测）" /SD IDCANCEL IDRETRY recheck
  Abort
  recheck:
    !insertmacro _IsRunning $R0
    StrCmp $R0 "0" 0 done
    MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "仍在运行，请退出后再点「确定」。" /SD IDCANCEL IDOK recheck
    Abort
  done:
FunctionEnd

Section "主程序（必需）" SEC_MAIN
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /r /x "data" /x "data\*.*" "${SRC}\*.*"
  File "LICENSE.txt"

  WriteUninstaller "$INSTDIR\uninst.exe"

  WriteRegStr HKCU "Software\${APP_ID}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\${APP_ID}" "Version"    "${APP_VERSION}"

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegStr   HKCU "${APP_REG}" "DisplayName"     "${APP_NAME}"
  WriteRegStr   HKCU "${APP_REG}" "DisplayVersion"  "${APP_VERSION}"
  WriteRegStr   HKCU "${APP_REG}" "Publisher"       "${APP_PUBLISHER}"
  WriteRegStr   HKCU "${APP_REG}" "DisplayIcon"     "$INSTDIR\${APP_EXE}"
  WriteRegStr   HKCU "${APP_REG}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${APP_REG}" "EstimatedSize"   $0
  WriteRegDWORD HKCU "${APP_REG}" "NoModify" 1
  WriteRegDWORD HKCU "${APP_REG}" "NoRepair" 1
  WriteRegStr   HKCU "${APP_REG}" "UninstallString"      '"$INSTDIR\uninst.exe"'
  WriteRegStr   HKCU "${APP_REG}" "QuietUninstallString" '"$INSTDIR\uninst.exe" /S'

  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" "$INSTDIR\uninst.exe"
SectionEnd

Section "桌面快捷方式" SEC_DESKTOP
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_MAIN}    "程序本体（exe + _internal），data 目录不会被改动。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DESKTOP} "在桌面放一个启动图标（不勾也能从开始菜单启动）。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  !insertmacro _IsRunning $R0
  StrCmp $R0 "0" 0 un_not_running
  MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION \
    "${APP_NAME} 正在运行，请先退出再卸载。" /SD IDCANCEL IDOK un_not_running
  Abort
  un_not_running:

  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\LICENSE.txt"
  RMDir /r "$INSTDIR\_internal"

  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir  "$SMPROGRAMS\${APP_NAME}"
  Delete "$DESKTOP\${APP_NAME}.lnk"

  DeleteRegKey HKCU "${APP_REG}"
  DeleteRegKey HKCU "Software\${APP_ID}"

  Delete "$INSTDIR\uninst.exe"

  RMDir "$INSTDIR"
  IfFileExists "$INSTDIR\data\*.*" 0 +2
  MessageBox MB_ICONINFORMATION|MB_OK \
    "账号、校区与打卡点缓存已保留在：$\r$\n$INSTDIR\data$\r$\n$\r$\n要彻底清理请手动删除该目录。"
SectionEnd
