; CK's Coffee Shop POS installer
[Setup]
AppName=CK's Coffee Shop POS
AppVersion=4.0.0
DefaultDirName={localappdata}\Programs\CKS-Coffee-POS
DefaultGroupName=CK's Coffee Shop POS
OutputDir=installer
OutputBaseFilename=CKS-Coffee-POS-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico

[Files]
Source: "dist\CKS-Coffee-POS\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Seed DB is installed only for a new installation. Existing data is preserved on upgrades.
Source: "build_seed\instance\pos.db"; DestDir: "{app}\instance"; Flags: onlyifdoesnexist

[Icons]
Name: "{group}\CK's Coffee Shop POS"; Filename: "{app}\CKS-Coffee-POS.exe"
Name: "{commondesktop}\CK's Coffee Shop POS"; Filename: "{app}\CKS-Coffee-POS.exe"

[Run]
Filename: "{app}\CKS-Coffee-POS.exe"; Description: "Launch CK's Coffee Shop POS"; Flags: nowait postinstall skipifsilent
