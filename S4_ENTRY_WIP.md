# S4 — Persiapan logic entry (belum siap dipakai trading)

**DRAFT / TIDAK TERHUBUNG ENGINE.** Tiga modul di bawah hanya fungsi murni yang diuji pada data sintetis. Tidak ada pengiriman order, penutupan, atau modifikasi posisi. Engine S4 dan adaptor broker masih fail-closed. Jangan mengaktifkan transaksi atau menganggap draft ini sebagai hasil uji demo/live.

## Kesepakatan pengguna

- BUY dicerminkan dari SELL: pembukaan H1 di atas EMA8 lalu turun menyentuh/menembusnya.
- Gunakan candle M1 yang telah tutup: SELL menyentuh/menembus upper BB dan tutup merah kembali di bawah band; BUY menyentuh/menembus lower BB dan tutup hijau kembali di atas band. BB periode 20 dengan deviasi 2,1 dan 3,0.
- Setup H1 berlaku sampai candle H1 berikutnya tutup. Lot akan diisi manual pada dashboard.
- Akun IDR atau USD, konversi tetap Rp18.000/USD. Budget SL awal Rp270.000 (USD15); floating Rp150.000 mengunci Rp50.000, Rp270.000 mengunci Rp200.000, lalu setiap tambahan Rp75.000 profit menaikkan target kunci Rp75.000. Tidak ada TP harga tetap.
- News manual: semua tingkat dampak, block entry 60 menit sebelum sampai 30 menit sesudah; pada T-30 menit menutup hanya posisi S4 pada instrumen terdampak. Menu news akan disediakan kemudian oleh pengguna.
- Weekend: block 2 jam sebelum tutup dan aktif lagi saat buka; jadwal hari/jam akan diberikan manual kemudian oleh pengguna. Pair 24/7 harus dinyatakan eksplisit.
- Tidak ada posisi lain pada pair yang sama di seluruh akun saat entry S4. Posisi manual/strategi lain tidak boleh dimodifikasi atau ditutup oleh S4.
- Daily loss berdasarkan equity awal pukul 00.00 WIB dikurangi Rp510.000, tidak memakai equity tertinggi. Jika bot tidak terhubung pada 00.00, gunakan equity saat bot pertama terhubung sebagai baseline. Batas menghentikan entry hingga hari berikutnya, tidak menutup posisi karena daily loss.

## Hasil pengujian lokal

Pengujian terisolasi: 416 passed, 2 skipped, termasuk 33 tes draft sintetis. Belum ada pengujian terminal, VPS, demo, ataupun order live.

## Isi draft

- `python/cc_s4_candidate.py`: evaluator kandidat BUY/SELL H1/M5/M1. Semua data harus OHLC valid dan closed terbaru; keluaran tidak mengizinkan transaksi.
- `python/cc_s4_money.py`: konversi nominal tetap, hitung target kunci bertingkat dan uji nominal batas equity. Belum menghitung harga SL aktual atau mengirimnya.
- `python/cc_s4_paper_plan.py`: rangkai kandidat dan pengaman sebagai keputusan paper; `allow_live` selalu false. Tidak memanggil broker.
- `python/cc_s4_guard_preparation.py`: contoh pengecekan jam weekend WIB, cakupan kalender news manual, dan deteksi posisi pada pair. Tanpa jadwal/cakupan yang valid, entry terblokir; tidak ada perintah close yang benar-benar dikirim.
- Pengujian tambahan menggunakan data/posisi palsu saja. Engine, chart dan adaptor broker belum memanggil modul draft ini.

## Interpretasi teknis untuk diverifikasi saat integrasi

- EMA dan Bollinger dihitung dari HL/2 seperti indikator chart, dengan seed EMA SMA periode pertama. Harga open H1 dibandingkan EMA8 candle sebelumnya; wick dan close dibandingkan EMA candle yang selesai.
- Konfirmasi M5 pada dua candle tertutup terbaru: EMA8 harus berada pada sisi yang benar terhadap EMA120 pada keduanya. Sentuhan/persilangan intrabar yang tidak tampak pada candle tertutup belum dideteksi.
- Satu kandidat M1 diberi identitas unik, tetapi deduplikasi, penyimpanan state, kebijakan re-entry dan pemulihan restart belum terintegrasi.
- Kalkulasi uang adalah target ideal: komisi, swap, tick value, konversi harga, jarak stop broker, gap, slippage, perubahan harga fill, dan pembulatan belum diselesaikan. SL nominal tidak dapat dijamin persis oleh broker.

## Wajib sebelum otomatis aktif

1. Integrasikan pembacaan data H1/M5/M1 yang mutakhir dan sesuai waktu broker; tampilkan status tanpa menjadikan indikator visual sebagai izin order.
2. Pulihkan kontrol lot manual dengan validasi volume/step/min/max broker dan tolak entry bila lot/SL tidak valid; tidak ada lot otomatis.
3. Lengkapi penyimpanan jadwal news dan weekend yang akan dimasukkan pengguna; bila belum lengkap/kedaluwarsa, entry tetap diblokir. Pastikan nama pair/alias dan mata uang news terdampak tervalidasi.
4. Hitung harga SL dan trailing dari tick, nilai kontrak, volume, biaya dan harga bid/ask; validasi stop-level dan rekonsiliasi hasil broker. Tidak menyentuh SL/TP posisi yang ada dari luar S4.
5. Implementasikan baseline equity harian yang persisten per akun, reset WIB, latch saat terpicu dan tahan restart; daftar seluruh posisi akun harus benar-benar lengkap untuk aturan satu layer.
6. Isolasi dan buktikan kepemilikan posisi S4, termasuk kasus netting/hedging, konflik magic, restart dan status order tidak pasti. Jangan menutup posisi yang kepemilikannya tidak dapat dibuktikan.
7. Buat dan uji alur order/close/modify fail-closed yang sesuai MT5 dan MT4. Bridge MT4 lama memiliki masalah payload/order dan fallback tanpa SL; jangan mengaktifkannya tanpa perbaikan dan pengujian terpisah.
8. Integrasikan format event Telegram dan penjadwalan portofolio; jangan mengirim informasi sensitif secara tidak sengaja.
9. Uji unit, integrasi broker palsu, kondisi gagal, update, GUI, dan selanjutnya demo MT5/MT4 yang dikontrol pengguna. Tidak ada klaim jaminan hasil atau eksekusi tanpa slippage.
