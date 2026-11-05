<#
.SYNOPSIS
Start the CVere backend (uvicorn, port 8000) and frontend (Vite, port 5173) together.

.DESCRIPTION
Both run in this console. Ctrl+C stops both, including the processes they started (uvicorn's
reloader and Vite's esbuild). If either one stops on its own, the other is stopped too.
Run scripts\setup.ps1 first.

If scripts are blocked on this machine, run it as:
    powershell -ExecutionPolicy Bypass -File scripts\dev.ps1

.PARAMETER BackendPort
The backend port (default 8000). The frontend forwards /api to port 8000, so change it only if
you also change frontend\vite.config.js.
#>
[CmdletBinding()]
param(
    [int]$BackendPort = 8000
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$OnWindows = ($env:OS -eq "Windows_NT")
if ($OnWindows) {
    $VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
    $Npm = "npm.cmd"
} else {
    $VenvPy = Join-Path $Root ".venv/bin/python"
    $Npm = "npm"
}
if (-not (Test-Path $VenvPy)) {
    Write-Host "No .venv found. Run scripts\setup.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $Root "frontend\node_modules"))) {
    Write-Host "No frontend\node_modules found. Run scripts\setup.ps1 first." -ForegroundColor Red
    exit 1
}

function Stop-Tree([System.Diagnostics.Process]$Process) {
    if ($null -eq $Process -or $Process.HasExited) { return }
    if ($OnWindows) {
        # /T stops the children too (uvicorn's worker, node and esbuild).
        & taskkill.exe /PID $Process.Id /T /F 2>&1 | Out-Null
    } else {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "CVere is starting:" -ForegroundColor Cyan
Write-Host "  backend   http://localhost:$BackendPort   (API docs: http://localhost:$BackendPort/docs)"
Write-Host "  frontend  http://localhost:5173"
Write-Host "Backend lines come from uvicorn (INFO: ...), frontend lines from Vite."
Write-Host "Press Ctrl+C to stop both."
Write-Host ""

$backend = $null
$frontend = $null
try {
    $backend = Start-Process -FilePath $VenvPy -NoNewWindow -PassThru -WorkingDirectory $Root `
        -ArgumentList @("-m", "uvicorn", "backend.app.main:app", "--reload", "--port", "$BackendPort")
    $frontend = Start-Process -FilePath $Npm -NoNewWindow -PassThru `
        -WorkingDirectory (Join-Path $Root "frontend") -ArgumentList @("run", "dev")

    # Ctrl+C ends this loop and runs the finally block below.
    while (-not $backend.HasExited -and -not $frontend.HasExited) {
        Start-Sleep -Milliseconds 500
    }
    if ($backend.HasExited) {
        Write-Host "The backend stopped; stopping the frontend too." -ForegroundColor Yellow
    } else {
        Write-Host "The frontend stopped; stopping the backend too." -ForegroundColor Yellow
    }
} finally {
    Write-Host ""
    Write-Host "Stopping the backend and the frontend..." -ForegroundColor Cyan
    Stop-Tree $backend
    Stop-Tree $frontend
    Write-Host "Stopped."
}
