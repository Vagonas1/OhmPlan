; The Windows installer, made with Inno Setup:  iscc /DVersion=0.1.0 packaging\windows.iss
; It installs for the current user only, so no administrator password is needed.
#ifndef Version
  #error Give the version: /DVersion=0.1.0
#endif

[Setup]
; (never change the AppId: Windows recognises an older OhmPlan by it and replaces it)
AppId={{7C0E6B5B-3E0B-4B57-9B5C-0A6F3D1F8E42}
AppName=OhmPlan
AppVersion={#Version}
AppPublisher=Emrah Kovačević
AppPublisherURL=https://github.com/Vagonas1/OhmPlan
DefaultDirName={autopf}\OhmPlan
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
UninstallDisplayName=OhmPlan
WizardStyle=modern
SetupIconFile=icon\ohmplan.ico
UninstallDisplayIcon={app}\OhmPlan.exe
Compression=lzma2
SolidCompression=yes
OutputDir=..\packages
OutputBaseFilename=OhmPlan-{#Version}-windows-setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; the program's own files of an older version (drawings and libraries lie elsewhere)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\OhmPlan\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\OhmPlan"; Filename: "{app}\OhmPlan.exe"
Name: "{autodesktop}\OhmPlan"; Filename: "{app}\OhmPlan.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OhmPlan.exe"; Description: "{cm:LaunchProgram,OhmPlan}"; Flags: nowait postinstall skipifsilent
