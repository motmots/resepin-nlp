"""Daftar bahan pengganti bersumber (data/pengganti_bahan_cek.xlsx).

Hanya baris yang kolom "dicek (ya/tidak)" berisi "ya" yang dipakai chatbot. File dibaca ulang otomatis kalau berubah,
jadi baris yang baru diperiksa langsung aktif tanpa menyalakan ulang aplikasi (cukup simpan Excel-nya).
"""
from __future__ import annotations

import pandas as pd

from . import ROOT

FILE = ROOT / "data" / "pengganti_bahan_cek.xlsx"
GANTI, HILANG, JANGAN = "ganti", "boleh dihilangkan", "jangan diganti"
TANPA_TAKARAN = "tidak disebut sumber"
_cache: tuple[float | None, dict[str, list[dict]]] = (None, {})


def _muat() -> dict[str, list[dict]]:
    global _cache
    try:
        waktu = FILE.stat().st_mtime
        if waktu != _cache[0]:
            d = pd.read_excel(FILE, sheet_name="Pengganti").fillna("")
            d = d[d["dicek (ya/tidak)"].astype(str).str.strip().str.lower() == "ya"]
            isi: dict[str, list[dict]] = {}
            for r in d.to_dict("records"):
                isi.setdefault(str(r["bahan"]).strip(), []).append({k: str(v).strip() for k, v in r.items()})
            _cache = (waktu, isi)
    except Exception:  # file tidak ada atau sedang dikunci Excel: pakai isi terakhir yang berhasil dibaca
        pass
    return _cache[1]


def cari(bahan: str) -> list[dict]:
    return _muat().get(bahan, [])


def _nama_sumber(r: dict) -> str:
    nama = r["sumber"].split(",")[0].split("(")[0].strip()
    return f"[{nama}]({r['url']})"


def _takaran(r: dict) -> str:
    t = r["takaran"]
    return "takaran tidak disebut sumber, mulai dari sedikit" if t in ("", TANPA_TAKARAN) else t


def _catatan(r: dict) -> str:
    """Catatan yang berguna untuk pengguna (catatan tentang sumbernya hanya untuk pemeriksa)."""
    return "" if r["catatan"].lower().startswith("sumber") else r["catatan"]


def jawaban(bahan: str, punya: list[str] = ()) -> str | None:
    """Teks pengganti untuk satu bahan, atau None kalau tidak ada di daftar yang sudah dicek.

    punya: pengganti yang disebut pengguna ("adanya margarin"). Kalau tidak ada di daftar, hasilnya None (LLM yang jawab).
    """
    baris = cari(bahan)
    if not baris:
        return None
    # kalau satu sumber melarang dan sumber lain membolehkan bahan yang sama, ikuti yang melarang
    dilarang = {r["pengganti"].lower() for r in baris if r["jenis"] == JANGAN and r["pengganti"]}
    ganti = [r for r in baris if r["jenis"] == GANTI and r["pengganti"].lower() not in dilarang]
    if punya:
        cocok = [r for r in ganti if any(x in r["pengganti"].lower() for x in punya)]
        if not cocok:
            return None
        r = cocok[0]
        return f"Bisa, {bahan} diganti **{r['pengganti']}** ({_takaran(r)}). Sumber: {_nama_sumber(r)}." + (
            f" _{_catatan(r)}_" if _catatan(r) else "")
    teks = []
    for r in baris:
        if r["jenis"] == HILANG:
            teks.append(f"{bahan.capitalize()} boleh dihilangkan. Sumber: {_nama_sumber(r)}.")
        elif r["jenis"] == JANGAN:
            teks.append((f"{bahan.capitalize()} sebaiknya tidak diganti {r['pengganti']}." if r["pengganti"]
                         else f"{bahan.capitalize()} tidak ada penggantinya.") + f" Sumber: {_nama_sumber(r)}.")
    if ganti:
        teks.append(f"Pengganti {bahan}:\n" + "\n".join(
            f"- **{r['pengganti']}** ({_takaran(r)})" + (f", {_catatan(r)}" if _catatan(r) else "")
            + f". Sumber: {_nama_sumber(r)}" for r in ganti))
    return "\n\n".join(teks)
