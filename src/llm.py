"""Pemanggilan LLM untuk menyusun jawaban chatbot (Tugas 5).

Pilihan diatur lewat file .env di folder proyek (lihat .env.example) atau variabel lingkungan:
    LLM_PROVIDER = anthropic | ollama | gemini
    LLM_MODEL    = nama model (default: lihat MODEL_BAWAAN)
    LLM_BANDING  = daftar model untuk notebook 07, format provider:nama dipisah koma
    LLM_EFFORT   = low | medium | high   (khusus anthropic, default low karena jawabannya pendek)
    ANTHROPIC_API_KEY / GEMINI_API_KEY = kunci API
    OLLAMA_URL   = alamat server Ollama (default http://localhost:11434)

Fungsi utama: generate(system, messages) -> teks jawaban.
Untuk memakai model lain: generate(system, messages, model=baca_model("gemini:gemini-3.5-flash-lite")).
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from . import ROOT


def _muat_env() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8-sig").splitlines():
        baris = baris.strip()
        if baris and not baris.startswith("#") and "=" in baris:
            k, v = baris.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_muat_env()
MODEL_BAWAAN = {"anthropic": "claude-opus-5-5", "ollama": "qwen2.5:7b", "gemini": "gemini-3.5-flash-lite"}
PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic").lower()
MODEL = os.environ.get("LLM_MODEL") or MODEL_BAWAAN.get(PROVIDER, "")
EFFORT = os.environ.get("LLM_EFFORT", "low")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


@dataclass(frozen=True)
class Model:
    provider: str
    nama: str

    def __str__(self) -> str:
        return f"{self.provider}:{self.nama}"


def baca_model(teks: str) -> Model:
    """'ollama:gemma3:4b' -> Model('ollama', 'gemma3:4b')."""
    provider, _, nama = teks.strip().partition(":")
    return Model(provider.lower(), nama or MODEL_BAWAAN.get(provider.lower(), ""))


UTAMA = Model(PROVIDER, MODEL)  # model yang dipakai app.py
MODEL_BANDING = [baca_model(t) for t in (
    os.environ.get("LLM_BANDING") or "ollama:gemma3:4b,ollama:qwen2.5:7b,gemini:gemini-3.5-flash-lite"
).split(",") if t.strip()]


def status(model: Model | None = None) -> tuple[bool, str]:
    """Cek apakah LLM siap dipakai. Mengembalikan (siap, keterangan)."""
    m = model or UTAMA
    if m.provider == "anthropic":
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return False, "Paket 'anthropic' belum terpasang (pip install anthropic)."
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            return False, "ANTHROPIC_API_KEY belum diisi di file .env."
        return True, f"anthropic / {m.nama} (effort {EFFORT})"
    if m.provider == "gemini":
        if not os.environ.get("GEMINI_API_KEY"):
            return False, "GEMINI_API_KEY belum diisi di file .env."
        return True, f"gemini / {m.nama}"
    if m.provider == "ollama":
        import requests
        try:
            tags = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3).json()
        except Exception:
            return False, f"Server Ollama tidak bisa dihubungi di {OLLAMA_URL}."
        if not any(t.get("name", "").startswith(m.nama) for t in tags.get("models", [])):
            return False, f"Model '{m.nama}' belum diunduh (ollama pull {m.nama})."
        return True, f"ollama / {m.nama}"
    return False, f"LLM_PROVIDER '{m.provider}' tidak dikenal (pakai anthropic, ollama, atau gemini)."


def generate(system: str, messages: list[dict], max_tokens: int | None = None, model: Model | None = None) -> str:
    """messages: [{"role": "user"|"assistant", "content": "..."}], pesan pertama harus user."""
    return generate_info(system, messages, max_tokens, model)["teks"]


def generate_info(system: str, messages: list[dict], max_tokens: int | None = None,
                  model: Model | None = None) -> dict:
    """Seperti generate(), ditambah detik (waktu satu permintaan yang berhasil, tanpa waktu tunggu kuota)
    dan terpotong (jawaban mencapai batas panjang)."""
    m = model or UTAMA
    if m.provider == "gemini":
        return _gemini(m.nama, system, messages, max_tokens or OLLAMA_OPSI["num_predict"])
    mulai = time.perf_counter()
    if m.provider == "anthropic":
        teks, terpotong = _anthropic(m.nama, system, messages, max_tokens or 16000)
    elif m.provider == "ollama":
        data = _ollama(m.nama, system, messages, max_tokens)
        teks, terpotong = data["message"]["content"].strip(), data.get("done_reason") == "length"
    else:
        raise ValueError(f"LLM_PROVIDER tidak dikenal: {m.provider}")
    return {"teks": teks, "detik": time.perf_counter() - mulai, "terpotong": terpotong}


# ---------------------------------------------------------------- Claude API
_client = None


def _anthropic(nama: str, system: str, messages: list[dict], max_tokens: int) -> tuple[str, bool]:
    global _client
    import anthropic
    if _client is None:
        _client = anthropic.Anthropic()
    response = _client.beta.messages.create(
        model=nama,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
        output_config={"effort": EFFORT},
        # Kalau model menolak karena filter keamanan, server mencoba ulang dengan model cadangan
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return "Maaf, permintaan ini tidak bisa saya jawab.", False
    teks = "".join(b.text for b in response.content if b.type == "text").strip()
    return teks, response.stop_reason == "max_tokens"


# ---------------------------------------------------------------- Gemini API (paket gratis Google AI Studio)
def _gemini(nama: str, system: str, messages: list[dict], max_tokens: int, coba: int = 5) -> dict:
    """Paket gratis membatasi jumlah permintaan per menit, jadi 429/5xx dicoba lagi setelah menunggu."""
    import requests
    body = {"model": nama, "messages": [{"role": "system", "content": system}, *messages],
            "temperature": OLLAMA_OPSI["temperature"], "max_tokens": max_tokens}
    for ke in range(coba):
        mulai = time.perf_counter()
        r = requests.post(GEMINI_URL, json=body, timeout=120,
                          headers={"Authorization": f"Bearer {os.environ['GEMINI_API_KEY']}"})
        detik = time.perf_counter() - mulai
        if r.status_code == 200:
            pilihan = r.json()["choices"][0]
            return {"teks": (pilihan["message"].get("content") or "").strip(), "detik": detik,
                    "terpotong": pilihan.get("finish_reason") == "length"}
        if r.status_code not in (429, 500, 502, 503, 504) or ke == coba - 1:
            break
        tunggu = r.headers.get("Retry-After", "")
        time.sleep(min(int(tunggu) if tunggu.isdigit() else 15 * (ke + 1), 60))
    raise RuntimeError(f"Gemini menjawab {r.status_code}: {r.text[:300]}")


# ---------------------------------------------------------------- Ollama
# Pengaturan Ollama supaya lebih cepat:
#  - keep_alive: model tetap di memori 30 menit, jadi pesan berikutnya tidak perlu memuat ulang model
#  - num_ctx: panjang konteks secukupnya (prompt kita sekitar 1.500-2.500 token)
#  - num_predict: batas panjang jawaban
OLLAMA_OPSI = {"temperature": 0.4, "num_ctx": 4096, "num_predict": 450}
OLLAMA_KEEP_ALIVE = "30m"


def _ollama_body(nama: str, system: str, messages: list[dict], stream: bool, max_tokens: int | None = None) -> dict:
    opsi = OLLAMA_OPSI | ({"num_predict": max_tokens} if max_tokens else {})
    return {"model": nama, "messages": [{"role": "system", "content": system}, *messages],
            "stream": stream, "options": opsi, "keep_alive": OLLAMA_KEEP_ALIVE}


def _ollama(nama: str, system: str, messages: list[dict], max_tokens: int | None = None) -> dict:
    import requests
    r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=300,
                      json=_ollama_body(nama, system, messages, False, max_tokens))
    r.raise_for_status()
    return r.json()


def generate_stream(system: str, messages: list[dict]):
    """Seperti generate(), tetapi menghasilkan potongan teks satu per satu (dipakai app.py supaya jawaban
    langsung muncul sedikit demi sedikit). Untuk Claude dan Gemini API jawaban dikirim sekaligus."""
    if PROVIDER != "ollama":
        yield generate(system, messages)
        return
    import requests
    with requests.post(f"{OLLAMA_URL}/api/chat", timeout=300, stream=True,
                       json=_ollama_body(MODEL, system, messages, True)) as r:
        r.raise_for_status()
        for baris in r.iter_lines():
            if not baris:
                continue
            data = json.loads(baris)
            potong = data.get("message", {}).get("content", "")
            if potong:
                yield potong
            if data.get("done"):
                break


def panaskan(model: Model | None = None) -> None:
    """Muat model Ollama ke memori lebih dulu supaya pesan pertama tidak lambat."""
    m = model or UTAMA
    if m.provider != "ollama":
        return
    import requests
    try:
        requests.post(f"{OLLAMA_URL}/api/generate", timeout=120,
                      json={"model": m.nama, "prompt": "", "keep_alive": OLLAMA_KEEP_ALIVE})
    except Exception:
        pass


def lepaskan(model: Model) -> None:
    """Keluarkan model Ollama dari memori supaya model berikutnya muat di GPU."""
    if model.provider != "ollama":
        return
    import requests
    try:
        requests.post(f"{OLLAMA_URL}/api/generate", timeout=60, json={"model": model.nama, "keep_alive": 0})
    except Exception:
        pass
