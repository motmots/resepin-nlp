"""Cek ulang oleh satu anggota kelompok untuk 94 resep BERTANDA pada data uji lama (T01-T64).
    python scripts/cek_ulang_bertanda.py buat                    -> data/eval/cek_ulang_bertanda.html
    python scripts/cek_ulang_bertanda.py terapkan <hasil.csv>    -> grades/relevant_ids di test_queries.csv diperbarui
                                                                    (cadangan .sebelum_cek_ulang.csv)
Aturan tingkat sama dengan terapkan_lembar_cek.py: resep bertanda ya/ragu = 1, tidak = 0 (dikeluarkan).
"""
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "data" / "eval"
UJI, LEMBAR = EVAL / "test_queries.csv", EVAL / "lembar_cek_data_uji.xlsx"
HALAMAN = EVAL / "cek_ulang_bertanda.html"


def bertanda() -> pd.DataFrame:
    tr = pd.read_excel(LEMBAR, sheet_name="Template_Relevan")
    tr = tr[tr["tanda"].notna() & (tr["tanda"].astype(str).str.strip() != "")]
    uji = pd.read_csv(UJI).set_index("query_id")
    tr = tr[tr["query_id"].isin(uji.index)].copy()
    tr["query"] = tr["query_id"].map(uji["query"])  # kalimat terbaru (beberapa sudah diubah saat pengecekan)
    tr["bahan_query"] = tr["query_id"].map(uji["bahan_query"])
    return tr.reset_index(drop=True)


def buat() -> None:
    tr = bertanda()
    resep = pd.read_csv(ROOT / "data" / "processed" / "recipes_clean.csv").set_index("id")
    data = [{"q": r.query_id, "tanya": r.query, "bahan": r.bahan_query, "id": int(r.id_resep),
             "judul": str(r.judul).strip(), "bukti": str(r.baris_bahan_cocok), "tanda": str(r.tanda),
             "semua": [x.strip() for x in str(resep.at[int(r.id_resep), "bahan"]).split(" | ")]}
            for r in tr.itertuples()]
    HALAMAN.write_text(HTML.replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")),
                       encoding="utf-8")
    print(f"{len(data)} resep bertanda dari {tr['query_id'].nunique()} pertanyaan -> {HALAMAN.name}")


def terapkan(hasil: Path) -> None:
    h = pd.read_csv(hasil, dtype=str, encoding="utf-8-sig").fillna("")
    kep = {(r.query_id, int(r.id_resep)): r.keputusan.strip() for r in h.itertuples()}
    tr = bertanda()
    kosong = [k for k in zip(tr["query_id"], tr["id_resep"].astype(int)) if kep.get(k) not in ("ya", "ragu", "tidak")]
    if kosong:
        sys.exit(f"Belum lengkap: {len(kosong)} resep belum diputuskan, mis. {kosong[:3]}")
    uji = pd.read_csv(UJI, dtype=str)
    berubah = 0
    for i, r in uji.iterrows():
        qid = r["query_id"]
        g = {int(a): int(b) for a, b in (x.split(":") for x in str(r["grades"]).split(";") if ":" in x)}
        for (q, rid), v in kep.items():
            if q != qid:
                continue
            baru = 1 if v in ("ya", "ragu") else 0
            lama = g.get(rid, 0)
            if baru != lama:
                berubah += 1
            if baru:
                g[rid] = 1
            else:
                g.pop(rid, None)
        ids = sorted(g)
        uji.at[i, "grades"] = ";".join(f"{a}:{g[a]}" for a in ids)
        uji.at[i, "relevant_ids"] = ";".join(map(str, ids))
        uji.at[i, "n_relevant"] = str(len(ids))
    shutil.copy(UJI, UJI.with_suffix(".sebelum_cek_ulang.csv"))
    uji.to_csv(UJI, index=False, encoding="utf-8")
    print(f"Diterapkan: {len(kep)} keputusan, {berubah} pasangan berubah tingkat -> {UJI.name} "
          f"(cadangan {UJI.with_suffix('.sebelum_cek_ulang.csv').name})")
    print(f"Keputusan penilai: {pd.Series(list(kep.values())).value_counts().to_dict()}")
    print("Jalankan ulang: python scripts/eksperimen_retrieval.py dan notebook 04 & 08.")


HTML = """<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cek ulang resep bertanda</title><style>
body{font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:0 auto;padding:16px;background:#fafaf7;color:#1c1c1a}
header{position:sticky;top:0;background:#fafaf7;padding:8px 0;border-bottom:1px solid #ddd;z-index:2}
.bar{height:8px;background:#e5e5df;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:#2f7d4f}
.q{background:#eaf3ec;padding:12px 14px;border-radius:8px;margin:12px 0}.r{background:#fffaeb;border:1px solid #d9a400;border-radius:8px;padding:12px 16px}
.pil{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}button{font:inherit;padding:8px 16px;border-radius:8px;border:1px solid #bbb;background:#fff;cursor:pointer}
button.on{background:#2f7d4f;color:#fff;border-color:#2f7d4f}button.no.on{background:#b3261e;border-color:#b3261e}small{color:#666}.warn{color:#8a5a00}
input{font:inherit;padding:6px 8px;border:1px solid #bbb;border-radius:6px;width:100%;box-sizing:border-box;margin-top:8px}ul{margin:4px 0}
@media(prefers-color-scheme:dark){body,header{background:#161614;color:#eee}.r{background:#2b2512;border-color:#7a5d00}button,input{background:#222220;color:#eee;border-color:#444}.q{background:#1f2c23}small{color:#aaa}.warn{color:#e0b450}}
</style></head><body><header><div><b>Cek ulang resep bertanda</b> <small id="p"></small></div><div class="bar"><i id="b"></i></div></header>
<p><label>Nama penilai: <input id="nama" placeholder="nama atau inisial"></label></p>
<p><small>Setiap kartu berisi satu resep yang memuat semua bahan pertanyaan, tetapi ada bahan yang mungkin hanya pelengkap/taburan/opsional.
Putuskan: kalau aku bertanya seperti ini, apakah resep ini jawaban yang pantas? <b>ya</b> (bahan ikut dimasak / bagian penting) · <b>ragu</b> (bisa dua arah) · <b>tidak</b> (hanya taburan/hiasan/opsional). Isian tersimpan otomatis.</small></p>
<div id="isi"></div><p><button id="prev">Sebelumnya</button> <button id="next">Berikutnya</button> <button id="kosong">Ke yang belum</button> <button id="dl">Unduh hasil</button></p>
<script>const D=/*DATA*/;const KEY="cek_ulang_bertanda_v1";let S={};try{S=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}let i=0;const $=x=>document.getElementById(x);
const simpan=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};$("nama").value=S._nama||"";$("nama").oninput=e=>{S._nama=e.target.value;simpan()};
const k=d=>d.q+"|"+d.id;function el(t,c,x){const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function tampil(){const d=D[i],w=$("isi");w.replaceChildren();const q=el("div","q");q.append(el("small",null,d.q+" · bahan: "+d.bahan),el("br"),el("b",null,d.tanya));w.append(q);
const r=el("div","r");r.append(el("b",null,d.judul+"  #"+d.id),el("div",null,"baris cocok: "+d.bukti),el("div","warn","⚠ "+d.tanda),el("div",null,"Semua bahan:"));
const ul=el("ul");d.semua.forEach(x=>ul.append(el("li",null,x)));r.append(ul);const p=el("div","pil");
["ya","ragu","tidak"].forEach(v=>{const b=el("button",v==="tidak"?"no":null,v);if(S[k(d)]===v)b.classList.add("on");b.onclick=()=>{S[k(d)]=v;simpan();if(i<D.length-1){i++;scrollTo(0,0)}tampil()};p.append(b)});r.append(p);
const c=el("input");c.placeholder="catatan (opsional)";c.value=S[k(d)+"|c"]||"";c.oninput=e=>{S[k(d)+"|c"]=e.target.value;simpan()};r.append(c);w.append(r);
const n=D.filter(x=>S[k(x)]).length;$("p").textContent="resep "+(i+1)+" dari "+D.length+" · sudah "+n;$("b").style.width=100*n/D.length+"%"}
$("prev").onclick=()=>{if(i>0)i--;tampil();scrollTo(0,0)};$("next").onclick=()=>{if(i<D.length-1)i++;tampil();scrollTo(0,0)};
$("kosong").onclick=()=>{const j=D.findIndex(x=>!S[k(x)]);if(j>=0){i=j;tampil();scrollTo(0,0)}else alert("Semua sudah diputuskan. Klik Unduh hasil.")};
const csv=x=>'"'+String(x??"").replace(/"/g,'""')+'"';
$("dl").onclick=()=>{const nm=(S._nama||"").trim();if(!nm){alert("Isi nama penilai dulu.");$("nama").focus();return}
const b=["query_id,id_resep,keputusan,catatan,penilai",...D.map(d=>[d.q,d.id,S[k(d)]||"",S[k(d)+"|c"]||"",nm].map(csv).join(","))];
const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\\ufeff"+b.join("\\n")],{type:"text/csv"}));a.download="hasil_cek_ulang_bertanda.csv";a.click()};tampil();</script></body></html>"""

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "buat":
        buat()
    elif len(sys.argv) >= 3 and sys.argv[1] == "terapkan":
        terapkan(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
