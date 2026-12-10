"""Bahan tambahan untuk membaca pesan pengguna, dan perapian nama bahan yang ditampilkan.

Dipakai hanya di lapisan aplikasi. Kamus, recipes_clean.csv, dan index BM25 tidak diubah, sehingga hasil evaluasi di
notebook 04-08 tetap berlaku.
"""
from __future__ import annotations

import re


def _daftar(teks: str) -> list[str]:
    return [x.strip() for x in teks.replace("\n", " ").split("|") if x.strip()]


# Bahan yang jarang di data (kategori data: ayam, sapi, kambing, ikan, udang, tahu, tempe, telur), jadi tidak masuk kamus
TAMBAHAN = {x: x for x in _daftar("""
singkong | ubi | ubi jalar | ubi ungu | talas | pisang | pepaya | jengkol | leunca | bebek | babat | nugget | spaghetti |
kwetiau | yogurt | nangka | rebung | genjer | oyong | edamame | alpukat | apel | mangga | jeruk | oatmeal | coklat |
kepiting | kerang | rajungan | lobster | belut | lobak | asparagus | kailan | abon | salak | durian | anggur | melon |
semangka | stroberi | oncom | labu | labu kuning | ketan | tape | cincau | kolang kaling | agar agar | jelly |
susu kedelai | lontong | ketupat | okra | pakis | lamtoro | cakwe | zucchini | bengkoang | melinjo | kecombrang |
sour cream | whipping cream | rumput laut | nori | pasta | madu | kurma | ikan | seafood | ampela
""")}
TAMBAHAN |= {
    "susu": "susu cair", "roti": "roti tawar", "ketela": "singkong", "ketela pohon": "singkong", "salmon": "ikan salmon",
    "mujair": "ikan mujair", "mujaer": "ikan mujair", "bawal": "ikan bawal", "gabus": "ikan gabus",
    "tenggiri": "ikan tenggiri", "kakap": "ikan kakap", "dori": "ikan dori", "cakalang": "ikan cakalang",
    "pakcoy": "pokcoy", "pakcoi": "pokcoy", "bokcoy": "pokcoy", "spageti": "spaghetti", "spagheti": "spaghetti",
    "kwetiaw": "kwetiau", "yoghurt": "yogurt", "nenas": "nanas", "iga": "iga sapi", "gambas": "oyong",
    "cokelat": "coklat", "bengkuang": "bengkoang", "mozarella": "keju", "mozzarella": "keju", "hati": "hati ayam",
    "macaroni": "makaroni", "mi": "mie", "sea food": "seafood",
}
# "daun pisang", "tepung singkong", "cuka apel" bukan pisang, singkong, atau apel
BUKAN_SETELAH = set("daun tepung saus saos kulit kecap cuka jus bunga batang kaldu selai keripik kerupuk sirup bumbu "
                    "perasan air tomat telur lapis rasa warna hingga sampai agak".split())
# Terlalu umum untuk dicari: data memakai nama yang spesifik ("ikan lele", "udang")
TERLALU_UMUM = {"ikan": "ikan apa? Misalnya lele, nila, tongkol, atau kembung.",
                "seafood": "seafood apa? Misalnya udang, cumi, atau ikan."}


def cari_tambahan(tokens: list[str], i: int) -> tuple[int, str] | None:
    """(panjang, nama baku) bahan tambahan yang mulai di posisi i, atau None."""
    if i and tokens[i - 1] in BUKAN_SETELAH:
        return None
    if tokens[i] == "hati" and "hati" in (tokens[i - 1:i] + tokens[i + 1:i + 2]):  # "hati hati"
        return None
    for n in (2, 1):
        frasa = " ".join(tokens[i:i + n])
        if len(tokens) - i >= n and frasa in TAMBAHAN:
            return n, TAMBAHAN[frasa]
    return None


# ---------------------------------------------------------------- nama bahan rusak pada "kurang: ..."
_AWALAN = re.compile(r"^(nya|btng|btg|lt|lmbar|lbr|sacet|bgks|bgkus|sd|pc|ekr|sdt|sdm|iket|seikat|bongkah|teh|peres|"
                     r"kelingking|jumput|kilo|lonjor|segelas|mkn|bahan) ")
_SALAH_TULIS = {
    "garam": "garem garan garm gara galam gar gulgar gargul gula_garam_penyedap",
    "gula pasir": "gulpas gul hula_pasir gul_pasir gusir gulput",
    "penyedap": "motto vitsin roico ro_co rocyo r_yco r_o meicin knorr penyadap_rasa bubuk_kaldu bumbu_kaldu",
    "bawang putih": "bw_putih bwang_putih awang_putih bawanh_putih balput bawput baput bubuk_bawang_putih",
    "bawang merah": "awang_merah balmer bawmer bw_merah",
    "minyak goreng": "minya minyam migor minyak_makan minyak_panas minyak_buat_menumis",
    "merica": "marica marica_bubuk black_papper sahang mericca bubuk_lada bubuk_merica lada_butiran", "gula merah": "gulmer", "jahe": "jae", "kemiri": "miri kemir",
    "serai": "btng_sereh btng_serai sre seray serre serah kamijara", "tepung maizena": "meizena larutan_maizena",
    "daun jeruk": "lmbar_daun_jeruk daun_jeru daun_limau", "tauge": "touge cambah", "wortel": "wartel worter",
    "daun bawang": "daun_pre daun_pree daun_prey pre loncang btng_daun_bawang", "kol": "kobis gubis sayur_kobis",
    "daun seledri": "saledri seledry seladri selederi sledry", "ketumbar": "bubuk_ketumbar kerumbar",
    "kunyit": "bubuk_kunyit kuyit", "pala": "bubuk_pala", "sambal": "sambel", "nanas": "nenas",
    "pokcoy": "pakcoy pokchoy bokcoy", "kerupuk": "krupuk", "keju": "cheddar chedar mozarella",
    "kluwek": "keluwek kluwak kluak", "santan": "santen santal_kental sunkara", "lengkuas": "laja langkoas",
    "mentega": "unsalted_butter", "saus tiram": "sauce_tiram", "mayones": "mayonais mayonese mayonise",
    "kapulaga": "cardamon cardamom kapol", "air": "lt_air air_nya air_dingin air_panas air_mendidih",
    "ikan mujair": "ikan_mujaer mujaer mujair", "belimbing wuluh": "belimbing_wulu belimbing_sayur",
    "ikan tenggiri": "tenggiri", "cabai merah": "cabai_kriting cabe_krting", "ikan gurame": "ikan_gurameh",
    "udang": "udang_agak udang_basah", "ikan salmon": "salmon salmon_fillet", "kaldu": "air_kaldu air_kaldu_air_biasa",
    "saus sambal": "saos_sambel saos_pedas saus_pedas", "saus tomat": "sauce_tomat",
}
SALAH_TULIS = {v.replace("_", " "): baku for baku, daftar in _SALAH_TULIS.items() for v in daftar.split()}
BUKAN_NAMA = {x.replace("_", " ") for x in """
jgn_terlalu blh_tmbh jadi_bagian menjadi_bagian ambil_airnya ambil_putihnya ambil_bijinya ambil_isinya siangi panjang bagi
kukus serut rendam_air_panas rendam_jam arang tusukan_sate ulek uleg tumbuk hancurkan simpulkan simpul blender menggoreng
menumis agak tebal segitiga tambahan ale peras peras_airnya giling geprak rendam pedas melintang remas miring kulitnya
lemaknya disangrai disangrai_dulu dibakar bentuk lebih biarkan lebar boleh dirajang persegi suir suir_suir pilih kepalanya
menyerong kemudian ekornya keriting ambil kira cairkan ijo dicuci dicuci_bersih masing tumis tulangnya keprak nya dll
panggang lainnya semuanya sesuaikan diagonal sebagian disisir celupan lelehkan bahan_a bahan_b toping pipihkan dicairkan
hitam petiki petiki_daunnya kerat_punggung sisakan pasir kotoran kotorannya saring panci tetes aduk_rata lain_lain
diblender diserut ungkep dua robek petik petik_daunnya bubuk cair tidak dibelah secukupny kering boleh_lebih lumatkan
balok digeprak ini dikocok_lepas bahan_lapisan bahan_tambahn bahan_perendam bahan_lainya bahan_saos bahan_tumisan potpng
sayang seuai seukuran ggm spicy dilarutkan lt disaring kurleb didihkan benang dicampur kubus atau blansir resep_asli
dikeprak basah isi aja perekat semua_bumbu bs kuningnya dibersihkan wajan senyum tergantung olesan ny menipis pencelup
dibuang_tulangnya pencelup celup sup agak_tebal asal_iswid tomat_jadi cacah peralatan rice_cooker cinta hs sp ub bp bm guka kulit kepala ulekan bagian
""".split()}


def rapikan_tampilan(nama: str, baku) -> str | None:
    """Nama bahan untuk ditampilkan; None kalau hanya potongan kalimat. baku = fungsi nama -> nama baku."""
    if nama in BUKAN_NAMA:
        return None
    if nama in SALAH_TULIS:
        return SALAH_TULIS[nama]
    polos = _AWALAN.sub("", nama)
    return rapikan_tampilan(baku(polos), baku) if polos != nama else nama
