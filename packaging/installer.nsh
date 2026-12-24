!include "${PROJECT_DIR}\..\packaging\buds-option.nsh"
!macro customPageAfterChangeDir
  Page custom BudsPage BudsLeave
!macroend
!macro customInstall
  !insertmacro installBuds
!macroend
