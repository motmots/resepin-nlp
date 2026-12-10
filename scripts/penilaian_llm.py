"""Penilaian isi jawaban LLM oleh juru masak (buta): semua soal bagian B (24 lama + soal tambahan) x 3 model.

Nama model disembunyikan, urutan jawaban diacak, kuncinya disimpan terpisah. Kriteria sama dengan lembar lama
(src/banding.py KOLOM_NILAI): relevan 0/1, sesuai resep 0/1, kejelasan 1-3.

    python scripts/penilaian_llm.py buat                -> data/eval/penilaian_llm.html + kunci_penilaian_llm_102.csv
    python scripts/penilaian_llm.py hitung <hasil.csv>  -> rata-rata per model, uji Friedman, dan kesepakatan dengan
                                                          penilai kedua (anggota kelompok, lembar_nilai_llm_manusia.xlsx,
                                                          24 soal lama)
"""
import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EVAL = ROOT / "data" / "eval"
HALAMAN, KUNCI = EVAL / "penilaian_llm.html", EVAL / "kunci_penilaian_llm_102.csv"
JAWABAN = EVAL / "perbandingan_llm.csv"
ASPEK = ["relevan", "sesuai_resep", "kejelasan"]


def buat() -> None:
    from src import banding
    from src.chatbot import Chatbot
    if KUNCI.exists():
        sys.exit(f"{KUNCI.name} sudah ada. Hapus bersama hasil penilaian kalau memang ingin mengulang.")
    soal = {s["soal"]: s for s in banding.susun_soal_semua(Chatbot()) if s["bagian"] == "B"}
    d = pd.read_csv(JAWABAN).drop_duplicates(["soal", "model"], keep="last")
    d = d[d["soal"].isin(soal)]
    rnd, kartu, kunci = random.Random(102), [], []
    urut_soal = sorted(soal)
    rnd.shuffle(urut_soal)
    for sid in urut_soal:
        g = d[d["soal"] == sid].to_dict("records")
        rnd.shuffle(g)
        s = soal[sid]
        for n, r in enumerate(g, 1):
            kode = f"{sid}-{n}"
            kartu.append({"kode": kode, "pembuka": s["pembuka"], "pesan": s["pesan"], "jenis": s["jenis"],
                          "konteks": s["konteks"], "jawaban": str(r["jawaban"])})
            kunci.append({"kode": kode, "soal": sid, "model": r["model"]})
    pd.DataFrame(kunci).to_csv(KUNCI, index=False, encoding="utf-8")
    HALAMAN.write_text(HTML.replace("/*DATA*/", json.dumps(kartu, ensure_ascii=False).replace("</", "<\\/")),
                       encoding="utf-8")
    print(f"{len(kartu)} jawaban dari {len(soal)} soal -> {HALAMAN.name} (kunci: {KUNCI.name}, jangan dibuka dulu)")


def hitung(hasil: Path) -> None:
    import numpy as np
    from scipy.stats import friedmanchisquare
    h = pd.read_csv(hasil, encoding="utf-8-sig")
    n = h.merge(pd.read_csv(KUNCI), on="kode")
    belum = n[ASPEK].isna().any(axis=1).sum()
    if belum:
        sys.exit(f"Masih ada {belum} jawaban yang belum dinilai lengkap.")
    n["total"] = n["relevan"] + n["sesuai_resep"] + (n["kejelasan"] - 1) / 2  # 0-3, bobot sama (seperti notebook 07)
    n["kelompok"] = np.where(n["soal"].str[1:].astype(int) <= 24, "24 soal lama", "48 soal tambahan")
    print(f"Penilai: {', '.join(sorted(h['penilai'].dropna().unique()))} | {len(n)} jawaban\n")
    print(n.groupby("model")[ASPEK + ["total"]].mean().round(3).to_string())
    print("\nPer kelompok soal (total 0-3):")
    print(n.pivot_table(index="kelompok", columns="model", values="total").round(3).to_string())
    p = n.pivot(index="soal", columns="model", values="total")
    s, pv = friedmanchisquare(*[p[c] for c in p])
    print(f"\nFriedman (skor total, {len(p)} soal): chi2 = {s:.2f}, p = {pv:.4f}")

    # kesepakatan dengan penilai kedua (anggota kelompok, hanya 24 soal lama)
    p2 = pd.read_excel(EVAL / "lembar_nilai_llm_manusia.xlsx", sheet_name="Nilai").merge(
        pd.read_csv(EVAL / "kunci_penilaian_llm.csv"), on="kode")
    p2 = p2.rename(columns={"relevan (0/1)": "relevan", "sesuai resep (0/1)": "sesuai_resep",
                            "kejelasan (1-3)": "kejelasan"})[["soal", "model", *ASPEK]]
    g = n.merge(p2, on=["soal", "model"], suffixes=("_p1", "_p2"))
    if len(g):
        from sklearn.metrics import cohen_kappa_score
        print(f"\nKesepakatan juru masak vs penilai kedua ({len(g)} jawaban yang sama):")
        for a in ASPEK:
            x, y = g[f"{a}_p1"].astype(int), g[f"{a}_p2"].astype(int)
            bobot = "quadratic" if a == "kejelasan" else None
            k = cohen_kappa_score(x, y, weights=bobot) if len(set(x) | set(y)) > 1 else float("nan")
            print(f"  {a:<13} sama persis {np.mean(x == y):.2f} | Cohen kappa{' (berbobot)' if bobot else ''} {k:.2f}")
    n.to_csv(EVAL / "hasil_penilaian_llm_manusia.csv", index=False)
    print("\n-> hasil_penilaian_llm_manusia.csv")


HTML = """<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Penilaian jawaban chatbot</title><style>
body{font:15px/1.55 system-ui,sans-serif;max-width:860px;margin:0 auto;padding:16px;background:#fafaf7;color:#1c1c1a}
header{position:sticky;top:0;background:#fafaf7;padding:8px 0;border-bottom:1px solid #ddd;z-index:2}
.bar{height:8px;background:#e5e5df;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:#2f7d4f}
.q{background:#eaf3ec;padding:12px 14px;border-radius:8px;margin:12px 0}.a{background:#fff;border:1px solid #ccc;border-radius:8px;padding:12px 16px;white-space:pre-wrap}
details{margin:8px 0}details pre{white-space:pre-wrap;background:#f1f1ec;padding:10px;border-radius:6px;font:13px/1.45 ui-monospace,monospace;max-height:320px;overflow:auto}
.aspek{margin:14px 0}.pil{display:flex;gap:8px;flex-wrap:wrap;margin-top:4px}button{font:inherit;padding:7px 14px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
button.on{background:#2f7d4f;color:#fff;border-color:#2f7d4f}small{color:#666}input{font:inherit;padding:6px 8px;border:1px solid #bbb;border-radius:6px;width:100%;box-sizing:border-box}
@media(prefers-color-scheme:dark){body,header{background:#161614;color:#eee}.a,button,input{background:#222220;color:#eee;border-color:#444}.q{background:#1f2c23}details pre{background:#262624}small{color:#aaa}}
</style></head><body><header><div><b>Penilaian jawaban chatbot</b> <small id="p"></small></div><div class="bar"><i id="b"></i></div></header>
<p><label>Nama penilai: <input id="nama" placeholder="nama atau inisial"></label></p>
<p><small>Nama model disembunyikan. Baca pesan pengguna dan jawabannya. Buka "konteks" kalau perlu mengecek apakah isi jawaban sesuai resep.
Isian tersimpan otomatis di browser ini. Panduan lengkap: panduan_penilaian_llm.md</small></p>
<div id="isi"></div><p><button id="prev">Sebelumnya</button> <button id="next">Berikutnya</button> <button id="kosong">Ke yang belum dinilai</button> <button id="dl">Unduh hasil</button></p>
<script>const D=/*DATA*/;const KEY="nilai_llm_v1";let S={};try{S=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}let i=0;const $=x=>document.getElementById(x);
const simpan=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};$("nama").value=S._nama||"";$("nama").oninput=e=>{S._nama=e.target.value;simpan()};
const A=[["relevan","Relevan: menjawab pesan pengguna?",[["1","Ya (1)"],["0","Tidak (0)"]]],["sesuai_resep","Sesuai resep / isinya benar?",[["1","Ya (1)"],["0","Tidak (0)"]]],["kejelasan","Kejelasan",[["3","Jelas (3)"],["2","Cukup (2)"],["1","Membingungkan (1)"]]]];
const selesai=d=>A.every(([k])=>S[d.kode+"|"+k]!==undefined);
function el(t,c,x){const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function tampil(){const d=D[i],w=$("isi");w.replaceChildren();const q=el("div","q");q.append(el("small",null,d.kode+" · jenis: "+d.jenis));
if(d.pembuka)q.append(el("div",null,"(sebelumnya pengguna menulis: "+d.pembuka+")"));q.append(el("b",null,"Pengguna: "+d.pesan));w.append(q);
const det=el("details");det.append(el("summary",null,"konteks yang diberikan ke LLM"),el("pre",null,d.konteks||"(tanpa konteks)"));w.append(det);
w.append(el("div",null,"Jawaban:"),el("div","a",d.jawaban));
A.forEach(([k,label,pil])=>{const b=el("div","aspek");b.append(el("b",null,label));const r=el("div","pil");pil.forEach(([v,t])=>{const x=el("button",null,t);if(S[d.kode+"|"+k]===v)x.classList.add("on");
x.onclick=()=>{S[d.kode+"|"+k]=v;simpan();if(selesai(d)&&i<D.length-1){i++;scrollTo(0,0)}tampil()};r.append(x)});b.append(r);w.append(b)});
const c=el("input");c.placeholder="catatan (opsional)";c.value=S[d.kode+"|catatan"]||"";c.oninput=e=>{S[d.kode+"|catatan"]=e.target.value;simpan()};w.append(c);
const n=D.filter(selesai).length;$("p").textContent="jawaban "+(i+1)+" dari "+D.length+" · sudah dinilai "+n;$("b").style.width=100*n/D.length+"%"}
$("prev").onclick=()=>{if(i>0)i--;tampil();scrollTo(0,0)};$("next").onclick=()=>{if(i<D.length-1)i++;tampil();scrollTo(0,0)};
$("kosong").onclick=()=>{const j=D.findIndex(d=>!selesai(d));if(j>=0){i=j;tampil();scrollTo(0,0)}else alert("Semua sudah dinilai. Klik Unduh hasil.")};
const csv=x=>'"'+String(x??"").replace(/"/g,'""')+'"';
$("dl").onclick=()=>{const nm=(S._nama||"").trim();if(!nm){alert("Isi nama penilai dulu.");$("nama").focus();return}
const b=["kode,relevan,sesuai_resep,kejelasan,catatan,penilai",...D.map(d=>[d.kode,S[d.kode+"|relevan"]??"",S[d.kode+"|sesuai_resep"]??"",S[d.kode+"|kejelasan"]??"",S[d.kode+"|catatan"]||"",nm].map(csv).join(","))];
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\\ufeff"+b.join("\\n")],{type:"text/csv"}));a.download="hasil_penilaian_llm.csv";a.click()};tampil();</script></body></html>"""

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "buat":
        buat()
    elif len(sys.argv) >= 3 and sys.argv[1] == "hitung":
        hitung(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
