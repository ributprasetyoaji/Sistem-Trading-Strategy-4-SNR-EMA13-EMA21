> **Pembaruan WIP:** adapter shadow eksperimental opsional kini terhubung ke loop engine, default OFF. Shadow hanya membaca broker dan `order_check` tanpa order, tetapi menulis baseline/latch ke ledger lokal terpisah `data/s4_shadow_daily.sqlite`. Journal schema 3 belum mendukung migrasi aman schema 1/2. Rekonsiliasi close history baru diuji stub; PENDING/timeout, fill tanpa SL, ownership eksternal, multiproses dan account-switch race belum selesai. Gateway/manager tetap hard-interlocked OFF. BAT masih mengambil `main` v4.76, bukan branch WIP. Lihat `AUDIT_KENDALA_ENTRY_MT5_DEMO.md` dan `UJI_MT5_DEMO_SETELAH_RILIS.md`.

# S4 — Tahap integrasi dan uji broker palsu

## Status penting

**Belum aktif untuk trading.** Pekerjaan ini berada di branch pengembangan, bukan `main`. Engine dan adaptor broker di `main` tetap fail-closed. Tidak ada transaksi, close, atau modifikasi SL/TP pada akun sungguhan atau demo. Menu jadwal v4.76 di `main` masih hanya menyimpan draft; filter belum digunakan untuk trading.

Tidak ada TP harga tetap sesuai kesepakatan sebelumnya; rencana menggunakan SL awal dan trailing untuk mengunci profit. Nominal tidak dapat dijamin tepat karena gap, biaya, harga, dan slippage.

## Yang disiapkan dan diuji secara lokal

- **Daily loss:** latch Rp810.000 dari baseline equity WIB per server/login, disimpan dalam SQLite uji; contoh Rp5.000.000 memicu pada Rp4.190.000, tetap berhenti meski equity pulih hari yang sama, reset pada hari WIB berikutnya. Ledger hilang/rusak ditolak dan tidak dibuat ulang diam-diam. Perlu verifikasi lebih lanjut atas integritas file, waktu/koneksi tepercaya, pemulihan, dan pemrosesan atomik bersama broker.
- **SL dan trailing:** kalkulator rencana berdasar lot manual, tick size/value, bid/ask, stop-level dan estimasi biaya. Hasilnya bukan bukti SL terpasang; tidak memasang TP tetap. Rencana trailing tidak memperlebar SL yang ada. Spesifikasi dan ownership wajib dibuktikan oleh broker sebelum ada pemakaian nyata.
- **News dan weekend:** adapter untuk jadwal dashboard memeriksa jam WIB, simbol persis broker, rentang, dan mapping mata uang eksplisit. Konfirmasi cakupan news disediakan di UI branch WIP sebagai draft, bukan di main v4.76. Perubahan news membatalkan konfirmasi sampai pengguna menyatakannya ulang. Konfirmasi pengguna tidak memverifikasi kelengkapan kalender secara independen. Close news simulasi diproses tanpa bergantung pair ON atau daily-loss latch.
- **Entry dan kapasitas:** fungsi strategi dan seleksi paper dipakai dengan broker palsu dalam memori: maksimal 2 posisi palsu S4 berbeda pair; posisi manual palsu memblokir pair yang sama, namun tidak mengambil slot S4. Prioritas kandidat mengikuti waktu konfirmasi, bukan probabilitas profit. Dedup/sinkronisasi hanya di satu proses palsu, belum aman untuk broker nyata atau restart.
- **Isolasi:** kelas uji hanya menerima tipe broker palsu lokal; tidak menerima adapter MT4/MT5. Contoh trace: `trace_fake.py`.

## Pembaruan draft lot dan alur UI-ke-simulasi

- Input lot manual disimpan secara terpisah sebagai draft, tanpa mengimpor lot aktif lama dan tanpa mengaktifkan entry. Nilai belum divalidasi ke spesifikasi broker.
- UI WIP memiliki checkbox konfirmasi cakupan news; API menyimpan status konfirmasi, perubahan kalender membatalkannya kecuali dikonfirmasi ulang. Data jadwal lama dimigrasikan secara aman sebagai belum terkonfirmasi.
- Uji UI Qt offscreen → API lokal → penyimpanan draft → fake broker berhasil membuka satu posisi palsu dengan rencana SL dan tanpa TP harga tetap, kemudian menutupnya saat news fiktif. Ini **bukan** order terminal/demo/live. Nama pair dan mapping mata uang dibuat eksplisit di tes.
- Perubahan ini hanya pada branch pengembangan. **Jangan gunakan jadwal fiktif untuk trading.** Menu pada main dan bot yang terpasang di VPS tidak diperbarui oleh branch ini.

## Pemeriksaan MT5 demo (hanya baca)

- `python/cc_s4_mt5_demo_preflight.py` adalah diagnostik lokal mandiri, **bukan aktivasi**. Ia memeriksa terminal/akun tersambung, mode akun demo yang dibaca dari MT5, hedging, izin trading, mata uang dan equity, ketersediaan snapshot posisi, nama simbol, volume min/max/step, kesegaran tick dan spesifikasi SL dari broker tanpa nilai default. Tidak ada pemanggilan kirim/ubah/tutup order dan tidak mencetak nomor akun.
- Opsi `--paper-signal` membaca H1, M5, M1 dari API MT5 dan menilai kandidat pada candle tertutup secara shadow; ia bukan engine entry dan tidak menerapkan atau membuktikan seluruh guard. H1/M5 diminta 250 candle karena EMA120 butuh cukup riwayat; scanner lama hanya meminta 100 candle H1. Gagal jika precheck demo tidak lengkap. Uji dilakukan dengan data sintetis dan API palsu.
- Saat ini pemeriksaan MT5 diuji dengan objek API palsu; **belum diuji di terminal pengguna, demo broker, atau Windows**. Meski semua pemeriksaan lulus, `entry_enabled` dan `ready_to_trade` tetap `false`. Kode keluar program tetap nonzero sebab sistem belum siap order.
- Setelah branch pengembangan tersedia pada komputer Windows yang menjalankan MT5 dan paket Python `MetaTrader5`, contoh pemeriksaan: `python python/cc_s4_mt5_demo_preflight.py XAUUSD 0.01`. Gunakan nama simbol broker persis; untuk USTEC volume 0,01 bisa ditolak bila minimum broker lebih tinggi. Jangan bagikan login, password atau token.
- Screenshot terbaru pengguna menampilkan v4.76, pesan entry dan exit OFF dan balance/equity Rp5.000.000. Angka tersebut belum membuktikan eksekusi atau memastikan sumbernya tanpa pemeriksaan langsung. `main` dan VPS belum diubah.

## Jurnal aksi manajemen — persiapan, bukan manajemen MT5

- Journal WIP versi skema 2 mencatat aksi trailing/close sebelum simulasi, memblokir entry ketika hasil aksi belum terverifikasi, dan memeriksa hasil fake sebelum menandai aksi selesai. Test mencakup timeout sesudah efek, restart, menolak trailing yang memperlebar SL, dan tidak mengelola posisi manual. Journal skema lama tidak dihapus atau dimigrasikan otomatis; ditolak sampai migrasi yang aman disediakan.
- Close news atas tiket S4 yang cocok jurnal dapat dicoba meskipun order/tindakan pada tiket lain belum pasti; aksi yang tidak pasti pada tiket yang sama tetap tidak diulang. Entry baru tetap terblokir. Ini baru diuji stub, belum membuktikan proses lintas instance atau broker nyata.

## Gateway order MT5 demo eksperimental — belum diaktifkan pada bot

- `cc_s4_mt5_demo_gateway.py` memiliki **satu panggilan `order_send` MT5**, tetapi gateway tidak terhubung ke `command_center` atau dashboard dan **default nonaktif**. Ada interlock keras: walau pemanggil membuat instance `enabled=True`, pengiriman tetap ditolak karena manajemen MT5 eksperimental belum divalidasi pada terminal demo. Tes sintetis saja yang melewati interlock menggunakan monkeypatch. Jangan jalankan pada terminal real atau di VPS produksi.
- Kode memeriksa mode demo/hedging, identitas, kondisi jadwal/daily, posisi, spesifikasi dan `order_check`; mencatat percobaan sebelum send; setelah hasil sukses memeriksa deal, posisi, volume dan SL. Jika hasil tidak pasti, status journal menahan percobaan berikutnya. Ini masih desain eksperimental; pemeriksaan SL dan biaya bergantung respons MT5 dan belum diuji broker nyata.
- Tes menggunakan stub API MT5, **bukan akun demo broker**. Jika broker mengisi posisi tanpa SL atau pemeriksaan tidak tuntas, kode memblokir order berikutnya tetapi **belum otomatis memperbaiki/menutup posisi**. Modul trailing dan close news MT5 kini ada secara eksperimental, tetapi default OFF, belum tersambung ke engine dan baru diuji stub. Pembacaan akun/order tidak atomik: pergantian akun terminal saat order dikirim dapat mengalahkan pengecekan sebelumnya. Karena itu belum layak untuk penggunaan nyata; isolasi terminal demo wajib pada pengujian mendatang.
- Pengujian statis direvisi untuk mengizinkan satu panggilan `order_send` di gateway dan satu di manager eksperimental; adaptor utama, `main` dan dashboard tetap memblokir transaksi. Seluruh suite lokal **622 passed, 2 skipped**.

## Manager dan runtime demo eksperimental

- `cc_s4_mt5_demo_manager.py` menyiapkan jalur close news dan trailing untuk tiket yang cocok journal, nama pair, magic, akun demo dan data MT5. Pengecekan dan hasil memakai stub API MT5; default OFF serta interlock keras. Kode manager memuat panggilan `order_send` tapi tidak terhubung ke dashboard atau command center.
- `cc_s4_mt5_demo_runtime.py` merangkai manajemen tiket lalu satu kandidat entry per siklus secara eksperimental. Perbedaan dengan rilis: belum ada loop produksi, pengaturan UI lengkap, pengujian terminal/Windows atau bukti akun demo sebenarnya. Interlock kedua modul tetap OFF; tes saja menggunakan monkeypatch.
- News yang diketahui tetap memunculkan intent close setelah T+30 jika posisi sudah terbuka dalam jendela news. Posisi yang baru dibuka setelah jendela tidak otomatis ditutup karena event lama. Uji ini hanya sintetis.
- Hasil close/modify yang tidak pasti tetap dicatat dan tidak diulang pada tiket yang sama. Rekonsiliasi SL otomatis, migrasi journal lama, order terisi tanpa SL, pemulihan posisi yang ditutup SL broker, dan keamanan perpindahan akun/pemanggilan multi-instance belum diselesaikan.

## Latihan state machine order bergaya MT5 — fake-only

- `cc_s4_fake_mt5_execution.py` menerima **hanya kelas FakeMT5 internal**, tidak menerima adaptor MT5 sungguhan. Siklus menghubungkan kandidat shadow ke reservasi jurnal, simulasi fill, pemeriksaan tiket/lot/SL/TP dan konfirmasi posisi palsu. Ini belum menjadi jalur order MT5.
- Uji timeout setelah fill palsu, hasil kosong/ditolak, SL hilang dan partial fill: journal tetap status tidak pasti dan siklus berikutnya, termasuk setelah restart journal, tidak mengirim ulang. Tidak ada rekonsiliasi broker sungguhan atau pemulihan otomatis.
- Uji dua slot dan dua thread pada satu objek fake, posisi manual tetap utuh, trailing fake dan close news fake meski pair OFF/daily loss. Lock hanya berlaku dalam satu objek/proses fake, bukan jaminan multiproses atau broker.
- Pengujian menggunakan data sintetis, SQLite sementara, harga fiktif dan berita fiktif; belum dijalankan di terminal Windows atau akun demo pengguna. `main` tetap OFF.

## Siklus terpadu MT5 demo secara shadow

`python/cc_s4_mt5_shadow_cycle.py` menghubungkan snapshot demo, journal WIP, ledger, lot draft, jadwal, pembacaan H1/M5/M1, evaluator S4, seleksi kandidat dan `order_check` dalam satu siklus **tanpa order**. Pengujian menggunakan API MT5 palsu dan data sintetis. Sinyal yang lolos masih bukan izin entry; `entry_enabled=False`, `order_sent=False` dan `allow_live=False`. Adapter WIP opsional memanggil siklus dari command center, tetapi tidak mengelola posisi, trailing atau close news. Ledger dalam siklus dapat menulis baseline/latch; snapshot MT5 tidak atomik, dan ownership journal masih berbasis uji, bukan bukti broker. Belum diuji terminal Windows atau akun demo pengguna.

## Pemeriksaan calon order MT5 demo tanpa mengirim

- `python/cc_s4_mt5_order_dryrun.py` menyusun request contoh dengan SL awal dan tanpa TP, lalu memanggil `order_calc_profit`, `order_calc_margin`, dan `order_check` pada API MT5 yang diberikan. Ia mengecek mode demo/hedging, lot, tick, posisi/pending pada pair, margin dan estimasi biaya eksplisit. Selalu mengembalikan `order_sent=False`, `entry_enabled=False` dan `allow_live=False`.
- Tes API memakai stub; belum dijalankan pada terminal demo pengguna. Ini bukan integrasi ke engine, tidak menegakkan kalender/daily loss/slot/ownership lengkap, dan tidak menjamin broker mengisi order atau memasang SL. Identitas, harga dan posisi dibaca dalam beberapa panggilan yang tidak atomik. Tidak ada panggilan `order_send` di modul tersebut.

## Audit lanjutan guard simulasi

- Intent close news dalam simulasi berlaku sejak T−30 sampai sebelum T+30 termasuk setelah reconnect; ini belum menutup posisi broker. Penanganan reconnect setelah T+30 masih belum diselesaikan.
- Planner SL dan trailing meminta freeze level eksplisit; rencana modifikasi yang terlalu dekat ditolak secara konservatif. Validasi dan hasil broker MT5 belum dibuktikan.
- Rincian penyebab entry OFF: `AUDIT_KENDALA_ENTRY_MT5_DEMO.md`.

## Persiapan identitas posisi dan deduplikasi order demo

- Pembaca snapshot MT5 eksperimental membaca seluruh posisi akun demo hedging tanpa memfilter posisi manual dan menolak ketika snapshot tidak tersedia atau identitas akun berubah saat pembacaan. Pembaca tidak mengirim order dan dipakai adapter shadow opsional WIP. Pembacaan beberapa panggilan MT5 **tidak atomik**.
- Journal SQLite eksperimental mengikat identitas satu akun/magic, mencatat reservasi sinyal, memblokir sinyal ganda, pair yang sudah punya posisi, lebih dari dua slot S4, dan reservasi/percobaan yang statusnya belum pasti setelah restart. Pengujian race menunjukkan dua penulis bersamaan hanya menghasilkan satu reservasi. Konfirmasi posisi saat ini hanya helper **FAKE**, bukan bukti broker.
- Belum ada pemulihan/reconciliation broker untuk order yang hasilnya tidak pasti, atau pemeriksaan integritas jika file diganti. Journal dan snapshot belum mengizinkan transaksi dan tidak menjamin keamanan live atau demo.

## Trace uji terisolasi

Akun dan seluruh posisi berikut adalah fiktif:

1. Posisi manual palsu pada XAUUSDm tetap ada dan menghalangi entry pair tersebut.
2. Dua posisi S4 palsu pada pair lain dibuat dengan rencana SL; TP tetap kosong.
3. Floating Rp270.000 menggerakkan rencana trailing dua posisi S4 palsu; posisi manual tidak diubah.
4. News fiktif T−30 menutup dua posisi S4 palsu. Pada saat sama daily loss tercapai; posisi manual palsu tetap ada.
5. Setelah equity palsu naik kembali pada hari yang sama, latch tetap memblokir entry. Hasil selalu `allow_live=False`.

Pengujian lengkap sebelumnya: **622 passed, 2 skipped**. Ini mencakup unit test, UI Qt offscreen, API lokal dan broker palsu; bukan pengujian terminal, broker demo, jaringan broker, VPS atau Windows. Test lulus tidak menjamin entry, keamanan, profit, atau harga SL sebenarnya.

## Masih wajib sebelum otomatis bisa diaktifkan

1. Sambungkan indikator, lot manual dan jadwal ke engine produksi dengan cakupan kalender yang benar-benar dikonfirmasi pengguna dan daftar mata uang terdampak per simbol. News fiktif tidak boleh dipakai live.
2. Sediakan ledger dengan perlindungan terhadap penghapusan/penggantian state, account switching, jam keliru, kehilangan koneksi, startup dan restart; recheck equity ketika akan order.
3. Implementasikan identifikasi kepemilikan S4 yang tahan restart dan aman pada akun netting/hedging; jangan kelola posisi manual/strategi lain. Terapkan dua slot, dedup dan reservasi order dengan proteksi race/ketidakpastian eksekusi broker.
4. Validasi spesifikasi real simbol, volume minimum/step, tick value, biaya, margin, stop/freeze level, harga mutakhir, dan rekonsiliasi SL dengan broker. Semua kegagalan harus menghentikan entry, bukan mematikan SL.
5. Perbaiki dan uji terpisah bridge MT4 yang memiliki masalah payload/fallback tanpa SL; bangun jalur MT5 yang aman dan verifikasi hasil order/SL/close/modify. Jangan mengubah SL/TP posisi lama.
6. Integrasikan event Telegram dan semua tampilan status secara jujur; uji kehilangan koneksi, timeout order, restart, posisi manual dan perubahan akun dengan broker palsu, lalu uji MT5 akun demo setelah pengguna siap.

Hasil backtest sebelumnya menggunakan news fiktif, data publik M1 serta asumsi terbatas. Itu bukan bukti seluruh aturan bekerja dan bukan jaminan profit. Perlu data broker, kalender news dan weekend yang benar untuk uji menyeluruh.

## Hasil pengujian WIP terbaru

Setelah perubahan identifier posisi, rekonsiliasi eksperimental dan adapter shadow: **644 passed, 2 skipped**, termasuk uji Qt offscreen dengan API palsu. `compileall` dan `git diff --check` lulus. Ini bukan pengujian MT5/Windows/broker sungguhan.
