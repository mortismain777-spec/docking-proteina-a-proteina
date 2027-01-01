; Compilar mediante build.ps1, que pasa la versión del código a ISCC.
[Setup]
AppId=DockingMatrix.AndresAhumada
AppName=Docking Matrix
AppVersion={#AppVersion}
AppPublisher=Andrés Ahumada
AppPublisherURL=https://github.com/mortismain777-spec/docking-proteina-a-proteina
DefaultDirName={localappdata}\Programs\Docking Matrix
DefaultGroupName=Docking Matrix
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Docking-Matrix-{#AppVersion}-Windows-x64-Setup
Compression=lzma2/fast
SolidCompression=yes
LicenseFile={#PayloadDir}\LICENSE
UninstallDisplayIcon={app}\python\pythonw.exe
Uninstallable=not IsPortable
CreateUninstallRegKey=not IsPortable

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Docking Matrix"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; Check: not IsPortable
Name: "{autodesktop}\Docking Matrix"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; Tasks: desktopicon; Check: not IsPortable
Name: "{group}\Documentación"; Filename: "{app}\README.es.md"; Check: not IsPortable
Name: "{group}\Licencias de componentes incluidos"; Filename: "{app}\third-party-licenses\INDEX.md"; Check: not IsPortable

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,Docking Matrix}"; Flags: nowait postinstall skipifsilent

[Code]
function IsPortable: Boolean;
begin
  Result := ExpandConstant('{param:PORTABLE|0}') = '1';
end;

function InitializeSetup: Boolean;
begin
  Result := (not IsPortable) or (ExpandConstant('{param:DIR|}') <> '');
  if not Result then
    Log('Portable mode requires /DIR to specify a separate destination.');
end;
