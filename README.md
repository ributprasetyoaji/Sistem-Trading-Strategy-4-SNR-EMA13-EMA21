# RBT FX — Strategy 4

Dashboard PySide dan engine S4 menggunakan port lokal 8082. Strategi S4 saat ini kosong: entry, exit otomatis, trailing dan backtest nonaktif sampai aturan baru diberikan. Tombol utama sistem default ON saat restart; switch pair default OFF. SL/TP yang sudah berada di broker tidak diubah.

Repo ini bukan Strategy 3. Beberapa nama kompatibilitas internal seperti `cc_strategy3.py` dan `s3_hist_*` masih dipakai oleh kode atau data history S4; nama tersebut tidak menghubungkan ke repo lain. Cloud history default OFF dan dibatasi ke repo S4. Jangan hapus data history atau state berdasarkan nama saja.

Self-update memperbarui `python/` dan `requirements.txt`, bukan data lokal, EA MT4 atau BAT. File yang dihapus dari GitHub tidak otomatis dihapus dari VPS. BAT dan MT4 harus diuji di Windows/terminal sebelum dipakai. Token Telegram disimpan lokal, bukan di repo.
