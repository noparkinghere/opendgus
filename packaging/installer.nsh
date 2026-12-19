; Keep the standalone controller discoverable alongside the editor.
!macro controllerShortcut
  !ifndef DO_NOT_CREATE_START_MENU_SHORTCUT
    CreateShortCut "$SMPROGRAMS\OpenDGUS STM32.lnk" "$INSTDIR\resources\STM32\OpenDGUS-STM32.exe"
  !endif
!macroend

!macro customUnInstall
  Delete "$SMPROGRAMS\OpenDGUS STM32.lnk"
!macroend

!ifndef OPENDGUS_OFFLINE
  !macro customInstall
    !insertmacro controllerShortcut
  !macroend
!endif
