@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "D:\Anaconda\pythonw.exe" (
    start "" "D:\Anaconda\pythonw.exe" "%~dp0main.py"
) else (
    start "" pythonw "%~dp0main.py"
)
