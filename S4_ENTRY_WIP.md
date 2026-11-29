# S4 — Persiapan logic entry (belum siap dipakai trading)

**DRAFT / TIDAK TERHUBUNG ENGINE TRADING.** Modul strategi hanya simulasi yang diuji pada data sintetis. UI jadwal tersambung ke penyimpanan lokal, tetapi jadwal belum tersambung ke pengaman maupun broker. Tidak ada pengiriman order, penutupan, atau modifikasi posisi. Engine S4 dan adaptor broker masih fail-closed. Jangan mengaktifkan transaksi atau menganggap draft ini sebagai hasil uji demo/live.

## Kesepakatan pengguna

- BUY dicerminkan dari SELL: pembukaan H1 di atas EMA8 lalu turun menyentuh/menembusnya.
- Gunakan candle M1 yang telah tutup: SELL menyentuh/menembus upper BB dan tutup merah kembali di bawah band; BUY menyentuh/menembus lower BB dan tutup hijau kembali di atas band. BB periode 20 dengan deviasi 2,1 dan 3,0.
- Setup H1 berlaku sampai candle H1 berikutnya tutup. Lot akan diisi manual pada dashboard.
- Akun IDR atau USD, konversi tetap Rp18.000/USD. Budget SL awal Rp270.000 (USD15); floating Rp150.000 mengunci Rp50.000, Rp270.000 mengunci Rp200.000, lalu setiap tambahan Rp75.000 profit menaikkan target kunci Rp75.000. Tidak ada TP harga tetap.
- News manual: semua tingkat dampak, block entry 60 menit sebelum sampai 30 menit sesudah; pada T-30 menit menutup hanya posisi S4 pada instrumen terdampak. Jadwal news diisi manual oleh pengguna.
- Weekend: block 2 jam sebelum tutup dan aktif lagi saat buka; jadwal hari/jam diisi manual oleh pengguna. Pair 24/7 harus dinyatakan eksplisit.
- Maksimum 2 posisi S4 pada pair berbeda; bila lebih banyak sinyal, dahulukan sinyal terkonfirmasi paling awal (bukan estimasi probabilitas profit). Tidak ada posisi lain pada pair yang sama di seluruh akun saat entry S4. Posisi manual/strategi lain tidak boleh dimodifikasi atau ditutup oleh S4.
- Daily loss berdasarkan equity awal pukul 00.00 WIB dikurangi Rp810.000, tidak memakai equity tertinggi. Jika bot tidak terhubung pada 00.00, gunakan equity saat bot pertama terhubung sebagai baseline. Batas menghentikan entry hingga hari berikutnya, tidak menutup posisi karena daily loss.

## Hasil pengujian lokal

Pengujian mencakup data sintetis, broker palsu dalam memori, SQLite sementara, API lokal, dan tampilan Qt offscreen. Lihat laporan tahap terbaru untuk jumlah pengujian. Belum ada pengujian terminal, VPS, demo, ataupun order live.

## Isi draft

- `python/cc_s4_candidate.py`: evaluator kandidat BUY/SELL H1/M5/M1. Semua data harus OHLC valid dan closed terbaru; keluaran tidak mengizinkan transaksi.
- `python/cc_s4_money.py`: konversi nominal tetap, hitung target kunci bertingkat dan uji nominal batas equity. Belum menghitung harga SL aktual atau mengirimnya.
- `python/cc_s4_paper_plan.py`: rangkai kandidat dan pengaman sebagai keputusan paper; `allow_live` selalu false. Tidak memanggil broker.
- `python/cc_s4_guard_preparation.py`: contoh pengecekan jam weekend WIB, cakupan kalender news manual, dan deteksi posisi pada pair. Tanpa jadwal/cakupan yang valid, entry terblokir; tidak ada perintah close yang benar-benar dikirim.
- `python/cc_s4_schedule.py` dan dua menu header: menyimpan draft jadwal manual ke `data/s4_schedule.json` (relatif direktori kerja engine); validasi, revisi dan penyimpanan atomik satu proses. Kalender kosong tidak membuktikan kelengkapan; weekend 24/7 harus dinyatakan eksplisit. Penyimpanan bukan aktivasi pengaman.
- Seleksi paper mengurutkan waktu penutupan M1; posisi non-S4 tidak memakai slot S4, tetapi tetap memblokir pair yang sama. Kepemilikan dan kapasitas belum diverifikasi secara atomik di broker.
- `cc_s4_daily_ledger.py`: latch daily-loss persisten per server/login pada SQLite, hanya persiapan. Bila ledger hilang/invalid, check menolak entry; bootstrap baru harus eksplisit. Integritas terhadap file yang diganti, jam/koneksi tepercaya dan migrasi akun masih perlu pengamanan.
- `cc_s4_stop_planning.py`: perencanaan SL dan trailing berdasarkan spesifikasi tick/lot/estimasi biaya; bukan harga/SL broker terpasang.
- `cc_s4_schedule_guard.py`: adapter jadwal paper, memerlukan konfirmasi cakupan kalender dan mapping mata uang eksplisit; UI WIP menyediakan konfirmasi cakupan, tetapi pemetaan mata uang untuk engine belum disediakan.
- `cc_s4_fake_integration.py`: uji gabungan entry, SL, trailing, news close, latch dan 2 slot menggunakan **broker tiruan dalam memori**, tidak menerima adapter MT4/MT5. Sinkronisasi dan dedup hanya berlaku pada instance fake dalam satu proses.
- Pengujian tambahan menggunakan data/posisi palsu saja. Engine, chart dan adaptor broker belum memanggil modul draft ini.

## Interpretasi teknis untuk diverifikasi saat integrasi

- EMA8, EMA21, EMA120 dan Bollinger dihitung dari HL/2 sesuai konfirmasi pengguna, dengan seed EMA SMA periode pertama. Harga open H1 dibandingkan EMA8 candle sebelumnya; wick dan close dibandingkan EMA candle yang selesai. Interpretasi pembandingan H1 ini masih perlu diverifikasi.
- Konfirmasi M5 pada dua candle tertutup terbaru: EMA8 harus berada pada sisi yang benar terhadap EMA120 pada keduanya. Sentuhan/persilangan intrabar yang tidak tampak pada candle tertutup belum dideteksi.
- Satu kandidat M1 diberi identitas unik, tetapi deduplikasi, penyimpanan state, kebijakan re-entry dan pemulihan restart belum terintegrasi.
- Kalkulasi uang adalah target ideal: komisi, swap, tick value, konversi harga, jarak stop broker, gap, slippage, perubahan harga fill, dan pembulatan belum diselesaikan. SL nominal tidak dapat dijamin persis oleh broker.

## Wajib sebelum otomatis aktif

1. Integrasikan pembacaan data H1/M5/M1 yang mutakhir dan sesuai waktu broker; tampilkan status tanpa menjadikan indikator visual sebagai izin order.
2. Pulihkan kontrol lot manual dengan validasi volume/step/min/max broker dan tolak entry bila lot/SL tidak valid; tidak ada lot otomatis.
3. Sambungkan jadwal draft ke guard dengan validasi kelengkapan kalender, tanggal, waktu WIB dan masa berlaku; bila belum lengkap/kedaluwarsa, entry tetap diblokir. Pastikan nama pair/alias dan mata uang news terdampak tervalidasi.
4. Hitung harga SL dan trailing dari tick, nilai kontrak, volume, biaya dan harga bid/ask; validasi stop-level dan rekonsiliasi hasil broker. Tidak menyentuh SL/TP posisi yang ada dari luar S4.
5. Implementasikan baseline equity harian yang persisten per akun, reset WIB, latch saat terpicu dan tahan restart; daftar seluruh posisi akun harus benar-benar lengkap untuk aturan satu layer.
6. Isolasi dan buktikan kepemilikan posisi S4, termasuk kasus netting/hedging, konflik magic, restart dan status order tidak pasti. Implementasikan antrian dan kapasitas maksimum 2 secara atomik; periksa ulang semua posisi saat order. Jangan menutup posisi yang kepemilikannya tidak dapat dibuktikan.
7. Buat dan uji alur order/close/modify fail-closed yang sesuai MT5 dan MT4. Bridge MT4 lama memiliki masalah payload/order dan fallback tanpa SL; jangan mengaktifkannya tanpa perbaikan dan pengujian terpisah.
8. Integrasikan format event Telegram dan penjadwalan portofolio; jangan mengirim informasi sensitif secara tidak sengaja.
9. Uji unit, integrasi broker palsu, kondisi gagal, update, GUI, dan selanjutnya demo MT5/MT4 yang dikontrol pengguna. Tidak ada klaim jaminan hasil atau eksekusi tanpa slippage.

## Cara isi jadwal draft

Pada dashboard Qt, pilih **SCHEDULE NEWS** atau **SCHEDULE WEEKEND**, lalu **ISI / LIHAT JADWAL**. Engine harus terhubung dan terverifikasi; editor menggunakan autentikasi dashboard bila ada. News diisi satu baris per kejadian `YYYY-MM-DD | HH:MM | USD | nama` dan rentang tanggal kalender yang diinput. Weekend diisi satu baris per pair `XAUUSD | JUMAT | 22:00 | SENIN | 05:00` atau `BTCUSD | 24/7`. Semua waktu adalah WIB; contoh bukan jadwal nyata. Mengosongkan daftar news bukan bukti kalender lengkap. Server menolak format salah, revisi lama, dan file rusak; jadwal disimpan lokal, bukan sumber data broker.

**Penting:** Karena batas harian, antrean, slot, jadwal, SL, dan trailing belum terintegrasi dengan eksekusi dan belum lengkap, tidak satu pun merupakan proteksi trading aktif. Ini bukan rilis untuk dipasang pada akun trading.
