import hashlib, json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
import sys as _s; _s.path.insert(0, str(R))
from src import pengganti
pengganti.FILE = R / "tidak_ada.xlsx"  # daftar pengganti dikosongkan, seperti uji aslinya
from pathlib import Path
import pandas as pd
from src import banding, llm
from src.chatbot import Chatbot
bot = Chatbot()
soal = banding.susun_soal(bot)
sidik = {s["soal"]: hashlib.md5(json.dumps([s["system"], s["messages"], s["ids"]]).encode()).hexdigest() for s in soal}
llm.generate_stream = lambda s, m, *a, **k: iter(["(LLM)"])


def rute(giliran):
    sesi = bot.sesi_baru()
    for p in giliran[:-1]:
        sesi.jawab(p)
    i = sesi.proses(giliran[-1])
    mode = i["konteks"].splitlines()[0] if i["konteks"] else ("TETAP" if "jawaban_tetap" in i else "KODE")
    return f"{i['intent']}|{mode}|{','.join(sesi.bahan)}"


uji = {}
for nama in ["test_queries.csv"]:
    for q in pd.read_csv(R / "data/eval" / nama)["query"]:
        uji[q] = [q]
for no, g in pd.read_csv(R / "data/eval/jawaban_llm.csv").groupby("no"):
    uji[" >> ".join(g["pesan"])] = list(g["pesan"])
AWAL = "aku punya ayam, kecap, mentega, saus tiram"
BARU = [  # (giliran, potongan rute yang diharapkan)
    (["kenapa santan suka pecah pas dimasak?"], "TANYA UMUM"),
    (["biar masak daging sapi cepat empuk gimana?"], "TANYA UMUM"),
    (["gimana biar daging kambing gak bau prengus pas dimasak?"], "TANYA UMUM"),
    (["kenapa tempe goreng jadi pahit?"], "TANYA UMUM"),
    (["tips biar ayam goreng renyah dong"], "TANYA UMUM"),
    (["apa bedanya kecap manis sama kecap asin?"], "TANYA UMUM"),
    (["berapa lama rebus telur biar setengah matang?"], "TANYA UMUM"),
    (["cara ngilangin bau amis ikan gimana?"], "TANYA UMUM"),
    (["mau masak tahu dan teri, ada ide?"], "CARI_RESEP|KODE|tahu"),
    (["mau masak ayam + kulit lumpia, ada ide?"], "CARI_RESEP|KODE|ayam"),
    (["mau masak ikan tongkol sama tomat"], "CARI_RESEP|KODE|ikan tongkol,tomat"),
    (["pengen masak udang, brokoli, sama wortel"], "CARI_RESEP|KODE"),
    (["tolong rekomendasi resep dari tempe sama menumis"], "CARI_RESEP|KODE"),
    ([AWAL, "resep nomor 1 menteganya bisa diganti apa?"], "TANYA RESEP"),
    ([AWAL, "resep nomor 2 boleh gak pakai kecap?"], "TANYA RESEP"),
    ([AWAL, "resep yang pertama pengganti mentega apa ya?"], "TANYA RESEP"),
    # yang tidak boleh berubah
    (["mau masak ayam goreng mentega"], "CARI_NAMA|MODE: PENGANTAR"),
    (["resep rendang daging sapi dong"], "CARI_NAMA|MODE: PENGANTAR"),
    (["cara bikin sayur lodeh"], "CARI_NAMA|MODE: PENGANTAR"),
    (["gimana bikin ayam kecap?"], "CARI_NAMA|MODE: PENGANTAR"),
    (["gimana cara masak rendang daging sapi?"], "CARI_NAMA|MODE: PENGANTAR"),
    (["aku punya tempe sama kecap, enaknya dimasak apa?"], "CARI_RESEP|KODE"),
    (["aku punya ayam sama kentang, gimana enaknya?"], "CARI_RESEP|KODE"),
    (["ada telur dan tahu di kulkas, masak apa biar gak bosen?"], "CARI_RESEP|KODE"),
    (["ada ayam nih, tips masak yang simpel apa ya"], "CARI_RESEP|KODE"),
    (["cara bikin sambal bawang gimana?"], "CARI_NAMA"),
    ([AWAL, "resep nomor 2"], "PENGANTAR"),
    ([AWAL, "nomor 1 caranya gimana?"], "PENGANTAR"),
    ([AWAL, "kasih ide lagi"], "KODE"),
    ([AWAL, "kenapa harus pakai saus tiram di resep nomor 1?"], "TANYA RESEP"),
    ([AWAL, "biar ayamnya empuk gimana?"], "TANYA"),
    (["kok rendangku alot ya?"], "TANYA UMUM"),
    (["ayam ungkep tahan berapa hari di kulkas?"], "TANYA UMUM"),
    (["cara milih ikan segar"], "TANYA UMUM"),
    ([AWAL, "kenapa ayamnya keras?"], "TANYA"),
    ([AWAL, "ganti resep dong"], "LAINNYA|KODE"),
    (["kok laptopku lemot ya?"], "TETAP"),
    (["apa bedanya python sama java?"], "TETAP"),
    (["berapa lama perjalanan ke bandung?"], "TETAP"),
    (["tips biar cepat lulus gimana?"], "TETAP"),
    (["kenapa kamu diam?"], "TETAP"),
    *[(["aku punya telur", x], "LAINNYA|KODE|telur") for x in [
        "coba kasih 10 ide lain", "kasih ide lain dong", "ada menu lain?", "resep lain dong", "5 resep lainnya",
        "kasih 10 lagi", "mau lagi", "lagi dong", "tambah 3 lagi", "ada ide yang berbeda?", "kasih 10 ide",
        "minta 7 resep", "ide baru dong", "ada pilihan lainnya ga", "coba kasih sepuluh menu lain"]],
    (["aku punya telur", "kasih 5 ide dari ayam"], "CARI_RESEP|KODE|ayam"),
    (["aku punya telur", "kasih 3 resep rendang"], "CARI_NAMA"),
    (["aku punya telur", "aku mau lagi nonton bola"], ""),
    (["kasih 10 ide"], "TETAP"),
    *[(["aku cuma punya telur", x], "TANYA_LANJUT|MODE: PENGANTAR") for x in [
        "coba telur ceplok", "telor ceplok", "yang telur ceplok aja", "mau telur mata sapi dong", "telur gulung deh",
        "aku mau bikin telur ceplok", "oke telur rebus 5 menit", "resep telur ceplok"]],
    (["aku cuma punya telur", "telur ceplok bisa pakai mentega?"], "TANYA_LANJUT|MODE: TANYA RESEP"),
    (["aku cuma punya telur", "telur ceplok garamnya berapa?"], "TANYA_LANJUT|MODE: TANYA RESEP"),
    (["aku cuma punya telur", "aku juga punya tahu"], "CARI_RESEP|KODE|telur,tahu"),
    (["aku cuma punya telur", "sama sosis"], "CARI_RESEP|KODE|telur,sosis"),
    (["aku punya tempe sama kecap", "tempe orek"], "TANYA_LANJUT|MODE: PENGANTAR"),
    (["mau masak ayam goreng mentega", "jeruk nipisnya bisa diganti apa?"], "TANYA_LANJUT|MODE: TANYA RESEP"),
    (["mau masak ayam goreng mentega", "menteganya bisa diganti apa?"], "TANYA_LANJUT|MODE: TANYA RESEP"),
    (["mau masak ayam goreng mentega", "kemirinya bisa diganti apa?"], "TANYA_LANJUT|KODE"),
    (["pengganti santan apa ya?"], "UMUM|MODE: TANYA UMUM"),
    (["daun salam bisa diganti apa?"], "UMUM|MODE: TANYA UMUM"),
    (["ganti ban mobil di mana?"], "TETAP"),
    (["ganti oli motor berapa?"], "TETAP"),
    (["aku ada sisa sayur kol udah lama, bisa jadi apa?"], "CARI_RESEP|KODE|kol"),
    (["aku mau ayam cbe gram, apa resepnya?"], "CARI_NAMA"),
    (["akhir bulan mau makanan yang murah, masak apa ya?"], "CARI_RESEP|KODE|"),
    (["mau masak yang cepat, ada ide?"], "CARI_RESEP|KODE|"),
    (["murah", "akhir bulan mau makanan yang murah, masak apa ya?", "ide lagi"], "LAINNYA|KODE|"),
    (["laptop murah apa ya?"], "TETAP"),
    (["aku punya tempe, mau yang cepat"], "CARI_RESEP|KODE|tempe"),
    (["telur 500 gram dimasak apa?"], "CARI_RESEP|KODE|telur"),
    (["obat flu apa?"], "TETAP"),
    (["ganti motor 250cc"], "TETAP"),
    (["kenapa mobilku mogok?"], "TETAP"),
]
for g, _ in BARU:
    uji[" >> ".join(g)] = g
hasil = {k: rute(g) for k, g in uji.items()}
ok = 0
for g, harap in BARU:
    r = hasil[" >> ".join(g)]
    ok += harap in r
    if harap not in r:
        print("BELUM:", g[-1], "| dapat", r, "| harap", harap)
print(ok, "dari", len(BARU), "sesuai harapan;", len(hasil), "kalimat")
