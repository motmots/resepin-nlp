"""API website Resepin (FastAPI). Dipakai Vercel (api/index.py) dan lokal:

    uvicorn api.index:app --reload        -> http://localhost:8000

Server tidak menyimpan percakapan: status sesi dikirim klien setiap pesan (POST /api/chat) dan dikembalikan lagi.
"""
import re
import sys
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import llm, prompt  # noqa: E402
from src.chatbot import Chatbot  # noqa: E402
from src.normalisasi import BAHAN_POKOK, ekstrak_bahan  # noqa: E402
from api.foto import foto, slug_awal  # noqa: E402

app = FastAPI(title="Resepin")


@lru_cache(maxsize=1)
def bot() -> Chatbot:
    return Chatbot()  # ±beberapa detik saat cold start: baca CSV + bangun BM25


def _angka(x, bawaan=0):
    try:
        return int(x)
    except (TypeError, ValueError):
        return bawaan


def ringkas(rid: int) -> dict:
    b = bot()
    r, f = b.resep.loc[rid], b.fitur.loc[rid] if rid in b.fitur.index else {}
    teks = lambda k: "" if str(f.get(k, "")) == "nan" else str(f.get(k, "") or "")  # noqa: E731
    return {"id": int(rid), "judul": str(r["judul"]).strip(), "kategori": teks("kategori"),
            "kesulitan": teks("kesulitan"), "metode": teks("metode").replace(";", ","),
            "n_bahan": _angka(f.get("n_bahan_norm")), "n_langkah": _angka(f.get("n_langkah")),
            "pedas": _angka(f.get("skor_pedas")), "foto": foto(str(r["judul"]), teks("kategori"))}


class Pesan(BaseModel):
    pesan: str = Field(min_length=1, max_length=500)
    sesi: dict = {}


@app.get("/api/info")
def info():
    b = bot()
    aktif, _ = llm.status()  # nama model sengaja tidak dikirim: UI sama untuk versi Vercel dan lokal (gemma3:4b)
    kategori = b.fitur["kategori"].fillna("").str.split(r"\s*;\s*").explode().value_counts()
    return {"llm_aktif": aktif, "jumlah_resep": len(b.resep),
            "kategori": {k: int(v) for k, v in kategori.items() if k}}


# Beranda: satu resep per masakan untuk hero, dan koleksi bertema. Tetap sama sepanjang hari (diacak per tanggal).
@app.get("/api/beranda")
def beranda():
    import datetime
    import random
    b = bot()
    acak = random.Random(datetime.date.today().isoformat())
    f = b.fitur.reindex(b.resep.index)
    kat1 = f["kategori"].fillna("").str.split(";").str[0].str.strip()
    judul = b.resep["judul"].astype(str)
    # judul pendek dan bukan sulit: yang paling "khas" untuk mewakili satu masakan
    # judul yang diawali nama masakannya (mis. "Rendang ala emak"), supaya foto ilustrasi memang mewakili judul
    calon = b.resep.index[(judul.str.len() < 30) & ~judul.str.contains("#") & (f["kesulitan"] != "sulit")].tolist()
    acak.shuffle(calon)
    hero, dipakai = [], set()
    for i in calon:
        s = slug_awal(judul[i])
        if s and s not in dipakai:
            dipakai.add(s)
            hero.append(ringkas(i))
        if len(hero) == 16:
            break

    def koleksi(nama, filter_, ids):
        ids = list(ids)
        acak.shuffle(ids)
        return {"nama": nama, "filter": filter_, "jumlah": len(ids), "resep": [ringkas(i) for i in ids[:3]]}
    pilihan = [
        koleksi("Cepat dan mudah", "kesulitan=mudah", f.index[f["kesulitan"] == "mudah"]),
        koleksi("Pedas nampol", "pedas=3", f.index[f["skor_pedas"] >= 3]),
        koleksi("Lauk tahu dan tempe", "kategori=Tahu,Tempe", f.index[kat1.isin(["Tahu", "Tempe"])]),
        koleksi("Olahan kambing", "kategori=Kambing", f.index[kat1 == "Kambing"]),
    ]
    acak_ids = b.resep.index.tolist()
    acak.shuffle(acak_ids)
    kategori = []
    for k in ["Ayam", "Sapi", "Kambing", "Ikan", "Udang & seafood", "Telur", "Tahu", "Tempe"]:
        kategori.append({"nama": k, "jumlah": int(f["kategori"].fillna("").str.contains(k, regex=False).sum()),
                         "foto": foto("", k)})
    return {"hero": hero, "pilihan": pilihan, "hari_ini": [ringkas(i) for i in acak_ids[:8]], "kategori": kategori}


@app.post("/api/chat")
def chat(p: Pesan):
    sesi = bot().sesi_baru().dari_dict(p.sesi)
    try:
        hasil = sesi.jawab(p.pesan.strip())
        teks = hasil["jawaban"]
    except Exception as e:  # LLM mati / kuota habis: daftar resep tetap jalan, hanya jawaban bebas yang gagal
        print("chat error:", repr(e))
        return {"teks": "Maaf, asisten sedang tidak bisa menjawab pertanyaan ini (layanan LLM tidak tersedia). "
                        "Coba sebutkan bahan yang kamu punya untuk mendapat daftar resep.",
                "kartu": [], "resep_dibuka": None, "sesi": p.sesi, "galat": True}
    kartu, judul_daftar, md = [], "", hasil.get("kartu") or ""
    # id resep diambil dari daftar Markdown buatan kode, jadi urutan dan isinya sama persis dengan versi Streamlit
    ids = list(dict.fromkeys(int(x) for x in re.findall(r"`#(\d+)`", md)))
    rinci = {h["id"]: h for h in hasil.get("hasil", [])}
    # mode bahan tanpa rincian (mis. "Resep lain tanpa X"): bahan yang kurang hanya ada di Markdown, jadi Markdown dipakai
    if ids and (sesi.mode != "bahan" or all(i in rinci for i in ids)):
        teks = teks.replace(md, "").rstrip()
        m = re.match(r"\s*\*\*(.+?)\*\*", md)
        judul_daftar = m.group(1).rstrip(":") if m and m.group(1) not in prompt.JUDUL_KELOMPOK.values() else ""
        nomor = {rid: n for n, rid in enumerate(sesi.resep_terakhir, 1)}
        for rid in ids:
            k, h = ringkas(rid) | {"nomor": nomor.get(rid)}, rinci.get(rid)
            if h and sesi.mode == "bahan":
                k |= {"kurang": h.get("kurang", []), "tidak_dipakai": h.get("tidak_dipakai", []),
                      "pelengkap": h.get("pelengkap", []), "kelompok": h.get("kelompok"),
                      "kelompok_judul": "" if judul_daftar else prompt.JUDUL_KELOMPOK.get(h.get("kelompok", 0), "")}
            kartu.append(k)
    return {"teks": teks, "kartu": kartu, "judul_daftar": judul_daftar, "mode": sesi.mode,
            "resep_dibuka": sesi.resep_dibahas if hasil.get("resep_md") else None,
            "sesi": sesi.ke_dict()}


@app.get("/api/resep")
def daftar(q: str = "", kategori: str = "", kesulitan: str = "", bahan: str = "", pedas: int = 0, mulai: int = 0, n: int = 24):
    b = bot()
    n = max(1, min(n, 60))
    # teks bebas ("ayam tempe tahu", "daun bawang, telur") dibaca dengan pengenal bahan yang sama dengan chatbot
    punya = ekstrak_bahan(bahan)[0] if bahan.strip() else []
    punya = punya or [x.strip().lower() for x in bahan.split(",") if x.strip()]
    if q.strip() or punya:
        ids = [i for i, _ in b.retriever.search(" ".join([q] + punya), 400)]
    else:
        ids = b.resep.index.tolist()
    f = b.fitur.reindex(ids)
    if kategori:  # boleh beberapa, dipisah koma: cocok bila salah satunya ada
        pola = "|".join(re.escape(k.strip()) for k in kategori.split(",") if k.strip())
        f = f[f["kategori"].fillna("").str.contains(pola)]
    if pedas:
        f = f[f["skor_pedas"].fillna(0) >= pedas]
    if kesulitan:
        f = f[f["kesulitan"] == kesulitan]
    ids = f.index.tolist()
    cocok = {}
    if punya:  # "Cocokkan dengan bahanku": urutkan dari yang paling sedikit kurang bahannya
        for i in ids:
            semua = b.bahan_semua(i)
            cocok[i] = sum(x in semua for x in punya)
        ids.sort(key=lambda i: (-cocok[i], len(b.bahan_norm[i])))
    items = [ringkas(i) | ({"cocok": cocok[i], "dari": len(punya)} if punya else {}) for i in ids[mulai:mulai + n]]
    return {"total": len(ids), "items": items, "bahan": punya}


@app.get("/api/resep/{rid}")
def detail(rid: int):
    b = bot()
    if rid not in b.resep.index:
        raise HTTPException(404, "Resep tidak ditemukan")
    r = b.resep.loc[rid]
    return ringkas(rid) | {
        "bahan": [x.strip() for x in str(r["bahan"]).split(" | ") if x.strip()],
        "langkah": [x.strip() for x in str(r["langkah"]).split(" | ") if x.strip()],
        "bahan_norm": b.bahan_norm[rid], "pokok": sorted(BAHAN_POKOK)}


# Lokal: sajikan folder public/ juga (di Vercel file statis dilayani langsung, bukan lewat fungsi ini)
PUBLIC = ROOT / "public"


@app.get("/{path:path}", include_in_schema=False)
def statis(path: str):
    berkas = (PUBLIC / path).resolve()
    if path and berkas.is_file() and PUBLIC.resolve() in berkas.parents:
        return FileResponse(berkas)
    return FileResponse(PUBLIC / "index.html")
