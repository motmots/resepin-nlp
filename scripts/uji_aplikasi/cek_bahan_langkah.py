"""Berapa resep yang menyebut bahan umum di langkah tetapi tidak di daftar bahan (1.500 resep acak, seed 2)."""
import random
import sys
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R))
from src.normalisasi import ekstrak_bahan  # noqa: E402

BAHAN = {"santan", "kemiri", "serai", "kecap manis", "daun salam", "daun jeruk", "mentega", "saus tiram", "telur", "jahe",
         "lengkuas"}
r = pd.read_csv(R / "data/processed/recipes_clean.csv").set_index("id")
random.seed(2)
n = k = 0
for i in random.sample(list(r.index), 1500):
    bn = set(str(r.at[i, "bahan_norm"]).split(" | "))
    st = set(ekstrak_bahan(str(r.at[i, "langkah"]).replace("|", " . "))[0])
    n += 1
    k += bool((st - bn) & BAHAN)
print(f"Resep yang langkahnya menyebut sedikitnya satu dari {len(BAHAN)} bahan umum di luar daftar bahan: {k} dari {n}")
