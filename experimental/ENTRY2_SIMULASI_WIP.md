# Entry-2 — pekerjaan simulasi, belum terhubung trading

Sumber aturan: `uploads/LOGIC ENTRY-2.txt` dan klarifikasi pengguna. Versi updater menyertakan modul simulasi dan menampilkan pratinjau sinyal di dashboard, **bukan mengaktifkan transaksi otomatis**.

## Yang sudah dibuat

- `entry2_rules.py` mengevaluasi H1/M5/M1 dengan candle tutup, bias EMA dan penolakan Bollinger; mengembalikan informasi sinyal, bukan `Candidate` atau perintah order. Data tidak mutakhir/tidak valid memblokir sinyal. Sinyal M1 harus terbentuk setelah H1 setup tutup. Monitor menampilkan preview pada pair ON; hasil tidak dipakai sebagai perintah order.
- Kalkulator simulasi SL awal Rp270.000 per entry termasuk komisi dan swap dan tangga trailing dalam USD/IDR dengan kurs Rp18.000/USD (USD15). Koreksi pengguna menggantikan perubahan sementara Rp210.000. Target profit merupakan nominal, **bukan** harga SL dan bukan perintah modifikasi. Angka tidak menjamin hasil eksekusi di pasar.
- `entry2_daily_ledger.py`: ledger SQLite simulasi untuk batas rugi khusus S4. Total P&L S4 bersih sejak baseline 00.00 WIB, ambang Rp810.000 inklusif, status stop tetap terkunci sampai hari berikutnya, dan baseline yang tidak tersedia memblokir. Metode membutuhkan masukan total realized kumulatif dan floating, dengan cakupan, identitas dan keabsahan yang dibuktikan pemanggil. `complete`/`verified_midnight` hanyalah klaim pemanggil, bukan verifikasi broker. Guard dapat diinjeksi ke engine untuk tes palsu; worker bawaan belum menyediakan collector dan baseline broker terverifikasi, sehingga entry diblokir. Tidak terhubung ke data MT5 terverifikasi.
- `entry2_stop_planner.py` menghitung rencana harga SL awal/trailing memakai fungsi kalkulasi profit dan estimasi komisi total serta swap bertanda yang diberikan pemanggil. SL awal gagal dihitung bila estimasi biaya tidak tersedia; swap mendatang, biaya aktual dan slippage dapat berbeda dari estimasi. Ini belum terhubung ke broker, belum dipasang sebagai SL, dan tidak menjamin hasil fill.
- Pengujian berjalan dengan MT5 palsu dan Qt offscreen pada Linux. Bukan uji Windows, MT5 atau broker.

## Pilihan pengguna

Semua candle tutup; slope EMA H1 dibandingkan candle sebelumnya; silang EMA8/120 M5 pada candle terakhir membatalkan entry; penolakan M1 dengan wick dan close kembali ke band; setup H1 berlaku sampai candle H1 berikutnya tutup. SL awal Rp270.000 per entry termasuk komisi dan swap. Kurs Rp18.000/USD; trailing memakai floating harga saja (gross, tanpa komisi/swap). Rugi harian memakai perubahan P&L net transaksi S4 sejak 00.00 WIB termasuk komisi dan swap, termasuk posisi overnight; jika baseline tidak tersedia entry diblokir. Restart hari sama melanjutkan baseline/latch tersimpan. Saat batas terlampaui hanya entry baru berhenti, posisi tetap dikelola. Portofolio diminta setiap open dan close entry; Telegram opsional dan token kosong tidak boleh menjadi penghalang trading. Pengiriman Telegram belum diimplementasikan.

## Belum selesai: jangan jalankan sebagai trading

1. Data chart MT5 dan EMA/Bollinger perlu diuji paritas terhadap indikator MT5/broker termasuk seed dan histori/gap, zona waktu, serta kondisi sesi.
2. Snapshot 00.00 WIB harus dikumpulkan dan diverifikasi nyata; histori lengkap, deal, komisi/swap, posisi overnight, identitas akun dan posisi harus direkonsiliasi. Jika terlewat ketika offline dan tidak dapat dibuktikan, jangan membuat baseline. Kelewatan pelanggaran rugi saat bot offline tidak bisa dibuktikan hanya dari snapshot.
3. Engine kini menolak fallback equity dan menyediakan titik pemeriksaan guard S4, tetapi collector broker S4 dan baseline 00.00 WIB belum terverifikasi. Entry tetap diblokir pada runtime bawaan sampai itu siap dan telah diuji restart/race.
4. Harus dibuat harga SL awal dan trailing dari kalkulasi instrumen/lot broker, cek tick, spread, stop/freeze, fill, biaya dan modifikasi serta restart/reconcile. Risiko gap dan slippage tetap dapat melebihi nominal. Tidak ada trailing broker di simulasi ini.
5. Hubungkan kontrol pair/lot, news/weekend, satu posisi per pair, status dashboard dan Telegram dengan penanganan kegagalan dan pengujian; notifikasi belum dikirim. Peluncur/updater menyertakan berkas simulasi tetapi belum menjalankan transaksi Entry-2.
6. Demo harus diuji nyata di Windows/MT5/broker sebelum mempertimbangkan live, dan live membutuhkan persetujuan eksplisit terpisah. Pergantian akun saat `order_send` tidak atomik; mesin lama eksperimental dapat membuat request jika dikonfigurasi, termasuk close posisi demo, meskipun strategi belum dipasang. Jangan gunakan terminal berisi akun live.
