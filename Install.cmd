@echo off
rem Solid Edge MCP server - setup from a copy of the project, for its developers. Double-click it (no admin rights).
rem Designers use the .exe, also when Claude installs it for them: INSTALL.md, "Steps for Claude".
rem Without arguments it asks for the design workspace and the chat panel; with arguments it passes them on
rem without questions, e.g.:  Install.cmd -Workspace "D:\Design Work" -AddIn
rem The work is done by installer\setup.ps1. -ExecutionPolicy Bypass applies to this run only.
title Solid Edge MCP - setup
setlocal
set "ARGS=%*"
if "%~1"=="" set "ARGS=-Ask"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\setup.ps1" %ARGS%
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (echo Setup finished.) else (echo Setup stopped - see the message above.)
pause
exit /b %RC%
