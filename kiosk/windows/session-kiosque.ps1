<#
.SYNOPSIS
    Bureau du poste public sous Windows : remplace l'Explorateur pour le compte du poste public.

.DESCRIPTION
    Équivalent de kiosk-session de l'image Linux. Lancé à l'ouverture de session du compte du
    poste public à la place de l'Explorateur : il garde ouvert l'écran du poste public dans Edge en
    mode kiosque. Le service local ne tourne pas ici : il tourne sous le compte système, hors de
    la portée du public (tâche QuadriKiosque-Service). Chaque fin de session ferme Edge : la boucle
    le relance alors sur un profil vide. Le lecteur n'a ni barre des tâches, ni menu Démarrer, ni
    explorateur de fichiers.
#>
param(
    [string]$Conf = (Join-Path $env:ProgramData 'QuadriKiosque\kiosk.conf')
)
$ErrorActionPreference = 'Continue'

$reglages = @{}
foreach ($ligne in (Get-Content -LiteralPath $Conf -Encoding UTF8)) {
    if ($ligne -match '^\s*#' -or $ligne -notmatch '=') { continue }
    $m = $ligne.Split('=', 2); $reglages[$m[0].Trim()] = $m[1].Trim()
}
$edge = if ($reglages['KIOSK_EDGE']) { $reglages['KIOSK_EDGE'] } else { 'msedge.exe' }
$ecran = $reglages['KIOSK_SERVER'] + '/poste-public'
$profil = Join-Path $env:LOCALAPPDATA 'QuadriKiosque\ecran'

while ($true) {
    if (Test-Path -LiteralPath $profil) { Remove-Item -LiteralPath $profil -Recurse -Force -ErrorAction SilentlyContinue }
    $processus = Start-Process -FilePath $edge -PassThru -ArgumentList @(
        '--kiosk', $ecran, '--edge-kiosk-type=fullscreen', "--user-data-dir=$profil",
        '--no-first-run', '--disable-features=msEdgeSidebarV2', '--noerrdialogs')
    $processus.WaitForExit()
    # Edge rend parfois la main à un second processus : on attend que plus aucun ne tourne.
    while (Get-Process -Name 'msedge' -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 1 }
    Start-Sleep -Seconds 1
}
