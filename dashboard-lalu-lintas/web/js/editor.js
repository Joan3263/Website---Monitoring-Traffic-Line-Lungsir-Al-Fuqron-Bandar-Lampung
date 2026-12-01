// Editor geometri kamera: garis hitung (maks. 4, dengan arah A/B) dan area pantau kepadatan (poligon).
// Koordinat disimpan dinormalisasi 0..1 sehingga tetap benar bila resolusi stream berubah.
import { api, kirim, $, $$, esc, toast, IKON } from './util.js';

const NS = 'http://www.w3.org/2000/svg';
const BAWAAN_GARIS = (n) => ({ nama: `Garis ${n}`, titik: [[0.42, 0.55], [0.58, 0.85]], arah_a: 'Arah A', arah_b: 'Arah B' });

export async function bukaEditor(setelahSimpan) {
  let info;
  try { info = await api('/api/pengaturan'); } catch (e) { toast(`Tidak bisa membuka editor: ${e.message}`, 'galat'); return; }
  const W = info.frame.lebar || 1280, H = info.frame.tinggi || 720;
  const geo = JSON.parse(JSON.stringify(info.pengaturan.geometri));
  let pilih = 0;

  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-isi">
      <div>
        <div class="editor-kanvas" style="aspect-ratio:${W} / ${H}">
          <img alt="Frame CCTV terbaru" src="/api/frame.jpg?jenis=asli&t=${Date.now()}">
          <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"></svg>
        </div>
        <div class="catatan-kecil">Frame diambil saat editor dibuka · ${W}×${H} px. Tarik titik putih untuk memindah. Klik titik "+" di tengah sisi area untuk menambah sudut, klik kanan sudut untuk menghapusnya.</div>
      </div>
      <div class="editor-panel">
        <div><div class="judul-app">Geometri kamera</div><h3>Garis hitung & area pantau</h3></div>
        <div class="petunjuk">
          <b>Garis hitung</b> menghitung kendaraan yang melintas, dipisah per arah. Panah <b style="color:#38d9f5">A</b> menunjukkan arah A.
          <b>Area pantau</b> (putus-putus) dipakai untuk okupansi & tingkat kepadatan, jadi sebaiknya hanya mencakup badan jalan, bukan trotoar atau tempat parkir.
        </div>
        <div id="ed-garis" style="display:grid;gap:8px"></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="tombol kecil" id="ed-tambah">+ Tambah garis</button>
          <button class="tombol kecil" id="ed-reset-area">Atur ulang area</button>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:8px">
          <button class="tombol" id="ed-batal">Batal</button>
          <button class="tombol utama" id="ed-simpan">${IKON.uji}Simpan</button>
        </div>
      </div>
    </div>`;
  document.body.appendChild(modal);
  const svg = $('svg', modal);
  const img = $('img', modal);
  img.onerror = () => { img.replaceWith(Object.assign(document.createElement('div'), { className: 'kosong', innerHTML: '<div><b>Belum ada frame</b>Pastikan stream CCTV sudah online, lalu buka editor lagi.</div>' })); };

  const titikPx = ([x, y]) => [x * W, y * H];
  const keNorm = (ev) => {
    const pt = svg.createSVGPoint();
    pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM().inverse());
    return [Math.min(1, Math.max(0, p.x / W)), Math.min(1, Math.max(0, p.y / H))];
  };
  const el = (tag, attr, induk = svg) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attr)) e.setAttribute(k, v);
    induk.appendChild(e);
    return e;
  };
  const r = Math.max(7, W / 160);

  function seret(handle, ubah) {
    handle.classList.add('pegangan');
    handle.addEventListener('pointerdown', (ev) => {
      if (ev.button !== 0) return;
      ev.preventDefault(); ev.stopPropagation();
      handle.setPointerCapture(ev.pointerId);
      const gerak = (e) => { ubah(keNorm(e)); gambar(); };
      const lepas = () => { handle.removeEventListener('pointermove', gerak); handle.removeEventListener('pointerup', lepas); };
      handle.addEventListener('pointermove', gerak);
      handle.addEventListener('pointerup', lepas);
    });
  }

  function gambar() {
    svg.innerHTML = '';
    // area
    const a = geo.area.map(titikPx);
    el('polygon', { points: a.map((p) => p.join(',')).join(' '), fill: 'rgba(220,230,242,.13)', stroke: '#dce6f2', 'stroke-width': 2.5, 'stroke-dasharray': '14 9' });
    a.forEach((p, i) => {
      const q = a[(i + 1) % a.length];
      const tengah = el('g', { transform: `translate(${(p[0] + q[0]) / 2},${(p[1] + q[1]) / 2})`, style: 'cursor:copy' });
      el('circle', { r: r * 0.8, fill: 'rgba(12,16,22,.85)', stroke: '#dce6f2', 'stroke-width': 1.5 }, tengah);
      el('path', { d: `M${-r * 0.4},0H${r * 0.4}M0,${-r * 0.4}V${r * 0.4}`, stroke: '#dce6f2', 'stroke-width': 1.6 }, tengah);
      tengah.addEventListener('pointerdown', (ev) => {
        ev.stopPropagation();
        geo.area.splice(i + 1, 0, [(geo.area[i][0] + geo.area[(i + 1) % geo.area.length][0]) / 2, (geo.area[i][1] + geo.area[(i + 1) % geo.area.length][1]) / 2]);
        gambar();
      });
    });
    a.forEach((p, i) => {
      const c = el('circle', { cx: p[0], cy: p[1], r, fill: '#fff', stroke: '#0b0e13', 'stroke-width': 2 });
      seret(c, (n) => { geo.area[i] = n; });
      c.addEventListener('contextmenu', (ev) => {
        ev.preventDefault();
        if (geo.area.length > 3) { geo.area.splice(i, 1); gambar(); } else toast('Area minimal 3 sudut.', 'galat');
      });
    });
    // garis
    geo.garis.forEach((g, gi) => {
      const [p, q] = g.titik.map(titikPx);
      const aktif = gi === pilih;
      const lebar = Math.max(4, W / 280);
      el('line', { x1: p[0], y1: p[1], x2: q[0], y2: q[1], stroke: '#000', 'stroke-width': lebar + 4, opacity: 0.55 });
      const ln = el('line', { x1: p[0], y1: p[1], x2: q[0], y2: q[1], stroke: aktif ? '#ff3d7f' : '#ff8fb5', 'stroke-width': lebar, style: 'cursor:pointer' });
      ln.addEventListener('pointerdown', () => { pilih = gi; panel(); gambar(); });
      const dx = q[0] - p[0], dy = q[1] - p[1], pj = Math.hypot(dx, dy) || 1;
      const nx = dy / pj, ny = -dx / pj, mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2, L = Math.max(40, W / 22);
      [[1, '#38d9f5', 'A', g.arah_a], [-1, '#ff3d7f', 'B', g.arah_b]].forEach(([t, w, huruf, nama]) => {
        const ex = mx + nx * L * t, ey = my + ny * L * t;
        el('line', { x1: mx, y1: my, x2: ex, y2: ey, stroke: w, 'stroke-width': 3 });
        const ah = 11, ux = nx * t, uy = ny * t;
        el('polygon', { points: `${ex + ux * ah},${ey + uy * ah} ${ex - uy * ah * 0.6},${ey + ux * ah * 0.6} ${ex + uy * ah * 0.6},${ey - ux * ah * 0.6}`, fill: w });
        const tx = el('text', { x: ex + ux * 26, y: ey + uy * 26 + 5, fill: '#fff', 'font-size': Math.max(15, W / 75), 'font-family': 'Bahnschrift, Arial Narrow, sans-serif', 'text-anchor': 'middle', 'paint-order': 'stroke', stroke: '#000', 'stroke-width': 4 });
        tx.textContent = `${huruf} · ${nama}`;
      });
      const label = el('text', { x: p[0] + 10, y: p[1] - 12, fill: '#fff', 'font-size': Math.max(15, W / 80), 'font-family': 'Bahnschrift, Arial Narrow, sans-serif', 'paint-order': 'stroke', stroke: '#000', 'stroke-width': 4 });
      label.textContent = g.nama;
      g.titik.forEach((tt, ti) => {
        const [x, y] = titikPx(tt);
        const c = el('circle', { cx: x, cy: y, r: r * 1.1, fill: '#fff', stroke: aktif ? '#ff3d7f' : '#ff8fb5', 'stroke-width': 3 });
        seret(c, (n) => { g.titik[ti] = n; pilih = gi; });
      });
    });
  }

  function panel() {
    $('#ed-garis', modal).innerHTML = geo.garis.map((g, i) => `
      <div class="editor-garis ${i === pilih ? 'pilih' : ''}" data-i="${i}">
        <div class="bar"><span>Nama</span><input type="text" data-k="nama" value="${esc(g.nama)}" maxlength="40"></div>
        <div class="bar"><span style="color:#38d9f5">Arah A</span><input type="text" data-k="arah_a" value="${esc(g.arah_a)}" maxlength="40"></div>
        <div class="bar"><span style="color:#ff3d7f">Arah B</span><input type="text" data-k="arah_b" value="${esc(g.arah_b)}" maxlength="40"></div>
        <div style="display:flex;gap:6px;justify-content:flex-end">
          <button class="tombol kecil" data-aksi="tukar" title="Balik arah A dan B">⇄ Tukar arah</button>
          <button class="tombol kecil bahaya" data-aksi="hapus">${IKON.hapus}Hapus</button>
        </div>
      </div>`).join('') || '<div class="petunjuk">Belum ada garis. Klik "+ Tambah garis".</div>';
    $$('.editor-garis', modal).forEach((kotak) => {
      const i = +kotak.dataset.i;
      kotak.addEventListener('pointerdown', () => { if (pilih !== i) { pilih = i; $$('.editor-garis', modal).forEach((x) => x.classList.toggle('pilih', +x.dataset.i === i)); gambar(); } });
      $$('input', kotak).forEach((inp) => inp.addEventListener('input', () => { geo.garis[i][inp.dataset.k] = inp.value; gambar(); }));
      $('[data-aksi="tukar"]', kotak).onclick = () => { geo.garis[i].titik.reverse(); gambar(); };
      $('[data-aksi="hapus"]', kotak).onclick = () => { geo.garis.splice(i, 1); pilih = 0; panel(); gambar(); };
    });
    $('#ed-tambah', modal).disabled = geo.garis.length >= 4;
  }

  $('#ed-tambah', modal).onclick = () => {
    const pakai = new Set(geo.garis.map((g) => g.nama));
    let n = geo.garis.length + 1;
    while (pakai.has(`Garis ${n}`)) n++;
    geo.garis.push(BAWAAN_GARIS(n));
    pilih = geo.garis.length - 1;
    panel(); gambar();
  };
  $('#ed-reset-area', modal).onclick = () => { geo.area = [[0.05, 0.55], [0.95, 0.55], [0.95, 0.98], [0.05, 0.98]]; gambar(); };
  const tutup = () => { modal.remove(); document.removeEventListener('keydown', esc_); };
  const esc_ = (e) => { if (e.key === 'Escape') tutup(); };
  document.addEventListener('keydown', esc_);
  $('#ed-batal', modal).onclick = tutup;
  modal.addEventListener('pointerdown', (e) => { if (e.target === modal) tutup(); });
  $('#ed-simpan', modal).onclick = async () => {
    const nama = geo.garis.map((g) => g.nama.trim());
    if (nama.some((n) => !n) || new Set(nama).size !== nama.length) { toast('Nama garis harus terisi dan berbeda satu sama lain.', 'galat'); return; }
    try {
      await kirim('/api/pengaturan', { geometri: geo });
      tutup();
      setelahSimpan?.();
    } catch (e) { toast(`Gagal menyimpan: ${e.message}`, 'galat'); }
  };
  panel();
  gambar();
}
