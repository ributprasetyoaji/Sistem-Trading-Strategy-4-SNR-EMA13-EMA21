# Mesin MT5 demo generik — terbit sebagai eksperimen

**Risiko tinggi: belum layak trading.** `mt5_demo_engine.py` memiliki jalur `order_check`/`order_send`; interlock pengembangan telah dilepas atas permintaan pengguna. Default `enabled=False` dan pengaktifan memerlukan pemanggil eksternal dengan `enabled=True`. Worker backend eksperimental kini terhubung ke status dashboard; tanpa konfigurasi risiko dan jurnal, ia menunggu dan tidak mengirim order. Tes memakai API palsu; belum ada validasi broker/Windows. Jangan jalankan terhadap terminal yang memiliki akses akun live. Tidak ada strategi entry lama.

## Yang dibuat

- Kandidat BUY/SELL generik dengan SL dan TP pilihan; nilai lot dari file dashboard. Evaluasi ulang pair, power, news, weekend, lot broker, tick/spread, SL/TP, risiko per transaksi, margin, izin akun/terminal, posisi dan pending order pada pair. Semua batas risiko wajib diberikan pemanggil; tidak ada angka default yang dianggap instruksi pengguna.
- Eksperimen akun **demo hedging saja**, per akun/server/magic, dengan jurnal SQLite. Penguncian antarpemroses yang bekerja sama memakai satu direktori data; identitas posisi, deal, volume dan SL/TP diperiksa. Aksi dan entry yang belum pasti dicatat dan memblokir entry/retry buta setelah restart.
- Exit untuk ticket S4 yang sudah tercatat dan terverifikasi, news pair ON T−30, termasuk contoh close yang tertinggal setelah reconnect bila cakupan kalender memadai; manajemen didahulukan dari kandidat.
- Bila fill terverifikasi tetapi SL/TP berbeda atau risiko setelah fill gagal diverifikasi, catat posisi sebagai darurat dan **coba** close. Coba juga close posisi S4 yang kehilangan SL ketika siklus berikutnya berjalan. Kegagalan close/hasil tidak pasti memblokir retry buta. Ini bukan jaminan bahwa posisi terlindungi: timeout, partial fill, deal/history hilang, broker terputus, pasar tutup, akun berubah, atau proses mati dapat meninggalkan posisi terbuka.
- Guard demo tidak lagi menggunakan referensi equity seluruh akun; tabel equity lama tidak dipakai. Guard S4 menerima sumber P&L dan baseline S4 lewat komponen eksperimental yang baru diuji pada fake. Worker bawaan belum menyediakan sumber broker atau baseline terverifikasi dan memblokir entry. **Ini belum pengaman harian broker nyata.**
- Worker polling eksperimental dimulai backend tanpa provider strategi bawaan; membutuhkan konfigurasi risiko dan jurnal eksplisit.

## Kekurangan yang melarang aktivasi

1. MT5 `order_send` tidak menerima target login/server. Akun dapat berganti setelah pemeriksaan terakhir; ini **direproduksi pada fake**. Pemeriksaan setelah order tidak dapat membatalkan fill. Isolasi terminal dan kontrol operasional diperlukan, namun belum divalidasi.
2. Partial fill atau deal/history tidak tersedia bisa meninggalkan posisi tanpa ownership terverifikasi; jalur pemulihan otomatis dan alarm operator belum memadai. Hasil tidak pasti saat ini membekukan entry, bukan menyelesaikan masalah broker.
3. Referensi rugi harian belum dibuktikan, risk policy pengguna belum ditetapkan, lonjakan rugi selama offline bisa tidak terlihat, dan penanganan SL yang dimodifikasi eksternal selain hilang belum lengkap.
4. Exit news bergantung pada kalender manual yang dikonfirmasi, metadata instrumen, jam lokal, proses berjalan dan sesi pasar. Tidak ada jaminan close pada waktu yang diinginkan bila MT5/broker offline atau harga tidak tersedia.
5. FOK diwajibkan saat ini; broker/simbol yang tidak mendukungnya akan menolak. Spread, stop/freeze, margin, slippage, pembulatan dan return code belum diuji pada broker. Terminal beberapa proses atau direktori berbeda belum terbukti saling terkunci.
6. Belum ada setup journal harian/identitas yang aman pada dashboard, pencegahan dua terminal berbeda, dashboard telemetri/alert, perlindungan live, trailing, rekonsiliasi broker close/partial, ataupun pengujian demo nyata. Provider yang lambat juga dapat menunda siklus worker.

Worker dipanggil otomatis oleh backend, tetapi mesin menunggu konfigurasi risiko dan jurnal yang tidak dibuat otomatis. Jika keduanya dikonfigurasi, worker dapat melakukan tindakan close terhadap posisi S4 demo. Jangan menyatakan sistem siap trading sampai masalah tersebut diselesaikan dan tes MT5 demo sungguhan lolos. Pemeriksaan demo tidak dapat menjamin akun tidak berganti tepat saat pengiriman; eksekusi pada akun live tetap mungkin terjadi jika terminal berganti pada saat itu.
