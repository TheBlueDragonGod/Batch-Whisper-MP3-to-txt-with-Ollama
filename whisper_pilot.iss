[Setup]
AppName=Whisper Pilot
AppVersion=1.0
DefaultDirName={pf}\Whisper Pilot
DefaultGroupName=Whisper Pilot
OutputBaseFilename=WhisperPilotInstaller
Compression=lzma
SolidCompression=yes
DisableWelcomePage=yes
DisableFinishedPage=yes
WizardStyle=modern

[Files]
Source: "dist\AudioFileToTxt_v5.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{commondesktop}\Whisper Pilot"; Filename: "{app}\AudioFileToTxt_v5.exe"; IconFilename: "whisper pilot.png"

[Run]
Filename: "{app}\AudioFileToTxt_v5.exe"; Description: "Launch Whisper Pilot"; Flags: nowait postinstall skipifsilent
