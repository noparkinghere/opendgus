!include "${PROJECT_DIR}\..\packaging\device-option.nsh"
; electron-builder's detached package target can verify and install a local archive.
; Validate it before the install section can remove the previous version.
; The configured URL uses an unsupported scheme so there is no download fallback.
!ifndef BUILD_UNINSTALLER
  !macro customHeader
    LangString OfflineMissing 1049 "Распакуйте весь архив OpenDGUS_Host. Файл ${APP_64_NAME} должен находиться рядом с установщиком."
    LangString OfflineCorrupt 1049 "Пакет OpenDGUS_Host отсутствует или повреждён. Снова распакуйте исходный архив."
    LangString OfflineMissing 1033 "Extract the full OpenDGUS_Host ZIP and keep ${APP_64_NAME} next to this setup program."
    LangString OfflineMissing 2052 "请完整解压 OpenDGUS_Host ZIP，将 ${APP_64_NAME} 与安装程序放在同一个目录。"
    LangString OfflineCorrupt 1033 "The OpenDGUS_Host package is missing or damaged. Extract it again from the original ZIP."
    LangString OfflineCorrupt 2052 "OpenDGUS_Host 程序包缺失或已损坏，请重新解压原始 ZIP。"

    Function VerifyOfflinePackage
      ${StdUtils.HashFile} $R8 "SHA2-512" "$EXEDIR\${APP_64_NAME}"
      ${If} $R8 != "${APP_64_HASH}"
        MessageBox MB_OK|MB_ICONSTOP "$(OfflineCorrupt)" /SD IDOK
        SetErrorLevel 2
        Quit
      ${EndIf}
    FunctionEnd

    Function VerifyOfflinePackagePage
      Call VerifyOfflinePackage
      Abort ; skip the verification page after success
    FunctionEnd
  !macroend

  !macro customInit
    ${StdUtils.GetParameter} $R8 "package-file" ""
    ${If} $R8 != ""
    ${OrIfNot} ${FileExists} "$EXEDIR\${APP_64_NAME}"
      MessageBox MB_OK|MB_ICONSTOP "$(OfflineMissing)" /SD IDOK
      SetErrorLevel 2
      Quit
    ${EndIf}
    ${If} ${Silent}
      Call VerifyOfflinePackage
    ${EndIf}
  !macroend

  !macro customPageAfterChangeDir
    Page custom VerifyOfflinePackagePage
    Page custom DevicePage DeviceLeave
  !macroend

  !macro customInstall
    !insertmacro installDevice
    ; The detached installer moves the archive into its update cache. Keep the
    ; offline pair reusable without copying the archive again on the same volume.
    SetShellVarContext current
    ${IfNot} ${FileExists} "$EXEDIR\${APP_64_NAME}"
      ${StdUtils.HashFile} $R8 "SHA2-512" "$LOCALAPPDATA\${APP_PACKAGE_STORE_FILE}"
      ${If} $R8 == "${APP_64_HASH}"
        System::Call 'kernel32::CreateHardLinkW(w "$EXEDIR\${APP_64_NAME}", w "$LOCALAPPDATA\${APP_PACKAGE_STORE_FILE}", p 0)i.r8'
        ${If} $8 == 0
          CopyFiles /SILENT "$LOCALAPPDATA\${APP_PACKAGE_STORE_FILE}" "$EXEDIR\${APP_64_NAME}"
        ${EndIf}
      ${EndIf}
    ${EndIf}
    ${If} $installMode == "all"
      SetShellVarContext all
    ${EndIf}
  !macroend
!endif
