"""Demo chatbot resep (sangat sederhana).

    streamlit run app.py

LLM diatur lewat file .env (lihat .env.example).
"""
import streamlit as st

from src import llm
from src.chatbot import Chatbot

st.set_page_config(page_title="Chatbot Resep")


@st.cache_resource(show_spinner="Memuat data resep dan model...")
def muat_bot() -> Chatbot:
    bot = Chatbot()
    llm.panaskan()  # muat model LLM ke memori dulu supaya pesan pertama tidak lambat
    return bot


bot = muat_bot()
if "sesi" not in st.session_state:
    st.session_state.sesi = bot.sesi_baru()
    st.session_state.pesan = []

siap, info = llm.status()
if not siap:
    st.error(f"LLM belum siap: {info}")

for role, teks in st.session_state.pesan:
    st.chat_message(role).write(teks)

if pesan := st.chat_input("Tulis bahan yang kamu punya..."):
    st.chat_message("user").write(pesan)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Sebentar ya..."):
                jawaban = st.write_stream(st.session_state.sesi.jawab_stream(pesan))
        except Exception as e:  # mis. Ollama mati / API key salah
            jawaban = f"Terjadi kesalahan: {e}"
            st.write(jawaban)
    st.session_state.pesan += [("user", pesan), ("assistant", jawaban)]
