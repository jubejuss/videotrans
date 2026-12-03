# Windows x64: whisper.cpp (CPU, ametlik väljalase) ja staatiline ffmpeg/ffprobe → packaging\bin\.
# NVIDIA (CUDA) versiooni saab rakenduses hiljem juurde laadida (Mudelid…).
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location $PSScriptRoot
$v = @{}
Get-Content versions.env | Where-Object { $_ -match '^\s*([A-Z_]+)=(.+)$' } | ForEach-Object { $v[$Matches[1]] = $Matches[2].Trim() }
$Bin = Join-Path $PSScriptRoot 'bin'
$Work = Join-Path $PSScriptRoot 'build-tools'
New-Item -ItemType Directory -Force $Bin, $Work | Out-Null

if (-not (Test-Path (Join-Path $Bin 'whisper-cli.exe'))) {
    Write-Host "→ whisper.cpp $($v.WHISPER_WIN_RELEASE)"
    $zip = Join-Path $Work 'whisper-bin-x64.zip'
    Invoke-WebRequest "https://github.com/ggml-org/whisper.cpp/releases/download/$($v.WHISPER_WIN_RELEASE)/whisper-bin-x64.zip" -OutFile $zip
    $tmp = Join-Path $Work 'whisper'
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive $zip $tmp
    $cli = Get-ChildItem $tmp -Recurse -Filter 'whisper-cli.exe' | Select-Object -First 1
    if (-not $cli) { throw 'whisper-cli.exe puudub arhiivis' }
    Copy-Item $cli.FullName $Bin
    Get-ChildItem $cli.DirectoryName -Filter '*.dll' | Where-Object { $_.Name -notmatch '^SDL2' } | Copy-Item -Destination $Bin
    Invoke-WebRequest "https://raw.githubusercontent.com/ggml-org/whisper.cpp/$($v.WHISPER_CPP_TAG)/LICENSE" -OutFile (Join-Path $Bin 'LICENSE-whisper.cpp.txt')
}
foreach ($t in 'ffmpeg', 'ffprobe') {
    $dest = Join-Path $Bin "$t.exe"
    if (-not (Test-Path $dest)) {
        Write-Host "→ $t ($($v.FFMPEG_STATIC_TAG))"
        Invoke-WebRequest "https://github.com/eugeneware/ffmpeg-static/releases/download/$($v.FFMPEG_STATIC_TAG)/$t-win32-x64" -OutFile $dest
    }
}
Invoke-WebRequest "https://github.com/eugeneware/ffmpeg-static/releases/download/$($v.FFMPEG_STATIC_TAG)/win32-x64.LICENSE" -OutFile (Join-Path $Bin 'LICENSE-ffmpeg.txt')
& (Join-Path $Bin 'ffmpeg.exe') -hide_banner -version | Select-Object -First 1
Get-ChildItem $Bin | Format-Table Name, Length
