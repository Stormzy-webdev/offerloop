# Regenerate the frontend's analysis types from the Pydantic schema.
#
#   powershell -ExecutionPolicy Bypass -File scripts\gen_types.ps1
#
# Run this after changing backend/offerloop/ai/schema.py. Commit both
# generated files. The backend tests fail if you forget.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root "backend\.venv\Scripts\python.exe"

Push-Location (Join-Path $root "backend")
try { & $python -m offerloop.ai.export_schema } finally { Pop-Location }

npm --prefix (Join-Path $root "frontend") run -s gen:types
Write-Host "Updated frontend/src/api/analysis.schema.json and types.gen.ts"
