<#
.SYNOPSIS
    Retire le poste public QuadriKiosk d'un ordinateur Windows.

.DESCRIPTION
    À lancer en administrateur, depuis une session du personnel : la session du public doit être
    fermée. Coupe l'ouverture automatique, arrête le service local, retire les tâches du poste, le
    lanceur de shell du compte du public, les stratégies d'Edge et de LibreOffice, les réglages, le
    secret et les programmes. Le profil du public est supprimé : sa ruche porte un bureau de
    remplacement et des clés fermées que lui-même ne peut plus rouvrir. Le compte est gardé, sauf
    demande contraire.

.PARAMETER SupprimerCompte
    Supprime aussi le compte local du public.
#>
[CmdletBinding()]
param(
    [string]$Compte = 'PostePublic',
    [switch]$SupprimerCompte
)
$ErrorActionPreference = 'Stop'
$identite = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $identite.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Lancez ce script dans une fenêtre PowerShell ouverte en administrateur.'
}

# La ruche du public doit être fermée pour que son profil se supprime : on le vérifie avant tout retrait.
$public = Get-LocalUser -Name $Compte -ErrorAction SilentlyContinue
if ($public) {
    $ouvert = Get-CimInstance -ClassName Win32_UserProfile -Filter "SID='$($public.SID.Value)'" -ErrorAction SilentlyContinue
    if ($ouvert -and $ouvert.Loaded) { throw "La session « $Compte » est ouverte : fermez-la, puis relancez ce script." }
}

$winlogon = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
Set-ItemProperty -Path $winlogon -Name AutoAdminLogon -Value '0'
Remove-ItemProperty -Path $winlogon -Name DefaultPassword -ErrorAction SilentlyContinue
Stop-ScheduledTask -TaskName 'QuadriKiosque-Service' -ErrorAction SilentlyContinue
Get-ScheduledTask -TaskName 'QuadriKiosque-*' -ErrorAction SilentlyContinue |
    Unregister-ScheduledTask -Confirm:$false -ErrorAction SilentlyContinue
# Module chargé en mémoire avant tout retrait : les programmes, dont il fait partie, partent en dernier.
Import-Module (Join-Path $PSScriptRoot 'commun-poste.psm1') -Force
Clear-ReservationsPort
Remove-Item -Path 'HKLM:\SOFTWARE\Policies\LibreOffice\org.openoffice.Office.Common\Security\Scripting' -Recurse -Force -ErrorAction SilentlyContinue
# Stratégies d'Edge : on retire celles du poste, puis on restaure celles de la collectivité,
# copiées par l'installeur sous HKLM:\SOFTWARE\QuadriKiosque. La clé d'Edge n'est effacée que
# si elle reste vide.
$politique = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'
$cleKiosque = 'HKLM:\SOFTWARE\QuadriKiosque'
$copieEdge = Join-Path $cleKiosque 'StrategiesEdgeAvant'
if (Test-Path $politique) {
    foreach ($nom in @('DeveloperToolsAvailability', 'PasswordManagerEnabled', 'AutofillAddressEnabled',
            'AutofillCreditCardEnabled', 'BrowserSignin', 'SyncDisabled', 'BrowserAddProfileEnabled',
            'BrowserGuestModeEnabled', 'InPrivateModeAvailability', 'HideFirstRunExperience',
            'DefaultBrowserSettingEnabled', 'MetricsReportingEnabled', 'PromptForDownloadLocation',
            'EdgeShoppingAssistantEnabled', 'HubsSidebarEnabled', 'StartupBoostEnabled',
            'BackgroundModeEnabled', 'TranslateEnabled')) {
        Remove-ItemProperty -Path $politique -Name $nom -ErrorAction SilentlyContinue
    }
    foreach ($liste in @('URLBlocklist', 'URLAllowlist', 'ExtensionInstallBlocklist',
            'InsecurePrivateNetworkRequestsAllowedForUrls')) {
        Remove-Item -Path (Join-Path $politique $liste) -Recurse -Force -ErrorAction SilentlyContinue
    }
}
if (Test-Path $copieEdge) {
    & reg.exe copy 'HKLM\SOFTWARE\QuadriKiosque\StrategiesEdgeAvant' 'HKLM\SOFTWARE\Policies\Microsoft\Edge' /s /f | Out-Null
    # La copie reste en place tant que la restauration n'a pas réussi : on peut relancer le script.
    if ($LASTEXITCODE -ne 0) { throw "Restauration des stratégies d'Edge d'origine impossible : désinstallation arrêtée, copie conservée sous $copieEdge." }
}
if ((Test-Path $politique) -and -not (Get-ChildItem -Path $politique) -and
        -not (Get-Item -Path $politique).Property) {
    Remove-Item -Path $politique -Force
}
Remove-Item -Path $cleKiosque -Recurse -Force -ErrorAction SilentlyContinue
Remove-ItemProperty -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization' -Name NoLockScreen -ErrorAction SilentlyContinue
# Aucune jonction suivie : un lien posé dans ces dossiers est retiré, sa cible reste intacte.
$donnees = Join-Path $env:ProgramData 'QuadriKiosque'
if (Test-Path -LiteralPath $donnees) { Remove-DossierSansSuivreLiens -Chemin $donnees }

if (Get-LocalUser -Name $Compte -ErrorAction SilentlyContinue) {
    $sid = (Get-LocalUser -Name $Compte).SID.Value
    try {
        Invoke-CimMethod -Namespace 'root\standardcimv2\embedded' -ClassName 'WESL_UserSetting' -MethodName 'RemoveCustomShell' `
            -Arguments @{ Sid = $sid } -ErrorAction Stop | Out-Null
    } catch { }   # lanceur de shell absent de cette édition
    $profil = Get-CimInstance -ClassName Win32_UserProfile -Filter "SID='$sid'" -ErrorAction SilentlyContinue
    if ($profil) { $profil | Remove-CimInstance }
    if ($SupprimerCompte) { Remove-LocalUser -Name $Compte }
}
# Les programmes en dernier : ce script peut en faire partie.
$programmes = Join-Path $env:ProgramFiles 'QuadriKiosque'
if (Test-Path -LiteralPath $programmes) { Remove-DossierSansSuivreLiens -Chemin $programmes }
Write-Host 'Poste public retiré. Redémarrez pour revenir à une ouverture de session ordinaire.'
