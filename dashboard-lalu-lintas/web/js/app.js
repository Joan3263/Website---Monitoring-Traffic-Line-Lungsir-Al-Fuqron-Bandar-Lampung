// Kerangka aplikasi: navigasi antar menu, jam, dan status global yang diperbarui tiap detik.
import { api, $, $$, tanggalPanjang, dua, setelWarnaKelas, fmt } from './util.js';
import { sembunyiTooltip } from './grafik.js';
import * as overview from './hal_overview.js';
import * as live from './hal_live.js';
import * as analitik from './hal_analitik.js';
import * as kendaraan from './hal_kendaraan.js';
import * as riwayat from './hal_riwayat.js';
import * as pengaturan from './hal_pengaturan.js';

const HAL = {
  overview: { no: '01', judul: 'Overview Dashboard', modul: overview },
  live: { no: '02', judul: 'Live Traffic Monitoring', modul: live },
  analitik: { no: '03', judul: 'Traffic Analytics', modul: analitik },
  kendaraan: { no: '04', judul: 'Vehicle Statistics', modul: kendaraan },
  riwayat: { no: '07', judul: 'Historical Data & Reports', modul: riwayat },
  pengaturan: { no: '08', judul: 'System & Model Settings', modul: pengaturan },
};

export const keadaan = { status: null, zona: 'WIB', info: null };
let halKini = null;

function rute() {
  const nama = (location.hash.replace(/^#\/?/, '') || 'overview').split('?')[0];
  const h = HAL[nama] || HAL.overview;
  if (halKini === h) return;
  try { halKini?.modul.berhenti?.(); } catch (e) { console.error(e); }
  sembunyiTooltip();
  halKini = h;
  $('#judul-hal').textContent = h.judul;
  document.title = `${h.no} ${h.judul} · Traffic Monitoring Al-Furqon`;
  $$('#menu a').forEach((a) => a.classList.toggle('aktif', HAL[a.dataset.hal] === h));
  const main = $('#halaman');
  main.innerHTML = '';
  window.scrollTo(0, 0);
  h.modul.mulai(main, keadaan);
  if (keadaan.status) h.modul.status?.(keadaan.status);
}

function perbaruiKepala(s) {
  const pil = $('#pil-live');
  const st = s.sumber.status;
  pil.className = 'pil-live ' + (st === 'online' ? 'online' : ['menghubungkan', 'tersendat'].includes(st) ? 'sambung' : '');
  pil.querySelector('span').textContent = st === 'online' ? 'LIVE' : st === 'menghubungkan' ? 'MENGHUBUNG' : st === 'tersendat' ? 'TERSENDAT' : st === 'selesai' ? 'SELESAI' : 'OFFLINE';
  $('#lokasi').textContent = s.lokasi;
  $('#kamera').textContent = s.kamera;
  $('#ms-stream').textContent = st === 'online' ? `● Online · ${fmt(s.sumber.fps, 1)} fps` : st;
  $('#ms-stream').style.color = st === 'online' ? 'var(--hijau)' : st === 'terputus' ? 'var(--merah)' : 'var(--kuning-lalin)';
  const m = s.mesin;
  const namaModel = keadaan.info?.model?.find((x) => x.file === m.model)?.arsitektur || m.model;
  $('#ms-model').textContent = `${namaModel} · ${m.perangkat}`;
  $('#ms-deteksi').textContent = m.status === 'berjalan' ? `${fmt(m.fps, 1)} FPS · ${fmt(m.ms)} ms`
    : m.status === 'jeda' ? 'Dijeda' : m.status === 'memuat' ? 'Memuat model…' : m.status === 'galat' ? 'Galat – lihat menu 08' : m.status;
  $('#ms-deteksi').style.color = m.status === 'galat' ? 'var(--merah)' : '';
  keadaan.zona = s.zona || 'WIB';
}

async function tarikStatus() {
  try {
    const s = await api('/api/status');
    keadaan.status = s;
    perbaruiKepala(s);
    halKini?.modul.status?.(s);
  } catch (e) {
    const pil = $('#pil-live');
    pil.className = 'pil-live';
    pil.querySelector('span').textContent = 'SERVER MATI';
  }
}

function jam() {
  const d = new Date();
  $('#jam').textContent = `${dua(d.getHours())}:${dua(d.getMinutes())}:${dua(d.getSeconds())}`;
  $('#tanggal').textContent = `${tanggalPanjang(d)} · ${keadaan.zona}`;
}

async function muatInfo() {
  try {
    keadaan.info = await api('/api/pengaturan');
    setelWarnaKelas(keadaan.info.warna_kelas);
    window.__infoModel = Object.fromEntries((keadaan.info.model || []).map((m) => [m.file, m.arsitektur || m.file]));
  } catch (e) { /* server belum siap; dicoba lagi saat halaman pengaturan dibuka */ }
}

window.addEventListener('hashchange', rute);
jam();
setInterval(jam, 1000);
await muatInfo();
rute();
tarikStatus();
setInterval(tarikStatus, 1000);
