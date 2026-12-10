"""Eksperimen retrieval: 3 model untuk tiap jenis (sparse, dense/semantic, hybrid), semuanya pada tingkat
normalisasi (konfigurasi yang dipakai chatbot). Cara evaluasi SAMA dengan notebooks/04_retrieval.ipynb.

| Jenis  | Model                          | Sumber                                   |
|--------|--------------------------------|------------------------------------------|
| Sparse | TF-IDF                         | Salton & Buckley (1988)                  |
| Sparse | BM25                           | Robertson & Zaragoza (2009)              |
| Sparse | BM25+                          | Lv & Zhai (2011)                         |
| Dense  | multilingual-e5-small          | Wang et al. (2024)                       |
| Dense  | multilingual-e5-base           | Wang et al. (2024)                       |
| Dense  | BGE-M3                         | Chen et al. (2024)                       |
| Hybrid | BM25 + e5-small (RRF)          | Cormack et al. (2009)                    |
| Hybrid | BM25 + e5-small (skor berbobot)| Bruch et al. (2023), alpha 0,5 tetap     |
| Hybrid | BM25 + BGE-M3 (RRF)            | Cormack et al. (2009)                    |

Semua parameter ditetapkan SEBELUM melihat hasil (tidak ada penyetelan pada data uji): BM25 k1 1,5 dan b 0,75
(sama dengan chatbot), BM25+ delta 1, RRF c 60, alpha skor berbobot 0,5, max_seq_length 256. Pasangan hybrid
ketiga memakai BGE-M3 karena model itu dirancang untuk retrieval multibahasa, bukan karena hasilnya terbaik.

    python scripts/eksperimen_retrieval.py --index-saja   # hitung & simpan embedding saja (lama, sekali)
    python scripts/eksperimen_retrieval.py                # evaluasi + uji signifikansi
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.normalisasi import normalisasi_teks  # noqa: E402
from src.retrieval import (BM25Retriever, DenseRetriever, RRFRetriever, TfidfRetriever,  # noqa: E402
                           WeightedFusion, token_norm)

EVAL, INDEX = ROOT / "data" / "eval", ROOT / "data" / "index"
K_MAKS = 100
METRIK = ["Recall@5", "Recall@10", "MRR", "Hit@5", "P@5", "nDCG@5", "nDCG@10"]
JENIS = {"TF-IDF": "Sparse", "BM25": "Sparse", "BM25+": "Sparse",
         "e5-small": "Dense", "e5-base": "Dense", "BGE-M3": "Dense",
         "BM25 + e5-small (RRF)": "Hybrid", "BM25 + e5-small (berbobot)": "Hybrid", "BM25 + BGE-M3 (RRF)": "Hybrid"}
prep = lambda q: normalisasi_teks(q, gabung=" ")
DENSE = {  # nama: (model, file cache, awalan query, awalan passage)
    "e5-small": ("intfloat/multilingual-e5-small", "e5_small_normalisasi.npy", "query: ", "passage: "),
    "e5-base": ("intfloat/multilingual-e5-base", "e5_base_normalisasi.npy", "query: ", "passage: "),
    "BGE-M3": ("BAAI/bge-m3", "bge_m3_normalisasi.npy", "", ""),
}


def muat_resep() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data" / "processed" / "recipes_clean.csv")
    assert (df["id"] == range(len(df))).all(), "id resep harus sama dengan nomor baris"
    return df


def dokumen(df: pd.DataFrame):
    norm = df["bahan_norm"].str.split(r" \| ")
    dok = (df["judul"] + " " + norm.str.join(" | ")).tolist()            # sparse (sama dengan notebook 04)
    passage = (df["judul"] + ". Bahan: " + norm.str.join(", ")).tolist()  # dense (sama dengan notebook 04)
    return dok, passage


def buat_dense(nama: str, passage: list[str]) -> tuple[DenseRetriever, float]:
    model, cache, aq, ap = DENSE[nama]
    t0 = time.perf_counter()
    r = DenseRetriever(model, cache=INDEX / cache, prep_query=prep, awalan_query=aq, awalan_passage=ap).fit(passage)
    return r, time.perf_counter() - t0


def muat_uji() -> pd.DataFrame:
    uji = pd.read_csv(EVAL / "test_queries.csv")
    uji["rel"] = uji["relevant_ids"].astype(str).map(lambda s: {int(x) for x in s.split(";") if x.strip().isdigit()})
    uji = uji[uji["rel"].str.len() > 0].reset_index(drop=True)

    def grades(row):
        s = row.get("grades")
        if isinstance(s, str) and s.strip():
            return {int(a): int(b) for a, b in (x.split(":") for x in s.split(";") if ":" in x)}
        return {i: 1 for i in row["rel"]}
    uji["grade"] = uji.apply(grades, axis=1)
    return uji


def ndcg(ids, grade, k):
    dcg = sum((2 ** grade.get(i, 0) - 1) / np.log2(p + 1) for p, i in enumerate(ids[:k], 1))
    ideal = sorted(grade.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / np.log2(p + 1) for p, g in enumerate(ideal, 1))
    return dcg / idcg if idcg else 0.0


def evaluasi(r, uji: pd.DataFrame) -> pd.DataFrame:
    baris = []
    for qid, q, rel, grade in zip(uji["query_id"], uji["query"], uji["rel"], uji["grade"]):
        t0 = time.perf_counter()
        ids = [i for i, _ in r.search(q, K_MAKS)]
        ms = (time.perf_counter() - t0) * 1000
        rank = next((p for p, i in enumerate(ids, 1) if i in rel), None)
        baris.append({"query_id": qid, "Recall@5": len(rel & set(ids[:5])) / len(rel),
                      "Recall@10": len(rel & set(ids[:10])) / len(rel), "MRR": 1 / rank if rank else 0.0,
                      "Hit@5": float(rank is not None and rank <= 5), "P@5": len(rel & set(ids[:5])) / 5,
                      "nDCG@5": ndcg(ids, grade, 5), "nDCG@10": ndcg(ids, grade, 10), "peringkat": rank,
                      "ms": ms, "top5": ";".join(map(str, ids[:5]))})
    return pd.DataFrame(baris)


def holm(p: dict) -> dict:
    urut, mx, hasil = sorted(p, key=p.get), 0.0, {}
    for i, k in enumerate(urut):
        mx = max(mx, min(1.0, p[k] * (len(urut) - i)))
        hasil[k] = mx
    return hasil


def uji_signifikansi(per_query: dict, metrik: str) -> pd.DataFrame:
    from scipy.stats import friedmanchisquare, wilcoxon

    def w(a, b):
        x, y = per_query[a][metrik].values, per_query[b][metrik].values
        return np.nan if np.allclose(x, y) else wilcoxon(x, y, zero_method="zsplit").pvalue

    fr = friedmanchisquare(*[pq[metrik].values for pq in per_query.values()])
    print(f"\nFriedman ({metrik}, {len(per_query)} model, n = {len(next(iter(per_query.values())))}): "
          f"chi2 = {fr.statistic:.2f}, p = {fr.pvalue:.2e}")
    baris = []
    # (1) di dalam jenis: semua pasangan, Holm per jenis
    for jenis in ("Sparse", "Dense", "Hybrid"):
        nama = [n for n in per_query if JENIS[n] == jenis]
        pas = {(a, b): w(a, b) for i, a in enumerate(nama) for b in nama[i + 1:]}
        h = holm({k: v for k, v in pas.items() if v == v})
        baris += [{"perbandingan": f"dalam {jenis}", "A": a, "B": b,
                   "rata A": per_query[a][metrik].mean(), "rata B": per_query[b][metrik].mean(),
                   "p": p, "p Holm": h.get((a, b), np.nan)} for (a, b), p in pas.items()]
    # (2) antar jenis: model terbaik tiap jenis, Holm untuk 3 pasangan
    terbaik = {j: max((n for n in per_query if JENIS[n] == j), key=lambda n: per_query[n][metrik].mean())
               for j in ("Sparse", "Dense", "Hybrid")}
    t = list(terbaik.values())
    pas = {(a, b): w(a, b) for i, a in enumerate(t) for b in t[i + 1:]}
    h = holm({k: v for k, v in pas.items() if v == v})
    baris += [{"perbandingan": "antar jenis (terbaik)", "A": a, "B": b,
               "rata A": per_query[a][metrik].mean(), "rata B": per_query[b][metrik].mean(),
               "p": p, "p Holm": h.get((a, b), np.nan)} for (a, b), p in pas.items()]
    d = pd.DataFrame(baris)
    d.insert(0, "metrik", metrik)
    d["signifikan (Holm < 0,05)"] = d["p Holm"] < 0.05
    return d.round(4)


def main(index_saja: bool) -> None:
    df = muat_resep()
    dok, passage = dokumen(df)
    if index_saja:
        for nama in DENSE:
            _, detik = buat_dense(nama, passage)
            print(f"{nama:<9} siap ({detik:.0f} detik)", flush=True)
        return

    uji = muat_uji()
    belum = int((uji["dicek"].astype(str).str.lower() != "sudah").sum())
    print(f"Data uji: {len(uji)} pertanyaan" + (f" ({belum} BELUM dicek: hasil SEMENTARA)" if belum else ""))
    r, waktu = {}, {}
    for nama, buat in [("TF-IDF", lambda: TfidfRetriever(token_norm).fit(dok)),
                       ("BM25", lambda: BM25Retriever(token_norm).fit(dok)),
                       ("BM25+", lambda: BM25Retriever(token_norm, varian="plus").fit(dok))]:
        t0 = time.perf_counter()
        r[nama] = buat()
        waktu[nama] = time.perf_counter() - t0
    for nama in DENSE:
        r[nama], waktu[nama] = buat_dense(nama, passage)
    r["BM25 + e5-small (RRF)"] = RRFRetriever([r["BM25"], r["e5-small"]])
    r["BM25 + e5-small (berbobot)"] = WeightedFusion([r["BM25"], r["e5-small"]], alpha=0.5)
    r["BM25 + BGE-M3 (RRF)"] = RRFRetriever([r["BM25"], r["BGE-M3"]])

    per_query = {}
    for nama, ret in r.items():
        ret.search(uji["query"].iloc[0], 5)  # pemanasan supaya waktu pertanyaan pertama tidak terhitung lambat
        per_query[nama] = evaluasi(ret, uji)
        print(f"  {nama:<28} MRR {per_query[nama]['MRR'].mean():.3f}", flush=True)

    hasil = pd.DataFrame([{"Jenis": JENIS[n], "Model": n, **pq[METRIK].mean().round(3).to_dict(),
                           "ms/query": round(pq["ms"].median(), 1)} for n, pq in per_query.items()])
    hasil.to_csv(EVAL / "hasil_retrieval_9model.csv", index=False)
    pd.concat([pq.assign(Model=n) for n, pq in per_query.items()]).to_csv(
        EVAL / "hasil_retrieval_9model_per_query.csv", index=False)
    pd.set_option("display.width", 200)
    print("\n" + hasil.to_string(index=False))

    sig = pd.concat([uji_signifikansi(per_query, m) for m in ("MRR", "nDCG@10")])
    sig.to_csv(EVAL / "hasil_retrieval_9model_signifikansi.csv", index=False)
    print("\n" + sig.to_string(index=False))

    pq = per_query["BM25"].merge(uji[["query_id", "kategori"]], on="query_id")
    print("\nMRR BM25 per kategori:", pq.groupby("kategori")["MRR"].mean().round(3).sort_values().to_dict())
    print("\n-> hasil_retrieval_9model.csv, hasil_retrieval_9model_per_query.csv, hasil_retrieval_9model_signifikansi.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--index-saja", action="store_true")
    main(ap.parse_args().index_saja)
