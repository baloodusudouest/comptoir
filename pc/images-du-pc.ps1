# =====================================================================
# images-du-pc.ps1 — PC de calcul (Windows), version 1.0
# ---------------------------------------------------------------------
# But : que Comptoir puisse demander une image au PC (sd-server de
# stable-diffusion.cpp), dès que Windows démarre, sans session ouverte.
#
# Ce que fait le script :
#   1. vérifie le programme et les trois modèles (ceux de la sonde) ;
#   2. écrit une clé d'accès au hasard, si elle n'existe pas déjà ;
#   3. ouvre le port dans le pare-feu, au seul serveur de la maison ;
#   4. crée la tâche « Images Comptoir », lancée au démarrage, et la lance ;
#   5. fabrique une vraie image par ce service, la mesure, et vérifie que
#      la mémoire de la carte graphique est rendue après une minute ;
#   6. affiche la clé, à coller dans Portainer (IMAGES_PC_CLE).
#
# À lancer UNE FOIS, dans PowerShell ouvert « en tant qu'administrateur » :
#   powershell -ExecutionPolicy Bypass -File .\images-du-pc.ps1 -Dossier '<dossier>' -Serveur '<adresse du NAS>'
#
# Aucun mot de passe Windows n'est demandé ni gardé.
# Retour arrière :
#   powershell -ExecutionPolicy Bypass -File .\images-du-pc.ps1 -Dossier '<dossier>' -Retirer
# =====================================================================
param(
    [Parameter(Mandatory = $true)][string]$Dossier,     # contient programme\ et modeles\
    [string]$Serveur = '',                              # seule adresse autorisée par le pare-feu
    [int]$Port = 8368,
    [int]$SecondesAvantRepos = 60,                      # la mémoire de la carte est rendue après ce temps sans demande
    [switch]$Retirer
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Tache = 'Images Comptoir'
function Dire([string]$texte, [string]$couleur = 'Gray') { Write-Host $texte -ForegroundColor $couleur }

# --- 0. Droits d'administrateur ----------------------------------------
$moi = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not ([Security.Principal.WindowsPrincipal]$moi).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Dire "Relancer PowerShell « en tant qu'administrateur »." Red
    exit 1
}

if ($Retirer) {
    if (Get-ScheduledTask -TaskName $Tache -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $Tache
        Unregister-ScheduledTask -TaskName $Tache -Confirm:$false
    }
    Get-NetFirewallRule -DisplayName $Tache -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Dire "Service retiré. Le dossier $Dossier n'a pas été touché." Green
    exit 0
}

# --- 1. Programme et modèles ---------------------------------------------
if ($Serveur -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw "Donner l'adresse du serveur : -Serveur '<adresse du NAS>'" }
$exe = Get-ChildItem (Join-Path $Dossier 'programme') -Recurse -Filter 'sd-server.exe' -File -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $exe) { throw "sd-server.exe est introuvable dans $Dossier\programme : lancer d'abord la sonde." }
$modeles = Join-Path $Dossier 'modeles'
foreach ($f in 'z_image_turbo-Q5_K_M.gguf', 'Qwen3-4B-Instruct-2507-Q4_K_M.gguf', 'ae.safetensors') {
    if (-not (Test-Path (Join-Path $modeles $f))) { throw "Le modèle $f manque dans $modeles : lancer d'abord la sonde." }
}
Dire "1/6  Programme et modèles présents." Cyan

# --- 2. Clé d'accès ---------------------------------------------------------
$fCle = Join-Path $Dossier 'cle-images.txt'
if (-not (Test-Path $fCle)) {
    $octets = New-Object byte[] 32
    $hasard = [Security.Cryptography.RandomNumberGenerator]::Create()
    $hasard.GetBytes($octets); $hasard.Dispose()
    [IO.File]::WriteAllText($fCle, (($octets | ForEach-Object { $_.ToString('x2') }) -join ''))
    # Lisible par ce compte, les administrateurs et le système seulement (S-1-5-32-544, S-1-5-18 : noms valables en toute langue)
    & icacls.exe $fCle /inheritance:r /grant:r "$($moi.Name):(R,D)" '*S-1-5-32-544:(F)' '*S-1-5-18:(F)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Impossible de protéger le fichier de la clé." }
}
$cle = (Get-Content $fCle -TotalCount 1).Trim()
Dire "2/6  Clé d'accès prête." Cyan

# --- 3. Pare-feu : le serveur de la maison, et lui seul -------------------------
Get-NetFirewallRule -DisplayName $Tache -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $Tache -Direction Inbound -Protocol TCP -LocalPort $Port -RemoteAddress $Serveur -Action Allow -Profile Any | Out-Null
# Windows ajoute parfois sa propre règle « tout le monde » pour un programme qui écoute : on la retire
$autres = Get-NetFirewallApplicationFilter -Program $exe.FullName -ErrorAction SilentlyContinue | Get-NetFirewallRule -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -ne $Tache -and $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' }
if ($autres) { $autres | Remove-NetFirewallRule; Dire '     Une règle plus large pour sd-server.exe a été retirée.' }
Dire "3/6  Port $Port ouvert à $Serveur seulement." Cyan

# --- 4. Tâche planifiée, sans session et sans mot de passe gardé ------------------
if (Get-ScheduledTask -TaskName $Tache -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $Tache; Start-Sleep 3 }
$sorties = Join-Path $Dossier 'service'
New-Item -ItemType Directory -Force -Path $sorties | Out-Null
$arguments = @(
    '--diffusion-model', "`"$(Join-Path $modeles 'z_image_turbo-Q5_K_M.gguf')`"",
    '--llm', "`"$(Join-Path $modeles 'Qwen3-4B-Instruct-2507-Q4_K_M.gguf')`"",
    '--vae', "`"$(Join-Path $modeles 'ae.safetensors')`"",
    '--model-dir', "`"$modeles`"", '--output-dir', "`"$sorties`"", '--dgl-dir', "`"$sorties`"", '--no-media-view',
    '--listen-ip', '0.0.0.0', '--listen-port', "$Port", '--api-key-file', "`"$fCle`"",
    '--weight-residency-ttl', "$SecondesAvantRepos") -join ' '
$action = New-ScheduledTaskAction -Execute $exe.FullName -Argument $arguments -WorkingDirectory $sorties
$demarrage = New-ScheduledTaskTrigger -AtStartup
$demarrage.Delay = 'PT45S'
$compte = New-ScheduledTaskPrincipal -UserId $moi.Name -LogonType S4U -RunLevel Limited
$reglages = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Tache -Action $action -Trigger $demarrage -Principal $compte -Settings $reglages `
    -Description 'Images des cocktails de Comptoir, sans session ouverte' -Force | Out-Null
Start-ScheduledTask -TaskName $Tache
Dire "4/6  Tâche « $Tache » créée et lancée." Cyan

# --- 5. Une vraie image, par le service --------------------------------------------
$entetes = @{ Authorization = "Bearer $cle" }
$adresse = "http://127.0.0.1:$Port"
$montre = [Diagnostics.Stopwatch]::StartNew()
$pret = $false
while (-not $pret) {
    if ($montre.Elapsed.TotalMinutes -gt 3) {
        $code = (Get-ScheduledTaskInfo -TaskName $Tache).LastTaskResult
        throw "Le service ne répond pas après 3 minutes (dernier résultat de la tâche : $code). Me donner ce message."
    }
    try { Invoke-RestMethod "$adresse/v1/models" -Headers $entetes -TimeoutSec 5 | Out-Null; $pret = $true } catch { Start-Sleep 2 }
}
# La clé est-elle bien exigée ?
$ouvert = $false
try { Invoke-RestMethod "$adresse/v1/models" -TimeoutSec 5 | Out-Null; $ouvert = $true } catch { }
if ($ouvert) { Stop-ScheduledTask -TaskName $Tache; throw 'Le service répond sans clé : il a été arrêté. Me donner ce message.' }

function Memoire-Du-Service {      # mémoire vidéo du programme, en Go ; $null si Windows ne la donne pas
    try {
        $p = Get-Process 'sd-server' -ErrorAction Stop | Select-Object -First 1
        $c = Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory -ErrorAction Stop | Where-Object { $_.Name -like "pid_$($p.Id)_*" }
        if (-not $c) { return $null }
        return [math]::Round(($c | Measure-Object DedicatedUsage -Sum).Sum / 1GB, 1)
    } catch { return $null }
}
Dire "5/6  Image d'essai par le service (1 à 2 minutes)..." Cyan
$corps = @{ prompt = 'Gouache painted illustration of one cocktail in a tall cylindrical collins tumbler glass. The drink inside the glass is thick opaque tomato red. Garnished with a celery stalk. Around the glass on the table: tomatoes, a lemon. Behind the glass, one plain glass bottle of vodka with a blank label. Exactly one cocktail glass, centred, square composition. No people, no hands, no text, no letters, no logo. Dark warm brown background, visible brush strokes, rich colours, simple shapes, vintage cocktail book illustration.'
    width = 768; height = 768; steps = 8; cfg_scale = 1.0; seed = 1008; batch_size = 1 } | ConvertTo-Json -Compress
$montre.Restart()
$r = Invoke-RestMethod "$adresse/sdapi/v1/txt2img" -Method Post -Headers $entetes -Body ([Text.Encoding]::UTF8.GetBytes($corps)) -ContentType 'application/json' -TimeoutSec 600
$duree = [math]::Round($montre.Elapsed.TotalSeconds)
$image = Join-Path $Dossier 'essai-du-service.png'
[IO.File]::WriteAllBytes($image, [Convert]::FromBase64String(($r.images[0] -replace '^data:[^,]*,', '')))
$pendant = Memoire-Du-Service
Dire "     Image faite en $duree s : $image" Green
if ($duree -gt 240) { Dire "     C'est très long : sans session, le service n'utilise peut-être pas la carte graphique. Me le dire." Yellow }
Dire "     Attente de $($SecondesAvantRepos + 20) s pour voir si la mémoire de la carte est rendue..."
Start-Sleep ($SecondesAvantRepos + 20)
$apres = Memoire-Du-Service
if ($null -eq $pendant -or $null -eq $apres) { Dire '     Windows ne donne pas la mémoire vidéo : à regarder dans le Gestionnaire des tâches.' Yellow }
else { Dire "     Mémoire de la carte : $pendant Go pendant, $apres Go après." $(if ($apres -lt 1.5) { 'Green' } else { 'Yellow' }) }

# --- 6. Pour Portainer ----------------------------------------------------------------
Dire ''
Dire '6/6  À coller dans Portainer, variable IMAGES_PC_CLE (ne pas me l''envoyer) :' Cyan
Write-Host $cle
