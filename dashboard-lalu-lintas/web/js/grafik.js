// Pustaka grafik kecil berbasis <canvas> (tanpa dependensi): deret waktu batang/garis/area,
// donat, sparkline, gauge, pita tingkat kepadatan, dan peta panas. Tajam di layar HiDPI,
// otomatis digambar ulang saat ukuran berubah, dengan tooltip saat kursor diarahkan.
import { esc } from './util.js';

const CSS = getComputedStyle(document.documentElement);
const v = (n) => CSS.getPropertyValue(n).trim();
const TEMA = {
  teks: v('--teks') || '#e6ecf2', teks2: v('--teks-2') || '#9daab8', teks3: v('--teks-3') || '#6b7886',
  garis: '#1b232d', font: v('--font-mono') || 'monospace', fontJudul: v('--font-judul') || 'sans-serif',
};
export function setelTemaTerang() {
  Object.assign(TEMA, { teks: '#111', teks2: '#444', teks3: '#666', garis: '#e3e6ea' });
}

const pengamat = new ResizeObserver((entri) => {
  for (const e of entri) {
    const c = e.target;
    if (c._gambar && (c._lebar !== Math.round(e.contentRect.width))) c._gambar();
  }
});

function siapkan(canvas, tinggi) {
  if (tinggi) canvas.style.height = `${tinggi}px`;
  const r = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(10, r.width), h = Math.max(10, r.height || tinggi || 160);
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  canvas._lebar = Math.round(r.width);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

function daftar(canvas, fungsi) {
  canvas._gambar = fungsi;
  if (!canvas._diamati) { pengamat.observe(canvas); canvas._diamati = true; }
  fungsi();
}

export function skalaRapi(maks, jumlahTik = 4) {
  if (!(maks > 0)) return { maks: 4, langkah: 1 };
  const kasar = maks / jumlahTik;
  const pangkat = 10 ** Math.floor(Math.log10(kasar));
  const n = kasar / pangkat;
  const langkah = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * pangkat;
  return { maks: Math.ceil(maks / langkah - 1e-9) * langkah, langkah };
}

const tooltip = () => document.getElementById('tooltip-grafik');
export function tampilTooltip(ev, judul, baris) {
  const t = tooltip();
  if (!t) return;
  t.innerHTML = `<div class="tt-judul">${esc(judul)}</div>` + baris.map(([w, n, nilai]) =>
    `<div class="tt-baris"><i class="titik" style="background:${w}"></i><span>${esc(n)}</span><b>${esc(nilai)}</b></div>`).join('');
  t.style.display = 'block';
  const r = t.getBoundingClientRect();
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - 14;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - 14;
  t.style.left = `${x}px`; t.style.top = `${y}px`;
}
export function sembunyiTooltip() { const t = tooltip(); if (t) t.style.display = 'none'; }

function sudutBulat(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, Math.abs(h));
  ctx.beginPath();
  ctx.moveTo(x, y + h);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h);
  ctx.closePath();
}

/**
 * Grafik deret waktu: campuran batang (bisa bertumpuk) dan garis/area, sumbu kiri & kanan.
 * opsi: { label[], labelX(i), judulTooltip(i), seri:[{nama,data,warna,jenis:'batang'|'garis'|'area',tumpuk,sumbu:'kanan',putus}],
 *         formatY, formatY2, yMaks, y2Maks, tinggi, sorot }
 */
export function grafikWaktu(canvas, opsi) {
  let hover = -1;
  const gambar = () => {
    const { ctx, w, h } = siapkan(canvas, opsi.tinggi || 240);
    const n = opsi.label.length;
    const seri = opsi.seri.filter((s) => s.data && s.data.length);
    const adaKanan = seri.some((s) => s.sumbu === 'kanan');
    const fY = opsi.formatY || ((x) => String(Math.round(x)));
    const fY2 = opsi.formatY2 || fY;
    const pad = { l: opsi.padKiri || 46, r: adaKanan ? 46 : 12, t: 10, b: 24 };
    const pw = w - pad.l - pad.r, ph = h - pad.t - pad.b;
    if (!n || pw < 20) return;

    // skala
    let maks = 0, maks2 = 0;
    const tumpukan = {};
    for (const s of seri) {
      if (s.sumbu === 'kanan') { for (const x of s.data) if (x !== null && x > maks2) maks2 = x; continue; }
      if (s.jenis === 'batang' && s.tumpuk) {
        const t = (tumpukan[s.tumpuk] ||= new Array(n).fill(0));
        s.data.forEach((x, i) => { if (x) t[i] += x; });
      } else for (const x of s.data) if (x !== null && x > maks) maks = x;
    }
    for (const t of Object.values(tumpukan)) for (const x of t) if (x > maks) maks = x;
    const bulat = (daftarSeri) => daftarSeri.every((x) => x.data.every((y) => y === null || y === undefined || Number.isInteger(y)));
    let sk = skalaRapi(opsi.yMaks ?? maks * 1.08);
    if (sk.langkah < 1 && bulat(seri.filter((x) => x.sumbu !== 'kanan'))) sk = { maks: Math.max(2, Math.ceil(maks * 1.08)), langkah: 1 };
    let sk2 = skalaRapi(opsi.y2Maks ?? maks2 * 1.1);
    if (sk2.langkah < 1 && bulat(seri.filter((x) => x.sumbu === 'kanan'))) sk2 = { maks: Math.max(2, Math.ceil(maks2 * 1.1)), langkah: 1 };
    const Y = (x) => pad.t + ph - (x / sk.maks) * ph;
    const Y2 = (x) => pad.t + ph - (x / sk2.maks) * ph;
    const pita = pw / n;
    const X = (i) => pad.l + (i + 0.5) * pita;

    // kisi & sumbu
    ctx.font = `10.5px ${TEMA.font}`;
    ctx.textBaseline = 'middle';
    ctx.strokeStyle = TEMA.garis;
    ctx.lineWidth = 1;
    for (let y = 0; y <= sk.maks + 1e-9; y += sk.langkah) {
      const yy = Math.round(Y(y)) + 0.5;
      ctx.beginPath(); ctx.moveTo(pad.l, yy); ctx.lineTo(w - pad.r, yy); ctx.stroke();
      ctx.fillStyle = TEMA.teks3; ctx.textAlign = 'right';
      ctx.fillText(fY(y, sk.langkah), pad.l - 8, yy);
    }
    if (adaKanan) {
      ctx.textAlign = 'left';
      for (let y = 0; y <= sk2.maks + 1e-9; y += sk2.langkah) ctx.fillText(fY2(y, sk2.langkah), w - pad.r + 8, Math.round(Y2(y)));
    }
    // label X: pada batas waktu wajar bila opsi.sumbu diberikan, selain itu tiap N titik
    ctx.textAlign = 'center'; ctx.textBaseline = 'top'; ctx.fillStyle = TEMA.teks3;
    if (opsi.sumbu) {
      let akhirX = -1e9;
      for (let i = 0; i < n; i++) {
        if (!opsi.sumbu.tik(i)) continue;
        const x0 = pad.l + i * pita;
        if (opsi.sumbu.garis) {
          ctx.strokeStyle = TEMA.garis; ctx.setLineDash([2, 4]);
          ctx.beginPath(); ctx.moveTo(Math.round(x0) + 0.5, pad.t); ctx.lineTo(Math.round(x0) + 0.5, pad.t + ph); ctx.stroke();
          ctx.setLineDash([]);
        }
        const xl = opsi.sumbu.garis ? x0 + 4 : X(i);
        if (xl - akhirX < 50) continue;
        ctx.textAlign = opsi.sumbu.garis ? 'left' : 'center';
        ctx.fillText(opsi.sumbu.teks(i), xl, h - pad.b + 7);
        akhirX = xl;
      }
    } else {
      const lebarLbl = 54;
      const lompat = Math.max(1, Math.ceil(lebarLbl / pita));
      for (let i = 0; i < n; i += lompat) ctx.fillText(opsi.labelX ? opsi.labelX(i) : opsi.label[i], X(i), h - pad.b + 7);
    }

    // sorotan hover / sorot tetap
    for (const [idx, alfa] of [[opsi.sorot ?? -1, 0.06], [hover, 0.09]]) {
      if (idx >= 0 && idx < n) { ctx.fillStyle = `rgba(255,197,49,${alfa})`; ctx.fillRect(pad.l + idx * pita, pad.t, pita, ph); }
    }

    // batang
    const grupBatang = [...new Set(seri.filter((s) => s.jenis === 'batang').map((s) => s.tumpuk || s.nama))];
    const lebarGrup = Math.max(1, pita * (pita > 6 ? 0.72 : 0.9));
    const lebarBatang = lebarGrup / Math.max(1, grupBatang.length);
    const dasar = {};
    for (const s of seri.filter((x) => x.jenis === 'batang')) {
      const g = grupBatang.indexOf(s.tumpuk || s.nama);
      const d = (dasar[s.tumpuk || s.nama] ||= new Array(n).fill(0));
      ctx.fillStyle = s.warna;
      s.data.forEach((x, i) => {
        if (!x) return;
        const x0 = X(i) - lebarGrup / 2 + g * lebarBatang + (grupBatang.length > 1 ? 0.5 : 0);
        const y1 = Y(d[i] + x), y0 = Y(d[i]);
        sudutBulat(ctx, x0, y1, Math.max(1, lebarBatang - (grupBatang.length > 1 ? 1 : 0)), y0 - y1, pita > 10 ? 2 : 0);
        ctx.fill();
        d[i] += x;
      });
    }
    // garis & area
    for (const s of seri.filter((x) => x.jenis !== 'batang')) {
      const YY = s.sumbu === 'kanan' ? Y2 : Y;
      const segmen = [];
      let kini = [];
      s.data.forEach((x, i) => {
        if (x === null || x === undefined) { if (kini.length) segmen.push(kini); kini = []; } else kini.push([X(i), YY(x)]);
      });
      if (kini.length) segmen.push(kini);
      for (const seg of segmen) {
        if (s.jenis === 'area') {
          const gr = ctx.createLinearGradient(0, pad.t, 0, pad.t + ph);
          gr.addColorStop(0, s.warnaIsi || hexAlfa(s.warna, 0.28));
          gr.addColorStop(1, hexAlfa(s.warna, 0.02));
          ctx.fillStyle = gr;
          ctx.beginPath();
          ctx.moveTo(seg[0][0], pad.t + ph);
          seg.forEach(([x, y]) => ctx.lineTo(x, y));
          ctx.lineTo(seg[seg.length - 1][0], pad.t + ph);
          ctx.closePath(); ctx.fill();
        }
        ctx.strokeStyle = s.warna; ctx.lineWidth = s.tebal || 2; ctx.lineJoin = 'round';
        ctx.setLineDash(s.putus ? [5, 4] : []);
        ctx.beginPath();
        seg.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
        if (seg.length === 1) { ctx.arc(seg[0][0], seg[0][1], 2.5, 0, Math.PI * 2); ctx.fillStyle = s.warna; ctx.fill(); }
        ctx.stroke();
        ctx.setLineDash([]);
      }
      if (hover >= 0 && s.data[hover] !== null && s.data[hover] !== undefined) {
        ctx.fillStyle = s.warna; ctx.beginPath(); ctx.arc(X(hover), YY(s.data[hover]), 3.5, 0, Math.PI * 2); ctx.fill();
      }
    }
    canvas._geo = { pad, pita, n };
  };
  daftar(canvas, gambar);
  canvas.onmousemove = (ev) => {
    const g = canvas._geo;
    if (!g) return;
    const r = canvas.getBoundingClientRect();
    const i = Math.floor((ev.clientX - r.left - g.pad.l) / g.pita);
    if (i < 0 || i >= g.n) { canvas.onmouseleave(); return; }
    if (i !== hover) { hover = i; gambar(); }
    const baris = opsi.seri.filter((s) => s.data && !s.sembunyiTooltip).map((s) => {
      const x = s.data[i];
      const f = s.formatTooltip || (s.sumbu === 'kanan' ? (opsi.formatY2 || opsi.formatY) : opsi.formatY) || ((a) => a);
      return [s.warna, s.nama, x === null || x === undefined ? '–' : f(x)];
    });
    if (opsi.barisTambahan) baris.push(...opsi.barisTambahan(i));
    tampilTooltip(ev, opsi.judulTooltip ? opsi.judulTooltip(i) : opsi.label[i], baris);
  };
  canvas.onmouseleave = () => { if (hover !== -1) { hover = -1; gambar(); } sembunyiTooltip(); };
}

export function hexAlfa(hex, a) {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

/** Donat: data [{nama, nilai, warna}], tengah: {atas, bawah} */
export function grafikDonat(canvas, opsi) {
  let hover = -1;
  const gambar = () => {
    const { ctx, w, h } = siapkan(canvas, opsi.tinggi || 200);
    const total = opsi.data.reduce((a, d) => a + (d.nilai || 0), 0);
    const cx = w / 2, cy = h / 2, r = Math.min(w, h) / 2 - 6, tebal = Math.max(12, r * 0.24);
    if (r < tebal + 4) return;
    ctx.lineWidth = tebal;
    if (!total) {
      ctx.strokeStyle = '#19212b'; ctx.beginPath(); ctx.arc(cx, cy, r - tebal / 2, 0, Math.PI * 2); ctx.stroke();
    } else {
      let a = -Math.PI / 2;
      const celahDasar = opsi.data.filter((d) => d.nilai > 0).length > 1 ? 0.025 : 0;
      opsi.data.forEach((d, i) => {
        if (!d.nilai) return;
        const s = (d.nilai / total) * Math.PI * 2;
        const celah = Math.min(celahDasar, s * 0.3);   // irisan sangat kecil tetap terlihat, tidak berputar penuh
        ctx.strokeStyle = d.warna;
        ctx.lineWidth = i === hover ? tebal + 5 : tebal;
        ctx.beginPath(); ctx.arc(cx, cy, r - tebal / 2, a + celah / 2, a + Math.max(s - celah / 2, celah / 2 + 0.004)); ctx.stroke();
        d._a0 = a; d._a1 = a + s;
        a += s;
      });
    }
    ctx.textAlign = 'center'; ctx.fillStyle = TEMA.teks;
    ctx.font = `600 ${Math.round(r * 0.36)}px ${TEMA.fontJudul}`; ctx.textBaseline = 'alphabetic';
    ctx.fillText(opsi.tengah?.atas ?? '', cx, cy + r * 0.1);
    ctx.font = `10.5px ${TEMA.font}`; ctx.fillStyle = TEMA.teks3;
    ctx.fillText(opsi.tengah?.bawah ?? '', cx, cy + r * 0.1 + 18);
    canvas._donat = { cx, cy, r, tebal, total };
  };
  daftar(canvas, gambar);
  canvas.onmousemove = (ev) => {
    const g = canvas._donat;
    if (!g || !g.total) return;
    const rr = canvas.getBoundingClientRect();
    const x = ev.clientX - rr.left - g.cx, y = ev.clientY - rr.top - g.cy;
    const jarak = Math.hypot(x, y);
    let sudut = Math.atan2(y, x);
    if (sudut < -Math.PI / 2) sudut += Math.PI * 2;
    const i = jarak > g.r - g.tebal - 4 && jarak < g.r + 6 ? opsi.data.findIndex((d) => d.nilai && sudut >= d._a0 && sudut < d._a1) : -1;
    if (i !== hover) { hover = i; gambar(); }
    if (i >= 0) {
      const d = opsi.data[i];
      tampilTooltip(ev, d.nama, [[d.warna, 'Jumlah', (opsi.format || String)(d.nilai)], [d.warna, 'Porsi', `${((100 * d.nilai) / g.total).toFixed(1).replace('.', ',')}%`]]);
    } else sembunyiTooltip();
  };
  canvas.onmouseleave = () => { hover = -1; gambar(); sembunyiTooltip(); };
}

export function sparkline(canvas, data, warna = '#ffc531') {
  daftar(canvas, () => {
    const { ctx, w, h } = siapkan(canvas);
    const ada = data.filter((x) => x !== null && x !== undefined);
    if (ada.length < 2) return;
    const maks = Math.max(...ada, 1);
    const X = (i) => 2 + (i / (data.length - 1)) * (w - 4);
    const Y = (x) => h - 3 - (x / maks) * (h - 6);
    const gr = ctx.createLinearGradient(0, 0, 0, h);
    gr.addColorStop(0, hexAlfa(warna, 0.3)); gr.addColorStop(1, hexAlfa(warna, 0));
    let mulai = data.findIndex((x) => x !== null && x !== undefined);
    let akhir = data.length - 1;
    while (akhir > 0 && (data[akhir] === null || data[akhir] === undefined)) akhir--;
    ctx.beginPath(); ctx.moveTo(X(mulai), h);
    for (let i = mulai; i <= akhir; i++) ctx.lineTo(X(i), Y(data[i] ?? 0));
    ctx.lineTo(X(akhir), h); ctx.closePath(); ctx.fillStyle = gr; ctx.fill();
    ctx.beginPath();
    for (let i = mulai; i <= akhir; i++) (i === mulai ? ctx.moveTo : ctx.lineTo).call(ctx, X(i), Y(data[i] ?? 0));
    ctx.strokeStyle = warna; ctx.lineWidth = 1.6; ctx.stroke();
    ctx.fillStyle = warna; ctx.beginPath(); ctx.arc(X(akhir), Y(data[akhir] ?? 0), 2.6, 0, Math.PI * 2); ctx.fill();
  });
}

/** Gauge setengah lingkaran dengan pita ambang berwarna. */
export function gauge(canvas, opsi) {
  daftar(canvas, () => {
    const { ctx, w, h } = siapkan(canvas, opsi.tinggi || 130);
    const cx = w / 2, cy = h - 16, r = Math.min(w / 2 - 10, h - 24);
    if (r < 20) return;
    const maks = opsi.maks, nilai = Math.max(0, Math.min(maks, opsi.nilai ?? 0));
    const sudut = (x) => Math.PI + (x / maks) * Math.PI;
    let awal = 0;
    (opsi.pita || []).forEach(([batas, warna]) => {
      ctx.strokeStyle = hexAlfa(warna, 0.35); ctx.lineWidth = 6;
      ctx.beginPath(); ctx.arc(cx, cy, r + 9, sudut(awal), sudut(Math.min(batas, maks))); ctx.stroke();
      awal = batas;
    });
    ctx.lineWidth = 12; ctx.lineCap = 'round';
    ctx.strokeStyle = '#19212b'; ctx.beginPath(); ctx.arc(cx, cy, r - 4, Math.PI, 2 * Math.PI); ctx.stroke();
    ctx.strokeStyle = opsi.warna || '#ffc531';
    ctx.beginPath(); ctx.arc(cx, cy, r - 4, Math.PI, sudut(nilai) + 0.0001); ctx.stroke();
    ctx.lineCap = 'butt';
    ctx.textAlign = 'center'; ctx.fillStyle = TEMA.teks;
    ctx.font = `600 ${Math.round(r * 0.42)}px ${TEMA.fontJudul}`;
    ctx.fillText(opsi.teks ?? String(opsi.nilai), cx, cy - 6);
    ctx.font = `10px ${TEMA.font}`; ctx.fillStyle = TEMA.teks3;
    ctx.fillText(opsi.label || '', cx, cy + 12);
  });
}

/** Pita waktu tingkat kepadatan (DOM): segmen bertetangga dengan tingkat sama digabung. */
export function pitaTingkat(el, tingkat, label, warna, nama, judul) {
  const seg = [];
  tingkat.forEach((t, i) => {
    const akhir = seg[seg.length - 1];
    if (akhir && akhir.t === t) akhir.n++; else seg.push({ t, n: 1, i });
  });
  el.innerHTML = seg.map((s) => {
    const bg = s.t === null || s.t === undefined ? 'transparent' : warna[s.t];
    const teks = s.t === null || s.t === undefined ? 'Tidak ada data' : nama[s.t];
    return `<i style="flex:${s.n};background:${bg}" data-t="${esc(`${judul(s.i)} – ${judul(s.i + s.n - 1)}: ${teks}`)}"></i>`;
  }).join('');
  el.onmousemove = (ev) => {
    const t = ev.target.dataset?.t;
    if (t) tampilTooltip(ev, 'Status kepadatan', [[ev.target.style.background || '#333', t, '']]); else sembunyiTooltip();
  };
  el.onmouseleave = sembunyiTooltip;
}

/** Peta panas DOM: baris x kolom. */
export function petaPanas(el, opsi) {
  const semua = opsi.nilai.flat().filter((x) => x !== null && x !== undefined);
  const maks = Math.max(1, ...semua);
  const kol = opsi.kolom.length;
  let html = `<div class="peta-panas" style="grid-template-columns: 44px repeat(${kol}, minmax(0, 1fr))"><span></span>`;
  html += opsi.kolom.map((k, j) => `<span class="lbl-k">${j % (opsi.lompatKolom || 1) === 0 ? esc(k) : ''}</span>`).join('');
  opsi.baris.forEach((b, i) => {
    html += `<span class="lbl-b">${esc(b)}</span>`;
    opsi.nilai[i].forEach((x, j) => {
      const bg = x === null || x === undefined ? '#10161d' : hexAlfa(opsi.warna || '#ffc531', 0.08 + 0.92 * Math.pow(x / maks, 0.85));
      html += `<i class="sel" style="background:${bg}" data-i="${i}" data-j="${j}"></i>`;
    });
  });
  el.innerHTML = html + '</div>';
  el.onmousemove = (ev) => {
    const d = ev.target.dataset;
    if (d && d.i !== undefined) {
      const x = opsi.nilai[+d.i][+d.j];
      tampilTooltip(ev, `${opsi.baris[+d.i]} · ${opsi.kolom[+d.j]}`, [[opsi.warna || '#ffc531', opsi.namaNilai || 'Nilai', x === null ? 'tidak ada data' : (opsi.format || String)(x)]]);
    } else sembunyiTooltip();
  };
  el.onmouseleave = sembunyiTooltip;
}
