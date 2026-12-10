"""Waktu jawab: daftar ide yang disusun kode (diukur di sini, tanpa LLM) dan jawaban LLM (dari perbandingan_llm.csv)."""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R))
from src.chatbot import Chatbot  # noqa: E402

EVAL = R / "data" / "eval"
bot = Chatbot()
dt = []
for q in pd.read_csv(EVAL / "test_queries.csv")["query"]:
    s = bot.sesi_baru()
    t0 = time.perf_counter()
    s.proses(q)  # jalur daftar ide: disusun kode
    dt.append(time.perf_counter() - t0)
print(f"Daftar ide oleh kode ({len(dt)} pertanyaan uji): {min(dt):.2f}-{max(dt):.2f} detik, median {np.median(dt):.2f}")
for m, g in pd.read_csv(EVAL / "perbandingan_llm.csv").groupby("model"):
    print(f"Jawaban LLM {m}: median {g['detik'].median():.1f} detik ({len(g)} jawaban)")
