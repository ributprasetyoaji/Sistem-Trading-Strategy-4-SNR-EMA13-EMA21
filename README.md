# RBT FX — monitor MT5 dan mesin eksperimental 4.82

Aplikasi yang dijalankan membaca akun, posisi, harga dan chart dari terminal MT5 serta mengevaluasi switch pair, lot, news dan weekend. **Launcher/dashboard tidak menjalankan strategi entry atau jalur order/SL/close.** Source `experimental/mt5_demo_engine.py` memiliki jalur order yang dapat dipanggil program eksternal dan belum siap trading. `FILTER OK` hanya berarti konfigurasi yang diperiksa lolos; bukan izin trading atau jaminan transaksi dapat dieksekusi. `order_allowed` selalu `False`.

## Operasional empat menu

1. **SISTEM ON/OFF dan SW per pair:** pilih pair lewat tabel, atau ketik nama simbol broker dan gunakan tombol PAIR ON/OFF. Pair OFF tidak lolos evaluasi. Semua OFF mematikan switch seluruh pair tanpa mengubah posisi.
2. **Lot manual:** masukkan nilai untuk setiap pair. Proses monitor memeriksa nilai terhadap minimum, maksimum dan step yang dilaporkan `symbol_info` MT5. Tidak ada validasi margin atau jaminan lot diterima saat order nantinya.
3. **SCHEDULE NEWS:** isi rentang kalender dan semua event manual dalam WIB, lalu centang konfirmasi kelengkapan. Perubahan isi setelah konfirmasi menghapus centang; kalender lama tidak dianggap otomatis terkonfirmasi. Untuk pair ON, event relevan pada mata uang base/profit dari data simbol MT5 memblokir filter mulai 60 menit sebelum sampai 30 menit sesudah news. Kesesuaian mapping broker dengan dampak berita sebenarnya belum terbukti. Jika metadata atau cakupan tidak lengkap, filter gagal tertutup. **Penutupan posisi T−30 belum diimplementasikan**: kode tidak memiliki ownership posisi S4 terverifikasi dan tidak mengirim perintah close.
4. **SCHEDULE WEEKEND:** isi jadwal tutup/buka dalam WIB untuk tiap nama simbol broker, atau tandai `24/7` secara eksplisit. Evaluasi memblokir mulai dua jam sebelum tutup hingga waktu buka. Pair yang belum memiliki jadwal diblokir.

Proses berjalan berkala saat engine hidup sekalipun dashboard ditutup. UI dapat menyimpan perubahan ketika terminal offline; filter untuk sebuah pair baru dapat dievaluasi setelah data simbol broker tersedia. Tabel memperlihatkan status filter; arahkan kursor pada STATUS untuk alasan rinci. Data harga lama diberi status DATA LAMA. Perubahan disimpan di `data/dashboard_draft.json` dan `data/s4_schedule.json`; nama file lama dipertahankan untuk kompatibilitas. Penyimpanan penulis versi ini memakai lock antarpemroses dan pemeriksaan isi file; jika ada konflik, simpan ditolak dan dashboard harus ditutup dan dibuka kembali. Ini hanya melindungi penulis yang menggunakan mekanisme ini, bukan editor eksternal atau versi lama. Lock Windows belum diuji di Windows.

## Batas penting

- `FILTER OK` tidak menjamin keselamatan: belum ada entry, exit, SL awal, trailing, daily loss, batas posisi, ownership, atau proteksi close news T−30 yang bekerja pada broker. Semua itu wajib diintegrasikan dan diuji setelah logika baru disediakan. Telegram masih berupa konfigurasi lokal dan belum mengirim notifikasi.
- Status `POSISI ADA` adalah peringatan monitor: sesuai keputusan pengguna, entry kelak harus diblokir jika ada posisi apa pun di pair tersebut. Pemeriksaan aktual sebelum order belum dibuat. Snapshot API juga menunjukkan hambatan awal harga lama, akun live dan eksekusi belum tersedia; ini bukan gerbang order.
- Peringatan news close kini dapat dihitung meski lot invalid, sistem OFF atau jadwal weekend tidak ada, selama pair ON dan data news diketahui. Peringatan bukan close dan tidak membuktikan ownership.
- `symbols_available` membedakan MT5 gagal mengambil simbol dari daftar simbol kosong. Ini tidak membuktikan kesiapan trading.
- Data kalender manual, jam WIB, jadwal pasar dan metadata mata uang harus diperiksa pengguna; libur, DST dan perubahan jam broker tidak ditentukan otomatis. Hanya simbol yang terlihat di Market Watch dengan harga tersedia ditampilkan pada tabel.
- **Proses ini tidak menghentikan EA, robot lain atau proses lama yang sedang berjalan.** Periksa EA di terminal secara manual; posisi dan SL/TP lama tidak diubah.
- Token Telegram bila diisi tersimpan lokal dalam teks biasa, bukan terenkripsi. Lindungi folder dengan izin sistem dan jangan bagikan token.

## Menjalankan dan memperbarui di Windows

1. Tutup proses/dashboard S4 lama, periksa port 8082, lalu buka MT5 dan login secara manual. `MT5_PATH.txt` opsional memilih terminal.
2. Pasang Python dan paket dengan `python -m pip install -r requirements.txt`, kemudian jalankan `MULAI_SEMUA.bat` versi monitor terbaru. BAT memeriksa pembaruan `main` ketika dimulai.
3. Updater BAT versi lama tidak menghapus file lama atau mengganti BAT. Updater monitor 4.80/4.81 perlu dijalankan dua kali agar modul eksperimental ikut terpasang: jalankan updater, tutup proses, lalu jalankan updater lagi sebelum membuka monitor. Bila belum memakai BAT monitor baru, unduh repo dan salin program/BAT terbaru secara manual tanpa menghapus data atau kredensial lokal.
4. Pengujian lokal menggunakan stub dan Qt offscreen; belum ada pengujian pada Windows atau akun MT5 pengguna.

## Modul eksperimen (belum terhubung)

Folder `experimental` memuat simulator, diagnostik MT5 baca-saja, serta mesin order/exit demo eksperimental. Mesin dapat mengirim order jika dipanggil program eksternal dengan `enabled=True`, tetapi tidak dijalankan oleh launcher/dashboard dan belum punya strategi. Pemeriksaan demo tidak bisa mencegah pergantian akun saat `order_send`, yang dapat menyebabkan order pada akun live. Kode belum diuji pada MT5/broker nyata dan belum siap dipakai trading. Rincian: `experimental/MT5_ENGINE_WIP.md`.
