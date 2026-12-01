<#
.SYNOPSIS
    Prépare une nouvelle inscription du poste public : efface son secret et relance le service.

.DESCRIPTION
    Le service n'admet qu'une inscription. Après la révocation du poste dans le gestionnaire d'EPN
    du SIGB, ou pour rattacher le poste à une autre fiche, un administrateur du poste lance ce
    script depuis une session du personnel. L'écran du poste demande ensuite un nouveau code
    d'inscription, que l'administration du SIGB délivre à usage unique.
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$identite = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $identite.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Lancez ce script dans une fenêtre PowerShell ouverte en administrateur.'
}
$secret = Join-Path $env:ProgramData 'QuadriKiosque\service\poste.secret'
Stop-ScheduledTask -TaskName 'QuadriKiosque-Service' -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $secret, "$secret.neuf" -Force -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName 'QuadriKiosque-Service'
Write-Host "Secret du poste effacé. Saisissez sur l'écran du poste le code d'inscription délivré par le gestionnaire d'EPN."
