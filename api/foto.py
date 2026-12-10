"""Foto ilustrasi resep: judul dicocokkan ke nama masakan, kalau tidak ada pakai foto kategori.

Foto dari Wikimedia Commons (lisensi bebas, kredit di public/img/m/KREDIT.md), satu berkas per masakan di
public/img/m/<slug>.webp; diunduh dengan scripts/ambil_foto.py.
Bukan foto resep aslinya: dataset Cookpad tidak menyertakan foto, jadi UI memberi label "ilustrasi".
Urutan penting: pola yang lebih khusus ditaruh lebih dulu.
"""
import re

# (slug, pola regex pada judul huruf kecil, deskripsi foto)
MASAKAN = [
    ("sate", r"\bsate\b|\bsatay\b", "satay skewers grilled peanut sauce"),
    ("tongseng", r"tongseng", "goat curry stew bowl indonesian"),
    ("rendang", r"rendang", "beef rendang"),
    ("gulai", r"gul[ae]i|\bkar[ei]\b|curry", "indonesian curry coconut milk bowl"),
    ("nasi-kebuli", r"kebuli|biryani|briyani|mandhi|\bmandi\b|nasi kabsah", "lamb biryani rice"),
    ("nasi-goreng", r"nasi goreng", "nasi goreng fried rice egg"),
    ("sop-iga", r"(sop|sup) iga|konro", "beef rib soup bowl"),
    ("soto", r"\bsoto\b", "soto ayam yellow chicken soup"),
    ("bakso", r"bakso|meatball", "meatball soup bowl"),
    ("sop", r"\bsop\b|\bsup\b|\bsoup\b", "clear meat vegetable soup bowl"),
    ("mie", r"\bmie\b|\bmi\b|bakmi|noodle|kwetiau", "stir fried noodles plate"),
    ("teriyaki", r"teriyaki|yakiniku|bulgogi|yakitori", "beef teriyaki rice bowl"),
    ("lada-hitam", r"lada hitam|blackpepper|black pepper", "black pepper beef stir fry"),
    ("steak", r"steak|\bstik (daging|sapi)\b", "beef steak plate"),
    ("semur", r"semur", "braised beef soy sauce"),
    ("iga", r"\biga\b|\bribs?\b", "grilled beef ribs"),
    ("geprek", r"geprek|penyet", "fried chicken with sambal"),
    ("nugget", r"nugget|katsu|schnitzel", "chicken katsu"),
    ("opor", r"opor", "chicken curry coconut milk"),
    ("ayam-bakar", r"ayam bakar|ayam panggang", "grilled chicken plate"),
    ("ayam-goreng", r"ayam goreng|fried chicken|ayam crispy|ayam krispi|kara?age", "crispy fried chicken"),
    ("udang-tepung", r"udang.*(tepung|crispy|krispi)|tempura", "fried shrimp tempura"),
    ("udang-saus", r"udang.*(saus|saos|asam manis|mentega|padang)", "shrimp in sauce plate"),
    ("cumi", r"cumi|sotong|calamari", "calamari squid dish"),
    ("kepiting", r"kepiting|rajungan|kerang", "crab seafood dish"),
    ("udang", r"udang|shrimp|prawn", "garlic shrimp stir fry"),
    ("pepes", r"pepes|botok|\bbrengkes", "food wrapped in banana leaf"),
    ("ikan-bakar", r"(ikan|nila|gurame|bandeng|kembung|baw?al).*bakar|bakar.*ikan", "grilled fish"),
    ("ikan-kuah", r"asam pedas|asem|pindang|kuah kuning|woku|garang asem", "fish soup sour spicy"),
    ("tongkol", r"tongkol|tuna|cakalang", "shredded tuna spicy"),
    ("ikan", r"\bikan\b|nila|lele|gurame|gurami|patin|bandeng|kembung|kakap|salmon|dori|teri|baw?al", "fried fish plate"),
    ("martabak", r"martabak", "martabak telur"),
    ("dimsum", r"dimsum|siomay|siomai|pangsit|lumpia|risol|dumpling|gyoza", "dumplings"),
    ("telur-balado", r"telu?r.*balado|balado.*telu?r", "eggs in red chili sauce"),
    ("telur-dadar", r"dadar|omelet|telu?r gulung", "omelette"),
    ("telur-ceplok", r"ceplok|mata sapi", "fried egg sunny side up"),
    ("orak-arik", r"orak", "scrambled eggs"),
    ("telur-kecap", r"telu?r (bumbu|kecap|pindang)|semur telu?r|telu?r puyuh|telu?r rebus", "braised eggs soy sauce"),
    ("mendoan", r"mendoan|tempe.*(tepung|crispy|krispi)", "tempeh fritters"),
    ("orek-tempe", r"orek|kering tempe|tempe kering", "sweet soy tempeh"),
    ("tempe-bacem", r"bacem", "tempeh"),
    ("perkedel", r"perkedel|bergedel|bola.bola|kroket", "potato fritters"),
    ("tahu-isi", r"tahu (isi|bakso|walik|aci|gejrot)", "stuffed tofu"),
    ("sapo-tahu", r"sapo|mapo|tahu.*(saus|saos|tiram)", "tofu in sauce clay pot"),
    ("tahu-goreng", r"tahu (goreng|crispy|krispi|cabe garam|cabai garam|bulat)", "fried tofu"),
    ("kacang-panjang", r"kacang panjang|buncis|kangkung|sayur", "green beans stir fry"),
    ("balado", r"balado|rica|sambal|sambel|pedas", "spicy chili stir fry indonesian"),
    ("kecap", r"kecap|manis", "stir fry soy sauce dish"),
]

# kategori pertama -> foto cadangan
KATEGORI = {
    "Ayam": ("k-ayam", "chicken dish plate"),
    "Sapi": ("k-sapi", "beef stir fry plate"),
    "Kambing": ("k-kambing", "lamb dish"),
    "Ikan": ("k-ikan", "cooked fish dish"),
    "Udang & seafood": ("k-seafood", "seafood dish"),
    "Telur": ("k-telur", "egg dish"),
    "Tahu": ("k-tahu", "tofu dish"),
    "Tempe": ("k-tempe", "tempeh dish"),
    "": ("k-umum", "indonesian home cooking dishes table"),
}

_POLA = [(s, re.compile(p)) for s, p, _ in MASAKAN]


def slug(judul: str, kategori: str = "") -> str:
    j = judul.lower()
    for s, p in _POLA:
        if p.search(j):
            return s
    kat = (kategori or "").split(";")[0].strip()
    return KATEGORI.get(kat, KATEGORI[""])[0]


def foto(judul: str, kategori: str = "") -> str:
    return f"/img/m/{slug(judul, kategori)}.webp"


def slug_awal(judul: str) -> str:
    """Slug masakan hanya bila nama masakannya ada di awal judul (untuk hero beranda)."""
    j = judul.lower()
    for s, p in _POLA:
        m = p.search(j)
        if m:
            return s if m.start() <= 2 else ""
    return ""
