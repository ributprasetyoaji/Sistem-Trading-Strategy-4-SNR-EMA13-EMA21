@echo off
setlocal
cd /d "%~dp0"
echo Tutup dashboard dan engine lama sebelum melakukan pembaruan.
netstat -aon | findstr /R /C:":8082 .*LISTENING" >nul
if not errorlevel 1 (
  echo Port 8082 sedang digunakan. Hentikan proses lama secara manual.
  pause
  exit /b 1
)
where python >nul 2>nul || (echo Python tidak ditemukan. & pause & exit /b 1)
if not exist "python\update_monitor.py" (echo Salin BAT dan file program monitor baru terlebih dahulu. & pause & exit /b 1)
python "python\update_monitor.py"
echo BAT, token, konfigurasi, dan data lokal tidak diubah.
pause
