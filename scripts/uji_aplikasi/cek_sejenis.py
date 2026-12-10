import sys, random, collections
from pathlib import Path
R = Path(__file__).resolve().parents[2]
import sys as _s; _s.path.insert(0, str(R))
from src import pengganti
pengganti.FILE = R / "tidak_ada.xlsx"  # daftar pengganti dikosongkan, seperti uji aslinya
from src.chatbot import Chatbot
from src.kepentingan import Kepentingan
b = Chatbot(); k = Kepentingan(b)
for rid in [7360, 8294, 659, 33, 943, 7115]:
    kt, ids = k.sejenis(rid)
    print(b.resep.at[rid, "judul"], rid, "|", kt, len(ids), "|", "; ".join(f"{x} {k.frekuensi(rid,x)[0]:.0%}{'*' if k.di_judul(rid,x) else ''}" for x in b.bahan_norm[rid]))
random.seed(5)
print()
for rid in random.sample(list(b.resep.id), 45):
    kt, ids = k.sejenis(rid)
    print(f"{str(b.resep.at[rid,'judul'])[:48]:<50} {kt} {len(ids)}")
S = random.sample(list(b.resep.id), 2000)
n = [len(k.sejenis(r)[1]) for r in S]
print("tanpa pembanding", f"{sum(x==0 for x in n)/len(n):.1%}", "median", sorted(n)[len(n)//2])
