# Kebijakan risiko S4 v2 — WIP lokal, belum rilis

Kode kebijakan ini disertakan dalam updater utama sebagai persiapan saja, **bukan bot siap entry**. Ia tidak membuat file konfigurasi/jurnal pengguna. File `data/s4_demo_runtime.json` v1 yang sudah ada tidak diubah otomatis. Dashboard belum menyediakan pembuatan/migrasi v2. Hanya runtime yang secara eksplisit diberi konfigurasi v2 dan jurnal dengan identitas yang cocok dapat memuat kebijakan ini.

Nilai v2: tanpa filter batas spread; komisi total asumsi USD 7/lot (USD 3,50/lot per sisi), dikali lot dan dikonversi IDR dengan Rp18.000/USD; maksimal 2 posisi ber-magic S4, posisi lain pada pair yang sama tetap menghalangi entry; tick maksimum 5 detik; deviation 20 point; batas SL Rp270.000 dan daily Rp810.000. Pemeriksaan profit/harga dan aturan broker masih berlaku walau tanpa filter spread. Dua posisi pada pair lain milik manual tidak dihitung dalam batas dua S4.

Komisi ini estimasi, bukan bukti biaya aktual. Engine v2 menghitung komisi tetapi **belum memasukkan estimasi swap** ke pemeriksaan order; planner S4 dan biaya belum dihubungkan ke runtime. Kerugian SL yang benar-benar terjadi dapat melampaui batas karena swap, spread, gap, slippage, kurs/biaya broker. Jangan mengaktifkan dengan menyuntik guard palsu.

Mesin default belum memiliki provider strategi Entry-2, guard P&L khusus S4 tervalidasi, baseline 00 WIB terverifikasi atau trailing broker. Belum diuji terminal/broker nyata dan terdapat race pergantian akun ketika order dikirim. `enabled`/identitas/jurnal bukan bukti siap trading; konfigurasi yang valid dapat menyebabkan pengelolaan/close posisi demo S4 milik jurnal walaupun entry tidak tersedia. Tidak ada izin live dalam WIP ini.

Tes menggunakan MT5 palsu. Tes risiko mencakup komisi, dua mata uang, tick, spread, maksimal posisi, identitas, dan guard yang tetap memblokir saat tidak dipasang. Tes yang berhasil mengirim order menggunakan guard simulasi dan broker palsu saja.
