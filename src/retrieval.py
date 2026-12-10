"""Metode retrieval (Tugas 3): TF-IDF, BM25, dense embedding, dan gabungan RRF.

Semua retriever punya antarmuka yang sama:
    r.fit(dokumen)            dokumen = list teks
    r.search(query, k) -> [(indeks_dokumen, skor), ...] terurut dari skor tertinggi
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np

from .normalisasi import normalisasi_teks

STOPWORDS = set("""
aku saya gue gw kami kita kamu punya punyaku ada nih sih dong deh ya yah mau ingin pengen pingin masak memasak
dimasak masakan apa apaan enak enaknya bikin dibikin buat dibuat membuat resep resepnya pakai sama dan atau dengan
di ke dari jadi bisa gimana bagaimana kalau cuma saja tapi tolong kasih rekomendasi rekomendasiin ide menu hari ini
itu untuk lagi nya rumah kulkas sisa bahan bahannya doang tinggal tersisa mending sebaiknya cocok kira yang tidak
the a
""".split())


def token_mentah(teks: str) -> list[str]:
    """Tanpa normalisasi: huruf kecil, hanya huruf, buang stopword."""
    return [t for t in re.sub(r"[^a-z ]", " ", teks.lower()).split() if t not in STOPWORDS and len(t) > 1]


def token_norm(teks: str) -> list[str]:
    """Dengan normalisasi: nama bahan diganti bentuk baku dan bahan multi-kata jadi satu token."""
    return [t for t in normalisasi_teks(teks, gabung="_").split() if t not in STOPWORDS and len(t) > 1]


class TfidfRetriever:
    def __init__(self, tokenizer):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(tokenizer=tokenizer, lowercase=False, token_pattern=None, sublinear_tf=True)

    def fit(self, dokumen: list[str]):
        self.X = self.vec.fit_transform(dokumen)
        return self

    def search(self, query: str, k: int = 10):
        q = self.vec.transform([query])
        skor = (self.X @ q.T).toarray().ravel()  # vektor TF-IDF sudah ternormalisasi L2 -> cosine
        return _top(skor, k)


class BM25Retriever:
    """varian="okapi" (Robertson & Zaragoza, 2009) atau "plus" (BM25+, Lv & Zhai, 2011: tambahan delta supaya
    dokumen panjang yang memuat kata kueri tidak dinilai lebih rendah daripada dokumen pendek yang tidak memuatnya)."""

    def __init__(self, tokenizer, k1: float = 1.5, b: float = 0.75, varian: str = "okapi", delta: float = 1.0):
        self.tokenizer, self.k1, self.b, self.varian, self.delta = tokenizer, k1, b, varian, delta

    def fit(self, dokumen: list[str]):
        from rank_bm25 import BM25Okapi, BM25Plus
        token = [self.tokenizer(d) for d in dokumen]
        if self.varian == "plus":
            # BM25Plus di rank_bm25 menambahkan delta ke SEMUA dokumen (juga yang tidak memuat kata kueri), sehingga
            # delta tidak mengubah urutan. Sesuai Lv & Zhai (2011), delta hanya untuk dokumen yang memuat kata kueri.
            self.bm25 = _BM25PlusBenar(token, k1=self.k1, b=self.b, delta=self.delta)
        else:
            self.bm25 = BM25Okapi(token, k1=self.k1, b=self.b)
        return self

    def search(self, query: str, k: int = 10):
        return _top(self.bm25.get_scores(self.tokenizer(query)), k)


def _BM25PlusBenar(token, k1, b, delta):
    """BM25+ (Lv & Zhai, 2011): skor = sum IDF(q) * [delta + tf*(k1+1) / (tf + k1*(1-b+b*|D|/avgdl))] untuk kata
    kueri yang MUNCUL di dokumen (tf > 0); IDF = log((N+1)/df)."""
    from rank_bm25 import BM25Plus

    class _B(BM25Plus):
        def get_scores(self, query):
            score = np.zeros(self.corpus_size)
            doc_len = np.array(self.doc_len)
            for q in query:
                tf = np.array([(doc.get(q) or 0) for doc in self.doc_freqs])
                bagian = self.delta + tf * (self.k1 + 1) / (self.k1 * (1 - self.b + self.b * doc_len / self.avgdl) + tf)
                score += (self.idf.get(q) or 0) * np.where(tf > 0, bagian, 0.0)
            return score

    return _B(token, k1=k1, b=b, delta=delta)


class DenseRetriever:
    """Embedding kalimat. Bawaan: multilingual-e5, yang butuh awalan 'query: ' dan 'passage: '.
    Model lain (mis. BAAI/bge-m3) dipakai tanpa awalan: awalan_query="" dan awalan_passage=""."""

    def __init__(self, model_name: str = "intfloat/multilingual-e5-small", cache: Path | None = None,
                 max_seq_length: int = 256, prep_query=None, awalan_query: str = "query: ",
                 awalan_passage: str = "passage: "):
        import torch
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name, device="cuda" if torch.cuda.is_available() else "cpu")
        self.model.max_seq_length = max_seq_length
        self.cache = Path(cache) if cache else None
        self.prep_query = prep_query or (lambda q: q)
        self.awalan_query, self.awalan_passage = awalan_query, awalan_passage

    def fit(self, dokumen: list[str], batch_size: int = 64):
        # Nama file cache memuat hash isi dokumen, jadi cache lama tidak terpakai kalau data berubah
        path = None
        if self.cache:
            h = hashlib.md5("\n".join(dokumen).encode("utf-8")).hexdigest()[:10]
            path = self.cache.with_name(f"{self.cache.stem}_{h}.npy")
            if path.exists():
                self.E = np.load(path)
                return self
        self.E = self.model.encode([f"{self.awalan_passage}{d}" for d in dokumen], batch_size=batch_size,
                                   normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self.E)
        return self

    def search(self, query: str, k: int = 10):
        q = self.model.encode([f"{self.awalan_query}{self.prep_query(query)}"], normalize_embeddings=True)[0]
        return _top(self.E @ q, k)


class WeightedFusion:
    """Gabungan skor berbobot (convex combination; Bruch et al., 2023):
        skor(d) = alpha * skor_1_norm(d) + (1 - alpha) * skor_2_norm(d)
    Skor tiap retriever dinormalisasi min-max di antara kandidat teratasnya untuk pertanyaan itu; dokumen yang tidak
    masuk daftar salah satu retriever mendapat 0 dari retriever tersebut."""

    def __init__(self, retrievers: list, alpha: float = 0.5, kedalaman: int = 100):
        assert len(retrievers) == 2
        self.retrievers, self.alpha, self.kedalaman = retrievers, alpha, kedalaman

    def search(self, query: str, k: int = 10):
        gabung: dict[int, float] = {}
        for bobot, r in zip((self.alpha, 1 - self.alpha), self.retrievers):
            hasil = r.search(query, self.kedalaman)
            if not hasil:
                continue
            smin, smax = min(s for _, s in hasil), max(s for _, s in hasil)
            for idx, s in hasil:
                norm = (s - smin) / (smax - smin) if smax > smin else 1.0
                gabung[idx] = gabung.get(idx, 0.0) + bobot * norm
        return sorted(gabung.items(), key=lambda x: -x[1])[:k]


class RRFRetriever:
    """Reciprocal Rank Fusion: skor(d) = sum 1 / (c + peringkat_d) dari beberapa retriever."""

    def __init__(self, retrievers: list, c: int = 60, kedalaman: int = 100):
        self.retrievers, self.c, self.kedalaman = retrievers, c, kedalaman

    def search(self, query: str, k: int = 10):
        skor: dict[int, float] = {}
        for r in self.retrievers:
            for rank, (idx, _) in enumerate(r.search(query, self.kedalaman), start=1):
                skor[idx] = skor.get(idx, 0.0) + 1.0 / (self.c + rank)
        return sorted(skor.items(), key=lambda x: -x[1])[:k]


def _top(skor: np.ndarray, k: int):
    k = min(k, len(skor))
    idx = np.argpartition(-skor, k - 1)[:k]
    idx = idx[np.argsort(-skor[idx])]
    return [(int(i), float(skor[i])) for i in idx]
