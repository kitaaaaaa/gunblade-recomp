# Installer behind install.bat. Checks Python, imports and checks the ROMs, gets the compiler and SDL3 when they are
# missing (asks before downloading), then builds gunblade.exe in the project folder with tools/build.py.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the progress bar makes Invoke-WebRequest very slow on big files
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Ask-YesNo($question) {
    while ($true) {
        $a = Read-Host "$question (y/n)"
        if ($null -eq $a) { return $false }
        $a = $a.Trim().ToLower()
        if ($a -eq 'y' -or $a -eq 'yes') { return $true }
        if ($a -eq 'n' -or $a -eq 'no') { return $false }
    }
}

# ---------------- Python ----------------
$py = $null; $pyPre = @()
foreach ($c in @(@('py', '-3'), @('python', $null))) {
    $pre = @($c[1] | Where-Object { $_ })
    try {
        $v = & $c[0] @pre --version 2>&1
        if ($LASTEXITCODE -eq 0 -and "$v" -match 'Python 3\.(\d+)' -and [int]$Matches[1] -ge 8) { $py = $c[0]; $pyPre = $pre; break }
    } catch { }
}
if (-not $py) {
    Write-Host 'Python 3 (3.8 or newer) is needed to build the game. Install it from https://www.python.org/downloads/'
    Write-Host '(tick "Add python.exe to PATH"), then run install.bat again.'
    exit 1
}
function Py { & $py @pyPre @args }

# ---------------- ROMs ----------------
Py tools/build.py check | Out-Null
if ($LASTEXITCODE -ne 0) {
    $found = @('gunblade.zip', 'roms\gunblade.zip') | Where-Object { Test-Path -LiteralPath (Join-Path $root $_) -PathType Leaf }
    if ($found) {
        Write-Host "Importing ROMs from $($found -join ', ') ..."
        Py tools/build.py import @($found | ForEach-Object { Join-Path $root $_ })
    }
}
while ($true) {
    Py tools/build.py check | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Host 'ROMs OK (roms\gunblade)'; break }
    Write-Host ''
    Write-Host 'Gunblade NY ROMs: give the zip file(s) or folder(s) holding them: gunblade.zip, the MAME set (Revision A).'
    Write-Host 'Several can be given separated by ;  Files are found by checksum, any name. Empty answer to stop.'
    $paths = Read-Host 'ROM zip(s) or folder(s)'
    if ($null -eq $paths -or -not $paths.Trim()) {
        Write-Host 'Stopped: ROMs not found. Put gunblade.zip next to install.bat and run it again.'
        exit 1
    }
    Py tools/build.py import @($paths.Split(';') | ForEach-Object { $_.Trim().Trim('"') } | Where-Object { $_ })
}

# ---------------- compiler and SDL3 ----------------
# $nameOf: the asset's file name from the release tag, used when the GitHub API refuses (60 requests an hour per address)
function Get-Release($repo, $pattern, $nameOf) {
    try {
        $r = Invoke-RestMethod -UseBasicParsing "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'installer' }
        $a = $r.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
        if ($a) { return $a }
    } catch { }
    # no API: the latest tag from the releases page's redirect, the asset name from the tag
    $q = [Net.HttpWebRequest]::Create("https://github.com/$repo/releases/latest")
    $q.AllowAutoRedirect = $false; $q.UserAgent = 'installer'
    $resp = $q.GetResponse(); $loc = $resp.Headers['Location']; $resp.Close()
    if ($loc -notmatch '/releases/tag/([^/]+)$') { throw "could not find the latest release of $repo" }
    $tag = $Matches[1]; $name = & $nameOf $tag
    $url = "https://github.com/$repo/releases/download/$tag/$name"
    $h = [Net.HttpWebRequest]::Create($url); $h.Method = 'HEAD'; $h.UserAgent = 'installer'
    try { $hr = $h.GetResponse(); $size = $hr.ContentLength; $hr.Close() } catch { throw "no download $name in $repo ($tag)" }
    return [pscustomobject]@{ name = $name; size = $size; browser_download_url = $url }
}
function Get-Zip($asset, $dest) {
    $tmp = Join-Path $env:TEMP $asset.name
    Write-Host "Downloading $($asset.name) ..."
    Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $tmp
    Write-Host "Unpacking into $dest ..."
    New-Item -ItemType Directory -Force $dest | Out-Null
    Expand-Archive -Force $tmp $dest
    Remove-Item $tmp
}

# a compiler already on this PC (CLANG_DIR, tools\, PATH, Program Files\LLVM, Visual Studio's clang): each one found
# is test-built with, so one that cannot build here (an MSVC clang without Visual Studio) does not count
Write-Host ''
Write-Host 'Looking for a compiler on this PC ...'
Py tools/build.py findcc
if ($LASTEXITCODE -ne 0) {
    $a = Get-Release 'mstorsjo/llvm-mingw' 'ucrt-x86_64\.zip$' { param($t) "llvm-mingw-$t-ucrt-x86_64.zip" }
    $mb = [math]::Round($a.size / 1MB)
    Write-Host ''
    Write-Host "A compiler is needed: LLVM (clang, the llvm-mingw build: no Visual Studio needed), $($a.name), $mb MB,"
    Write-Host "from github.com/mstorsjo/llvm-mingw, into tools\."
    if (-not (Ask-YesNo 'Download it now?')) { Write-Host 'Stopped: no compiler.'; exit 1 }
    Get-Zip $a (Join-Path $root 'tools')
    $d = Get-ChildItem (Join-Path $root 'tools') -Directory -Filter 'llvm-mingw*' | Select-Object -First 1
    if ($d -and $d.Name -ne 'llvm-mingw') { Rename-Item $d.FullName 'llvm-mingw' }
}
if (-not (Get-ChildItem -ErrorAction SilentlyContinue (Join-Path $root 'tools\sdl3') -Directory -Filter 'SDL3-*' | Where-Object { (Test-Path (Join-Path $_.FullName 'include\SDL3\SDL.h')) -and (Test-Path (Join-Path $_.FullName 'lib\x64\SDL3.lib')) })) {
    $a = Get-Release 'libsdl-org/SDL' '^SDL3-devel-3[\d.]+-VC\.zip$' { param($t) "SDL3-devel-$($t -replace '^release-', '')-VC.zip" }
    $mb = [math]::Round($a.size / 1MB, 1)
    Write-Host ''
    Write-Host "SDL3 (sound) is needed: $($a.name), $mb MB, from github.com/libsdl-org/SDL, into tools\sdl3."
    if (-not (Ask-YesNo 'Download it now?')) { Write-Host 'Stopped: no SDL3.'; exit 1 }
    Get-Zip $a (Join-Path $root 'tools\sdl3')
}

# ---------------- build ----------------
Write-Host ''
Write-Host 'Building gunblade.exe (a few minutes) ...'
Py tools/build.py build
if ($LASTEXITCODE -ne 0) { Write-Host 'Build failed (see above).'; exit 1 }
Write-Host ''
Write-Host "Done: gunblade.exe in $root"
Write-Host 'Run it from this folder (it reads roms\gunblade and keeps settings in nvram\). Run install.bat again to rebuild.'
