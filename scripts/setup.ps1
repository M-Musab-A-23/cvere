<#
.SYNOPSIS
Set up CVere for development on Windows (PowerShell 5.1 or PowerShell 7).

.DESCRIPTION
Checks Python 3.13 and Node 22, creates .venv, installs the backend and dev requirements, runs
`npm ci` in frontend\, copies .env.example to .env if there is no .env, migrates the database and
checks that Ollama is reachable and has the configured model. Running it again only does what is
missing: packages are reinstalled only when a requirements file or package-lock.json changed
since the last run (or with -Force).

If scripts are blocked on this machine, run it as:
    powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

.PARAMETER Force
Reinstall the Python and Node packages even if nothing changed.

.PARAMETER Python
The Python 3.13 interpreter to use, if it is not found on its own.

.EXAMPLE
.\scripts\setup.ps1
#>
[CmdletBinding()]
param(
    [switch]$Force,
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$RequiredPython = "3.13"
$RequiredNodeMajor = 22

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Write-Step([string]$Text) { Write-Host ""; Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "    ok: $Text" -ForegroundColor Green }
function Write-Warn([string]$Text) { Write-Host "    warning: $Text" -ForegroundColor Yellow }
function Stop-Setup([string]$Text) {
    Write-Host ""
    Write-Host "Setup stopped: $Text" -ForegroundColor Red
    exit 1
}

# Run a native command and stop if it fails ($ErrorActionPreference does not cover exit codes).
function Invoke-Checked([string]$What, [scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { Stop-Setup "$What failed (exit code $LASTEXITCODE)." }
}

function Get-Checksum([string[]]$Paths) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $bytes = New-Object System.Collections.Generic.List[byte]
    foreach ($path in $Paths) { $bytes.AddRange([System.IO.File]::ReadAllBytes((Join-Path $Root $path))) }
    return ([System.BitConverter]::ToString($sha.ComputeHash($bytes.ToArray()))).Replace("-", "").ToLower()
}

function Get-PythonVersion([string[]]$Command) {
    try {
        $exe = $Command[0]
        $rest = @()
        if ($Command.Length -gt 1) { $rest = $Command[1..($Command.Length - 1)] }
        $out = & $exe @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0) { return ($out | Select-Object -First 1).Trim() }
    } catch { }
    return $null
}

# ---------- Python ----------
Write-Step "Python $RequiredPython"
$candidates = @()
if ($Python) { $candidates += , @($Python) }
$candidates += , @("py", "-$RequiredPython")   # the Windows launcher
$candidates += , @("python")
$candidates += , @("python3")
$PyCommand = $null
foreach ($candidate in $candidates) {
    if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
    if ((Get-PythonVersion $candidate) -eq $RequiredPython) { $PyCommand = $candidate; break }
}
if (-not $PyCommand) {
    Stop-Setup ("Python $RequiredPython was not found. Install it from https://www.python.org/downloads/ " +
        "(tick 'Add python.exe to PATH'), or: winget install Python.Python.3.13. " +
        "Or pass -Python C:\path\to\python.exe.")
}
$PyExe = $PyCommand[0]
$PyArgs = @()
if ($PyCommand.Length -gt 1) { $PyArgs = $PyCommand[1..($PyCommand.Length - 1)] }
$PyVersionText = & $PyExe @PyArgs --version
Write-Ok "$PyVersionText ($($PyCommand -join ' '))"

# ---------- Node ----------
Write-Step "Node $RequiredNodeMajor"
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Stop-Setup "Node.js was not found. Install Node $RequiredNodeMajor LTS from https://nodejs.org/ or: winget install OpenJS.NodeJS.LTS"
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Stop-Setup "npm was not found; it comes with Node.js. Reinstall Node $RequiredNodeMajor."
}
$NodeVersion = (& node --version).Trim()
$NodeMajor = [int]($NodeVersion.TrimStart("v").Split(".")[0])
if ($NodeMajor -lt $RequiredNodeMajor) {
    Stop-Setup "Node $NodeVersion is too old; Node $RequiredNodeMajor is needed (CI uses $RequiredNodeMajor)."
} elseif ($NodeMajor -ne $RequiredNodeMajor) {
    Write-Warn "Node $NodeVersion found; CI uses Node $RequiredNodeMajor. It will probably work."
} else {
    Write-Ok "Node $NodeVersion"
}

# ---------- virtual environment ----------
Write-Step "Virtual environment (.venv)"
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    # PowerShell 7 on Linux or macOS (unusual, but harmless to support)
    $unixPy = Join-Path $Root ".venv/bin/python"
    if (Test-Path $unixPy) { $VenvPy = $unixPy }
}
if (Test-Path $VenvPy) {
    $venvVersion = Get-PythonVersion @($VenvPy)
    if ($venvVersion -ne $RequiredPython) {
        Stop-Setup ".venv uses Python $venvVersion, not $RequiredPython. Delete the .venv folder and run this script again."
    }
    Write-Ok ".venv already exists"
} else {
    Invoke-Checked "Creating .venv" { & $PyExe @PyArgs -m venv .venv }
    $VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path $VenvPy)) { $VenvPy = Join-Path $Root ".venv/bin/python" }
    Write-Ok "created .venv"
}

# ---------- Python packages ----------
Write-Step "Backend and dev requirements"
$ReqStamp = Join-Path $Root ".venv\.cvere-requirements.sha256"
$ReqHash = Get-Checksum @("backend\requirements.txt", "backend\requirements-dev.txt")
if ((-not $Force) -and (Test-Path $ReqStamp) -and ((Get-Content $ReqStamp -Raw).Trim() -eq $ReqHash)) {
    Write-Ok "up to date (the requirements files have not changed)"
} else {
    Invoke-Checked "Upgrading pip" { & $VenvPy -m pip install --quiet --upgrade pip }
    Invoke-Checked "Installing the requirements" { & $VenvPy -m pip install --quiet -r backend\requirements-dev.txt }
    Set-Content -Path $ReqStamp -Value $ReqHash -Encoding ascii
    Write-Ok "installed backend\requirements-dev.txt (includes backend\requirements.txt)"
}

# ---------- Node packages ----------
Write-Step "Frontend packages (npm ci)"
$NpmStamp = Join-Path $Root "frontend\node_modules\.cvere-lock.sha256"
$NpmHash = Get-Checksum @("frontend\package-lock.json")
if ((-not $Force) -and (Test-Path $NpmStamp) -and ((Get-Content $NpmStamp -Raw).Trim() -eq $NpmHash)) {
    Write-Ok "up to date (package-lock.json has not changed)"
} else {
    Push-Location (Join-Path $Root "frontend")
    try {
        Invoke-Checked "npm ci" { & npm ci --no-audit --no-fund --loglevel=error }
    } finally {
        Pop-Location
    }
    Set-Content -Path $NpmStamp -Value $NpmHash -Encoding ascii
    Write-Ok "installed frontend\node_modules"
}

# ---------- .env ----------
Write-Step "Configuration (.env)"
if (Test-Path (Join-Path $Root ".env")) {
    Write-Ok ".env already exists; left as it is"
} else {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
    Write-Ok "copied .env.example to .env (edit it to change the database or the model)"
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data\uploads") | Out-Null

# ---------- database ----------
Write-Step "Database migrations (alembic upgrade head)"
& $VenvPy -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Stop-Setup ("The migration failed. If cvere.db was made before the migrations existed, delete it " +
        "once and run this script again (see the README, Database).")
}
Write-Ok "database is at the newest revision"

# ---------- Ollama ----------
Write-Step "Local model (Ollama)"
# The values the backend will use: the environment wins over .env, as in backend\app\config.py.
$LlmBaseUrl = (& $VenvPy -c "from backend.app.config import settings; print(settings.llm_base_url)").Trim().TrimEnd("/")
$LlmModel = (& $VenvPy -c "from backend.app.config import settings; print(settings.llm_model)").Trim()
$OllamaOk = $false
$tags = $null
try {
    $tags = Invoke-RestMethod -Uri "$LlmBaseUrl/api/tags" -TimeoutSec 3 -UseBasicParsing
} catch {
    $tags = $null
}
if ($null -eq $tags) {
    Write-Warn "Ollama does not answer at $LlmBaseUrl. Install it from https://ollama.com, start it"
    Write-Warn "(the Ollama app, or 'ollama serve'), then pull the model:"
    Write-Host ""
    Write-Host "        ollama pull $LlmModel"
    Write-Host ""
    Write-Warn "Without it the app still runs: rubrics, assessments and kits use their fallbacks."
} else {
    $names = @($tags.models | ForEach-Object { $_.name })
    $wanted = $LlmModel
    if ($wanted -notmatch ":") { $wanted = "$($wanted):latest" }
    if (($names -contains $wanted) -or ($names -contains $LlmModel)) {
        Write-Ok "Ollama answers at $LlmBaseUrl and has $LlmModel"
        $OllamaOk = $true
    } else {
        Write-Warn "Ollama answers at $LlmBaseUrl but the model $LlmModel is not pulled. Run:"
        Write-Host ""
        Write-Host "        ollama pull $LlmModel"
        Write-Host ""
    }
}

# ---------- next steps ----------
Write-Step "Setup finished"
Write-Host @"
Next steps:

  1. Create your first admin (the password is asked for on the terminal):
       .venv\Scripts\python -m backend.app.cli create-user --email you@example.com --name "Your Name" --role admin
     or load the synthetic demo data instead (see docs\demo-guide.md):
       .venv\Scripts\python -m scripts.seed_demo --yes

  2. Start the backend and the frontend together (Ctrl+C stops both):
       .\scripts\dev.ps1

  3. Open http://localhost:5173 (API docs: http://localhost:8000/docs)

  Tests:  .venv\Scripts\python -m pytest backend -q      and   cd frontend; npm test
"@
if (-not $OllamaOk) {
    Write-Host ""
    Write-Host "  Remember the model: ollama pull $LlmModel"
}
