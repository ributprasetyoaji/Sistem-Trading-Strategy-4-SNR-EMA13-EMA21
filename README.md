# RBT FX — Dashboard monitor MT5

Versi ini hanya menampilkan informasi dari terminal MetaTrader 5 yang sudah login: saldo, equity, posisi, harga Market Watch dan chart. Tidak ada entry, filter, robot, stop loss otomatis, trailing, close otomatis, filter kalender news atau pengelolaan trading. Menu NEWS, WEEKEND, PENGATURAN, lot, switch pair dan tombol utama dapat dipakai untuk menyimpan draft lokal. Draft ON bukan tanda trading aktif. Komisi, laporan harian, dan drawdown tidak dihitung dan ditampilkan sebagai tidak tersedia. Chart hanya menampilkan candle; perhitungan indikator strategi juga dihapus.

**Proses ini tidak dapat menghentikan EA, robot lain, atau proses lama yang sedang berjalan.** Tutup robot/engine lama dan periksa EA di terminal secara manual. Posisi serta SL/TP yang sudah terpasang di broker tidak diubah; tidak ada lagi pengelolaan otomatis dari aplikasi ini.

## Menjalankan di Windows

1. Tutup seluruh proses/dashboard S4 lama dan periksa bahwa port 8082 tidak digunakan.
2. Pasang Python dan paket: `python -m pip install -r requirements.txt`.
3. Buka terminal MT5 dan login secara manual. Opsional: isi `MT5_PATH.txt` dengan path lengkap `terminal64.exe` untuk memilih terminal. Jangan bagikan file berisi kredensial.
4. Jalankan `MULAI_SEMUA.bat`. Dashboard terhubung hanya ke server lokal `127.0.0.1:8082`. Jika data tidak tersedia, status OFFLINE ditampilkan; tidak ada simulasi otomatis.
5. Hanya simbol yang sudah terlihat dalam Market Watch MT5 ditampilkan. Jika tidak ada harga atau candle, aktifkan simbol dan history secara manual di terminal.

## Pembaruan instalasi lama

Updater BAT lama dan self-update hanya menyalin file, **tidak menghapus** file lama dan tidak mengganti BAT lama. Karena itu unduh versi ini dan salin BAT baru secara manual setelah menutup semua proses lama. File kompatibilitas `python/*.py` yang dinonaktifkan menimpa modul lama yang dikenal; file lain yang tertinggal tidak otomatis dihapus. Jangan menghapus data, konfigurasi, kredensial atau jurnal lokal Anda. Versi ini belum mengirim notifikasi Telegram dan tidak menggunakan file konfigurasi trading lama.

Penghapusan berlaku pada isi branch/revisi ini; sejarah Git serta branch lain masih dapat berisi kode lama. BAT monitor baru memeriksa update `main` saat dimulai; `UPDATE_RBT.bat` juga dapat dipakai ketika program lama sudah ditutup. Pembaruan hanya menyalin file program yang diizinkan dan tidak mengganti BAT atau data lokal. Hasil update gagal tidak menghapus file lokal. Tidak ada bukti pengujian pada MT5 atau Windows sampai diperiksa langsung pada perangkat Anda.

## Menu aktif sebagai draft lokal

- **SCHEDULE NEWS/WEEKEND:** isi jadwal WIB dan simpan. File `data/s4_schedule.json` tetap kompatibel dengan format jadwal sebelumnya; file rusak tidak otomatis ditimpa. Jadwal belum memfilter entry atau menutup posisi.
- **SW, LOT, SEMUA OFF dan DRAFT ON/OFF:** menyimpan preferensi lokal di `data/dashboard_draft.json`; tidak mengirim perintah ke MT5. Lot belum divalidasi broker. Simbol juga dapat diketik ketika terminal offline. Tombol PAIR DRAFT ON/OFF di samping lot berfungsi untuk pair yang dipilih atau diketik.
- **PENGATURAN:** catatan/parameter dan Telegram bisa disimpan sebagai draft; bukan kode yang dijalankan dan belum mengirim notifikasi. Token dan chat ID disimpan lokal dalam teks biasa, **bukan terenkripsi**. Lindungi folder dengan izin Windows; jangan kirim/commit token.
- Dashboard tetap memantau MT5 secara read-only. Indikator entry, proteksi, serta perintah trading tidak diimplementasikan. ON di menu hanya status draft, bukan bukti trading aktif.

Jangan menjalankan dua dashboard yang mengedit draft yang sama bersamaan; penyimpanan draft belum dirancang sebagai sinkronisasi multiproses.
