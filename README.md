# Chatbot Rekomendasi Resep dari Bahan yang Tersedia

Proyek UAS Natural Language Processing. Pengguna mengetik bahan yang ada di rumah dengan bahasa sehari-hari, lalu chatbot mencari resep masakan Indonesia yang cocok dan menjawab pertanyaan lanjutannya.

Contoh: `aku punya tempe sama kecap, masak apa ya?`

## Isi

- [Fitur](#fitur)
- [Cara kerja](#cara-kerja)
- [Cara menjalankan](#cara-menjalankan)
- [Cara memakai aplikasi](#cara-memakai-aplikasi)
- [Hasil](#hasil)
- [Struktur folder](#struktur-folder)
- [Keterbatasan](#keterbatasan)
- [Sumber data](#sumber-data)

## Fitur

- Mencari resep dari bahan yang dimiliki, dan menunjukkan bahan yang masih kurang
- Mencari resep dari nama masakan
- Memahami bahasa santai, singkatan, dan salah ketik ringan (`ayam cbe gram` dibaca `ayam cabe garam`)
- Menyaring bahan yang tidak ada, tidak disukai, atau memicu alergi
- Menyarankan bahan pengganti dari daftar bersumber, lengkap dengan tautannya
- Menjawab pertanyaan tentang resep (takaran, cara masak) dan tips memasak
- Menolak pertanyaan di luar topik serta pertanyaan kesehatan dan gizi

## Cara kerja

Sistem memakai **RAG hibrida** (*Retrieval-Augmented Generation*):

```
pesan pengguna
   │
   ▼
perbaikan ejaan → pemahaman pesan (aturan) → normalisasi nama bahan
   │
   ▼
tentang masakan? ── tidak ──→ jawaban tetap (menolak dengan sopan)
   │ ya
   ▼
retrieval BM25 (14.942 resep) → saring preferensi dan alergi
   │
   ├── daftar ide ........................ re-rank kelengkapan bahan, disusun kode (template)
   ├── bahan pengganti yang ada di tabel . dijawab dari tabel pengganti bersumber
   └── resep, pertanyaan, tips ........... resep masuk ke prompt, LLM menulis jawaban
   │
   ▼
validasi id resep → jawaban
```

Semua pertanyaan tentang masakan melewati retrieval, termasuk tips memasak (tiga resep terkait menjadi konteks). Daftar resep tidak ditulis LLM karena pada soal jebakan model lokal sering menambahkan resep di luar konteks.

## Cara menjalankan

### 1. Yang dibutuhkan

- Python 3.11 atau lebih baru (dikembangkan dengan Python 3.13)
- [Ollama](https://ollama.com/download) untuk menjalankan LLM di komputer sendiri (sekitar 3,3 GB untuk gemma3:4b), **atau** API key Gemini

Aplikasi diuji di Windows 11 dengan RAM 12 GB dan GPU 6 GB. Tanpa GPU tetap bisa, tetapi jawaban LLM lebih lambat.

### 2. Pasang library

Jalankan dari folder proyek:

```bash
python -m venv .venv
```

```bash
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

### 3. Siapkan LLM

**Pilihan A: Ollama (lokal, default)**

```bash
ollama pull gemma3:4b
```

Pastikan Ollama menyala. Kalau belum, jalankan `ollama serve` di terminal lain.

**Pilihan B: Gemini (API)**

Buat API key gratis di [Google AI Studio](https://aistudio.google.com/apikey). Dengan pilihan ini, pesan pengguna dikirim ke server Google.

### 4. Buat file `.env`

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

| Pilihan | Isi `.env` |
|---|---|
| Ollama | Tidak perlu diubah (`LLM_PROVIDER=ollama`, `LLM_MODEL=gemma3:4b`) |
| Gemini | `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash-lite`, dan `GEMINI_API_KEY=...` |

> Jangan mengunggah `.env` ke GitHub. File ini sudah ada di `.gitignore`.

### 5. Jalankan aplikasi

```bash
python -m streamlit run app.py
```

Buka `http://localhost:8501`. Pertama kali dibuka, aplikasi memuat data resep dan model sehingga perlu menunggu sebentar.

## Versi website

Hasil akhir dijalankan lokal dengan gemma3:4b (Ollama). Versi Vercel hanya acuan tampilan dan alur kerja yang disepakati kelompok; tampilannya sama persis dengan versi lokal.

Selain Streamlit, ada versi website: `public/` (HTML/CSS/JS tanpa build, mengikuti desain Figma v2) dan `api/index.py` (FastAPI yang membungkus `Chatbot`). Server tidak menyimpan percakapan; status sesi disimpan di browser dan dikirim setiap pesan.

Jalankan lokal dengan gemma3:4b (langkah 3 di atas: `ollama pull gemma3:4b`, `.env` dari `.env.example` tanpa diubah):

```bash
git pull
pip install -r api/requirements.txt uvicorn
uvicorn api.index:app --port 8000     # buka http://localhost:8000
```

Label "LLM siap" di kiri bawah berarti Ollama menyala dan gemma3:4b sudah diunduh.

Deploy ke Vercel: impor repo, biarkan Framework Preset "Other", lalu isi Environment Variables `LLM_PROVIDER`, `LLM_MODEL`, dan kunci API sesuai `.env.example`. Pengaturan fungsi dan file data ada di `vercel.json`. Tanpa kunci LLM, daftar resep, katalog, dan resep lengkap tetap jalan; hanya jawaban bebas yang tidak tersedia.

## Cara memakai aplikasi

| Mau apa | Contoh pesan |
|---|---|
| Cari ide dari bahan | `aku punya ayam, kentang, sama wortel` |
| Bahan terbatas | `cuma punya telur doang` |
| Dengan preferensi | `punya udang dan jagung, jangan pedes ya` |
| Tanpa bahan tertentu | `punya daging sapi tapi gak ada santan` |
| Alergi | `aku alergi udang, punya tahu dan sawi` |
| Cari nama masakan | `mau masak ayam goreng mentega` |
| Ide murah atau cepat | `akhir bulan mau yang murah, masak apa ya?` |
| Lihat resep lengkap | `resep nomor 2` |
| Minta pilihan lain | `ide lagi` |
| Tanya tentang resep | `garamnya secukupnya itu berapa?` |
| Tanya bahan pengganti | `santan bisa diganti apa?` |
| Tips memasak | `kenapa santan pecah?` |

Arti tanda pada daftar resep:

- ✅ bisa langsung dimasak dengan bahan yang disebut (bumbu pokok seperti garam, gula, minyak, dan bawang dianggap ada)
- 🛒 bahan yang masih kurang
- *tidak memakai* berarti resep itu tidak memakai bahan yang kamu sebut

Takaran bertanda "perkiraan" adalah saran umum, bukan dari resep aslinya.

### Kalau ada masalah

| Masalah | Solusi |
|---|---|
| `LLM belum siap: Server Ollama tidak bisa dihubungi` | Jalankan `ollama serve` |
| `Model 'gemma3:4b' belum diunduh` | Jalankan `ollama pull gemma3:4b` |
| `LLM belum siap: ..._API_KEY belum diisi` | Periksa isi `.env`, lalu jalankan ulang aplikasi |
| Jawaban pertama lama | Model sedang dimuat ke memori; jawaban berikutnya lebih cepat |
| Bahan pengganti bersumber tidak muncul | Pastikan `openpyxl` terpasang |

Daftar resep dari bahan tetap bisa dipakai walaupun LLM mati.

## Hasil

**Retrieval: 9 model** (102 pertanyaan template, label relevan diperiksa anggota kelompok, teks ternormalisasi):

| Jenis | Model | MRR | nDCG@10 |
|---|---|---|---|
| Sparse | TF-IDF | 0,706 | 0,448 |
| Sparse | **BM25** (dipakai chatbot) | 0,860 | 0,663 |
| Sparse | BM25+ | **0,935** | **0,804** |
| Dense | multilingual-e5-small | 0,395 | 0,201 |
| Dense | multilingual-e5-base | 0,335 | 0,160 |
| Dense | BGE-M3 | 0,592 | 0,338 |
| Hybrid | BM25 + e5-small (RRF) | 0,796 | 0,498 |
| Hybrid | BM25 + e5-small (skor berbobot) | 0,793 | 0,533 |
| Hybrid | BM25 + BGE-M3 (RRF) | 0,839 | 0,574 |

Normalisasi nama bahan menaikkan MRR secara signifikan pada TF-IDF, BM25, dan embedding (Wilcoxon, p < 0,01). Chatbot tetap memakai BM25: BM25+ mengangkat resep berbahan banyak (bahan kurang pada 5 teratas 4,11 vs 3,71; p < 0,001; lihat `scripts/bandingkan_bm25plus.py`), dan setelah re-rank keduanya tidak berbeda signifikan. BM25+ diimplementasikan ulang sesuai Lv & Zhai (2011) karena versi `rank_bm25` menambahkan delta ke semua dokumen. Data uji dibuat dari template dan relevansinya bergantung pada kamus yang sama.

**Perbandingan LLM** (102 soal; kepatuhan dinilai otomatis, isi 72 soal dinilai juru masak secara buta):

| Model | Patuh aturan | Isi benar (juru masak) | Skor isi (0–3) | Median waktu |
|---|---|---|---|---|
| gemini-3.5-flash-lite | 100/102 | 68/72 | 2,80 | 2,4 detik |
| gemma3:4b | 74/102 | 52/72 | 2,45 | 4,5 detik |
| qwen2.5:7b | 54/102 | 46/72 | 2,39 | 7,0 detik |

Aplikasi memakai gemma3:4b karena berjalan lokal (pesan tidak dikirim ke pihak luar, tanpa kuota API, bisa tanpa internet).

**Uji pengguna** (70 pertanyaan tulisan anggota kelompok, 1.248 resep, 1 penilai, buta): chatbot memperoleh nDCG@5 tertinggi (0,706) di antara tujuh sistem (Friedman, p < 0,001).

## Struktur folder

```
app.py                  aplikasi Streamlit
requirements.txt        library untuk aplikasi
requirements_uas.txt    library untuk notebook dan eksperimen
.env.example            contoh pengaturan LLM
src/
  chatbot.py            alur percakapan
  dialog.py             pemahaman pesan
  normalisasi.py        pembersihan dan normalisasi nama bahan
  ejaan.py              perbaikan salah ketik
  bahan_app.py          bahan tambahan dan perapian nama bahan
  retrieval.py          TF-IDF, BM25, embedding
  prompt.py             prompt LLM, re-rank, validasi
  peran.py, fitur.py    peran bahan dan fitur resep
  kepentingan.py        frekuensi bahan pada resep sejenis
  pengganti.py          bahan pengganti bersumber
  llm.py                Ollama, Gemini, Claude
  banding.py            perbandingan LLM
notebooks/              01 EDA sampai 08 evaluasi re-rank
scripts/                unduh dan persiapan data, eksperimen retrieval 9 model,
                        perbandingan LLM, data uji tambahan, halaman penilaian manual
  uji_aplikasi/          uji coba aplikasi (rute pesan, bahan tidak dimiliki, alergi, bahan di langkah,
                        resep sejenis, waktu jawab); file .txt berisi hasil yang dipakai di laporan
data/
  processed/            data resep bersih
  kamus_bahan.csv       kamus normalisasi (481 entri)
  pengganti_bahan*      bahan pengganti dan sumbernya
  eval/                 data uji dan hasil evaluasi
```

Data mentah dan cache embedding tidak disertakan. Untuk menjalankan ulang eksperimen:

```bash
pip install -r requirements_uas.txt
```

```bash
python scripts/download_data.py
```

Cache embedding dibuat otomatis oleh notebook yang membutuhkannya. `notebooks/06` berasal dari chatbot versi lama dan digantikan oleh notebook 07 dan 08.

## Keterbatasan

- Data resep berasal dari Cookpad (2018) dan berpusat pada ayam, sapi, kambing, ikan, udang, tahu, tempe, dan telur. Resep dari bahan lain sedikit.
- Pertanyaan tips memakai resep terkait sebagai konteks, tetapi resep yang terambil kadang hanya berkaitan sebagian, sehingga jawabannya tetap bisa keliru.
- Pemahaman pesan memakai aturan: pertanyaan takaran yang menyebut nama masakan (mis. "lagi masak soto ayam, garamnya seberapa?") kadang dibaca sebagai daftar bahan.
- Penyaringan alergi belum lengkap. Selalu periksa sendiri bahan resepnya; chatbot ini bukan sumber informasi medis.
- Uji pengguna dinilai oleh satu anggota kelompok. Isi jawaban LLM dinilai oleh seorang juru masak; 72 jawaban dari 24 soal pertama juga dinilai anggota kelompok kedua (`lembar_nilai_llm_manusia.xlsx`) dengan kesepakatan yang belum tinggi (kappa 0,55 untuk kebenaran isi, kappa berbobot 0,38 untuk kejelasan). `lembar_nilai_llm.xlsx` berisi penilaian LLM (Claude) yang tidak dipakai di laporan.

## Sumber data

- Dataset: [Sultannn/id_recipe](https://huggingface.co/datasets/Sultannn/id_recipe) (HuggingFace), berasal dari [Indonesian Food Recipes](https://www.kaggle.com/datasets/canggih/indonesian-food-recipes) (Kaggle), yang dikumpulkan dari Cookpad pada 2018
- Bahan pengganti: 15 sumber (62 baris, 49 dipakai), lihat `data/pengganti_bahan.csv`

Proyek ini dibuat untuk keperluan akademik.
