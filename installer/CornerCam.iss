; Inno Setup script: per-user, no admin rights, one click to install.
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

[Setup]
AppId={{7B0E3C52-4D6A-4B1E-9C44-5E0A1C0DCA11}
AppName=CornerCam
AppVersion={#AppVersion}
AppPublisher=jlaportebot
DefaultDirName={autopf}\CornerCam
DefaultGroupName=CornerCam
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=CornerCam-Setup-{#AppVersion}
SetupIconFile=..\assets\cornercam.ico
UninstallDisplayIcon={app}\CornerCam.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: checkedonce

[Files]
Source: "..\dist\CornerCam.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\GPL-3.0.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CornerCam"; Filename: "{app}\CornerCam.exe"
Name: "{autodesktop}\CornerCam"; Filename: "{app}\CornerCam.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CornerCam.exe"; Description: "Launch CornerCam"; Flags: nowait postinstall skipifsilent
