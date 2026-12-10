"""Negasi hanya berlaku di dalam satu kalimat, dan "ada/punya" sesudah negasi memutusnya (perbaikan setelah uji pengguna M43)."""
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R))
from src.normalisasi import ekstrak_bahan  # noqa: E402

KASUS = [  # (pesan, harus dimiliki, harus dihindari)
    ("aku alergi susu. ada wortel sm paprika juga", {"wortel", "paprika"}, {"susu cair"}),
    ("tanpa santan ada ayam", {"ayam"}, {"santan"}),
    ("aku alergi udang, punya tahu dan sawi", {"tahu", "sawi hijau"}, {"udang"}),
    ("punya daging sapi tapi gak ada santan", {"daging sapi"}, {"santan"}),
    ("tidak punya merica dan bawang bombay", set(), {"merica", "bawang bombay"}),
    ("tanpa santan, kecap", set(), {"santan", "kecap manis"}),
    ("aku tidak ada santan", set(), {"santan"}),
]
ok = 0
for pesan, punya, hindari in KASUS:
    d, h = ekstrak_bahan(pesan)
    benar = punya <= set(d) and hindari <= set(h) and not (punya & set(h))
    ok += benar
    print("OK   " if benar else "GAGAL", pesan, "->", d, h)
print(ok, "dari", len(KASUS))
