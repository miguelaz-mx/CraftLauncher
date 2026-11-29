
#define MyAppName "CraftLauncher"
#define MyAppVersion "1.1.3"
#define MyAppPublisher "Miguelaz"
#define MyAppExeName "CraftLauncher.exe"

[Setup]
AppId={{B8D5F791-6C42-4E39-9D31-5A82E6C701F4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\CraftLauncher
DefaultGroupName=CraftLauncher
UninstallDisplayIcon={app}\CraftLauncher.exe
SetupIconFile=..\assets\icon.ico
OutputDir=..\artifacts
OutputBaseFilename=CraftLauncher-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos adicionales:"; Flags: unchecked

[Files]
Source: "..\dist\CraftLauncher\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\CraftLauncher"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\CraftLauncher"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar CraftLauncher"; Flags: postinstall skipifsilent
