"""Ubah dataset id_recipe (HuggingFace) jadi CSV berkolom judul, bahan, langkah.

Input : data/raw/id_recipe/data/*.parquet
Output: data/processed/recipes.csv

Pembersihan: buang teks kosong, duplikat, dan resep dengan bahan < 2 baris.

Resep yang langkahnya ditulis dalam satu paragraf (tanpa pemisah "--") TETAP dipakai.
Langkahnya dipecah per kalimat (titik/tanda seru/tanda tanya). Koma tidak dipakai sebagai
pemisah karena koma juga muncul di dalam satu langkah ("cuci ikan, lalu lumuri garam") dan
di daftar bahan ("masukkan lengkuas, salam, cabe").

Id resep stabil: resep yang langkahnya sudah terpisah "--" memakai id 0..N-1 seperti versi awal,
resep satu paragraf diberi id lanjutan di belakang, supaya data uji dan hasil evaluasi yang
merujuk ke id lama tetap benar.
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "id_recipe" / "data"
OUT = ROOT / "data" / "processed" / "recipes.csv"


def split_list(text: str) -> list[str]:
    return [x.strip() for x in text.strip().strip("-").split("--") if x.strip()]


def split_kalimat(paragraf: str) -> list[str]:
    return [k.strip() for k in re.split(r"(?<=[.!?])\s+", paragraf) if k.strip()]


def main() -> None:
    df = pd.concat(pd.read_parquet(p) for p in sorted(RAW.glob("*.parquet")))
    df = df.dropna(subset=["full_recipe"]).drop_duplicates(subset=["full_recipe"])

    # Format asli: "<judul> \n \n <bahan--bahan--> \n <langkah--langkah-->"
    parts = df["full_recipe"].str.split(r" \n ", regex=True)
    out = pd.DataFrame({
        "judul": parts.str[0].str.strip(),
        "bahan": parts.str[1].map(split_list),
        "langkah": parts.str[2].fillna("").map(split_list),
    })
    out = out[out["bahan"].str.len() > 1]

    terpisah = out[out["langkah"].str.len() > 1].copy()
    paragraf = out[out["langkah"].str.len() == 1].copy()
    paragraf["langkah"] = paragraf["langkah"].str[0].map(split_kalimat)
    gabung = pd.concat([terpisah, paragraf], ignore_index=True)

    # Simpan list sebagai teks dipisah " | " agar mudah dibaca di CSV
    gabung["bahan"] = gabung["bahan"].str.join(" | ")
    gabung["langkah"] = gabung["langkah"].str.join(" | ")
    gabung.insert(0, "id", range(len(gabung)))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    gabung.to_csv(OUT, index=False, encoding="utf-8")
    print(f"{len(gabung)} resep disimpan ke {OUT} "
          f"({len(terpisah)} langkah terpisah '--', id 0-{len(terpisah) - 1}; "
          f"{len(paragraf)} langkah satu paragraf, id {len(terpisah)}-{len(gabung) - 1})")


if __name__ == "__main__":
    main()
