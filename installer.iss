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

; Hinweis: Die Tracking-Daten in %APPDATA%\FlowTracker bleiben bei Updates immer erhalten.
; Beim Deinstallieren wird gefragt, ob sie mit geloescht werden sollen (Standard: behalten).

[CustomMessages]
english.DatenLoeschen=Do you also want to delete all your FlowTracker data (sessions, statistics, to-dos and settings)?%n%nThis cannot be undone. Choose "No" to keep your data for a later reinstall.
german.DatenLoeschen=Sollen auch alle deine FlowTracker-Daten (Sessions, Statistiken, To-dos und Einstellungen) gelöscht werden?%n%nDas kann nicht rückgängig gemacht werden. Wähle „Nein“, um die Daten für eine spätere Neuinstallation zu behalten.

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // Nur bei einer Deinstallation von Hand fragen; still (z.B. per Skript) bleiben die Daten.
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    if MsgBox(CustomMessage('DatenLoeschen'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\FlowTracker'), True, True, True);
      // Alter Speicherort bis v1.1.0
      DelTree(ExpandConstant('{%USERPROFILE}\FlowTrackerData'), True, True, True);
    end;
  end;
end;
