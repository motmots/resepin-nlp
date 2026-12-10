"""Pemahaman pesan pengguna: intent, preferensi, dan rujukan ke resep sebelumnya (rancangan bagian 3.3)."""
from __future__ import annotations

import re

from .normalisasi import _token, ekstrak_bahan

DI_LUAR_CAKUPAN, TANYA_LANJUT, LAINNYA, CARI_RESEP, UMUM = (
    "DI_LUAR_CAKUPAN", "TANYA_LANJUT", "LAINNYA", "CARI_RESEP", "UMUM")

POLA_LUAR = r"\b(kalori|gizi|nutrisi|diet|diabetes|kolesterol|darah tinggi|asam urat|hamil|menyusui|protein)\b"
POLA_LANJUT = (r"\b(caranya|cara masak\w*|cara bikin\w*|cara buat\w*|langkah\w*|pengganti|diganti|ganti|"
               r"berapa lama|bikinnya|masaknya|buatnya|resepnya|bahannya|takaran\w*)\b")
POLA_LAINNYA = r"\b(yang lain|lainnya|ada lagi|selain itu|opsi lain|pilihan lain)\b"
URUTAN = {"pertama": 0, "kesatu": 0, "satu": 0, "kedua": 1, "dua": 1, "ketiga": 2, "tiga": 2,
          "keempat": 3, "empat": 3, "kelima": 4, "lima": 4, "keenam": 5, "enam": 5, "ketujuh": 6, "tujuh": 6,
          "kedelapan": 7, "delapan": 7, "kesembilan": 8, "sembilan": 8, "kesepuluh": 9, "sepuluh": 9, "terakhir": -1}


def _teks(teks: str) -> str:
    return " ".join(_token(teks))  # huruf kecil + slang (gak -> tidak)


def nomor_rujukan(teks: str) -> int | None:
    """'yang kedua', 'nomor 2', 'resep 3', '#2' -> indeks 0-based; None kalau tidak ada."""
    t = teks.lower()
    m = re.search(r"\b(?:nomor|no|resep|yang|#)\s*(\d{1,2})\b(?!\s*(?:menit|jam|ide|resep|menu|bahan))", t)
    if m:
        return int(m.group(1)) - 1
    m = re.search(r"\b(?:yang|resep|nomor)\s+(" + "|".join(URUTAN) + r")\b", t)
    return URUTAN[m.group(1)] if m else None


def deteksi_intent(teks: str, ada_resep_terakhir: bool) -> str:
    t = _teks(teks)
    if re.search(POLA_LUAR, t):
        return DI_LUAR_CAKUPAN
    if ada_resep_terakhir and (nomor_rujukan(teks) is not None or re.search(POLA_LANJUT, t)):
        return TANYA_LANJUT
    if ada_resep_terakhir and re.search(POLA_LAINNYA, t):
        return LAINNYA
    if ekstrak_bahan(teks)[0]:
        return CARI_RESEP
    return UMUM


def preferensi(teks: str) -> dict:
    t = _teks(teks)
    pref = {"pedas_maks": None, "suka_pedas": False, "tanpa_alat": [], "mudah": False, "terbatas": False}
    if re.search(r"\b(tidak (suka |mau |bisa makan )?(pedas|pedes)|jangan (pedas|pedes)|anak kecil|anak anak)\b", t):
        pref["pedas_maks"] = 1
    elif re.search(r"\b(pedas|pedes)\b", t):
        pref["suka_pedas"] = True
    for alat, pola in [("oven", r"oven"), ("kukusan", r"kukus\w*"), ("blender", r"blender")]:
        if re.search(rf"\b(tidak punya|tanpa|tidak ada|tidak pakai) {pola}\b", t):
            pref["tanpa_alat"].append(alat)
    if re.search(r"\b(simpel|simple|gampang|mudah|cepat|praktis|sederhana)\b", t):
        pref["mudah"] = True
    # "cuma punya tempe", "tinggal telur doang": pengguna tidak bisa menambah bahan lain,
    # jadi resep yang bahannya sudah lengkap harus diprioritaskan (dipakai di prompt.rerank).
    # "tinggal di ..." (bertempat tinggal) tidak dihitung.
    if re.search(r"\b(cuma|cuman|hanya|doang|tinggal(?! di\b)|seadanya)\b", t):
        pref["terbatas"] = True
    return pref


def teks_preferensi(pref: dict) -> str:
    bagian = []
    if pref["pedas_maks"] is not None:
        bagian.append("tidak pedas")
    if pref["suka_pedas"]:
        bagian.append("suka pedas")
    bagian += [f"tanpa {a}" for a in pref["tanpa_alat"]]
    if pref["mudah"]:
        bagian.append("yang mudah")
    if pref.get("terbatas"):
        bagian.append("hanya punya bahan yang disebut, dahulukan resep yang tidak kurang bahan")
    return ", ".join(bagian)


def saring_preferensi(ids: list[int], fitur, pref: dict, minimal: int = 3) -> list[int]:
    """fitur: DataFrame berindeks id (kolom skor_pedas, alat, kesulitan).
    Filter 'keras' (pedas, alat) selalu dipakai; filter 'lunak' (mudah, suka pedas) hanya kalau sisa >= minimal."""
    hasil = list(ids)
    if pref["pedas_maks"] is not None:
        hasil = [i for i in hasil if fitur.at[i, "skor_pedas"] <= pref["pedas_maks"]]
    for a in pref["tanpa_alat"]:
        hasil = [i for i in hasil if a not in str(fitur.at[i, "alat"])]
    for kondisi in (lambda i: fitur.at[i, "kesulitan"] == "mudah" if pref["mudah"] else True,
                    lambda i: fitur.at[i, "skor_pedas"] >= 2 if pref["suka_pedas"] else True):
        sempit = [i for i in hasil if kondisi(i)]
        if len(sempit) >= minimal:
            hasil = sempit
    return hasil


# ---------------------------------------------------------------- percakapan lanjutan
# Kalimat yang jelas meminta rekomendasi baru ("masak apa", "ada ide")
POLA_PERTANYAAN_BARU = (r"\b(masak apa|bikin apa|buat apa|dimasak apa|dibikin apa|dibuat apa|jadi apa|ada ide|"
                        r"ide masak|resep apa|rekomendasi\w*|enaknya)\b")
# Pertanyaan "apakah bisa ..." tentang resep yang sedang dibahas
POLA_TANYA_BISA = r"\b(bisa|boleh|bisakah|apakah|gimana kalau|bagaimana kalau|tetap enak|masih bisa|wajib|harus)\b"
# Pengguna menambah bahan ke daftar sebelumnya ("eh sekarang aku ada bawang bombay")
POLA_TAMBAH = r"\b(juga|tambah\w*|sekarang|skrg|sekarang aku|ternyata|masih ada|baru ada|eh)\b"
_STOP_JUDUL = {"ala", "eat", "clean", "resep", "simple", "simpel", "enak", "the", "dan", "dengan", "yang", "praktis",
               "mudah", "rumahan", "spesial", "special", "super", "kitaberbagi", "bumbu"}


# Ejaan yang dianggap sama saat mencocokkan nama resep ("telur ceplok" = "Telor Ceplok")
EJAAN = {"telor": "telur", "cabe": "cabai", "lombok": "cabai", "sambel": "sambal", "capcai": "capcay", "sop": "sup",
         "kwetiaw": "kwetiau", "trasi": "terasi", "toge": "tauge", "taoge": "tauge", "santen": "santan",
         "bergedel": "perkedel", "omelette": "omelet", "kari": "kare", "petai": "pete", "ijo": "hijau",
         "saos": "saus"}
# Kata pengantar kalau pengguna hanya menyebut nama resep ("coba telur ceplok", "yang telur ceplok aja")
_PENGANTAR = {"coba", "mau", "aku", "saya", "pengen", "ingin", "pilih", "yang", "saja", "dong", "deh", "ya", "nih",
              "masak", "bikin", "buat", "resep", "resepnya", "itu", "kalau", "lihat", "liat", "kasih", "boleh", "oke"}


def _ejaan(kata) -> set[str]:
    return {EJAAN.get(w, w) for w in kata}


def _kata_judul(judul: str) -> set[str]:
    return _ejaan(w for w in _token(judul) if len(w) > 2 and w not in _STOP_JUDUL)


def sebut_nama(teks: str, judul: str) -> bool:
    """Pesan hanya berisi nama resep + kata pengantar ("coba telur ceplok aja")."""
    sisa = _ejaan(w for w in _token(teks) if w not in _PENGANTAR)
    return bool(sisa) and sisa <= _ejaan(_token(judul))


def rujukan_judul(teks: str, kandidat: list[tuple[int, str]]) -> int | None:
    """Cari resep yang disebut namanya di pesan, mis. 'oseng tempe bawang bombay' -> id resep itu.

    kandidat: [(id, judul)] urut dari yang paling baru dibahas. Butuh minimal 2 kata judul yang cocok
    dan minimal 60% kata judul disebut.
    """
    kata = _ejaan(_token(teks))
    terbaik, skor_terbaik = None, 0.0
    for rid, judul in kandidat:
        kj = _kata_judul(judul)
        cocok = len(kj & kata)
        skor = cocok / len(kj) if kj else 0
        if cocok >= 2 and skor >= 0.6 and skor > skor_terbaik:
            terbaik, skor_terbaik = rid, skor
    return terbaik


# ---------------------------------------------------------------- jenis permintaan
# Kesehatan / obat: di luar cakupan (sesuai batasan masalah)
POLA_KESEHATAN = (r"\b(obat|sakit|flu|demam|batuk|pilek|dokter|penyakit|sembuh|kalori|gizi|nutrisi|diet|diabetes|"
                  r"kolesterol|darah tinggi|asam urat|hamil|menyusui|protein|vitamin|alergi obat)\b")
# Kata yang menandakan pesan masih seputar masak-memasak
# (kata umum seperti "ganti", "buat", "cara" sengaja tidak dimasukkan: "ganti motor" bukan soal masak)
POLA_MASAK = (r"\b(masak\w*|resep\w*|menu|goreng\w*|rebus\w*|tumis\w*|kukus\w*|panggang|bakar|bumbu\w*|"
              r"dapur|makan\w*|lauk|sayur\w*|sambal|kuah|takaran|sendok|secukupnya|langkah\w*|ide masak|"
              r"bahan\w*|enak\w*|matang|empuk|awet|basi|marinasi|ungkep|oseng|camilan|cemilan|sarapan|amis|prengus)\b")
# Pertanyaan tips/pengetahuan yang kebetulan menyebut bahan ("kenapa santan pecah?"), bukan minta resep
POLA_TANYA_UMUM = (r"\b(kenapa|mengapa|kok|bedanya|beda|perbedaan|berapa lama|berapa menit|tahan berapa|"
                   r"awet berapa)\b")
_POLA_TIPS = (r"\b(tips|trik)\b|\b(biar|supaya|agar)\b.*\b(gimana|bagaimana|caranya)\b|"
              r"\b(gimana|bagaimana|caranya|cara)\b.*\b(biar|supaya|agar)\b|"
              r"\bcara (ngilangin|menghilangkan|hilangin|bersihin|membersihkan|nyuci|mencuci|milih|memilih)\b")
# Pertanyaan tentang isi resep, walaupun ada kata "resep" ("resep nomor 1 menteganya bisa diganti apa?")
POLA_TANYA_ISI = r"\b(ganti\w*|diganti\w*|pengganti\w*|kenapa|mengapa|harus|wajib|boleh (tidak|diganti|tanpa))\b"
_SAMBUNG = r"[,+&]|\b(?:dan|sama|dengan|plus)\b"
_METODE = (r"\b(tumis|goreng|oseng|semur|sup|sop|soto|rendang|gulai|opor|sambal|pepes|bakar|rebus|kukus|kuah|cah|"
           r"capcay|balado|sayur|nasi|mie|bakso|sate|cara \w+)\b")
_MAKANAN = (r"\b(ikan|daging|adonan|gorengan|masakan|kue|roti|mie|nasi|sayur|rendang|semur|soto|sop|sup|gulai|opor|"
            r"sambal|pepes|bakso|sate|balado|capcay|rempeyek|perkedel|bumbu)\b")
MURAH = re.compile(r"\b(murah|hemat|irit|ekonomis|akhir bulan|tanggal tua|bokek)\b")
CEPAT = re.compile(r"\b(cepat|cepet|cpt|praktis|simpel|simple|gampang|mudah|sebentar)\b")
POLA_SAPA = r"^(halo|hai|hi|hello|hey|pagi|siang|sore|malam|selamat \w+|assalamualaikum|permisi)\b"
POLA_TERIMA_KASIH = r"\b(terima kasih|makasih|thanks|thank you|thx|mantap|oke makasih)\b"
# Pengguna menyebut nama masakan ("mau masak ayam goreng mentega", "resep rendang")
POLA_NAMA_MASAKAN = (r"\b(resep|resepnya|mau masak|mau bikin|mau buat|pengen masak|pengen bikin|pengen makan|"
                     r"ingin masak|ingin bikin|cara masak|cara bikin|cara buat|cara membuat|gimana bikin)\b")
# Pengguna menyebut bahan yang DIA PUNYA ("aku punya tempe", "di kulkas ada ayam", "tinggal telur")
POLA_PUNYA = (r"\b(punya|tinggal|cuma|cuman|hanya|sisa|stok|di kulkas|di rumah|doang|(?<!tidak )pakai|bahannya|dari bahan)\b|"
              r"(?<!tidak )\bada\b(?! (resep\w*|ide|menu|yang|lagi|tidak|gak|ga|nggak|pilihan))")
# Minta rekomendasi lagi ("kasih ide lagi", "ada lagi?", "yang lain")
POLA_LAGI = (r"\b(yang lain|lainnya|ada lagi|selain itu|opsi lain|pilihan lain|lagi dong|kasih lagi|"
             r"(ide|resep|menu|pilihan|opsi|rekomendasi) lagi|lagi (ide|resep|menu)|ganti (resep|menu|ide)|"
             r"(ide|resep|menu|masakan|pilihan|opsi|rekomendasi)(nya)? (yang )?(lain|lainnya|berbeda|beda|baru)|"
             r"(kasih|minta|tambah|mau|coba) (\w+ )?lagi|^lagi( dong| ya)?$)\b")
_ANGKA = {"satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7, "delapan": 8,
          "sembilan": 9, "sepuluh": 10}


def jumlah_diminta(teks: str, maks: int = 10) -> int | None:
    """'kasih aku 5 ide menu' -> 5, 'tiga resep' -> 3."""
    t = teks.lower()
    m = re.search(r"\b(\d{1,2})\s*(ide|resep|menu|pilihan|macam|masakan|rekomendasi|opsi|lagi)\b", t)
    if m:
        return max(1, min(int(m.group(1)), maks))
    m = re.search(r"\b(" + "|".join(_ANGKA) + r")\s*(ide|resep|menu|pilihan|macam|masakan|rekomendasi|opsi|lagi)\b", t)
    return min(_ANGKA[m.group(1)], maks) if m else None


def tanya_umum(teks: str) -> bool:
    """True untuk pertanyaan tips ("biar daging cepat empuk gimana?"), False untuk minta resep."""
    t = _teks(teks)
    if re.search(POLA_PERTANYAAN_BARU, t) or jumlah_diminta(teks):
        return False
    if re.search(POLA_TANYA_UMUM, t):
        return True
    return bool(re.search(_POLA_TIPS, t) and not re.search(POLA_PUNYA, t) and not re.search(POLA_NAMA_MASAKAN, t))


def tanpa_akhiran(teks: str) -> str:
    """'santannya' -> 'santan', 'rendangku' -> 'rendang'."""
    return re.sub(r"(?<=\w{3})(nya|ku)\b", "", _teks(teks))


def tanya_pengganti(teks: str) -> tuple[str, list[str]] | None:
    """'kecapnya bisa diganti apa?' -> ('kecap manis', []); 'mentega diganti margarin bisa?' -> ('mentega', ['margarin']).

    None kalau bukan pertanyaan bahan pengganti.
    """
    t = tanpa_akhiran(teks)
    m = re.search(r"\b(pengganti|diganti|ganti|digantikan|menggantikan)\b", t)
    if not m or re.search(r"\bganti (resep|menu|ide)\b", t):
        return None
    sebelum, sesudah = ekstrak_bahan(t[:m.start()]), ekstrak_bahan(t[m.end():])
    if m.group(1) == "pengganti":
        bahan = sesudah[0] + sesudah[1]
        return (bahan[0], []) if bahan else None
    if m.group(1) == "menggantikan":
        return (sesudah[0][0], sebelum[0][-1:]) if sesudah[0] else None
    bahan = sebelum[0] + sebelum[1]
    return (bahan[-1], sesudah[0][:2]) if bahan else None


def soal_makanan(teks: str) -> bool:
    """Ada nama bahan/masakan, termasuk yang berakhiran -nya/-ku ("santannya", "rendangku")."""
    polos = tanpa_akhiran(teks)
    return bool(re.search(_MAKANAN, polos) or any(ekstrak_bahan(polos)))


def menyebut_bahan(teks: str) -> bool:
    """'mau masak tahu dan teri' -> True (daftar bahan); 'mau masak ayam goreng mentega' -> False (nama masakan).

    Daftar bahan: dua bahan atau lebih yang dipisah koma/dan/sama/+ tanpa kata metode masak, atau "resep dari <bahan>".
    """
    t = _teks(teks)
    if re.search(r"\b(resep|menu|masakan|ide)\w* (dari|pakai|berbahan)\b", t) and ekstrak_bahan(teks)[0]:
        return True
    if re.search(_METODE, t):
        return False
    return sum(bool(ekstrak_bahan(b)[0]) for b in re.split(_SAMBUNG, teks.lower())) >= 2


def kata_masakan(teks: str) -> list[str]:
    """Kata-kata nama masakan dari kalimat, untuk dicocokkan dengan judul resep."""
    buang = {"aku", "saya", "mau", "masak", "bikin", "buat", "resep", "resepnya", "ada", "tidak", "tolong", "kasih",
             "dong", "ya", "nih", "pengen", "ingin", "cara", "membuat", "gimana", "yang", "enak", "apa", "minta", "coba", "cepat", "cepet", "murah", "hemat", "simpel",
             "simple", "gampang", "mudah", "praktis", "ide", "menu", "makanan", "masakan", "kira", "akhir", "bulan",
             "kalau", "kalo", "tapi", "apakah", "bisa", "boleh", "sih", "deh", "kok"}
    tokens = _token(teks)
    # "mau masak oseng tempe tapi ga pake saus tiram": bagian setelah negasi adalah bahan yang dihindari, bukan nama masakan
    for i, w in enumerate(tokens):
        if w in ("tanpa", "alergi", "kecuali") or (w == "tidak" and i + 1 < len(tokens)
                                                   and tokens[i + 1] in ("pakai", "ada", "punya", "usah", "mau", "suka")):
            tokens = tokens[:i]
            break
    return [w for w in tokens if w not in buang and len(w) > 2]
