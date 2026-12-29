!include MUI2.nsh
!include nsDialogs.nsh
!ifdef BUILD_UNINSTALLER
  !macro customUnInstall
    Delete "$SMPROGRAMS\OpenDGUS_Device.lnk"
  !macroend
!else
  Var DeviceCheck
  Var DeviceSelected
  LangString DeviceTitle 1033 "Optional controller"
  LangString DeviceTitle 1049 "Дополнительный компонент"
  LangString DeviceChoice 1049 "Установить OpenDGUS_Device (симулятор STM32 и терминал последовательного порта)"
  LangString DeviceHint 1049 "Запускайте его из меню «Пуск» или в режиме эмуляции OpenDGUS_Host."
  LangString DeviceTitle 2052 "可选组件"
  LangString DeviceChoice 1033 "Install OpenDGUS_Device (STM32 simulator and serial terminal)"
  LangString DeviceChoice 2052 "同时安装 OpenDGUS_Device（STM32 下位机仿真及串口助手）"
  LangString DeviceHint 1033 "Launch it from the Start menu or from Run in OpenDGUS_Host."
  LangString DeviceHint 2052 "安装后可从开始菜单独立启动，也可在 OpenDGUS_Host 运行界面中调用。"

  Function DevicePage
    !insertmacro MUI_HEADER_TEXT "$(DeviceTitle)" "$(DeviceHint)"
    nsDialogs::Create 1018
    Pop $0
    ${NSD_CreateCheckbox} 0 12u 100% 26u "$(DeviceChoice)"
    Pop $DeviceCheck
    ${If} $DeviceSelected == ""
      StrCpy $DeviceSelected ${BST_CHECKED}
    ${EndIf}
    ${NSD_SetState} $DeviceCheck $DeviceSelected
    nsDialogs::Show
  FunctionEnd

  Function DeviceLeave
    ${NSD_GetState} $DeviceCheck $DeviceSelected
  FunctionEnd

  !macro installDevice
    ${If} $DeviceSelected == ${BST_CHECKED}
    ${OrIf} ${Silent}
      SetOutPath "$INSTDIR\OpenDGUS_Device"
      File /r "${PROJECT_DIR}\..\packaging\dist\OpenDGUS_Device\*.*"
      CreateShortcut "$SMPROGRAMS\OpenDGUS_Device.lnk" "$INSTDIR\OpenDGUS_Device\OpenDGUS_Device.exe"
      SetOutPath "$INSTDIR"
    ${EndIf}
  !macroend
!endif
