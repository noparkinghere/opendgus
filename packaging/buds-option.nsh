!include MUI2.nsh
!include nsDialogs.nsh
!ifdef BUILD_UNINSTALLER
  !macro customUnInstall
    Delete "$SMPROGRAMS\OpenDGUS_Buds.lnk"
  !macroend
!else
  Var BudsCheck
  Var BudsSelected
  LangString BudsTitle 1033 "Optional controller"
  LangString BudsTitle 2052 "可选组件"
  LangString BudsChoice 1033 "Install OpenDGUS_Buds (STM32 simulator and serial terminal)"
  LangString BudsChoice 2052 "同时安装 OpenDGUS_Buds（STM32 下位机仿真及串口助手）"
  LangString BudsHint 1033 "Launch it from the Start menu or from Run in OpenDGUS."
  LangString BudsHint 2052 "安装后可从开始菜单独立启动，也可在 OpenDGUS 运行界面中调用。"

  Function BudsPage
    !insertmacro MUI_HEADER_TEXT "$(BudsTitle)" "$(BudsHint)"
    nsDialogs::Create 1018
    Pop $0
    ${NSD_CreateCheckbox} 0 12u 100% 26u "$(BudsChoice)"
    Pop $BudsCheck
    ${If} $BudsSelected == ""
      StrCpy $BudsSelected ${BST_CHECKED}
    ${EndIf}
    ${NSD_SetState} $BudsCheck $BudsSelected
    nsDialogs::Show
  FunctionEnd

  Function BudsLeave
    ${NSD_GetState} $BudsCheck $BudsSelected
  FunctionEnd

  !macro installBuds
    ${If} $BudsSelected == ${BST_CHECKED}
      SetOutPath "$INSTDIR\OpenDGUS_Buds"
      File /r "${PROJECT_DIR}\..\packaging\dist\OpenDGUS_Buds\*.*"
      CreateShortcut "$SMPROGRAMS\OpenDGUS_Buds.lnk" "$INSTDIR\OpenDGUS_Buds\OpenDGUS_Buds.exe"
      SetOutPath "$INSTDIR"
    ${EndIf}
  !macroend
!endif
