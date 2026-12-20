# Takes a screenshot of a page with headless Edge (no extra install). Used with the demo data only.
#
#   powershell -File scripts\screenshot.ps1 -Url http://127.0.0.1:8791/jobs/1 -Out C:\temp\job.png -W 1440 -H 900
#
# Headless Edge leaves a blank strip at the bottom of the image; crop it if it matters.
param([string]$Url, [string]$Out, [int]$W = 1440, [int]$H = 900)
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw "Microsoft Edge wasn't found." }
$profileDir = Join-Path $env:TEMP "offerloop-shot-profile"
$p = Start-Process $edge -ArgumentList "--headless=new", "--disable-gpu", "--user-data-dir=$profileDir", "--window-size=$W,$H",
    "--virtual-time-budget=4000", "--screenshot=$Out", $Url -PassThru
Wait-Process -Id $p.Id -Timeout 60
