"""Pembersihan dan normalisasi nama bahan (Tugas 1).

Logika pembersihan sama dengan notebooks/02_preprocessing.ipynb. Kalau aturan di sini diubah,
jalankan ulang notebook 02 supaya recipes_clean.csv ikut diperbarui.

Fungsi utama:
- pecah_baris(baris)        : satu baris bahan resep -> daftar nama bahan bersih
- normalisasi(nama)         : nama bahan bersih -> nama baku
- bahan_resep(bahan_list)   : semua baris bahan satu resep -> daftar nama baku
- normalisasi_teks(teks)    : kalimat bebas (pertanyaan pengguna) -> teks dengan nama bahan baku
- ekstrak_bahan(teks)       : kalimat pengguna -> (bahan dimiliki, bahan dihindari)
"""
from __future__ import annotations

import re
from functools import lru_cache

import pandas as pd

from . import ROOT
from .bahan_app import cari_tambahan

KAMUS_CSV = ROOT / "data" / "kamus_bahan.csv"

# Bahan yang dianggap selalu ada di dapur (tidak dihitung sebagai bahan inti)
BAHAN_POKOK = {"air", "garam", "gula pasir", "minyak goreng", "merica", "penyedap", "bawang merah", "bawang putih"}

# ---------------------------------------------------------------- subjudul
KATA_SUBJUDUL = {
    "halus", "iris", "cemplung", "tumis", "utama", "pelengkap", "kuah", "sambal", "marinasi",
    "rendaman", "rendam", "ulek", "uleg", "diulek", "dihaluskan", "dasar", "lainnya", "lain",
    "tambahan", "saus", "isian", "isi", "celup", "celupan", "taburan", "tabur", "pelapis", "bacem",
    "ungkep", "rebus", "cair", "kering", "basah", "adonan", "bahan", "bumbu", "oles", "olesan",
    "kuning", "merah", "putih", "geprek", "cincang", "rajang", "yg", "yang", "a", "b", "c", "i", "ii",
}
SUBJUDUL_TUNGGAL = {"pelengkap", "taburan", "topping", "isian", "pelapis", "kuah", "adonan",
                    "olesan", "marinasi", "sambal", "saus", "bumbu", "bahan"}


def is_subjudul(baris: str) -> bool:
    s = baris.lower().strip()
    if s.endswith(":"):
        return True
    if re.search(r"\d", s):
        return False
    kata = re.sub(r"[^a-z ]", " ", s).split()
    if not kata:
        return False
    if kata[0] in ("bahan", "bumbu") and len(kata) <= 4 and all(k in KATA_SUBJUDUL for k in kata[1:]):
        return True
    return len(kata) == 1 and kata[0] in SUBJUDUL_TUNGGAL


# ---------------------------------------------------------------- pembersihan
SATUAN = (
    r"(kg|gr|grm|gram|g|ons|ml|cc|liter|ltr|l|sdm|sdt|sdk|sendok makan|sendok teh|sendok|"
    r"bh|buah|siung|sg|btr|butir|btg|btang|batang|lb|lbr|lmbr|lembar|ruas jari|ibu jari|jari|jempol|ruas|cm|"
    r"ekor|ptg|potong|bks|bungkus|sachet|sct|saset|pcs|biji|bj|gelas|cup|mangkok|mangkuk|kotak|"
    r"kaleng|papan|ikat|genggam|iris|slice|keping|bonggol|tangkai|helai|piring|porsi|blok|pack|"
    r"uk|ukuran|kecil|sedang|besar|secukupnya|sckpnya|scukupnya|secukup|sckp|sedikit|sdkt|"
    r"sejumput|secubit|seujung|setengah|sepotong|sebuah|sebatang|selembar|seruas|beberapa|"
    r"kira kira|kurang lebih|optional|opsional|sesuai selera|selera|bila suka|jika suka|kalau suka)"
)
BUANG_AKHIR = (
    r"\b(iris|irisan|diiris|cincang|dicincang|haluskan|dihaluskan|potong|dipotong|geprek|digeprek|"
    r"keprek|memarkan|dimemarkan|parut|diparut|rebus|direbus|goreng|digoreng|kupas|dikupas|tipis|"
    r"halus|kasar|dadu|bulat|memanjang|serong|rajang|sobek|belah|korek|sisir|kocok|utk|untuk|yg|"
    r"yang|cuci|bersihkan|buang|sangrai|bakar|seduh|larutkan|campur|tiriskan|sisihkan|lalu|di|"
    r"segar|utuh|muda)\b.*$"
)
NON_BAHAN = {"bumbu", "bahan", "pelengkap", "taburan", "topping", "hijau", "merah", "putih",
             "kuning", "bagian", "tusuk sate", "tusuk gigi", "lidi", "plastik", "kertas roti",
             "aluminium foil", "alumunium foil"}
SPLIT_KHUSUS = {
    "gula garam": ["gula", "garam"], "garam gula": ["garam", "gula"],
    "garam merica": ["garam", "merica"], "merica garam": ["merica", "garam"],
    "garam lada": ["garam", "lada"], "lada garam": ["lada", "garam"],
}


def bersihkan_bagian(teks: str) -> str | None:
    s = re.sub(r"[\d½¼¾⅓⅔/.\-+=%]+", " ", teks)
    s = re.sub(rf"\b{SATUAN}\b", " ", s)
    s = re.sub(r"[^a-z ]", " ", s)
    s = re.sub(BUANG_AKHIR, " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) < 2 or s in NON_BAHAN:
        return None
    return s


def pecah_baris(baris: str) -> list[str]:
    s = baris.lower().strip()
    if len(s) < 2 or is_subjudul(s):
        return []
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\(.*$", " ", s)
    hasil = []
    for bagian in re.split(r",|\+|&|;| dan | atau ", s):
        nama = bersihkan_bagian(bagian)
        if nama:
            hasil.extend(SPLIT_KHUSUS.get(nama, [nama]))
    return hasil


# ---------------------------------------------------------------- kamus
GENERIK = {"air", "gula", "minyak", "kecap", "cabe", "cabai", "lombok", "daging", "sapi", "kambing", "asam", "asem",
           "kaldu", "salam", "telur", "tomat", "rawit", "sawi", "kara", "sagu", "kanji", "teri", "udang", "lada"}


@lru_cache(maxsize=1)
def muat_kamus() -> dict[str, str]:
    df = pd.read_csv(KAMUS_CSV)
    varian = df["varian"].astype(str).str.strip().str.lower()
    baku = df["baku"].astype(str).str.strip().str.lower()
    return dict(zip(varian, baku))


@lru_cache(maxsize=1)
def _kunci_awalan() -> list[str]:
    return sorted((k for k in muat_kamus() if k not in GENERIK), key=len, reverse=True)


@lru_cache(maxsize=None)
def normalisasi(nama: str) -> str:
    kamus = muat_kamus()
    if nama in kamus:
        return kamus[nama]
    for kunci in _kunci_awalan():
        if nama.startswith(kunci + " "):
            return kamus[kunci]
    return nama


def bahan_resep(bahan_list: list[str]) -> list[str]:
    hasil = []
    for baris in bahan_list:
        for nama in pecah_baris(baris):
            n = normalisasi(nama)
            if n not in hasil:
                hasil.append(n)
    return hasil


# ---------------------------------------------------------------- teks bebas (pertanyaan pengguna)
SLANG = {
    "gak": "tidak", "ga": "tidak", "gk": "tidak", "nggak": "tidak", "ngga": "tidak", "enggak": "tidak",
    "ndak": "tidak", "tdk": "tidak", "pake": "pakai", "sm": "sama", "yg": "yang", "dgn": "dengan",
    "bwg": "bawang", "bwng": "bawang", "udh": "sudah", "udah": "sudah", "aja": "saja", "kalo": "kalau",
    # gabungan yang sering diketik tanpa spasi
    "gaada": "tidak ada", "gada": "tidak ada", "gaada.": "tidak ada", "gapunya": "tidak punya",
    "gapake": "tidak pakai", "gapakai": "tidak pakai", "gamau": "tidak mau", "gasuka": "tidak suka",
    "engga": "tidak", "ngak": "tidak", "kaga": "tidak", "nda": "tidak", "gausah": "tidak usah",
}
NEGASI = ("tanpa", "tidak pakai", "tidak suka", "alergi", "selain", "jangan", "kecuali", "tidak mau", "tidak ada",
          "tidak punya", "tidak usah")


def _token(teks: str) -> list[str]:
    s = re.sub(r"[^a-z ]", " ", teks.lower())
    return [w for t in s.split() for w in SLANG.get(t, t).split()]


BUKAN_KOSAKATA = {"masak", "bumbu", "bahan", "secukupnya", "sesuai", "lainnya", "pelengkap", "ala", "dll",
                  "sisa", "enak", "aneka", "isi", "campur", "instan", "bubuk", "kering", "basah", "matang"}


@lru_cache(maxsize=1)
def muat_kosakata() -> frozenset[str]:
    """Nama bahan baku yang ada di data tetapi belum masuk kamus (mis. 'hati sapi', 'ikan salmon').

    Dipakai supaya pertanyaan pengguna tetap bisa dikenali walau bahannya belum ada di kamus.
    Diambil dari recipes_clean.csv: nama multi-kata yang muncul >= 5 kali, nama satu kata >= 20 kali.
    """
    path = ROOT / "data" / "processed" / "recipes_clean.csv"
    if not path.exists():
        return frozenset()
    from collections import Counter
    c = Counter(b for s in pd.read_csv(path, usecols=["bahan_norm"])["bahan_norm"].dropna()
                for b in s.split(" | "))
    return frozenset(n for n, f in c.items()
                     if n not in BUKAN_KOSAKATA and f >= (5 if " " in n else 20))


def _cocokkan(tokens: list[str], maks_ngram: int = 4, tambahan: bool = False):
    """Cari frasa terpanjang dari kiri ke kanan, di kamus dulu lalu di kosakata data.
    tambahan=True: kalau tidak ada, coba juga bahan yang jarang di data (bahan_app.TAMBAHAN).

    Menghasilkan (posisi, panjang, nama baku atau None).
    """
    kamus, kosakata = muat_kamus(), muat_kosakata()
    i = 0
    while i < len(tokens):
        for n in range(min(maks_ngram, len(tokens) - i), 0, -1):
            frasa = " ".join(tokens[i:i + n])
            if frasa in kamus or frasa in kosakata:
                yield i, n, kamus.get(frasa, frasa)
                i += n
                break
        else:
            lain = cari_tambahan(tokens, i) if tambahan else None
            n, baku = lain or (1, None)
            yield i, n, baku
            i += n


def normalisasi_teks(teks: str, gabung: str = "_") -> str:
    """Ganti nama bahan di kalimat dengan bentuk baku; kata lain dibiarkan.

    gabung="_" membuat bahan multi-kata menjadi satu token (untuk TF-IDF/BM25),
    gabung=" " mempertahankan spasi (untuk embedding).
    """
    tokens = _token(teks)
    keluar = []
    for i, n, baku in _cocokkan(tokens):
        keluar.append(baku.replace(" ", gabung) if baku else tokens[i])
    return " ".join(keluar)


def ekstrak_bahan(teks: str) -> tuple[list[str], list[str]]:
    """Ambil bahan dari kalimat pengguna, dipisah menjadi (dimiliki, dihindari).

    Bahan dianggap dihindari kalau dalam 3 kata sebelumnya ada kata negasi (tanpa, alergi, ...), atau kalau
    disambung dengan bahan yang dihindari ("tidak punya merica dan bawang bombay", "tanpa santan, kecap").
    Negasi hanya berlaku di dalam satu kalimat ("aku alergi susu. ada wortel" -> wortel dimiliki).
    """
    dimiliki, dihindari = [], []
    for kalimat in re.split(r"[.!?\n]+", teks):
        d, h = _ekstrak_kalimat(kalimat)
        dimiliki += [b for b in d if b not in dimiliki]
        dihindari += [b for b in h if b not in dihindari]
    return [b for b in dimiliki if b not in dihindari], dihindari


def _negatif(konteks: str) -> bool:
    """Ada kata negasi di konteks, dan sesudahnya tidak ada "ada/punya" ("tanpa santan ada ayam": ayam dimiliki)."""
    akhir = max((m.end() for neg in NEGASI for m in re.finditer(rf"\b{neg}\b", konteks)), default=None)
    return akhir is not None and not re.search(r"\b(ada|punya)\b", konteks[akhir:])


def _ekstrak_kalimat(teks: str) -> tuple[list[str], list[str]]:
    tokens = _token(teks.replace(",", " dan "))
    dimiliki, dihindari = [], []
    akhir_negasi = None  # posisi setelah bahan dihindari terakhir
    for i, n, baku in _cocokkan(tokens, tambahan=True):
        if not baku:
            continue
        # "sayur kol" -> kol: kata "sayur" di depan bahan yang sudah dikenal hanya penjelas
        sisa = baku[6:] if baku.startswith("sayur ") else ""
        if sisa and (sisa in muat_kamus() or sisa in muat_kosakata()):
            baku = muat_kamus().get(sisa, sisa)
        konteks = " ".join(tokens[max(0, i - 3):i])
        negatif = _negatif(konteks)
        if not negatif and akhir_negasi is not None and i > akhir_negasi:
            negatif = set(tokens[akhir_negasi:i]) <= {"dan", "sama", "atau", "juga", "serta", "maupun"}
        akhir_negasi = i + n if negatif else None
        target = dihindari if negatif else dimiliki
        if baku not in target:
            target.append(baku)
    return dimiliki, dihindari


# ---------------------------------------------------------------- merapikan daftar bahan untuk ditampilkan
# Kata yang menandakan potongan kalimat, bukan nama bahan (mis. "kalo aku beli", "siapkan alumunium foil")
BUKAN_BAHAN = {
    "beli", "pake", "pakai", "saya", "sy", "aku", "jd", "jadi", "siapkan", "nb", "buat", "untuk", "sisa", "diaduk",
    "pisahkan", "kalo", "kalau", "bisa", "dengan", "dri", "dari", "marinade", "marinasi", "sesuai", "tips",
    "secukupnya", "matang", "pelengkap", "alumunium", "aluminium", "foil", "plastik", "tusuk", "centong",
    "gls", "gelas", "sdm", "sdt", "dinginkan", "melingkar", "tengah", "suwir", "gepak", "sre", "tangkap",
}
# Kata umum yang tidak boleh dipakai sendirian kalau ada nama bahan lain yang lebih spesifik
# ("daging ikan tenggiri" -> ikan tenggiri, bukan daging sapi; "sayuran sawi" -> sawi)
UMUM_RAPIKAN = {"daging", "sayur", "sayuran", "bumbu", "air", "minyak", "kaldu"}


@lru_cache(maxsize=1)
def _kunci_tanpa_spasi() -> dict[str, str]:
    """'caberawit' -> 'cabai rawit': varian kamus yang ditulis tanpa spasi."""
    return {k.replace(" ", ""): v for k, v in muat_kamus().items() if " " in k}


def rapikan_bahan(nama: str) -> list[str]:
    """Rapikan satu nama bahan hasil pembersihan menjadi nama yang layak ditampilkan.

    - 'bagian jeruk nipis' -> ['jeruk nipis'], 'sacet kecap manis' -> ['kecap manis'] (cari frasa di kamus/kosakata)
    - 'caberawit' -> ['cabai rawit'] (varian kamus tanpa spasi)
    - 'kalo aku beli', 'siapkan alumunium foil' -> [] (potongan kalimat, bukan bahan)
    - nama yang tidak dikenal tetapi pendek dan wajar (mis. 'nori', 'tausi') tetap dipakai
    """
    kamus, kosakata = muat_kamus(), muat_kosakata()
    if nama in kamus:
        return [kamus[nama]]
    if nama in kosakata:
        return [nama]
    rapat = nama.replace(" ", "")
    if rapat in _kunci_tanpa_spasi():
        return [_kunci_tanpa_spasi()[rapat]]
    tokens = _token(nama)
    cocok = [(" ".join(tokens[i:i + n]), baku) for i, n, baku in _cocokkan(tokens) if baku]
    cocok = [(f, b) for f, b in cocok if not set(f.split()) & BUKAN_BAHAN]
    if len(cocok) > 1:
        cocok = [(f, b) for f, b in cocok if f not in UMUM_RAPIKAN] or cocok
    if cocok:
        return list(dict.fromkeys(b for _, b in cocok))
    if set(tokens) & BUKAN_BAHAN or len(tokens) > 2 or nama in {"daun", "bumbu", "sayur"}:
        return []
    return [nama]


def rapikan_daftar(daftar: list[str], buang: set[str] = frozenset()) -> list[str]:
    """Rapikan daftar bahan, hapus duplikat dan bahan di `buang` (mis. bahan pengguna atau bahan pokok)."""
    hasil = []
    for nama in daftar:
        for b in rapikan_bahan(nama):
            if b not in buang and b not in hasil:
                hasil.append(b)
    return hasil
