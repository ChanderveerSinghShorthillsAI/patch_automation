@echo off
REM ============================================================
REM     AWACS AUTOMATION - FIRST TIME SETUP LAUNCHER
REM     Double-click this file to set up the project!
REM ============================================================

title AWACS Automation Setup
color 0B

cls
echo.
echo    ╔═══════════════════════════════════════════════════════════╗
echo    ║                                                           ║
echo    ║         WELCOME TO AWACS AUTOMATION SETUP                 ║
echo    ║                                                           ║
echo    ╚═══════════════════════════════════════════════════════════╝
echo.
echo    This script will automatically set up everything you need.
echo.
echo    Prerequisites (must be installed):
echo      ✓ Docker Desktop (running)
echo      ✓ Google Gemini API Keys
echo.
echo    The setup will take 10-15 minutes (one-time only).
echo.
echo    Press any key to start setup...
pause >nul

cls
echo.
echo    Starting setup...
echo.

REM Run the actual setup script
call setup.bat

echo.
echo    Setup process completed!
echo.
pause

