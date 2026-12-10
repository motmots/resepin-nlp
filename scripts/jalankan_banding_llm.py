"""Jalankan perbandingan LLM pada semua soal (36 soal beku + soal tambahan). Soal yang sudah dijawab tidak diulang.

    python scripts/jalankan_banding_llm.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src import banding, llm  # noqa: E402
from src.chatbot import Chatbot  # noqa: E402

JAWABAN = ROOT / "data" / "eval" / "perbandingan_llm.csv"

if __name__ == "__main__":
    soal = banding.susun_soal_semua(Chatbot())
    print(f"{len(soal)} soal ({sum(s['bagian'] == 'A' for s in soal)} A, {sum(s['bagian'] == 'B' for s in soal)} B)", flush=True)
    for m in llm.MODEL_BANDING:
        siap, info = llm.status(m)
        if not siap:
            print(f"Dilewati {m}: {info}", flush=True)
            continue
        try:
            n = banding.jalankan(soal, m, JAWABAN, jeda=6 if m.provider == "gemini" else 0, cetak=lambda t: print(t, flush=True))
            print(f"{m}: {n} jawaban baru", flush=True)
        except Exception as e:
            print(f"{m} berhenti: {e}. Jalankan ulang skrip ini untuk melanjutkan.", flush=True)
