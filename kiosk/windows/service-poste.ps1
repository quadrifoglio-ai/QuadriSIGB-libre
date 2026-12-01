<#
.SYNOPSIS
    Service local du poste public sous Windows : garde le secret du poste, relaie au SIGB les appels
    de l'écran du poste en y ajoutant ce secret, transmet les actions à la session du public.

.DESCRIPTION
    Il écoute sur 127.0.0.1:9876. Le secret du poste ne sort jamais du service : aucune route ne
    le rend. L'écran du poste public (/poste-public) l'appelle :

      GET  /etat                       dit si le poste est inscrit, sans rien révéler d'autre
      POST /inscrire                   inscrit le poste avec le code à usage unique délivré par
                                       l'administration du SIGB ; admis une seule fois
      GET  /sigb/api/kiosk/poste/etat  relais vers le SIGB, secret ajouté par le service
      POST /sigb/api/kiosk/poste/ouvrir, /code, /identifier   relais, de même
      POST /lancer/writer              traitement de texte (de même calc, impress, internet)
      POST /fin-session                ferme les applications et efface la trace du lecteur

    L'en-tête Origin écarte les pages web visitées par le lecteur ; il ne prouve rien face à un
    programme local, qui peut le forger. Un tel programme ne peut donc qu'emprunter le relais,
    comme l'écran du poste : il n'obtient jamais le secret, ne peut pas l'emporter hors du poste ni
    le remplacer. Le relais ne connaît que les quatre routes du poste.

    Le service tourne sous le compte système, par la tâche planifiée QuadriKiosque-Service lancée
    au démarrage ; il refuse de démarrer si le compte du public ne correspond plus à celui que
    l'installation a enregistré. Les applications et la fin de session s'exécutent dans la
    session du public, par les tâches QuadriKiosque-Action-* (actions-session.ps1).
    Compatible Windows PowerShell 5.1 et PowerShell 7.

.PARAMETER ProfilNeuf
    Au démarrage, supprime le profil du compte du public s'il n'est pas ouvert : chaque démarrage du
    poste part d'un profil vierge.

.PARAMETER Simulation
    Aucune action ni aucun contrôle du compte : chaque action s'écrit dans le journal, et le
    serveur du SIGB peut être servi en http sur la boucle locale. Sert aux épreuves.
#>
param(
    [string]$Conf = (Join-Path $env:ProgramData 'QuadriKiosque\kiosk.conf'),
    [string]$Secret = (Join-Path $env:ProgramData 'QuadriKiosque\service\poste.secret'),
    [int]$Port = 9876,
    [string]$Journal = '',
    [switch]$ProfilNeuf,
    [switch]$Simulation
)

$ErrorActionPreference = 'Stop'
$TailleMaxCorps = 8192
Import-Module (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'commun-poste.psm1') -Force
Add-Type -AssemblyName System.Net.Http

# Routes du SIGB que le relais admet, et leur méthode.
$Relais = @{
    '/api/kiosk/poste/etat' = 'GET'; '/api/kiosk/poste/ouvrir' = 'POST'
    '/api/kiosk/poste/code' = 'POST'; '/api/kiosk/poste/identifier' = 'POST'
}

function Origine-De([string]$Adresse) {
    $uri = [Uri]$Adresse
    if ($uri.IsDefaultPort) { return '{0}://{1}' -f $uri.Scheme, $uri.Host }
    return '{0}://{1}:{2}' -f $uri.Scheme, $uri.Host, $uri.Port
}

function Noter([string]$Texte) {
    if ($script:Journal) {
        Add-Content -LiteralPath $script:Journal -Value ('{0:yyyy-MM-ddTHH:mm:ss} {1}' -f (Get-Date), $Texte) -Encoding UTF8
    }
}

function Lire-Secret {
    try {
        if (Test-Path -LiteralPath $Secret) { return ((Get-Content -LiteralPath $Secret -Raw -Encoding ASCII) -as [string]).Trim() }
    } catch { }
    return ''
}

function Ecrire-Secret([string]$Valeur) {
    # Écriture atomique : un poste arrêté au mauvais moment garde l'ancien état, jamais un fichier vide.
    $provisoire = "$Secret.neuf"
    [System.IO.File]::WriteAllText($provisoire, $Valeur, [System.Text.Encoding]::ASCII)
    Move-Item -LiteralPath $provisoire -Destination $Secret -Force
}

function Demander-Action([string]$Action) {
    # L'action s'exécute dans la session du public, sous son compte, par la tâche à son nom.
    if ($Simulation) { Noter "action $Action"; return }
    Start-ScheduledTask -TaskName (Get-NomTacheAction $Action)
}

function Reinitialiser-Profil {
    # Profil du public supprimé tant qu'il n'est pas ouvert : l'ouverture automatique en crée un neuf.
    $sid = $script:Reglages['KIOSK_COMPTE_SID']
    if (-not $sid -or $Simulation) { return }
    try {
        Get-CimInstance -ClassName Win32_UserProfile -Filter "SID='$sid'" -ErrorAction SilentlyContinue |
            Where-Object { -not $_.Loaded } | Remove-CimInstance -ErrorAction SilentlyContinue
        Noter "profil du compte du public remis à neuf"
    } catch { Noter ("profil non remis à neuf : {0}" -f $_.Exception.Message) }
}

function Repondre($Contexte, [int]$Code, $Corps, $Brut = $null) {
    $reponse = $Contexte.Response
    $texte = if ($null -ne $Brut) { $Brut } else { $Corps | ConvertTo-Json -Compress }
    $octets = [System.Text.Encoding]::UTF8.GetBytes($texte)
    $reponse.StatusCode = $Code
    if ($Contexte.Request.Headers['Origin'] -eq $script:Origine) {
        $reponse.AddHeader('Access-Control-Allow-Origin', $script:Origine)
        $reponse.AddHeader('Access-Control-Allow-Headers', 'Content-Type')
        $reponse.AddHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        $reponse.AddHeader('Access-Control-Allow-Private-Network', 'true')
        $reponse.AddHeader('Vary', 'Origin')
    }
    if ($Code -eq 204) { $reponse.OutputStream.Close(); return }
    $reponse.ContentType = 'application/json'
    $reponse.ContentLength64 = $octets.Length
    $reponse.OutputStream.Write($octets, 0, $octets.Length)
    $reponse.OutputStream.Close()
}

function Lire-Corps($Requete) {
    # Corps borné : rend $null s'il dépasse la taille admise.
    if ($Requete.ContentLength64 -gt $TailleMaxCorps) { return $null }
    $lecteur = New-Object System.IO.StreamReader($Requete.InputStream, [System.Text.Encoding]::UTF8)
    $tampon = New-Object char[] ($TailleMaxCorps + 1)
    $lus = $lecteur.ReadBlock($tampon, 0, $tampon.Length)
    if ($lus -gt $TailleMaxCorps) { return $null }
    return New-Object string($tampon, 0, $lus)
}

function Appeler-Sigb([string]$Methode, [string]$Chemin, [string]$Corps, [bool]$AvecSecret) {
    # Rend @{ Code ; Corps }. Le secret s'ajoute ici, et nulle part ailleurs.
    $message = New-Object System.Net.Http.HttpRequestMessage((New-Object System.Net.Http.HttpMethod($Methode)),
        ($script:Reglages['KIOSK_SERVER'] + $Chemin))
    if ($AvecSecret) { [void]$message.Headers.TryAddWithoutValidation('X-Kiosk-Cle', (Lire-Secret)) }
    if ($Methode -eq 'POST') {
        $message.Content = New-Object System.Net.Http.StringContent($(if ($Corps) { $Corps } else { '{}' }),
            [System.Text.Encoding]::UTF8, 'application/json')
    }
    try {
        $reponse = $script:Client.SendAsync($message).GetAwaiter().GetResult()
        $texte = $reponse.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        return @{ Code = [int]$reponse.StatusCode; Corps = $texte }
    } catch {
        Noter ("SIGB injoignable : {0}" -f $_.Exception.Message)
        return @{ Code = 502; Corps = (@{ detail = 'Le serveur du SIGB est injoignable depuis ce poste.' } | ConvertTo-Json -Compress) }
    }
}

function Inscrire($Contexte) {
    # Une seule inscription : un poste inscrit ne se réinscrit que par reinscrire-poste.ps1, en administrateur.
    if (Lire-Secret) {
        Repondre $Contexte 409 @{ detail = 'Ce poste est déjà enrôlé. Pour l''enrôler de nouveau, un administrateur du poste lance reinscrire-poste.ps1.' }
        return
    }
    $texte = Lire-Corps $Contexte.Request
    try { $code = ($texte | ConvertFrom-Json).code } catch { $code = $null }
    if (-not ($code -is [string]) -or $code.Trim().Length -lt 4 -or $code.Length -gt 64 -or $code -notmatch '^[\x21-\x7E]+$') {
        Repondre $Contexte 400 @{ detail = 'Code d''enrôlement illisible.' }; return
    }
    $retour = Appeler-Sigb 'POST' '/api/kiosk/poste/enroler' (@{ code = $code.Trim() } | ConvertTo-Json -Compress) $false
    if ($retour.Code -ne 200) { Repondre $Contexte $retour.Code $null $retour.Corps; return }
    try { $valeur = ($retour.Corps | ConvertFrom-Json).secret } catch { $valeur = $null }
    if (-not ($valeur -is [string]) -or -not $valeur.Trim() -or $valeur.Length -gt 512 -or $valeur -notmatch '^[\x21-\x7E]+$') {
        Repondre $Contexte 502 @{ detail = 'Le SIGB a rendu une réponse d''enrôlement illisible.' }; return
    }
    try { Ecrire-Secret $valeur.Trim() } catch { Repondre $Contexte 500 @{ detail = 'Écriture du secret impossible.' }; return }
    Noter 'poste inscrit'
    Repondre $Contexte 200 @{ inscrit = $true }
}

function Relayer($Contexte, [string]$Chemin) {
    $methode = $Relais[$Chemin]
    if (-not $methode) { Repondre $Contexte 404 @{}; return }
    if ($Contexte.Request.HttpMethod -ne $methode) { Repondre $Contexte 405 @{}; return }
    if (-not (Lire-Secret)) { Repondre $Contexte 409 @{ detail = 'Ce poste n''est pas enrôlé.' }; return }
    $corps = ''
    if ($methode -eq 'POST') {
        $corps = Lire-Corps $Contexte.Request
        if ($null -eq $corps) { Repondre $Contexte 413 @{ detail = 'Demande trop volumineuse.' }; return }
    }
    $retour = Appeler-Sigb $methode $Chemin $corps $true
    Repondre $Contexte $retour.Code $null $retour.Corps
}

function Traiter($Contexte) {
    $requete = $Contexte.Request
    $chemin = $requete.Url.AbsolutePath.TrimEnd('/')
    if ($requete.Headers['Origin'] -ne $script:Origine) { Repondre $Contexte 403 @{ detail = 'Origine refusée' }; return }
    if ($requete.HttpMethod -eq 'OPTIONS') { Repondre $Contexte 204 @{}; return }
    if ($chemin.StartsWith('/sigb/')) { Relayer $Contexte $chemin.Substring(5); return }
    switch ($requete.HttpMethod) {
        'GET' {
            if ($chemin -eq '/etat') { Repondre $Contexte 200 @{ relais = $true; inscrit = [bool](Lire-Secret) } }
            else { Repondre $Contexte 404 @{} }
            return
        }
        'POST' {
            if ($chemin -eq '/inscrire') { Inscrire $Contexte; return }
            if ($chemin -match '^/lancer/(writer|calc|impress|internet)$') { Demander-Action $Matches[1]; Repondre $Contexte 200 @{}; return }
            if ($chemin -eq '/fin-session') { Repondre $Contexte 200 @{}; Demander-Action 'fin-session'; return }
            Repondre $Contexte 404 @{}
            return
        }
        default { Repondre $Contexte 405 @{} }
    }
}

$script:Journal = $Journal
$script:Reglages = Read-ConfPoste $Conf
if (-not $script:Reglages['KIOSK_SERVER']) { throw "Réglage absent de $Conf : KIOSK_SERVER" }
$adresse = [Uri]$script:Reglages['KIOSK_SERVER']
if ($adresse.Scheme -ne 'https' -and -not ($Simulation -and $adresse.Host -eq '127.0.0.1')) {
    throw 'Le serveur du SIGB doit être joint en https.'
}
if (-not $Simulation) {
    # Le compte du public doit être celui que l'installation a enregistré, SID compris.
    $resoudre = { param($Nom) (New-Object System.Security.Principal.NTAccount($Nom)).Translate([System.Security.Principal.SecurityIdentifier]).Value }
    if (-not (Test-ComptePublic -Reglages $script:Reglages -Resoudre $resoudre)) {
        Noter 'compte du public différent de celui de l''installation : service arrêté'
        throw 'Le compte du public ne correspond pas à celui que l''installation a enregistré.'
    }
}
$script:Origine = Origine-De $script:Reglages['KIOSK_SERVER']
$script:Client = New-Object System.Net.Http.HttpClient
$script:Client.Timeout = [TimeSpan]::FromSeconds(20)
if ($ProfilNeuf) { Reinitialiser-Profil }
$dossierSecret = Split-Path -Parent $Secret
if (-not (Test-Path -LiteralPath $dossierSecret)) { throw "Dossier du service absent : $dossierSecret. Relancez l'installation." }

$ecouteur = New-Object System.Net.HttpListener
$ecouteur.Prefixes.Add("http://127.0.0.1:$Port/")
$ecouteur.Start()
Noter "service à l'écoute sur 127.0.0.1:$Port pour $($script:Origine)"
try {
    while ($ecouteur.IsListening) {
        $contexte = $ecouteur.GetContext()
        try { Traiter $contexte } catch {
            Noter ("erreur : {0}" -f $_.Exception.Message)
            try { Repondre $contexte 500 @{ detail = 'Erreur du service local' } } catch { }
        }
    }
} finally {
    $ecouteur.Stop()
}
