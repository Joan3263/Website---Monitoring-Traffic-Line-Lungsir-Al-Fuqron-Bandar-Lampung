// Alat bantu bersama: akses API, format angka/waktu Indonesia, ikon SVG, notifikasi.

export const $ = (sel, akar = document) => akar.querySelector(sel);
export const $$ = (sel, akar = document) => [...akar.querySelectorAll(sel)];

export async function api(jalur) {
  const r = await fetch(jalur, { cache: 'no-store' });
  if (!r.ok) {
    let pesan = `${r.status}`;
    try { pesan = (await r.json()).galat || pesan; } catch (e) { /* bukan JSON */ }
    throw new Error(pesan);
  }
  return r.json();
}

export async function kirim(jalur, data) {
  const r = await fetch(jalur, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.galat || j.pesan || `${r.status}`);
  return j;
}

const NF = new Intl.NumberFormat('id-ID');
export function fmt(n, d = 0) {
  if (n === null || n === undefined || Number.isNaN(n)) return '–';
  return new Intl.NumberFormat('id-ID', { minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
}
export const fmtInt = (n) => (n === null || n === undefined ? '–' : NF.format(Math.round(n)));
export const fmtPersen = (n, d = 1) => (n === null || n === undefined ? '–' : `${fmt(n, d)}%`);

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const HARI = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const HARI_SINGKAT = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min'];   // urutan Senin = 0 (sama dengan Python)
const BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];
const BLN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
export { HARI_SINGKAT };

export function parseWaktu(s) {        // 'YYYY-MM-DD HH:MM[:SS]' waktu lokal
  const [d, t = '00:00'] = s.split(' ');
  const [y, m, dd] = d.split('-').map(Number);
  const [hh, mm, ss = 0] = t.split(':').map(Number);
  return new Date(y, m - 1, dd, hh, mm, ss);
}
export function tanggalPanjang(dt) { return `${HARI[dt.getDay()]}, ${dt.getDate()} ${BULAN[dt.getMonth()]} ${dt.getFullYear()}`; }
export function tanggalPendek(dt) { return `${dt.getDate()} ${BLN[dt.getMonth()]}`; }
export function tanggalPendekTahun(dt) { return `${dt.getDate()} ${BLN[dt.getMonth()]} ${dt.getFullYear()}`; }
export const dua = (n) => String(n).padStart(2, '0');
export function jamMenit(dt) { return `${dua(dt.getHours())}:${dua(dt.getMinutes())}`; }
export function isoTanggal(dt) { return `${dt.getFullYear()}-${dua(dt.getMonth() + 1)}-${dua(dt.getDate())}`; }

export function labelBucket(s, interval) {
  const dt = parseWaktu(s);
  if (interval >= 1440) return tanggalPendek(dt);
  return jamMenit(dt);
}
export function labelBucketPanjang(s, interval) {
  const dt = parseWaktu(s);
  if (interval >= 1440) return tanggalPanjang(dt);
  const akhir = new Date(dt.getTime() + interval * 60000);
  return `${tanggalPendek(dt)} · ${jamMenit(dt)}–${jamMenit(akhir)}`;
}

// Posisi & teks label sumbu X yang jatuh pada batas waktu wajar (tiap 30 menit / jam / 3 jam / tengah malam).
const HARI_PENDEK = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab'];
export function sumbuWaktu(label, iv) {
  const n = label.length;
  const jam = (n * iv) / 60;
  if (iv >= 1440) {
    const k = n <= 16 ? 1 : n <= 35 ? 3 : 7;
    return { tik: (i) => i % k === 0, teks: (i) => tanggalPendek(parseWaktu(label[i])), garis: false };
  }
  const mm = (i) => label[i].slice(14, 16), hh = (i) => +label[i].slice(11, 13);
  if (jam <= 4) return { tik: (i) => +mm(i) % 30 === 0, teks: (i) => label[i].slice(11, 16), garis: false };
  if (jam <= 14) return { tik: (i) => mm(i) === '00', teks: (i) => label[i].slice(11, 16), garis: false };
  if (jam <= 30) return { tik: (i) => mm(i) === '00' && hh(i) % 3 === 0, teks: (i) => label[i].slice(11, 16), garis: false };
  const k = jam <= 24 * 9 ? 1 : jam <= 24 * 20 ? 2 : 5;
  return {
    tik: (i) => label[i].slice(11, 16) === '00:00' && parseWaktu(label[i]).getDate() % k === 0,
    teks: (i) => { const d = parseWaktu(label[i]); return `${HARI_PENDEK[d.getDay()]} ${d.getDate()}`; },
    garis: true,
  };
}

export function durasi(detik) {
  if (detik === null || detik === undefined) return '–';
  detik = Math.round(detik);
  const j = Math.floor(detik / 3600), m = Math.floor((detik % 3600) / 60), d = detik % 60;
  if (j) return `${j} j ${m} m`;
  if (m) return `${m} m ${d} d`;
  return `${d} d`;
}

export const TINGKAT = ['Lancar', 'Ramai lancar', 'Padat', 'Macet'];
export const WARNA_TINGKAT = ['#2fd27a', '#f2c230', '#ff8a3d', '#ff4a4a'];
export const KELAS_ORANG = new Set(['manusia', 'person', 'orang', 'pejalan', 'pedestrian']);
const WARNA_KELAS_BAWAAN = { manusia: '#E879F9', motor: '#FFB020', sepeda: '#9BE15D', mobil: '#38D9F5', truck: '#FF7A45', bus: '#7C8CFF' };
const CADANGAN = ['#F472B6', '#34D399', '#FBBF24', '#60A5FA', '#F87171', '#A78BFA'];
let warnaKelas = { ...WARNA_KELAS_BAWAAN };
export function setelWarnaKelas(peta) { warnaKelas = { ...WARNA_KELAS_BAWAAN, ...(peta || {}) }; }
export function warna(kelas) {
  if (warnaKelas[kelas]) return warnaKelas[kelas];
  let h = 0;
  for (const c of String(kelas)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return CADANGAN[h % CADANGAN.length];
}
export const URUTAN_KELAS = ['motor', 'mobil', 'bus', 'truck', 'sepeda', 'manusia'];
export function urutKelas(a, b) {
  const ia = URUTAN_KELAS.indexOf(a), ib = URUTAN_KELAS.indexOf(b);
  return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || String(a).localeCompare(String(b));
}
export const namaKelas = (k) => ({ manusia: 'Pejalan kaki', truck: 'Truk' }[k] || (k ? k[0].toUpperCase() + k.slice(1) : k));

export function labelArah(kunci, peta) {
  if (peta && peta[kunci]) return peta[kunci];
  const [g, a] = String(kunci).split('|');
  return `${g} · Arah ${a}`;
}

// ------------------------------------------------------------------ ikon (garis 1.7px, 24x24)
const P = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" ${extra}>${d}</svg>`;
export const IKON = {
  kamera: P('<path d="M4 8h3l1.6-2.4h6.8L17 8h3v11H4z"/><circle cx="12" cy="13.2" r="3.4"/>'),
  rekam: P('<circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="3.2" fill="currentColor"/>'),
  stop: P('<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor"/>'),
  jeda: P('<path d="M9 6v12M15 6v12"/>'),
  putar: P('<path d="M8 5.5v13l10-6.5z" fill="currentColor"/>'),
  layar: P('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'),
  pena: P('<path d="M15.5 4.5l4 4L9 19H5v-4z"/><path d="M13.5 6.5l4 4"/>'),
  unduh: P('<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>'),
  muat: P('<path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6"/>'),
  hapus: P('<path d="M5 7h14M10 7V4.8h4V7M7 7l1 13h8l1-13"/>'),
  peringatan: P('<path d="M12 3.5l9 16H3z"/><path d="M12 10v4.2M12 17.2v.1"/>'),
  info: P('<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 7.8v.1"/>'),
  jam: P('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'),
  grafik: P('<path d="M4 19h16M7 15l3.5-4 3 2.5L18 8"/>'),
  laporan: P('<path d="M7 3.5h7l4 4V20.5H7z"/><path d="M14 3.5V8h4M9.5 12.5h6M9.5 16h6"/>'),
  panahA: P('<path d="M5 12h12M12.5 6.5L18 12l-5.5 5.5"/>'),
  panahB: P('<path d="M19 12H7M11.5 6.5L6 12l5.5 5.5"/>'),
  uji: P('<path d="M4.5 12.5l4.5 4.5L19.5 6.5"/>'),
  folder: P('<path d="M3.5 6.5h6l2 2.2h9v10.8h-17z"/>'),
};

// ikon kendaraan (tampak samping, gaya garis)
const K = (d) => `<svg viewBox="0 0 48 30" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
export const IKON_KELAS = {
  mobil: K('<path d="M4 20v-4.5l5-1.5 5-6h15l7 6 6 1v5"/><path d="M14 14h19"/><circle cx="13" cy="21" r="3.4"/><circle cx="35" cy="21" r="3.4"/><path d="M16.4 21h15.2M4 20h5.6M38.4 20H42"/>'),
  motor: K('<circle cx="11" cy="20" r="5"/><circle cx="37" cy="20" r="5"/><path d="M11 20l7-8h9l4 8M23 12l-2-4h-4M31 12h4l2 8"/><path d="M18 12l4 8h9"/>'),
  sepeda: K('<circle cx="11" cy="20" r="5.5"/><circle cx="37" cy="20" r="5.5"/><path d="M11 20l6-10h11l-4 10zM17 10l-1.5-3h-3M28 10l2.5-3h3M28 10l9 10"/>'),
  bus: K('<rect x="4" y="5" width="40" height="15" rx="3"/><path d="M4 12h40M12 5v7M20 5v7M28 5v7M36 5v7"/><circle cx="12" cy="22" r="3"/><circle cx="36" cy="22" r="3"/>'),
  truck: K('<path d="M4 6h24v14H4zM28 10h8l6 6v4H28z"/><circle cx="11" cy="22" r="3"/><circle cx="35" cy="22" r="3"/><path d="M32 10v6h10"/>'),
  manusia: K('<circle cx="24" cy="6" r="3"/><path d="M24 10v9M24 19l-4 8M24 19l4 8M18 14l6-3 6 3"/>'),
};
export const ikonKelas = (k) => IKON_KELAS[k] || IKON_KELAS.mobil;

// ------------------------------------------------------------------ notifikasi
export function toast(pesan, jenis = '') {
  const el = document.createElement('div');
  el.className = `toast ${jenis}`;
  el.textContent = pesan;
  document.getElementById('toast').appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

export function kosong(judul, teks = '') {
  return `<div class="kosong-data"><div><b>${esc(judul)}</b>${esc(teks)}</div></div>`;
}

export function chipDelta(kini, lalu) {
  if (lalu === null || lalu === undefined || lalu === 0 || kini === null) return '';
  const p = ((kini - lalu) / lalu) * 100;
  const kelas = p >= 0 ? 'naik' : 'turun';
  return `<span class="chip ${kelas}">${p >= 0 ? '▲' : '▼'} ${fmt(Math.abs(p), Math.abs(p) < 10 ? 1 : 0)}%</span>`;
}

// pemilih rentang waktu dipakai beberapa halaman
export const PRESET = [
  ['hari_ini', 'Hari ini'], ['kemarin', 'Kemarin'], ['24j', '24 jam'], ['7h', '7 hari'], ['30h', '30 hari'], ['kustom', 'Kustom'],
];
export function htmlRentang(id, nilai, denganInterval = true) {
  const hari = isoTanggal(new Date());
  return `
    <div class="segmen" id="${id}-preset">${PRESET.map(([k, l]) => `<button data-v="${k}" class="${k === nilai.rentang ? 'aktif' : ''}">${l}</button>`).join('')}</div>
    <span id="${id}-kustom" class="${nilai.rentang === 'kustom' ? '' : 'sembunyi'}" style="display:inline-flex;gap:6px;align-items:center">
      <input type="date" id="${id}-dari" value="${nilai.dari || hari}" max="${hari}"><span class="redup">s.d.</span>
      <input type="date" id="${id}-sampai" value="${nilai.sampai || hari}" max="${hari}">
    </span>
    ${denganInterval ? `<select id="${id}-interval" title="Interval">
      ${[['', 'Interval otomatis'], ['5', 'Per 5 menit'], ['15', 'Per 15 menit'], ['30', 'Per 30 menit'], ['60', 'Per jam'], ['1440', 'Per hari']]
        .map(([v, l]) => `<option value="${v}" ${String(nilai.interval || '') === v ? 'selected' : ''}>${l}</option>`).join('')}
    </select>` : ''}`;
}
export function pasangRentang(akar, id, nilai, berubah) {
  $$(`#${id}-preset button`, akar).forEach((b) => b.addEventListener('click', () => {
    nilai.rentang = b.dataset.v;
    $$(`#${id}-preset button`, akar).forEach((x) => x.classList.toggle('aktif', x === b));
    $(`#${id}-kustom`, akar).classList.toggle('sembunyi', nilai.rentang !== 'kustom');
    berubah();
  }));
  ['dari', 'sampai'].forEach((k) => $(`#${id}-${k}`, akar)?.addEventListener('change', (e) => { nilai[k] = e.target.value; if (nilai.rentang === 'kustom') berubah(); }));
  $(`#${id}-interval`, akar)?.addEventListener('change', (e) => { nilai.interval = e.target.value; berubah(); });
}
export function queryRentang(nilai, tambahan = {}) {
  const q = new URLSearchParams({ rentang: nilai.rentang });
  if (nilai.rentang === 'kustom') { q.set('dari', nilai.dari || isoTanggal(new Date())); q.set('sampai', nilai.sampai || nilai.dari || isoTanggal(new Date())); }
  if (nilai.interval) q.set('interval', nilai.interval);
  for (const [k, v] of Object.entries(tambahan)) if (v !== undefined && v !== null && v !== '') q.set(k, v);
  return q.toString();
}
