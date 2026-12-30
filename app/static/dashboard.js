"use strict";

const $ = id => document.getElementById(id);
const rows = [...document.querySelectorAll("[data-route]")];
const format = new Intl.NumberFormat("id-ID", {maximumFractionDigits: 1});
const clock = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta", hourCycle: "h23", hour: "2-digit", minute: "2-digit", second: "2-digit"
});
const calendar = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta", year: "numeric", month: "short", day: "numeric"
});
const pad = n => String(n).padStart(2, "0");
const time = t => clock.format(t).replaceAll(".", ":");
const codes = {200: "OK", 404: "Not Found", 500: "Error", 502: "Bad Gateway",
               503: "Unavailable", 504: "Timeout"};
const httpLabel = code => code ? [code, codes[code]].filter(Boolean).join(" ") : "Gagal";
let reading = [], running = false, timer, toastTimer, startTime = null, page = 0;
let copiedText = "";

function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem("nadi." + key)) ?? fallback; }
  catch { return fallback; }
}
function write(key, value) {
  try { localStorage.setItem("nadi." + key, JSON.stringify(value)); }
  catch { /* Mode privat tetap berfungsi selama tab terbuka. */ }
}
const historyItems = read("log.v1", []);
function setIcon(node, name) {
  node.querySelector("use").setAttribute("href", "/static/icons.svg#" + name);
}
function setDark(enabled) {
  document.documentElement.classList.toggle("dark", enabled);
  setIcon($("theme"), enabled ? "Sun" : "Moon");
  $("theme").setAttribute("aria-label", enabled ? "Gunakan tema terang" : "Gunakan tema gelap");
}
function toast(text) {
  clearTimeout(toastTimer);
  $("toast").textContent = text;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => $("toast").hidden = true, 2600);
}
function showPill(node, ok, text) {
  node.className = "pill " + (ok ? "ok" : "bad");
  node.textContent = text;
}

// Satu pengukuran mencakup transfer seluruh isi respons sampai ke browser.
async function measure(route) {
  const start = performance.now();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 9000);
  try {
    const r = await fetch(route, {cache: "no-store", signal: controller.signal});
    const body = await r.text();
    const ms = Math.round((performance.now() - start) * 10) / 10;
    const type = r.headers.get("Content-Type") || "";
    let ok = r.status === 200;
    if (route === "/health") {
      try { ok = ok && JSON.parse(body).database === "connected"; }
      catch { ok = false; }
    } else if (route === "/metrics") {
      ok = ok && /^db_up [01]/m.test(body) && /^http_requests_total\{/m.test(body);
    } else {
      ok = ok && type.includes("text/html") && body.includes('id="overview"');
    }
    return {code: r.status, ok, body, type, ms};
  } catch (e) {
    return {code: 0, ok: false, ms: null, type: "", body: e.name === "AbortError"
      ? "Tidak ada respons dalam 9 detik." : "Tidak dapat terhubung ke server."};
  } finally { clearTimeout(timeout); }
}

function renderUptime() {
  if (startTime === null) { $("uptime").textContent = "--:--:--"; return; }
  const s = Math.max(0, Math.floor((performance.now() - startTime) / 1000));
  $("uptime").textContent = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map(pad).join(":");
}
function renderData() {
  const now = Date.now();
  const count = reading.filter(item => item.ok).length;
  const healthy = count === rows.length;
  $("hero").classList.toggle("bad", !healthy);
  setIcon($("seal"), healthy ? "Check" : "CircleAlert");
  $("health-title").textContent = healthy ? "Semua sistem normal" : "Terdapat gangguan";
  $("health-caption").textContent = count + " dari 3 endpoint merespons dengan baik.";
  $("latest").textContent = "Terakhir diperiksa " + time(now) + " WIB";
  rows.forEach((row, i) => {
    const value = reading[i];
    const label = !value.ok && value.code === 200 ? "Format salah" : httpLabel(value.code);
    showPill(row.querySelector(".pill"), value.ok, label);
    row.querySelector(".delay").textContent = value.ms === null ? "—" : format.format(value.ms) + " ms";
  });
  const times = reading.map(r => r.ms).filter(Number.isFinite);
  const avg = times.length ? times.reduce((a, b) => a + b, 0) / times.length : null;
  $("average").textContent = avg === null ? "—" : format.format(avg);
  const metrics = reading[2].ok ? reading[2].body : "";
  const uptime = metrics.match(/^app_uptime_seconds (\S+)/m);
  const totals = [...metrics.matchAll(/^http_requests_total\{[^}]*\} (\S+)/gm)];
  startTime = uptime ? performance.now() - 1000 * Number(uptime[1]) : null;
  renderUptime();
  $("total").textContent = totals.length
    ? format.format(totals.reduce((total, match) => total + Number(match[1]), 0)) : "—";

  // Tidak menyimpan isi halaman atau detail koneksi.
  historyItems.unshift({now, healthy, avg, results: reading.map(({code, ok, ms}) => ({code, ok, ms}))});
  historyItems.splice(100);
  write("log.v1", historyItems);
  renderHistory();
}
function schedule() {
  clearTimeout(timer);
  const seconds = Number($("interval").value);
  if (seconds > 0 && !document.hidden && !running) timer = setTimeout(refresh, seconds * 1000);
}
async function refresh(manual = false) {
  if (running) return;
  running = true;
  clearTimeout(timer);
  const button = $("refresh");
  button.disabled = true;
  button.classList.add("busy");
  button.setAttribute("aria-busy", "true");
  try {
    reading = await Promise.all(rows.map(row => measure(row.dataset.route)));
    renderData();
    if (manual) toast("Pemeriksaan selesai • " + time(Date.now()) + " WIB");
  } finally {
    running = false;
    button.disabled = false;
    button.classList.remove("busy");
    button.removeAttribute("aria-busy");
    schedule();
  }
}

function filtered() {
  const value = $("filter").value;
  return historyItems.filter(h => value === "all" || h.healthy === (value === "ok"));
}
function renderHistory() {
  const records = filtered();
  page = Math.max(0, Math.min(page, Math.ceil(records.length / 10) - 1));
  const start = page * 10;
  const target = $("records");
  target.replaceChildren();
  for (const record of records.slice(start, start + 10)) {
    const tr = target.insertRow();
    tr.insertCell().textContent = calendar.format(record.now) + ", " + time(record.now);
    const badge = document.createElement("span");
    showPill(badge, record.healthy, record.healthy ? "Normal" : "Gangguan");
    tr.insertCell().append(badge);
    record.results.forEach(r => {
      const td = tr.insertCell();
      td.textContent = (!r.ok && r.code === 200 ? "Format salah" : r.code || "Gagal")
        + (r.ms === null ? "" : " · " + format.format(r.ms) + " ms");
    });
    tr.insertCell().textContent = record.avg === null ? "—" : format.format(record.avg) + " ms";
  }
  $("empty").hidden = !!records.length;
  $("range").textContent = records.length
    ? (start + 1) + "–" + Math.min(start + 10, records.length) + " dari " + records.length : "0 hasil";
  $("prev").disabled = page === 0;
  $("next").disabled = start + 10 >= records.length;
  $("export").disabled = !records.length;
}
function exportCsv() {
  const csv = [["Waktu WIB", "Sistem", "/ HTTP", "/ ms", "/health HTTP", "/health ms",
                "/metrics HTTP", "/metrics ms", "Rata-rata ms"]];
  for (const h of filtered()) csv.push([
    calendar.format(h.now) + " " + time(h.now), h.healthy ? "Normal" : "Gangguan",
    ...h.results.flatMap(r => [r.code || "Gagal", r.ms ?? ""]), h.avg?.toFixed(1) ?? ""
  ]);
  const data = csv.map(row => row.map(v => '"' + String(v).replaceAll('"', '""') + '"').join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\uFEFF", data], {type:"text/csv;charset=utf-8"}));
  link.download = "Riwayat_Nadi.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 5000);
}
function showView() {
  const logs = location.hash === "#riwayat";
  $("heading").textContent = logs ? "Riwayat pemeriksaan" : "Ringkasan sistem";
  $("overview").hidden = logs;
  $("history").hidden = !logs;
  document.querySelectorAll("nav a").forEach(a => {
    if (a.hash === (logs ? "#riwayat" : "#ringkasan")) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (logs) { page = 0; renderHistory(); }
}
function detail(i) {
  const sample = reading[i];
  if (!sample) { toast("Tunggu sampai pemeriksaan pertama selesai."); return; }
  const route = rows[i].dataset.route;
  $("details-title").textContent = rows[i].dataset.title;
  $("endpoint").textContent = "GET " + route;
  $("open").href = route;
  $("elapsed").textContent = sample.ms === null ? "" : format.format(sample.ms) + " ms";
  $("type").textContent = sample.type || "Koneksi gagal";
  showPill($("http-status"), sample.ok, httpLabel(sample.code));
  copiedText = sample.body;
  $("response").textContent = sample.body;
  if (sample.type.includes("json")) {
    try { $("response").textContent = JSON.stringify(JSON.parse(sample.body), null, 2); }
    catch { /* Tetap tampilkan teks asli. */ }
  }
  $("copy").querySelector("span").textContent = "Salin respons";
  $("details").showModal();
  $("response").scrollTop = $("response").scrollLeft = 0;
}
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(copiedText);
    $("copy").querySelector("span").textContent = "Tersalin";
  } catch {
    const range = document.createRange();
    range.selectNodeContents($("response"));
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    $("copy").querySelector("span").textContent = "Tekan Ctrl+C";
  }
};
rows.forEach((row, i) => row.querySelector(".detail").onclick = () => detail(i));
document.querySelectorAll(".close").forEach(b => b.onclick = () => b.closest("dialog").close());
$("guide").onclick = () => $("help").showModal();
$("refresh").onclick = () => refresh(true);
$("theme").onclick = () => {
  const dark = !document.documentElement.classList.contains("dark");
  setDark(dark);
  write("dark", dark);
};
$("filter").onchange = () => { page = 0; renderHistory(); };
$("prev").onclick = () => { page--; renderHistory(); };
$("next").onclick = () => { page++; renderHistory(); };
$("export").onclick = exportCsv;
$("interval").onchange = () => {
  write("interval", $("interval").value);
  schedule();
  toast($("interval").value === "0" ? "Pemeriksaan otomatis dijeda." : "Interval pemeriksaan diperbarui.");
};
window.addEventListener("hashchange", showView);
document.addEventListener("visibilitychange", schedule);
$("interval").value = read("interval", "15");
setDark(read("dark", false));
showView();
setInterval(renderUptime, 1000);
refresh();
