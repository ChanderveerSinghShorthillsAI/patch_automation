# AWACS Automation Platform

Automated web scraping and AI-powered classification system for commercial truck listings.

## 🚀 Quick Start (One Command Setup!)

### Prerequisites
- **Docker Desktop** (download from https://www.docker.com/products/docker-desktop)
- **Google Gemini API Keys** (get from https://aistudio.google.com/app/apikey)

### Setup Command

After unzipping, open PowerShell or Command Prompt in this folder and run:

**PowerShell (Recommended):**
```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

**Command Prompt:**
```cmd
setup.bat
```

That's it! The script will:
- Check prerequisites
- Build Docker containers
- Configure the environment
- Start the application
- Open it in your browser

📖 **For detailed instructions, see [SETUP_INSTRUCTIONS.md](SETUP_INSTRUCTIONS.md)**

---

## 📱 Application URLs

Once running:
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

---

## 🛠️ Features

- 📊 **Excel Upload** - Upload listing IDs via Excel file
- 🕷️ **Web Scraping** - Automated Selenium-based scraping with Chrome
- 🤖 **AI Classification** - Multi-worker image classification using Google Gemini
- 👁️ **QA Interface** - Review and approve classifications
- 📥 **Export** - Download results as Excel

---

## 📁 Project Structure

```
├── setup.ps1                    # PowerShell setup script ⭐
├── setup.bat                    # Batch setup script ⭐
├── start.bat                    # Quick start (after setup)
├── stop.bat                     # Quick stop
├── docker-compose.yaml          # Container orchestration
├── SETUP_INSTRUCTIONS.md        # Detailed setup guide
│
├── patch_team_automation/       # Backend (Python/FastAPI)
│   ├── api.py                   # REST API endpoints
│   ├── services.py              # Business logic
│   ├── Scrapper.py              # Web scraper
│   ├── encrypt_key.py           # API key encryption
│   └── Dockerfile               # Backend container
│
└── frontend/                    # Frontend (React)
    └── patch_team_automation_app/
        └── Dockerfile           # Frontend container
```

---

## 🔄 Daily Usage

### Start the application
```cmd
docker-compose up
```
or double-click `start.bat`

### Stop the application
```cmd
docker-compose down
```
or double-click `stop.bat`

### View logs
```cmd
docker-compose logs -f
```

---

## 🔧 Common Tasks

### Rebuild after code changes
```cmd
docker-compose build
docker-compose up
```

### Clean rebuild (if issues)
```cmd
docker-compose down
docker-compose build --no-cache
docker-compose up
```

### Encrypt API keys
```cmd
cd patch_team_automation
python encrypt_key.py
```

---

## 📝 Configuration

Edit `patch_team_automation/.env` to configure:
- Encryption passphrase
- Encrypted API keys
- Other environment variables

**Never commit `.env` file to version control!**

---

## 🐛 Troubleshooting

### Docker not running?
- Start Docker Desktop
- Wait for whale icon in system tray to be ready
- Run setup again

### Ports already in use?
```cmd
docker-compose down
netstat -ano | findstr :3000
# Kill the process if needed
```

### Selenium/Chrome errors?
```cmd
docker-compose down
docker-compose build --no-cache backend
docker-compose up
```

### Images not loading?
Already fixed in the latest version! Just rebuild:
```cmd
docker-compose build backend
```

---

## 🔒 Security

- ✅ API keys are encrypted
- ✅ `.env` file in `.gitignore`
- ✅ Secure container isolation
- ⚠️ Never share your `.env` file
- ⚠️ Keep encryption passphrase secure

---

## 📚 Technology Stack

**Backend:**
- Python 3.11
- FastAPI
- Selenium + ChromeDriver
- Google Gemini API
- Pandas

**Frontend:**
- React
- TypeScript
- Tailwind CSS

**Infrastructure:**
- Docker
- Docker Compose

---

## 👥 For New Users

If someone is setting this up for the first time:

1. **Install Docker Desktop** (only requirement!)
2. **Run the setup script** (it does everything)
3. **Configure API keys** (script will guide you)
4. **Start using** (opens automatically)

The setup script is intelligent and will walk you through any missing steps.

**Total setup time: 10-15 minutes** (mostly Docker building containers)

---

## 📞 Support

Having issues? Check these in order:

1. Is Docker Desktop running? (whale icon in tray)
2. Is `.env` file configured with API keys?
3. Try clean rebuild: `docker-compose build --no-cache`
4. Check logs: `docker-compose logs -f`
5. See [SETUP_INSTRUCTIONS.md](SETUP_INSTRUCTIONS.md) for detailed troubleshooting

---

## 📄 License

Proprietary - Internal use only

---

## 🎉 You're All Set!

Run the setup script and you'll be up and running in minutes!

```cmd
setup.bat
```

Happy scraping! 🚀

