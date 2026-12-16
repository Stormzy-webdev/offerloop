# Developer mode with live reload.
#
#   powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
#
# Starts the FastAPI backend (restarts when Python files change) and the Vite
# dev server (updates the page when frontend files change). Open
# http://127.0.0.1:5173 . Vite forwards /api calls to the backend.
# Press Ctrl+C to stop both.
#
# This is for working on the code. Day-to-day use goes through the desktop
# icon instead, which serves the built frontend from the backend on one port.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root "backend\.venv\Scripts\python.exe"
$backendPort = 8765

if (-not (Test-Path $python)) {
    Write-Error "No virtual environment found at backend\.venv. Run the setup script first."
}

$env:OFFERLOOP_DEV_BACKEND_PORT = "$backendPort"

$backend = Start-Process -FilePath $python -NoNewWindow -PassThru -ArgumentList @(
    "-m", "uvicorn", "offerloop.main:app",
    "--app-dir", "backend",
    "--host", "127.0.0.1", "--port", "$backendPort",
    "--reload", "--reload-dir", "backend\offerloop"
) -WorkingDirectory $root

try {
    Write-Host "Backend: http://127.0.0.1:$backendPort   Frontend: http://127.0.0.1:5173"
    npm --prefix (Join-Path $root "frontend") run dev
}
finally {
    # uvicorn's reloader runs the app in a child process, so stop the whole
    # process tree, not just the parent.
    taskkill /PID $backend.Id /T /F | Out-Null
}
