# Turns on the local pre-push hook: it runs scripts/check_leaks.py (both layers) before every push and
# blocks the push if anything private is about to leave. Git hooks are not committed, so run this once
# per clone:  powershell -ExecutionPolicy Bypass -File scripts\install_hooks.ps1
$ErrorActionPreference = "Stop"
$root = (git -C $PSScriptRoot rev-parse --show-toplevel).Trim()
$hook = Join-Path $root ".git\hooks\pre-push"

# Git for Windows runs hooks with sh, so this is a shell script with LF line endings and no BOM.
$text = @'
#!/bin/sh
# Installed by scripts/install_hooks.ps1. Git passes the refs being pushed on stdin.
root=$(git rev-parse --show-toplevel)
py="$root/backend/.venv/Scripts/python.exe"
[ -x "$py" ] || py="py"
exec "$py" -X utf8 "$root/scripts/check_leaks.py" --pre-push
'@
$text = $text -replace "`r`n", "`n"
[IO.File]::WriteAllText($hook, $text + "`n", (New-Object Text.UTF8Encoding $false))
Write-Host "Installed $hook"
