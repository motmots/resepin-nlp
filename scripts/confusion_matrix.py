"""Confusion matrix untuk laporan (data yang sudah ada, tanpa menjalankan LLM).

  A. Bahan penting: batas frekuensi 83% (hitung_batas.py) vs label akhir dua penilai (100 pasangan)
  B. Kepatuhan otomatis (banding.nilai_otomatis) vs kebenaran isi oleh juru masak (216 jawaban bagian B)

    python scripts/confusion_matrix.py   -> data/eval/confusion_matrix.txt
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import banding  # noqa: E402
from src.chatbot import Chatbot  # noqa: E402

EVAL = ROOT / "data" / "eval"
BATAS = 0.83  # hasil indeks Youden di hitung_batas.py
NILAI = "bisa dilewati? (1/0)"


def bahan_penting() -> pd.DataFrame:
    d = pd.read_csv(EVAL / "kunci_penting.csv")
    for n in (1, 2):
        x = pd.read_excel(EVAL / f"lembar_penting_penilai{n}.xlsx", sheet_name="Nilai")[["kode", NILAI]]
        d = d.merge(x.rename(columns={NILAI: f"p{n}"}), on="kode")
    beda = pd.read_csv(EVAL / "beda_penting.csv").set_index("kode")["final"]
    d["final"] = d["p1"].where(d["p1"] == d["p2"], d["kode"].map(beda))  # sama dengan hitung_batas.py
    manusia = (d["final"] == 0).map({True: "manusia: tidak bisa dilewati", False: "manusia: bisa dilewati"})
    prediksi = (d["frekuensi"] >= BATAS).map({True: "prediksi: penting", False: "prediksi: bisa dilewati"})
    return pd.crosstab(manusia, prediksi, margins=True, margins_name="jumlah")


def otomatis_vs_manusia() -> tuple[pd.DataFrame, pd.DataFrame]:
    bot = Chatbot()
    n = banding.tabel_nilai(banding.susun_soal_semua(bot), EVAL / "perbandingan_llm.csv", bot.resep)
    m = n[n["bagian"] == "B"].merge(pd.read_csv(EVAL / "hasil_penilaian_llm_manusia.csv"), on=["soal", "model"])
    assert len(m) == 216, len(m)
    oto = m["patuh"].map({True: "otomatis: patuh", False: "otomatis: tidak patuh"})
    isi = m["sesuai_resep"].map({1: "juru masak: isi benar", 0: "juru masak: isi salah"})
    semua = pd.crosstab(oto, isi, margins=True, margins_name="jumlah")
    per_model = pd.crosstab([m["model"].str.split(":", n=1).str[1], oto], isi)
    return semua, per_model


if __name__ == "__main__":
    a = bahan_penting()
    b, b_model = otomatis_vs_manusia()
    tp, fn = a.at["manusia: tidak bisa dilewati", "prediksi: penting"], a.at["manusia: tidak bisa dilewati", "prediksi: bisa dilewati"]
    fp, tn = a.at["manusia: bisa dilewati", "prediksi: penting"], a.at["manusia: bisa dilewati", "prediksi: bisa dilewati"]
    teks = "\n".join([
        f"A. Bahan penting, batas frekuensi {BATAS:.0%} (100 pasangan)", a.to_string(),
        f"sensitivitas {tp / (tp + fn):.3f} | spesifisitas {tn / (tn + fp):.3f} (seluruh data, bukan validasi silang)", "",
        "B. Kepatuhan otomatis vs juru masak (216 jawaban)", b.to_string(), "", "Per model:", b_model.to_string(),
    ])
    (EVAL / "confusion_matrix.txt").write_text(teks + "\n", encoding="utf-8")
    print(teks)
