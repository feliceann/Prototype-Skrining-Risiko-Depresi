/**
 * script.js - hanya mengurus tampilan.
 * Semua perhitungan model (Logistic Regression) dilakukan di backend Python (app.py).
 */
const ARC_LENGTH = 282.74;           // panjang busur setengah lingkaran pada gauge
const LEVEL_COLORS = { high: "#dc2626", med: "#d97706", low: "#16a34a" };

const form = document.getElementById("screening-form");
const errorEl = document.getElementById("form-error");
const submitBtn = form.querySelector("button[type=submit]");
const downloadBtn = document.getElementById("download-btn");
const IDLE_DESC = "Isi data di sebelah kiri, lalu tekan tombol Analisis Risiko Sekarang untuk melihat hasil.";
let requestCounter = 0;              // mencegah hasil lama menimpa hasil baru
let lastResult = null;               // hasil prediksi terakhir (dipakai grafik sigmoid)
let lastPayload = null;              // isian form saat analisis dijalankan (dipakai untuk PDF)

function collectFormData() {
  // Ambil semua input berdasarkan atribut name (nama kolom dataset)
  const data = {};
  for (const el of form.querySelectorAll("input, select")) {
    if (!el.name) continue;
    if (el.type === "radio") {
      if (el.checked) data[el.name] = el.value;
    } else {
      data[el.name] = el.value;
    }
  }
  return data;
}

function renderResult(r) {
  lastResult = r;
  if (typeof refreshSigmoid === "function") refreshSigmoid();
  const arcEl = document.getElementById("gauge-arc");
  const badgeEl = document.getElementById("risk-badge");

  arcEl.style.strokeDashoffset = (ARC_LENGTH - r.probability * ARC_LENGTH).toFixed(2);
  arcEl.style.stroke = LEVEL_COLORS[r.level];
  animatePercent(r.percent);
  badgeEl.className = `risk-badge ${r.level}`;
  badgeEl.textContent = r.badge;
  document.getElementById("risk-desc").textContent = r.description;

  // Faktor kontributor utama (maksimal 3, dihitung di backend)
  document.getElementById("factors-box").hidden = false;
  downloadBtn.hidden = false;
  const list = document.getElementById("factors-list");
  list.innerHTML = "";
  if (r.factors.length === 0) {
    const li = document.createElement("li");
    li.textContent = "Tidak ditemukan faktor pemicu risiko yang dominan dari input Anda.";
    list.appendChild(li);
  } else {
    for (const f of r.factors) {
      const li = document.createElement("li");
      li.textContent = `${f.label}: ${f.value} (menaikkan estimasi risiko dibanding kondisi umum pada data)`;
      list.appendChild(li);
    }
  }

}

let percentTimer = null;
function animatePercent(target) {
  const out = document.getElementById("gauge-percent");
  clearInterval(percentTimer);
  const steps = 20;
  let i = 0;
  percentTimer = setInterval(() => {
    i++;
    out.textContent = `${Math.round((target * i) / steps)}%`;
    if (i >= steps) clearInterval(percentTimer);
  }, 25);
}

// Kembali ke keadaan awal: 0%, tanpa hasil (dipanggil saat halaman dibuka atau input diubah)
function resetResult() {
  if (!lastResult && !lastPayload) return;
  requestCounter++;                  // batalkan permintaan yang masih berjalan
  lastResult = null;
  lastPayload = null;
  clearInterval(percentTimer);
  const arcEl = document.getElementById("gauge-arc");
  const badgeEl = document.getElementById("risk-badge");
  arcEl.style.strokeDashoffset = ARC_LENGTH;
  document.getElementById("gauge-percent").textContent = "0%";
  badgeEl.className = "risk-badge idle";
  badgeEl.textContent = "BELUM DIANALISIS";
  document.getElementById("risk-desc").textContent = IDLE_DESC;
  document.getElementById("factors-box").hidden = true;
  downloadBtn.hidden = true;
  if (typeof refreshSigmoid === "function") refreshSigmoid();
}

// Nama tampilan tiap isian, dipakai untuk pesan "belum diisi"
const FIELD_LABELS = {
  Age: "Usia", Gender: "Jenis Kelamin", CGPA: "CGPA", Degree: "Jenjang / Program Studi",
  Academic_Pressure: "Tekanan Akademik", Study_Satisfaction: "Kepuasan Belajar",
  Sleep_Duration: "Durasi Tidur Harian", Dietary_Habits: "Pola Makan", Study_Hours: "Jam Belajar / Hari",
  Family_History: "Riwayat Keluarga", Financial_Stress: "Tekanan Finansial",
};

// Cari isian yang masih kosong (input angka, pilihan dropdown, dan tombol pilihan)
function findEmptyFields(data) {
  return Object.keys(FIELD_LABELS).filter((name) => !data[name] && data[name] !== 0);
}

async function runPrediction() {
  const payload = collectFormData();
  const empty = findEmptyFields(payload);
  if (empty.length > 0) {
    errorEl.textContent = "Mohon lengkapi dulu: " + empty.map((n) => FIELD_LABELS[n]).join(", ") + ".";
    errorEl.hidden = false;
    return;
  }
  const myRequest = ++requestCounter;
  submitBtn.disabled = true;
  try {
    const response = await fetch("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (myRequest !== requestCounter) return;   // ada permintaan yang lebih baru

    if (!response.ok) {
      errorEl.textContent = result.error || "Terjadi kesalahan.";
      errorEl.hidden = false;
      return;
    }
    errorEl.hidden = true;
    lastPayload = payload;
    renderResult(result);
  } catch (err) {
    errorEl.textContent = "Tidak dapat terhubung ke server. Pastikan app.py sedang berjalan.";
    errorEl.hidden = false;
  } finally {
    if (myRequest === requestCounter) submitBtn.disabled = false;
  }
}

async function downloadPdf() {
  if (!lastPayload) return;
  const label = downloadBtn.innerHTML;
  downloadBtn.disabled = true;
  downloadBtn.textContent = "Membuat PDF...";
  try {
    const response = await fetch("/download-pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(lastPayload),
    });
    if (!response.ok) throw new Error("bad response");
    const blob = await response.blob();
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    const name = `hasil-skrining-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}.pdf`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) {
    errorEl.textContent = "Gagal membuat PDF. Pastikan app.py sedang berjalan.";
    errorEl.hidden = false;
  } finally {
    downloadBtn.innerHTML = label;
    downloadBtn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  // Tidak ada prediksi otomatis: hasil baru muncul setelah tombol Analisis ditekan
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runPrediction();
  });
  // Jika input diubah setelah ada hasil, hasil lama dikosongkan agar tidak menyesatkan
  form.addEventListener("input", () => { errorEl.hidden = true; resetResult(); });
  form.addEventListener("change", () => { errorEl.hidden = true; resetResult(); });
  downloadBtn.addEventListener("click", downloadPdf);
});


/* =====================================================================
 * Menu garis tiga + halaman Visualisasi Data
 * ===================================================================== */
const menuBtn = document.getElementById("menu-btn");
const drawer = document.getElementById("drawer");
const overlay = document.getElementById("drawer-overlay");
const topbar = document.getElementById("topbar");
const views = {
  landing: document.getElementById("view-landing"),
  screening: document.getElementById("view-screening"),
  charts: document.getElementById("view-charts"),
};
let chartsLoaded = false;
let chartsData = null;
const SVG_NS = "http://www.w3.org/2000/svg";

function openDrawer() {
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
  menuBtn.setAttribute("aria-expanded", "true");
  overlay.hidden = false;
}

function closeDrawer() {
  drawer.classList.remove("open");
  drawer.setAttribute("aria-hidden", "true");
  menuBtn.setAttribute("aria-expanded", "false");
  overlay.hidden = true;
}

function showView(name) {
  for (const [key, el] of Object.entries(views)) el.hidden = key !== name;
  topbar.hidden = name === "landing";   // header & menu disembunyikan di halaman awal
  for (const link of document.querySelectorAll(".drawer-link")) {
    link.classList.toggle("active", link.dataset.view === name);
  }
  closeDrawer();
  window.scrollTo({ top: 0 });
  if (name === "charts") loadCharts();
}

document.getElementById("start-btn").addEventListener("click", () => showView("screening"));
menuBtn.addEventListener("click", openDrawer);
overlay.addEventListener("click", closeDrawer);
document.getElementById("drawer-close").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
for (const link of document.querySelectorAll(".drawer-link")) {
  link.addEventListener("click", () => showView(link.dataset.view));
}

async function loadCharts() {
  if (chartsLoaded) { refreshSigmoid(); return; }
  const loading = document.getElementById("charts-loading");
  const errBox = document.getElementById("charts-error");
  try {
    const response = await fetch("/api/visualisasi");
    if (!response.ok) throw new Error("bad response");
    chartsData = await response.json();
    chartsLoaded = true;
    loading.hidden = true;
    errBox.hidden = true;
    renderCharts(chartsData);
    document.getElementById("charts-content").hidden = false;
  } catch (err) {
    loading.hidden = true;
    errBox.textContent = "Gagal memuat data grafik. Pastikan app.py sedang berjalan.";
    errBox.hidden = false;
  }
}

/* ---------- helper pembuat elemen ---------- */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Batang dengan nilai positif/negatif (koefisien model)
function divergingRows(container, items, maxAbs) {
  for (const it of items) {
    const row = el("div", "bar-row");
    row.appendChild(el("div", "bar-label", it.label));
    const track = el("div", "bar-track diverging");
    const fill = el("div", "bar-fill " + (it.value >= 0 ? "pos" : "neg"));
    const width = Math.min(Math.abs(it.value) / maxAbs, 1) * 50;
    fill.style.width = width + "%";
    if (it.value < 0) fill.style.left = (50 - width) + "%";
    track.appendChild(fill);
    row.appendChild(track);
    row.appendChild(el("div", "bar-value", (it.value > 0 ? "+" : "") + it.value.toFixed(2)));
    container.appendChild(row);
  }
}

// Batang persentase (distribusi dataset)
function percentRows(container, items) {
  for (const it of items) {
    const row = el("div", "bar-row");
    row.appendChild(el("div", "bar-label", it.label));
    const track = el("div", "bar-track");
    const fill = el("div", "bar-fill");
    fill.style.width = it.percent + "%";
    track.appendChild(fill);
    row.appendChild(track);
    const val = el("div", "bar-value", it.percent.toFixed(1) + "%");
    val.appendChild(el("small", "", " (n=" + it.n.toLocaleString("id-ID") + ")"));
    row.appendChild(val);
    container.appendChild(row);
  }
}

function renderCharts(data) {
  // ----- A. Dataset (jika ada) -----
  const block = document.getElementById("dataset-block");
  block.innerHTML = "";
  const ds = data.dataset;
  const card = el("div", "card chart-card");
  if (!ds) {
    card.appendChild(el("h3", "chart-title", "Distribusi Data Mahasiswa"));
    card.appendChild(el("p", "chart-note",
      "Dataset belum ditemukan. Taruh file CSV (mis. Student Depression Dataset.csv) di folder data/ " +
      "lalu refresh halaman, maka grafik persentase depresi per kelompok akan muncul di sini."));
    block.appendChild(card);
  } else {
    card.appendChild(el("h3", "chart-title", "Distribusi Data Mahasiswa"));
    card.appendChild(el("p", "chart-note", "Sumber: " + ds.file));
    const stats = el("div", "stat-row");
    for (const [label, value] of [
      ["Total data", ds.total.toLocaleString("id-ID")],
      ["Terindikasi depresi", ds.depressed.toLocaleString("id-ID") + " (" + ds.percent_depressed + "%)"],
      ["Tidak depresi", ds.healthy.toLocaleString("id-ID")],
    ]) {
      const box = el("div", "stat-box");
      box.appendChild(el("span", "", label));
      box.appendChild(el("strong", "", value));
      stats.appendChild(box);
    }
    card.appendChild(stats);
    card.appendChild(el("p", "chart-note", "Persentase mahasiswa terindikasi depresi pada tiap kelompok:"));
    for (const chart of ds.charts) {
      card.appendChild(el("div", "chart-subtitle", chart.title));
      percentRows(card, chart.items);
    }
    block.appendChild(card);
  }

  // ----- B. Koefisien model -----
  const m = data.model;
  const allValues = [...m.numeric, ...m.categorical.flatMap((g) => g.items)].map((d) => Math.abs(d.value));
  const maxAbs = Math.max(...allValues, 0.01);

  const numBox = document.getElementById("numeric-chart");
  numBox.innerHTML = "";
  divergingRows(numBox, m.numeric, maxAbs);

  const catBox = document.getElementById("categorical-chart");
  catBox.innerHTML = "";
  for (const group of m.categorical) {
    catBox.appendChild(el("div", "chart-subtitle", group.title));
    divergingRows(catBox, group.items, maxAbs);
  }

  refreshSigmoid();
}

/* ---------- Kurva sigmoid ---------- */
function refreshSigmoid() {
  const box = document.getElementById("sigmoid-chart");
  if (!box || !chartsData) return;
  box.innerHTML = "";

  const W = 420, H = 230, L = 40, R = 14, T = 14, B = 34;
  const xMin = -6, xMax = 6;
  const sx = (x) => L + ((x - xMin) / (xMax - xMin)) * (W - L - R);
  const sy = (p) => T + (1 - p) * (H - T - B);
  const sigmoid = (z) => 1 / (1 + Math.exp(-z));

  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "sigmoid-chart-svg");

  const add = (tag, attrs, text) => {
    const n = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    svg.appendChild(n);
    return n;
  };

  // grid & label sumbu Y
  for (const p of [0, 0.25, 0.5, 0.75, 1]) {
    add("line", { x1: L, x2: W - R, y1: sy(p), y2: sy(p), stroke: "#e2e8f0" });
    add("text", { x: L - 6, y: sy(p) + 4, "text-anchor": "end", "font-size": 10, fill: "#64748b" }, Math.round(p * 100) + "%");
  }
  // label sumbu X
  for (const x of [-6, -3, 0, 3, 6]) {
    add("text", { x: sx(x), y: H - 14, "text-anchor": "middle", "font-size": 10, fill: "#64748b" }, x);
  }
  add("text", { x: (L + W - R) / 2, y: H - 2, "text-anchor": "middle", "font-size": 10, fill: "#64748b" }, "Skor model (logit)");

  // garis batas tingkat risiko
  const { rendah, tinggi } = chartsData.batas;
  for (const [p, color, label] of [[rendah, "#d97706", "batas sedang"], [tinggi, "#dc2626", "batas tinggi"]]) {
    add("line", { x1: L, x2: W - R, y1: sy(p), y2: sy(p), stroke: color, "stroke-dasharray": "4 4", "stroke-width": 1 });
    add("text", { x: W - R - 2, y: sy(p) - 3, "text-anchor": "end", "font-size": 9, fill: color }, `${label} (${Math.round(p * 100)}%)`);
  }

  // kurva
  let d = "";
  for (let i = 0; i <= 120; i++) {
    const x = xMin + (i / 120) * (xMax - xMin);
    d += (i === 0 ? "M" : "L") + sx(x).toFixed(1) + " " + sy(sigmoid(x)).toFixed(1) + " ";
  }
  add("path", { d, fill: "none", stroke: "#0d9488", "stroke-width": 2.5 });

  // titik input pengguna
  if (lastResult) {
    const z = Math.max(xMin, Math.min(xMax, lastResult.logit));
    const color = LEVEL_COLORS[lastResult.level];
    add("line", { x1: sx(z), x2: sx(z), y1: sy(lastResult.probability), y2: sy(0), stroke: color, "stroke-dasharray": "3 3" });
    add("circle", { cx: sx(z), cy: sy(lastResult.probability), r: 6, fill: color, stroke: "#fff", "stroke-width": 2 });
    const labelX = Math.min(Math.max(sx(z), L + 40), W - R - 40);
    add("text", { x: labelX, y: sy(lastResult.probability) - 11, "text-anchor": "middle", "font-size": 11, "font-weight": 700, fill: color }, `Anda: ${lastResult.percent}%`);
  }
  box.appendChild(svg);

  if (!lastResult) {
    box.appendChild(el("p", "chart-note", "Isi form di halaman Skrining Risiko untuk melihat posisi Anda pada kurva ini."));
  }
}
