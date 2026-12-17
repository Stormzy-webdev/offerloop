# One-time setup for Offerloop. Safe to run again: each step skips what's already done.
#
#   powershell -ExecutionPolicy Bypass -File launcher\setup.ps1 -WhatIf   # only show what it would do
#   powershell -ExecutionPolicy Bypass -File launcher\setup.ps1           # do it
#
# Everything installs inside the project folder (backend\.venv and
# frontend\node_modules). Nothing is installed globally and no browser is
# downloaded: PDFs are printed with the Edge that comes with Windows.

param([switch]$WhatIf)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root "backend\.venv"
$python = Join-Path $venv "Scripts\python.exe"
$pythonw = Join-Path $venv "Scripts\pythonw.exe"
$frontend = Join-Path $root "frontend"
$icon = Join-Path $PSScriptRoot "offerloop.ico"
$launcher = Join-Path $PSScriptRoot "launch.pyw"
$shortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "Offerloop.lnk"

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Plan($text) { Write-Host "   would: $text" -ForegroundColor Yellow }
function Done($text) { Write-Host "   ok: $text" -ForegroundColor Green }
function Fail($text) { Write-Host "   problem: $text" -ForegroundColor Red; exit 1 }

if ($WhatIf) { Write-Host "Dry run: nothing will be changed." -ForegroundColor Yellow }

# ---- 1. What must already be on this PC ----------------------------------------
Step "Checking what's installed"
try { $pyVersion = & py -3.12 --version 2>$null } catch { $pyVersion = $null }
if (-not $pyVersion) { Fail "Python 3.12 not found. Install it from python.org (tick 'py launcher'), then run this again." }
Done $pyVersion
try { $nodeVersion = & node --version 2>$null } catch { $nodeVersion = $null }
if (-not $nodeVersion) { Fail "Node.js not found. Install the LTS version from nodejs.org, then run this again." }
if ([int]($nodeVersion.TrimStart("v").Split(".")[0]) -lt 20) { Fail "Node $nodeVersion is too old; Offerloop needs Node 20 or newer." }
Done "Node $nodeVersion"
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($edge) { Done "Edge found (used in the background to print CV PDFs)" } else { Fail "Microsoft Edge not found. It prints the CV PDFs; reinstall it from microsoft.com/edge." }
if (Get-Command claude -ErrorAction SilentlyContinue) { Done "Claude Code found" }
else { Write-Host "   note: Claude Code (claude) not found. Analyses need it, or use the Manual option." -ForegroundColor Yellow }

# ---- 2. Python packages, inside backend\.venv ----------------------------------
Step "Python packages (backend\.venv)"
if (Test-Path $python) { Done "virtual environment exists" }
elseif ($WhatIf) { Plan "create backend\.venv with Python 3.12" }
else { & py -3.12 -m venv $venv; Done "created backend\.venv" }
if ($WhatIf) { Plan "pip install -r backend\requirements.txt (first time: about 120 MB download, about 400 MB on disk; Playwright is most of it)" }
else {
    & $python -m pip install --disable-pip-version-check --quiet -r (Join-Path $root "backend\requirements.txt")
    if ($LASTEXITCODE -ne 0) { Fail "pip install failed (see the messages above)." }
    Done "packages up to date"
}

# ---- 3. Frontend: packages and build --------------------------------------------
Step "Frontend (frontend\node_modules, frontend\dist)"
if ($WhatIf) {
    Plan "npm install in frontend (first time: about 30 MB download, about 110 MB on disk)"
    Plan "npm run build (makes frontend\dist, which the backend serves)"
} else {
    npm --prefix $frontend install --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) { Fail "npm install failed (see the messages above)." }
    npm --prefix $frontend run build --silent
    if ($LASTEXITCODE -ne 0) { Fail "The frontend build failed (see the messages above)." }
    Done "frontend built"
}

# ---- 4. Icon and desktop shortcut --------------------------------------------------
Step "Desktop shortcut"
if (Test-Path $icon) { Done "icon exists" }
elseif ($WhatIf) { Plan "draw the icon (launcher\offerloop.ico)" }
else { & $python (Join-Path $PSScriptRoot "make_icon.py"); Done "icon drawn" }
if ($WhatIf) { Plan "create or update $shortcut (runs launch.pyw with pythonw, no console window)" }
else {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($shortcut)
    $link.TargetPath = $pythonw
    $link.Arguments = '"' + $launcher + '"'
    $link.WorkingDirectory = $root
    $link.IconLocation = $icon
    $link.Description = "Offerloop"
    $link.Save()
    Done "shortcut on the desktop: Offerloop"
}

if ($WhatIf) { Write-Host "`nDry run finished. Run again without -WhatIf to do it." -ForegroundColor Yellow }
else { Write-Host "`nSetup finished. Double-click Offerloop on your desktop." -ForegroundColor Green }
