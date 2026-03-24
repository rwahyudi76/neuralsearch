#Requires -RunAsAdministrator
<#
.SYNOPSIS
    NeuralSearch one-command installer for Windows 10/11
.DESCRIPTION
    Installs Docker Desktop, Python, Go, Node.js via winget,
    clones the repo, downloads the embedding model, and starts all services.
.EXAMPLE
    .\scripts\deploy.ps1
#>

$ErrorActionPreference = "Stop"

# ── Colors / helpers ─────────────────────────────────────────
function Write-Step  { Write-Host "`n── $args ─────────────────────" -ForegroundColor Cyan }
function Write-Ok    { Write-Host "✓  $args" -ForegroundColor Green }
function Write-Info  { Write-Host "→  $args" -ForegroundColor Blue }
function Write-Warn  { Write-Host "⚠  $args" -ForegroundColor Yellow }
function Write-Err   { Write-Host "✗  $args" -ForegroundColor Red; exit 1 }

function Test-Command($cmd) { $null -ne (Get-Command $cmd -ErrorAction SilentlyContinue) }

function Wait-DockerHealthy($service, $maxSeconds = 60) {
    $elapsed = 0
    while ($elapsed -lt $maxSeconds) {
        $status = docker compose ps $service --format json | ConvertFrom-Json | Select-Object -First 1
        if ($status.Health -eq "healthy") { break }
        Start-Sleep 3; $elapsed += 3
    }
    if ($elapsed -ge $maxSeconds) { Write-Err "$service did not become healthy in time" }
    Write-Ok "$service is healthy"
}

# ── Step 1: Package manager ───────────────────────────────────
Write-Step "1/8  Package manager"

$useWinget = Test-Command winget
$useChoco  = Test-Command choco

if (-not $useWinget -and -not $useChoco) {
    Write-Info "Installing Chocolatey..."
    Set-ExecutionPolicy Bypass -Scope Process -Force
    [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072
    Invoke-Expression ((New-Object System.Net.WebClient).DownloadString('https://chocolatey.org/install.ps1'))
    $useChoco = $true
}

if ($useWinget)  { Write-Ok "Using winget"  }
else              { Write-Ok "Using Chocolatey" }

function Install-Tool($wingetId, $chocoId, $displayName) {
    Write-Info "Installing $displayName..."
    if ($useWinget) { winget install --id $wingetId --silent --accept-package-agreements --accept-source-agreements }
    else            { choco install $chocoId -y }
}

# ── Step 2: Required tools ────────────────────────────────────
Write-Step "2/8  System dependencies"

# Git
if (-not (Test-Command git)) {
    Install-Tool "Git.Git" "git" "Git"
    $env:PATH += ";C:\Program Files\Git\cmd"
}
Write-Ok "git $(git --version)"

# Docker Desktop
if (-not (Test-Command docker)) {
    Write-Info "Installing Docker Desktop..."
    Install-Tool "Docker.DockerDesktop" "docker-desktop" "Docker Desktop"
    Write-Warn "Docker Desktop installed. Please START Docker Desktop manually, then re-run this script."
    Write-Warn "Start Menu → Docker Desktop → wait for whale icon in system tray."
    exit 0
}

# Wait for Docker daemon
Write-Info "Waiting for Docker daemon..."
$dockerReady = $false
for ($i = 0; $i -lt 30; $i++) {
    if ((docker info 2>$null) -ne $null) { $dockerReady = $true; break }
    Start-Sleep 3
}
if (-not $dockerReady) { Write-Err "Docker daemon is not running. Start Docker Desktop first." }
Write-Ok "Docker $(docker --version)"

# Python 3.10+
if (-not (Test-Command python)) {
    Install-Tool "Python.Python.3.12" "python312" "Python 3.12"
    $env:PATH += ";$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts"
}
$pyVer = python --version
Write-Ok $pyVer

# Go
if (-not (Test-Command go)) {
    Install-Tool "GoLang.Go" "golang" "Go"
    $env:PATH += ";C:\Program Files\Go\bin"
}
Write-Ok "$(go version)"

# Node.js 18+
if (-not (Test-Command node)) {
    Install-Tool "OpenJS.NodeJS.LTS" "nodejs-lts" "Node.js LTS"
    $env:PATH += ";C:\Program Files\nodejs"
}
Write-Ok "Node.js $(node --version)"

# Refresh PATH from registry
$env:PATH = [System.Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("PATH", "User")

# ── Step 3: Repository ────────────────────────────────────────
Write-Step "3/8  Repository"

$repoDir = if ($env:NEURALSEARCH_DIR) { $env:NEURALSEARCH_DIR } else { "$env:USERPROFILE\neuralsearch" }

if (Test-Path "$repoDir\.git") {
    Write-Info "Pulling latest changes..."
    git -C $repoDir pull --rebase --autostash
    Write-Ok "Repository up to date"
} else {
    $cloneUrl = if ($env:NEURALSEARCH_REPO) { $env:NEURALSEARCH_REPO } else { "https://gitlab.com/w11ga/neuralsearch.git" }
    Write-Info "Cloning $cloneUrl → $repoDir..."
    git clone $cloneUrl $repoDir
    Write-Ok "Cloned to $repoDir"
}
Set-Location $repoDir

# ── Step 4: Environment Config ────────────────────────────────
Write-Step "4/8  Environment configuration"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    # Generate random API key
    $apiKey = "ns-" + [System.Web.Security.Membership]::GeneratePassword(32, 0) -replace '[^a-zA-Z0-9]', ''
    (Get-Content ".env") -replace "NEURALSEARCH_API_KEY=change-me-please", "NEURALSEARCH_API_KEY=$apiKey" |
        Set-Content ".env"
    Write-Ok ".env created with generated API key"
} else {
    Write-Ok ".env already exists — keeping existing configuration"
}

# ── Step 5: Windows Defender Exclusion ───────────────────────
Write-Step "5/8  Windows Defender exclusion for model cache"

$modelsPath = Join-Path $repoDir "models"
New-Item -ItemType Directory -Force -Path $modelsPath | Out-Null
try {
    Add-MpPreference -ExclusionPath $modelsPath -ErrorAction SilentlyContinue
    Write-Ok "Defender exclusion added for $modelsPath"
} catch {
    Write-Warn "Could not add Defender exclusion (non-critical): $_"
}

# ── Step 6: Download Embedding Model ─────────────────────────
Write-Step "6/8  Embedding model"

if (Test-Path "$modelsPath\codebert-base") {
    Write-Ok "CodeBERT model already downloaded"
} else {
    Write-Info "Downloading microsoft/codebert-base (~440MB)..."
    pip install sentence-transformers -q
    python -c @"
from sentence_transformers import SentenceTransformer
model = SentenceTransformer('microsoft/codebert-base')
model.save(r'$modelsPath\codebert-base')
print('Model saved.')
"@
    Write-Ok "Model downloaded"
}

# ── Step 7: Start Services ────────────────────────────────────
Write-Step "7/8  Starting services"

Write-Info "Building and starting all services..."
docker compose build --parallel
docker compose up -d postgres qdrant redis

Wait-DockerHealthy "postgres"
Wait-DockerHealthy "redis"
Wait-DockerHealthy "qdrant"

docker compose up -d
Write-Ok "All services started"

# Wait for API
Write-Info "Waiting for API server..."
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-WebRequest -Uri "http://localhost:8090/api/v1/health" -UseBasicParsing -ErrorAction SilentlyContinue
        if ($resp.StatusCode -eq 200) { Write-Ok "API server is up"; break }
    } catch { }
    Start-Sleep 3
}

# ── Step 8: Open Browser + Summary ───────────────────────────
Write-Step "8/8  Setup complete!"

$apiKey = (Get-Content ".env" | Where-Object { $_ -match "NEURALSEARCH_API_KEY=" }) -replace "NEURALSEARCH_API_KEY=", ""

Write-Host ""
Write-Host "  🚀 NeuralSearch is running!" -ForegroundColor Green
Write-Host ""
Write-Host "  Services:" -ForegroundColor White
Write-Host "  • Go API Server    → http://localhost:8090/api/v1/health" -ForegroundColor Cyan
Write-Host "  • Web Dashboard    → http://localhost:8092" -ForegroundColor Cyan
Write-Host "  • Qdrant Dashboard → http://localhost:6333/dashboard" -ForegroundColor Cyan
Write-Host ""
Write-Host "  API Key: $apiKey" -ForegroundColor Yellow
Write-Host ""
Write-Host "  Opening dashboard in browser..." -ForegroundColor Gray
Start-Process "http://localhost:8092"
Write-Host ""
