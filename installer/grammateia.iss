; Εγκατάσταση «Γραμματεία Σχολείου» (Inno Setup 6). Χτίζεται στο GitHub Actions:
;   iscc /DAppVersion=0.1.0 /DSourceDir=..\dist\Grammateia_Sxoleiou installer\grammateia.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Arch
  #define Arch "x64"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\Grammateia_Sxoleiou"
#endif

[Setup]
AppId={{9B6F2C1E-4D7A-4E58-A3C2-7F1E5D2B8C64}
AppName=Γραμματεία Σχολείου
AppVersion={#AppVersion}
AppVerName=Γραμματεία Σχολείου {#AppVersion}
AppPublisher=Σταμάτης Κοκολόγος (22ο Δημ. Σχ. Λαμίας)
AppPublisherURL=https://github.com/stam1966/grammateia-sxoleiou
AppSupportURL=https://github.com/stam1966/grammateia-sxoleiou/issues
AppUpdatesURL=https://github.com/stam1966/grammateia-sxoleiou/releases
DefaultDirName={localappdata}\Programs\GrammateiaSxoleiou
DefaultGroupName=Γραμματεία Σχολείου
DisableProgramGroupPage=yes
UsePreviousGroup=no
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
#if Arch == "x86"
OutputBaseFilename=Grammateia_Sxoleiou_Setup_x86_{#AppVersion}
#else
OutputBaseFilename=Grammateia_Sxoleiou_Setup_{#AppVersion}
#endif
SetupIconFile=..\src\app.ico
UninstallDisplayIcon={app}\src\app.ico
UninstallDisplayName=Γραμματεία Σχολείου
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
#if Arch == "x64"
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
MinVersion=10.0
CloseApplications=force
RestartApplications=no

[Languages]
#ifexist AddBackslash(SourcePath) + "Greek.isl"
Name: "el"; MessagesFile: "{#SourcePath}\Greek.isl"
#else
Name: "el"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "Εικονίδιο στην επιφάνεια εργασίας"; GroupDescription: "Εικονίδια:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "data\*"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
; Τα δεδομένα: δεν διαγράφονται ποτέ από την απεγκατάσταση
Name: "{app}\data"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\Γραμματεία Σχολείου"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\src\server.py"""; WorkingDir: "{app}"; IconFilename: "{app}\src\app.ico"
Name: "{group}\Γραμματεία Σχολείου (διάγνωση προβλημάτων)"; Filename: "{app}\START_KONSOLA.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\src\app.ico"
Name: "{autodesktop}\Γραμματεία Σχολείου"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\src\server.py"""; WorkingDir: "{app}"; IconFilename: "{app}\src\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: "-X utf8 ""{app}\src\server.py"""; WorkingDir: "{app}"; Description: "Άνοιγμα της εφαρμογής"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\tests"

[Messages]
el.FinishedLabel=Η εγκατάσταση ολοκληρώθηκε. Η εφαρμογή ανοίγει από το εικονίδιο «Γραμματεία Σχολείου». Αν στον υπολογιστή υπάρχει ο κοινός φάκελος της σουίτας «Σχολικές Εφαρμογές», τα δεδομένα αποθηκεύονται εκεί (υποφάκελος «Γραμματεία»)· αλλιώς στον φάκελο «data» της εφαρμογής. Τα δεδομένα δεν σβήνονται σε ενημέρωση ή απεγκατάσταση.
