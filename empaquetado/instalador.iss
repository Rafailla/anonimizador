; Instalador de Windows (Inno Setup 6). Se instala solo para el usuario, sin permisos de administrador.
#ifndef Version
  #define Version "0.1.0"
#endif
[Setup]
AppId={{6E2B7C1E-52D0-4E0C-9C35-6E0F4A8B7D11}
AppName=Anonimizador
AppVersion={#Version}
DefaultDirName={autopf}\Anonimizador
DefaultGroupName=Anonimizador
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\salida
OutputBaseFilename=Anonimizador-{#Version}-windows
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\Anonimizador.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no
InfoBeforeFile=antes_de_instalar.txt
CloseApplications=yes
[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"
[Files]
Source: "..\dist\Anonimizador\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\Anonimizador"; Filename: "{app}\Anonimizador.exe"
Name: "{autodesktop}\Anonimizador"; Filename: "{app}\Anonimizador.exe"; Tasks: escritorio
[Run]
Filename: "{app}\Anonimizador.exe"; Description: "{cm:LaunchProgram,Anonimizador}"; Flags: nowait postinstall skipifsilent
