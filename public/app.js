// Resepin — frontend tanpa build. Server tidak menyimpan percakapan: status sesi disimpan di localStorage.
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const md = s => DOMPurify.sanitize(marked.parse(s || "", { breaks: false }));
const simpanLS = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };
const bacaLS = (k, b) => { try { return JSON.parse(localStorage.getItem(k)) ?? b; } catch { return b; } };

const WARNA = { Ayam: "#B7792B", Sapi: "#8B3A2F", Kambing: "#6B4A2F", Ikan: "#2F6B66", "Udang & seafood": "#B5543A",
  Telur: "#9C7A12", Tahu: "#7A6A4F", Tempe: "#5E5E2C" };
const kat1 = k => (k || "").split(";")[0].trim();
const titikKat = k => `<i class="dot" style="background:${WARNA[kat1(k)] || "#7D625D"}"></i>`;
const IK = {
  cek: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>',
  troli: '<svg viewBox="0 0 24 24"><path d="M3 4h2l2 11h11l2-8H6"/><circle cx="9" cy="19" r="1"/><circle cx="17" cy="19" r="1"/></svg>',
  kanan: '<svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>',
  kiri: '<svg viewBox="0 0 24 24"><path d="M15 6l-6 6 6 6"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7L7 17"/></svg>',
  hati: '<svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>',
  kirim: '<svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
  cari: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/></svg>',
  topi: '<svg viewBox="0 0 24 24"><path d="M7 14a4 4 0 1 1 2-7.5 4 4 0 0 1 6 0A4 4 0 1 1 17 14v5H7zM7 17h10"/></svg>',
  wajan: '<svg viewBox="0 0 24 24"><path d="M3 11h14a7 7 0 0 1-14 0zM17 12l5-2"/></svg>',
  cabai: '<svg viewBox="0 0 24 24"><path d="M6 8c5-1 10 3 12 9 1 3-1 4-3 3-5-3-8-7-9-12zM6 8c0-2 1-4 3-4"/></svg>',
  logo: '<svg viewBox="0 0 24 24"><path d="M4 13h16a8 8 0 0 1-16 0zM12 3c1.8 1.8 1.8 4.7 0 6.5-1.8-1.8-1.8-4.7 0-6.5z"/></svg>',
};

// foto ilustrasi per masakan (bukan foto resep aslinya); kalau berkasnya belum ada, kotak warna tetap tampil
const fotoHTML = (src, cls = "") => `<span class="foto ${cls}">${src ? `<img src="${src}" alt="" loading="lazy" onerror="this.remove()">` : ""}</span>`;
const ikonResep = r => `<div class="ikon-baris"><span>${IK.topi}${esc(r.kesulitan || "-")}</span>${r.metode ? `<span>${IK.wajan}${esc(r.metode.split(",")[0])}</span>` : ""}${r.pedas >= 2 ? `<span class="pedas">${IK.cabai}pedas</span>` : ""}</div>`;

let INFO = { jumlah_resep: 14942, kategori: {}, llm_aktif: false };
let sesi = bacaLS("ad_sesi", {});
let pesan = bacaLS("ad_pesan", []);
let cid = bacaLS("ad_cid", null) || Date.now();     // id percakapan yang sedang dibuka
let riwayat = bacaLS("ad_riwayat", []);              // percakapan lama, terbaru dulu, maks. 20 (hanya di browser ini)
let tersimpan = bacaLS("ad_simpan", {});
let sibuk = false;

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}

// ---------------------------------------------------------------- sidebar
const LABEL_PREF = p => [p?.mudah && "yang simpel", p?.terbatas && "hanya bahan ini", p?.suka_pedas && "suka pedas",
  p?.pedas_maks === 0 && "tidak pedas", p?.pedas_maks > 0 && "tidak terlalu pedas", ...(p?.tanpa_alat || []).map(a => "tanpa " + a)].filter(Boolean);

function renderSidebar() {
  // bahan disimpan per percakapan (sesi), jadi ditampilkan di atas chat dan di riwayat, bukan di sidebar
  $("#side-state").innerHTML = riwayat.length ? `<div class="grup">Riwayat</div><div class="riwayat">${riwayat.slice(0, 12).map(itemRiwayat).join("")}</div>` : "";
  $("#nav-simpan").textContent = Object.keys(tersimpan).length || "";
}

// bahan, pantangan dan preferensi percakapan yang sedang dibuka
function bahanChat() {
  const bahan = sesi.bahan || [], hindar = [...new Set([...(sesi.dihindari || []), ...(sesi.alergi || [])])], pref = LABEL_PREF(sesi.pref);
  if (!bahan.length && !hindar.length) return "";
  const chip = (x, c = "") => `<span class="chip ${c}">${esc(x)}</span>`;
  return `<div class="bahan-chat kolom"><span class="lbl">Bahan di chat ini</span>${bahan.map(x => chip(x)).join("")}${hindar.map(x => chip(x, "coret")).join("")}${pref.map(x => chip(x, "pref")).join("")}
    <span class="tip">Ketik "tambah telur" untuk menambah. "Aku punya …" mengganti daftar.</span></div>`;
}

// ---------------------------------------------------------------- chat

function kartuHTML(m) {
  if (!m.kartu?.length) return "";
  let html = m.judul_daftar ? `<div class="kelompok">${esc(m.judul_daftar)}</div>` : "", grup = null;
  const punya = m.bahan || [];
  const baris = (k, i) => {
    // titik kecocokan: satu titik per bahanmu, terisi bila dipakai resep ini
    const tak = new Set(k.tidak_dipakai || []);
    const titik = Array.isArray(k.tidak_dipakai) && punya.length
      ? `<span class="titik" aria-label="${punya.length - tak.size} dari ${punya.length} bahanmu dipakai"><span>${punya.map(b => `<i class="${tak.has(b) ? "" : "ya"}"></i>`).join("")}</span>${punya.length - tak.size}/${punya.length}</span>` : "";
    const status = !Array.isArray(k.kurang) ? "" : k.kurang.length
      ? `<span class="nota"><b>Kurang ${k.kurang.length}</b>${esc(k.kurang.slice(0, 4).join(", "))}${k.kurang.length > 4 ? ", …" : ""}</span>`
      : `<span class="siap">${IK.cek}Bisa langsung dimasak</span>`;
    return `<button class="baris ada-thumb" data-nomor="${k.nomor || ""}" data-id="${k.id}"><span class="no">${k.nomor || i + 1}</span>${fotoHTML(k.foto, "thumb")}
      <span><span class="judul">${esc(k.judul)}</span><span class="meta" style="display:block">${esc([k.kesulitan, k.metode, k.n_bahan + " bahan"].filter(Boolean).join(" · "))}</span></span>
      <span class="kanan">${titik || "Buka"}${titik ? "" : IK.kanan}</span>${status ? `<span class="status-baris">${status}</span>` : ""}</button>`;
  };
  const kelompok = m.kartu.some(k => k.kelompok_judul);
  let isi = [];
  for (const k of m.kartu) {
    if (kelompok && k.kelompok_judul !== grup) {
      if (isi.length) html += `<div class="daftar">${isi.join("")}</div>`;
      isi = []; grup = k.kelompok_judul;
      html += `<div class="kelompok">${esc(grup)}</div>`;
    }
    isi.push(baris(k, isi.length));
  }
  html += `<div class="daftar">${isi.join("")}</div>`;
  return html + `<div class="catatan">Pilih resep untuk membuka langkahnya, atau ketik "ide lagi" untuk pilihan lain</div>`;
}

function pesanHTML(m) {
  if (m.dari === "user") return `<div class="msg-user">${esc(m.teks)}</div>`;
  const teks = m.teks.replace(/_Ketik nomornya[^_]*_/, "");  // diganti catatan di bawah kartu
  return `<div class="msg-bot"><span class="mark" aria-hidden="true">${IK.logo}</span><div><div class="md">${md(teks)}</div>${kartuHTML(m)}</div></div>`;
}

function saranChat() {
  const akhir = [...pesan].reverse().find(m => m.dari === "bot");
  if (!akhir) return [];
  if (akhir.kartu?.length) return ["Resep nomor 1", "Ide lagi", "Yang tidak pedas", "Lihat semua resep"];
  if (akhir.resep_dibuka) return ["Bahan bisa diganti apa?", "Bisa tanpa cabai?", "Ide lagi"];
  return ["Aku punya telur dan tempe", "Mau masak ayam goreng mentega"];
}

function viewChat() {
  setNav("chat");
  const main = $("#main");
  if (!pesan.length) {
    main.innerHTML = `<div class="chat"><div class="beranda kolom">
      <h1>Masak apa hari ini?</h1>
      <p>Sebutkan bahan yang ada di dapurmu atau masakan yang mau dibuat; aku carikan dari ${INFO.jumlah_resep.toLocaleString("id-ID")} resep Cookpad dan tandai bahan yang masih kurang.</p>
      ${komposer("Tulis bahan yang kamu punya")}
      <div class="contoh">
        ${[["Dari bahan", "aku punya ayam, kentang, sama wortel"], ["Dengan preferensi", "punya udang dan jagung, jangan pedes ya"],
          ["Ada alergi", "aku alergi udang, punya tahu dan sawi"], ["Nama masakan", "mau masak ayam goreng mentega"]]
          .map(([j, t]) => `<button data-kirim="${esc(t)}"><small>${j}</small><span>${esc(t)}</span></button>`).join("")}
      </div>
    </div></div>`;
  } else {
    main.innerHTML = `${bahanChat()}
      <div class="chat"><div class="pesan-list kolom" id="pesan-list">${pesan.map(pesanHTML).join("")}</div>
      <div class="komposer-wrap">${komposer("Tulis pesan", saranChat())}</div></div>`;
  }
  pasangKomposer();
  window.scrollTo(0, document.body.scrollHeight);
}

function komposer(ph, saran = []) {
  const beranda = !pesan.length;
  return `<div class="komposer${beranda ? "" : " kolom"}">${saran.length ? `<div class="saran">${saran.map(s => `<button class="pil" data-kirim="${esc(s)}">${esc(s)}</button>`).join("")}</div>` : ""}
    <form class="input" id="form"><input id="masukan" autocomplete="off" maxlength="500" placeholder="${ph}" aria-label="Pesan">
    <button class="kirim" ${sibuk ? "disabled" : ""} aria-label="Kirim">${IK.kirim}</button></form>
    </div>`;
}

function pasangKomposer() {
  $("#form").onsubmit = e => { e.preventDefault(); kirim($("#masukan").value); };
  if (matchMedia("(min-width: 861px)").matches) $("#masukan").focus();
}

async function kirim(teks) {
  teks = (teks || "").trim();
  if (!teks || sibuk) return;
  if (teks === "Lihat semua resep") { location.hash = "#/resep"; return; }
  sibuk = true;
  pesan.push({ dari: "user", teks });
  // pushState tidak memicu hashchange, jadi indikator "Mencari resep…" langsung punya tempat
  if (route().nama !== "chat") history.pushState(null, "", "#/tanya");
  viewChat();
  const list = $("#pesan-list");
  list?.insertAdjacentHTML("beforeend", `<div class="msg-bot" id="tunggu" role="status"><span class="mark" aria-hidden="true">${IK.logo}</span><div class="menunggu">Mencari resep…</div></div>`);
  window.scrollTo(0, document.body.scrollHeight);
  try {
    const r = await api("/api/chat", { pesan: teks, sesi });
    sesi = r.sesi;
    pesan.push({ dari: "bot", teks: r.teks, kartu: r.kartu, judul_daftar: r.judul_daftar, mode: r.mode, resep_dibuka: r.resep_dibuka, bahan: [...(sesi.bahan || [])] });
  } catch (e) {
    pesan.push({ dari: "bot", teks: "Server tidak bisa dihubungi. Kirim ulang pesanmu sebentar lagi." });
  }
  sibuk = false;
  simpanLS("ad_sesi", sesi); simpanLS("ad_pesan", pesan.slice(-40)); simpanRiwayat();
  renderSidebar(); if (route().nama === "chat") viewChat();
}

const waktu = w => new Date(w).toLocaleString("id-ID", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const itemRiwayat = r => `<div class="riwayat-item ${r.id === cid ? "aktif" : ""}"><button data-riwayat="${r.id}"><span>${esc(r.judul)}</span><small>${esc([(r.sesi?.bahan || []).join(", "), waktu(r.waktu)].filter(Boolean).join(" · "))}</small></button>
  <button class="hapus" data-hapus-riwayat="${r.id}" aria-label="Hapus percakapan ini">${IK.x}</button></div>`;

function simpanRiwayat() {
  if (!pesan.length) return;
  const judul = (pesan.find(m => m.dari === "user")?.teks || "Percakapan").slice(0, 60);
  riwayat = [{ id: cid, judul, waktu: Date.now(), sesi, pesan: pesan.slice(-40) }, ...riwayat.filter(r => r.id !== cid)].slice(0, 20);
  simpanLS("ad_riwayat", riwayat); simpanLS("ad_cid", cid);
}

function bukaRiwayat(id) {
  const r = riwayat.find(x => x.id === id);
  if (!r || sibuk) return;
  cid = r.id; sesi = r.sesi; pesan = r.pesan;
  simpanLS("ad_sesi", sesi); simpanLS("ad_pesan", pesan); simpanLS("ad_cid", cid);
  renderSidebar(); if (route().nama === "chat") viewChat(); else location.hash = "#/tanya";
}

function hapusRiwayat(id) {
  riwayat = riwayat.filter(x => x.id !== id); simpanLS("ad_riwayat", riwayat);
  if (id === cid) { cid = Date.now(); sesi = {}; pesan = []; simpanLS("ad_sesi", sesi); simpanLS("ad_pesan", pesan); simpanLS("ad_cid", cid); }
  renderSidebar(); if (route().nama === "chat") viewChat();
}

function percakapanBaru() {
  if (sibuk) return;
  simpanRiwayat(); cid = Date.now(); simpanLS("ad_cid", cid);
  sesi = {}; pesan = []; simpanLS("ad_sesi", sesi); simpanLS("ad_pesan", pesan);
  renderSidebar(); if (route().nama === "chat") viewChat(); else location.hash = "#/tanya";
}

// Dari halaman detail: jadikan resep ini "resep nomor 1" di sesi, lalu minta asisten membukanya.
function bukaDiChat(id, tanya) {
  if (sibuk) return;
  // percakapan baru khusus resep ini, supaya tidak menumpuk di percakapan lama; bahan & preferensi dibawa
  const lama = sesi;
  simpanRiwayat(); cid = Date.now(); pesan = [];
  // ditampilkan juga diisi: tanpa itu chatbot menganggap belum ada resep yang sedang dibahas
  sesi = { bahan: lama.bahan, dihindari: lama.dihindari, alergi: lama.alergi, pref: lama.pref,
    resep_terakhir: [id], resep_dibahas: id, ditampilkan: [id] };
  kirim(tanya || "resep nomor 1");
}

// ---------------------------------------------------------------- katalog
const kat = { q: "", kategori: "", kesulitan: "", pedas: 0, cocok: false, items: [], total: 0 };

function kartuResep(r) {
  const cocok = r.dari ? `<span class="titik"><span>${Array.from({ length: r.dari }, (_, i) => `<i class="${i < r.cocok ? "ya" : ""}"></i>`).join("")}</span>${r.cocok}/${r.dari} bahanmu</span>` : "";
  return `<article class="kartu f">${fotoHTML(r.foto)}<div class="badan"><span class="kat-teks">${titikKat(r.kategori)}${esc(kat1(r.kategori) || "Lainnya")}</span>
    <h2><a href="#/resep/${r.id}">${esc(r.judul)}</a></h2>${ikonResep(r)}${cocok}</div>${tombolHati(r)}</article>`;
}
const tombolHati = r => `<button class="hati" data-simpan="${r.id}" aria-pressed="${!!tersimpan[r.id]}" aria-label="Simpan ${esc(r.judul)}">${IK.hati}</button>`;

async function muatKatalog(tambah = false) {
  const p = new URLSearchParams({ q: kat.q, kategori: kat.kategori, kesulitan: kat.kesulitan, pedas: kat.pedas, mulai: tambah ? kat.items.length : 0, n: 24 });
  // cocokkan: isi kotak cari dibaca sebagai bahan; kalau kosong, pakai bahan dari chat yang sedang dibuka
  if (kat.cocok) { p.set("bahan", kat.q.trim() || (sesi.bahan || []).join(",")); p.set("q", ""); }
  const r = await api("/api/resep?" + p);
  kat.items = tambah ? kat.items.concat(r.items) : r.items; kat.total = r.total; kat.bahan = r.bahan || [];
  for (const x of r.items) if (tersimpan[x.id]) tersimpan[x.id] = x;
  renderKatalog();
}

function viewKatalog() {
  setNav("resep");
  const kats = Object.entries(INFO.kategori);
  $("#main").innerHTML = `<div class="kepala"><h1>Semua Resep</h1><p>Masakan rumahan dari Cookpad${kat.pedas ? " · yang pedas" : ""}${kat.kategori.includes(",") ? " · " + esc(kat.kategori.replace(",", " dan ")) : ""}</p></div>
  <div class="isi"><div class="cari-baris"><label class="cari">${IK.cari}<input id="q" placeholder="${kat.cocok ? "Tulis bahanmu: ayam, tempe, tahu" : "Cari masakan atau bahan"}" aria-label="Cari resep" value="${esc(kat.q)}"></label>
    <button class="btn" id="cocok" aria-pressed="${kat.cocok}">Cocokkan dengan bahanku</button></div>
    <p class="meta" id="cocok-info" hidden></p>
    <div class="kategori" role="group" aria-label="Kategori"><button class="kat" data-kat="" aria-pressed="${!kat.kategori && !kat.pedas}">Semua</button>
      ${kats.map(([k, n]) => `<button class="kat" data-kat="${esc(k)}" aria-pressed="${kat.kategori === k}">${esc(k)} <small>${n.toLocaleString("id-ID")}</small></button>`).join("")}</div>
    <div class="filter"><select id="kesulitan" aria-label="Kesulitan"><option value="">Semua kesulitan</option>${["mudah", "sedang", "sulit"].map(k => `<option ${kat.kesulitan === k ? "selected" : ""}>${k}</option>`).join("")}</select>
      <span class="info" id="info-kat"></span></div>
    <div id="hasil-kat"><div class="grid">${'<div class="kerangka" style="height:260px"></div>'.repeat(6)}</div></div></div>`;
  let tunda;
  $("#q").oninput = e => { clearTimeout(tunda); tunda = setTimeout(() => { kat.q = e.target.value; muatKatalog(); }, 300); };
  $("#kesulitan").onchange = e => { kat.kesulitan = e.target.value; muatKatalog(); };
  $("#cocok").onclick = () => {
    if (!kat.cocok && !kat.q.trim() && !(sesi.bahan || []).length) { const p = $("#cocok-info"); p.hidden = false; p.textContent = "Tulis bahanmu di kotak cari dulu, misalnya: ayam, tempe, tahu"; return; }
    kat.cocok = !kat.cocok; viewKatalog();
  };
  document.querySelectorAll("[data-kat]").forEach(b => b.onclick = () => { kat.kategori = b.dataset.kat; kat.pedas = 0; viewKatalog(); });
  muatKatalog().catch(() => $("#hasil-kat").innerHTML = `<div class="kosong">Resep gagal dimuat. Periksa koneksi lalu buka halaman ini lagi.</div>`);
}

function renderKatalog() {
  const el = $("#hasil-kat"); if (!el) return;
  $("#info-kat").innerHTML = `<b>${kat.total.toLocaleString("id-ID")}</b> resep` +
    (kat.cocok ? `, diurutkan dari yang paling banyak memakai ${esc((kat.bahan || []).join(", "))}` : "");
  el.innerHTML = kat.items.length ? `<div class="grid">${kat.items.map(kartuResep).join("")}</div>` +
    (kat.items.length < kat.total ? `<div class="muat"><button class="btn" id="lagi">Tampilkan lagi · ${kat.items.length.toLocaleString("id-ID")} dari ${kat.total.toLocaleString("id-ID")}</button></div>` : "")
    : `<div class="kosong">Tidak ada resep yang cocok. Coba kata lain atau pilih kategori Semua.</div>`;
  const lagi = $("#lagi"); if (lagi) lagi.onclick = () => muatKatalog(true);
}

function viewTersimpan() {
  setNav("tersimpan");
  const xs = Object.values(tersimpan);
  $("#main").innerHTML = `<div class="kepala"><h1>Tersimpan</h1></div>
    <div class="isi">${xs.length ? `<div class="grid">${xs.map(kartuResep).join("")}</div>` : `<div class="kosong">Belum ada resep tersimpan. Tekan ikon hati di kartu resep untuk menyimpannya.</div>`}</div>`;
}

// ---------------------------------------------------------------- beranda (dashboard pengantar)
let BERANDA = null;            // data /api/beranda, sama sepanjang hari
const SEMUA = {};              // resep yang tampil di beranda, untuk tombol hati
const angka = n => n.toLocaleString("id-ID");

async function viewBeranda() {
  setNav("beranda");
  const main = $("#main");
  if (!BERANDA) {
    // gagal sekali dicoba lagi: server Vercel bisa gagal saat baru menyala
    main.innerHTML = `<div class="hero"><div class="hero-teks"><div class="kerangka" style="height:180px"></div></div></div>`;
    try { BERANDA = await api("/api/beranda").catch(() => new Promise(r => setTimeout(r, 1500)).then(() => api("/api/beranda"))); } catch { main.innerHTML = `<div class="isi"><div class="kosong">Beranda gagal dimuat. Periksa koneksi lalu muat ulang halaman.</div></div>`; return; }
    if (route().nama !== "beranda") return;
  }
  const B = BERANDA;
  for (const r of [...B.hero, ...B.hari_ini, ...B.pilihan.flatMap(k => k.resep)]) SEMUA[r.id] = r;
  // dua lajur foto bergeser berlawanan arah; isi digandakan supaya putarannya menyambung tanpa jeda
  const slide = r => `<a class="slide" href="#/resep/${r.id}"><img src="${r.foto}" alt="" loading="lazy" onerror="this.remove()"><span>${esc(r.judul)}</span></a>`;
  const lajur = (xs, balik) => `<div class="lajur${balik ? " balik" : ""}" aria-hidden="true">${[...xs, ...xs].map(slide).join("")}</div>`;
  const separuh = Math.ceil(B.hero.length / 2);
  main.innerHTML = `<div class="dash">
    <section class="hero">
      <div class="hero-teks">
        <h1>Punya bahan apa di dapur?</h1>
        <p>Sebutkan isi kulkasmu. Asisten mencarikan resep dari ${angka(INFO.jumlah_resep)} masakan rumahan Cookpad dan mencatat bahan yang masih harus dibeli.</p>
        <form class="input" id="form-hero"><input id="masukan-hero" autocomplete="off" maxlength="500" placeholder="Contoh: ayam, kentang, wortel" aria-label="Bahan yang kamu punya">
          <button class="kirim" aria-label="Tanya asisten">${IK.kirim}</button></form>
        <div class="hero-cta"><a class="btn utama" href="#/tanya">Tanya Asisten</a><a class="btn" href="#/resep">Lihat semua resep</a></div>
      </div>
      <div class="marquee">${lajur(B.hero.slice(0, separuh))}${lajur(B.hero.slice(separuh), true)}</div>
    </section>

    <section class="seksi"><div class="seksi-kepala"><div><h2>Resep pilihan</h2><p>Kumpulan resep untuk masakan hari ini</p></div></div>
      <div class="koleksi">${B.pilihan.map(k => `<a class="kol" href="#/resep?${k.filter}"><span class="mozaik">${k.resep.map(r => fotoHTML(r.foto)).join("")}</span>
        <span class="jumlah">${angka(k.jumlah)} resep</span><b>${esc(k.nama)}</b></a>`).join("")}</div></section>

    <section class="seksi"><div class="seksi-kepala"><div><h2>Kategori</h2><p>Pilih bahan utama</p></div><a class="lihat" href="#/resep">Semua kategori${IK.kanan}</a></div>
      <div class="kat-bulat">${B.kategori.map(k => `<a href="#/resep?kategori=${encodeURIComponent(k.nama)}">${fotoHTML(k.foto)}<span>${esc(k.nama.replace(" & seafood", ""))}<small>${angka(k.jumlah)}</small></span></a>`).join("")}</div></section>

    <section class="seksi"><div class="seksi-kepala"><div><h2>Cari resep</h2><p>Ketik nama masakan atau bahan</p></div><a class="lihat" href="#/resep">Lihat semua${IK.kanan}</a></div>
      <form class="cari-dash" id="form-cari"><label class="cari">${IK.cari}<input id="q-dash" placeholder="Rendang, sop iga, tahu isi" aria-label="Cari resep"></label><button class="btn utama">Cari</button></form>
      <div class="grid dua">${B.hari_ini.map(kartuResep).join("")}</div></section>

    <section class="seksi"><div class="ajak"><div><h2>Bingung mau masak apa?</h2><p>Ceritakan bahan, alergi, atau selera pedasmu. Asisten memilihkan resep dan menjawab pertanyaan soal langkahnya.</p></div>
      <a class="btn" href="#/tanya">Mulai tanya</a></div>
</section>
  </div>`;
  $("#form-hero").onsubmit = e => { e.preventDefault(); const t = $("#masukan-hero").value.trim(); if (t) kirim(t); else location.hash = "#/tanya"; };
  $("#form-cari").onsubmit = e => { e.preventDefault(); location.hash = "#/resep?q=" + encodeURIComponent($("#q-dash").value.trim()); };
}

// ---------------------------------------------------------------- detail
async function viewDetail(id) {
  setNav("resep");
  $("#main").innerHTML = `<div class="kepala"><a class="kembali" href="#/resep">${IK.kiri}Semua Resep</a></div><div class="isi"><div class="kerangka" style="height:240px"></div></div>`;
  let r;
  try { r = await api(`/api/resep/${id}`); } catch { $("#main").innerHTML = `<div class="kepala"><a class="kembali" href="#/resep">${IK.kiri}Semua Resep</a></div><div class="isi"><div class="kosong">Resep #${esc(id)} tidak ditemukan.</div></div>`; return; }
  const punya = sesi.bahan || [];
  const ada = b => punya.some(x => new RegExp(`\\b${x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i").test(b));
  const sub = b => /:\s*$/.test(b);
  const bahan = r.bahan.filter(b => !sub(b));
  // bumbu pokok dianggap selalu ada, sama seperti di chatbot (gula = gula pasir, lada = merica, minyak = minyak goreng);
  // frasa yang bukan bumbu pokok dibuang dulu: "selada air", "air jeruk", "gula merah", "minyak wijen", "lada hitam"
  const BUKAN = /selada air|air (jeruk|kelapa|asam|lemon|nipis|perasan|santan)|gula (merah|aren|jawa|palem)|minyak (wijen|zaitun)|lada hitam/gi;
  const POKOK = /\b(garam|gula|minyak|merica|lada|penyedap|bawang (merah|putih)|air)\b/i;
  const pokok = b => !ada(b) && POKOK.test(b.replace(BUKAN, ""));
  const kurang = bahan.filter(b => !pokok(b) && !(punya.length && ada(b)));
  const pedas = ["tidak pedas", "sedikit pedas", "pedas", "sangat pedas"][Math.min(r.pedas, 3)];
  const llm = INFO.llm_aktif;
  $("#main").innerHTML = `<div class="kepala"><a class="kembali" href="#/resep">${IK.kiri}Semua Resep</a></div>
  <div class="isi"><span class="kat-teks">${titikKat(r.kategori)}${esc(kat1(r.kategori) || "Resep")}</span>
    <h1 class="judul-resep">${esc(r.judul)}</h1>
    ${fotoHTML(r.foto, "detail-foto")}
    <div class="ringkas">${[r.kesulitan, pedas, `${r.n_bahan} bahan`, `${r.langkah.length} langkah`, r.metode].filter(Boolean).map(t => `<span>${esc(t)}</span>`).join("")}</div>
    <div class="aksi"><button class="btn utama" data-tanya="">${IK.kirim}Buka di chat</button>
      <button class="btn" id="simpan-detail" aria-pressed="false">${IK.hati}<span>${tersimpan[r.id] ? "Tersimpan" : "Simpan"}</span></button></div>
    <div class="detail"><div>
      <section class="panel"><h2>Bahan <small>${bahan.length} bahan</small></h2>
        <p class="legenda">${punya.length ? `<span><i class="cek ya">${IK.cek}</i>ada di chat ini (${esc(punya.join(", "))}): ${bahan.filter(ada).length}</span>` : ""}
          <span><i class="cek pokok">${IK.cek}</i>bumbu pokok, dianggap ada: ${bahan.filter(pokok).length}</span></p>
        <ul class="bahan-li">${r.bahan.map(b => sub(b) ? `<li class="sub">${esc(b.replace(/:\s*$/, ""))}</li>`
          : `<li><span class="cek ${ada(b) ? "ya" : pokok(b) ? "pokok" : ""}" role="img" aria-label="${ada(b) ? "ada di chat ini" : pokok(b) ? "bumbu pokok, dianggap ada" : "belum punya"}">${ada(b) || pokok(b) ? IK.cek : ""}</span>${esc(b)}</li>`).join("")}</ul>
        ${kurang.length ? `<div class="salin"><p>${punya.length ? `Belum punya ${kurang.length} bahan` : `Daftar belanja: ${kurang.length} bahan`}</p>
          <button class="btn" id="salin-belanja">Salin daftar belanja</button></div>` : ""}
      </section>
      <section class="panel tanya"><h2>Tanya tentang resep ini</h2>
        <p>${llm ? "Asisten menjawab dari isi resep ini." : "Asisten sedang tidak bisa menjawab. Langkah dan bahan tetap bisa dibuka di chat."}</p>
        <div class="saran">${["Bahannya bisa diganti apa?", "Bisa tanpa cabai?", "Garamnya berapa?"].map(t => `<button class="pil" data-tanya="${esc(t)}" ${llm ? "" : "disabled"}>${t}</button>`).join("")}</div>
      </section>
    </div>
    <div><section class="panel"><h2>Cara membuat <small>${r.langkah.length} langkah</small></h2><ol class="langkah-li">${r.langkah.map(l => `<li>${esc(l)}</li>`).join("")}</ol>
      <p class="meta" style="margin:16px 0 0">Takaran apa adanya dari Cookpad</p></section>
      <div class="serupa-judul">Resep serupa</div><div class="grid" id="serupa"></div></div>
    </div></div>`;
  const tombol = $("#simpan-detail");
  const segarkan = () => { tombol.setAttribute("aria-pressed", !!tersimpan[r.id]); tombol.querySelector("span").textContent = tersimpan[r.id] ? "Tersimpan" : "Simpan"; };
  segarkan(); tombol.onclick = () => { toggleSimpan(r); segarkan(); };
  const salin = $("#salin-belanja");
  if (salin) salin.onclick = async () => {
    try { await navigator.clipboard.writeText(`Belanja untuk ${r.judul}:\n` + kurang.map(b => "- " + b).join("\n")); salin.textContent = "Tersalin"; }
    catch { salin.textContent = "Gagal menyalin"; }
  };
  document.querySelectorAll("[data-tanya]").forEach(b => b.onclick = () => bukaDiChat(r.id, b.dataset.tanya));
  api("/api/resep?" + new URLSearchParams({ q: r.judul, n: 3 })).then(s => {
    $("#serupa").innerHTML = s.items.filter(x => x.id !== r.id).slice(0, 2).map(kartuResep).join("");
  }).catch(() => {});
  window.scrollTo(0, 0);
}

function toggleSimpan(r) {
  if (tersimpan[r.id]) delete tersimpan[r.id];
  else tersimpan[r.id] = { id: r.id, judul: r.judul, kategori: r.kategori, kesulitan: r.kesulitan, metode: r.metode, n_bahan: r.n_bahan, n_langkah: r.n_langkah, pedas: r.pedas, foto: r.foto };
  simpanLS("ad_simpan", tersimpan); renderSidebar();
}

// ---------------------------------------------------------------- router & event
function route() {
  const [h, q] = location.hash.replace(/^#\/?/, "").split("?");
  const m = h.match(/^resep\/(\d+)$/);
  if (m) return { nama: "detail", id: +m[1] };
  return { nama: { resep: "resep", tersimpan: "tersimpan", tanya: "chat" }[h] || "beranda", q: new URLSearchParams(q || "") };
}
function setNav(n) {
  $("#fab").hidden = n === "chat";
  document.querySelectorAll("[data-nav]").forEach(a => { a.classList.toggle("aktif", a.dataset.nav === n); a.toggleAttribute("aria-current", a.dataset.nav === n); });
  menu(false);
}
// HP: sidebar menjadi lembar menu
function menu(buka) {
  document.body.classList.toggle("menu-buka", buka);
  $("#tirai").hidden = !buka;
  $("#buka-menu").setAttribute("aria-expanded", buka);
  if (buka) $("#tutup-menu").focus();
}
function render() {
  const r = route();
  if (r.nama === "detail") viewDetail(r.id);
  else if (r.nama === "resep") {
    // tautan dari beranda (koleksi, kategori, cari) membawa filter di URL: #/resep?kategori=Ayam
    if ([...r.q.keys()].length) { Object.assign(kat, { q: r.q.get("q") || "", kategori: r.q.get("kategori") || "", kesulitan: r.q.get("kesulitan") || "", pedas: +r.q.get("pedas") || 0, cocok: false }); history.replaceState(null, "", "#/resep"); }
    viewKatalog();
  }
  else if (r.nama === "chat") viewChat();
  else if (r.nama === "tersimpan") viewTersimpan();
  else viewBeranda();
}

document.addEventListener("click", e => {
  const t = e.target.closest("[data-kirim],[data-simpan],[data-riwayat],[data-hapus-riwayat],.baris");
  if (!t) return;
  if (t.dataset.riwayat) { menu(false); bukaRiwayat(+t.dataset.riwayat); }
  else if (t.dataset.hapusRiwayat) hapusRiwayat(+t.dataset.hapusRiwayat);
  else if (t.dataset.simpan) {
    e.preventDefault(); e.stopPropagation();
    const r = kat.items.find(x => x.id == t.dataset.simpan) || tersimpan[t.dataset.simpan] || SEMUA[t.dataset.simpan];
    if (r) { toggleSimpan(r); t.setAttribute("aria-pressed", !!tersimpan[r.id]); if (route().nama === "tersimpan") viewTersimpan(); }
  } else if (t.classList.contains("baris")) {
    t.dataset.nomor ? kirim(`resep nomor ${t.dataset.nomor}`) : (location.hash = `#/resep/${t.dataset.id}`);
  } else kirim(t.dataset.kirim);
});
$("#baru").onclick = $("#baru-mobile").onclick = () => { menu(false); percakapanBaru(); };
$("#buka-menu").onclick = () => menu(true);
$("#tutup-menu").onclick = $("#tirai").onclick = () => menu(false);
addEventListener("keydown", e => { if (e.key === "Escape" && document.body.classList.contains("menu-buka")) { menu(false); $("#buka-menu").focus(); } });
addEventListener("hashchange", render);

renderSidebar(); render();
api("/api/info").then(i => { INFO = i; renderSidebar(); if (["chat", "resep", "detail", "beranda"].includes(route().nama) && !sibuk) render(); })
  .catch(() => {});
