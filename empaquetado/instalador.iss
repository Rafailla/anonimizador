; Instalador de Windows (Inno Setup 6). Se instala solo para el usuario, sin permisos de administrador.
#ifndef Version
  #define Version "0.1.0"
#endif
[Setup]
AppId={{6E2B7C1E-52D0-4E0C-9C35-6E0F4A8B7D11}
AppName=preservatIAs
AppVersion={#Version}
DefaultDirName={autopf}\preservatIAs
DefaultGroupName=preservatIAs
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\salida
OutputBaseFilename=preservatIAs-{#Version}-windows
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\preservatIAs.exe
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
[InstallDelete]
; Piezas de la versión anterior, para no mezclarlas con las nuevas
Type: filesandordirs; Name: "{app}\_internal"
; Restos del nombre anterior de la app
Type: files; Name: "{app}\Anonimizador.exe"
Type: files; Name: "{autoprograms}\Anonimizador.lnk"
Type: files; Name: "{autodesktop}\Anonimizador.lnk"
[Files]
Source: "..\dist\preservatIAs\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\preservatIAs"; Filename: "{app}\preservatIAs.exe"; AppUserModelID: "preservatIAs.app"
Name: "{autodesktop}\preservatIAs"; Filename: "{app}\preservatIAs.exe"; AppUserModelID: "preservatIAs.app"; Tasks: escritorio
[Run]
Filename: "{app}\preservatIAs.exe"; Description: "{cm:LaunchProgram,preservatIAs}"; Flags: nowait postinstall skipifsilent
; Al actualizar desde la propia app, se vuelve a abrir sola
Filename: "{app}\preservatIAs.exe"; Flags: nowait; Check: Relanzar
[Code]
function Relanzar: Boolean;
begin
  Result := ExpandConstant('{param:RELANZAR|0}') = '1';
end;
