import sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
import sys as _s; _s.path.insert(0, str(R))
from src import pengganti
pengganti.FILE = R / "tidak_ada.xlsx"  # daftar pengganti dikosongkan, seperti uji aslinya
from src import llm
from src.chatbot import Chatbot
from src.peran import UTAMA
bot = Chatbot()
asli = llm.generate_stream
panggil = []
def palsu(sis, m, *a, **k):
    panggil.append(m[-1]["content"])
    yield "(LLM)"
llm.generate_stream = palsu
AYAM = ["mau masak ayam goreng mentega"]
# resep dengan bahan opsional
ro, xo = next((i, x) for i in bot.resep.id for x in bot.bahan_norm[i]
              if bot.peran(i).get(x, 2) == 0 and x in ("bawang goreng", "daun seledri", "wijen", "cabai rawit") and not bot.kepentingan.di_judul(i, x))
def sesi(awal=None, rid=None):
    s = bot.sesi_baru()
    for p in awal or []:
        s.jawab(p)
    if rid is not None:
        s.mode, s.bahan = "bahan", [bot.bahan_norm[rid][0]]
        s.ditampilkan, s.resep_terakhir, s.resep_dibahas = [rid], [rid], rid
    return s
TEMPE = ["aku punya tempe sama kecap", "resep nomor 2"]
KASUS = [  # nama, sesi, pesan, llm?, harus ada, tidak boleh ada, resep dibahas
    ("tidak dipakai", (AYAM,), "kalo ga ada merica gimana?", 0, ["memang tidak memakai merica"], ["Resep lain tanpa"], 7360),
    ("tidak dipakai 2", (TEMPE,), "aku ga punya bawang bombay, gimana dong?", 0, ["memang tidak memakai bawang bombay"], ["Resep lain tanpa"], 7115),
    ("netral", (AYAM,), "aku ga punya bawang bombay, gimana dong?", 1, ["19 dari 22", "resep lain\""], ["Resep lain tanpa", "wajib"], 7360),
    ("netral bumbu", (AYAM,), "ga ada garam nih, gapapa?", 1, ["16 dari 22"], ["Resep lain tanpa"], 7360),
    ("utama", (AYAM,), "saya tidak punya ayam, gimana?", 1, ["bahan utama", "Resep lain tanpa ayam"], [], 7360),
    ("utama judul", (AYAM,), "aku ga punya mentega, adanya margarin", 1, ["bahan utama"], [], 7360),
    ("opsional", (None, ro), f"aku ga punya {xo}", 0, ["bisa dilewati"], ["Resep lain tanpa"], ro),
    ("campur", (AYAM,), "aku ga punya merica dan bawang bombay", 1, ["tidak memakai merica", "19 dari 22"], ["Resep lain tanpa"], 7360),
    ("alergi", (["mau masak udang goreng mentega"],), "aku alergi udang", 0, ["jangan dimasak"], ["dilewati", "Gapapa"], None),
    ("alergi aman", (AYAM,), "aku alergi udang", 0, ["tidak mencantumkan", "label"], ["Tenang"], 7360),
    ("belum pilih", (["aku punya ayam, kecap, mentega, saus tiram"],), "aku gaada saus tiram", 0, ["Resep lain tanpa saus tiram"], ["bahan utama"], None),
    ("minta resep", (AYAM,), "ada resep tanpa bawang bombay?", 0, ["Resep lain tanpa bawang bombay"], ["dari 22"], None),
    ("nomor", (["aku punya ayam, kecap, mentega, saus tiram"],), "resep nomor 1 bisa tanpa saus tiram?", 1, ["resep sejenis"], ["Resep lain tanpa"], 1188),
    ("nomor tak dipakai", (["aku punya ayam, kecap, mentega, saus tiram"],), "resep nomor 1 bisa tanpa santan?", 0, ["memang tidak memakai santan"], [], 1188),
    ("habis", (["aku cuma punya telur"],), "aku ga punya telur", 0, ["Oke, aku catat"], [], None),
]
ok = 0
for nama, args, pesan, pakai, ada, tdk, dib in KASUS:
    s = sesi(*args)
    lama = list(s.resep_terakhir)
    panggil.clear()
    i = s.jawab(pesan)
    j = i["jawaban"]
    masalah = [f"tidak ada '{x}'" for x in ada if x.lower() not in j.lower()] + [f"ada '{x}'" for x in tdk if x.lower() in j.lower()]
    if bool(panggil) != bool(pakai): masalah.append(f"LLM {bool(panggil)}")
    if dib is not None and s.resep_dibahas != dib: masalah.append(f"dibahas {s.resep_dibahas}")
    if not i["grounded"]: masalah.append(f"asing {i['id_asing']}")
    if "Resep lain tanpa" not in j and s.resep_terakhir != lama: masalah.append("daftar lama berubah")
    ok += not masalah
    print("OK   " if not masalah else "GAGAL", nama, "|", pesan, masalah if masalah else "")
    if masalah or "-v" in sys.argv: print("      ", j[:400].replace("\n", " "))
print(ok, "dari", len(KASUS))
# lanjutan setelah bahan tidak ada
s = sesi(AYAM); s.jawab("aku ga punya bawang bombay, gimana dong?")
i = s.jawab("resep lain"); print("resep lain ->", i["intent"], all("bawang bombay" not in bot.bahan_norm[x] for x in i["konteks_ids"]), len(i["konteks_ids"]))
s = sesi(["aku cuma punya telur"]); s.jawab("aku ga punya telur"); print("habis lalu ide lagi ->", s.jawab("ide lagi")["jawaban"][:80])
if "--llm" in sys.argv:
    llm.generate_stream = asli
    for awal, p in [(AYAM, "aku ga punya bawang bombay, gimana dong?"), (AYAM, "kalo ga ada merica gimana?"), (AYAM, "aku ga punya mentega, adanya margarin"), (TEMPE, "ga punya kecap nih")]:
        s = sesi(awal); print("\n>>", p, "\n" + s.jawab(p)["jawaban"][:750])
