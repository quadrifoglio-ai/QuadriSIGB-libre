<#
.SYNOPSIS
    Pose les verrous du compte du poste public. Exécuté par le système à chaque ouverture de sa session.

.DESCRIPTION
    Une tâche planifiée l'exécute sous le compte SYSTÈME à chaque ouverture de session du compte du
    poste public, dont la ruche est alors chargée.

    Bureau du public. Quand l'édition de Windows offre le lanceur de shell (Shell Launcher, éditions
    Entreprise et Éducation), le script y inscrit session-kiosque.ps1 pour le seul compte du public :
    ce réglage vit hors de la ruche du public, qui ne peut pas l'atteindre. Sinon, il pose le shell
    de remplacement dans la clé Winlogon de la ruche du public, puis ferme cette clé en écriture :
    le public la lit, ne la modifie pas, n'en réécrit pas les droits, car elle appartient au groupe
    des administrateurs.

    Verrous. Le gestionnaire des tâches, l'invite de commandes, l'éditeur du registre, la boîte
    Exécuter, le panneau de configuration, le verrouillage et le changement de mot de passe sont
    retirés ; leurs clés sont fermées en écriture de la même manière. L'écran de veille est coupé.

    À la première ouverture d'un profil neuf, l'Explorateur a déjà démarré avant la pose du shell de
    remplacement : le script ferme alors la session, que l'ouverture automatique rouvre aussitôt
    avec le bureau du poste public. Avec le lanceur de shell, ce détour n'a lieu qu'une fois, à la
    première ouverture qui suit l'installation.
#>
param(
    [Parameter(Mandatory = $true)][string]$Compte,
    [string]$Dossier = (Join-Path $env:ProgramFiles 'QuadriKiosque')
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $Dossier 'commun-poste.psm1') -Force

$sid = (New-Object System.Security.Principal.NTAccount($Compte)).Translate([System.Security.Principal.SecurityIdentifier]).Value
$racine = "Registry::HKEY_USERS\$sid"
if (-not (Test-Path -LiteralPath $racine)) { exit 0 }   # session non ouverte : rien à faire

function Poser([string]$Cle, [string]$Nom, $Valeur, [string]$Genre = 'DWord') {
    $chemin = Join-Path $racine $Cle
    if (-not (Test-Path -LiteralPath $chemin)) { New-Item -Path $chemin -Force | Out-Null }
    New-ItemProperty -LiteralPath $chemin -Name $Nom -Value $Valeur -PropertyType $Genre -Force | Out-Null
}

$bureau = 'powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + (Join-Path $Dossier 'session-kiosque.ps1') + '"'

# ── Bureau du public : lanceur de shell si l'édition l'offre ─────────────────
$lanceur = $false
try {
    $classe = Get-CimClass -Namespace 'root\standardcimv2\embedded' -ClassName 'WESL_UserSetting' -ErrorAction Stop
    if ($classe) {
        Invoke-CimMethod -Namespace 'root\standardcimv2\embedded' -ClassName 'WESL_UserSetting' -MethodName 'SetCustomShell' `
            -Arguments @{ Sid = $sid; Shell = $bureau; DefaultAction = [int32]0 } | Out-Null   # 0 : relancer le bureau
        Invoke-CimMethod -Namespace 'root\standardcimv2\embedded' -ClassName 'WESL_UserSetting' -MethodName 'SetEnabled' `
            -Arguments @{ Enabled = $true } | Out-Null
        $lanceur = $true
    }
} catch { $lanceur = $false }

$cleWinlogon = 'Software\Microsoft\Windows NT\CurrentVersion\Winlogon'
if (-not $lanceur) { Poser $cleWinlogon 'Shell' $bureau 'String' }

# ── Verrous de la session ────────────────────────────────────────────────────
$systeme = 'Software\Microsoft\Windows\CurrentVersion\Policies\System'
Poser $systeme 'DisableTaskMgr' 1
Poser $systeme 'DisableLockWorkstation' 1
Poser $systeme 'DisableChangePassword' 1
Poser $systeme 'DisableRegistryTools' 1
$explorateur = 'Software\Microsoft\Windows\CurrentVersion\Policies\Explorer'
Poser $explorateur 'NoRun' 1
Poser $explorateur 'NoControlPanel' 1
Poser $explorateur 'NoViewContextMenu' 1
Poser $explorateur 'NoWinKeys' 1
Poser 'Software\Policies\Microsoft\Windows\System' 'DisableCMD' 2
Poser 'Control Panel\Desktop' 'ScreenSaveActive' '0' 'String'

# Clés fermées en écriture au public : il ne peut ni rendre l'Explorateur à sa session, ni lever un verrou.
$regles = Get-ReglesCle -SidPublic $sid
foreach ($cle in (Get-ClesVerrouillees)) {
    $chemin = Join-Path $racine $cle
    if (-not (Test-Path -LiteralPath $chemin)) { New-Item -Path $chemin -Force | Out-Null }
    Set-DroitsCle -Chemin $chemin -Regles $regles
}

# L'Explorateur ne tourne jamais dans la session du public. S'il tourne, c'est que le bureau de
# remplacement vient d'être posé (profil neuf, ou lanceur de shell réglé à l'instant) : on ferme
# la session, que l'ouverture automatique rouvre avec le bureau du poste public.
$session = (Get-CimInstance -ClassName Win32_Process -Filter "Name='explorer.exe'" |
    Where-Object { (Invoke-CimMethod -InputObject $_ -MethodName GetOwnerSid).Sid -eq $sid } |
    Select-Object -First 1).SessionId
if ($null -ne $session) { & logoff.exe $session }
