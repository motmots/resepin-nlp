"""Satu sesi percakapan chatbot resep (pipeline RAG lengkap).

Dikembangkan dari kelas Sesi di notebooks/06_evaluasi_jawaban.ipynb, dipindah ke sini supaya bisa dipakai app.py.

    from src.chatbot import Chatbot
    bot = Chatbot()                      # memuat data dan index BM25 (beberapa detik)
    sesi = bot.sesi_baru()
    for potong in sesi.jawab_stream("aku punya tempe sama kecap"): print(potong, end="")

Jenis permintaan yang dikenali:
  - BAHAN    : "aku punya tempe sama kecap"          -> daftar resep berkelompok + bahan yang kurang
  - NAMA     : "mau masak ayam goreng mentega"       -> resep lengkap + pilihan resep lain (tanpa "bahan kurang")
  - LAGI     : "kasih ide lagi", "ada yang lain?"    -> lanjutan daftar sebelumnya
  - DETAIL   : "resep nomor 2", "tempe orek caranya" -> resep lengkap (bahan bertakaran + cara membuat)
  - TANYA    : "secukupnya itu berapa?", "bisa tanpa saus tiram?" -> jawab tentang resep yang sedang dibahas
  - TANPA    : "aku gaada saus tiram"                -> kalau ada resep yang dibahas: bisa dilewati / diganti (lihat
               _tanpa_di_resep); kalau belum ada resep yang dipilih: daftar resep tanpa bahan itu
  - di luar topik / kesehatan / sapaan               -> jawaban tetap, tanpa LLM

Daftar resep disusun oleh kode (prompt.kartu_daftar) supaya urutan, pengelompokan, dan bahan yang kurang selalu
benar. LLM menulis pembuka, resep lengkap, dan jawaban pertanyaan.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Iterator

import pandas as pd

from . import ROOT, dialog, llm, pengganti, prompt
from .bahan_app import TERLALU_UMUM, rapikan_tampilan
from .normalisasi import BAHAN_POKOK, ekstrak_bahan, muat_kamus, normalisasi
from .ejaan import Ejaan
from .kepentingan import UMUM, Kepentingan
from .peran import OPSIONAL, UTAMA, buat_peran
from .retrieval import BM25Retriever, token_norm

N_KONTEKS_UMUM = 3  # jumlah resep terkait yang diberikan ke LLM untuk pertanyaan masak umum
# kata yang ada di hampir semua pertanyaan/judul, jadi tidak menandakan resep yang relevan
KATA_UMUM = {"masak", "masakan", "memasak", "buat", "bikin", "membuat", "resep", "cara", "kak", "dong", "gimana",
             "bagaimana", "enak", "mau", "pengen", "ingin", "yang", "biar", "agar", "supaya", "tips", "simpel", "mudah"}

JAWABAN_KESEHATAN = ("Maaf, aku tidak bisa membantu soal obat, penyakit, atau informasi gizi dan kesehatan. "
                     "Untuk itu sebaiknya tanyakan ke dokter atau tenaga kesehatan ya. "
                     "Kalau soal masak, aku siap bantu: sebutkan bahan yang kamu punya atau masakan yang ingin dibuat.")
JAWABAN_LUAR_TOPIK = ("Maaf, aku cuma bisa membantu seputar masak-memasak. 🙏 "
                      "Coba sebutkan bahan yang ada di dapurmu (misalnya \"aku punya tempe sama kecap\") "
                      "atau masakan yang ingin kamu buat (misalnya \"mau masak ayam goreng mentega\").")
JAWABAN_SAPA = ("Halo! Aku Resepin. 👋 Sebutkan bahan yang kamu punya (misalnya \"aku punya ayam, kecap, "
                "sama kentang\") atau masakan yang ingin kamu buat, nanti aku carikan resepnya.")
JAWABAN_TERIMA_KASIH = "Sama-sama! Selamat memasak, semoga hasilnya enak. 😊 Kalau butuh ide lagi, tinggal tanya ya."
POLA_DETAIL = r"\b(resep\w*|lengkap\w*|cara (bikin|buat|masak|membuat)\w*|caranya|langkah\w*|bikinnya|masaknya)\b"
POLA_TAKARAN = r"\b(berapa|secukupnya|takaran\w*|sendok|gram|seberapa|banyaknya)\b"


# Merek yang sering ditulis sebagai pengganti nama bahan
MEREK = {r"sun ?kara|santan kara|\bkara\b": "santan", r"\bbango\b": "kecap manis", r"blue ?band|palmia": "margarin",
         r"\bsaori\b": "saus tiram", r"\bsasa\b|masako|royco|\bajinomoto\b": "penyedap"}
# Bahan lain yang biasanya mengandung bahan pemicu alergi
def umum_dihindari(t: str, dihindari: list[str]) -> list[str]:
    """Kata umum yang ditulis polos ("gak pake kecap", bukan "kecap asin") -> semua jenisnya (lihat UMUM)."""
    kamus, w = muat_kamus(), t.split()
    for i, x in enumerate(w):
        u = "cabai" if x == "cabe" else x
        if u not in UMUM or UMUM[u] not in dihindari:
            continue
        # "kecap asin", "daging sapi", "cabe ijo": jenisnya disebut, jadi tidak diubah
        pasangan = [f"{x} {w[i + 1]}" if i + 1 < len(w) else "", f"{w[i - 1]} {x}" if i else ""]
        if any(p in kamus for p in pasangan) or (u == "cabai" and i + 1 < len(w) and w[i + 1] in ("ijo", "keriting", "besar")):
            continue
        dihindari = [u if y == UMUM[u] else y for y in dihindari]
    return list(dict.fromkeys(dihindari))


KATA_JUDUL_UMUM = {"dan", "ala", "yang", "resep", "enak", "buat", "bikin", "cara", "with", "and", "the", "simple",
                   "mudah", "praktis", "spesial", "special", "super", "sederhana", "rumahan", "khas", "versi", "untuk"}
TURUNAN = {"udang": ("udang", "terasi", "ebi", "petis", "kerupuk", "saus tiram"),
           "telur": ("telur puyuh", "kuning telur", "putih telur", "mayones"),
           "telur ayam": ("telur", "kuning telur", "putih telur", "mayones"),
           "susu cair": ("keju", "mentega", "susu bubuk", "susu evaporasi", "susu kental manis", "susu uht", "susu full cream",
                         "yogurt", "whipping cream"),
           "seafood": ("ikan", "udang", "ebi", "cumi", "kerang", "kepiting", "rajungan", "lobster", "terasi", "petis udang"),
           "ikan": ("ikan teri", "kecap ikan", "ikan tongkol", "ikan tuna"),
           "kacang tanah": ("saus kacang", "bumbu pecel", "bumbu kacang"),
           "tepung terigu": ("tepung roti", "tepung bumbu", "mie", "roti tawar", "kulit lumpia", "kulit pangsit")}


# Isinya tips mengolah atau menyimpan bahan, bukan masakan, jadi tidak ditawarkan sebagai ide
BUKAN_RESEP = frozenset({
    2257,   # Agar daging sapi/kambing tidak berbau
    2488,   # Cara Merebus & Menyimpan Susu Sapi Murni
    6353,   # Tips Tahu Awet Tanpa Basi
    7800,   # tips mengurangi bau khas kambing
    8632,   # Tips Merebus Daging Cepat Empuk
    10337,  # Tips Menggoreng Kerupuk Udang
    13227,  # Tips mengempukkan daging
})


class Chatbot:
    """Data dan index yang dipakai bersama oleh semua sesi."""

    def __init__(self):
        proc = ROOT / "data" / "processed"
        self.resep = pd.read_csv(proc / "recipes_clean.csv").set_index("id", drop=False)
        self.fitur = pd.read_csv(proc / "recipes_fitur.csv").set_index("id")
        self.bahan_norm = {i: s.split(" | ") for i, s in zip(self.resep["id"], self.resep["bahan_norm"].fillna(""))}
        self.n_bahan = Counter(x for s in self.bahan_norm.values() for x in set(s))
        self.peran = buat_peran(self.resep)
        self.kepentingan = Kepentingan(self)
        self.ejaan = Ejaan(self.resep)
        self._bahan_semua: dict[int, frozenset[str]] = {}
        # Metode terbaik dari notebook 04: BM25 dengan normalisasi, dokumen = judul + bahan_norm
        dok = (self.resep["judul"] + " " + self.resep["bahan_norm"].fillna("")).tolist()
        self.retriever = BM25Retriever(token_norm).fit(dok)
        # Kata yang sering muncul di judul (rendang, opor, seblak, ...): "cara bikin rendang" = topik masak
        kata = Counter(w for s in self.resep["judul"].str.lower() for w in set(re.findall(r"[a-z]{3,}", s)))
        self.kata_judul = {w for w, n in kata.items() if n >= 5} - KATA_JUDUL_UMUM

    def bahan_semua(self, rid: int) -> frozenset[str]:
        """Semua bahan yang disebut resep: daftar bahan ternormalisasi, ditambah yang tertulis di judul, baris bahan, dan
        langkah (banyak resep menyebut bahan hanya di langkah, atau memakai merek: "sunkara" = santan)."""
        if rid not in self._bahan_semua:
            r = self.resep.loc[rid]
            hasil = set(self.bahan_norm[rid])
            for teks in (r["judul"], r["bahan"], r["langkah"]):
                for potong in str(teks).split(" | "):
                    dimiliki, dihindari = ekstrak_bahan(potong)
                    hasil.update(dimiliki, dihindari)
            semua = f"{r['judul']} {r['bahan']} {r['langkah']}".lower()
            hasil.update(b for pola, b in MEREK.items() if re.search(pola, semua))
            self._bahan_semua[rid] = frozenset(hasil)
        return self._bahan_semua[rid]

    def memuat(self, rid: int, bahan: str, turunan: bool = False) -> list[str]:
        """Bahan di resep rid yang sama dengan bahan (turunan=True: termasuk yang biasanya mengandungnya)."""
        ada = self.bahan_semua(rid)
        kata = set(bahan.split())
        hasil = [x for x in ada if x == bahan or (len(kata) == 1 and (turunan or bahan in UMUM) and bahan in x.split())]
        if turunan:
            hasil += [a for x in TURUNAN.get(bahan, ()) for a in ada if f" {x} " in f" {a} " and a not in hasil]
        if not hasil and re.search(rf"\b{re.escape(bahan)}\b", " ".join(str(self.resep.at[rid, k]) for k in ("judul", "bahan", "langkah")).lower()):
            hasil = [bahan]
        return hasil

    def sesi_baru(self) -> "Sesi":
        return Sesi(self)


class Sesi:
    def __init__(self, bot: Chatbot, alpha: float = 0.5, n_kandidat: int = 60, k: int = 5):
        self.bot, self.alpha, self.n_kandidat, self.k = bot, alpha, n_kandidat, k
        self.bahan, self.dihindari = [], []
        self.alergi: set[str] = set()           # bahan pemicu alergi, berlaku sepanjang sesi
        self.mode = "bahan"                     # "bahan" atau "judul" (untuk "ide lagi")
        self.kata_judul: list[str] = []         # nama masakan yang dicari pada mode judul
        self.resep_terakhir: list[int] = []     # daftar terakhir, urut sesuai nomor yang ditampilkan
        self.ditampilkan: list[int] = []        # semua resep yang pernah ditampilkan
        self.resep_dibahas: int | None = None
        self.riwayat: list[dict] = []
        self.pref = dialog.preferensi("")

    # ------------------------------------------------------------ simpan/muat (server tanpa state, mis. Vercel)
    DISIMPAN = ("bahan", "dihindari", "alergi", "mode", "kata_judul", "resep_terakhir", "ditampilkan",
                "resep_dibahas", "riwayat", "pref")

    def ke_dict(self) -> dict:
        d = {k: getattr(self, k) for k in self.DISIMPAN}
        d["alergi"] = sorted(self.alergi)
        d["riwayat"] = self.riwayat[-6:]  # hanya 6 pesan terakhir yang dikirim ke LLM
        d["resep_terakhir"] = [int(i) for i in self.resep_terakhir]
        d["ditampilkan"] = [int(i) for i in self.ditampilkan]
        d["resep_dibahas"] = None if self.resep_dibahas is None else int(self.resep_dibahas)
        return d

    def dari_dict(self, d: dict) -> "Sesi":
        """Data datang dari klien: id resep yang tidak ada dibuang supaya tidak KeyError."""
        ada = self.bot.resep.index
        for k in self.DISIMPAN:
            if k in d and d[k] is not None:
                setattr(self, k, d[k])
        self.alergi = set(self.alergi)
        self.resep_terakhir = [int(i) for i in self.resep_terakhir if i in ada]
        self.ditampilkan = [int(i) for i in self.ditampilkan if i in ada]
        if self.resep_dibahas not in ada:
            self.resep_dibahas = None
        self.pref = dialog.preferensi("") | (self.pref if isinstance(self.pref, dict) else {})
        return self

    # ------------------------------------------------------------ pencarian
    def _cari_bahan(self, k: int, kecuali: set[int] = frozenset()) -> list[dict]:
        b = self.bot
        if not self.bahan:
            return []
        kandidat = [(i, s) for i, s in b.retriever.search(" ".join(self.bahan), self.n_kandidat)
                    if i not in kecuali and i not in BUKAN_RESEP and not self._memuat_dihindari(i)]
        boleh = set(dialog.saring_preferensi([i for i, _ in kandidat], b.fitur, self.pref))
        kandidat = [(i, s) for i, s in kandidat if i in boleh]
        hasil = prompt.rerank(kandidat, b.bahan_norm, self.bahan, self.dihindari, self.alpha, k + 15,
                              terbatas=self.pref.get("terbatas", False), peran=b.peran)
        # resep yang tidak memakai satu pun bahan pengguna (cuma judulnya mirip) tidak ditawarkan
        hasil = [h for h in hasil if h["cocok"] or set(self.bahan) & b.bahan_semua(h["id"])][:k]
        for h in hasil:
            # bahan yang tertulis dengan ejaan lain ("bokcoy", "teri jengki") jangan disebut "tidak memakai"
            h["tidak_dipakai"] = [x for x in h["tidak_dipakai"] if x not in b.bahan_semua(h["id"])]
        for h in hasil:  # nama yang rusak ("nya garam", "jgn terlalu") dirapikan setelah urutan ditentukan
            rapi = (rapikan_tampilan(x, normalisasi) for x in h["kurang"])
            h["kurang"] = list(dict.fromkeys(x for x in rapi if x and x not in BAHAN_POKOK and x not in self.bahan))
        return hasil

    def _memuat_dihindari(self, rid: int) -> bool:
        # alergi tetap dihindari walaupun pengguna sudah mengganti topik
        return any(self.bot.memuat(rid, x, turunan=x in self.alergi) for x in {*self.dihindari, *self.alergi})

    def _peringatan_alergi(self, rid: int) -> dict:
        pemicu = list(dict.fromkeys(y for x in sorted(self.alergi) for y in self.bot.memuat(rid, x, turunan=True)))
        if not pemicu:
            return {}
        return {"awalan": f"⚠️ Kamu bilang alergi {', '.join(sorted(self.alergi))}, dan resep ini memakai {', '.join(pemicu)}. "
                          "Sebaiknya jangan dimasak."}

    def _cari_judul(self, k: int, kecuali: set[int] = frozenset()) -> list[dict]:
        """Cari resep berdasarkan nama masakan: utamakan judul yang paling banyak memuat kata yang dicari."""
        b = self.bot
        kata = dialog._ejaan(self.kata_judul)
        if not kata:
            return []
        hasil = []
        for i, s in b.retriever.search(" ".join(self.kata_judul), self.n_kandidat * 2):
            if i in kecuali or i in BUKAN_RESEP or self._memuat_dihindari(i):
                continue
            cocok = len(kata & dialog._kata_judul(b.resep.at[i, "judul"]))
            hasil.append({"id": i, "cocok_judul": cocok, "skor": s})
        hasil.sort(key=lambda h: (-h["cocok_judul"], -h["skor"]))
        return hasil[:k]

    def _catat(self, ids: list[int]) -> None:
        self.resep_terakhir = list(ids)
        self.ditampilkan += [i for i in ids if i not in self.ditampilkan]

    # ------------------------------------------------------------ konteks untuk LLM
    def _konteks_daftar(self, hasil: list[dict], catatan: str = "") -> str:
        b = self.bot
        baris = ["MODE: DAFTAR", f"Bahan pengguna: {', '.join(self.bahan) or '(tidak disebut)'}"]
        pref = dialog.teks_preferensi(self.pref)
        if pref:
            baris.append(f"Preferensi: {pref}")
        if catatan:
            baris.append(catatan)
        if not hasil:
            baris.append("(Tidak ada resep yang cocok. Sampaikan dengan sopan dan sarankan menyebut bahan lain.)")
        for h in hasil:
            kurang = ", ".join(h.get("kurang", [])) or "tidak ada"
            baris.append(f"- {b.resep.at[h['id'], 'judul']} [#{h['id']}] | kelompok {h.get('kelompok', '-')} | "
                         f"kurang: {kurang}")
        return "\n".join(baris)

    def _konteks_resep(self, rid: int, mode: str) -> str:
        b = self.bot
        teks = prompt.konteks_resep_lengkap(rid, b.resep, "", b.fitur).replace("KONTEKS", f"MODE: {mode}", 1)
        return teks

    # ------------------------------------------------------------ alur utama
    def proses(self, pesan: str) -> dict:
        b = self.bot
        asli, pesan = pesan, b.ejaan.perbaiki(pesan)
        info = self._proses(pesan)
        if pesan != asli:  # beri tahu pengguna kalau pesannya dibaca dengan ejaan lain
            catatan = f"_Kubaca sebagai: \"{pesan}\"_"
            info["awalan"] = catatan + ("\n\n" + info["awalan"] if info.get("awalan") else "")
        return info

    def _proses(self, pesan: str) -> dict:
        b = self.bot
        t = dialog._teks(pesan)
        dimiliki, dihindari = ekstrak_bahan(pesan)
        dihindari = umum_dihindari(t, dihindari)
        if re.search(r"\balergi\b", t):
            self.alergi |= set(dihindari)
        ada = bool(self.ditampilkan)
        k = dialog.jumlah_diminta(pesan) or self.k
        info = {"pesan": pesan, "konteks_ids": [], "konteks": "", "kartu": ""}

        # 0. Hal yang dijawab tanpa LLM
        if re.search(dialog.POLA_KESEHATAN, t):
            return info | {"intent": dialog.DI_LUAR_CAKUPAN, "jawaban_tetap": JAWABAN_KESEHATAN}
        topik_masak = bool(dimiliki or dihindari or re.search(dialog.POLA_MASAK, t)
                           or re.search(dialog.POLA_LAGI, t) or dialog.nomor_rujukan(pesan) is not None
                           or (dialog.tanya_umum(pesan) and dialog.soal_makanan(pesan))
                           # "ada telurnya nih": bahan berakhiran -nya tidak tertangkap ekstrak_bahan
                           or bool(ekstrak_bahan(dialog.tanpa_akhiran(pesan))[0])
                           or (ada and dialog.jumlah_diminta(pesan))
                           or dialog.tanya_pengganti(pesan) is not None
                           or (re.search(dialog.POLA_NAMA_MASAKAN, t) and bool(set(t.split()) & b.kata_judul)))
        if not topik_masak and ada and re.search(POLA_TAKARAN, t):
            # "garamnya berapa?": bumbu pokok tidak diekstrak sebagai bahan, jadi dicek ke bahan resep yang dibahas
            bahan_resep = BAHAN_POKOK | (b.bahan_semua(self.resep_dibahas) if self.resep_dibahas is not None else set())
            topik_masak = bool(set(dialog.tanpa_akhiran(pesan).split()) & {w for x in bahan_resep for w in x.split()})
        if re.search(dialog.POLA_TERIMA_KASIH, t) and not dimiliki:
            return info | {"intent": dialog.UMUM, "jawaban_tetap": JAWABAN_TERIMA_KASIH}
        if re.search(dialog.POLA_SAPA, t) and not dimiliki and len(t.split()) <= 4:
            return info | {"intent": dialog.UMUM, "jawaban_tetap": JAWABAN_SAPA}
        rid_judul = None
        if ada:
            # daftar terakhir didahulukan, sesuai urutan yang dilihat pengguna
            urut = self.resep_terakhir + [i for i in reversed(self.ditampilkan) if i not in self.resep_terakhir]
            rid_judul = dialog.rujukan_judul(pesan, [(i, b.resep.at[i, "judul"]) for i in urut])
        if not topik_masak and rid_judul is None:
            return info | {"intent": "DI_LUAR_TOPIK", "jawaban_tetap": JAWABAN_LUAR_TOPIK}

        # 1. Resep yang dirujuk dari daftar sebelumnya (nomor atau nama).
        #    Nama resep TIDAK dianggap rujukan kalau pesannya jelas permintaan baru
        #    ("kasih aku 5 ide menu dari ayam, mentega..." bukan pertanyaan tentang "Ayam Goreng Mentega").
        punya = re.search(dialog.POLA_PUNYA, t)
        # "telur ceplok bisa pakai mentega?" bertanya tentang resep, bukan menyebut bahan yang dimiliki
        tanya_bisa = re.search(dialog.POLA_TANYA_BISA, t) and " punya " not in f" {t} " and " kulkas" not in t
        permintaan_baru = (re.search(dialog.POLA_PERTANYAAN_BARU, t) or dialog.jumlah_diminta(pesan)
                           or re.search(r"\b(ide|menu)\b", t) or (len(dimiliki) >= 2 and punya and not tanya_bisa))
        permintaan_baru_jelas = re.search(dialog.POLA_PERTANYAAN_BARU, t) or dialog.jumlah_diminta(pesan)
        rid = None if permintaan_baru else rid_judul
        n = dialog.nomor_rujukan(pesan)
        if ada and n is not None and -len(self.resep_terakhir) <= n < len(self.resep_terakhir):
            rid = self.resep_terakhir[n]
        # "mau masak tahu dan teri" berisi daftar bahan, bukan nama masakan
        nama_masakan = (re.search(dialog.POLA_NAMA_MASAKAN, t) and not punya
                        and not dialog.menyebut_bahan(pesan))

        # 2. "ide lagi" / "ada yang lain?"
        #    "kasih 10 ide" tanpa bahan atau nama masakan baru juga berarti minta lanjutan
        minta_lagi = (re.search(dialog.POLA_LAGI, t)
                      or (dialog.jumlah_diminta(pesan) and not (nama_masakan and dialog.kata_masakan(pesan))))
        if ada and minta_lagi and not dimiliki:
            if dihindari:  # "gak ada wortel, ada resep lain?": bahan yang tidak ada jangan diabaikan
                return self._tanpa(info, dihindari, k)
            return self._daftar(info, k, lagi=True)

        # 3. Pertanyaan tentang resep yang sedang dibahas
        takaran = re.search(POLA_TAKARAN, t)
        if ada and (rid is not None or ((takaran or re.search(dialog.POLA_LANJUT, t)) and not nama_masakan
                                        and not permintaan_baru)):
            rid = rid if rid is not None else (self.resep_dibahas or self.resep_terakhir[0])
            detail = (re.search(POLA_DETAIL, t) and not takaran and not dihindari
                      and not re.search(dialog.POLA_TANYA_ISI, t))
            # "coba telur ceplok": hanya menyebut nama resepnya -> tampilkan resep lengkap
            detail = detail or (not dihindari and dialog.sebut_nama(pesan, b.resep.at[rid, "judul"]))
            tp = dialog.tanya_pengganti(pesan)
            if tp and (not b.memuat(rid, tp[0]) or pengganti.jawaban(*tp)):  # "menteganya bisa diganti apa?"
                return self._ganti(info, rid, *tp)
            if dihindari:  # "resep nomor 1 bisa tanpa saus tiram?"
                return self._tanpa_di_resep(info, rid, dihindari, dimiliki, k)
            return self._tanya(info, rid, "PENGANTAR RESEP" if detail else "TANYA RESEP")

        # 3a. "pengganti santan apa ya?" tanpa resep yang dibahas -> bukan mencari resep santan
        tp = dialog.tanya_pengganti(pesan)
        if tp and not re.search(dialog.POLA_PERTANYAAN_BARU, t):
            teks = pengganti.jawaban(*tp)
            if teks:
                return info | {"intent": dialog.UMUM, "intro": teks, "kartu": ""}
            return self._tanya_umum(info, pesan)

        # 3b. Pertanyaan tips umum yang menyebut bahan ("cara nyimpen tempe biar awet?", "kenapa santan pecah?")
        #     -> bukan daftar ide, tetapi tetap dijawab dari resep terkait (lihat _tanya_umum)
        if dialog.tanya_umum(pesan):
            return self._tanya_umum(info, pesan)
        if re.search(r"\b(simpan|nyimpen|menyimpan|disimpan|awet|tahan lama|basi|beku|freezer|kulkasin)\b", t) \
                and not re.search(dialog.POLA_PERTANYAAN_BARU, t):
            return self._tanya_umum(info, pesan)

        # 4. "aku gaada saus tiram" / "ga punya mentega, adanya margarin"
        punya_gantinya = len(dimiliki) <= 2 and re.search(
            r"\btidak (punya|ada|pakai)\b.*\b(adanya|punyanya|(tapi|cuma|cuman) (ada|punya))\b", t)
        if ada and dihindari and (not dimiliki or (self.resep_dibahas is not None and punya_gantinya
                                                   and not permintaan_baru_jelas)):
            minta_resep = re.search(r"\b(resep|menu|ide|masakan|versi|yang lain)\b", t)
            if self.resep_dibahas is not None and not minta_resep:
                return self._tanpa_di_resep(info, self.resep_dibahas, dihindari, dimiliki, k)
            return self._tanpa(info, dihindari, k)

        # 5. Pengguna menyebut nama masakan -> resep lengkap + pilihan lain (tanpa "bahan kurang")
        if nama_masakan and dialog.kata_masakan(pesan):
            self.mode, self.kata_judul = "judul", dialog.kata_masakan(pesan)
            # "mau masak oseng tempe tapi ga pake saus tiram, bisa?": cari resep masakan itu dulu, lalu jawab soal bahannya
            if dihindari and not self.alergi & set(dihindari) and re.search(r"\b(bisa|apakah|boleh|gimana|bagaimana|gapapa)\b", t):
                self.dihindari = []
                hasil = self._cari_judul(k)
                if hasil:
                    self._catat([h["id"] for h in hasil])
                    return self._tanpa_di_resep(info, hasil[0]["id"], dihindari, dimiliki, k)
            self.dihindari = dihindari
            return self._daftar_judul(info, k)

        # 6. Pengguna menyebut bahan yang dia punya
        if dimiliki:
            umum = [x for x in dimiliki if x in TERLALU_UMUM]
            kosong = [x for x in dimiliki if x not in umum and not b.n_bahan[x]]
            dimiliki = [x for x in dimiliki if x not in umum + kosong]
            catatan = [f"Di data resepku belum ada masakan yang memakai {' dan '.join(kosong)}."] if kosong else []
            catatan += [f"Kamu punya {TERLALU_UMUM[x]}" for x in umum]
            if not dimiliki:  # tidak ada bahan yang bisa dicari
                akhir = "" if umum else " Coba sebutkan bahan lain yang kamu punya ya."
                return info | {"intent": dialog.CARI_RESEP, "intro": " ".join(catatan) + akhir}
            if catatan:
                info["awalan"] = "ℹ️ " + " ".join(catatan) + f" Untuk sekarang aku carikan dari {', '.join(dimiliki)} dulu ya."
            baru = re.search(dialog.POLA_PERTANYAAN_BARU, t) or re.search(r"\b(resep|menu|masakan|ide) dari\b", t)
            tambah = (self.mode == "bahan" and bool(self.bahan) and
                      (re.search(dialog.POLA_TAMBAH, t) or (not baru and len(dimiliki) <= 2 and not punya)))
            if tambah:
                self.bahan = list(dict.fromkeys(self.bahan + dimiliki))
                self.dihindari = [x for x in dict.fromkeys(self.dihindari + dihindari) if x not in self.bahan]
                self.pref = self.pref | {kk: v for kk, v in dialog.preferensi(pesan).items() if v}
            else:
                self.bahan, self.dihindari = dimiliki, dihindari
                self.pref = dialog.preferensi(pesan)
            self.mode = "bahan"
            info = self._daftar(info, k, catatan="Bahan pengguna digabung dengan bahan sebelumnya." if tambah else "")
            # "mau masak ayam kecap mentega, tapi gak ada mentega, gimana?": sebut juga penggantinya dari daftar bersumber
            if dihindari and not self.alergi & set(dihindari) and re.search(r"\b(gimana|bagaimana|gapapa|tidak apa apa|diganti|ganti)\b", t):
                teks = [x for x in (pengganti.jawaban(h) for h in dihindari) if x]
                if teks:
                    info["kartu"] = "\n\n".join(teks) + ("\n\n" + info["kartu"] if info["kartu"] else "")
            return info

        # 6b. "akhir bulan, mau yang murah/cepat, masak apa ya?" tanpa menyebut bahan -> ide dari fitur resep
        if not dimiliki and not dihindari and (dialog.MURAH.search(t) or dialog.CEPAT.search(t)) and (
                re.search(dialog.POLA_PERTANYAAN_BARU, t) or re.search(r"\b(ide|menu|makanan|masakan|masak|resep)\b", t)):
            self.mode, self.bahan, self.dihindari = "ide", [], []
            self.pref = dialog.preferensi(pesan) | {"murah": bool(dialog.MURAH.search(t)), "cepat": bool(dialog.CEPAT.search(t))}
            return self._daftar_ide(info, k)

        # 7. Pertanyaan masak umum ("cara menyimpan tempe biar awet?")
        return self._tanya_umum(info, pesan)

    def _daftar_ide(self, info: dict, k: int, lagi: bool = False) -> dict:
        """Ide tanpa bahan: resep mudah dengan bahan sedikit. Murah = tempe/tahu/telur (data tidak memuat harga)."""
        b = self.bot
        f = b.fitur
        pilih = f[(f["kesulitan"] == "mudah") & f["n_bahan_norm"].between(3, 8) & f["n_langkah"].between(2, 6)]
        if self.pref.get("murah"):
            pilih = pilih[pilih["kategori"].isin(["Tempe", "Tahu", "Telur"])]
        if self.pref.get("cepat"):  # digoreng/ditumis saja; daging yang lama empuk dilewati (data tidak memuat lama masak)
            m = pilih["metode"].astype(str)
            pilih = pilih[m.str.contains("goreng|tumis") & ~m.str.contains("rebus|ungkep|kukus|bakar")
                          & ~pilih["kategori"].astype(str).str.contains("Sapi|Kambing")]
        if self.pref.get("pedas_maks") is not None:
            pilih = pilih[pilih["skor_pedas"] <= self.pref["pedas_maks"]]
        pilih = pilih.sort_values(["n_langkah", "n_bahan_norm"], kind="stable")
        judul = {" ".join(sorted(dialog._kata_judul(b.resep.at[i, "judul"]))) for i in self.ditampilkan} if lagi else set()
        per, hasil = {}, []
        for i in pilih.index:
            kunci = " ".join(sorted(dialog._kata_judul(b.resep.at[i, "judul"])))
            if not kunci or "tips" in kunci or kunci in judul or i in self.ditampilkan or i in BUKAN_RESEP or self._memuat_dihindari(i):
                continue
            judul.add(kunci)
            per.setdefault(str(f.at[i, "kategori"]).split(";")[0], []).append(i)  # kategori bisa kosong
        while len(hasil) < k and any(per.values()):  # bergiliran antar kategori supaya beragam
            for kat in sorted(per):
                if per[kat] and len(hasil) < k:
                    hasil.append(per[kat].pop(0))
        self._catat(hasil)
        self.resep_dibahas = None
        sifat = " dan ".join(x for x, ada in (("murah", self.pref.get("murah")), ("cepat", self.pref.get("cepat"))) if ada)
        intro = (f"Ini {len(hasil)} ide masakan yang {sifat}." if hasil else "Ide yang cocok sudah habis. Coba sebutkan bahan yang kamu punya ya.")
        if self.pref.get("murah") and hasil:
            intro += " Karena data resep tidak memuat harga, aku pilih dari tempe, tahu, dan telur."
        intro += " Kalau kamu sebutkan bahan yang ada di dapur, hasilnya bisa lebih pas." if hasil else ""
        kartu = prompt.kartu_daftar([{"id": i} for i in hasil], b.resep, f, "judul")
        return info | {"intent": dialog.LAINNYA if lagi else dialog.CARI_RESEP, "konteks_ids": list(hasil), "intro": intro,
                       "kartu": (kartu + "\n\n" + prompt.PENUTUP_DAFTAR) if kartu else ""}

    def _daftar(self, info: dict, k: int, lagi: bool = False, catatan: str = "") -> dict:
        b = self.bot
        if self.mode == "ide":
            return self._daftar_ide(info, k, lagi=lagi)
        if self.mode == "judul":
            return self._daftar_judul(info, k, lagi=lagi)
        hasil = self._cari_bahan(k, kecuali=set(self.ditampilkan) if lagi else frozenset())
        self._catat([h["id"] for h in hasil])
        self.resep_dibahas = None
        if lagi and not hasil:
            catatan = "Pengguna minta ide lagi, tetapi resep yang cocok sudah habis ditampilkan."
        kartu = prompt.kartu_daftar(hasil, b.resep, b.fitur, "bahan")
        return info | {"intent": dialog.LAINNYA if lagi else dialog.CARI_RESEP, "konteks_ids": self.resep_terakhir,
                       "intro": self._intro_bahan(hasil, lagi),
                       "kartu": (kartu + "\n\n" + prompt.PENUTUP_DAFTAR) if kartu else "", "hasil": hasil}

    def _intro_bahan(self, hasil: list[dict], lagi: bool) -> str:
        """Kalimat pembuka daftar resep. Dibuat oleh kode (bukan LLM) supaya tidak ada resep yang dikarang."""
        b = self.bot
        if not self.bahan:  # semua bahan yang disebut ternyata tidak ada lagi
            return "Bahan yang kamu sebut sudah habis nih. Coba sebutkan bahan lain yang kamu punya ya."
        bahan = ", ".join(self.bahan[:-1]) + (" dan " if len(self.bahan) > 1 else "") + self.bahan[-1]
        if not hasil:
            if lagi:
                return f"Sepertinya resep dari {bahan} sudah aku tampilkan semua. Coba tambahkan bahan lain ya!"
            return (f"Maaf, aku belum menemukan resep yang cocok dengan {bahan}"
                    + (f" tanpa {', '.join(self.dihindari)}" if self.dihindari else "") + ". Coba sebutkan bahan lain ya.")
        pref = dialog.teks_preferensi(self.pref).replace(", dahulukan resep yang tidak kurang bahan", "")
        awal = (f"Oke, ini {len(hasil)} ide lagi dari {bahan}" if lagi else f"Ini {len(hasil)} ide masakan dari {bahan}")
        awal += (f" ({pref})" if pref else "") + "."
        langsung = [h for h in hasil if not h.get("kurang")]
        if langsung:
            h = langsung[0]
            saran = f" Yang bisa langsung kamu masak tanpa beli apa-apa: **{b.resep.at[h['id'], 'judul'].strip()}**."
        else:
            h = min(hasil, key=lambda x: (-x.get("kelompok", 0), len(x.get("tidak_dipakai", [])), len(x.get("kurang", []))))
            saran = (f" Yang paling dekat dengan bahanmu: **{b.resep.at[h['id'], 'judul'].strip()}**, "
                     f"tinggal tambah {', '.join(h['kurang'][:3])}.")
        return awal + saran

    def _daftar_judul(self, info: dict, k: int, lagi: bool = False) -> dict:
        b = self.bot
        hasil = self._cari_judul(k, kecuali=set(self.ditampilkan) if lagi else frozenset())
        if not hasil:
            return info | {"intent": "CARI_NAMA", "konteks": "MODE: TANYA UMUM\n(Resep dengan nama itu tidak ditemukan "
                           "di data. Sampaikan dengan sopan dan sarankan menyebut bahan yang dimiliki.)"}
        self._catat([h["id"] for h in hasil])
        if lagi:
            kartu = prompt.kartu_daftar(hasil, b.resep, b.fitur, "judul")
            nama = " ".join(self.kata_judul)
            return info | {"intent": dialog.LAINNYA, "konteks_ids": self.resep_terakhir,
                           "intro": f"Oke, ini {len(hasil)} resep {nama} lainnya yang bisa kamu coba:",
                           "kartu": kartu + "\n\n" + prompt.PENUTUP_DAFTAR}
        # Resep paling cocok ditulis lengkap oleh LLM, sisanya jadi pilihan lain
        utama = hasil[0]["id"]
        self.resep_dibahas = utama
        kartu = prompt.kartu_daftar(hasil[1:], b.resep, b.fitur, "judul", mulai=2, judul="Pilihan resep lain:")
        return info | {"intent": "CARI_NAMA", "konteks_ids": self.resep_terakhir,
                       "konteks": self._konteks_resep(utama, "PENGANTAR RESEP"),
                       "resep_md": prompt.render_resep(utama, b.resep, b.fitur),
                       "kartu": (kartu + "\n\n" + prompt.PENUTUP_DAFTAR) if kartu else ""}

    def _tanya_umum(self, info: dict, pesan: str) -> dict:
        """Pertanyaan masak umum ("garam soto ayam seberapa?", "biar tempe orek awet gimana?").

        Tetap lewat retrieval: BM25 mengambil resep terkait (termasuk resep yang isinya tips) sebagai konteks, lalu LLM
        menjawab berdasarkan resep itu dan menyebut [#id] yang dipakai. Hanya pesan di luar topik yang tidak lewat RAG.
        Kalau tidak ada resep yang memuat bahan yang ditanyakan, LLM diminta menandai jawabannya sebagai saran umum."""
        b = self.bot
        dimiliki, dihindari = ekstrak_bahan(pesan)
        kunci = {x for x in (*dimiliki, *dihindari) if x not in BAHAN_POKOK}
        kata = dialog._kata_judul(pesan) - KATA_UMUM
        ids = []
        for i, s in b.retriever.search(pesan, 40):
            if s <= 0 or len(ids) == N_KONTEKS_UMUM:
                break
            # resep harus memuat bahan yang ditanyakan; kalau tidak ada bahan, judulnya harus berbagi kata dengan pesan
            relevan = kunci & b.bahan_semua(i) if kunci else kata & dialog._kata_judul(b.resep.at[i, "judul"])
            if self._memuat_dihindari(i) or not relevan:
                continue
            ids.append(i)
        baris = ["MODE: TANYA UMUM"]
        if ids:
            baris.append("Resep terkait dari data. Jadikan dasar jawaban, lalu sebut judul resep yang kamu pakai beserta "
                         "id-nya, ditulis persis seperti di daftar ini.")
            for i in ids:
                r = b.resep.loc[i]
                baris += ["", f"{str(r['judul']).strip()} [#{i}]", f"Bahan: {r['bahan']}",
                          f"Langkah: {prompt._ringkas(r['langkah'], 6)}"]
        else:
            baris.append("(Tidak ada resep terkait di data. Jawab dari pengetahuan umum dan awali dengan "
                         "\"Ini saran umum, bukan dari resep:\".)")
        self._catat(ids)
        self.resep_dibahas = None
        kartu = prompt.kartu_daftar([{"id": i} for i in ids], b.resep, b.fitur, "judul",
                                    judul="Resep yang jadi dasar jawaban ini") if ids else ""
        if kartu:
            kartu += "\n\n_Ketik nomornya kalau mau lihat resep lengkapnya._"
        return info | {"intent": dialog.UMUM, "konteks": "\n".join(baris), "konteks_ids": ids, "kartu": kartu}

    def _tanya(self, info: dict, rid: int, mode: str) -> dict:
        self.resep_dibahas = rid
        if rid not in self.ditampilkan:
            self.ditampilkan.append(rid)
        hasil = {"intent": dialog.TANYA_LANJUT, "konteks_ids": [rid], "konteks": self._konteks_resep(rid, mode)}
        if mode == "PENGANTAR RESEP":
            hasil["resep_md"] = prompt.render_resep(rid, self.bot.resep, self.bot.fitur)
        return info | hasil | self._peringatan_alergi(rid)

    def _alternatif(self, dihindari: list[str], k: int, kecuali: set[int] = frozenset()) -> str:
        """Daftar resep lain tanpa bahan itu (Markdown), sekaligus dicatat sebagai daftar terakhir."""
        b = self.bot
        mode = "judul" if self.mode == "judul" else "bahan"
        alt = self._cari_judul(k, kecuali=kecuali) if mode == "judul" else self._cari_bahan(k, kecuali=kecuali)
        if not alt:
            return ""
        self._catat([h["id"] for h in alt])
        kartu = prompt.kartu_daftar(alt, b.resep, b.fitur, mode, judul=f"Resep lain tanpa {', '.join(dihindari)}:")
        return kartu + "\n\n" + prompt.PENUTUP_DAFTAR

    def _hindari(self, dihindari: list[str]) -> None:
        self.dihindari = list(dict.fromkeys(self.dihindari + dihindari))
        self.bahan = [x for x in self.bahan if x not in self.dihindari]

    def _tanpa(self, info: dict, dihindari: list[str], k: int) -> dict:
        """Belum ada resep yang dipilih, atau pengguna memang minta resep lain: tampilkan daftar tanpa bahan itu."""
        self._hindari(dihindari)
        self.resep_dibahas = None
        kartu = self._alternatif(dihindari, k)
        return info | {"intent": "TANPA_BAHAN", "konteks_ids": self.resep_terakhir if kartu else [], "kartu": kartu,
                       "intro": f"Oke, aku catat kamu tidak punya {', '.join(dihindari)}."
                                + ("" if kartu else " Belum ada resep lain yang cocok tanpa bahan itu.")}

    def _ganti(self, info: dict, rid: int, bahan: str, punya: list[str]) -> dict:
        """Pertanyaan bahan pengganti untuk resep rid, dijawab dari daftar bersumber."""
        b = self.bot
        self.resep_dibahas = rid
        if rid not in self.ditampilkan:
            self.ditampilkan.append(rid)
        judul = f"**{str(b.resep.at[rid, 'judul']).strip()}** [#{rid}]"
        info = info | {"intent": dialog.TANYA_LANJUT, "konteks_ids": [rid], "kartu": ""}
        if not b.memuat(rid, bahan):
            return info | {"intro": f"Resep {judul} memang tidak memakai {bahan}, jadi tidak perlu diganti."}
        return info | {"intro": f"Untuk resep {judul}:\n\n{pengganti.jawaban(bahan, punya)}"}

    def _tanpa_di_resep(self, info: dict, rid: int, dihindari: list[str], punya: list[str], k: int) -> dict:
        """Pengguna tidak punya bahan tertentu untuk resep rid. Yang dipastikan oleh kode (tanpa batas persen):
          - bahan memang tidak dipakai di resep            -> aman, resepnya tidak perlu diubah
          - bahan tertulis opsional / pelengkap di resep   -> bisa dilewati
          - bahan ada di judul resep                       -> bahan utama: saran pengganti (LLM) + resep lain
          - selain itu                                     -> netral: seberapa sering dipakai resep sejenis + pengganti (LLM)
        Resep yang dibahas tidak pernah diganti diam-diam, dan resep lain hanya ditampilkan untuk bahan utama/alergi."""
        b = self.bot
        self.resep_dibahas = rid
        if rid not in self.ditampilkan:
            self.ditampilkan.append(rid)
        self._hindari(dihindari)
        judul, peran = f"**{str(b.resep.at[rid, 'judul']).strip()}** [#{rid}]", b.peran(rid)
        dipakai = [x for x in dihindari if b.memuat(rid, x)]
        tidak = [x for x in dihindari if x not in dipakai]
        info = info | {"intent": "TANPA_BAHAN", "konteks_ids": [rid]}

        if re.search(r"\balergi\b", dialog._teks(info["pesan"])):
            pemicu = list(dict.fromkeys(y for x in dihindari for y in b.memuat(rid, x, turunan=True)))
            if pemicu:
                kartu = self._alternatif(dihindari, k, kecuali={rid})
                teks = (f"Resep {judul} memakai {', '.join(pemicu)}, jadi sebaiknya jangan dimasak kalau kamu alergi "
                        f"{', '.join(dihindari)}."
                        + ("" if kartu else " Aku belum menemukan resep lain yang cocok tanpa bahan itu."))
                return info | {"intro": teks, "kartu": kartu, "konteks_ids": [rid, *(self.resep_terakhir if kartu else [])]}
            return info | {"kartu": "", "intro": f"Resep {judul} tidak mencantumkan {', '.join(dihindari)}, tetapi aku "
                                                 "tidak bisa menjamin aman untuk alergi. Periksa label semua bahan kemasan "
                                                 "(saus, kecap, penyedap, bumbu instan) sebelum memasak ya."}

        baris, tanya, utama = [], [], []
        if tidak:
            baris.append(f"Tenang, resep {judul} memang tidak memakai {', '.join(tidak)}, jadi aman.")
        for x in dipakai:
            if peran.get(x, UTAMA) < UTAMA:
                jenis = "opsional" if peran[x] == OPSIONAL else "pelengkap"
                baris.append(f"Gapapa, di resep {judul} {x} cuma {jenis}, jadi bisa dilewati.")
                continue
            tanya.append(x)
            if b.kepentingan.di_judul(rid, x):
                utama.append(x)
                baris.append(f"{x.capitalize()} itu bahan utama {judul}, jadi "
                             + ("penggantinya sebaiknya yang mirip." if punya else "tanpa itu hasilnya bakal beda."))
            else:
                f, n, _ = b.kepentingan.frekuensi(rid, x)
                if f is not None:
                    baris.append(f"Sebagai gambaran, {round(f * n)} dari {n} resep sejenis {judul} memakai {x}.")
        # Pengganti dari daftar bersumber yang sudah dicek; sisanya baru ditanyakan ke LLM
        dari_daftar = {x: pengganti.jawaban(x, punya) for x in tanya}
        baris += [teks for teks in dari_daftar.values() if teks]
        tanya = [x for x in tanya if not dari_daftar[x]]
        awalan = "\n\n".join(baris)
        # pengguna yang sudah menyebut penggantinya ("adanya margarin") tidak perlu ditawari resep lain
        kartu = self._alternatif(utama, k, kecuali={rid}) if utama and not punya else ""
        ganti_menu = "_Kalau mau ganti menu, ketik \"resep lain\"._"
        if not tanya:
            return info | {"intro": awalan, "kartu": kartu or (ganti_menu if any(dari_daftar.values()) else ""),
                           "konteks_ids": [rid, *(self.resep_terakhir if kartu else [])]}
        konteks = prompt.konteks_resep_lengkap(rid, b.resep, "", b.fitur).replace("KONTEKS", "MODE: TANYA RESEP", 1)
        konteks += f"\nPengguna TIDAK punya: {', '.join(tanya)}"
        if punya:
            konteks += f"\nPengguna punya: {', '.join(punya)}"
        konteks += ("\nKalimat pembuka sudah ditulis, jadi langsung sarankan bahan pengganti untuk "
                    f"{', '.join(tanya)} beserta takarannya"
                    + (f" (utamakan {', '.join(punya)} kalau cocok)" if punya else "")
                    + ". Jangan menyebut bahan itu wajib atau tidak wajib, dan jangan menyarankan resep lain. Maksimal 3 kalimat.")
        return info | {"konteks": konteks, "awalan": awalan, "kartu": kartu or ganti_menu,
                       "konteks_ids": [rid, *(self.resep_terakhir if kartu else [])]}

    # ------------------------------------------------------------ jawaban
    def _pesan_llm(self, info: dict) -> list[dict]:
        isi = f"{info['konteks']}\n\nPESAN PENGGUNA: {info['pesan']}" if info["konteks"] else info["pesan"]
        return self.riwayat[-6:] + [{"role": "user", "content": isi}]

    def _pembuka_aman(self, teks: str, rid: int) -> str:
        """Pembuka resep dari LLM. Kalau menyebut resep selain rid (mis. tertukar dengan resep di riwayat),
        diganti kalimat dari kode supaya pembuka dan resep di bawahnya tidak berbeda. Resep yang ditulis ulang
        LLM dipotong."""
        b = self.bot
        # Potong kalau LLM mulai menulis ulang resep (judul, daftar bahan, langkah): isi resep hanya dari data
        m = re.search(r"^\s*(#{1,6} |[-*•]\s|\d{1,2}[.)]\s|\**(bahan|langkah|cara (membuat|masak))\b[^\n]{0,15}:)",
                      teks, re.I | re.M)
        if m:
            teks = teks[:m.start()].strip().rstrip(":")
        polos = lambda s: " ".join(re.findall(r"[a-z]+", str(s).lower()))
        judul, isi = polos(b.resep.at[rid, "judul"]), f" {polos(teks)} "
        lain = (polos(b.resep.at[i, "judul"]) for i in self.ditampilkan if i != rid)
        salah = (set(prompt.id_disebut(teks)) - {rid}
                 or any(len(j.split()) >= 2 and j not in judul and judul not in j and f" {j} " in isi for j in lain))
        if teks.strip() and not salah:
            return teks
        return f"Siap, ini resep lengkap **{str(b.resep.at[rid, 'judul']).strip()}** [#{rid}]."

    def _selesai(self, info: dict, jawaban: str) -> dict:
        info["jawaban"] = jawaban
        info |= prompt.validasi(jawaban, info["konteks_ids"])
        # Riwayat menyimpan jawaban lengkap (termasuk daftar) supaya LLM tahu apa yang sudah ditampilkan
        self.riwayat += [{"role": "user", "content": info["pesan"]}, {"role": "assistant", "content": jawaban}]
        return info

    def jawab_stream(self, pesan: str) -> Iterator[str]:
        """Jawaban dikirim sepotong-sepotong supaya langsung terlihat di layar."""
        info = self.proses(pesan)
        if "jawaban_tetap" in info:
            teks = info.pop("jawaban_tetap")
            yield teks
        elif "intro" in info:  # daftar resep: seluruhnya dari kode
            teks = (info["awalan"] + "\n\n" if info.get("awalan") else "") + info["intro"] + ("\n\n" + info["kartu"] if info["kartu"] else "")
            yield teks
        else:
            potongan = []
            if info.get("awalan"):  # fakta dari kode, ditulis sebelum jawaban LLM
                potongan.append(info["awalan"] + "\n\n")
                yield potongan[-1]
            if info.get("resep_md"):  # pembuka dicek dulu sebelum ditampilkan
                try:
                    asli = "".join(llm.generate_stream(prompt.SYSTEM, self._pesan_llm(info)))
                    aman = self._pembuka_aman(asli, self.resep_dibahas)
                except Exception:  # LLM mati: resep lengkap dari kode tetap ditampilkan
                    asli, aman = "", "Ini resep lengkapnya."
                info["pembuka_diganti"] = aman != asli
                potongan.append(aman)
                yield aman
            else:
                # model kecil kadang mengulang baris "MODE: ..." dari konteks; awal jawaban ditahan dulu supaya bisa dibuang
                awal, lolos = "", False
                for p in llm.generate_stream(prompt.SYSTEM, self._pesan_llm(info)):
                    if not lolos:
                        awal += p
                        if len(awal) < 40 and "\n" not in awal:
                            continue
                        p, lolos = re.sub(r"^\s*MODE:[^\n]*\n?", "", awal).lstrip(), True
                        if not p:
                            continue
                    potongan.append(p)
                    yield p
                if not lolos and awal:
                    p = re.sub(r"^\s*MODE:[^\n]*\n?", "", awal).lstrip()
                    potongan.append(p)
                    yield p
            if info.get("resep_md"):
                potongan.append("\n\n" + info["resep_md"])
                yield "\n\n" + info["resep_md"]
            if info["kartu"]:
                potongan.append("\n\n" + info["kartu"])
                yield "\n\n" + info["kartu"]
            teks = "".join(potongan)
        self.info_terakhir = self._selesai(info, teks)

    def jawab(self, pesan: str) -> dict:
        teks = "".join(self.jawab_stream(pesan))
        return self.info_terakhir | {"jawaban": teks}
