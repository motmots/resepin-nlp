"""Seberapa penting sebuah bahan di sebuah resep, diukur dari resep sejenis.

    frekuensi = jumlah resep sejenis yang memakai bahan itu / jumlah semua resep sejenis

Resep sejenis = resep yang judulnya memuat kata yang sama. Kalau terlalu sedikit (< MIN_SEJENIS), kata judul dibuang
satu per satu. Nama masakan (lodeh, semur, opor) dipertahankan paling akhir, karena itu yang menentukan bahan khasnya:
"Sayur lombok (lodeh tempe)" harus dibandingkan dengan lodeh, bukan dengan semua masakan tempe + cabai.

Batas frekuensi "penting" BELUM ditentukan di sini; dipilih dari penilaian manusia (scripts/hitung_batas.py).
"""
from __future__ import annotations

import re
from collections import Counter

from . import dialog
from .normalisasi import ekstrak_bahan

# Kata umum yang oleh kamus dipetakan ke satu jenis ("kecap" -> kecap manis). Untuk bahan yang DIHINDARI,
# kata umum berarti semua jenisnya: "gak pake kecap" = tanpa kecap manis, kecap asin, kecap ikan, ...
UMUM = {"cabai": "cabai merah", "kecap": "kecap manis", "gula": "gula pasir", "minyak": "minyak goreng",
        "sawi": "sawi hijau", "daging": "daging sapi", "sapi": "daging sapi", "kambing": "daging kambing"}

MIN_SEJENIS = 15
# Kata judul yang bukan nama masakan maupun bahan, jadi dibuang paling awal
SIFAT = {"pedas", "pedes", "manis", "asam", "asem", "gurih", "segar", "kering", "basah", "lezat", "nikmat", "sehat",
         "cepat", "ekonomis", "murah", "jumbo", "mini", "ibu", "mama", "bunda", "bumil", "anak", "diet", "debm", "mpasi",
         "tanpa", "untuk", "dari", "pakai", "isi", "campur", "merah", "putih", "hijau", "kuning", "hitam", "ungu",
         "khas", "jawa", "padang", "bali", "sunda", "betawi", "madura", "solo", "kampung", "lembut", "empuk", "krispi",
         "crispy", "renyah", "creamy", "saus", "minyak", "air", "fillet", "filet", "giling", "potong", "bawang"}

# Kata yang tidak memberi tahu jenis masakannya, selalu diabaikan
_ABAIKAN = {"tidak", "sederhana", "empuk", "with", "and", "style", "homemade", "arab", "salted", "mushroom", "asap",
            "resto", "seadanya", "bahan", "simpel", "simple", "mudah", "enak", "yummy", "spesial", "versi", "resepku",
            "recook", "lembut", "cepat", "murah", "ekonomis", "sehat", "lezat", "nikmat", "ibu", "mama", "bunda"}


class Kepentingan:
    """bot: src.chatbot.Chatbot (dipakai datanya saja)."""

    def __init__(self, bot):
        self.bot = bot
        # tagar (#kitaberbagi, #ketopad) bukan nama masakan
        self.kata = {i: dialog._kata_judul(re.sub(r"#\S+", " ", str(j)))
                     for i, j in zip(bot.resep["id"], bot.resep["judul"])}
        self.df = Counter(w for k in self.kata.values() for w in k)
        self.indeks: dict[str, set[int]] = {}
        for i, k in self.kata.items():
            for w in k:
                self.indeks.setdefault(w, set()).add(i)
        bagian = Counter(w for lst in bot.bahan_norm.values() for b in set(lst) for w in b.split())
        self._kata_bahan = {w for w, n in bagian.items() if n >= 30}

    def _jenis(self, w: str) -> str:
        if w in SIFAT:
            return "sifat"
        return "bahan" if ekstrak_bahan(w)[0] or w in self._kata_bahan and w not in _MASAKAN else "masakan"

    def _ids(self, kata: list[str]) -> set[int]:
        return set.intersection(*(self.indeks[w] for w in kata)) if kata else set()

    def sejenis(self, rid: int) -> tuple[list[str], set[int]]:
        """(kata yang dipakai, id resep sejenis). Kosong kalau tidak ada pembanding yang cukup."""
        kata = [w for w in self.kata[rid] if self.df[w] >= MIN_SEJENIS and w not in _ABAIKAN]
        grup = {j: sorted((w for w in kata if self._jenis(w) == j), key=lambda w: (self.df[w], w))
                for j in ("sifat", "bahan", "masakan")}
        # urutan membuang: sifat, bahan paling jarang (sisakan satu), nama masakan paling umum (sisakan satu), bahan terakhir
        khas = sorted(grup["masakan"], key=lambda w: (w not in _METODE_UMUM, -self.df[w], w))
        buang = grup["sifat"] + grup["bahan"][:-1] + khas[:-1]
        if set(grup["masakan"]) - _METODE_UMUM:
            buang += grup["bahan"][-1:]
        sisa = list(kata)
        for w in [None, *buang]:
            if w is not None:
                sisa.remove(w)
            ids = self._ids(sisa)
            # satu kata hanya boleh kalau itu nama masakan khas ("lodeh"), bukan bahan atau cara masak ("udang", "rebus")
            cukup_khas = len(sisa) >= 2 or (sisa and self._jenis(sisa[0]) == "masakan" and sisa[0] not in _METODE_UMUM)
            if cukup_khas and len(ids) >= MIN_SEJENIS:
                return sorted(sisa), ids
        return [], set()

    def frekuensi(self, rid: int, bahan: str) -> tuple[float | None, int, list[str]]:
        """(frekuensi, jumlah resep sejenis, kata pembanding)."""
        kata, ids = self.sejenis(rid)
        if not ids:
            return None, 0, []
        if bahan in UMUM:  # "cabai": cabai rawit, cabai merah, ... semuanya dihitung
            return sum(any(bahan in x.split() for x in self.bot.bahan_norm[i]) for i in ids) / len(ids), len(ids), kata
        return sum(bahan in self.bot.bahan_norm[i] for i in ids) / len(ids), len(ids), kata

    def di_judul(self, rid: int, bahan: str) -> bool:
        judul = str(self.bot.resep.at[rid, "judul"])
        kata = self.kata[rid]
        return bahan in ekstrak_bahan(judul)[0] or bool(dialog._ejaan(bahan.split()) <= kata) \
            or bool(set(bahan.split()) & kata & {"ayam", "sapi", "kambing", "ikan", "udang", "tahu", "tempe", "telur"})


_MASAKAN = {"goreng", "tumis", "oseng", "semur", "sup", "soto", "rendang", "gulai", "opor", "sambal", "pepes", "bakar",
            "rebus", "kukus", "kuah", "cah", "capcay", "balado", "sayur", "nasi", "mie", "bakso", "sate", "lodeh",
            "tongseng", "kare", "rica", "orek", "dadar", "ceplok", "gulung", "perkedel", "bakwan", "rawon", "asem"}
# Cara masak yang terlalu umum untuk berdiri sendiri sebagai pembanding
_METODE_UMUM = {"goreng", "tumis", "oseng", "rebus", "bakar", "kukus", "panggang", "kuah", "sayur", "suwir", "cooker",
                "with", "rice", "masak", "olahan", "bola", "wings", "chicken", "beef", "soup", "egg", "menu", "bekal"}
