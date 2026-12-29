!include "${PROJECT_DIR}\..\packaging\device-option.nsh"
!macro customPageAfterChangeDir
  Page custom DevicePage DeviceLeave
!macroend
!macro customInstall
  !insertmacro installDevice
!macroend
