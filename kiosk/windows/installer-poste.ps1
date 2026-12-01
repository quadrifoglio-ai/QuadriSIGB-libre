<#
.SYNOPSIS
    Installe le poste public QuadriKiosk sur un ordinateur Windows existant.

.DESCRIPTION
    À lancer une fois, en administrateur, sur chaque poste public. Le script :
      1. crée un compte local standard réservé au public, sans droit d'administration ;
      2. ouvre automatiquement sa session au démarrage ;
      3. remplace pour ce seul compte l'Explorateur par l'écran du poste public, ouvert dans Edge
         en mode kiosque : par le lanceur de shell (Shell Launcher) quand l'édition de Windows
         l'offre, sinon par une clé de sa ruche que le système pose et lui ferme en écriture ;
      4. installe le service local 127.0.0.1:9876, qui tourne sous le compte système et garde le
         secret du poste dans un dossier fermé au public ; les applications et la fin de session
         s'exécutent dans la session du public par des tâches à leur nom ;
      5. pose les stratégies d'Edge et de LibreOffice et les verrous de session (gestionnaire des
         tâches, invite de commandes, panneau de configuration, verrouillage, écran de veille).
    Le compte du public lit les programmes et les réglages, sans pouvoir les modifier. Les comptes
    du personnel et l'administration du poste ne changent pas.
    Les comptes du personnel et l'administration du poste ne changent pas.

    Ensuite, au premier démarrage, l'écran du poste demande son code d'enrôlement : on le crée
    dans l'onglet Postes de QuadriKiosk, au gestionnaire d'EPN du SIGB.

.PARAMETER Serveur
    Adresse du SIGB, en https, sans barre finale. Exemple : https://sigb.example.org

.PARAMETER Compte
    Nom du compte local du public. Défaut : PostePublic.

.PARAMETER LibreOffice
    Chemin de soffice.exe, si la suite bureautique est installée ailleurs que dans le dossier usuel.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\installer-poste.ps1 -Serveur https://sigb.example.org
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Serveur,
    [string]$Compte = 'PostePublic',
    [string]$LibreOffice = (Join-Path $env:ProgramFiles 'LibreOffice\program\soffice.exe'),
    [string]$Edge = (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'),
    # Profil du public supprimé à chaque démarrage du poste, quand il n'est pas ouvert.
    [bool]$ProfilNeuf = $true
)
$ErrorActionPreference = 'Stop'

function Etape([string]$Texte) { Write-Host "-> $Texte" }

# ── Contrôles ─────────────────────────────────────────────────────────────────
$identite = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $identite.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Lancez ce script dans une fenêtre PowerShell ouverte en administrateur.'
}
$Serveur = $Serveur.TrimEnd('/')
if ($Serveur -notmatch '^https://[^/\s]+$') { throw 'Indiquez -Serveur sous la forme https://nom.du.serveur' }
if ($Compte -notmatch '^[A-Za-z][A-Za-z0-9_-]{2,19}$') { throw 'Nom de compte invalide : lettres, chiffres, tiret, 3 à 20 caractères.' }
if (-not (Test-Path -LiteralPath $Edge)) { throw "Microsoft Edge introuvable : $Edge" }
if (-not (Test-Path -LiteralPath $LibreOffice)) {
    Write-Warning "LibreOffice introuvable ($LibreOffice) : les boutons de bureautique resteront sans effet."
}

$programmes = Join-Path $env:ProgramFiles 'QuadriKiosque'
$donnees = Join-Path $env:ProgramData 'QuadriKiosque'
$ici = Split-Path -Parent $MyInvocation.MyCommand.Path

# ── 1. Compte du public ──────────────────────────────────────────────────────
Etape "Compte local « $Compte »"
$octets = New-Object byte[] 24
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($octets)
$motDePasse = [Convert]::ToBase64String($octets) + 'aA1!'
$secure = ConvertTo-SecureString $motDePasse -AsPlainText -Force
if (Get-LocalUser -Name $Compte -ErrorAction SilentlyContinue) {
    Set-LocalUser -Name $Compte -Password $secure -PasswordNeverExpires $true
} else {
    New-LocalUser -Name $Compte -Password $secure -FullName 'Poste public' -Description 'Poste public QuadriKiosk' `
        -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires | Out-Null
}
# Groupe des utilisateurs par son identifiant : son nom change avec la langue de Windows.
Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $Compte -ErrorAction SilentlyContinue
foreach ($groupe in @('S-1-5-32-544', 'S-1-5-32-555')) {   # administrateurs, bureau à distance
    Remove-LocalGroupMember -SID $groupe -Member $Compte -ErrorAction SilentlyContinue
}

# ── 2. Ouverture automatique ─────────────────────────────────────────────────
Etape 'Ouverture automatique de la session du public'
$winlogon = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
Set-ItemProperty -Path $winlogon -Name AutoAdminLogon -Value '1'
Set-ItemProperty -Path $winlogon -Name DefaultUserName -Value $Compte
Set-ItemProperty -Path $winlogon -Name DefaultDomainName -Value $env:COMPUTERNAME
Set-ItemProperty -Path $winlogon -Name DefaultPassword -Value $motDePasse
Remove-ItemProperty -Path $winlogon -Name AutoLogonCount -ErrorAction SilentlyContinue
$personnalisation = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization'
New-Item -Path $personnalisation -Force | Out-Null
Set-ItemProperty -Path $personnalisation -Name NoLockScreen -Value 1 -Type DWord

# ── 3 et 4. Programmes, réglages, secret et service local ───────────────────
$sidPublic = (Get-LocalUser -Name $Compte).SID.Value
Etape "Programmes dans $programmes, réglages dans $donnees"
if ($ici.TrimEnd('\') -ieq $programmes) { throw "Lancez l'installation depuis le dossier livré, pas depuis $programmes." }
# Une installation se fait toujours à neuf. Un ancien dossier de données est effacé, secret compris :
# le poste doit alors être inscrit de nouveau, avec un code délivré par l'administration du SIGB.
Stop-ScheduledTask -TaskName 'QuadriKiosque-Service' -ErrorAction SilentlyContinue
Import-Module (Join-Path $ici 'commun-poste.psm1') -Force
# Une ancienne réservation du port au profit du public lui permettrait de se faire passer pour le
# service : elle est retirée avant toute création.
Etape "Réservations du port $(Get-PortService) retirées"
Clear-ReservationsPort
# Le public peut créer un dossier dans ProgramData : la suppression ne suit aucune jonction et
# refuse un dossier qui n'appartient ni au système ni aux administrateurs.
if (Test-Path -LiteralPath $donnees) {
    Write-Warning "Ancien dossier $donnees effacé : inscrivez de nouveau ce poste depuis le gestionnaire d'EPN."
    Remove-DossierSansSuivreLiens -Chemin $donnees
}
if (Test-Path -LiteralPath $programmes) { Remove-DossierSansSuivreLiens -Chemin $programmes }
$service = Join-Path $donnees 'service'
# Chaque dossier naît avec ses droits, sans hériter de ceux du parent, puis on vérifie qu'il est vide
# et aux administrateurs. Programmes et réglages : lus par le public, écrits par le système et les
# administrateurs seuls. Dossier du service, où vit le secret : fermé au public.
New-DossierProtege -Chemin $programmes -Regles (Get-ReglesDossier -Nature programmes -SidPublic $sidPublic)
New-DossierProtege -Chemin $donnees -Regles (Get-ReglesDossier -Nature reglages -SidPublic $sidPublic)
New-DossierProtege -Chemin $service -Regles (Get-ReglesDossier -Nature service -SidPublic $sidPublic)
# Chaque fichier est écrit sous un nom temporaire neuf puis renommé : aucun chemin existant n'est ouvert.
foreach ($fichier in @('commun-poste.psm1', 'service-poste.ps1', 'actions-session.ps1', 'session-kiosque.ps1',
                       'verrous-session.ps1', 'reinscrire-poste.ps1', 'desinstaller-poste.ps1')) {
    $ecrit = Write-FichierNeuf -Dossier $programmes -Nom $fichier -Octets ([System.IO.File]::ReadAllBytes((Join-Path $ici $fichier)))
    Set-ProprietaireAdministrateurs -Chemin $ecrit
}
$fichierConf = Write-FichierNeuf -Dossier $donnees -Nom 'kiosk.conf' -Octets (ConvertTo-OctetsTexte @(
    '# Poste public QuadriKiosk : réglages lus par le service local et la session du public.'
    "KIOSK_SERVER=$Serveur"
    "KIOSK_EDGE=$Edge"
    "KIOSK_SOFFICE=$LibreOffice"
    "KIOSK_COMPTE=$Compte"
    "KIOSK_COMPTE_SID=$sidPublic"
))
Set-ProprietaireAdministrateurs -Chemin $fichierConf

Etape 'Service local sous le compte système'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $programmes 'service-poste.ps1') + '"'
if ($ProfilNeuf) { $arguments += ' -ProfilNeuf' }
$reglagesTache = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName 'QuadriKiosque-Service' -Force -Description 'Service local du poste public QuadriKiosk' `
    -Action (New-ScheduledTaskAction -Execute $powershell -Argument $arguments) `
    -Trigger (New-ScheduledTaskTrigger -AtStartup) `
    -Principal (New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -RunLevel Highest) -Settings $reglagesTache | Out-Null

Etape 'Actions de la session du public'
# Une tâche par action, sous le compte du public, dans sa session ouverte : le service les démarre.
$principalPublic = New-ScheduledTaskPrincipal -UserId "$env:COMPUTERNAME\$Compte" -LogonType Interactive -RunLevel Limited
$reglagesAction = New-ScheduledTaskSettingsSet -MultipleInstances Parallel -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
foreach ($action in (Get-ActionsSession)) {
    $argumentsAction = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' +
        (Join-Path $programmes 'actions-session.ps1') + '" -Action ' + $action
    Register-ScheduledTask -TaskName (Get-NomTacheAction $action) -Force -Description "Poste public : $action" `
        -Action (New-ScheduledTaskAction -Execute $powershell -Argument $argumentsAction) `
        -Principal $principalPublic -Settings $reglagesAction | Out-Null
}

# Lanceur de shell : activé quand l'édition l'offre ; verrous-session.ps1 l'emploie dès qu'il est actif.
try {
    $fonction = Get-WindowsOptionalFeature -Online -FeatureName 'Client-EmbeddedShellLauncher' -ErrorAction Stop
    if ($fonction -and $fonction.State -ne 'Enabled') {
        Etape 'Lanceur de shell de Windows (Shell Launcher)'
        Enable-WindowsOptionalFeature -Online -FeatureName 'Client-EmbeddedShellLauncher' -NoRestart -All | Out-Null
    }
} catch {
    Etape 'Lanceur de shell absent de cette édition : bureau posé dans la ruche du public, clé fermée en écriture'
}

# ── 5. Stratégies d'Edge ─────────────────────────────────────────────────────
Etape "Stratégies de Microsoft Edge"
$politique = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'
# La collectivité peut avoir posé ses propres stratégies d'Edge : la première installation
# les copie sous HKLM:\SOFTWARE\QuadriKiosque, que seuls le système et les administrateurs
# modifient, et la désinstallation les restaure. Une réinstallation garde la copie d'origine ;
# la valeur EdgeAvant retient s'il existait des stratégies (1) ou aucune (0).
$cleKiosque = 'HKLM:\SOFTWARE\QuadriKiosque'
if (-not (Test-Path $cleKiosque)) { New-Item -Path $cleKiosque -Force | Out-Null }
if ($null -eq (Get-ItemProperty -Path $cleKiosque -Name EdgeAvant -ErrorAction SilentlyContinue)) {
    if (Test-Path $politique) {
        & reg.exe copy 'HKLM\SOFTWARE\Policies\Microsoft\Edge' 'HKLM\SOFTWARE\QuadriKiosque\StrategiesEdgeAvant' /s /f | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Copie des stratégies d'Edge existantes impossible : installation arrêtée." }
        New-ItemProperty -Path $cleKiosque -Name EdgeAvant -Value 1 -PropertyType DWord -Force | Out-Null
    } else {
        New-ItemProperty -Path $cleKiosque -Name EdgeAvant -Value 0 -PropertyType DWord -Force | Out-Null
    }
}
New-Item -Path $politique -Force | Out-Null
$dword = @{
    'DeveloperToolsAvailability' = 2; 'PasswordManagerEnabled' = 0; 'AutofillAddressEnabled' = 0
    'AutofillCreditCardEnabled' = 0; 'BrowserSignin' = 0; 'SyncDisabled' = 1; 'BrowserAddProfileEnabled' = 0
    'BrowserGuestModeEnabled' = 0; 'InPrivateModeAvailability' = 1; 'HideFirstRunExperience' = 1
    'DefaultBrowserSettingEnabled' = 0; 'MetricsReportingEnabled' = 0; 'PromptForDownloadLocation' = 1
    'EdgeShoppingAssistantEnabled' = 0; 'HubsSidebarEnabled' = 0; 'StartupBoostEnabled' = 0
    'BackgroundModeEnabled' = 0; 'TranslateEnabled' = 0
}
foreach ($nom in $dword.Keys) { New-ItemProperty -Path $politique -Name $nom -Value $dword[$nom] -PropertyType DWord -Force | Out-Null }
function Liste([string]$Nom, [string[]]$Valeurs) {
    $cle = Join-Path $politique $Nom
    if (Test-Path $cle) { Remove-Item $cle -Recurse -Force }
    New-Item -Path $cle -Force | Out-Null
    for ($i = 0; $i -lt $Valeurs.Count; $i++) { New-ItemProperty -Path $cle -Name ([string]($i + 1)) -Value $Valeurs[$i] -PropertyType String -Force | Out-Null }
}
Liste 'URLBlocklist' @('file://*', 'edge://*', 'about:flags', 'view-source:*', 'chrome://*')
Liste 'URLAllowlist' @('edge://downloads', 'edge://print')
Liste 'ExtensionInstallBlocklist' @('*')
# L'écran du poste, servi en https, appelle le service local : l'accès au réseau privé lui est ouvert.
Liste 'InsecurePrivateNetworkRequestsAllowedForUrls' @($Serveur)

# ── Stratégies de LibreOffice ────────────────────────────────────────────────
# Les macros donneraient au public un moyen d'exécuter du code : sécurité au plus haut, réglage figé.
Etape 'Stratégies de LibreOffice'
$macros = 'HKLM:\SOFTWARE\Policies\LibreOffice\org.openoffice.Office.Common\Security\Scripting'
foreach ($reglage in @(@('MacroSecurityLevel', '3'), @('DisableMacrosExecution', 'true'))) {
    $cle = Join-Path $macros $reglage[0]
    New-Item -Path $cle -Force | Out-Null
    New-ItemProperty -Path $cle -Name 'Value' -Value $reglage[1] -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $cle -Name 'Final' -Value 1 -PropertyType DWord -Force | Out-Null
}

# ── Verrous de session, posés par le système à chaque ouverture ──────────────
Etape 'Tâche planifiée des verrous de session'
$action = New-ScheduledTaskAction -Execute $powershell -Argument ('-NoProfile -ExecutionPolicy Bypass -File "' +
    (Join-Path $programmes 'verrous-session.ps1') + '" -Compte "' + $Compte + '"')
$declencheur = New-ScheduledTaskTrigger -AtLogOn -User "$env:COMPUTERNAME\$Compte"
$principal = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -RunLevel Highest
Register-ScheduledTask -TaskName 'QuadriKiosque-Verrous' -Action $action -Trigger $declencheur -Principal $principal `
    -Description 'Verrous du poste public QuadriKiosk' -Force | Out-Null
Start-ScheduledTask -TaskName 'QuadriKiosque-Service'

Write-Host ''
Write-Host "Poste installé. Au redémarrage, la session « $Compte » s'ouvre seule ; à la première ouverture,"
Write-Host "elle se ferme une fois pour poser ses verrous, puis l'écran du poste demande son code d'enrôlement."
Write-Host "Pour retirer l'installation : $programmes\desinstaller-poste.ps1"
