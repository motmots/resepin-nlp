"""Tambah pertanyaan uji retrieval (template) supaya data uji mencapai minimal 100 pertanyaan.

Caranya SAMA dengan notebook 03_data_uji.ipynb (fungsi pilih_bahan, template kalimat, variasi ejaan 30%,
definisi relevan = resep yang memuat semua bahan, 3-30 resep relevan), hanya seed-nya berbeda dan resep asal /
kombinasi bahan yang sudah dipakai tidak diulang. Pengecekan manusianya juga sama dengan data lama:
  - kalimat pertanyaan: ok / ubah / buang
  - resep relevan yang bahannya mungkin hanya pelengkap (bertanda, aturan scripts/buat_lembar_cek.py): ya / ragu / tidak
  - relevansi bertingkat seperti scripts/terapkan_lembar_cek.py: 2 = tidak bertanda, 1 = bertanda ya/ragu, 0 = dibuang

    python scripts/tambah_data_uji.py buat                     -> test_queries_tambahan.csv + cek_tambahan.html
    python scripts/tambah_data_uji.py terapkan <hasil.csv>     -> digabung ke test_queries.csv (cadangan .bak.csv)
"""
from __future__ import annotations

import json
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from src.fitur import kategori  # noqa: E402
from src.normalisasi import (BAHAN_POKOK, GENERIK, ekstrak_bahan, is_subjudul, muat_kamus, normalisasi,  # noqa: E402
                             pecah_baris)

# ---- aturan penanda resep "bahan mungkin hanya pelengkap" (sama dengan pengecekan data uji pertama)
KATA_CURIGA_BARIS = ("hiasan", "taburan", "tabur", "pelengkap", "topping", "opsional", "optional",
                     "bila suka", "jika suka", "kalau suka", "secukupnya untuk", "utk taburan", "cocolan")
SUBJUDUL_CURIGA = ("pelengkap", "taburan", "tabur", "topping", "hiasan", "sambal", "cocolan", "olesan")
BAHAN_JARANG_DISEBUT = ("minyak", "air", "tepung", "gula", "saus", "kaldu", "penyedap", "susu", "margarin",
                        "mentega", "maizena", "kecap asin", "cuka", "baking")


def cek_relevan(bahan_list: list[str], bahan_query: list[str]) -> tuple[str, str]:
    """Baris bahan yang memuat bahan pertanyaan, dan tanda kalau bahan itu hanya muncul sebagai pelengkap."""
    baris, bagian = [], ""
    for b in bahan_list:
        if is_subjudul(b):
            bagian = b.strip().lower()
            continue
        baris.append((b, bagian, [normalisasi(n) for n in pecah_baris(b)]))
    bukti, curiga = [], []
    for b in bahan_query:
        cocok = [(t, s) for t, s, nama in baris if b in nama]
        if not cocok:
            curiga.append(f"'{b}' tidak ketemu di baris bahan")
            continue
        bukti.append(cocok[0][0].strip())
        if all(any(k in t.lower() for k in KATA_CURIGA_BARIS) or any(k in s for k in SUBJUDUL_CURIGA) for t, s in cocok):
            curiga.append(f"'{b}' hanya muncul sebagai pelengkap/taburan/sambal")
    return " | ".join(bukti), "; ".join(curiga)


def flag_query(query: str, bahan_query: list[str]) -> str:
    flags = []
    terdeteksi = set(ekstrak_bahan(query)[0])
    if terdeteksi != set(bahan_query):
        flags.append(f"ekstraksi bahan berbeda (terdeteksi: {', '.join(sorted(terdeteksi)) or '-'})")
    jarang = [b for b in bahan_query if any(b.startswith(k) for k in BAHAN_JARANG_DISEBUT)]
    if jarang:
        flags.append(f"menyebut bahan yang jarang disebut orang: {', '.join(jarang)}")
    return "; ".join(flags)

EVAL = ROOT / "data" / "eval"
UJI, DRAF_LAMA = EVAL / "test_queries.csv", EVAL / "test_queries_draft.csv"
TAMBAHAN, HALAMAN = EVAL / "test_queries_tambahan.csv", EVAL / "cek_tambahan.html"
SEED, PER_KATEGORI, MIN_RELEVAN, MAKS_RELEVAN = 2026, 6, 3, 30
KOLOM = ["query_id", "sumber", "kategori", "query", "bahan_query", "resep_asal", "relevant_ids", "n_relevant",
         "dicek", "catatan", "grades"]

# ---- disalin dari notebooks/03_data_uji.ipynb supaya aturannya identik
UTAMA = {
    "Ayam": lambda b: b == "ayam",
    "Sapi": lambda b: b == "daging sapi",
    "Kambing": lambda b: b == "daging kambing",
    "Telur": lambda b: b == "telur",
    "Tahu": lambda b: b == "tahu",
    "Tempe": lambda b: b == "tempe",
    "Ikan": lambda b: b.startswith("ikan "),
    "Udang & seafood": lambda b: b in {"udang", "cumi", "kerang", "kepiting"},
}
REMPAH = {"jahe", "kunyit", "lengkuas", "serai", "daun salam", "daun jeruk", "ketumbar", "kemiri", "lada hitam",
          "pala", "cengkeh", "kayu manis", "bunga lawang", "kapulaga", "jintan", "kencur", "asam jawa", "terasi",
          "cabai bubuk", "kunyit bubuk", "daun kunyit", "asam kandis",
          "bawang", "es batu", "baking powder", "baking soda", "margarin", "mentega", "cuka", "kerupuk",
          "daun pisang", "air kaldu", "tepung roti", "tepung bumbu"}
TEMPLATE = [
    "aku punya {b}, masak apa ya?",
    "ada {b} di kulkas, enaknya dibikin apa",
    "resep pakai {b}",
    "mau masak {b}, ada ide?",
    "bahan di rumah tinggal {b}. bisa jadi apa?",
    "{b} enaknya dimasak apa ya",
    "tolong rekomendasi resep dari {b}",
    "punya {b} doang nih, masak apa",
]
VARIASI_EJAAN = [("cabai", "cabe"), ("telur", "telor"), ("bawang ", "bwg "), ("kecap manis", "kecap"),
                 ("daging sapi", "daging"), ("tauge", "toge"), ("serai", "sereh")]


def muat_resep() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data" / "processed" / "recipes_clean.csv")
    df["bahan_list"] = df["bahan"].str.split(r" \| ")
    df["norm_list"] = df["bahan_norm"].fillna("").str.split(r" \| ")
    df["kategori"] = df["judul"].map(kategori)
    return df.set_index("id", drop=False)


def buat_soal(df: pd.DataFrame) -> pd.DataFrame:
    indeks = defaultdict(set)
    for rid, bahan in zip(df["id"], df["norm_list"]):
        for b in bahan:
            indeks[b].add(rid)
    resep_dengan = lambda bahan: set.intersection(*(indeks[b] for b in bahan)) if bahan else set()

    def pilih_bahan(norm_list, kat, rng, percobaan=50):
        utama = [b for b in norm_list if UTAMA[kat](b)]
        if not utama:
            return None
        lain = [b for b in norm_list if b not in BAHAN_POKOK | REMPAH and b not in utama and len(indeks[b]) >= 30]
        terbaik = None
        for _ in range(percobaan):
            rng.shuffle(lain)
            for n in range(1, min(3, len(lain)) + 1):
                pilih = [utama[0], *lain[:n]]
                if MIN_RELEVAN <= len(resep_dengan(pilih)) <= MAKS_RELEVAN:
                    if terbaik is None or len(pilih) < len(terbaik):
                        terbaik = pilih
                    break
            if terbaik and len(terbaik) == 2:
                break
        return terbaik

    kamus = muat_kamus()
    kunci = sorted((k for k in kamus if k not in GENERIK), key=len, reverse=True)

    def bentuk_tulisan(nama):
        if nama in kamus:
            return nama
        for k in kunci:
            if nama.startswith(k + " "):
                return k
        return " ".join(nama.split()[:3])

    def bentuk_asli(bahan_list):
        m = {}
        for baris in bahan_list:
            for nama in pecah_baris(baris):
                b, t = normalisasi(nama), bentuk_tulisan(nama)
                if b not in m or len(t) < len(m[b]):
                    m[b] = t
        return m

    def gabung(daftar, rng):
        gaya = rng.choice(["koma_sama", "koma_dan", "plus", "spasi_dan"])
        if gaya == "plus":
            return " + ".join(daftar)
        if gaya == "spasi_dan":
            return " ".join(daftar[:-1]) + " dan " + daftar[-1]
        return ", ".join(daftar[:-1]) + (" sama " if gaya == "koma_sama" else " dan ") + daftar[-1]

    def ubah_ejaan(teks, rng):
        if rng.random() >= 0.3:
            return teks
        for asal, ganti in VARIASI_EJAAN:
            teks = teks.replace(asal, ganti)
        return teks

    # resep asal dan kombinasi bahan dari 64 soal lama (termasuk yang dibuang) tidak dipakai lagi
    lama = pd.read_csv(DRAF_LAMA)
    sudah_resep = set(lama["resep_asal"].astype(int))
    sudah = {frozenset(x.split(" | ")) for x in lama["bahan_query"]}
    nomor = int(lama["query_id"].str[1:].astype(int).max())

    rng, baris = random.Random(SEED), []
    for kat in UTAMA:
        kandidat = [rid for rid, k in zip(df["id"], df["kategori"]) if k == [kat] and rid not in sudah_resep]
        rng.shuffle(kandidat)
        n = 0
        for rid in kandidat:
            if n == PER_KATEGORI:
                break
            r = df.loc[rid]
            pilih = pilih_bahan(r["norm_list"], kat, rng)
            if not pilih or frozenset(pilih) in sudah:
                continue
            sudah.add(frozenset(pilih))
            asli = bentuk_asli(r["bahan_list"])
            kata = [ubah_ejaan(asli.get(b, b), rng) for b in pilih]
            relevan = sorted(resep_dengan(pilih))
            n += 1
            nomor += 1
            baris.append({"query_id": f"T{nomor:02d}", "sumber": "template", "kategori": kat,
                          "query": rng.choice(TEMPLATE).format(b=gabung(kata, rng)), "bahan_query": " | ".join(pilih),
                          "resep_asal": rid, "relevant_ids": ";".join(map(str, relevan)), "n_relevant": len(relevan),
                          "dicek": "belum", "catatan": "", "grades": ""})
    return pd.DataFrame(baris, columns=KOLOM)


def buat() -> None:
    if TAMBAHAN.exists():
        sys.exit(f"{TAMBAHAN.name} sudah ada. Hapus dulu kalau memang ingin membuat ulang (hasil cek bisa hilang).")
    df = muat_resep()
    soal = buat_soal(df)
    soal.to_csv(TAMBAHAN, index=False, encoding="utf-8")
    data = []
    for r in soal.itertuples():
        bq = r.bahan_query.split(" | ")
        resep = []
        for rid in map(int, r.relevant_ids.split(";")):
            bukti, tanda = cek_relevan(df.at[rid, "bahan_list"], bq)
            resep.append({"id": rid, "judul": str(df.at[rid, "judul"]).strip(), "bukti": bukti, "tanda": tanda,
                          "bahan": [x.strip() for x in df.at[rid, "bahan_list"]]})
        data.append({"q": r.query_id, "kategori": r.kategori, "tanya": r.query, "bahan": r.bahan_query,
                     "tanda": flag_query(r.query, bq), "resep": resep})
    HALAMAN.write_text(TEMPLATE_HTML.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")),
                       encoding="utf-8")
    bertanda = sum(1 for d in data for x in d["resep"] if x["tanda"])
    print(f"{len(soal)} pertanyaan baru ({soal['query_id'].iloc[0]}-{soal['query_id'].iloc[-1]}), "
          f"{soal['kategori'].value_counts().to_dict()}")
    print(f"resep relevan: {soal['n_relevant'].sum()} pasangan, {bertanda} bertanda (wajib diputuskan)")
    print(f"-> {TAMBAHAN.name}, {HALAMAN.name}")


def terapkan(hasil: Path) -> None:
    soal = pd.read_csv(TAMBAHAN, dtype={"relevant_ids": str, "catatan": str, "grades": str}).fillna({"catatan": ""})
    h = pd.read_csv(hasil, dtype=str, encoding="utf-8-sig").fillna("")
    df = muat_resep()
    tq = h[h["tipe"] == "query"].set_index("query_id")
    tr = {(r.query_id, int(r.id_resep)): r.keputusan for r in h[h["tipe"] == "resep"].itertuples()}
    keluar, kurang, buang = [], [], []
    for r in soal.itertuples():
        kep = tq.at[r.query_id, "keputusan"] if r.query_id in tq.index else ""
        if kep == "buang":
            buang.append(r.query_id)
            continue
        bq = r.bahan_query.split(" | ")
        grades, belum = [], 0
        for rid in map(int, r.relevant_ids.split(";")):
            bertanda = bool(cek_relevan(df.at[rid, "bahan_list"], bq)[1])
            v = tr.get((r.query_id, rid), "" if bertanda else "ya")
            g = {"ya": 1 if bertanda else 2, "ragu": 1, "tidak": 0}.get(v)
            if g is None:
                belum += 1
            elif g > 0:
                grades.append((rid, g))
        baru = r._asdict()
        baru.pop("Index")
        if kep == "ubah" and tq.at[r.query_id, "query_baru"].strip():
            baru["query"] = tq.at[r.query_id, "query_baru"].strip()
        n_awal = len(r.relevant_ids.split(";"))
        baru["relevant_ids"] = ";".join(str(i) for i, _ in grades)
        baru["n_relevant"] = len(grades)
        baru["grades"] = ";".join(f"{i}:{g}" for i, g in grades)
        catatan = [tq.at[r.query_id, "catatan"].strip()] if r.query_id in tq.index and tq.at[r.query_id, "catatan"].strip() else []
        if len(grades) < n_awal - belum:
            catatan.append(f"{n_awal - belum - len(grades)} resep dihapus dari relevan")
        baru["catatan"] = "; ".join(catatan)
        lengkap = kep in ("ok", "ubah") and belum == 0 and grades
        baru["dicek"] = "sudah" if lengkap else "belum"
        if not lengkap:
            kurang.append(f"{r.query_id}: " + ", ".join(x for x in (
                "keputusan kalimat kosong" if kep not in ("ok", "ubah") else "",
                f"{belum} resep belum diputuskan" if belum else "",
                "tidak ada resep relevan tersisa" if not grades and not belum else "") if x))
        keluar.append(baru)
    if kurang:
        print("Belum lengkap, tidak digabung:\n  " + "\n  ".join(kurang))
        sys.exit(1)
    uji = pd.read_csv(UJI, dtype=str)
    dobel = set(uji["query_id"]) & {b["query_id"] for b in keluar}
    if dobel:
        sys.exit(f"Sudah ada di {UJI.name}: {sorted(dobel)}")
    shutil.copy(UJI, UJI.with_suffix(".sebelum_tambahan.csv"))
    gabung = pd.concat([uji, pd.DataFrame(keluar, columns=KOLOM).astype(str)], ignore_index=True)
    gabung[KOLOM].to_csv(UJI, index=False, encoding="utf-8")
    print(f"Digabung: {len(keluar)} pertanyaan baru, {len(buang)} dibuang -> {UJI.name} sekarang {len(gabung)} pertanyaan")
    print(f"Cadangan: {UJI.with_suffix('.sebelum_tambahan.csv').name}")


TEMPLATE_HTML = """<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cek data uji tambahan</title><style>
body{font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:0 auto;padding:16px;background:#fafaf7;color:#1c1c1a}
header{position:sticky;top:0;background:#fafaf7;padding:8px 0;border-bottom:1px solid #ddd;z-index:2}
.bar{height:8px;background:#e5e5df;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:#2f7d4f}
.q{background:#eaf3ec;padding:12px 14px;border-radius:8px;margin:12px 0}.q b{font-size:18px}
.r{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px 14px;margin:8px 0}.r.t{border-color:#d9a400;background:#fffaeb}
.pil{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}button{font:inherit;padding:6px 12px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
button.on{background:#2f7d4f;color:#fff;border-color:#2f7d4f}button.no.on{background:#b3261e;border-color:#b3261e}small{color:#666}
input{font:inherit;padding:6px 8px;border:1px solid #bbb;border-radius:6px;width:100%;box-sizing:border-box;margin-top:6px}
details{margin-top:4px}ul{margin:4px 0}.warn{color:#8a5a00}
@media(prefers-color-scheme:dark){body,header{background:#161614;color:#eee}.r,button,input{background:#222220;color:#eee;border-color:#444}.r.t{background:#2b2512;border-color:#7a5d00}.q{background:#1f2c23}small{color:#aaa}.warn{color:#e0b450}}
</style></head><body><header><div><b>Cek data uji tambahan</b> <small id="p"></small></div><div class="bar"><i id="b"></i></div></header>
<p><small><b>Langkah:</b> (1) Baca kalimatnya: wajar ditulis orang? Pilih ok / ubah / buang. Kalau ubah, tulis kalimat baru dengan bahan yang sama.
(2) Resep <b>berwarna kuning</b> bahannya mungkin hanya pelengkap/taburan, jadi WAJIB diputuskan: ya / ragu / tidak.
Resep lain sudah dianggap relevan; klik "tidak" kalau menurutmu bukan jawaban yang cocok. Isian tersimpan otomatis di browser ini.</small></p>
<div id="isi"></div><p><button id="prev">Sebelumnya</button> <button id="next">Berikutnya</button> <button id="kosong">Ke yang belum selesai</button> <button id="dl">Unduh hasil</button></p>
<script>const D=/*DATA*/;const KEY="cek_tambahan_v1";let S={};try{S=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}let i=0;const $=x=>document.getElementById(x);
const simpan=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};
const selesai=d=>{const k=S[d.q+"|q"];if(!["ok","ubah","buang"].includes(k))return false;if(k==="buang")return true;return d.resep.every(r=>!r.tanda||S[d.q+"|"+r.id])};
function tombol(key,pilihan,bawaan){const w=document.createElement("div");w.className="pil";pilihan.forEach(v=>{const b=document.createElement("button");b.textContent=v;if(v==="tidak"||v==="buang")b.className="no";
if((S[key]??bawaan)===v)b.classList.add("on");b.onclick=()=>{S[key]=v;simpan();tampil()};w.append(b)});return w}
function el(tag,cls,teks){const e=document.createElement(tag);if(cls)e.className=cls;if(teks!==undefined)e.textContent=teks;return e}
function tampil(){const d=D[i],w=$("isi");w.replaceChildren();const q=el("div","q");q.append(el("small",null,d.q+" · "+d.kategori+" · bahan: "+d.bahan),el("br"),el("b",null,d.tanya));
if(d.tanda)q.append(el("div","warn","⚠ "+d.tanda));q.append(tombol(d.q+"|q",["ok","ubah","buang"]));
if(S[d.q+"|q"]==="ubah"){const inp=el("input");inp.placeholder="kalimat baru (bahan tetap sama)";inp.value=S[d.q+"|baru"]||"";inp.oninput=e=>{S[d.q+"|baru"]=e.target.value;simpan()};q.append(inp)}
const cat=el("input");cat.placeholder="catatan (opsional)";cat.value=S[d.q+"|cat"]||"";cat.oninput=e=>{S[d.q+"|cat"]=e.target.value;simpan()};q.append(cat);w.append(q);
if(S[d.q+"|q"]!=="buang"){w.append(el("p",null,d.resep.length+" resep memuat semua bahan:"));d.resep.forEach((r,n)=>{const c=el("div","r"+(r.tanda?" t":""));c.append(el("b",null,(n+1)+". "+r.judul+"  #"+r.id));
c.append(el("div",null,"baris cocok: "+r.bukti));if(r.tanda)c.append(el("div","warn","⚠ "+r.tanda));const det=el("details");det.append(el("summary",null,"semua bahan"));const ul=el("ul");r.bahan.forEach(x=>ul.append(el("li",null,x)));det.append(ul);c.append(det);
c.append(tombol(d.q+"|"+r.id,r.tanda?["ya","ragu","tidak"]:["ya","tidak"],r.tanda?undefined:"ya"));w.append(c)})}
const n=D.filter(selesai).length;$("p").textContent="pertanyaan "+(i+1)+" dari "+D.length+" · selesai "+n;$("b").style.width=100*n/D.length+"%"}
$("prev").onclick=()=>{if(i>0)i--;tampil();scrollTo(0,0)};$("next").onclick=()=>{if(i<D.length-1)i++;tampil();scrollTo(0,0)};
$("kosong").onclick=()=>{const j=D.findIndex(d=>!selesai(d));if(j>=0){i=j;tampil();scrollTo(0,0)}else alert("Semua sudah selesai. Klik Unduh hasil.")};
const csv=x=>'"'+String(x??"").replace(/"/g,'""')+'"';
$("dl").onclick=()=>{const b=["tipe,query_id,id_resep,keputusan,query_baru,catatan"];D.forEach(d=>{b.push(["query",d.q,"",S[d.q+"|q"]||"",S[d.q+"|baru"]||"",S[d.q+"|cat"]||""].map(csv).join(","));
d.resep.forEach(r=>{const v=S[d.q+"|"+r.id]??(r.tanda?"":"ya");b.push(["resep",d.q,r.id,v,"",""].map(csv).join(","))})});
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\\ufeff"+b.join("\\n")],{type:"text/csv"}));a.download="hasil_cek_tambahan.csv";a.click()};tampil();</script></body></html>"""

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "buat":
        buat()
    elif len(sys.argv) >= 3 and sys.argv[1] == "terapkan":
        terapkan(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
