"""Peran bahan di dalam resep: utama, pelengkap, atau opsional.

Dipakai chatbot untuk mengelompokkan rekomendasi (sejalan dengan relevansi bertingkat di data uji):
  UTAMA (2)     : bahan ikut dimasak sebagai bagian masakan
  PELENGKAP (1) : bahan hanya pelengkap yang dimakan bersama (di bagian "Pelengkap", "Sambal", "Cocolan")
  OPSIONAL (0)  : bahan boleh tidak dipakai ("opsional", "bila suka", "bisa skip") atau hanya hiasan/taburan

Aturan diambil dari kriteria yang dipakai saat menilai 94 resep bertanda di data uji.
"""
from __future__ import annotations

import re

from .normalisasi import is_subjudul, normalisasi, pecah_baris

UTAMA, PELENGKAP, OPSIONAL = 2, 1, 0
NAMA_PERAN = {UTAMA: "utama", PELENGKAP: "pelengkap", OPSIONAL: "opsional"}

# Kata di baris bahan atau di nama bagian yang membuat bahan dianggap opsional/hiasan
_OPSI = (r"opsional|optional|bila suka|jika suka|kalau suka|klo suka|bisa skip|boleh skip|di ?skip|"
         r"untuk taburan|utk taburan|taburan|tabur|hiasan|hias|garnish|topping|bila ada|jika ada|kalau ada")
OPSI = re.compile(rf"\b({_OPSI})\b", re.I)
# Nama bagian yang membuat isinya opsional/hiasan. "Topping" tidak termasuk (topping pizza adalah bagian
# masakan, dihitung pelengkap), dan bagian berawalan "bumbu" (mis. "Bumbu tabur") dianggap ikut dimasak.
BAGIAN_OPSI = re.compile(r"\b(taburan|tabur|hiasan|garnish|opsional|optional)\b", re.I)
BAGIAN_TOPPING = re.compile(r"\btopping\b", re.I)
# Bagian yang isinya pelengkap yang dimakan bersama. "Bumbu pelengkap" biasanya ikut dimasak, jadi dikecualikan.
BAGIAN_PELENGKAP = re.compile(r"\b(pelengkap|sambal|sambel|cocolan|lalapan|teman makan)\b", re.I)
BAGIAN_BUMBU = re.compile(r"\bbumbu\b", re.I)
# Kalimat langkah yang menjadikan bahan opsional, mis. "Bisa ditambahkan kecap dan sambal bila suka"
LANGKAH_OPSI = re.compile(r"\b(bila suka|jika suka|kalau suka|klo suka|opsional|optional|bila mau|kalau mau)\b", re.I)
LANGKAH_TAMBAH = re.compile(r"\b(tambah\w*|ditambah\w*|beri|diberi|tuang\w*)\b", re.I)


def _kata_kunci(nama: str) -> str:
    """Kata yang dipakai untuk mencari bahan di kalimat langkah: 'kecap manis' -> 'kecap'."""
    k = nama.split()[0]
    return {"cabai": "cab", "telur": "tel"}.get(k, k)


def peran_bahan(bahan: list[str], langkah: list[str] | None = None) -> dict[str, int]:
    """Kembalikan {nama_baku: peran} untuk satu resep.

    Kalau satu bahan muncul di beberapa baris, diambil peran tertinggi
    (mis. cabai di bumbu halus DAN di sambal -> utama).
    """
    peran: dict[str, int] = {}
    bagian = ""
    for baris in bahan:
        if is_subjudul(baris):
            bagian = baris.strip()
            continue
        bumbu = bool(BAGIAN_BUMBU.search(bagian))
        if OPSI.search(baris) or (BAGIAN_OPSI.search(bagian) and not bumbu):
            p = OPSIONAL
        elif (BAGIAN_PELENGKAP.search(bagian) or BAGIAN_TOPPING.search(bagian)) and not bumbu:
            p = PELENGKAP
        else:
            p = UTAMA
        for nama in pecah_baris(baris):
            b = normalisasi(nama)
            peran[b] = max(peran.get(b, OPSIONAL), p)

    # Bahan pelengkap yang di langkahnya ditulis "bila suka" -> opsional
    if langkah:
        kalimat_opsi = [k.lower() for k in langkah if LANGKAH_OPSI.search(k) and LANGKAH_TAMBAH.search(k)]
        for b, p in peran.items():
            if p == PELENGKAP and any(_kata_kunci(b) in k for k in kalimat_opsi):
                peran[b] = OPSIONAL
    return peran


def kelompok_resep(peran: dict[str, int], bahan_user: list[str]) -> tuple[int, list[str], list[str]]:
    """Kelompok resep terhadap bahan pengguna.

    Mengembalikan (kelompok, bahan_pelengkap, bahan_tidak_dipakai):
      2 = semua bahan pengguna dipakai sebagai bahan utama
      1 = semua dipakai, tetapi sebagian hanya pelengkap
      0 = ada bahan pengguna yang tidak dipakai (tidak ada di resep, atau hanya opsional/hiasan)
    """
    pelengkap = [b for b in bahan_user if peran.get(b) == PELENGKAP]
    tidak = [b for b in bahan_user if peran.get(b, OPSIONAL) == OPSIONAL]
    if not bahan_user or tidak:
        return 0, pelengkap, tidak
    return (1 if pelengkap else 2), pelengkap, tidak


def buat_peran(resep) -> "callable":
    """Fungsi id_resep -> {bahan: peran} dengan cache. resep: DataFrame berindeks id (kolom bahan, langkah)."""
    cache: dict[int, dict[str, int]] = {}

    def ambil(rid: int) -> dict[str, int]:
        if rid not in cache:
            r = resep.loc[rid]
            cache[rid] = peran_bahan(str(r["bahan"]).split(" | "), str(r["langkah"]).split(" | "))
        return cache[rid]

    return ambil
