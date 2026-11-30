# Prosedur uji MT5 demo S4 — belum siap dijalankan

**Status saat ini:** engine S4 pada `main` masih OFF. Branch pengembangan bukan rilis dan tidak boleh digunakan untuk membuka order. Langkah berikut adalah rencana pengujian setelah versi demo benar-benar selesai, ditinjau, dirilis dan dipasang. Belum ada bukti bahwa uji ini sudah dilakukan.

## Persiapan

1. Gunakan terminal MT5 Windows/VPS terpisah yang hanya login akun **demo**; jangan berganti ke akun real saat proses pengujian. Periksa jenis akun dan tipe hedging pada MT5. Snapshot dan perintah MT5 tidak atomik terhadap pergantian akun; pengaman kode tidak menghilangkan risiko tersebut.
2. Catat versi dan commit yang benar-benar dirilis serta pastikan bot terkoneksi ke terminal itu. Jangan bagikan password, token, atau nomor akun lengkap.
3. Isi news dan jam weekend yang **benar**, bukan news fiktif yang dipakai simulasi; konfirmasi rentang yang lengkap dan mapping mata uang terkait setiap simbol. Gunakan zona WIB.
4. Isi lot manual dan periksa `volume_min`, `volume_max`, `volume_step` dan nama simbol tepat dari akun broker. Jangan berasumsi USTEC menerima 0,01 lot; beda simbol/kontrak bisa berbeda.
5. Uji tanpa mengandalkan pergerakan harga pasti. Sinyal yang memenuhi syarat dapat tidak muncul selama pengamatan. Jangan memalsukan atau memaksa sinyal jika pengujian bertujuan memverifikasi aturan.

## Pemeriksaan entry

- Pastikan hanya mode demo yang diizinkan; fungsi order pada akun real harus ditolak. Catat status koneksi, jadwal, lot dan alasan tiap kandidat diblokir.
- Ketika sinyal alami memenuhi H1/M5/M1 dan semua filter, cocokkan waktu candle tertutup, pair, arah dan lot pada log dengan riwayat order/deal MT5.
- Pada posisi broker, periksa SL benar-benar terpasang saat entry dan tidak ada TP harga tetap. Periksa juga biaya dan risiko aktual; angka Rp270.000 tidak dijamin persis karena spread, biaya, gap dan slippage.
- Bila order terisi tanpa SL atau hasil tidak pasti, hentikan pengujian dan jangan mencoba entry ulang; penanganannya harus diverifikasi sebelum uji dilanjutkan.

## Pemeriksaan pengelolaan dan keselamatan

- Pastikan posisi manual/strategi lain tidak dimodifikasi atau ditutup; posisi lain tetap menghalangi pair yang sama tanpa memakai slot S4.
- Maksimum dua posisi S4 berbeda pair; urutan kandidat yang sama-sama valid mengikuti waktu sinyal.
- Periksa tangga trailing: Rp150.000→kunci Rp50.000, Rp270.000→Rp200.000, kemudian kenaikan profit Rp75.000→kunci naik Rp75.000. Broker dapat menolak modifikasi karena stop/freeze level; verifikasi SL aktual, bukan hanya log.
- Dengan jadwal news uji yang secara eksplisit disiapkan pada akun demo, cek blokir entry T−60 sampai T+30 dan penutupan hanya posisi S4 terkait mulai T−30, termasuk reconnect. Jangan menganggap news fiktif sebagai kalender untuk penggunaan sesungguhnya.
- Uji daily loss Rp810.000 terhadap baseline equity awal hari WIB di lingkungan demo terkontrol; pencapaian batas memblokir entry sampai hari berikutnya tanpa menutup posisi karena daily loss.
- Uji putus koneksi, hasil order tidak pasti, restart, close parsial dan data posisi tidak tersedia. Pastikan tidak ada order ganda dan posisi manual tetap utuh. Pengelolaan posisi S4 terverifikasi saat ada masalah lain juga perlu diuji.
- Pastikan notifikasi Telegram benar tanpa memuat token/kredensial.

## Bukti yang diperlukan

Simpan screenshot versi bot, status filter, riwayat order/deal dan posisi/SL di MT5 dengan nomor akun disamarkan, serta log yang sudah disensor. Cocokkan nomor tiket dan waktu secara lokal. Pengujian demo yang berhasil bukan jaminan hasil, keamanan, atau eksekusi pada akun real.
