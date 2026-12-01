<#
.SYNOPSIS
    Épreuve du poste public Windows : syntaxe des scripts, service local joué de bout en bout.

.DESCRIPTION
    Analyse chaque script avec l'analyseur de PowerShell ; vérifie les droits que l'installation
    accorde (le public lit les programmes et les réglages, n'écrit ni les uns ni les autres, n'ouvre
    pas le dossier du secret, lit seulement les clés de sa ruche que le système verrouille) ; puis
    démarre un SIGB de banc et service-poste.ps1 en mode simulation, et interroge le service comme
    le fait l'écran du poste : origine du serveur admise, toute autre refusée, enrôlement unique par
    un code à usage unique, secret jamais rendu, relais borné aux routes du poste, actions
    transmises à la session du public ; enfin joue actions-session.ps1 en simulation.
    Tourne sous Windows PowerShell 5.1 (jouée le 18/11/2026 sur Windows 11 Famille) et sous
    PowerShell 7, sous Windows comme sous Linux :
        pwsh -File epreuve-service.ps1
#>
$ErrorActionPreference = 'Stop'
$dossier = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$echecs = 0
function Verifier([bool]$Condition, [string]$Libelle) {
    if ($Condition) { Write-Host "ok   $Libelle" } else { Write-Host "ÉCHEC $Libelle"; $script:echecs++ }
}

foreach ($script in (Get-ChildItem -LiteralPath $dossier | Where-Object { $_.Extension -in '.ps1', '.psm1' })) {
    $erreurs = $null
    [System.Management.Automation.Language.Parser]::ParseFile($script.FullName, [ref]$null, [ref]$erreurs) | Out-Null
    Verifier ($erreurs.Count -eq 0) "syntaxe de $($script.Name)$(if ($erreurs.Count) { ' : ' + $erreurs[0].Message })"
}

# ── Droits accordés par l'installation ─────────────────────────────────────
Import-Module (Join-Path $dossier 'commun-poste.psm1') -Force
$public = 'S-1-5-21-1111111111-2222222222-3333333333-1001'
$ecriture = 'FullControl|Modify|Write|CreateFiles|AppendData|Delete|ChangePermissions|TakeOwnership|SetValue|CreateSubKey'
foreach ($nature in @('programmes', 'reglages', 'service')) {
    $regles = @(Get-ReglesDossier -Nature $nature -SidPublic $public)
    $siennes = @($regles | Where-Object { $_.Sid -eq $public })
    Verifier (-not ($siennes | Where-Object { $_.Droits -match $ecriture })) "dossier $nature : le public n'y écrit pas"
    Verifier (@($regles | Where-Object { $_.Sid -eq 'S-1-5-18' -and $_.Droits -eq 'FullControl' }).Count -eq 1) "dossier $nature : le système garde la main"
    if ($nature -eq 'service') { Verifier ($siennes.Count -eq 0) 'dossier du secret fermé au public, même en lecture' }
    else { Verifier ($siennes.Count -eq 1 -and $siennes[0].Droits -eq 'ReadAndExecute') "dossier $nature : lu par le public" }
}
$cles = @(Get-ReglesCle -SidPublic $public | Where-Object { $_.Sid -eq $public })
Verifier ($cles.Count -eq 1 -and $cles[0].Droits -eq 'ReadKey') 'clés verrouillées : lecture seule pour le public'
Verifier ((Get-ClesVerrouillees) -contains 'Software\Microsoft\Windows NT\CurrentVersion\Winlogon') 'la clé du bureau de remplacement est verrouillée'
Verifier ((Get-NomTacheAction 'writer') -eq 'QuadriKiosque-Action-writer') 'nom de la tâche d''une action'
$refus = $false; try { Get-NomTacheAction 'cmd' | Out-Null } catch { $refus = $true }
Verifier $refus 'une action inconnue ne désigne aucune tâche'
$installeur = Get-Content -LiteralPath (Join-Path $dossier 'installer-poste.ps1') -Raw
Verifier ($installeur -notmatch 'FileSystemAccessRule\(\$Compte') 'l''installation n''accorde aucun droit direct au compte du public'
Verifier ($installeur -notmatch 'http add urlacl') 'le public ne reçoit plus le port du service'
Verifier ($installeur -match "TaskName 'QuadriKiosque-Service'[\s\S]*?UserId 'S-1-5-18'") 'le service tourne sous le compte système'
$verrous = Get-Content -LiteralPath (Join-Path $dossier 'verrous-session.ps1') -Raw
Verifier ($verrous -match 'Set-DroitsCle' -and $verrous -match 'WESL_UserSetting') 'bureau posé par le lanceur de shell ou dans une clé fermée'
$session = Get-Content -LiteralPath (Join-Path $dossier 'session-kiosque.ps1') -Raw
Verifier ($session -notmatch 'service-poste\.ps1') 'la session du public ne lance plus le service'
$module = Get-Content -LiteralPath (Join-Path $dossier 'commun-poste.psm1') -Raw
Verifier ($installeur -notmatch '\bMove-Item' -and $module -notmatch 'Get-ChildItem') 'aucune reprise d''un ancien secret ni d''anciens droits'
Verifier ($installeur -match 'Remove-DossierSansSuivreLiens -Chemin \$donnees') 'un ancien dossier de données est effacé'
$retrait = Get-Content -LiteralPath (Join-Path $dossier 'desinstaller-poste.ps1') -Raw
foreach ($texte in @(@('installation', $installeur), @('retrait', $retrait))) {
    Verifier ($texte[1] -notmatch 'Remove-Item[^\r\n]*-Recurse[^\r\n]*Quadri|Remove-Item -LiteralPath \$(donnees|programmes)') "$($texte[0]) : aucune suppression récursive qui suivrait une jonction"
    Verifier ($texte[1] -match 'Clear-ReservationsPort') "$($texte[0]) : les réservations du port du service sont retirées"
}
foreach ($nom in @('programmes', 'donnees', 'service')) {
    Verifier ($installeur -match "New-DossierProtege -Chemin \`$$nom ") "dossier $nom créé avec ses droits, sans hériter du parent"
}
Verifier ($installeur -notmatch 'New-Item -ItemType Directory' -and $installeur -notmatch 'Set-DroitsDossier') 'aucun dossier créé puis protégé après coup'
Verifier ($installeur -notmatch 'Copy-Item' -and $installeur -notmatch 'Set-Content') 'aucun fichier écrit en ouvrant un chemin existant'
Verifier ($installeur.IndexOf('Clear-ReservationsPort') -lt $installeur.IndexOf('New-DossierProtege')) 'réservations du port retirées avant toute création'

# Dossier neuf : vide et aux administrateurs, sinon arrêt ; fichiers écrits sous un nom neuf puis renommés.
$banc = Join-Path ([IO.Path]::GetTempPath()) ("epreuve-creation-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $banc | Out-Null
$admins = { param($c) 'S-1-5-32-544' }
$neuf = Join-Path $banc 'donnees'
New-DossierProtege -Chemin $neuf -Regles (Get-ReglesDossier -Nature reglages -SidPublic $public) -Proprietaire $admins
Verifier (Test-Path -LiteralPath $neuf) 'dossier protégé créé'
$refus = $false; try { New-DossierProtege -Chemin $neuf -Regles @() -Proprietaire $admins } catch { $refus = $true }
Verifier $refus 'dossier déjà présent : la création refuse de le reprendre'
$refus = $false; try { New-DossierProtege -Chemin (Join-Path $banc 'autre') -Regles @() -Proprietaire { param($c) $public } } catch { $refus = $true }
Verifier $refus 'dossier né au public : arrêt'
'piege' | Set-Content -LiteralPath (Join-Path $neuf 'depose.txt')
$refus = $false; try { Assert-DossierNeuf -Chemin $neuf -Proprietaire $admins } catch { $refus = $true }
Verifier $refus 'fichier déposé dans un dossier neuf : arrêt'
Remove-Item -LiteralPath (Join-Path $neuf 'depose.txt')
$ecrit = Write-FichierNeuf -Dossier $neuf -Nom 'kiosk.conf' -Octets (ConvertTo-OctetsTexte @('# essai', 'KIOSK_SERVER=https://sigb.example.org'))
$lu = Read-ConfPoste $ecrit
Verifier ($lu['KIOSK_SERVER'] -eq 'https://sigb.example.org') 'kiosk.conf écrit par renommage et relu'
Verifier (@(Get-ChildItem -LiteralPath $neuf -Force | Where-Object { $_.Name -like '*.tmp' }).Count -eq 0) 'aucun fichier temporaire ne reste'
$cible = Join-Path $banc 'cible.txt'; 'intact' | Set-Content -LiteralPath $cible
Remove-Item -LiteralPath $ecrit
New-Item -ItemType SymbolicLink -Path $ecrit -Target $cible | Out-Null
$refus = $false; try { Write-FichierNeuf -Dossier $neuf -Nom 'kiosk.conf' -Octets ([byte[]](65, 66)) | Out-Null } catch { $refus = $true }
Verifier ($refus -and (Get-Content -LiteralPath $cible) -eq 'intact') 'lien posé sous le nom final : arrêt, cible intacte'
Verifier (@(Get-ChildItem -LiteralPath $neuf -Force | Where-Object { $_.Name -like '*.tmp' }).Count -eq 0) 'temporaire retiré après un refus'
Remove-Item -LiteralPath $banc -Recurse -Force

# Suppression sans suivre les liens, jouée sur un arbre de banc.
$arbre = Join-Path ([IO.Path]::GetTempPath()) ("epreuve-liens-" + [guid]::NewGuid().ToString('N'))
$dehors = Join-Path $arbre 'dehors'; $poste = Join-Path $arbre 'poste'
New-Item -ItemType Directory -Path $dehors, (Join-Path $poste 'service/profond') -Force | Out-Null
'precieux' | Set-Content -LiteralPath (Join-Path $dehors 'precieux.txt')
'x' | Set-Content -LiteralPath (Join-Path $poste 'service/profond/journal.txt')
New-Item -ItemType SymbolicLink -Path (Join-Path $poste 'service/lien-dossier') -Target $dehors | Out-Null
New-Item -ItemType SymbolicLink -Path (Join-Path $poste 'lien-fichier.txt') -Target (Join-Path $dehors 'precieux.txt') | Out-Null
$admins = { param($c) 'S-1-5-32-544' }
Verifier (Test-PointAnalyse (Get-Item -LiteralPath (Join-Path $poste 'service/lien-dossier') -Force)) 'un lien est reconnu comme point d''analyse'
Remove-DossierSansSuivreLiens -Chemin $poste -Proprietaire $admins
Verifier (-not (Test-Path -LiteralPath $poste)) 'dossier du poste effacé, liens compris'
Verifier ((Test-Path -LiteralPath (Join-Path $dehors 'precieux.txt')) -and (Get-Content -LiteralPath (Join-Path $dehors 'precieux.txt')) -eq 'precieux') 'la cible d''un lien posé dans le dossier reste intacte'
New-Item -ItemType SymbolicLink -Path $poste -Target $dehors | Out-Null
$refus = $false; try { Remove-DossierSansSuivreLiens -Chemin $poste -Proprietaire $admins } catch { $refus = $true }
Verifier ($refus -and (Test-Path -LiteralPath (Join-Path $dehors 'precieux.txt'))) 'dossier remplacé par une jonction : refusé, cible intacte'
# Windows PowerShell 5.1 ne sait pas retirer un lien de dossier par Remove-Item : on retire le lien lui-même.
(Get-Item -LiteralPath $poste -Force).Delete()
New-Item -ItemType Directory -Path $poste | Out-Null
'y' | Set-Content -LiteralPath (Join-Path $poste 'a.txt')
$refus = $false; try { Remove-DossierSansSuivreLiens -Chemin $poste -Proprietaire { param($c) $public } } catch { $refus = $true }
Verifier ($refus -and (Test-Path -LiteralPath (Join-Path $poste 'a.txt'))) 'dossier créé par le public : refusé, rien effacé'
$refus = $false; try { Assert-DossierOrdinaire -Chemin $poste -Proprietaire { param($c) 'S-1-5-18' } } catch { $refus = $true }
Verifier (-not $refus) 'dossier du système admis'
Remove-Item -LiteralPath $arbre -Recurse -Force

# Réservations du port : lues sur les adresses, quelle que soit la langue, toutes retirées.
$sortieNetsh = @('', 'Réservations d''URL :', '----------------------', '',
    '    URL réservée            : http://+:80/Temporary_Listen_Addresses/',
    '        Utilisateur : \Tout le monde', '',
    '    URL réservée            : http://127.0.0.1:9876/',
    '        Utilisateur : POSTE\PostePublic', '            SDDL : D:(A;;GX;;;S-1-5-21-1-2-3-1001)',
    '    Reserved URL            : http://+:9876/kiosque/',
    '    URL réservée            : http://127.0.0.1:98765/')
$lues = Get-ReservationsPort -Sortie $sortieNetsh -Port 9876
Verifier ($lues.Count -eq 2 -and $lues -contains 'http://127.0.0.1:9876/' -and $lues -contains 'http://+:9876/kiosque/') 'réservations du port 9876 lues, et elles seules'
$script:reserve = [System.Collections.Generic.List[string]]$sortieNetsh
$script:supprimees = @()
$fauxNetsh = { if ($args[1] -eq 'show') { $script:reserve } else { $u = ($args[3] -replace '^url=', ''); $script:supprimees += $u; [void]$script:reserve.RemoveAll([Predicate[string]]{ param($l) $l -match [regex]::Escape($u) + '$' }) } }
Clear-ReservationsPort -Port 9876 -Netsh $fauxNetsh
Verifier ($script:supprimees.Count -eq 2 -and (Get-ReservationsPort -Sortie $script:reserve -Port 9876).Count -eq 0) 'réservations du port retirées à l''installation'
$refus = $false; try { Clear-ReservationsPort -Port 9876 -Netsh { if ($args[1] -eq 'show') { '  URL : http://127.0.0.1:9876/' } } } catch { $refus = $true }
Verifier $refus 'une réservation qui demeure arrête l''installation'
Verifier ($installeur -match 'KIOSK_COMPTE_SID=') 'le SID du compte du public est enregistré à l''installation'
$serviceTexte = Get-Content -LiteralPath (Join-Path $dossier 'service-poste.ps1') -Raw
Verifier ($serviceTexte -notmatch "'/config'" -and $serviceTexte -notmatch "'/secret'") 'aucune route ne rend ni ne remplace le secret'

# Compte du public : même nom et même SID que ceux de l'installation.
$attendu = @{ KIOSK_COMPTE = 'PostePublic'; KIOSK_COMPTE_SID = 'S-1-5-21-1-2-3-1001' }
Verifier (Test-ComptePublic -Reglages $attendu -Resoudre { param($n) 'S-1-5-21-1-2-3-1001' }) 'compte du public reconnu par son SID'
Verifier (-not (Test-ComptePublic -Reglages $attendu -Resoudre { param($n) 'S-1-5-21-1-2-3-1002' })) 'compte recréé sous le même nom : refusé'
Verifier (-not (Test-ComptePublic -Reglages $attendu -Resoudre { param($n) throw 'inconnu' })) 'compte supprimé : refusé'
Verifier (-not (Test-ComptePublic -Reglages @{ KIOSK_COMPTE = 'PostePublic' } -Resoudre { param($n) 'S-1-5-21-1-2-3-1001' })) 'SID absent des réglages : refusé'


$travail = Join-Path ([IO.Path]::GetTempPath()) ("epreuve-kiosque-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $travail 'service') -Force | Out-Null
$conf = Join-Path $travail 'kiosk.conf'; $secret = Join-Path $travail 'service/poste.secret'; $journal = Join-Path $travail 'journal.txt'
$portSigb = 19877
$sigb = "http://127.0.0.1:$portSigb"
"KIOSK_SERVER=$sigb`nKIOSK_EDGE=msedge.exe`nKIOSK_SOFFICE=soffice.exe" | Set-Content -LiteralPath $conf -Encoding UTF8

# SIGB de banc : un code d'enrôlement à usage unique, et les routes du poste qui exigent le secret.
$faux = Join-Path $travail 'sigb.ps1'
$traceSigb = Join-Path $travail 'sigb.txt'
@"
`$e = New-Object System.Net.HttpListener; `$e.Prefixes.Add('$sigb/'); `$e.Start(); `$employe = `$false
while (`$true) {
    `$c = `$e.GetContext(); `$q = `$c.Request
    `$corps = (New-Object System.IO.StreamReader(`$q.InputStream)).ReadToEnd()
    `$cle = `$q.Headers['X-Kiosk-Cle']
    Add-Content -LiteralPath '$traceSigb' -Value ("{0} {1} cle={2} corps={3}" -f `$q.HttpMethod, `$q.Url.AbsolutePath, `$cle, `$corps)
    `$code = 200; `$rendu = '{}'
    switch (`$q.Url.AbsolutePath) {
        '/api/kiosk/poste/enroler' {
            if ((`$corps | ConvertFrom-Json).code -eq 'CODE-UNIQUE' -and -not `$employe) { `$employe = `$true; `$rendu = '{"secret":"secret-de-poste-123"}' }
            else { `$code = 400; `$rendu = '{"detail":"Code inconnu ou déjà employé."}' }
        }
        default {
            if (`$cle -eq 'secret-de-poste-123') { `$rendu = '{"nom":"Poste de banc","recu":' + (`$(if (`$corps) { `$corps } else { 'null' })) + '}' }
            else { `$code = 401; `$rendu = '{"detail":"Poste inconnu"}' }
        }
    }
    `$o = [Text.Encoding]::UTF8.GetBytes(`$rendu); `$c.Response.StatusCode = `$code; `$c.Response.ContentType = 'application/json'
    `$c.Response.OutputStream.Write(`$o, 0, `$o.Length); `$c.Response.OutputStream.Close()
}
"@ | Set-Content -LiteralPath $faux -Encoding UTF8
$pwsh = (Get-Process -Id $PID).Path
$serveurSigb = Start-Process -FilePath $pwsh -PassThru -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $faux)
$port = 19876
$service = Start-Process -FilePath $pwsh -PassThru -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $dossier 'service-poste.ps1'), '-Conf', $conf, '-Secret', $secret,
    '-Port', $port, '-Journal', $journal, '-Simulation')
try {
    $base = "http://127.0.0.1:$port"
    $serveur = @{ Origin = $sigb }
    $etranger = @{ Origin = 'https://site-quelconque.example.net' }
    # HttpClient plutôt qu'Invoke-WebRequest : l'épreuve tourne ainsi sous Windows PowerShell 5.1,
    # qui ne connaît pas -SkipHttpErrorCheck, comme sous PowerShell 7.
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromSeconds(10)
    function Entete($Reponse, [string]$Nom) { return [string](@($Reponse.Headers[$Nom]) -join ',') }
    function Appel($Methode, $Chemin, $Entetes, $Corps = $null) {
        $demande = New-Object System.Net.Http.HttpRequestMessage((New-Object System.Net.Http.HttpMethod($Methode)), "$base$Chemin")
        foreach ($nom in $Entetes.Keys) { [void]$demande.Headers.TryAddWithoutValidation($nom, [string]$Entetes[$nom]) }
        # .NET Framework refuse un corps sur GET ou HEAD : la demande part alors sans corps.
        if ($null -ne $Corps -and $Methode -notin 'GET', 'HEAD') { $demande.Content = New-Object System.Net.Http.StringContent($Corps, [Text.Encoding]::UTF8, 'application/json') }
        $reponse = $client.SendAsync($demande).GetAwaiter().GetResult()
        $entetes = @{}
        foreach ($h in @($reponse.Headers) + @($reponse.Content.Headers)) { $entetes[$h.Key] = @($h.Value) }
        return [pscustomobject]@{ StatusCode = [int]$reponse.StatusCode; Content = $reponse.Content.ReadAsStringAsync().GetAwaiter().GetResult(); Headers = $entetes }
    }
    $pret = $false
    for ($i = 0; $i -lt 50 -and -not $pret; $i++) {
        Start-Sleep -Milliseconds 200
        try { Appel GET '/etat' $serveur | Out-Null; $pret = $true } catch { }
    }
    Verifier $pret 'le service écoute sur la boucle locale'

    $r = Appel GET '/etat' $etranger
    Verifier ($r.StatusCode -eq 403 -and -not (Entete $r 'Access-Control-Allow-Origin')) 'une autre origine est refusée, sans en-tête CORS'
    $r = Appel GET '/etat' @{}
    Verifier ($r.StatusCode -eq 403) 'une requête sans origine est refusée'
    $r = Appel POST '/lancer/writer' $etranger
    Verifier ($r.StatusCode -eq 403) 'une autre origine ne lance rien'
    $r = Appel OPTIONS '/inscrire' $serveur
    Verifier ($r.StatusCode -eq 204 -and (Entete $r 'Access-Control-Allow-Private-Network') -eq 'true') 'prévol admis avec accès au réseau privé'
    foreach ($route in @(@('GET', '/config'), @('POST', '/secret'))) {
        $r = Appel $route[0] $route[1] $serveur '{"cle":"remplacant"}'
        Verifier ($r.StatusCode -eq 404) "$($route[0]) $($route[1]) n'existe plus"
    }
    $r = Appel GET '/etat' $serveur
    $etat = $r.Content | ConvertFrom-Json
    Verifier ($r.StatusCode -eq 200 -and $etat.relais -eq $true -and $etat.inscrit -eq $false) 'poste neuf : non enrôlé'
    $r = Appel GET '/sigb/api/kiosk/poste/etat' $serveur
    Verifier ($r.StatusCode -eq 409) 'aucun relais avant l''enrôlement'

    $r = Appel POST '/inscrire' $serveur '{"code":"CODE-FAUX"}'
    Verifier ($r.StatusCode -eq 400 -and -not (Test-Path -LiteralPath $secret)) 'un code refusé par le SIGB n''enrôle rien'
    $r = Appel POST '/inscrire' $serveur '{"code":"CODE-UNIQUE"}'
    Verifier ($r.StatusCode -eq 200 -and ($r.Content | ConvertFrom-Json).inscrit -eq $true) 'enrôlement par le code à usage unique'
    Verifier ($r.Content -notmatch 'secret-de-poste-123') 'la réponse d''enrôlement ne porte pas le secret'
    Verifier ((Get-Content -LiteralPath $secret -Raw).Trim() -eq 'secret-de-poste-123') 'secret conservé par le service'
    $r = Appel POST '/inscrire' $serveur '{"code":"CODE-UNIQUE"}'
    Verifier ($r.StatusCode -eq 409) 'un poste enrôlé ne se réenrôle pas par l''écran'
    Verifier ((Get-Content -LiteralPath $secret -Raw).Trim() -eq 'secret-de-poste-123') 'le refus ne touche pas au secret'
    $r = Appel POST '/inscrire' $serveur ('{"code":"' + ('x' * 9000) + '"}')
    Verifier ($r.StatusCode -eq 409) 'enrôlé, le service refuse avant même de lire la demande'

    $r = Appel GET '/etat' $serveur
    Verifier (($r.Content | ConvertFrom-Json).inscrit -eq $true -and $r.Content -notmatch 'secret-de') 'état enrôlé, secret absent de la réponse'
    $r = Appel GET '/sigb/api/kiosk/poste/etat' $serveur
    Verifier ($r.StatusCode -eq 200 -and ($r.Content | ConvertFrom-Json).nom -eq 'Poste de banc') 'relais de l''état du poste, secret ajouté par le service'
    Verifier ($r.Content -notmatch 'secret-de') 'la réponse relayée ne porte pas le secret'
    Verifier ((Entete $r 'Access-Control-Allow-Origin') -eq $sigb) 'en-tête CORS limité au serveur'
    $r = Appel POST '/sigb/api/kiosk/poste/code' $serveur '{"code":"123456"}'
    Verifier ($r.StatusCode -eq 200 -and ($r.Content | ConvertFrom-Json).recu.code -eq '123456') 'relais d''une demande du lecteur, corps transmis'
    $r = Appel GET '/sigb/api/kiosk/poste/code' $serveur
    Verifier ($r.StatusCode -eq 405) 'le relais garde la méthode de chaque route'
    foreach ($chemin in @('/sigb/api/kiosk/postes', '/sigb/api/admin/annuaire', '/sigb/api/kiosk/poste/enroler', '/sigb/../config')) {
        $r = Appel POST $chemin $serveur '{}'
        Verifier ($r.StatusCode -eq 404) "relais refusé hors des routes du poste : $chemin"
    }
    $r = Appel POST '/sigb/api/kiosk/poste/ouvrir' $etranger '{}'
    Verifier ($r.StatusCode -eq 403) 'une autre origine n''emprunte pas le relais'
    $r = Appel POST '/sigb/api/kiosk/poste/ouvrir' $serveur ('{"mot_de_passe":"' + ('x' * 9000) + '"}')
    Verifier ($r.StatusCode -eq 413) 'demande trop volumineuse refusée'
    $traces = Get-Content -LiteralPath $traceSigb -Raw
    Verifier ($traces -match 'POST /api/kiosk/poste/enroler cle= ') 'l''enrôlement part au SIGB sans secret'
    Verifier ($traces -match 'GET /api/kiosk/poste/etat cle=secret-de-poste-123') 'le relais présente le secret au SIGB'

    foreach ($app in @('writer', 'calc', 'impress', 'internet')) {
        $r = Appel POST "/lancer/$app" $serveur
        Verifier ($r.StatusCode -eq 200) "lancement de $app"
    }
    $r = Appel POST '/lancer/inconnue' $serveur
    Verifier ($r.StatusCode -eq 404) 'application inconnue refusée'
    $r = Appel POST '/fin-session' $serveur
    Verifier ($r.StatusCode -eq 200) 'fin de session'
    Start-Sleep -Milliseconds 300
    $traces = Get-Content -LiteralPath $journal -Raw
    foreach ($action in @('writer', 'calc', 'impress', 'internet', 'fin-session')) {
        Verifier ($traces -match "action $action") "action $action transmise à la session du public"
    }

    # Actions jouées dans la session du public, en simulation.
    $journalSession = Join-Path $travail 'session.txt'
    foreach ($action in @('writer', 'internet', 'fin-session')) {
        & $pwsh -NoProfile -File (Join-Path $dossier 'actions-session.ps1') -Action $action -Conf $conf -Journal $journalSession -Simulation
    }
    $traces = Get-Content -LiteralPath $journalSession -Raw
    Verifier ($traces -match 'soffice\.exe --writer') 'traitement de texte lancé par soffice'
    Verifier ($traces -match "msedge\.exe --user-data-dir=.*$([regex]::Escape($sigb))/") 'navigation ouverte sur l''accueil du portail'
    Verifier ($traces -match 'fin de session') 'trace du lecteur effacée'
} finally {
    Stop-Process -Id $service.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $serveurSigb.Id -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $travail -Recurse -Force -ErrorAction SilentlyContinue
}
if ($echecs) { Write-Host "$echecs échec(s)"; exit 1 }
Write-Host 'Toutes les épreuves sont passées.'
