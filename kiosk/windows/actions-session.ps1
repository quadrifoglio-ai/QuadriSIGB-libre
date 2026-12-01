<#
.SYNOPSIS
    Actions de la session du public : bureautique, navigation, fin de session.

.DESCRIPTION
    Exécuté sous le compte du public, dans sa session, par la tâche planifiée
    QuadriKiosque-Action-<action> que le service local démarre à la demande de l'écran du poste.
    Le service tourne sous le compte système et garde le secret ; ce script ne le lit jamais.

      writer, calc, impress : traitement de texte, tableur, présentation (LibreOffice) ;
      internet              : fenêtre de navigation sur l'accueil du portail, profil à part ;
      fin-session           : ferme les applications, éjecte les clés USB et efface la trace du
                              lecteur ; session-kiosque.ps1 relance ensuite l'écran sur un profil neuf.

.PARAMETER Simulation
    N'exécute aucune action : chacune s'écrit dans le journal. Sert aux épreuves.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('writer', 'calc', 'impress', 'internet', 'fin-session')][string]$Action,
    [string]$Conf = (Join-Path $env:ProgramData 'QuadriKiosque\kiosk.conf'),
    [string]$Journal = '',
    [switch]$Simulation
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'commun-poste.psm1') -Force

$Applications = @{ 'writer' = '--writer'; 'calc' = '--calc'; 'impress' = '--impress' }
$reglages = Read-ConfPoste $Conf
$edge = if ($reglages['KIOSK_EDGE']) { $reglages['KIOSK_EDGE'] } else { 'msedge.exe' }
$soffice = if ($reglages['KIOSK_SOFFICE']) { $reglages['KIOSK_SOFFICE'] } else { 'soffice.exe' }

function Noter([string]$Texte) {
    if ($Journal) { Add-Content -LiteralPath $Journal -Value ('{0:yyyy-MM-ddTHH:mm:ss} {1}' -f (Get-Date), $Texte) -Encoding UTF8 }
}

function Dossier-Local([string]$Nom) {
    # Données locales du compte du public : effacées à chaque fin de session.
    return Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) "QuadriKiosque\$Nom"
}

function Lancer([string]$Programme, [string[]]$Arguments) {
    if ($Simulation) { Noter ("lancer {0} {1}" -f $Programme, ($Arguments -join ' ')); return }
    Start-Process -FilePath $Programme -ArgumentList $Arguments | Out-Null
}

function Fin-De-Session {
    if ($Simulation) { Noter 'fin de session'; return }
    foreach ($nom in @('soffice', 'soffice.bin', 'msedge')) {
        Get-Process -Name $nom -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 800
    try {
        $shell = New-Object -ComObject Shell.Application
        foreach ($volume in (Get-CimInstance -ClassName Win32_Volume -Filter 'DriveType=2' -ErrorAction SilentlyContinue)) {
            if ($volume.DriveLetter) { $shell.Namespace(17).ParseName($volume.DriveLetter).InvokeVerb('Eject') }
        }
    } catch { }
    $profil = $env:USERPROFILE
    $dossiers = @([Environment]::GetFolderPath('MyDocuments'), [Environment]::GetFolderPath('Desktop'),
                  [Environment]::GetFolderPath('MyPictures'), [Environment]::GetFolderPath('MyMusic'),
                  [Environment]::GetFolderPath('MyVideos'), [Environment]::GetFolderPath('Recent'),
                  (Join-Path $profil 'Downloads'), $env:TEMP,
                  (Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'LibreOffice'),
                  (Split-Path -Parent (Dossier-Local 'x')))
    foreach ($dossier in $dossiers) {
        if ($dossier -and (Test-Path -LiteralPath $dossier)) {
            Get-ChildItem -LiteralPath $dossier -Force -ErrorAction SilentlyContinue |
                Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

switch ($Action) {
    'internet' {
        # Navigation ordinaire, dans un profil à part, sous les stratégies de l'établissement.
        Lancer $edge @("--user-data-dir=$(Dossier-Local 'internet')", '--no-first-run', '--start-maximized',
            ($reglages['KIOSK_SERVER'] + '/'))
    }
    'fin-session' { Fin-De-Session }
    default {
        $url = 'file:///' + ((Dossier-Local 'libreoffice') -replace '\\', '/')
        Lancer $soffice @($Applications[$Action], '--nologo', '--norestore', '--nolockcheck', "-env:UserInstallation=$url")
    }
}
