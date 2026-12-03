# videotrans paigaldus Windowsile (10/11).
#   .\install.ps1              – tööriist + eesti mudel + VAD + otsetee töölauale ja menüüsse „Saada“
#   .\install.ps1 -MultiLang   – lisaks üldine Whisperi mudel (muud keeled + keele tuvastus, ~550 MB)
#   .\install.ps1 -Cpu         – whisper.cpp CPU-versioon ka siis, kui arvutis on NVIDIA kaart
# Kui PowerShell keelab skripti: powershell -ExecutionPolicy Bypass -File .\install.ps1  (või topeltklõps install.cmd)
param([switch]$MultiLang, [switch]$Cpu)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest on edenemisribaga väga aeglane
Set-Location $PSScriptRoot

$Data   = Join-Path $env:LOCALAPPDATA 'videotrans'
$Venv   = Join-Path $Data 'venv'
$Bin    = Join-Path $Data 'bin'
$Whisper = Join-Path $Data 'whisper'
$Models = Join-Path $HOME 'tools\whisper-models'
$Exe    = Join-Path $Venv 'Scripts\videotrans.exe'

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}
function Have($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Winget-Install($id, $what) {
    if (-not (Have 'winget')) { throw "Puudub $what ja winget. Paigalda $what käsitsi ning käivita skript uuesti." }
    Write-Host "  ↓ $what (winget $id)"
    winget install -e --id $id --accept-package-agreements --accept-source-agreements --silent | Out-Host
    Refresh-Path
}

# --- Python 3.11+ ---------------------------------------------------------------------------------
function Find-Python {
    $ErrorActionPreference = 'Continue'   # PowerShell 5.1: 2>$null + Stop teeks stderr-ist vea
    foreach ($v in '3.13', '3.12', '3.11') {
        if (Have 'py') { & py "-$v" -c 'import sys' 2>$null; if ($LASTEXITCODE -eq 0) { return ,@('py', "-$v") } }
    }
    if (Have 'python') {
        & python -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>$null
        if ($LASTEXITCODE -eq 0) { return ,@('python') }
    }
    return $null
}
Write-Host '→ Python'
$Py = Find-Python
if (-not $Py) { Winget-Install 'Python.Python.3.12' 'Python 3.12'; $Py = Find-Python }
if (-not $Py) { throw 'Python 3.11+ ei leitud. Ava uus PowerShelli aken ja käivita skript uuesti.' }

# --- ffmpeg ---------------------------------------------------------------------------------------
Write-Host '→ ffmpeg'
if (-not (Have 'ffmpeg')) { Winget-Install 'Gyan.FFmpeg' 'ffmpeg' }
if (-not (Have 'ffmpeg')) { Write-Warning 'ffmpeg pole veel PATH-is – ava pärast paigaldust uus aken.' }

# --- venv + videotrans -----------------------------------------------------------------------------
Write-Host "→ Python venv ($Venv)"
$PyArgs = @(); if ($Py.Count -gt 1) { $PyArgs = $Py[1..($Py.Count - 1)] }
& $Py[0] @PyArgs -m venv $Venv
& "$Venv\Scripts\python.exe" -m pip install -q --upgrade pip
& "$Venv\Scripts\python.exe" -m pip install -q -e .
if ($LASTEXITCODE -ne 0) { throw 'pip install ebaõnnestus' }

# käsk `videotrans` PATH-i (ilma venv-i python.exe-d PATH-i panemata)
New-Item -ItemType Directory -Force $Bin | Out-Null
Set-Content -Encoding ASCII (Join-Path $Bin 'videotrans.cmd') "@`"$Exe`" %*"
$UserPath = [string][Environment]::GetEnvironmentVariable('Path', 'User')
if (-not (($UserPath -split ';') -contains $Bin)) {
    [Environment]::SetEnvironmentVariable('Path', (($UserPath.TrimEnd(';') + ";$Bin").TrimStart(';')), 'User')
    Write-Host "  + $Bin lisatud kasutaja PATH-i (kehtib uutes akendes)"
}
Refresh-Path

function Download($url, $dest) {
    if ((Test-Path $dest) -and (Get-Item $dest).Length -gt 0) { Write-Host "  ✓ $(Split-Path $dest -Leaf) olemas"; return }
    Write-Host "  ↓ $(Split-Path $dest -Leaf)"
    curl.exe -L --fail --progress-bar -o "$dest.part" $url
    if ($LASTEXITCODE -ne 0) { throw "allalaadimine ebaõnnestus: $url" }
    Move-Item -Force "$dest.part" $dest
}
# --- whisper.cpp ------------------------------------------------------------------------------------
Write-Host "→ whisper.cpp ($Whisper)"
if (Test-Path (Join-Path $Whisper 'whisper-cli.exe')) {
    Write-Host '  ✓ olemas (uuesti laadimiseks kustuta see kaust)'
} elseif (Have 'whisper-cli') {
    Write-Host "  ✓ PATH-is: $((Get-Command whisper-cli).Source)"
} else {
    $gpu = (Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Where-Object Name -match 'NVIDIA')
    $asset = 'whisper-bin-x64.zip'
    $assetUrl = $null
    if ($gpu -and -not $Cpu) {
        try {
            $rels = Invoke-RestMethod 'https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=20' -Headers @{ 'User-Agent' = 'videotrans-install' }
            $cuda = $rels.assets | Where-Object name -match '^whisper-(cublas-12[\d.]*-bin|bin-win-cuda-12[\d.]*)-x64\.zip$' | Select-Object -First 1
            if ($cuda) { $asset = $cuda.name; $assetUrl = $cuda.browser_download_url; Write-Host "  NVIDIA ($($gpu[0].Name)) → CUDA-versioon" }
        } catch { Write-Warning "GitHubi API ei vastanud ($_) – võtan CPU-versiooni" }
    }
    if (-not $assetUrl) {
        # vX.Y.Z siltidel pole binaare; need on bNNNN väljalasetes
        try {
            $rels = Invoke-RestMethod 'https://api.github.com/repos/ggml-org/whisper.cpp/releases?per_page=20' -Headers @{ 'User-Agent' = 'videotrans-install' }
            $assetUrl = ($rels.assets | Where-Object name -eq 'whisper-bin-x64.zip' | Select-Object -First 1).browser_download_url
        } catch { }
        if (-not $assetUrl) { $assetUrl = 'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip' }
    }
    $zip = Join-Path $env:TEMP $asset
    $tmp = Join-Path $env:TEMP 'videotrans-whisper'
    if (Test-Path $zip) { Remove-Item -Force $zip }
    Download $assetUrl $zip
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive $zip $tmp
    $cli = Get-ChildItem $tmp -Recurse -Filter 'whisper-cli.exe' | Select-Object -First 1
    if (-not $cli) { throw "whisper-cli.exe puudub arhiivis $asset" }
    New-Item -ItemType Directory -Force $Whisper | Out-Null
    Copy-Item (Join-Path $cli.DirectoryName '*') $Whisper -Recurse -Force
    Remove-Item -Recurse -Force $tmp, $zip
}

# --- mudelid ------------------------------------------------------------------------------------------
New-Item -ItemType Directory -Force $Models | Out-Null
Write-Host "→ Mudelid ($Models)"
Download 'https://huggingface.co/TalTechNLP/whisper-large-v3-turbo-et-verbatim-2604/resolve/main/ggml/ggml-model.bin' (Join-Path $Models 'taltech-et-verbatim-ggml.bin')
Download 'https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin' (Join-Path $Models 'ggml-silero-v6.2.0.bin')
if ($MultiLang) {
    Download 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin' (Join-Path $Models 'ggml-large-v3-turbo-q5_0.bin')
}

# --- otseteed: töölaud (lohista videod peale) ja „Saada“ menüü ----------------------------------------
Write-Host '→ Otseteed'
$shell = New-Object -ComObject WScript.Shell
$targets = @(
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Videotrans.lnk'),
    (Join-Path ([Environment]::GetFolderPath('SendTo')) 'Videotrans.lnk')
)
foreach ($lnk in $targets) {
    $s = $shell.CreateShortcut($lnk)
    $s.TargetPath = $Exe
    $s.Arguments = '--notify --reveal --choose --pause-on-error'
    $s.WorkingDirectory = $HOME
    $s.IconLocation = "$env:SystemRoot\System32\imageres.dll,18"
    $s.Description = 'videotrans: video → subtiitrid, transkriptsioon ja kokkuvõte'
    $s.Save()
    Write-Host "  ✓ $lnk"
}

# --- Claude Code (valikuline) -------------------------------------------------------------------------
if (-not (Have 'claude')) {
    Write-Host ''
    Write-Host 'Kokkuvõtte ja video-analüüsi jaoks paigalda Claude Code ja logi sisse:'
    Write-Host '  irm https://claude.ai/install.ps1 | iex'
    Write-Host '  claude    (esimesel käivitusel logi sisse)'
}

Write-Host ''
& $Exe doctor
Write-Host ''
Write-Host 'Valmis. Lohista video töölaual ikoonile „Videotrans“ või paremklõps → Saada → Videotrans.'
Write-Host 'Terminalis (uues aknas): videotrans video.mp4'
