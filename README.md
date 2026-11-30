# RBT FX — dashboard MT5 dan runtime demo eksperimental 4.89

Aplikasi membaca akun, posisi, harga dan chart dari MT5, mengevaluasi switch pair, lot, news dan weekend, dan menjalankan worker demo eksperimental. **Sinyal Entry-2 S4 tampil sebagai simulasi; strategi belum terhubung ke eksekusi order.** Tanpa konfigurasi risiko dan jurnal yang dibuat dengan sengaja, worker hanya menunggu dan tidak mengirim transaksi. Jika dikonfigurasi, ia dapat menutup posisi S4 yang sudah terverifikasi; jalur MT5 ini belum diuji pada broker nyata. `FILTER OK` hanya berarti konfigurasi yang diperiksa lolos; bukan izin trading atau jaminan transaksi dapat dieksekusi. `order_allowed=False` pada evaluator monitor hanya berarti evaluator itu tidak memberikan otorisasi; nilai tersebut **bukan saklar pemutus order pada worker**.

## Pembaruan 4.89: kebijakan risiko v2 (belum trading otomatis)

Updater membawa kode kebijakan v2 untuk demo: tanpa batas spread, estimasi komisi USD 7/lot pulang-pergi, maksimum dua posisi S4, tick 5 detik, deviasi 20 point, dan batas Rp270.000/entry serta Rp810.000/hari (USD/IDR, kurs Rp18.000). Versi ini **tidak otomatis membuat atau mengubah konfigurasi dan jurnal**, tidak mengubah konfigurasi v1, dan tidak mengaktifkan entry. Setup dashboard, provider Entry-2, guard P&L broker dan baseline 00 WIB, trailing broker, serta estimasi swap pada pemeriksaan entry belum selesai. Jangan menganggap target SL menjamin rugi maksimal: spread, biaya, swap, gap dan slippage dapat memperbesar rugi. Lihat `experimental/ENTRY2_SIMULASI_WIP.md` untuk rincian keterbatasan.

## Tampilan akun, indikator dan log

Label **AKUN DEMO · DATA PASAR MT5** berarti akun terminal yang terbaca adalah demo dan data berasal dari MT5; itu bukan akun uang nyata dan bukan bukti harga selalu mutakhir. Harga lama/tidak tersedia ditandai. Akun LIVE ditampilkan berbeda dan entry live belum diizinkan.

Indikator chart dikembalikan: EMA8/21/120 pada semua timeframe, EMA13 pada M1–M30, Bollinger 20 deviasi 2.1 dan 3.0, serta Awesome Oscillator. Indikator chart memakai **HL/2** dan dapat menggunakan candle yang sedang terbentuk. Pratinjau sinyal S4 saat ini memakai **Close** dan candle tertutup, sehingga nilainya dapat berbeda dari garis chart. Ini hanya tampilan; tidak mengubah aturan entry.

EXECUTION LOG menampilkan perubahan status runtime serta entry/close yang dicoba atau terverifikasi terbatas oleh runtime, tanpa mengarang transaksi. Log disimpan **di memori saja** (maksimum 100 peristiwa), hilang saat backend restart dan bukan riwayat transaksi broker lengkap; stop broker yang terjadi di luar worker belum otomatis dicatat. Telegram tetap opsional.

## Pratinjau sinyal Strategy 4

Untuk pair ON yang terlihat di Market Watch dan memiliki harga mutakhir, kolom SIGNAL menampilkan BUY/SELL dari candle tutup H1/M5/M1 berdasarkan Entry-2. Label simulasi berarti **bukan order atau izin trading**; hasil indikator belum diuji paritas dengan MT5/broker. Filter OK bukan izin entry. Data chart yang kurang atau lama meniadakan sinyal. Target SL awal dalam simulasi adalah Rp270.000 per entry termasuk estimasi komisi dan swap (kurs Rp18.000/USD); ini belum menjadi SL broker dan biaya aktual dapat berbeda. Sumber P&L dan baseline S4 terverifikasi, SL/trailing broker dan Telegram belum terintegrasi. **Strategi selain S4 tidak diaktifkan.**

## Operasional empat menu

1. **SISTEM ON/OFF dan SW per pair:** pilih pair lewat tabel, atau ketik nama simbol broker dan gunakan tombol PAIR ON/OFF. Pair OFF tidak lolos evaluasi. Semua OFF mematikan switch seluruh pair tanpa mengubah posisi.
2. **Lot manual:** masukkan nilai untuk setiap pair. Proses monitor memeriksa nilai terhadap minimum, maksimum dan step yang dilaporkan `symbol_info` MT5. Tidak ada validasi margin atau jaminan lot diterima saat order nantinya.
3. **SCHEDULE NEWS:** isi rentang kalender dan semua event manual dalam WIB, lalu centang konfirmasi kelengkapan. Perubahan isi setelah konfirmasi menghapus centang; kalender lama tidak dianggap otomatis terkonfirmasi. Untuk pair ON, event relevan pada mata uang base/profit dari data simbol MT5 memblokir filter mulai 60 menit sebelum sampai 30 menit sesudah news. Kesesuaian mapping broker dengan dampak berita sebenarnya belum terbukti. Jika metadata atau cakupan tidak lengkap, filter gagal tertutup. Worker eksperimental memiliki jalur close T−30 untuk posisi S4 yang tercatat apabila dikonfigurasi, tetapi belum diuji pada broker dan tidak menjamin close berhasil.
4. **SCHEDULE WEEKEND:** isi jadwal tutup/buka dalam WIB untuk tiap nama simbol broker, atau tandai `24/7` secara eksplisit. Evaluasi memblokir mulai dua jam sebelum tutup hingga waktu buka. Pair yang belum memiliki jadwal diblokir.

Proses berjalan berkala saat engine hidup sekalipun dashboard ditutup. UI dapat menyimpan perubahan ketika terminal offline; filter untuk sebuah pair baru dapat dievaluasi setelah data simbol broker tersedia. Tabel memperlihatkan status filter; arahkan kursor pada STATUS untuk alasan rinci. Data harga lama diberi status DATA LAMA. Perubahan disimpan di `data/dashboard_draft.json` dan `data/s4_schedule.json`; nama file lama dipertahankan untuk kompatibilitas. Penyimpanan penulis versi ini memakai lock antarpemroses dan pemeriksaan isi file; jika ada konflik, simpan ditolak dan dashboard harus ditutup dan dibuka kembali. Ini hanya melindungi penulis yang menggunakan mekanisme ini, bukan editor eksternal atau versi lama. Lock Windows belum diuji di Windows.

## Batas penting

- `FILTER OK` tidak menjamin keselamatan: belum ada entry, exit, SL awal, trailing, daily loss, batas posisi, ownership, atau proteksi close news T−30 yang bekerja pada broker. Semua itu wajib diintegrasikan dan diuji setelah logika baru disediakan. Telegram masih berupa konfigurasi lokal dan belum mengirim notifikasi.
- Status `POSISI ADA` adalah peringatan monitor: sesuai keputusan pengguna, entry kelak harus diblokir jika ada posisi apa pun di pair tersebut. Gerbang order eksperimental memeriksa posisi saat dipanggil, tetapi belum divalidasi pada broker. Snapshot API juga menunjukkan hambatan awal harga lama, akun live dan eksekusi belum tersedia; ini bukan gerbang order.
- Peringatan news close kini dapat dihitung meski lot invalid, sistem OFF atau jadwal weekend tidak ada, selama pair ON dan data news diketahui. Peringatan bukan close dan tidak membuktikan ownership.
- `symbols_available` membedakan MT5 gagal mengambil simbol dari daftar simbol kosong. Ini tidak membuktikan kesiapan trading.
- Data kalender manual, jam WIB, jadwal pasar dan metadata mata uang harus diperiksa pengguna; libur, DST dan perubahan jam broker tidak ditentukan otomatis. Hanya simbol yang terlihat di Market Watch dengan harga tersedia ditampilkan pada tabel.
- **Proses ini tidak menghentikan EA, robot lain atau proses lama yang sedang berjalan.** Periksa EA di terminal secara manual; posisi dan SL/TP lama tidak diubah.
- Token Telegram bila diisi tersimpan lokal dalam teks biasa, bukan terenkripsi. Lindungi folder dengan izin sistem dan jangan bagikan token.

## Menjalankan dan memperbarui di Windows

1. Tutup proses/dashboard S4 lama, periksa port 8082, lalu buka MT5 dan login secara manual. `MT5_PATH.txt` opsional memilih terminal.
2. Pasang Python dan paket dengan `python -m pip install -r requirements.txt`, kemudian jalankan `MULAI_SEMUA.bat` versi monitor terbaru. BAT memeriksa pembaruan `main` ketika dimulai.
3. Updater BAT versi lama tidak menghapus file lama atau mengganti BAT. Updater monitor 4.80/4.81/4.82/4.83/4.84 perlu dijalankan dua kali agar seluruh modul simulasi Entry-2 terpasang: jalankan updater, tutup proses, lalu jalankan updater lagi sebelum membuka monitor. Updater tidak mengganti BAT. Agar judul/jawaban di jendela BAT ikut berubah, salin `MULAI_SEMUA.bat` versi terbaru secara manual tanpa menghapus data atau kredensial lokal.
4. Pengujian lokal menggunakan stub dan Qt offscreen; belum ada pengujian pada Windows atau akun MT5 pengguna.

## Modul eksperimen

Folder `experimental` memuat simulator, diagnostik MT5 baca-saja, serta mesin order/exit demo eksperimental. Mesin demo dihubungkan dengan worker pada backend dan statusnya dilaporkan ke dashboard. Engine menunggu file konfigurasi risiko, jurnal yang sudah dipersiapkan dan strategi; tidak memilih nilai risiko atau membuat jurnal secara otomatis. Jika dikonfigurasi, engine dapat mengelola posisi S4 demo tanpa strategi entry. Pemeriksaan demo tidak bisa mencegah pergantian akun saat `order_send`, yang dapat menyebabkan order pada akun live. Kode belum diuji pada MT5/broker nyata dan belum siap dipakai trading. Rincian: `experimental/MT5_ENGINE_WIP.md`.

## Runtime demo dan pengaman yang belum selesai

Worker start bersama backend, tetapi ketiadaan `data/s4_demo_runtime.json` menampilkan **MENUNGGU KONFIGURASI RISIKO**. File/jurnal `data/s4_demo_runtime.sqlite` belum dibuat secara otomatis, tidak ada setup dashboard atau sumber P&L S4 dan baseline 00.00 WIB tepercaya, dan strategi masih kosong. Guard engine tidak lagi memakai equity akun; jika sumber guard S4 tidak tersedia, entry diblokir dengan `GUARD_PNL_S4_BELUM_TERSEDIA`. Jurnal equity lama tidak menjadi baseline S4. Nilai risiko, spread/biaya, kapasitas dan akun harus ditetapkan/diuji; jangan membuat file konfigurasi dari contoh tebakan. Tidak ada password yang diminta. Uji fungsi ini masih MT5 palsu di Linux, bukan uji Windows atau broker.

Account switching saat `order_send`, partial fill, pemulihan posisi tanpa SL dan hasil order tidak pasti masih memiliki risiko terbuka. Pemeriksaan demo tidak memastikan terminal tak berganti ke live tepat saat pengiriman. Jangan gunakan terminal yang memiliki akses akun live; pemeriksaan ini bukan izin trading. BAT versi lama tidak diperbarui otomatis dan dapat menampilkan teks lama; salin BAT terbaru secara manual tanpa menghapus data.

## Guard harian khusus S4

Mesin demo tidak lagi memakai perubahan equity seluruh akun sebagai batas rugi harian. Ambangnya adalah Rp810.000 (USD45 dengan kurs tetap Rp18.000/USD), dihitung dari perubahan P&L bersih S4 termasuk komisi dan swap terhadap baseline 00.00 WIB; setelah tersentuh, latch sampai hari berikutnya. Integrasi guard telah diuji dengan collector **palsu** dan ledger simulasi, bukan histori broker. Worker bawaan **belum memiliki collector broker terverifikasi atau baseline** sehingga entry diblokir; fungsi close news/darurat untuk posisi S4 yang tercatat tetap diupayakan terlebih dahulu jika runtime dikonfigurasi. Ini bukan jaminan close. Equity manual lama tidak digunakan untuk membuka entry.
