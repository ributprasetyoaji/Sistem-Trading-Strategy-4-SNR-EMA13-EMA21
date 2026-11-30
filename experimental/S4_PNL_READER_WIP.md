# Reader P&L S4 — pekerjaan internal

`s4_broker_pnl_wip.py` membaca account, posisi dan deal MT5 menggunakan identity journal; hanya menghitung posisi milik Strategy 4 yang tercatat. Fungsi menghitung deal profit, commission, swap dan fee ditambah profit/swap posisi terbuka; posisi manual/strategi lain tidak dijumlahkan. Ia menolak data tidak lengkap, posisi/magic asing, volume tidak cocok, journal belum direkonsiliasi, atau perubahan struktural saat baca.

**Bukan guard siap broker.** Keluaran selalu `complete=False`, meskipun konsisten secara internal: API MT5 dapat memotong histori, biaya dapat dibukukan di luar deal posisi, pembacaan tidak atomik, data/identitas dapat berubah, dan baseline P&L tepat 00.00 WIB belum direkonstruksi. Tidak ada cara dalam kode ini untuk membuktikan histori lengkap secara otomatis. Ia tidak mengirim order atau mengubah posisi dan belum terhubung ke worker/guard rilis. Jangan menjadikan estimasi ini izin entry.

20 tes reader memakai MT5 palsu. Belum ada uji pada Windows, terminal MT5 atau broker pengguna. Bot otomatis S4 dan trailing broker belum aktif. Uji demo harus mendahului keputusan terpisah tentang akun live; pengguna tidak perlu mengirim password atau token.
