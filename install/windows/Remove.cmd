@echo off
if not exist "%~dp0install.ps1" (
  echo Extract the whole folder of the download first, then start Remove.cmd there.
  pause
  exit /b 1
)
rem The removal also takes this file and the folder that it was started in. So the line leaves both first: "goto" without
rem a name ends the file, and the rest of a line that was read still runs.
cd /d "%SystemRoot%" & (goto) 2>nul & "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Remove -Wait
