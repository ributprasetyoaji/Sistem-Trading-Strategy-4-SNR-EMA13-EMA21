# RBT FX — Strategy 4

Dashboard PySide dan engine S4 menggunakan port lokal 8082. Strategi S4 kosong: aturan entry, filter, lot, SL, TP, trailing, basket, smart exit dan cooldown lama tidak tersedia. Entry, exit dan backtest otomatis tetap terkunci sampai aturan baru dirancang dan diuji. Sistem default ON saat restart; setiap pair default OFF. SL/TP yang sudah berada di broker tidak diubah.

Chart Qt mempertahankan EMA 8 dan EMA 120 visual, AO dan indikator tampilan lainnya; EMA 120 berwarna merah tebal pada HL/2 di semua timeframe yang tersedia. Indikator tampilan bukan sinyal entry.

Repo ini bukan Strategy 3. Nama kompatibilitas internal seperti `cc_strategy3.py` dan `s3_hist_*` masih dipakai untuk template dan data history S4; nama tersebut tidak menghubungkan ke repo lain. Cloud history default OFF dan dibatasi ke repo S4. Jangan hapus data history atau state berdasarkan nama saja. Data konfigurasi dan state lama dapat tetap ada, tetapi parameter strategi lama tidak digunakan oleh S4 versi ini.

Adaptor S4 memblokir perintah order, close dan modify; kanal MT4 S4 menerima hanya perintah baca. `RBT_FX_Bridge.mq4` adalah EA bridge bersama yang tidak diubah, dan masih memiliki mekanisme transaksi umum untuk aplikasi lain. Pembacaan dan tampilan SL/TP posisi serta placeholder fail-closed tetap ada, tetapi bukan aturan strategi S4.

Self-update memperbarui `python/` dan `requirements.txt`, bukan data lokal, EA MT4, BAT atau file tes. File yang dihapus dari GitHub tidak otomatis dihapus dari VPS. Riwayat commit Git lama tidak ditulis ulang. BAT dan MT4 harus diuji di Windows/terminal sebelum dipakai. Token Telegram disimpan lokal, bukan di repo.
