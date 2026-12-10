"""BM25 vs BM25+ di chatbot: bahan kurang (5 teratas), nDCG@10, dan MRR, sebelum dan sesudah re-rank.

    python scripts/bandingkan_bm25plus.py   -> data/eval/hasil_bm25_vs_bm25plus.csv

Definisi sama dengan notebooks/08_evaluasi_rerank.ipynb (102 pertanyaan, 60 kandidat, bahan pokok tidak dihitung).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import prompt  # noqa: E402
from src.chatbot import Chatbot  # noqa: E402
from src.normalisasi import ekstrak_bahan  # noqa: E402
from src.retrieval import BM25Retriever, token_norm  # noqa: E402

EVAL = ROOT / "data" / "eval"
N = 60


def ndcg(ids, grade, k):
    dcg = sum((2 ** grade.get(i, 0) - 1) / np.log2(p + 1) for p, i in enumerate(ids[:k], 1))
    ideal = sorted(grade.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / np.log2(p + 1) for p, g in enumerate(ideal, 1))
    return dcg / idcg if idcg else 0.0


bot = Chatbot()
uji = pd.read_csv(EVAL / "test_queries.csv")
uji["grade"] = uji["grades"].map(lambda s: {int(a): int(b) for a, b in (x.split(":") for x in s.split(";"))})
uji["bahan"] = uji["query"].map(lambda q: ekstrak_bahan(q)[0])
dok = (bot.resep["judul"] + " " + bot.resep["bahan_norm"].fillna("")).tolist()
ret = {"BM25": bot.retriever, "BM25+": BM25Retriever(token_norm, varian="plus").fit(dok)}


def kurang(i, bahan):
    return len(prompt.rerank([(i, 1.0)], bot.bahan_norm, bahan, (), 0.5, 1, peran=bot.peran)[0]["kurang"])


per = {}
for nama, r in ret.items():
    for tahap in ("tanpa re-rank", "dengan re-rank"):
        baris = []
        for q, bahan, grade in zip(uji["query"], uji["bahan"], uji["grade"]):
            # sama dengan notebook 08: tanpa re-rank = K0 (kalimat), dengan re-rank = K4 (kueri dari bahan saja)
            kand = r.search(q if tahap == "tanpa re-rank" else " ".join(bahan), N)
            ids = [i for i, _ in kand] if tahap == "tanpa re-rank" else \
                [h["id"] for h in prompt.rerank(kand, bot.bahan_norm, bahan, (), 0.5, N, peran=bot.peran)]
            baris.append({"bahan kurang": np.mean([kurang(i, bahan) for i in ids[:5]]), "nDCG@10": ndcg(ids, grade, 10),
                          "MRR": next((1 / p for p, i in enumerate(ids, 1) if grade.get(i, 0) > 0), 0.0)})
        per[(nama, tahap)] = pd.DataFrame(baris)

hasil = []
for tahap in ("tanpa re-rank", "dengan re-rank"):
    a, b = per[("BM25", tahap)], per[("BM25+", tahap)]
    for m in ("bahan kurang", "nDCG@10", "MRR"):
        p = wilcoxon(b[m], a[m], zero_method="zsplit").pvalue
        hasil.append({"tahap": tahap, "metrik": m, "BM25": round(a[m].mean(), 3), "BM25+": round(b[m].mean(), 3),
                      "p (Wilcoxon)": round(p, 4)})
hasil = pd.DataFrame(hasil)
hasil.to_csv(EVAL / "hasil_bm25_vs_bm25plus.csv", index=False)
print(hasil.to_string(index=False))
