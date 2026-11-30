@echo off
rem S4_SAFETY_458 - S4_RUNTIME_COMPATIBLE_483
setlocal
cd /d "%~dp0"
title RBT FX - AKUN DEMO - DATA PASAR MT5
echo AKUN DEMO - DATA PASAR DARI TERMINAL MT5 YANG DIPILIH.
echo Periksa koneksi dan apakah harga masih mutakhir; belum diuji broker.
echo Entry otomatis belum terhubung; jika runtime dikonfigurasi, posisi S4 dapat dikelola.
echo Jangan gunakan terminal yang memiliki akses ke akun live.
echo Program ini TIDAK menghentikan EA atau robot lain pada MT5.
where python >nul 2>nul || (echo Python tidak ditemukan. & pause & exit /b 1)
netstat -aon | findstr /R /C:":8082 .*LISTENING" >nul
if not errorlevel 1 (
  echo Port 8082 sedang digunakan. Hentikan proses S4 lama secara manual.
  pause
  exit /b 1
)
if exist "python\update_monitor.py" python "python\update_monitor.py"
python -c "from pathlib import Path; a=Path('python/command_center.py').read_text(encoding='utf-8'); b=Path('python/cc_monitor_mt5.py').read_text(encoding='utf-8'); c=Path('python/cc_qtdashboard.py').read_text(encoding='utf-8'); assert 'RBT_MT5_READ_ONLY_V1' in a and 'monitor_only' in b and 'monitor_only' in c" >nul 2>nul
if errorlevel 1 (
  echo File monitor belum lengkap. Tidak menjalankan program lama.
  echo Unduh dan salin file monitor yang baru secara manual.
  pause
  exit /b 1
)
python -c "import PySide6; import MetaTrader5" >nul 2>nul
if errorlevel 1 (
  echo Paket belum lengkap. Jalankan: python -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "RBT FX MONITOR" pythonw "python\cc_qtdashboard.py" --port 8082
python -u "python\command_center.py"
echo Monitor berhenti. Tekan tombol apa saja.
pause >nul
