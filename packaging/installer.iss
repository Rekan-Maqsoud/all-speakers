#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6C1E2A57-3B0B-4E57-9C57-5A1C2B7F3D10}
AppName=All Speakers
AppVersion={#Version}
AppPublisher=Rekan Maqsoud
AppPublisherURL=https://github.com/Rekan-Maqsoud/all-speakers
DefaultDirName={localappdata}\Programs\AllSpeakers
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\all_speakers\icon.ico
UninstallDisplayIcon={app}\AllSpeakers.exe
OutputDir=..\dist
OutputBaseFilename=AllSpeakers-Setup-{#Version}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Tasks]
Name: desktop; Description: "Put a shortcut on the desktop"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\AllSpeakers\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\All Speakers"; Filename: "{app}\AllSpeakers.exe"
Name: "{autodesktop}\All Speakers"; Filename: "{app}\AllSpeakers.exe"; Tasks: desktop

[Registry]
; The app writes this value when "Start with Windows" is on. Here only so uninstalling removes it.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "AllSpeakers"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\AllSpeakers.exe"; Description: "Open All Speakers"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im AllSpeakers.exe"; Flags: runhidden; RunOnceId: "StopApp"
