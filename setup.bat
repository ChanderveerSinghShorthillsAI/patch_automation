@echo off
REM AWACS Automation Setup Script for Windows
REM Run with: setup.bat

color 0B
echo ========================================
echo   AWACS Automation Setup
echo ========================================
echo.

REM Check if Docker is installed
echo [1/6] Checking Docker installation...
docker --version >nul 2>&1
if errorlevel 1 (
    color 0C
    echo ERROR: Docker is not installed!
    echo Please install Docker Desktop from: https://www.docker.com/products/docker-desktop
    echo.
    echo After installing Docker Desktop:
    echo 1. Start Docker Desktop
    echo 2. Wait for Docker to be ready (whale icon in system tray^)
    echo 3. Run this setup script again
    pause
    exit /b 1
)
echo    Docker is installed [OK]

REM Check if Docker is running
echo [2/6] Checking if Docker is running...
docker ps >nul 2>&1
if errorlevel 1 (
    color 0C
    echo ERROR: Docker is not running!
    echo Please start Docker Desktop and wait for it to be ready.
    echo Look for the whale icon in your system tray.
    pause
    exit /b 1
)
echo    Docker is running [OK]

REM Check if .env file exists
echo [3/6] Checking environment configuration...
if not exist "patch_team_automation\.env" (
    echo    .env file not found. Creating template...
    (
        echo # AWACS Automation Environment Variables
        echo.
        echo # Encryption passphrase for API keys (REQUIRED^)
        echo ENCRYPTION_PASSPHRASE=your_secret_passphrase_here
        echo.
        echo # Encrypted API Keys (You need to generate these using encrypt_key.py^)
        echo ENCRYPTED_API_KEY1=your_encrypted_key_1_here
        echo ENCRYPTED_API_KEY2=your_encrypted_key_2_here
        echo ENCRYPTED_API_KEY3=your_encrypted_key_3_here
        echo ENCRYPTED_API_KEY4=your_encrypted_key_4_here
        echo ENCRYPTED_API_KEY5=your_encrypted_key_5_here
        echo.
        echo # Database (if needed^)
        echo # DATABASE_URL=postgresql://user:password@localhost:5432/dbname
    ) > patch_team_automation\.env
    
    color 0E
    echo.
    echo    WARNING: .env file created at patch_team_automation\.env
    echo    You MUST edit this file and add your encrypted API keys!
    echo.
    echo    To encrypt your API keys:
    echo    1. Navigate to patch_team_automation folder
    echo    2. Run: python encrypt_key.py
    echo    3. Follow the prompts to encrypt your API keys
    echo    4. Copy the encrypted keys to the .env file
    echo.
    
    set /p continue="Have you configured the .env file with your API keys? (yes/no): "
    if /i not "%continue%"=="yes" (
        echo.
        echo Setup paused. Please configure the .env file and run this script again.
        pause
        exit /b 0
    )
    color 0B
) else (
    echo    .env file found [OK]
)

REM Stop any running containers
echo [4/6] Stopping any existing containers...
docker-compose down >nul 2>&1
echo    Containers stopped [OK]

REM Build Docker containers
echo [5/6] Building Docker containers (this may take 5-10 minutes^)...
echo    This is a one-time process. Subsequent starts will be much faster.
docker-compose build
if errorlevel 1 (
    color 0C
    echo ERROR: Failed to build Docker containers!
    pause
    exit /b 1
)
echo    Containers built successfully [OK]

REM Start the application
echo [6/6] Starting the application...
start "AWACS Automation" docker-compose up

REM Wait a moment for services to start
timeout /t 5 /nobreak >nul

color 0A
echo.
echo ========================================
echo   Setup Complete! 🚀
echo ========================================
echo.
echo Your application is now running:
echo   • Frontend: http://localhost:3000
echo   • Backend API: http://localhost:8000
echo   • API Docs: http://localhost:8000/docs
echo.
echo To stop the application:
echo   Press Ctrl+C in the Docker Compose window, or run:
echo   docker-compose down
echo.
echo To view logs:
echo   docker-compose logs -f
echo.
echo Opening frontend in your browser...
timeout /t 3 /nobreak >nul
start http://localhost:3000

pause

