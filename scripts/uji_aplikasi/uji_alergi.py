import random, re, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
import sys as _s; _s.path.insert(0, str(R))
from src import pengganti
pengganti.FILE = R / "tidak_ada.xlsx"  # daftar pengganti dikosongkan, seperti uji aslinya
from pathlib import Path
from src import llm
from src.chatbot import Chatbot
llm.generate_stream = lambda *a, **k: iter(["(LLM)"])
b = Chatbot()
teks = lambda i: " ".join(str(b.resep.at[i, k]) for k in ("judul", "bahan", "langkah")).lower()
print("opor 1358 memuat santan:", b.memuat(1358, "santan"), "| 7360 memuat merica:", b.memuat(7360, "merica"))
# klaim "tidak memakai" vs kemunculan kata di teks asli
random.seed(4); salah = n = 0; contoh = []
for i in random.sample(list(b.resep.id), 1500):
    for x in ("santan", "udang", "kemiri", "telur", "jahe", "lengkuas", "merica", "susu", "keju", "kacang tanah"):
        if not b.memuat(i, x):
            n += 1
            if re.search(rf"\b{x}\b", teks(i)): salah += 1; contoh.append((i, x))
print(f"klaim tidak memakai: {n}, kata itu ternyata ada di teks: {salah} ({salah/n:.2%})", contoh[:5])
for i, x in contoh[:3]: m = re.search(rf".{{25}}\b{x}\b.{{20}}", teks(i)); print("   ", i, x, m and m.group(0))
def chat(*ps):
    s = b.sesi_baru()
    for p in ps[:-1]: s.jawab(p)
    return s.jawab(ps[-1]), s
def cek(nama, ok, ket=""): print("OK   " if ok else "GAGAL", nama, ket)
for a, pola in [("udang", r"udang|ebi\b|terasi|petis"), ("telur", r"tel[ou]r|mayon"), ("santan", r"santan|sun ?kara"), ("kacang tanah", r"kacang tanah")]:
    for awal in ("aku punya tahu dan tempe, tapi alergi " + a, "punya ayam sama wortel, aku alergi " + a):
        i, s = chat(awal)
        bocor = [x for x in i["konteks_ids"] if re.search(pola, teks(x))]
        cek(f"daftar, alergi {a}", not bocor and bool(i["konteks_ids"]), (bocor[:2], [m.group(0) for x in bocor[:2] for m in [re.search(pola, teks(x))]]))
i, s = chat("aku alergi udang", "aku punya tahu sama tauge"); cek("alergi disebut dulu", not [x for x in i["konteks_ids"] if re.search(r"udang|terasi|ebi\b", teks(x))], i["jawaban"][:60])
i, s = chat("aku punya tahu dan udang, kecap", "resep nomor 1", "aku alergi udang"); print("   ", i["jawaban"][:230].replace("\n", " ")); cek("alergi pada resep", "jangan dimasak" in i["jawaban"])
i, s = chat("aku punya udang", "aku alergi udang", "resep nomor 1"); print("   ", i["jawaban"][:200].replace("\n", " "))
i, s = chat("aku punya udang sama santan", "resep nomor 2", "aku alergi udang", "resep nomor 2 tadi caranya gimana?"); print("   ", i["jawaban"][:200].replace("\n", " "))
i, s = chat("mau masak opor ayam", "santannya bisa diganti apa?"); print("   ", i["jawaban"][:200].replace("\n", " "))
i, s = chat("mau masak opor ayam", "aku ga punya santan"); print("   ", i["jawaban"][:260].replace("\n", " "))
t = time.time(); chat("aku punya ayam sama kentang tapi alergi udang"); print("waktu daftar alergi pertama", round(time.time() - t, 2))
