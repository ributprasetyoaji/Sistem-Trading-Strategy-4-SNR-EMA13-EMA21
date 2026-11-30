# Fondasi simulasi dan mesin MT5 eksperimental

`paper_engine.py` menyediakan kerangka kandidat generik, contoh pemeriksaan kontrol, SL/TP dan risiko simulasi, state machine/jurnal SQLite, prioritas penutupan news serta exit berdasarkan permintaan pemanggil. Ia **tidak berisi strategi lama atau baru**, tidak berjalan dari launcher/dashboard, dan secara eksplisit hanya menerima objek `PaperBroker` lokal yang seluruh posisi dan aksinya berada di memori. Angka risiko/ukuran kontrak pada tes adalah contoh fiktif, bukan aturan pengguna.

`cycle` harus dipanggil oleh program lain untuk setiap siklus. Ini bukan scheduler otomatis. Ia memproses posisi fake terdaftar sebelum entry, memblokir pending hasil yang belum pasti, dan tidak langsung membuka kembali setelah close. Model memori tidak membuktikan isolasi antarpemroses, fill, SL/TP, kondisi race, atau rekonsiliasi pada broker sungguhan; tidak mengimplementasikan trailing, P&L/SL fill, daily loss, spread/komisi broker, margin, atau proteksi live.

`mt5_readiness_diagnostic.py` hanya membaca MT5 yang sedang login untuk menyajikan beberapa hambatan; bukan izin trading atau pemeriksaan atomik. Ia tidak meminta/menyimpan kredensial, tidak mengubah Market Watch dan tidak mengirim transaksi. Jalankan pada Windows **setelah memperbarui program dan memeriksa terminal yang dipilih**:

```
python experimental\mt5_readiness_diagnostic.py NAMA_SIMBOL_BROKER
```

Pemilihan terminal default oleh MT5 Python perlu diperiksa langsung oleh pengguna. Uji pada Windows belum dilakukan. Data pribadi akun tidak perlu dibagikan; hasil diagnostik tidak menampilkan nomor login/server.

**Worker backend dapat terhubung ke mesin MT5 eksperimental setelah konfigurasi risiko dan jurnal disiapkan. Belum ada strategi entry; jangan menyamakan hasil tes fake dengan kelayakan demo/live.**

## Mesin MT5 eksperimental

`mt5_demo_engine.py` dan `demo_order_journal.py` berisi prototipe yang dapat memanggil `order_send` bila dipakai oleh pemanggil eksternal dengan `enabled=True`. Interlock pengembangan telah dilepas atas permintaan pengguna; **default nonaktif**, belum ada strategi; worker dashboard baru membutuhkan konfigurasi risiko dan jurnal yang tidak dibuat otomatis. Pemeriksaan demo tidak atomik terhadap penggantian akun; ada risiko transaksi pada akun live jika akun terminal berganti saat pengiriman. Belum diuji pada Windows/broker dan belum siap dipakai trading. Lihat `MT5_ENGINE_WIP.md`.

`connected_runtime.py` adalah jembatan worker eksperimental yang dimulai backend dan melaporkan status ke dashboard. Ia hanya menggunakan strategi kosong secara default dan tidak membuat konfigurasi risiko/jurnal atau baseline harian; bila disiapkan, dapat melakukan manajemen posisi demo S4. Belum diuji broker/Windows; lihat `MT5_ENGINE_WIP.md`.

## Pratinjau Entry-2 Strategy 4

Monitor dapat menampilkan sinyal Entry-2 pada pair ON, tetapi itu hanya simulasi dan tidak tersambung ke order. Modul ledger harian juga hanya simulasi tanpa data broker terverifikasi. SL, trailing, sumber P&L S4 terverifikasi dan Telegram belum aktif untuk order. Engine kini menolak guard equity seluruh akun dan memblokir entry bila sumber P&L S4 belum tersedia. Lihat `ENTRY2_SIMULASI_WIP.md`.
