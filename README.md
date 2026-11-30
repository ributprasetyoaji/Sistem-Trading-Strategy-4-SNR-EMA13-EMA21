# RBT FX — Dashboard monitor MT5

Versi ini hanya menampilkan informasi dari terminal MetaTrader 5 yang sudah login: saldo, equity, posisi, harga Market Watch dan chart. Tidak ada entry, filter, robot, stop loss otomatis, trailing, close otomatis, kalender news atau pengelolaan trading. Menu terkait tetap terlihat tetapi dinonaktifkan. Komisi, laporan harian, dan drawdown tidak dihitung dan ditampilkan sebagai tidak tersedia. Chart hanya menampilkan candle; perhitungan indikator strategi juga dihapus.

**Proses ini tidak dapat menghentikan EA, robot lain, atau proses lama yang sedang berjalan.** Tutup robot/engine lama dan periksa EA di terminal secara manual. Posisi serta SL/TP yang sudah terpasang di broker tidak diubah; tidak ada lagi pengelolaan otomatis dari aplikasi ini.

## Menjalankan di Windows

1. Tutup seluruh proses/dashboard S4 lama dan periksa bahwa port 8082 tidak digunakan.
2. Pasang Python dan paket: `python -m pip install -r requirements.txt`.
3. Buka terminal MT5 dan login secara manual. Opsional: isi `MT5_PATH.txt` dengan path lengkap `terminal64.exe` untuk memilih terminal. Jangan bagikan file berisi kredensial.
4. Jalankan `MULAI_SEMUA.bat`. Dashboard terhubung hanya ke server lokal `127.0.0.1:8082`. Jika data tidak tersedia, status OFFLINE ditampilkan; tidak ada simulasi otomatis.
5. Hanya simbol yang sudah terlihat dalam Market Watch MT5 ditampilkan. Jika tidak ada harga atau candle, aktifkan simbol dan history secara manual di terminal.

## Pembaruan instalasi lama

Updater BAT lama dan self-update hanya menyalin file, **tidak menghapus** file lama dan tidak mengganti BAT lama. Karena itu unduh versi ini dan salin BAT baru secara manual setelah menutup semua proses lama. File kompatibilitas `python/*.py` yang dinonaktifkan menimpa modul lama yang dikenal; file lain yang tertinggal tidak otomatis dihapus. Jangan menghapus data, konfigurasi, kredensial atau jurnal lokal Anda. Versi ini tidak menggunakan Telegram ataupun file konfigurasi trading lama.

Penghapusan berlaku pada isi branch/revisi ini; sejarah Git serta branch lain masih dapat berisi kode lama. BAT monitor baru memeriksa update `main` saat dimulai; `UPDATE_RBT.bat` juga dapat dipakai ketika program lama sudah ditutup. Pembaruan hanya menyalin file program yang diizinkan dan tidak mengganti BAT atau data lokal. Hasil update gagal tidak menghapus file lokal. Tidak ada bukti pengujian pada MT5 atau Windows sampai diperiksa langsung pada perangkat Anda.
