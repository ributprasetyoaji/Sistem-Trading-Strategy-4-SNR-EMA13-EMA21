# RBT FX — monitor MT5 dan filter konfigurasi

Versi ini membaca akun, posisi, harga dan chart dari terminal MT5 serta mengevaluasi switch pair, lot, news dan weekend dalam proses monitor. **Tidak ada strategi entry atau jalur pengiriman order/SL/close.** `FILTER OK` hanya berarti konfigurasi yang diperiksa lolos; bukan izin trading atau jaminan transaksi dapat dieksekusi. `order_allowed` selalu `False`.

## Operasional empat menu

1. **SISTEM ON/OFF dan SW per pair:** pilih pair lewat tabel, atau ketik nama simbol broker dan gunakan tombol PAIR ON/OFF. Pair OFF tidak lolos evaluasi. Semua OFF mematikan switch seluruh pair tanpa mengubah posisi.
2. **Lot manual:** masukkan nilai untuk setiap pair. Proses monitor memeriksa nilai terhadap minimum, maksimum dan step yang dilaporkan `symbol_info` MT5. Tidak ada validasi margin atau jaminan lot diterima saat order nantinya.
3. **SCHEDULE NEWS:** isi rentang kalender dan semua event manual dalam WIB, lalu centang konfirmasi kelengkapan. Perubahan isi setelah konfirmasi menghapus centang; kalender lama tidak dianggap otomatis terkonfirmasi. Untuk pair ON, event relevan pada mata uang base/profit dari data simbol MT5 memblokir filter mulai 60 menit sebelum sampai 30 menit sesudah news. Kesesuaian mapping broker dengan dampak berita sebenarnya belum terbukti. Jika metadata atau cakupan tidak lengkap, filter gagal tertutup. **Penutupan posisi T−30 belum diimplementasikan**: kode tidak memiliki ownership posisi S4 terverifikasi dan tidak mengirim perintah close.
4. **SCHEDULE WEEKEND:** isi jadwal tutup/buka dalam WIB untuk tiap nama simbol broker, atau tandai `24/7` secara eksplisit. Evaluasi memblokir mulai dua jam sebelum tutup hingga waktu buka. Pair yang belum memiliki jadwal diblokir.

Proses berjalan berkala saat engine hidup sekalipun dashboard ditutup. UI dapat menyimpan perubahan ketika terminal offline; filter untuk sebuah pair baru dapat dievaluasi setelah data simbol broker tersedia. Tabel memperlihatkan status filter; arahkan kursor pada STATUS untuk alasan rinci. Data harga lama diberi status DATA LAMA. Perubahan disimpan di `data/dashboard_draft.json` dan `data/s4_schedule.json`; nama file lama dipertahankan untuk kompatibilitas. Jangan edit file yang sama dari beberapa dashboard bersamaan: sinkronisasi multiproses belum dirancang.

## Batas penting

- `FILTER OK` tidak menjamin keselamatan: belum ada entry, exit, SL awal, trailing, daily loss, batas posisi, ownership, atau proteksi close news T−30 yang bekerja pada broker. Semua itu wajib diintegrasikan dan diuji setelah logika baru disediakan. Telegram masih berupa konfigurasi lokal dan belum mengirim notifikasi.
- Data kalender manual, jam WIB, jadwal pasar dan metadata mata uang harus diperiksa pengguna; libur, DST dan perubahan jam broker tidak ditentukan otomatis. Hanya simbol yang terlihat di Market Watch dengan harga tersedia ditampilkan pada tabel.
- **Proses ini tidak menghentikan EA, robot lain atau proses lama yang sedang berjalan.** Periksa EA di terminal secara manual; posisi dan SL/TP lama tidak diubah.
- Token Telegram bila diisi tersimpan lokal dalam teks biasa, bukan terenkripsi. Lindungi folder dengan izin sistem dan jangan bagikan token.

## Menjalankan dan memperbarui di Windows

1. Tutup proses/dashboard S4 lama, periksa port 8082, lalu buka MT5 dan login secara manual. `MT5_PATH.txt` opsional memilih terminal.
2. Pasang Python dan paket dengan `python -m pip install -r requirements.txt`, kemudian jalankan `MULAI_SEMUA.bat` versi monitor terbaru. BAT memeriksa pembaruan `main` ketika dimulai.
3. Updater BAT versi lama tidak menghapus file lama atau mengganti BAT. Bila belum memakai BAT monitor baru, unduh repo dan salin program/BAT terbaru secara manual tanpa menghapus data atau kredensial lokal.
4. Pengujian lokal menggunakan stub dan Qt offscreen; belum ada pengujian pada Windows atau akun MT5 pengguna.
