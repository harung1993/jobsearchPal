; Inno Setup script for the jobsearchPal desktop app on Windows (Phase 4.2). A per-user install: no admin rights, no
; UAC prompt. Build with packaging/build-windows.ps1, which passes the version and makes the icon:
;   iscc /DAppVersion=1.3.0 packaging\jobsearchPal.iss
; Signing (once Microsoft Trusted Signing or a certificate exists): build-windows.ps1 signs the programs before this
; packs them, and the setup program after.
;
; Where things go:
;   the program        %LOCALAPPDATA%\Programs\jobsearchPal  (removed on uninstall)
;   the work folder    %LOCALAPPDATA%\jobsearchPal           (the person's data: kept on uninstall)
;   Documents\jobsearchPal  links into the work folder        (kept)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{493B3292-B8F5-4BFB-BD02-C5600B12ADFA}
AppName=jobsearchPal
AppVersion={#AppVersion}
AppVerName=jobsearchPal {#AppVersion}
AppPublisher=palStack
AppPublisherURL=https://palstack.io
AppSupportURL=https://palstack.io
DefaultDirName={localappdata}\Programs\jobsearchPal
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\build
OutputBaseFilename=jobsearchPal-{#AppVersion}-setup
SetupIconFile=..\build\jobsearchPal.ico
UninstallDisplayIcon={app}\jobsearchPal.exe
UninstallDisplayName=jobsearchPal
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; An update while the app runs: Windows' Restart Manager closes it, and the last page opens it again.
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put jobsearchPal on the desktop"

[InstallDelete]
; An update replaces the whole program folder, so no file from an older version stays behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\dist\jobsearchPal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\jobsearchPal"; Filename: "{app}\jobsearchPal.exe"
Name: "{autodesktop}\jobsearchPal"; Filename: "{app}\jobsearchPal.exe"; Tasks: desktopicon

[Registry]
; The app writes its own start-at-login value (the person can turn it off from the tray). Uninstall removes it.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "jobsearchPal"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\jobsearchPal.exe"; Description: "Open jobsearchPal"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Quit the app first, so its files can be removed. A morning run going at that moment stops too.
Filename: "{sys}\taskkill.exe"; Parameters: "/IM jobsearchPal.exe /T /F"; Flags: runhidden; RunOnceId: "QuitApp"
Filename: "{sys}\taskkill.exe"; Parameters: "/IM autoapply.exe /T /F"; Flags: runhidden; RunOnceId: "QuitSteps"

[Messages]
FinishedLabel=jobsearchPal is installed. It lives by the clock (in the tray) and opens your dashboard in the browser.
