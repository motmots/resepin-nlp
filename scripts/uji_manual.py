"""Uji retrieval dengan pertanyaan tulisan manusia dan penilaian kepuasan oleh manusia.

    python scripts/uji_manual.py            -> kumpulkan 5 resep teratas tiap metode, buat halaman penilaian
    python scripts/uji_manual.py --hitung   -> hitung hasil dari data/eval/nilai_puas.csv (hasil unduhan halaman)

Penilaian buta: resep dari semua metode digabung, diduplikasi, lalu diacak. Asal metodenya disimpan di kunci_puas.csv.
Semua resep 5 teratas tiap metode dinilai, jadi metrik @5 tidak punya resep yang belum dinilai.
Pertanyaan tanpa bahan atau nama masakan tidak diikutkan (aturan ditetapkan sebelum pertanyaan ditulis).
"""
import html
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVAL, INDEX = ROOT / "data" / "eval", ROOT / "data" / "index"
TANYA, KUNCI = EVAL / "pertanyaan_manual.csv", EVAL / "kunci_puas.csv"
HALAMAN, NILAI = EVAL / "penilaian_puas.html", EVAL / "nilai_puas.csv"
K = 5


def kumpulkan() -> pd.DataFrame:
    from src import llm, prompt
    from src.chatbot import Chatbot
    from src.normalisasi import ekstrak_bahan, normalisasi_teks
    from src.retrieval import DenseRetriever, RRFRetriever, TfidfRetriever, token_norm
    llm.generate_stream = lambda *a, **k: iter([""])  # LLM tidak diperlukan
    bot = Chatbot()
    r = bot.resep
    norm = r["bahan_norm"].fillna("").str.split(r" \| ")
    tfidf = TfidfRetriever(token_norm).fit((r["judul"] + " " + norm.str.join(" | ")).tolist())
    dense = DenseRetriever(cache=INDEX / "e5_small_normalisasi.npy", prep_query=lambda q: normalisasi_teks(q, gabung=" ")).fit(
        (r["judul"] + ". Bahan: " + norm.str.join(", ")).tolist())
    rrf = RRFRetriever([bot.retriever, dense])
    baris = []
    for t in pd.read_csv(TANYA).itertuples():
        bahan, hindari = ekstrak_bahan(t.query)
        if not bahan:
            print(f"{t.query_id} dilewati (tidak menyebut bahan): {t.query[:60]}")
            continue
        kand = bot.retriever.search(" ".join(bahan), 60)
        sesi = bot.sesi_baru()
        sistem = {
            "TF-IDF": [i for i, _ in tfidf.search(t.query, K)],
            "BM25": [i for i, _ in bot.retriever.search(t.query, K)],
            "Embedding": [i for i, _ in dense.search(t.query, K)],
            "BM25+Embedding": [i for i, _ in rrf.search(t.query, K)],
            "BM25 bahan saja": [i for i, _ in kand[:K]],
            "Coverage": [h["id"] for h in prompt.rerank(kand, bot.bahan_norm, bahan, hindari, 0.5, K)],
            "Chatbot": list(sesi.jawab(t.query)["konteks_ids"])[:K],
        }
        for nama, ids in sistem.items():
            baris += [{"query_id": t.query_id, "query": t.query, "sistem": nama, "peringkat": p, "id": int(i)} for p, i in enumerate(ids, 1)]
    return pd.DataFrame(baris), r


def buat() -> None:
    if KUNCI.exists():
        sys.exit("kunci_puas.csv sudah ada. Hapus bersama nilai_puas.csv kalau ingin mengulang dari awal.")
    d, r = kumpulkan()
    d.to_csv(KUNCI, index=False, encoding="utf-8")
    rnd, kartu = random.Random(11), []
    for q, g in d.groupby("query_id", sort=True):
        ids = sorted(g["id"].unique())
        rnd.shuffle(ids)
        kartu += [{"q": q, "tanya": g["query"].iloc[0], "id": int(i), "judul": str(r.at[i, "judul"]).strip(),
                   "bahan": [x.strip() for x in str(r.at[i, "bahan"]).split(" | ")],
                   "langkah": [x.strip() for x in str(r.at[i, "langkah"]).split(" | ")][:6]} for i in ids]
    HALAMAN.write_text(TEMPLATE.replace("/*DATA*/", json.dumps(kartu, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
    print(f"{d['query_id'].nunique()} pertanyaan, {len(kartu)} resep untuk dinilai ->", HALAMAN.name)


def metrik(ids, nilai, ideal):
    g = [nilai.get(i, 0) for i in ids[:K]]
    dcg = sum((2 ** x - 1) / np.log2(p + 1) for p, x in enumerate(g, 1))
    idcg = sum((2 ** x - 1) / np.log2(p + 1) for p, x in enumerate(sorted(ideal, reverse=True)[:K], 1))
    rank = next((p for p, x in enumerate(g, 1) if x == 2), None)
    return {"puas@5": sum(x == 2 for x in g) / K, "puas/lumayan@5": sum(x >= 1 for x in g) / K,
            "MRR (puas)": 1 / rank if rank else 0.0, "nDCG@5": dcg / idcg if idcg else 0.0}


def hitung() -> None:
    k, n = pd.read_csv(KUNCI), pd.read_csv(NILAI)
    if not n["nilai"].dropna().isin([0, 1, 2]).all():
        sys.exit("Ada nilai di luar 0, 1, 2.")
    n = n.dropna(subset=["nilai"])
    pasangan = set(zip(k["query_id"], k["id"]))
    sudah = {(a, int(b)): int(c) for a, b, c in zip(n["query_id"], n["id"], n["nilai"])}
    print(f"Penilai: {', '.join(sorted(set(n['penilai'].fillna('(tanpa nama)'))))} | dinilai {len(pasangan & set(sudah))} dari {len(pasangan)}")
    if pasangan - set(sudah):
        sys.exit("Belum semua resep dinilai. Selesaikan dulu supaya metrik @5 lengkap.")
    baris = []
    for (s, q), g in k.sort_values("peringkat").groupby(["sistem", "query_id"], sort=False):
        ideal = [v for (a, _), v in sudah.items() if a == q]
        baris.append({"sistem": s, "query_id": q, **metrik(list(g["id"]), {i: sudah[(q, i)] for i in g["id"]}, ideal)})
    h = pd.DataFrame(baris)
    semua = pd.MultiIndex.from_product([h["sistem"].unique(), k["query_id"].unique()], names=["sistem", "query_id"])
    h = h.set_index(["sistem", "query_id"]).reindex(semua, fill_value=0).reset_index()
    t = h.groupby("sistem")[["puas@5", "puas/lumayan@5", "MRR (puas)", "nDCG@5"]].mean().round(3).sort_values("nDCG@5", ascending=False)
    t.to_csv(EVAL / "hasil_uji_manual.csv")
    print(t.to_string())
    print("\nnDCG@5 per pertanyaan:")
    print(h.pivot(index="query_id", columns="sistem", values="nDCG@5").round(2)[list(t.index)].to_string())
    print(f"\nHanya {k['query_id'].nunique()} pertanyaan dari satu penilai: laporkan sebagai indikasi, bukan kesimpulan.")


TEMPLATE = """<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Penilaian resep</title><style>
body{font:16px/1.5 system-ui,sans-serif;max-width:760px;margin:0 auto;padding:16px;background:#fafaf7;color:#1c1c1a}
header{position:sticky;top:0;background:#fafaf7;padding:8px 0 10px;border-bottom:1px solid #ddd}
.bar{height:8px;background:#e5e5df;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:#2f7d4f}
.q{background:#eaf3ec;padding:12px 14px;border-radius:8px;margin:14px 0;font-size:18px}
.k{background:#fff;border:1px solid #ddd;border-radius:8px;padding:14px 18px}h2{margin:0 0 8px;font-size:20px}
.t{display:flex;gap:10px;margin:14px 0;flex-wrap:wrap}button{font:inherit;padding:10px 16px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
.t button{flex:1;min-width:150px}button.on{background:#2f7d4f;color:#fff;border-color:#2f7d4f}small{color:#666}input{font:inherit;padding:6px 10px;border:1px solid #bbb;border-radius:6px}
@media(prefers-color-scheme:dark){body,header{background:#161614;color:#eee}.k,button,input{background:#222220;color:#eee;border-color:#444}.q{background:#1f2c23}small{color:#aaa}.bar{background:#333}button.on{background:#3b9a63}}
</style></head><body><header><div><b>Penilaian resep</b> <small id="p"></small></div><div class="bar"><i id="b"></i></div></header>
<p><label>Nama penilai: <input id="nama" placeholder="nama atau inisial"></label></p>
<p><small>Bayangkan kamu yang bertanya. Kalau chatbot memberi resep ini, seberapa puas kamu? Nilai sesuai seleramu, tidak ada jawaban salah. Tombol 2 / 1 / 0 di keyboard juga bisa. Jawaban tersimpan otomatis di browser ini.</small></p>
<div class="q"><small>Pertanyaan</small><br><b id="q"></b></div><div class="k"><h2 id="j"></h2><b>Bahan</b><ul id="ba"></ul><b>Langkah singkat</b><ol id="l"></ol></div>
<div class="t"><button data-v="2">Puas (2)</button><button data-v="1">Lumayan (1)</button><button data-v="0">Tidak puas (0)</button></div>
<p><button id="prev">Sebelumnya</button> <button id="next">Berikutnya</button> <button id="kosong">Ke yang belum dinilai</button> <button id="dl">Unduh hasil</button></p>
<script>const D=/*DATA*/;const KEY="puas_v1";let S={};try{S=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}let i=0;const $=x=>document.getElementById(x);
const kid=d=>d.q+"|"+d.id;const simpan=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};$("nama").value=S._nama||"";$("nama").oninput=e=>{S._nama=e.target.value;simpan()};
function isi(el,a){el.replaceChildren(...a.map(x=>{const li=document.createElement("li");li.textContent=x;return li}))}
function tampil(){const d=D[i];$("q").textContent=d.tanya;$("j").textContent=d.judul;isi($("ba"),d.bahan);isi($("l"),d.langkah);const n=D.filter(x=>S[kid(x)]!==undefined).length;
$("p").textContent="resep "+(i+1)+" dari "+D.length+" · sudah dinilai "+n;$("b").style.width=100*n/D.length+"%";document.querySelectorAll(".t button").forEach(b=>b.classList.toggle("on",String(S[kid(d)])===b.dataset.v))}
function nilai(v){S[kid(D[i])]=v;simpan();if(i<D.length-1)i++;tampil();scrollTo(0,0)}document.querySelectorAll(".t button").forEach(b=>b.onclick=()=>nilai(+b.dataset.v));
$("prev").onclick=()=>{if(i>0)i--;tampil()};$("next").onclick=()=>{if(i<D.length-1)i++;tampil()};$("kosong").onclick=()=>{const j=D.findIndex(x=>S[kid(x)]===undefined);if(j>=0){i=j;tampil()}else alert("Semua sudah dinilai. Klik Unduh hasil.")};
onkeydown=e=>{if(e.target.tagName!=="INPUT"&&"012".includes(e.key)&&e.key!=="")nilai(+e.key)};
$("dl").onclick=()=>{const n=(S._nama||"").replace(/[",\\n]/g," ").trim();if(!n){alert("Isi nama penilai dulu.");$("nama").focus();return}const b=["query_id,id,nilai,penilai",...D.map(d=>[d.q,d.id,S[kid(d)]??"",n].join(","))].join("\\n");
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([b],{type:"text/csv"}));a.download="nilai_puas.csv";a.click()};tampil();</script></body></html>"""

if __name__ == "__main__":
    hitung() if "--hitung" in sys.argv else buat()
