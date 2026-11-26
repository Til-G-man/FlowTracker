; Inno-Setup-Skript fuer FlowTracker (wird in GitHub Actions gebaut).
; Version kommt von aussen: ISCC.exe /DMyAppVersion=1.2.3 installer.iss

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif

[Setup]
; AppId NIE aendern - daran erkennt Windows, dass ein Update dieselbe App ist.
AppId={{46E15AA4-DCED-4574-B43F-3415FDB0EA02}
AppName=FlowTracker
AppVersion={#MyAppVersion}
AppPublisher=Til-G-man
AppPublisherURL=https://github.com/Til-G-man/FlowTracker
AppUpdatesURL=https://github.com/Til-G-man/FlowTracker/releases
; Installation pro Benutzer: keine Admin-Rechte noetig, Updates laufen ohne Nachfrage
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\FlowTracker
DisableDirPage=yes
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\FlowTracker.exe
OutputDir=Output
OutputBaseFilename=FlowTracker-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Start FlowTracker automatically with Windows"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\FlowTracker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\FlowTracker"; Filename: "{app}\FlowTracker.exe"
Name: "{userdesktop}\FlowTracker"; Filename: "{app}\FlowTracker.exe"; Tasks: desktopicon
Name: "{userstartup}\FlowTracker"; Filename: "{app}\FlowTracker.exe"; Tasks: autostart

[Run]
; Ohne "skipifsilent": startet die App auch nach einem automatischen Update neu.
Filename: "{app}\FlowTracker.exe"; Description: "{cm:LaunchProgram,FlowTracker}"; Flags: nowait postinstall

; Hinweis: Die Tracking-Daten in %USERPROFILE%\FlowTrackerData bleiben beim
; Deinstallieren und bei Updates erhalten.
