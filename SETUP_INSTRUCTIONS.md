# AWACS Automation - Quick Setup Guide

## One-Command Setup for Windows

### Prerequisites (Must be installed first!)

1. **Docker Desktop** - Download and install from: https://www.docker.com/products/docker-desktop
   - After installation, start Docker Desktop
   - Wait for Docker to be ready (look for whale icon in system tray)

2. **API Keys** - You'll need Google Gemini API keys
   - Get them from: https://aistudio.google.com/app/apikey

---

## Setup Instructions

### Step 1: Extract the Project
Unzip the project folder to your desired location (e.g., `C:\Projects\awacs_automation_prod`)

### Step 2: Run ONE Command

Open **PowerShell** or **Command Prompt** in the project folder and run:

**Option A - PowerShell (Recommended):**
```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

**Option B - Command Prompt:**
```cmd
setup.bat
```

### Step 3: Configure API Keys (First Time Only)

If this is your first time running the setup, you'll need to configure your API keys:

1. The script will create a `.env` file template at `patch_team_automation\.env`

2. Encrypt your API keys:
   ```powershell
   cd patch_team_automation
   python encrypt_key.py
   ```
   
3. Follow the prompts to:
   - Set an encryption passphrase
   - Encrypt each of your API keys

4. Copy the encrypted keys to the `.env` file

5. Run the setup script again

---

## What the Setup Script Does

1. ✅ Checks if Docker is installed and running
2. ✅ Creates `.env` configuration file (if needed)
3. ✅ Stops any existing containers
4. ✅ Builds Docker containers (~5-10 minutes first time)
5. ✅ Starts the application
6. ✅ Opens the frontend in your browser

---

## After Setup

Once setup is complete, the application will be running at:

- **Frontend UI**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs

---

## Daily Usage

### Starting the Application
```cmd
docker-compose up
```

Or double-click `start.bat` (if you create one)

### Stopping the Application
```cmd
docker-compose down
```

Or press `Ctrl+C` in the terminal running the application

### Viewing Logs
```cmd
docker-compose logs -f
```

### Rebuilding After Code Changes
```cmd
docker-compose build
docker-compose up
```

---

## Troubleshooting

### Docker is not running
- Start Docker Desktop
- Wait for it to be ready (whale icon in system tray turns steady)
- Run setup again

### Port already in use (3000 or 8000)
```cmd
# Stop all containers
docker-compose down

# Find and kill process using the port
netstat -ano | findstr :3000
taskkill /PID <process_id> /F
```

### Containers won't build
```cmd
# Clean rebuild
docker-compose down
docker system prune -a
docker-compose build --no-cache
docker-compose up
```

### Chrome/Selenium errors
The setup script installs Chrome in the Docker container automatically. If you still see errors:
```cmd
docker-compose down
docker-compose build --no-cache backend
docker-compose up
```

### Images not loading (404 errors)
The latest version includes a fix for this. Just rebuild:
```cmd
docker-compose down
docker-compose build backend
docker-compose up
```

---

## File Structure

```
awacs_automation_prod/
├── setup.ps1                          # PowerShell setup script
├── setup.bat                          # Batch setup script  
├── docker-compose.yaml                # Docker orchestration
├── SETUP_INSTRUCTIONS.md             # This file
│
├── patch_team_automation/            # Backend
│   ├── .env                          # Environment variables (you create this)
│   ├── Dockerfile                    # Backend container definition
│   ├── api.py                        # FastAPI application
│   ├── services.py                   # Business logic
│   ├── Scrapper.py                   # Web scraping
│   ├── encrypt_key.py                # API key encryption tool
│   └── requirements.txt              # Python dependencies
│
└── frontend/patch_team_automation_app/  # Frontend
    ├── Dockerfile                    # Frontend container definition
    └── ...                           # React application files
```

---

## Support

If you encounter issues:

1. Check Docker Desktop is running
2. Verify `.env` file is properly configured
3. Try a clean rebuild: `docker-compose build --no-cache`
4. Check logs: `docker-compose logs -f`

---

## Security Notes

- Never commit your `.env` file to version control
- Keep your encryption passphrase secure
- Rotate API keys periodically
- The `.env` file is already in `.gitignore`

---

## For the Person Setting This Up

Hi! 👋 Here's everything you need to know:

1. **Install Docker Desktop first** - This is the only prerequisite
2. **Run the setup script** - It does everything automatically
3. **Configure your API keys** - Use the `encrypt_key.py` tool
4. **Start using the app** - Navigate to http://localhost:3000

The setup script is smart and will guide you through any missing steps. Just follow the on-screen instructions!

If you get stuck, the script will tell you exactly what to do. It checks everything before proceeding.

**Estimated setup time**: 10-15 minutes (most of it is Docker building containers)

Good luck! 🚀

