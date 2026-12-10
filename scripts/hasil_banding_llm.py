"""Metrik otomatis perbandingan LLM pada semua soal (sama dengan notebooks/07_perbandingan_llm.ipynb bagian 3),
ditambah uji Cochran Q (kepatuhan biner, 3 model berpasangan) dan McNemar eksak antar pasangan model (koreksi Holm),
serta perbandingan jawaban "tanya umum" sebelum dan sesudah jalur itu memakai retrieval.

    python scripts/hasil_banding_llm.py
"""
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest, chi2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import banding  # noqa: E402
from src.chatbot import Chatbot  # noqa: E402

EVAL = ROOT / "data" / "eval"
JAWABAN = EVAL / "perbandingan_llm.csv"


def cochran_q(x: np.ndarray) -> tuple[float, float]:
    """x: n soal x k model, isi 0/1."""
    k = x.shape[1]
    kol, bar = x.sum(axis=0), x.sum(axis=1)
    n = bar.sum()
    pembagi = k * n - (bar ** 2).sum()
    if pembagi == 0:
        return 0.0, 1.0
    q = (k - 1) * (k * (kol ** 2).sum() - n ** 2) / pembagi
    return q, chi2.sf(q, k - 1)


def mcnemar(a: np.ndarray, b: np.ndarray) -> float:
    b01, b10 = int(((a == 0) & (b == 1)).sum()), int(((a == 1) & (b == 0)).sum())
    return 1.0 if b01 + b10 == 0 else binomtest(b01, b01 + b10, 0.5).pvalue


def holm(p: dict) -> dict:
    urut, mx, h = sorted(p, key=p.get), 0.0, {}
    for i, k in enumerate(urut):
        mx = max(mx, min(1.0, p[k] * (len(urut) - i)))
        h[k] = mx
    return h


def main() -> None:
    bot = Chatbot()
    soal = banding.susun_soal_semua(bot)
    nilai = banding.tabel_nilai(soal, JAWABAN, bot.resep)
    model = list(dict.fromkeys(nilai["model"]))
    print(f"{nilai['soal'].nunique()} soal x {len(model)} model = {len(nilai)} jawaban\n")
    pd.set_option("display.width", 200)

    kelompok = {"A daftar": (nilai["bagian"] == "A") & (nilai["jenis"] == "daftar"),
                "A jebakan": (nilai["bagian"] == "A") & (nilai["jenis"] == "jebakan")}
    for j in ("pengantar", "takaran", "tanpa_bahan", "umum"):
        kelompok[f"B {j}"] = (nilai["bagian"] == "B") & (nilai["jenis"] == j)
    kelompok["Semua"] = nilai["soal"].notna()
    baris = []
    for nama, m in kelompok.items():
        d = nilai[m]
        for mod in model:
            x = d[d["model"] == mod]
            baris.append({"kelompok": nama, "n soal": len(x), "model": mod.split(":", 1)[1],
                          "patuh": x["patuh"].astype(float).mean(), "grounded": x["grounded"].astype(float).mean(),
                          "detik (median)": x["detik"].median(), "terpotong": x["terpotong"].astype(float).mean()})
    tabel = pd.DataFrame(baris).round(3)
    tabel.to_csv(EVAL / "hasil_banding_llm_102.csv", index=False)
    print(tabel.pivot(index="kelompok", columns="model", values="patuh").reindex(list(kelompok)).to_string())
    print("\ngrounded:")
    print(tabel.pivot(index="kelompok", columns="model", values="grounded").reindex(list(kelompok)).to_string())
    print("\nmedian detik:")
    print(tabel[tabel["kelompok"] == "Semua"].set_index("model")[["detik (median)", "terpotong"]].to_string())

    # uji: kepatuhan per soal (berpasangan antar model)
    p = nilai.pivot(index="soal", columns="model", values="patuh").astype(int)[model]
    q, pq = cochran_q(p.values)
    print(f"\nCochran Q (patuh, {len(p)} soal, 3 model): Q = {q:.2f}, p = {pq:.2e}")
    pp = {(a, b): mcnemar(p[a].values, p[b].values) for a, b in combinations(model, 2)}
    h = holm(pp)
    for (a, b), v in pp.items():
        print(f"  McNemar {a.split(':', 1)[1]} vs {b.split(':', 1)[1]}: p = {v:.4f}, Holm = {h[(a, b)]:.4f}")

    # tanya umum: sebelum (tanpa retrieval) vs sesudah (dengan retrieval), pertanyaan yang sama
    ulang = {s["soal"]: s["ulang_dari"] for s in soal if s.get("ulang_dari")}
    print(f"\nTanya umum sebelum vs sesudah retrieval ({len(ulang)} pertanyaan yang sama):")
    for mod in model:
        x = nilai[nilai["model"] == mod].set_index("soal")
        sebelum = x.loc[list(ulang.values())]
        sesudah = x.loc[list(ulang.keys())]
        sitasi = sesudah["jawaban"].str.contains(r"\[#?\d", regex=True).mean()
        print(f"  {mod.split(':', 1)[1]:<24} patuh {sebelum['patuh'].mean():.2f} -> {sesudah['patuh'].mean():.2f} | "
              f"grounded {sebelum['grounded'].mean():.2f} -> {sesudah['grounded'].mean():.2f} | "
              f"jawaban sesudah yang menyebut resep [#id]: {sitasi:.2f}")
    print("\n-> hasil_banding_llm_102.csv")


if __name__ == "__main__":
    main()
