# Menu jadwal S4 — versi 4.76

## Apa yang berubah

Dashboard Qt sekarang memiliki tombol **SCHEDULE NEWS** dan **SCHEDULE WEEKEND** pada header, dengan gaya popup seperti **SESION MARKET** dan **MODULS**. Pada layar lebar kedua tombol sejajar menu lain; pada layar lebih sempit pindah ke baris kedua agar tidak terpotong. Chart, AO, dan menu lama tetap ada.

Pilih menu lalu **ISI / LIHAT JADWAL**. Data disimpan lokal dalam `data/s4_schedule.json` pada direktori kerja engine S4, tanpa mengubah data akun. Bila engine belum terverifikasi atau file jadwal rusak, penyimpanan ditolak. Jadwal contoh di layar bukan rekomendasi dan harus diganti dengan data yang benar.

## Format manual — semua waktu WIB

- News: isi tanggal awal dan akhir, lalu satu baris per acara: `2026-10-01 | 19:30 | USD | Nama berita`. Ini contoh format, **bukan jadwal news nyata**. Daftar kosong bukan bukti kalender lengkap.
- Weekend: satu baris per pair menggunakan nama persis dari broker: `XAUUSD | JUMAT | 22:00 | SENIN | 05:00`. Pair 24/7 harus dinyatakan eksplisit: `BTCUSD | 24/7`. Jam di atas hanya contoh, **bukan jam broker sebenarnya**.
- Klik **SIMPAN DRAFT**; jika ada kesalahan atau perubahan dari jendela lain, periksa pesan dan muat ulang.

## Batasan penting

Penyimpanan ini **belum mengaktifkan filter news maupun weekend**. Strategy S4, entry/exit otomatis, daily loss, SL dan trailing belum aktif atau terhubung ke broker. Menu ini tidak memodifikasi posisi atau SL/TP apa pun. News fiktif yang digunakan untuk backtest tidak diimpor secara otomatis.

## Pengujian

Tes lokal Qt offscreen, API dan penyimpanan, layout 1024–1916 piksel, updater palsu, serta engine simulasi. Tidak menguji broker MT4/MT5, terminal Windows/VPS, atau order nyata.
