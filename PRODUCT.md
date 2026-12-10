# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Orang yang memasak di rumah dan ingin mengolah bahan yang sudah ada (sisa bahan di kulkas) supaya tidak terbuang. Mereka mengetik bahan atau nama masakan dalam bahasa sehari-hari, di laptop maupun di HP. Dosen dan penguji UAS NLP menilai aplikasi ini saat demo.

## Product Purpose
Resepin adalah chatbot rekomendasi resep (tugas UAS NLP Kelompok C). Pengguna menyebut bahan yang dimiliki, bahan yang dihindari, alergi, atau preferensi (tidak pedas, tanpa oven); Resepin mencarikan resep paling cocok dan menunjukkan bahan yang masih kurang. Berhasil bila pengguna cepat menemukan resep yang bisa langsung dimasak dari bahannya.

## Positioning
Rekomendasi didasarkan pada pencarian (BM25 + normalisasi bahan + re-rank cakupan bahan) atas 14.942 resep Cookpad, bukan karangan LLM. LLM hanya menyusun jawaban dari resep yang ditemukan. Setiap resep menunjukkan bahan mana yang sudah dipunya dan mana yang kurang.

## Operating Context
- Pola pemakaian seperti ChatGPT/Claude: satu percakapan utama, riwayat percakapan di samping, bisa dipakai di website desktop dan di HP.
- Hasil akhir dijalankan lokal dengan gemma3:4b (Ollama). Versi Vercel adalah acuan UI dan alur kerja kelompok; tampilannya harus sama persis dengan versi lokal.
- LLM bisa tidak aktif (Ollama mati, kuota habis). Daftar resep, katalog, dan resep lengkap tetap jalan tanpa LLM; hanya jawaban bebas yang tidak tersedia.

## Capabilities and Constraints
- Halaman: Tanya Asisten (chat, `#/`), Semua Resep (katalog dengan cari, kategori, kesulitan, cocokkan dengan bahanku, `#/resep`), detail resep (`#/resep/<id>`), Tersimpan (`#/tersimpan`).
- Sesi, riwayat (maks. 20 percakapan) dan resep tersimpan disimpan di localStorage browser; server tidak menyimpan percakapan.
- Frontend tanpa build (HTML/CSS/JS di `public/`), backend FastAPI `api/index.py`.
- Bumbu pokok (garam, gula, minyak, bawang) dianggap selalu ada.
- Teks resep apa adanya dari Cookpad (singkatan, takaran "secukupnya").
- Website tidak menyebut nama model atau penyedia LLM.

## Brand Commitments
- Nama: Resepin. Bahasa Indonesia santai.
- Palet warna marun/rose yang sekarang dipertahankan (keputusan pemilik, 2026-12-03). Tipografi boleh diganti.
- Desain boleh berbeda total dari Figma v2.

## Evidence on Hand
- Data: 14.942 resep Cookpad (HF `sultannn/id_recipe`), 8 kategori, kamus 481 entri bahan.
- Tidak ada foto resep. Jangan memalsukan foto makanan atau testimoni.

## Product Principles
1. Bahan pengguna adalah pusatnya: tunjukkan apa yang dipunya dan apa yang kurang.
2. Jujur soal batas: bila LLM tidak aktif, katakan dan tawarkan jalan yang tetap jalan.
3. Chat dulu, jelajah kemudian.
4. Sama baiknya di HP dan laptop.

## Accessibility & Inclusion
Kontras teks minimal 4,5:1, target sentuh 44px di HP, status punya/kurang tidak hanya lewat warna.
