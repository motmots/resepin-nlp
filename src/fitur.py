"""Fitur resep yang dihitung dari teks (Tugas 4): kategori, skor pedas, metode, alat, kesulitan."""
from __future__ import annotations

import re

from .normalisasi import normalisasi, pecah_baris

KATEGORI = {
    "Ayam": r"\bayam\b",
    "Sapi": r"\bsapi\b|\bdaging\b|\bbeef\b",
    "Kambing": r"\bkambing\b|\bmutton\b",
    "Telur": r"\btelur\b|\btelor\b",
    "Tahu": r"\btahu\b",
    "Tempe": r"\btempe\b",
    "Ikan": r"\bikan\b|\blele\b|\bnila\b|\bbandeng\b|\btongkol\b|\btuna\b|\bgurame\b|\bpatin\b|\bkakap\b|\bsalmon\b",
    "Udang & seafood": r"\budang\b|\bcumi\b|\bkerang\b|\bkepiting\b|\bseafood\b",
}


def kategori(judul: str) -> list[str]:
    j = judul.lower()
    return [k for k, pola in KATEGORI.items() if re.search(pola, j)]


# ---------------------------------------------------------------- pedas
CABAI = {"cabai rawit", "cabai merah", "cabai hijau"}
CABAI_LAIN = {"cabai bubuk", "saus sambal"}  # pedas, tetapi jumlahnya tidak dihitung per buah


def _angka_pertama(baris: str) -> float | None:
    m = re.search(r"(\d+)\s*/\s*(\d+)|(\d+(?:[.,]\d+)?)(?:\s*-\s*(\d+))?", baris)
    if not m:
        return None
    if m.group(1):
        return int(m.group(1)) / int(m.group(2))
    nilai = float(m.group(3).replace(",", "."))
    return float(m.group(4)) if m.group(4) else nilai  # rentang "10-15" -> ambil batas atas


def jumlah_cabai(bahan_list: list[str]) -> float:
    """Perkiraan jumlah buah cabai. Baris cabai tanpa angka ('cabe secukupnya') dihitung 5."""
    total = 0.0
    for baris in bahan_list:
        nama = {normalisasi(n) for n in pecah_baris(baris)}
        if nama & CABAI:
            angka = _angka_pertama(baris)
            if angka is None or re.search(r"\b(gr|gram|ons|kg)\b", baris.lower()):
                angka = 5  # tanpa takaran atau dalam gram: anggap sedang
            total += angka
        elif nama & CABAI_LAIN:
            total += 3
    return total


def skor_pedas(bahan_list: list[str]) -> int:
    """0 = tidak pedas, 1 = sedikit (<=5 cabai), 2 = sedang (<=15), 3 = pedas (>15)."""
    n = jumlah_cabai(bahan_list)
    if n == 0:
        return 0
    if n <= 5:
        return 1
    if n <= 15:
        return 2
    return 3


# ---------------------------------------------------------------- metode dan alat
METODE = {
    "goreng": r"\b(goreng|menggoreng|digoreng)\b",
    "tumis": r"\b(tumis|menumis|ditumis|oseng)\b",
    "rebus": r"\b(rebus|merebus|direbus|didihkan)\b",
    "kukus": r"\b(kukus|mengukus|dikukus)\b",
    "bakar": r"\b(bakar|membakar|dibakar|panggang|memanggang|dipanggang|grill|teflon)\b",
    "ungkep": r"\b(ungkep|diungkep|bacem)\b",
}
ALAT = {
    "oven": r"\b(oven|microwave)\b",
    "kukusan": r"\b(kukus|kukusan|dandang|steamer)\b",
    "presto": r"\b(presto)\b",
    "blender": r"\b(blender|diblender|blend|chopper)\b",
    "ulekan": r"\b(ulek|uleg|ulekan|cobek)\b",
}


def metode(langkah: str) -> list[str]:
    t = langkah.lower()
    return [k for k, pola in METODE.items() if re.search(pola, t)]


def alat(langkah: str) -> list[str]:
    t = langkah.lower()
    return [k for k, pola in ALAT.items() if re.search(pola, t)]


def kesulitan(n_bahan: int, n_langkah: int) -> str:
    """Aturan sederhana dari jumlah bahan dan langkah (median data: 12 bahan, 5 langkah)."""
    if n_bahan <= 8 and n_langkah <= 4:
        return "mudah"
    if n_bahan >= 16 or n_langkah >= 9:
        return "sulit"
    return "sedang"
