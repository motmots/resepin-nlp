"""Hitung batas frekuensi bahan "penting" dari penilaian dua penilai.

    python scripts/hitung_batas.py               (kedua penilai lengkap)
    python scripts/hitung_batas.py --sementara   (satu penilai saja, TIDAK untuk laporan)

Langkah:
  1. Kesepakatan kedua penilai: persen sama dan Cohen's kappa.
  2. Label akhir: pasangan yang dinilai sama. Yang berbeda ditulis ke data/eval/beda_penting.csv; isi kolom "final" (1/0)
     setelah diskusi, lalu jalankan ulang. Yang belum diputuskan tidak dipakai.
  3. Batas dipilih dengan indeks Youden (J = sensitivitas + spesifisitas - 1). Bahan dianggap penting kalau
     frekuensi >= batas. Kelas positif = tidak bisa dilewati.
  4. Kinerja dilaporkan dari 5-fold cross-validation berulang: batas dipilih di data latih, dinilai di data uji.

    Youden, W. J. (1950). Index for rating diagnostic tests. Cancer, 3, 32-35.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold

EVAL = Path(__file__).resolve().parents[1] / "data" / "eval"
NILAI = "bisa dilewati? (1/0)"


def batas_youden(f: np.ndarray, y: np.ndarray) -> float:
    """Batas dengan J terbesar. Kalau ada beberapa yang sama, dipilih yang tengah."""
    u = np.unique(f)
    calon = np.concatenate([[0.0], (u[:-1] + u[1:]) / 2, [1.01]])
    j = np.array([(f[y == 1] >= c).mean() - (f[y == 0] >= c).mean() for c in calon])
    terbaik = calon[np.isclose(j, j.max())]
    return float(terbaik[len(terbaik) // 2])


def skor(f, y, c) -> dict:
    p = f >= c
    sens, spes = p[y == 1].mean(), (~p)[y == 0].mean()
    return {"sensitivitas": sens, "spesifisitas": spes, "J": sens + spes - 1, "akurasi": (p == (y == 1)).mean()}


def hitung(f: np.ndarray, y: np.ndarray, seed: int = 0) -> dict:
    """f: frekuensi, y: 1 = penting (tidak bisa dilewati)."""
    rkf = RepeatedStratifiedKFold(n_splits=5, n_repeats=20, random_state=seed)
    cv = pd.DataFrame([skor(f[b], y[b], batas_youden(f[a], y[a])) for a, b in rkf.split(f, y)]).mean().to_dict()
    rng, boot = np.random.default_rng(seed), []
    while len(boot) < 1000:
        i = rng.integers(0, len(f), len(f))
        if 0 < y[i].sum() < len(i):
            boot.append(batas_youden(f[i], y[i]))
    return {"batas": batas_youden(f, y), "ci": np.percentile(boot, [2.5, 97.5]), "auc": roc_auc_score(y, f), "cv": cv}


def PENILAI(n: int) -> bool:
    """True"""
    x = pd.read_excel(EVAL / f"lembar_penting_penilai{n}.xlsx", sheet_name="Nilai")
    return x["catatan"].astype(str).str.contains("Penilai", regex=False).any()


def muat() -> pd.DataFrame:
    d = pd.read_csv(EVAL / "kunci_penting.csv")
    for n in (1, 2):
        x = pd.read_excel(EVAL / f"lembar_penting_penilai{n}.xlsx", sheet_name="Nilai")[["kode", NILAI]]
        x[NILAI] = pd.to_numeric(x[NILAI], errors="coerce")
        d = d.merge(x.rename(columns={NILAI: f"p{n}"}), on="kode", how="left")
    return d


def main() -> None:
    d = muat()
    salah = d[~(d[["p1", "p2"]].isin([0, 1]) | d[["p1", "p2"]].isna()).all(axis=1)]
    if len(salah):
        sys.exit(f"Ada isian selain 1/0: {', '.join(salah['kode'])}")
    A = [n for n in (1, 2) if PENILAI(n)]
    if A:
        print(f"PERHATIAN: penilai {' dan '.join(map(str, A))} adalah AI, bukan manusia"
              + (" Kedua penilai AI tidak layak disebut penilaian manusia." if len(a) == 2 else ""))
    isi = d[["p1", "p2"]].notna()
    if "--sementara" in sys.argv:
        n = next((c for c in ("p1", "p2") if isi[c].all()), None)
        if n is None:
            sys.exit("Belum ada penilai yang selesai.")
        print(f"SEMENTARA, hanya penilai {n[1]}. Jangan dipakai di laporan.")
        laporkan(d.assign(final=d[n]))
        return
    if not isi.all().all():
        print(f"Penilai 1: {isi['p1'].sum()} dari {len(d)} | Penilai 2: {isi['p2'].sum()} dari {len(d)}")
        sys.exit("Belum lengkap. Batas dihitung setelah kedua penilai selesai.")

    sama = d["p1"] == d["p2"]
    print(f"Kesepakatan: {sama.mean():.1%} | Cohen's kappa: {cohen_kappa_score(d['p1'], d['p2']):.3f}")
    d["final"] = d["p1"].where(sama)
    beda = EVAL / "beda_penting.csv"
    if beda.exists():
        b = pd.read_csv(beda).set_index("kode")["final"]
        d.loc[~sama, "final"] = d.loc[~sama, "kode"].map(b)
    elif (~sama).any():
        d.loc[~sama, ["kode", "judul", "bahan", "p1", "p2"]].assign(final="").to_csv(beda, index=False, encoding="utf-8")
        print(f"{(~sama).sum()} pasangan berbeda ditulis ke {beda.name}; isi kolom final setelah diskusi.")
    pakai = d[d["final"].isin([0, 1])]
    print(f"Dipakai: {len(pakai)} dari {len(d)} pasangan" + ("" if len(pakai) == len(d) else " (sisanya belum diputuskan)"))

    laporkan(pakai)


def laporkan(pakai: pd.DataFrame) -> None:
    f, y = pakai["frekuensi"].to_numpy(), (pakai["final"] == 0).astype(int).to_numpy()
    print(f"Tidak bisa dilewati (penting): {y.sum()} | bisa dilewati: {(y == 0).sum()}")
    if min(y.sum(), (y == 0).sum()) < 10:
        sys.exit("Salah satu kelas kurang dari 10 pasangan, batasnya tidak bisa dihitung dengan layak.")
    h = hitung(f, y)
    print(f"\nBatas (indeks Youden): {h['batas']:.0%}  (95% CI bootstrap {h['ci'][0]:.0%} - {h['ci'][1]:.0%})")
    print(f"AUC: {h['auc']:.3f}   (0,5 = frekuensi tidak membedakan sama sekali)")
    print("Cross-validation:", ", ".join(f"{k} {v:.3f}" for k, v in h["cv"].items()))
    tabel = pd.DataFrame({f"{c:.0%}": skor(f, y, c) for c in sorted({.3, .4, .5, .6, .7, .8, round(h["batas"], 2)})}).T
    print("\nPerbandingan batas (seluruh data):\n" + tabel.round(3).to_string())
    print("\nPersen 'tidak bisa dilewati' per rentang frekuensi:")
    print(pakai.assign(penting=y).groupby("rentang")["penting"].agg(["mean", "size"]).round(2).to_string())
    if h["auc"] < 0.7:
        print("\nAUC di bawah 0,7: frekuensi saja kurang membedakan. Laporkan apa adanya dan pertimbangkan fitur lain.")


if __name__ == "__main__":
    main()
