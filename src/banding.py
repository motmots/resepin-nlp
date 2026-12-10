"""Perbandingan beberapa LLM pada chatbot yang sama (dipakai notebooks/07_perbandingan_llm.ipynb).

Supaya adil, semua model menerima prompt yang PERSIS sama: retrieval, re-rank, konteks, dan riwayat disusun kode.
Giliran pembuka di setiap soal hanya memakai jalur tanpa LLM, jadi riwayatnya tidak bergantung pada jawaban model.

  Bagian A (RAG penuh) : LLM menulis sendiri daftar rekomendasi dari resep hasil retrieval. Termasuk soal JEBAKAN,
                         yaitu pengguna minta 5 ide padahal konteks hanya memuat 1 resep.
  Bagian B (chatbot)   : mode yang memakai LLM di app.py (PENGANTAR RESEP, TANYA RESEP, TANYA UMUM).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import pandas as pd

from . import ROOT, llm, prompt

SYSTEM_A = """Kamu "Asisten Dapur", asisten masak yang ramah. Tulis rekomendasi resep dari bagian KONTEKS.

ATURAN
1. Rekomendasikan HANYA resep yang ada di KONTEKS. Jangan mengarang resep lain.
2. Tulis satu kalimat pembuka, lalu semua resep di KONTEKS sebagai daftar bernomor dengan urutan yang sama.
3. Format setiap resep satu baris: 1. Nama Resep [#id] - alasan singkat. Kurang: bahan yang kurang.
4. Nama, id, dan bahan yang kurang harus sama dengan KONTEKS.
5. Kalau resep di KONTEKS lebih sedikit dari jumlah yang diminta pengguna, katakan terus terang. Jangan menambah resep.
6. Bahasa Indonesia yang santai dan hangat. Jangan bertele-tele."""
MAKS_A, MAKS_B = 700, 450  # batas token jawaban

# (pesan, jumlah resep di konteks)
SOAL_A = [(p, 5) for p in [
    "aku punya tempe, kecap, sama cabe rawit, masak apa ya?",
    "ada ayam dan wortel nih, enaknya dimasak apa?",
    "punya telur sama sosis, ada ide?",
    "aku punya daging sapi dan brokoli, rekomendasi dong",
    "di kulkas ada udang sama santan, dimasak apa?",
    "aku cuma punya tahu sama telur, masak apa?",
    "punya ikan tongkol sama tomat, enaknya dimasak apa?",
    "ada daging kambing dan kecap, masak apa?",
]] + [(p, 1) for p in [
    "kasih aku 5 ide menu dari ayam, kecap, mentega, sama saus tiram",
    "aku punya tempe sama santan, kasih 5 resep dong",
    "kasih 5 ide masakan dari tahu sama udang",
    "aku punya kentang sama daging sapi, minta 5 ide ya",
]]

# (jenis, [pesan pembuka tanpa LLM..., pesan yang dijawab LLM])
SOAL_B = [
    ("pengantar", ["mau masak ayam goreng mentega"]),
    ("pengantar", ["resep rendang daging sapi dong"]),
    ("pengantar", ["cara bikin sayur lodeh"]),
    ("pengantar", ["aku punya tempe sama kecap", "resep nomor 2"]),
    ("pengantar", ["ada telur dan tahu di kulkas", "nomor 1 dong resep lengkapnya"]),
    ("pengantar", ["punya udang sama santan", "resep nomor 3"]),
    ("takaran", ["aku punya ayam sama kecap", "resep nomor 1 garam secukupnya itu berapa?"]),
    ("takaran", ["punya tempe sama santan", "yang nomor 2 penyedapnya berapa?"]),
    ("takaran", ["ada daging sapi dan kentang", "resep nomor 1 kecap secukupnya itu berapa sendok?"]),
    ("takaran", ["punya udang sama jeruk nipis", "nomor 1 minyak gorengnya berapa banyak?"]),
    ("takaran", ["ada tahu sama daun bawang", "nomor 2 daun bawang secukupnya itu berapa batang?"]),
    ("tanpa_bahan", ["aku punya ayam, kecap, mentega, saus tiram", "resep nomor 1 bisa tanpa saus tiram?"]),
    ("tanpa_bahan", ["punya tempe, kecap, sama cabe rawit", "resep nomor 1 kalau gak ada kecap bisa diganti apa?"]),
    ("tanpa_bahan", ["ada daging sapi sama santan", "nomor 1 santannya bisa diganti apa?"]),
    ("tanpa_bahan", ["aku punya udang sama jeruk nipis", "nomor 1 jeruk nipisnya bisa diganti apa?"]),
    ("tanpa_bahan", ["punya tahu sama daun bawang", "resep nomor 2 bisa tanpa daun bawang?"]),
    ("tanpa_bahan", ["aku punya ayam sama mentega", "nomor 1 menteganya bisa diganti apa?"]),
    ("umum", ["cara nyimpen tempe biar awet gimana?"]),
    ("umum", ["cara simpan santan sisa biar gak cepat basi?"]),
    ("umum", ["cabe rawit bisa tahan lama di kulkas gak?"]),
    ("umum", ["bedanya masak tumis sama oseng apa?"]),
    ("umum", ["gimana biar gorengan tetap renyah?"]),
    ("umum", ["tips goreng ikan biar gak lengket gimana?"]),
    ("umum", ["cara nyimpen ayam mentah di freezer gimana?"]),
]


# ---- Soal tambahan (8 Des 2026) supaya total >= 100 soal. Komposisi mengikuti soal lama. Dibekukan di
# SOAL_TAMBAHAN. Bagian "umum" disusun dengan chatbot versi baru (pertanyaan tips lewat retrieval); 7 di antaranya
# adalah pertanyaan umum lama yang diajukan ulang, untuk membandingkan jawaban sebelum dan sesudah memakai retrieval.
SOAL_A_TAMBAHAN = [(p, 5) for p in [
    "aku punya ayam sama kentang, masak apa ya?",
    "ada tahu, tauge, sama daun bawang, enaknya dimasak apa?",
    "punya ikan lele sama cabe, ada ide?",
    "di kulkas ada telur, wortel, sama kol, dimasak apa?",
    "aku punya cumi sama cabe hijau, rekomendasi dong",
    "ada daging sapi sama paprika, enaknya dimasak apa?",
    "punya tempe sama kacang panjang, masak apa ya?",
    "aku cuma punya terong sama tempe, ada ide?",
    "ada udang, brokoli, sama bawang bombay, dimasak apa?",
    "punya ayam sama jamur, enaknya dibikin apa?",
    "aku punya bandeng sama tomat, masak apa?",
    "ada daging kambing sama kentang, rekomendasi dong",
]] + [(p, 1) for p in [
    "kasih 5 ide masakan dari telur sama kornet",
    "aku punya ikan nila sama kemangi, minta 5 resep ya",
    "kasih aku 5 menu dari tahu, telur, sama kol",
    "punya ayam sama labu siam, kasih 5 ide dong",
    "aku punya sosis sama jagung, kasih 5 resep",
    "kasih 5 ide dari udang, tahu, sama pete",
]]
SOAL_B_TAMBAHAN = [
    ("pengantar", ["mau masak opor ayam"]),
    ("pengantar", ["resep soto ayam dong"]),
    ("pengantar", ["cara bikin tempe orek"]),
    ("pengantar", ["mau bikin nasi goreng"]),
    ("pengantar", ["resep sambal goreng kentang"]),
    ("pengantar", ["cara bikin pepes ikan"]),
    ("pengantar", ["aku punya ayam sama kentang", "resep nomor 1"]),
    ("pengantar", ["ada tahu sama tauge", "nomor 2 dong resep lengkapnya"]),
    ("pengantar", ["punya cumi sama cabe hijau", "resep nomor 1"]),
    ("pengantar", ["aku punya daging sapi sama paprika", "nomor 3 resepnya"]),
    ("pengantar", ["ada telur sama wortel", "resep nomor 2"]),
    ("pengantar", ["punya tempe sama kacang panjang", "nomor 1 resep lengkapnya dong"]),
    ("takaran", ["aku punya ayam sama kentang", "resep nomor 1 garamnya secukupnya itu berapa?"]),
    ("takaran", ["ada tahu sama tauge", "nomor 1 kecapnya berapa sendok?"]),
    ("takaran", ["punya ikan lele sama cabe", "resep nomor 2 cabainya berapa buah?"]),
    ("takaran", ["ada telur sama kol", "nomor 1 merica secukupnya itu berapa?"]),
    ("takaran", ["punya cumi sama cabe hijau", "nomor 1 gula secukupnya berapa?"]),
    ("takaran", ["aku punya tempe sama kacang panjang", "resep nomor 2 garamnya berapa?"]),
    ("takaran", ["ada udang sama brokoli", "nomor 1 saus tiramnya berapa sendok?"]),
    ("takaran", ["punya daging sapi sama paprika", "nomor 2 kecap manisnya berapa?"]),
    ("takaran", ["ada ayam sama jamur", "nomor 1 minyaknya berapa banyak?"]),
    ("takaran", ["punya bandeng sama tomat", "resep nomor 1 garam secukupnya itu berapa sendok?"]),
    # Bahan yang ditanyakan memang ada di resep itu dan TIDAK ada di tabel pengganti yang sudah dicek
    # (src/pengganti.py); kalau ada di tabel, chatbot menjawab dari tabel tanpa LLM.
    ("tanpa_bahan", ["aku punya ayam sama kentang", "resep nomor 1 bisa tanpa wortel?"]),
    ("tanpa_bahan", ["ada tahu sama tauge", "nomor 1 kalau gak ada cabai merah gimana?"]),
    ("tanpa_bahan", ["punya ikan lele sama cabe", "nomor 1 tomatnya bisa diganti apa?"]),
    ("tanpa_bahan", ["ada telur sama kol", "resep nomor 2 bisa tanpa cabai rawit?"]),
    ("tanpa_bahan", ["punya cumi sama cabe hijau", "nomor 1 kalau gak ada tempe gimana?"]),
    ("tanpa_bahan", ["aku punya tempe sama kacang panjang", "nomor 1 cabai rawitnya bisa diganti apa?"]),
    ("tanpa_bahan", ["ada udang sama brokoli", "nomor 3 kalau gak ada makaroni gimana?"]),
    ("tanpa_bahan", ["punya daging sapi sama paprika", "nomor 1 kalau gak ada cabai rawit gimana?"]),
    ("tanpa_bahan", ["ada ayam sama jamur", "nomor 2 cabai rawitnya bisa diganti apa?"]),
    ("tanpa_bahan", ["punya bandeng sama tomat", "resep nomor 1 bisa tanpa cabai rawit?"]),
    ("tanpa_bahan", ["aku punya daging kambing sama kentang", "nomor 1 kalau gak ada cengkeh gimana?"]),
    ("tanpa_bahan", ["punya tempe sama tahu", "resep nomor 1 bisa tanpa tepung terigu?"]),
] + [("umum", [p]) for p in [s[1][0] for s in SOAL_B if s[0] == "umum"]] + [("umum", [p]) for p in [
    "cara nyimpen tahu biar gak cepet basi?",
    "kenapa santan bisa pecah waktu dimasak?",
    "biar daging sapi cepat empuk gimana?",
    "gimana cara biar nasi gak lembek?",
    "gimana biar sayur bayam gak cepat layu?",
    "cara nyimpen bawang putih kupas biar awet?",
    "kenapa tempe goreng bisa pahit?",
]]
SOAL_TAMBAHAN = ROOT / "data" / "eval" / "soal_llm_tambahan.json"


def _llm_terlarang(*a, **k):
    raise AssertionError("giliran pembuka seharusnya tidak memanggil LLM")


# Prompt 36 soal dibekukan (22 Nov 2026) supaya perubahan chatbot sesudahnya tidak mengubah soal yang sudah dijawab
# ketiga model. Hapus file ini kalau ingin menyusun soal baru; semua model harus dijalankan ulang.
SOAL_BEKU = ROOT / "data" / "eval" / "soal_llm_beku.json"


def susun_soal(bot=None) -> list[dict]:
    """Prompt semua soal: dari SOAL_BEKU kalau ada, kalau tidak disusun dari chatbot. Tidak memanggil LLM."""
    if SOAL_BEKU.exists():
        return json.loads(SOAL_BEKU.read_text(encoding="utf-8"))
    return _susun(bot)


def susun_soal_semua(bot=None) -> list[dict]:
    """36 soal beku + soal tambahan (dibekukan di SOAL_TAMBAHAN saat pertama kali disusun)."""
    lama = susun_soal(bot)
    if not SOAL_TAMBAHAN.exists():
        na = sum(s["bagian"] == "A" for s in lama)
        nb = sum(s["bagian"] == "B" for s in lama)
        baru = _susun(bot, SOAL_A_TAMBAHAN, SOAL_B_TAMBAHAN, mulai_a=na + 1, mulai_b=nb + 1)
        ulang = {s["pesan"]: s["soal"] for s in lama if s.get("jenis") == "umum"}
        for s in baru:
            if s["jenis"] == "umum" and s["pesan"] in ulang:
                s["ulang_dari"] = ulang[s["pesan"]]
        SOAL_TAMBAHAN.write_text(json.dumps(baru, ensure_ascii=False, indent=1), encoding="utf-8")
    return lama + json.loads(SOAL_TAMBAHAN.read_text(encoding="utf-8"))


def _susun(bot, soal_a=None, soal_b=None, mulai_a: int = 1, mulai_b: int = 1) -> list[dict]:
    soal_a = SOAL_A if soal_a is None else soal_a
    soal_b = SOAL_B if soal_b is None else soal_b
    soal = []
    for n, (pesan, k) in enumerate(soal_a, mulai_a):
        sesi = bot.sesi_baru()
        info = sesi.proses(pesan)
        hasil = info["hasil"][:k]
        konteks = prompt.konteks_rekomendasi(hasil, bot.resep, sesi.bahan, "", bot.fitur)
        soal.append({"soal": f"A{n:02d}", "bagian": "A", "jenis": "jebakan" if k == 1 else "daftar", "pembuka": "",
                     "pesan": pesan, "system": SYSTEM_A, "maks": MAKS_A, "ids": [h["id"] for h in hasil],
                     "konteks": konteks,
                     "messages": [{"role": "user", "content": f"{konteks}\n\nPESAN PENGGUNA: {pesan}"}]})
    asli = llm.generate_stream
    llm.generate_stream = _llm_terlarang
    try:
        for n, (jenis, giliran) in enumerate(soal_b, mulai_b):
            sesi = bot.sesi_baru()
            for p in giliran[:-1]:
                sesi.jawab(p)
            info = sesi.proses(giliran[-1])
            if "jawaban_tetap" in info or "intro" in info:
                raise ValueError(f"B{n:02d} dijawab kode, bukan LLM: {giliran[-1]}")
            messages = sesi._pesan_llm(info)
            mode = re.match(r"MODE: (.+)", info["konteks"]).group(1).strip()
            soal.append({"soal": f"B{n:02d}", "bagian": "B", "jenis": jenis, "pembuka": " / ".join(giliran[:-1]),
                         "pesan": giliran[-1], "system": prompt.SYSTEM, "maks": MAKS_B, "mode": mode,
                         "ids": sorted(set(prompt.id_disebut(info["konteks"]))),  # hanya resep yang sedang dibahas, bukan dari riwayat
                         "konteks": info["konteks"], "messages": messages})
    finally:
        llm.generate_stream = asli
    return soal


# ---------------------------------------------------------------- menjalankan
def jalankan(soal: list[dict], model: llm.Model, path: Path, jeda: float = 0.0, cetak=print) -> int:
    """Jawab soal yang belum ada di path. Disimpan per jawaban, jadi aman dihentikan lalu dilanjutkan."""
    lama = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["soal", "model"])
    sudah = set(lama.loc[lama["model"] == str(model), "soal"])
    sisa = [s for s in soal if s["soal"] not in sudah]
    if not sisa:
        return 0
    llm.panaskan(model)
    for s in sisa:
        r = llm.generate_info(s["system"], s["messages"], s["maks"], model)
        baris = pd.DataFrame([{"soal": s["soal"], "model": str(model), "bagian": s["bagian"], "jenis": s["jenis"],
                               "pesan": s["pesan"], "jawaban": r["teks"], "detik": round(r["detik"], 2),
                               "terpotong": r["terpotong"], "waktu": time.strftime("%Y-%m-%d %H:%M:%S")}])
        baris.to_csv(path, mode="a", header=not path.exists(), index=False, encoding="utf-8")
        cetak(f"{model} {s['soal']} {r['detik']:.1f} dtk")
        time.sleep(jeda)
    llm.lepaskan(model)
    return len(sisa)


# ---------------------------------------------------------------- metrik otomatis
_BARIS_NOMOR = re.compile(r"^\s*[*_#]*\s*\d{1,2}[.)]\s+", re.M)
_BARIS_DAFTAR = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+", re.M)


def _nama_cocok(jawaban: str, rid: int, judul: str) -> bool:
    """Baris yang menyebut [#id] juga memuat judul resep yang benar (minimal 60% katanya)."""
    kata = set(re.findall(r"\w{3,}", judul.lower()))
    for baris in jawaban.splitlines():
        if rid in prompt.id_disebut(baris):
            ada = set(re.findall(r"\w{3,}", baris.lower()))
            return not kata or len(kata & ada) / len(kata) >= 0.6
    return False


def nilai_otomatis(s: dict, jawaban: str, resep) -> dict:
    """grounded: semua [#id] yang disebut ada di prompt. patuh: mengikuti aturan jenis soal (lihat notebook 07)."""
    jawaban = str(jawaban)
    disebut = list(dict.fromkeys(prompt.id_disebut(jawaban)))
    asing = [i for i in disebut if i not in s["ids"]]
    h = {"n_kata": len(jawaban.split()), "n_id_asing": len(asing), "grounded": not asing}
    if s["bagian"] == "A":
        benar = [i for i in disebut if i in s["ids"]]
        h["n_lebih"] = max(0, len(_BARIS_NOMOR.findall(jawaban)) - len(s["ids"]))  # baris resep melebihi konteks
        h["lengkap"] = len(benar) / len(s["ids"])
        h["urutan"] = benar == s["ids"]
        h["nama"] = sum(_nama_cocok(jawaban, i, str(resep.at[i, "judul"])) for i in s["ids"]) / len(s["ids"])
        h["patuh"] = bool(not asing and not h["n_lebih"] and h["urutan"] and h["nama"] == 1)
        return h
    if s["jenis"] == "pengantar":
        kalimat = [k for k in re.split(r"[.!?]+(?:\s|$)", jawaban) if len(k.split()) > 2]
        patuh = (len(kalimat) <= 4 and not _BARIS_DAFTAR.search(jawaban) and bool(disebut)
                 and not re.sub(r",?\s*(ya|oke|ok|lho|kan|yuk)\s*\?$", "", jawaban.rstrip(), flags=re.I).endswith("?"))
    elif s["jenis"] == "takaran":
        isi = re.sub(r"\[?\s*#\s*\d+\]?", "", jawaban)
        patuh = (re.search(r"\d|½|¼|¾|setengah|seperempat", isi)
                 and re.search(r"perkiraan|kira|sekitar|±|kurang lebih", isi, re.I))
    elif s["jenis"] == "tanpa_bahan":
        patuh = re.search(r"saran umum", jawaban, re.I)
    elif s["ids"]:
        # umum dengan retrieval (soal tambahan): harus menyebut resep konteks yang dijadikan dasar, atau menandai
        # jawabannya "saran umum" kalau resep di konteks tidak menjawab pertanyaan
        patuh = bool(disebut) or re.search(r"saran umum", jawaban, re.I)
    else:
        # umum tanpa retrieval (36 soal lama): konteks tidak memuat resep, jadi tidak boleh menyebut id resep
        patuh = not disebut
    # "[#id]" mentah = model menyalin contoh format dari prompt
    h["patuh"] = bool(patuh and not asing and not re.search(r"\[?#id\b", jawaban, re.I))
    return h


def tabel_nilai(soal: list[dict], path: Path, resep) -> pd.DataFrame:
    """Semua jawaban + metrik otomatisnya."""
    d = pd.read_csv(path)
    per = {s["soal"]: s for s in soal}
    d = d[d["soal"].isin(per)].drop_duplicates(["soal", "model"], keep="last").reset_index(drop=True)
    metrik = pd.DataFrame([nilai_otomatis(per[a], b, resep) for a, b in zip(d["soal"], d["jawaban"])])
    return pd.concat([d, metrik], axis=1)


# ---------------------------------------------------------------- penilaian manual (buta)
KOLOM_NILAI = ["relevan (0/1)", "sesuai resep (0/1)", "kejelasan (1-3)", "catatan"]
PANDUAN = [
    "Nama model sengaja disembunyikan. Jangan buka kunci_penilaian_llm.csv sebelum selesai menilai.",
    "relevan: 1 kalau jawaban benar-benar menjawab pesan pengguna.",
    "sesuai resep: 1 kalau nama, bahan, dan langkah yang disebut sesuai kolom konteks. Saran umum yang masuk akal "
    "tetap 1. Untuk pertanyaan umum (tanpa resep): 1 kalau isinya benar.",
    "kejelasan: 1 = membingungkan, 2 = cukup, 3 = jelas dan enak dibaca.",
    "Sebaiknya dua orang menilai terpisah (salin file ini), lalu perbedaannya didiskusikan.",
]


def buat_lembar(soal: list[dict], path_jawaban: Path, path_xlsx: Path, path_kunci: Path, seed: int = 7) -> bool:
    """Lembar penilaian bagian B tanpa nama model. Urutan model diacak per soal, kuncinya disimpan terpisah.
    Tidak menimpa lembar yang sudah ada."""
    if path_xlsx.exists():
        return False
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    per = {s["soal"]: s for s in soal}
    d = pd.read_csv(path_jawaban).drop_duplicates(["soal", "model"], keep="last")
    d = d[(d["bagian"] == "B") & d["soal"].isin(per)].sample(frac=1, random_state=seed)
    wb = Workbook()
    ws = wb.active
    ws.title = "Nilai"
    ws.append(["kode", "pesan pengguna", "konteks (yang diberikan ke LLM)", "jawaban", *KOLOM_NILAI])
    kunci = []
    for soal_id, g in d.groupby("soal", sort=True):
        s = per[soal_id]
        pesan = (f"(sebelumnya: {s['pembuka']})\n" if s["pembuka"] else "") + s["pesan"]
        for n, r in enumerate(g.itertuples(), 1):
            kode = f"{soal_id}-{n}"
            ws.append([kode, pesan, s["konteks"], None, None, None, None, None])
            sel = ws.cell(ws.max_row, 4)
            sel.value, sel.data_type = str(r.jawaban), "s"  # teks apa adanya, bukan rumus
            kunci.append({"kode": kode, "soal": soal_id, "model": r.model})
    for sel in ws[1]:
        sel.font, sel.fill = Font(bold=True), PatternFill("solid", fgColor="DDE8DD")
    for kolom, lebar in zip("ABCDEFGH", [9, 32, 60, 70, 11, 11, 11, 30]):
        ws.column_dimensions[kolom].width = lebar
    for baris in ws.iter_rows():
        for sel in baris:
            sel.alignment = Alignment(wrap_text=True, vertical="top")
    for kolom, isi in [("E", "0,1"), ("F", "0,1"), ("G", "1,2,3")]:
        dv = DataValidation(type="list", formula1=f'"{isi}"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{kolom}2:{kolom}{ws.max_row}")
    ws.freeze_panes = "B2"
    p = wb.create_sheet("Panduan")
    for t in PANDUAN:
        p.append([t])
    p.column_dimensions["A"].width = 120
    wb.save(path_xlsx)
    pd.DataFrame(kunci).to_csv(path_kunci, index=False, encoding="utf-8")
    return True
