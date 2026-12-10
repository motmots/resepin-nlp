"""Perbaikan salah ketik ringan pada pesan pengguna ("ayam cbe gram" -> "ayam cabe garam").

Hanya kata yang tidak pernah/sangat jarang muncul di data resep yang diperbaiki, dan hanya ke nama bahan atau kata judul
yang berjarak satu ketikan: satu huruf hilang ("cbe"), dua huruf tertukar, atau huruf dobel ("suwirr"). Huruf yang diganti
tidak dibetulkan, karena terlalu sering salah ("lemot" -> "lemon"). Kalau ada dua calon yang sama kuat, kata dibiarkan.
"""
from __future__ import annotations

import re
from collections import Counter

from .normalisasi import SLANG, muat_kamus

# Kata percakapan yang tidak ada di resep tetapi bukan salah ketik
_PERCAKAPAN = set("""aku gue gua saya kamu lu elo kak bang mas mbak bun halo hai hei hey dong deh sih nih ya yah kok kan lah loh lho
gimana gmn gmana bgmn bagaimana kenapa knp apa apaan apakah berapa brp kapan siapa mana pengen pengin pingin kepengen mau mo
punya pnya ada adanya gak ga nggak ngga enggak tdk tidak bukan belum blm udah sudah sdh lagi lg aja saja doang cuma cuman
hanya bisa bs boleh tolong tlg kasih ksh minta mnt coba ide resep rsp menu masak msk bikin buat bkn jadi jd enak enaknya
murah cepat cpt gampang mudah simpel pedes pedas alergi ganti diganti pengganti sama dan atau tapi tp kalau kalo klo buat utk
untuk dari dr yang yg ini itu nya dirumah rumah kulkas dapur hari besok bulan akhir uang duit laper lapar makan makanan
makasih thanks terima ok oke sip mantap motor mobil laptop obat sakit jamu lemot kopi susah lama baru bosen bosan""".split())


class Ejaan:
    def __init__(self, resep):
        hitung = Counter(re.findall(r"[a-z]+", " ".join((resep["judul"] + " " + resep["bahan"] + " " + resep["langkah"]).astype(str)).lower()))
        judul = Counter(w for j in resep["judul"] for w in set(re.findall(r"[a-z]+", str(j).lower())))
        kamus = {w for k in muat_kamus() for w in k.split() if len(w) > 2}
        self.sah = {w for w, n in hitung.items() if n >= 15} | kamus | set(SLANG) | _PERCAKAPAN
        # calon pembetulan: kata bahan/judul yang sering; bobotnya seberapa sering muncul
        self.calon = {w: hitung[w] for w in (kamus | {w for w, n in judul.items() if n >= 30}) if hitung[w] >= 100 and len(w) >= 4}

    @staticmethod
    def _sekitar(w: str) -> set[str]:
        h = "abcdefghijklmnopqrstuvwxyz"
        potong = [(w[:i], w[i:]) for i in range(len(w) + 1)]
        return ({a + b[1:] for a, b in potong if a and b and a[-1] == b[0]}
                | {a + b[1] + b[0] + b[2:] for a, b in potong if len(b) > 1} | {a + c + b for a, b in potong for c in h})

    def _betulkan(self, w: str) -> str:
        if len(w) < 3 or w in self.sah:
            return w
        c = sorted(((self.calon[x], x) for x in self._sekitar(w) if x in self.calon), reverse=True)
        if not c or (len(c) > 1 and c[0][0] < 3 * c[1][0]):
            return w
        return c[0][1]

    def perbaiki(self, teks: str) -> str:
        hasil = re.sub(r"[A-Za-z]+", lambda m: self._betulkan(m.group(0).lower()) if m.group(0).lower() not in self.sah else m.group(0), teks)
        # "cabe gram" / "lada gram": gram tanpa angka di belakang bumbu hampir pasti "garam"
        return re.sub(r"\b(cabe|cabai|lada|merica|bawang)( putih| merah| hitam)? gram\b", r"\1\2 garam", hasil, flags=re.I)
