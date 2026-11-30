# Audit kendala entry otomatis S4 — MT5 demo

## Kesimpulan

**Belum bisa entry ke MT5 demo.** Temuan ini berdasarkan kode repo dan tes lokal, bukan pemeriksaan langsung terminal/VPS pengguna. `main` v4.76 (`8e8c7da`) dan branch pengembangan tetap menonaktifkan order, close, dan modifikasi SL pada adaptor S4. ON pada dashboard bukan izin entry. Nominal Rp5.000.000 di screenshot menunjukkan nilai yang ditampilkan dashboard, bukan bukti jalur order siap.

## Pembaruan audit WIP terbaru

Branch pengembangan kini memiliki adapter shadow opsional pada loop engine, **default OFF**. Ia hanya membaca data/posisi MT5 dan melakukan `order_check`, tidak mengirim order, menutup posisi, atau mengubah SL. Pemeriksaan daily menulis baseline/latch ke ledger lokal **terpisah** `data/s4_shadow_daily.sqlite`; itu bukan ledger trading dan tidak boleh dipakai untuk menyimpulkan proteksi broker aktif. Journal juga harus sudah ada; tidak di-bootstrap atau di-reset otomatis. Dengan shadow OFF perilaku engine tetap tidak melakukan trading. Semua uji masih memakai stub/fake, bukan terminal pengguna.

Journal schema 3 menyimpan identifier posisi dan volume. Schema 1/2 **ditolak, bukan dimigrasi atau dihapus**; belum ada jalur migrasi aman. Rekonsiliasi eksperimental memeriksa history posisi tertentu sebelum menandai posisi yang menghilang telah tertutup, tetapi belum menyelesaikan PENDING/timeout, pembukaan tanpa SL, perubahan eksternal, validasi history terhadap broker sesungguhnya, perlindungan multiproses atau race perpindahan akun. Interlock gateway dan manager tetap OFF. `main` belum diperbarui; BAT tetap menarik `main`.

## Kendala yang diperiksa

1. **Strategi tidak terhubung ke engine.** `python/command_center.py`: `scan_all()` memanggil evaluator template lama/kosong, membersihkan kandidat, `try_execute()` selalu memblokir, dan status `trade_on=False`. Evaluator dari `LOGIC ENTRY.txt` berada di `cc_s4_candidate.py`, namun baru terhubung pada adapter shadow eksperimental yang default OFF, bukan jalur transaksi.
2. **Adaptor order diblokir.** `python/cc_broker.py` MT5 `order_send`, `modify_sl` dan `close_position` menolak. Pengaman ini disengaja; membuka order saja tanpa manajemen posisi, daily loss, news dan SL akan meninggalkan perlindungan tidak lengkap.
3. **Data dan indikator.** Scanner lama meminta hanya 100 candle H1, sedangkan EMA120 butuh minimal 120. Alat shadow WIP meminta 250 H1 dan M5, 160 M1; baru diuji pada API dan candle palsu, belum terminal demo sesungguhnya. Kesesuaian timestamp dan interpretasi setup harus diuji pada data MT5 aktual.
4. **Daftar posisi belum aman dipakai untuk keputusan entry.** Pembacaan posisi dashboard lama memfilter berdasarkan konfigurasi dan menggunakan `(mt5.positions_get() or [])`, sehingga kegagalan baca bisa terlihat sebagai posisi kosong. Pengaman S4 butuh seluruh posisi akun dan harus membedakan gagal baca dari kosong. Pembaca WIP terpisah sudah menolak `None`, membaca semua magic dan mengecek akun demo/hedging, dipakai adapter shadow WIP, namun snapshot beberapa panggilan MT5 tidak atomik.
5. **Kepemilikan dan order tidak pasti.** Journal WIP hanya tes: menyimpan reservasi sinyal, memblokir status tidak pasti setelah restart dan menolak posisi dengan magic yang tidak dikenal. Konfirmasi posisi pada journal masih helper fake; rekonsiliasi penutupan broker eksperimental terbatas belum diuji pada broker nyata; belum ada pemulihan setelah timeout, pencegahan instance ganda menyeluruh, atau perlindungan database terhadap penggantian.
6. **Jadwal dan risiko belum aktif untuk order.** News/weekend baru berupa data draft; daily loss Rp810.000 dan batas dua posisi diuji paper/fake tetapi tidak mengendalikan engine utama. Pemetaan mata uang news terdampak per simbol dan sumber jadwal sebenarnya harus disediakan; news fiktif hanya untuk tes. Ledger belum melindungi secara memadai penggantian state/jam dan perpindahan akun.
7. **Lot dan SL belum divalidasi broker dalam jalur order.** Draft lot tidak dipakai order. SL Rp270.000, trailing bertahap dan tanpa TP harga tetap baru dihitung sebagai rencana; spread, nilai tick, biaya, margin, stop/freeze level dan hasil SL broker perlu diverifikasi. Lot 0,01 untuk USTEC harus dicek pada spesifikasi simbol akun Anda; tidak boleh diasumsikan valid.
8. **Telegram dan kontrol dashboard belum end-to-end.** Notifikasi transaksi dan status seluruh proteksi belum terhubung ke order S4. Terminal Windows, pengaturan Algo Trading, jenis akun demo, data pasar, pengiriman order dan pemasangan SL broker belum diuji langsung.

## Perbaikan pada branch pengembangan

- Intent close news pada simulasi dipertahankan sejak T−30 sampai sebelum T+30, supaya reconnect sesudah waktu news tetapi masih dalam periode blokir tidak langsung melupakan penutupan posisi terdampak. Tes memastikan posisi manual tidak ditutup. Ini bukan bukti close broker, dan pemulihan setelah periode tersebut masih perlu dirancang.
- Kalkulator rencana trailing mensyaratkan informasi freeze level dan menolak rencana modifikasi jika stop berada di area freeze; tetap memerlukan verifikasi aturan broker dan hasil modifikasi MT5.
- Tambahan pemeriksaan request demo tanpa transaksi menghitung estimasi risiko dan margin melalui API MT5 serta mencoba `order_check`; ini baru diuji pada stub MT5 dan belum terhubung engine. `order_check` lulus bukan order berhasil atau bukti SL terpasang.
- Suite sebelumnya: **622 passed, 2 skipped**; simulasi trace tetap `allow_live=False`. Tes sintetis bukan bukti order benar-benar dapat dieksekusi di MT5 demo.

- State machine order bergaya MT5 kini diuji dengan broker internal **fake-only**, termasuk hasil tidak pasti, verifikasi SL palsu, trailing dan close news palsu. Ini belum mengirim order ke demo/MT5 dan belum menyelesaikan rekonsiliasi broker atau race lintas proses.
- Satu siklus terpadu shadow kini menghubungkan data candle, lot, jadwal, ledger, posisi/journal dan `order_check` dengan API MT5 palsu. Adapter opsional WIP telah menghubungkan analisis ke loop engine; tetap tidak mengirim order atau mengelola posisi.

- Gateway eksperimen memiliki panggilan order MT5 dengan default OFF dan interlock keras; opt-in kode saja tidak mengaktifkannya; belum dihubungkan ke engine atau UI dan belum dites di akun demo broker. Ia belum otomatis menanggulangi posisi terisi tanpa SL; manager trailing/close news baru eksperimental serta belum teruji pada demo broker, dan ada race pergantian akun. Jangan dipakai pada terminal akun real.

- Jurnal WIP kini mencatat aksi close/trailing yang belum pasti dan memblokir entry setelah restart; pengujian masih fake. Close news untuk tiket S4 berbeda yang telah cocok journal kini dapat dicoba meskipun ada aksi lain belum selesai; aksi tak pasti pada tiket yang sama tetap tidak diulang. Ini baru diuji pada stub.

## Urutan sebelum bisa diklaim siap entry demo

1. Hubungkan strategi, lot, jadwal dan risk ledger ke satu siklus engine demo, dengan data H1/M5/M1 yang valid dan semua aturan sesuai kesepakatan.
2. Implementasikan jalur MT5 hanya-demo yang memverifikasi mode akun, identitas, snapshot semua posisi, spesifikasi volume/harga/SL dan margin; pasang SL bersamaan dengan order, tanpa TP tetap.
3. Rekonsiliasi hasil order, posisi dan SL broker; tangani rejection, timeout, duplicate, restart, perubahan akun dan posisi manual. Sambungkan news close serta trailing hanya ke posisi yang ownership-nya terbukti.
4. Uji unit/integrasi/timeout dan Windows, lalu lakukan uji terkontrol pada MT5 demo pengguna dan periksa riwayat order serta SL broker. Setelah itu barulah dapat dipertimbangkan rilis ke `main`.

Tidak ada jaminan harga SL atau nominal risiko tepat akibat gap, slippage, biaya dan kondisi broker. Jangan kirim password/token atau nomor akun lengkap.

## Hasil pengujian WIP terbaru

Setelah perubahan identifier posisi, rekonsiliasi eksperimental dan adapter shadow: **644 passed, 2 skipped**, termasuk uji Qt offscreen dengan API palsu. `compileall` dan `git diff --check` lulus. Ini bukan pengujian MT5/Windows/broker sungguhan.
