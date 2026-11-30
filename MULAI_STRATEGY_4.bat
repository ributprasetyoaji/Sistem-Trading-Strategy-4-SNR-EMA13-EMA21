@echo off
setlocal
cd /d "%~dp0"
if not exist "MULAI_SEMUA.bat" (echo Folder dashboard tidak ditemukan. & pause & exit /b 1)
call "MULAI_SEMUA.bat"
