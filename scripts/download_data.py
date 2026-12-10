"""Unduh dataset id_recipe dari HuggingFace ke data/raw/id_recipe/.

Setelah itu jalankan: python scripts/prepare_data.py
"""
from pathlib import Path

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "id_recipe"

if __name__ == "__main__":
    path = snapshot_download("Sultannn/id_recipe", repo_type="dataset", local_dir=OUT)
    print("Dataset tersimpan di", path)
