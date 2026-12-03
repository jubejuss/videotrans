; Inno Setup: dist\Videotrans → Videotrans-Setup-<versioon>.exe
;   iscc /DAppVersion=0.1.0 packaging\videotrans.iss
; Paigaldus kasutaja kausta (administraatori õigusi pole vaja).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C4D2A-7B3E-4A8D-9C51-2E7F0B9A4D10}
AppName=Videotrans
AppVersion={#AppVersion}
AppPublisher=Videotrans
DefaultDirName={localappdata}\Programs\Videotrans
DefaultGroupName=Videotrans
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045
OutputDir=..\dist
OutputBaseFilename=Videotrans-Setup-{#AppVersion}-Windows-x64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Videotrans.exe
InfoBeforeFile=README-FIRST-Windows.txt

[Tasks]
Name: "desktopicon"; Description: "Otsetee töölauale (lohista videod ikoonile)"; GroupDescription: "Otseteed:"
Name: "sendto"; Description: "Paremklõps → Saada → Videotrans"; GroupDescription: "Otseteed:"

[Files]
Source: "..\dist\Videotrans\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Videotrans"; Filename: "{app}\Videotrans.exe"
Name: "{autodesktop}\Videotrans"; Filename: "{app}\Videotrans.exe"; Tasks: desktopicon
Name: "{usersendto}\Videotrans"; Filename: "{app}\Videotrans.exe"; Tasks: sendto

[Run]
Filename: "{app}\Videotrans.exe"; Description: "Käivita Videotrans"; Flags: nowait postinstall skipifsilent
