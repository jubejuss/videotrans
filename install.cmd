@echo off
rem videotrans paigaldus Windowsile: topeltklops sellel failil (kaivitab install.ps1).
rem Lisavotmed edastatakse, nt: install.cmd -MultiLang
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
