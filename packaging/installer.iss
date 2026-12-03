; Inno Setup installer for the metadata-only desktop MVP.

#define AppName "Progress R Inspector"
#define AppVersion "0.5.4"
#define AppPublisher "Progress R Inspector"
#define AppExeName "progress-r-inspector.exe"

#ifndef MyAppVersion
  #define MyAppVersion AppVersion
#endif

[Setup]
AppId={{6A1D95B2-0B65-4A41-9F37-2D4E7B9B1D41}
AppName={#AppName}
AppVersion={#MyAppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\Progress R Inspector
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
SetupIconFile=icon\progress-r-inspector.ico
UninstallDisplayIcon={app}\{#AppExeName}
PrivilegesRequired=lowest
OutputDir=..\installer-output
OutputBaseFilename=progress-r-inspector-setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Abrir {#AppName}"; Flags: nowait postinstall skipifsilent
