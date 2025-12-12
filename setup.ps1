# AWACS Automation Setup Script for Windows
# Run with: powershell -ExecutionPolicy Bypass -File setup.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  AWACS Automation Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Function to check if a command exists
function Test-Command {
    param($Command)
    $null = Get-Command $Command -ErrorAction SilentlyContinue
    return $?
}

# Check if Docker is installed
Write-Host "[1/6] Checking Docker installation..." -ForegroundColor Yellow
if (-not (Test-Command "docker")) {
    Write-Host "ERROR: Docker is not installed!" -ForegroundColor Red
    Write-Host "Please install Docker Desktop from: https://www.docker.com/products/docker-desktop" -ForegroundColor Red
    Write-Host ""
    Write-Host "After installing Docker Desktop:" -ForegroundColor Yellow
    Write-Host "1. Start Docker Desktop" -ForegroundColor Yellow
    Write-Host "2. Wait for Docker to be ready (whale icon in system tray)" -ForegroundColor Yellow
    Write-Host "3. Run this setup script again" -ForegroundColor Yellow
    exit 1
}
Write-Host "   Docker is installed ✓" -ForegroundColor Green

# Check if Docker is running
Write-Host "[2/6] Checking if Docker is running..." -ForegroundColor Yellow
docker ps > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Docker is not running!" -ForegroundColor Red
    Write-Host "Please start Docker Desktop and wait for it to be ready." -ForegroundColor Yellow
    Write-Host "Look for the whale icon in your system tray." -ForegroundColor Yellow
    exit 1
}
Write-Host "   Docker is running ✓" -ForegroundColor Green

# Check if .env file exists
Write-Host "[3/6] Checking environment configuration..." -ForegroundColor Yellow
$envPath = ".\patch_team_automation\.env"
if (-not (Test-Path $envPath)) {
    Write-Host "   .env file not found. Creating template..." -ForegroundColor Yellow
    
    $envTemplate = @"
# AWACS Automation Environment Variables

# Encryption passphrase for API keys (REQUIRED)
ENCRYPTION_PASSPHRASE=your_secret_passphrase_here

# Encrypted API Keys (You need to generate these using encrypt_key.py)
ENCRYPTED_API_KEY1=your_encrypted_key_1_here
ENCRYPTED_API_KEY2=your_encrypted_key_2_here
ENCRYPTED_API_KEY3=your_encrypted_key_3_here
ENCRYPTED_API_KEY4=your_encrypted_key_4_here
ENCRYPTED_API_KEY5=your_encrypted_key_5_here

# Database (if needed)
# DATABASE_URL=postgresql://user:password@localhost:5432/dbname
"@
    
    Set-Content -Path $envPath -Value $envTemplate
    Write-Host ""
    Write-Host "   ⚠ IMPORTANT: .env file created at patch_team_automation\.env" -ForegroundColor Yellow
    Write-Host "   You MUST edit this file and add your encrypted API keys before running the application!" -ForegroundColor Red
    Write-Host ""
    Write-Host "   To encrypt your API keys:" -ForegroundColor Cyan
    Write-Host "   1. Navigate to patch_team_automation folder" -ForegroundColor Cyan
    Write-Host "   2. Run: python encrypt_key.py" -ForegroundColor Cyan
    Write-Host "   3. Follow the prompts to encrypt your API keys" -ForegroundColor Cyan
    Write-Host "   4. Copy the encrypted keys to the .env file" -ForegroundColor Cyan
    Write-Host ""
    
    $continue = Read-Host "Have you configured the .env file with your API keys? (yes/no)"
    if ($continue -ne "yes") {
        Write-Host ""
        Write-Host "Setup paused. Please configure the .env file and run this script again." -ForegroundColor Yellow
        exit 0
    }
} else {
    Write-Host "   .env file found ✓" -ForegroundColor Green
}

# Stop any running containers
Write-Host "[4/6] Stopping any existing containers..." -ForegroundColor Yellow
docker-compose down > $null 2>&1
Write-Host "   Containers stopped ✓" -ForegroundColor Green

# Build Docker containers
Write-Host "[5/6] Building Docker containers (this may take 5-10 minutes)..." -ForegroundColor Yellow
Write-Host "   This is a one-time process. Subsequent starts will be much faster." -ForegroundColor Cyan
docker-compose build
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Failed to build Docker containers!" -ForegroundColor Red
    exit 1
}
Write-Host "   Containers built successfully ✓" -ForegroundColor Green

# Start the application
Write-Host "[6/6] Starting the application..." -ForegroundColor Yellow
Start-Process -NoNewWindow -FilePath "docker-compose" -ArgumentList "up"

# Wait a moment for services to start
Start-Sleep -Seconds 5

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Setup Complete! 🚀" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Your application is now running:" -ForegroundColor Cyan
Write-Host "  • Frontend: http://localhost:3000" -ForegroundColor White
Write-Host "  • Backend API: http://localhost:8000" -ForegroundColor White
Write-Host "  • API Docs: http://localhost:8000/docs" -ForegroundColor White
Write-Host ""
Write-Host "To stop the application:" -ForegroundColor Yellow
Write-Host "  Press Ctrl+C in the Docker Compose window, or run:" -ForegroundColor Yellow
Write-Host "  docker-compose down" -ForegroundColor Yellow
Write-Host ""
Write-Host "To view logs:" -ForegroundColor Yellow
Write-Host "  docker-compose logs -f" -ForegroundColor Yellow
Write-Host ""
Write-Host "Opening frontend in your browser..." -ForegroundColor Cyan
Start-Sleep -Seconds 3
Start-Process "http://localhost:3000"

