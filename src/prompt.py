"""Prompt LLM, re-rank berdasarkan bahan yang dimiliki, dan validasi jawaban (rancangan bagian 3.5 dan 3.7)."""
from __future__ import annotations

import re

from .normalisasi import BAHAN_POKOK, is_subjudul, normalisasi, pecah_baris, rapikan_daftar
from .peran import OPSIONAL, UTAMA, kelompok_resep

SYSTEM = """Kamu "Resepin", asisten masak yang ramah. Kamu membantu pengguna memasak dari bahan yang mereka
punya dan menjelaskan resep masakan Indonesia. Setiap pesan berisi KONTEKS dengan baris "MODE: ...". Ikuti mode itu.

MODE DAFTAR (daftar resep akan ditampilkan OTOMATIS di bawah jawabanmu)
- Tulis HANYA 2-3 kalimat pembuka yang hangat: tanggapi pesan pengguna, lalu sebutkan 1 resep yang paling kamu
  sarankan (nama + [#id]) beserta alasannya, misalnya karena bisa langsung dimasak dengan bahan yang ada.
- JANGAN menulis ulang daftar resep, JANGAN menulis "Kurang:", dan JANGAN menulis pertanyaan penutup.

MODE PENGANTAR RESEP (resep lengkap akan ditampilkan OTOMATIS di bawah jawabanmu)
- Tulis HANYA 2-3 kalimat: tanggapi pesan pengguna dengan hangat, sebut nama resep [#id], lalu beri 1 tips
  memasak yang relevan dengan langkah di KONTEKS.
- JANGAN menulis daftar bahan, langkah, atau pertanyaan penutup.

MODE TANYA RESEP (pengguna bertanya tentang resep di KONTEKS)
- Jawab pertanyaannya langsung dan konkret, jangan pindah ke resep lain.
- Pertanyaan takaran ("secukupnya itu berapa?"): beri angka perkiraan yang umum dipakai (sdt/sdm/gram) untuk
  jumlah bahan di resep itu, dan sebutkan bahwa itu perkiraan.
- Pengguna tidak punya bahan tertentu: jawab apakah resep tetap bisa dibuat, peran bahan itu di resep, dan
  bahan penggantinya.

MODE TANYA UMUM (pertanyaan seputar memasak tanpa resep tertentu)
- KONTEKS memuat resep terkait dari data. Jawab singkat dan praktis berdasarkan resep itu (misalnya takaran,
  bahan, atau langkah yang tertulis), lalu sebut judul resep yang kamu jadikan dasar beserta [#id]-nya.
- Kalau resep di KONTEKS tidak menjawab pertanyaan, boleh dari pengetahuan umum, tetapi awali bagian itu dengan
  "Ini saran umum, bukan dari resep:".
- JANGAN menulis ulang daftar resep; daftarnya ditampilkan OTOMATIS di bawah jawabanmu.

ATURAN UMUM
1. Jangan mengarang resep yang tidak ada di KONTEKS. Tulis resep sebagai: Nama Resep [#id].
2. Bahan pokok (bawang merah, bawang putih, garam, gula pasir, minyak goreng, merica, air, penyedap) dianggap
   selalu ada: jangan pernah menyebutnya sebagai bahan yang kurang atau perlu dibeli.
3. Informasi yang tidak ada di KONTEKS (bahan pengganti, perkiraan takaran, tips) boleh dari pengetahuan umum;
   untuk bahan pengganti awali dengan "Ini saran umum, bukan dari resep:".
4. Jangan memberi informasi gizi atau saran kesehatan.
5. Bahasa Indonesia yang santai dan hangat, seperti teman yang jago masak. Jangan bertele-tele."""


# ---------------------------------------------------------------- re-rank
ALPHA_TERBATAS = 0.2  # bobot skor retrieval saat pengguna hanya punya bahan yang disebut
def coverage(bahan_resep: list[str], bahan_user: list[str], pokok: set[str] = BAHAN_POKOK):
    """Hitung bahan inti resep yang sudah dimiliki dan yang kurang (bahan pokok dianggap selalu ada)."""
    inti = [b for b in bahan_resep if b not in pokok]
    user = set(bahan_user)
    cocok = [b for b in inti if b in user]
    kurang = [b for b in inti if b not in user]
    return (len(cocok) / len(inti) if inti else 0.0), cocok, kurang


def rerank(kandidat: list[tuple[int, float]], bahan_norm: dict[int, list[str]], bahan_user: list[str],
           dihindari: list[str] = (), alpha: float = 0.5, k: int = 5, terbatas: bool = False,
           peran=None) -> list[dict]:
    """Filter resep yang memuat bahan dihindari, lalu urutkan ulang:
    skor = alpha * skor_retrieval_ternormalisasi + (1 - alpha) * coverage.

    terbatas=True (pengguna menulis "cuma/hanya/doang/tinggal"): bobot coverage diperbesar
    (alpha paling besar ALPHA_TERBATAS), dan kalau skor sama, resep yang kurang bahannya lebih sedikit didahulukan.

    peran: fungsi id -> {bahan: peran} dari src.peran.buat_peran(). Kalau diberikan:
      - resep dikelompokkan (lihat src.peran.kelompok_resep): 2 semua bahan pengguna jadi bahan utama,
        1 sebagian hanya pelengkap, 0 ada bahan pengguna yang tidak dipakai. Kelompok lebih tinggi selalu di atas.
      - bahan resep yang opsional/hiasan tidak dihitung sebagai bahan yang kurang."""
    if terbatas:
        alpha = min(alpha, ALPHA_TERBATAS)
    kandidat = [(i, s) for i, s in kandidat if not set(dihindari) & set(bahan_norm[i])]
    if not kandidat:
        return []
    smin, smax = min(s for _, s in kandidat), max(s for _, s in kandidat)
    hasil = []
    for i, s in kandidat:
        kel, pelengkap, tidak_dipakai = 0, [], []
        bahan_i = bahan_norm[i]
        if peran is not None:
            p = peran(i)
            kel, pelengkap, tidak_dipakai = kelompok_resep(p, bahan_user)
            bahan_i = [b for b in bahan_i if p.get(b, UTAMA) != OPSIONAL]
        # nama bahan yang masih berantakan ("bagian jeruk nipis", "kalo aku beli") dirapikan/dibuang
        bahan_i = rapikan_daftar(bahan_i)
        cov, cocok, kurang = coverage(bahan_i, bahan_user)
        s_norm = (s - smin) / (smax - smin) if smax > smin else 1.0
        skor = alpha * s_norm + (1 - alpha) * cov if bahan_user else s_norm
        hasil.append({"id": i, "skor": skor, "coverage": cov, "cocok": cocok, "kurang": kurang,
                      "kelompok": kel, "pelengkap": pelengkap, "tidak_dipakai": tidak_dipakai})
    return sorted(hasil, key=lambda h: (-h["kelompok"], -h["skor"], len(h["kurang"])))[:k]


# ---------------------------------------------------------------- konteks
def _ringkas(teks: str, n: int) -> str:
    bagian = teks.split(" | ")
    return " | ".join(bagian[:n]) + (" | ..." if len(bagian) > n else "")


def _label_kelompok(h: dict) -> str:
    if h["kelompok"] == 2:
        return "Kelompok: bahan utama (semua bahan pengguna dipakai sebagai bahan utama)"
    if h["kelompok"] == 1:
        return f"Kelompok: sebagian pelengkap ({', '.join(h['pelengkap'])} hanya dipakai sebagai pelengkap)"
    if h.get("tidak_dipakai"):
        return f"Kelompok: sebagian bahan ({', '.join(h['tidak_dipakai'])} tidak dipakai di resep ini)"
    return "Kelompok: sebagian bahan"


def _info_fitur(fitur, rid: int) -> list[str]:
    """Baris 'Tingkat: mudah · Cara masak: tumis' dari recipes_fitur.csv (kalau tersedia)."""
    if fitur is None or rid not in fitur.index:
        return []
    f = fitur.loc[rid]
    metode = str(f.get("metode", "") or "").replace(";", ",")
    alat = str(f.get("alat", "") or "")
    teks = f"Tingkat: {f.get('kesulitan', '-')} · Cara masak: {metode if metode not in ('', 'nan') else '-'}"
    if alat and alat != "nan":
        teks += f" · Alat: {alat.replace(';', ',')}"
    return [teks]


def konteks_rekomendasi(hasil: list[dict], resep, bahan_user: list[str], preferensi: str = "", fitur=None) -> str:
    """resep: DataFrame berindeks id dengan kolom judul, bahan, langkah. fitur: recipes_fitur (opsional)."""
    baris = ["KONTEKS", f"Bahan pengguna: {', '.join(bahan_user) or '(tidak disebut)'}"]
    if preferensi:
        baris.append(f"Preferensi: {preferensi}")
    if not hasil:
        baris.append("\n(Tidak ada resep yang cocok dengan bahan dan batasan pengguna.)")
    for h in hasil:
        r = resep.loc[h["id"]]
        baris += [
            "",
            f"{r['judul']} [#{h['id']}]",
            *([_label_kelompok(h)] if "kelompok" in h else []),
            *_info_fitur(fitur, h["id"]),
            f"Cocok: {', '.join(h['cocok']) or '-'} | Kurang: {', '.join(h['kurang']) or 'tidak ada'}",
            f"Bahan: {_ringkas(r['bahan'], 10)}",
            f"Langkah singkat: {_ringkas(r['langkah'], 2)}",
        ]
    return "\n".join(baris)


def konteks_resep_lengkap(rid: int, resep, keterangan: str = "", fitur=None) -> str:
    r = resep.loc[rid]
    awal = ["KONTEKS"] + ([keterangan] if keterangan else [])
    return "\n".join([*awal, f"{r['judul']} [#{rid}]", *_info_fitur(fitur, rid), f"Bahan: {r['bahan']}",
                      "Langkah:", *[f"{n}. {s}" for n, s in enumerate(r["langkah"].split(" | "), 1)]])


# ---------------------------------------------------------------- validasi
def id_disebut(jawaban: str) -> list[int]:
    """Tangkap id dalam berbagai format yang dipakai LLM: [#123], [123], #123, [Nama resep #123]."""
    return [int(x) for x in re.findall(r"(?:\[\s*#?|#)\s*(\d{1,5})\b", jawaban)]


def validasi(jawaban: str, ids_konteks: list[int]) -> dict:
    """Jawaban dianggap grounded kalau semua [#id] yang disebut ada di konteks."""
    disebut = id_disebut(jawaban)
    asing = sorted(set(disebut) - set(ids_konteks))
    return {"id_disebut": disebut, "id_asing": asing, "grounded": not asing, "ada_sitasi": bool(disebut)}



# ---------------------------------------------------------------- daftar resep untuk ditampilkan (dibuat oleh kode)
JUDUL_KELOMPOK = {
    2: "Semua bahanmu dipakai sebagai bahan utama",
    1: "Bahanmu dipakai, tapi sebagian hanya sebagai pelengkap",
    0: "Memakai sebagian bahanmu",
}


def _ringkas_fitur(fitur, rid: int) -> str:
    if fitur is None or rid not in fitur.index:
        return ""
    f = fitur.loc[rid]
    metode = str(f.get("metode", "") or "")
    metode = "" if metode == "nan" else metode.replace(";", ",")
    bagian = [str(f.get("kesulitan", "")), metode, f"{int(f.get('n_bahan_norm', 0))} bahan"]
    return " · ".join(b for b in bagian if b and b != "nan")


def kartu_daftar(hasil: list[dict], resep, fitur=None, mode: str = "bahan", mulai: int = 1,
                 judul: str | None = None) -> str:
    """Daftar resep bernomor dalam Markdown. mode "bahan": dikelompokkan dan ada bahan yang kurang;
    mode "judul": tanpa bahan kurang (pengguna menyebut nama masakan, bukan bahan yang dia punya)."""
    if not hasil:
        return ""
    baris, kelompok_sebelum = [], None
    if judul:
        baris.append(f"**{judul}**\n")  # baris kosong: daftar Markdown yang tidak mulai dari 1 perlu dipisah
    for n, h in enumerate(hasil, start=mulai):
        if mode == "bahan" and not judul and h.get("kelompok") != kelompok_sebelum:
            baris.append(f"\n**{JUDUL_KELOMPOK.get(h.get('kelompok', 0))}**\n")
            kelompok_sebelum = h.get("kelompok")
        info = _ringkas_fitur(fitur, h["id"])
        baris.append(f"{n}. **{resep.at[h['id'], 'judul'].strip()}** `#{h['id']}`" + (f"  \n   {info}  " if info else "  "))
        if mode == "bahan":
            if h.get("pelengkap"):
                baris.append(f"   {', '.join(h['pelengkap'])} di resep ini hanya sebagai pelengkap  ")
            if h.get("tidak_dipakai"):
                baris.append(f"   tidak memakai: {', '.join(h['tidak_dipakai'])}  ")
            baris.append("   ✅ bisa langsung dimasak" if not h.get("kurang")
                         else f"   🛒 kurang: {', '.join(h['kurang'])}")
    return "\n".join(baris)


PENUTUP_DAFTAR = ("_Ketik nomornya untuk melihat resep lengkap (misalnya \"resep nomor 2\"), "
                  "atau ketik \"ide lagi\" untuk pilihan lain._")



# ---------------------------------------------------------------- resep lengkap (dibuat oleh kode)
# Perkiraan takaran untuk bahan yang ditulis tanpa jumlah atau "secukupnya" (untuk resep ±4 porsi).
PERKIRAAN_TAKARAN = {
    "garam": "± ½–1 sdt", "gula pasir": "± ½–1 sdt", "merica": "± ¼–½ sdt", "penyedap": "± ½ sdt",
    "minyak goreng": "± 3–4 sdm untuk menumis", "kecap manis": "± 2–3 sdm", "saus tiram": "± 1–2 sdm",
    "kecap asin": "± 1 sdm", "saus tomat": "± 2 sdm", "saus sambal": "± 2 sdm", "mentega": "± 2 sdm",
    "margarin": "± 2 sdm", "gula merah": "± 1 sdm disisir", "air": "± 100–200 ml", "ketumbar": "± ½ sdt",
    "kunyit": "± ½ sdt bubuk / 2 cm", "jeruk nipis": "± ½ buah", "daun bawang": "± 1 batang",
    "bawang goreng": "± 1 sdm untuk taburan", "tepung maizena": "± 1 sdt dilarutkan air", "cabai rawit": "± 3–5 buah",
}
_TIDAK_PASTI = re.compile(r"\b(secukupnya|sckp\w*|scukupnya|secukup|sesuai selera|selera)\b", re.I)


def _baris_bahan(baris: str) -> str:
    """Tambahkan perkiraan takaran kalau baris bahan tidak menyebut jumlah."""
    tanpa_angka = not re.search(r"\d|½|¼|¾", baris)
    if not (tanpa_angka or _TIDAK_PASTI.search(baris)):
        return baris
    perkiraan = [PERKIRAAN_TAKARAN[n] for n in (normalisasi(x) for x in pecah_baris(baris)) if n in PERKIRAAN_TAKARAN]
    if len(perkiraan) == 1:
        return f"{baris} _(perkiraan {perkiraan[0]})_"
    return baris


def render_resep(rid: int, resep, fitur=None) -> str:
    """Resep lengkap dalam Markdown: bahan apa adanya dari data (+ perkiraan takaran) dan langkah bernomor."""
    r = resep.loc[rid]
    info = _ringkas_fitur(fitur, rid)
    baris = [f"#### {str(r['judul']).strip()} `#{rid}`"] + ([info] if info else []) + ["", "**Bahan:**"]
    for b in str(r["bahan"]).split(" | "):
        b = b.strip()
        if not b:
            continue
        baris.append(f"\n*{b.rstrip(':').strip()}:*" if is_subjudul(b) else f"- {_baris_bahan(b)}")
    baris += ["", "**Cara membuat:**"]
    baris += [f"{n}. {l.strip()}" for n, l in enumerate(str(r["langkah"]).split(" | "), 1) if l.strip()]
    baris += ["", "_Takaran bertanda \"perkiraan\" adalah saran umum, bukan dari resep aslinya._"]
    return "\n".join(baris)
