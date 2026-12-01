<#
.SYNOPSIS
    Règles communes du poste public Windows : droits des dossiers et des clés, actions de session.

.DESCRIPTION
    L'installation, le service local, les verrous et l'épreuve lisent ces règles ici, et nulle part
    ailleurs. Le compte du public lit les programmes et les réglages ; il n'écrit ni les uns ni les
    autres et n'ouvre pas le dossier du secret. Compatible Windows PowerShell 5.1 et PowerShell 7.
#>

$script:SidSysteme = 'S-1-5-18'
$script:SidAdministrateurs = 'S-1-5-32-544'

# Actions que l'écran du poste demande au service local. Chacune s'exécute dans la session du
# public par une tâche planifiée à son nom : le service, qui tourne sous le compte système, ne lance
# rien lui-même dans la session du lecteur.
$script:Actions = @('writer', 'calc', 'impress', 'internet', 'fin-session')

function Get-ActionsSession { return $script:Actions }

function Get-NomTacheAction([string]$Action) {
    if ($script:Actions -notcontains $Action) { throw "Action inconnue : $Action" }
    return "QuadriKiosque-Action-$Action"
}

function Get-ReglesDossier {
    <#
        Droits d'un dossier du poste. Nature :
          programmes : scripts, lus et exécutés par le public ;
          reglages   : kiosk.conf, lu par le public, jamais écrit ;
          service    : secret du poste et journal du service, fermé au public.
        Rend des objets { Sid ; Droits }. Le système et les administrateurs gardent le contrôle total.
    #>
    param(
        [Parameter(Mandatory = $true)][ValidateSet('programmes', 'reglages', 'service')][string]$Nature,
        [Parameter(Mandatory = $true)][string]$SidPublic
    )
    $regles = @(
        [pscustomobject]@{ Sid = $script:SidSysteme; Droits = 'FullControl' },
        [pscustomobject]@{ Sid = $script:SidAdministrateurs; Droits = 'FullControl' }
    )
    if ($Nature -ne 'service') {
        $regles += [pscustomobject]@{ Sid = $SidPublic; Droits = 'ReadAndExecute' }
    }
    return $regles
}

function Get-ReglesCle {
    <# Droits d'une clé de la ruche du public que le système verrouille : lecture seule pour lui. #>
    param([Parameter(Mandatory = $true)][string]$SidPublic)
    return @(
        [pscustomobject]@{ Sid = $script:SidSysteme; Droits = 'FullControl' },
        [pscustomobject]@{ Sid = $script:SidAdministrateurs; Droits = 'FullControl' },
        [pscustomobject]@{ Sid = $SidPublic; Droits = 'ReadKey' }
    )
}

function Get-ClesVerrouillees {
    <# Clés de la ruche du public posées par le système, puis fermées en écriture au public. #>
    return @(
        'Software\Microsoft\Windows NT\CurrentVersion\Winlogon',
        'Software\Microsoft\Windows\CurrentVersion\Policies\System',
        'Software\Microsoft\Windows\CurrentVersion\Policies\Explorer',
        'Software\Policies\Microsoft\Windows\System'
    )
}

function New-AclDossier {
    <# Descripteur d'un dossier du poste : héritage coupé, propriétaire les administrateurs, règles données. #>
    param([object[]]$Regles)
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner((New-Object System.Security.Principal.SecurityIdentifier($script:SidAdministrateurs)))
    $heritage = [System.Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    foreach ($regle in $Regles) {
        $sid = New-Object System.Security.Principal.SecurityIdentifier($regle.Sid)
        $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($sid, $regle.Droits, $heritage,
            [System.Security.AccessControl.PropagationFlags]::None, 'Allow')))
    }
    return $acl
}

function Set-DroitsDossier {
    <# Applique les règles à un dossier : héritage coupé, propriétaire les administrateurs. #>
    param([string]$Chemin, [object[]]$Regles)
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner((New-Object System.Security.Principal.SecurityIdentifier($script:SidAdministrateurs)))
    $heritage = [System.Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    foreach ($regle in $Regles) {
        $sid = New-Object System.Security.Principal.SecurityIdentifier($regle.Sid)
        $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($sid, $regle.Droits, $heritage,
            [System.Security.AccessControl.PropagationFlags]::None, 'Allow')))
    }
    Set-Acl -LiteralPath $Chemin -AclObject $acl
}

function Set-ProprietaireAdministrateurs {
    <# Fichier neuf, créé dans un dossier aux droits posés : il en hérite, propriétaire les administrateurs. #>
    param([string]$Chemin)
    $acl = Get-Acl -LiteralPath $Chemin
    $acl.SetOwner((New-Object System.Security.Principal.SecurityIdentifier($script:SidAdministrateurs)))
    Set-Acl -LiteralPath $Chemin -AclObject $acl
}

function Test-ComptePublic {
    <#
        Le compte du public nommé dans kiosk.conf (KIOSK_COMPTE) a toujours le SID que l'installation
        a enregistré (KIOSK_COMPTE_SID). Un compte supprimé puis recréé sous le même nom en diffère.
        Resoudre : bloc qui rend le SID d'un nom de compte.
    #>
    param([hashtable]$Reglages, [scriptblock]$Resoudre)
    $nom = $Reglages['KIOSK_COMPTE']; $attendu = $Reglages['KIOSK_COMPTE_SID']
    if (-not $nom -or -not $attendu) { return $false }
    try { $sid = & $Resoudre $nom } catch { return $false }
    return ([string]$sid) -ceq $attendu
}

function Set-DroitsCle {
    <#
        Ferme une clé de registre en écriture au public. Le propriétaire devient le groupe des
        administrateurs : propriétaire, le public pourrait réécrire lui-même les droits de la clé.
    #>
    param([string]$Chemin, [object[]]$Regles)
    $acl = New-Object System.Security.AccessControl.RegistrySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner((New-Object System.Security.Principal.SecurityIdentifier($script:SidAdministrateurs)))
    foreach ($regle in $Regles) {
        $sid = New-Object System.Security.Principal.SecurityIdentifier($regle.Sid)
        $acl.AddAccessRule((New-Object System.Security.AccessControl.RegistryAccessRule($sid, $regle.Droits,
            [System.Security.AccessControl.InheritanceFlags]::ContainerInherit,
            [System.Security.AccessControl.PropagationFlags]::None, 'Allow')))
    }
    Set-Acl -LiteralPath $Chemin -AclObject $acl
}

function Read-ConfPoste([string]$Chemin) {
    $valeurs = @{}
    foreach ($ligne in (Get-Content -LiteralPath $Chemin -Encoding UTF8)) {
        if ($ligne -match '^\s*#' -or $ligne -notmatch '=') { continue }
        $morceaux = $ligne.Split('=', 2)
        $valeurs[$morceaux[0].Trim()] = $morceaux[1].Trim()
    }
    return $valeurs
}

$script:PortService = 9876

function Get-PortService { return $script:PortService }

function Test-PointAnalyse([System.IO.FileSystemInfo]$Element) {
    <# Jonction, lien symbolique ou tout autre point d'analyse : on ne descend jamais dedans. #>
    return [bool]($Element.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
}

function Get-ProprietaireSid([string]$Chemin) {
    $acl = Get-Acl -LiteralPath $Chemin
    return $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
}

function Assert-DossierOrdinaire {
    <#
        Le dossier existe, n'est pas un point d'analyse et appartient au système ou aux
        administrateurs. Un dossier que le public aurait créé lui-même, ou une jonction posée à sa
        place, arrête l'installation : on n'y pose ni droits ni fichiers, on n'y efface rien.
        Proprietaire : bloc qui rend le SID du propriétaire d'un chemin (Get-Acl par défaut).
    #>
    param([Parameter(Mandatory = $true)][string]$Chemin, [scriptblock]$Proprietaire = { param($c) Get-ProprietaireSid $c })
    $racine = Get-Item -LiteralPath $Chemin -Force
    if (-not $racine.PSIsContainer) { throw "$Chemin n'est pas un dossier : installation arrêtée." }
    if (Test-PointAnalyse $racine) { throw "$Chemin est une jonction ou un lien : installation arrêtée, rien n'a été effacé." }
    $sid = [string](& $Proprietaire $Chemin)
    if (@($script:SidSysteme, $script:SidAdministrateurs) -notcontains $sid) {
        throw "$Chemin appartient à $sid, ni au système ni aux administrateurs : installation arrêtée, rien n'a été effacé."
    }
}

function Remove-DossierSansSuivreLiens {
    <#
        Efface un dossier du poste sans jamais suivre une jonction ni un lien : le lien lui-même est
        retiré, sa cible reste intacte. Le dossier racine est d'abord contrôlé par
        Assert-DossierOrdinaire. Lancée en administrateur, une suppression qui suivrait un lien posé
        par le public effacerait des fichiers hors du poste.
    #>
    param([Parameter(Mandatory = $true)][string]$Chemin, [scriptblock]$Proprietaire = { param($c) Get-ProprietaireSid $c })
    Assert-DossierOrdinaire -Chemin $Chemin -Proprietaire $Proprietaire
    $pile = New-Object System.Collections.Generic.List[System.IO.DirectoryInfo]
    $pile.Add((New-Object System.IO.DirectoryInfo($Chemin)))
    $ordre = New-Object System.Collections.Generic.List[System.IO.DirectoryInfo]
    while ($pile.Count) {
        $courant = $pile[$pile.Count - 1]; $pile.RemoveAt($pile.Count - 1)
        $ordre.Add($courant)
        foreach ($enfant in $courant.EnumerateFileSystemInfos()) {
            if (Test-PointAnalyse $enfant) {
                # Le lien seul : Delete() non récursif ne parcourt pas la cible.
                if ($enfant -is [System.IO.DirectoryInfo]) { $enfant.Delete($false) } else { $enfant.Delete() }
            } elseif ($enfant -is [System.IO.DirectoryInfo]) {
                $pile.Add($enfant)
            } else {
                $enfant.Attributes = [System.IO.FileAttributes]::Normal
                $enfant.Delete()
            }
        }
    }
    for ($i = $ordre.Count - 1; $i -ge 0; $i--) { $ordre[$i].Delete($false) }
}

function Assert-DossierNeuf {
    <# Dossier tout juste créé : ordinaire, au système ou aux administrateurs, et vide. Sinon arrêt. #>
    param([Parameter(Mandatory = $true)][string]$Chemin, [scriptblock]$Proprietaire = { param($c) Get-ProprietaireSid $c })
    Assert-DossierOrdinaire -Chemin $Chemin -Proprietaire $Proprietaire
    $contenu = @([System.IO.Directory]::EnumerateFileSystemEntries($Chemin))
    if ($contenu.Count) { throw "$Chemin n'est pas vide juste après sa création ($($contenu[0])) : installation arrêtée." }
}

function New-DossierProtege {
    <#
        Crée un dossier du poste avec ses droits dès sa naissance : héritage coupé, propriétaire les
        administrateurs. Aucun instant ne le laisse hériter des droits de ProgramData, où le public
        peut écrire. Le chemin ne doit pas exister ; le dossier créé est contrôlé par
        Assert-DossierNeuf. Hors de Windows (épreuve seulement), le dossier naît sans descripteur.
    #>
    param([Parameter(Mandatory = $true)][string]$Chemin, [Parameter(Mandatory = $true)][object[]]$Regles,
          [scriptblock]$Proprietaire = { param($c) Get-ProprietaireSid $c })
    if (Test-Path -LiteralPath $Chemin) { throw "$Chemin existe déjà : installation arrêtée." }
    $windows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows
    if ($windows) {
        $acl = New-AclDossier -Regles $Regles
        $avecDescripteur = [System.IO.Directory].GetMethod('CreateDirectory',
            [type[]]@([string], [System.Security.AccessControl.DirectorySecurity]))
        if ($avecDescripteur) { [System.IO.Directory]::CreateDirectory($Chemin, $acl) | Out-Null }
        else { [System.IO.FileSystemAclExtensions]::Create((New-Object System.IO.DirectoryInfo($Chemin)), $acl) }
    } else {
        [System.IO.Directory]::CreateDirectory($Chemin) | Out-Null
    }
    Assert-DossierNeuf -Chemin $Chemin -Proprietaire $Proprietaire
}

function Write-FichierNeuf {
    <#
        Écrit un fichier sous un nom temporaire neuf, ouvert en création exclusive, puis le renomme.
        Aucun chemin existant n'est jamais ouvert : un fichier ou un lien déjà présent sous le nom
        final fait échouer le renommage, et l'installation s'arrête.
    #>
    param([Parameter(Mandatory = $true)][string]$Dossier, [Parameter(Mandatory = $true)][string]$Nom,
          [Parameter(Mandatory = $true)][byte[]]$Octets)
    $final = Join-Path $Dossier $Nom
    $temporaire = Join-Path $Dossier ('.' + $Nom + '.' + [guid]::NewGuid().ToString('N') + '.tmp')
    $flux = New-Object System.IO.FileStream($temporaire, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write,
        [System.IO.FileShare]::None)
    try { $flux.Write($Octets, 0, $Octets.Length) } finally { $flux.Dispose() }
    try { [System.IO.File]::Move($temporaire, $final) }
    catch {
        Remove-Item -LiteralPath $temporaire -Force -ErrorAction SilentlyContinue
        throw "$final existe déjà ou ne peut être écrit : installation arrêtée."
    }
    return $final
}

function ConvertTo-OctetsTexte([string[]]$Lignes) {
    <# Texte UTF-8 avec BOM, fins de ligne Windows : la forme que Read-ConfPoste lit. #>
    $encodage = New-Object System.Text.UTF8Encoding($true)
    return [byte[]]($encodage.GetPreamble() + $encodage.GetBytes(($Lignes -join "`r`n") + "`r`n"))
}

function Get-ReservationsPort {
    <#
        Adresses réservées à HTTP.sys sur le port du service, lues dans la sortie de
        « netsh http show urlacl ». La lecture porte sur les adresses elles-mêmes, et non sur les
        libellés, qui changent avec la langue de Windows. Tout hôte compte : 127.0.0.1, localhost,
        + ou *.
    #>
    param([string[]]$Sortie, [int]$Port = $script:PortService)
    $motif = '(https?://[^\s/]+:' + $Port + '(?:/\S*)?)(?=\s|$)'
    return @($Sortie | ForEach-Object { if ($_ -match $motif) { $Matches[1] } } | Select-Object -Unique)
}

function Clear-ReservationsPort {
    <#
        Retire toute réservation du port du service. Une réservation laissée au profit du compte du
        public lui permettrait d'écouter sur ce port et de se faire passer pour le service. Le
        service tourne sous le compte système et n'en a pas besoin. Arrête l'installation si une
        réservation demeure.
        Netsh : bloc qui joue netsh.exe avec les arguments reçus (remplacé dans l'épreuve).
    #>
    param([int]$Port = $script:PortService, [scriptblock]$Netsh = { & netsh.exe @args 2>$null })
    foreach ($url in (Get-ReservationsPort -Sortie @(& $Netsh http show urlacl) -Port $Port)) {
        & $Netsh http delete urlacl "url=$url" | Out-Null
    }
    $restantes = Get-ReservationsPort -Sortie @(& $Netsh http show urlacl) -Port $Port
    if ($restantes.Count) { throw "Réservation du port $Port impossible à retirer : $($restantes -join ', ')" }
}

Export-ModuleMember -Function Get-ActionsSession, Get-NomTacheAction, Get-ReglesDossier, Get-ReglesCle,
    Get-ClesVerrouillees, Set-DroitsDossier, Set-DroitsCle, Set-ProprietaireAdministrateurs, Test-ComptePublic,
    Read-ConfPoste, Get-PortService, Test-PointAnalyse, Get-ProprietaireSid, Assert-DossierOrdinaire,
    Remove-DossierSansSuivreLiens, Get-ReservationsPort, Clear-ReservationsPort, New-AclDossier, Assert-DossierNeuf,
    New-DossierProtege, Write-FichierNeuf, ConvertTo-OctetsTexte
