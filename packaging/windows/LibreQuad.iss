; Inno Setup 6 Script for LibreQuad Windows Graphical Installer (LibreQuad-Setup.exe)
; Builds a zero-Python double-click installer with Desktop icon and .cpc / .lquad.json associations.

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppName "LibreQuad"
#define MyAppPublisher "LibreQuad Contributors (GNU GPLv3)"
#define MyAppURL "https://github.com/librequad/LibreQuad"
#define MyAppExeName "LibreQuad.exe"

[Setup]
AppId={{8F6D4A1E-42B9-4C81-9E7C-3B9A5D12E410}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=LibreQuad-Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assoc_cpc"; Description: "Associate CPCe (.cpc) and LibreQuad (.lquad.json) quadrat files"; GroupDescription: "File Associations:"

[Files]
Source: "..\..\dist\LibreQuad\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\docs\USER_MANUAL.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; CPCe .cpc file association
Root: HKA; Subkey: "Software\Classes\.cpc"; ValueType: string; ValueName: ""; ValueData: "LibreQuad.CPCFile"; Flags: uninsdeletevalue; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.CPCFile"; ValueType: string; ValueName: ""; ValueData: "CPCe / LibreQuad Photoquadrat"; Flags: uninsdeletekey; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.CPCFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.CPCFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: assoc_cpc

; LibreQuad .lqproj file association
Root: HKA; Subkey: "Software\Classes\.lqproj"; ValueType: string; ValueName: ""; ValueData: "LibreQuad.ProjectFile"; Flags: uninsdeletevalue; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.ProjectFile"; ValueType: string; ValueName: ""; ValueData: "LibreQuad Campaign Project"; Flags: uninsdeletekey; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.ProjectFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: assoc_cpc
Root: HKA; Subkey: "Software\Classes\LibreQuad.ProjectFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: assoc_cpc

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
