// 02 · Live Traffic Monitoring: video beranotasi, kendali deteksi, hitungan per kelas & garis, kepadatan realtime.
import { api, kirim, $, $$, esc, fmt, fmtInt, warna, namaKelas, urutKelas, ikonKelas, labelArah, kosong, toast,
  TINGKAT, WARNA_TINGKAT, KELAS_ORANG, IKON, durasi } from './util.js';
import { grafikWaktu, gauge } from './grafik.js';
import { bukaEditor } from './editor.js';

let akar, pewaktu = [], info = null, s = null, labelArahPeta = {};

const SAKELAR = [['kotak', 'Kotak'], ['label', 'Label'], ['mask', 'Mask segmentasi'], ['jejak', 'Jejak'], ['geometri', 'Garis & area'], ['conf', 'Confidence']];

export async function mulai(el) {
  akar = el;
  el.innerHTML = `
  <section class="grid g-73" style="align-items:start">
    <div class="grid">
      <div class="kartu">
        <div class="bilah-alat">
          <div class="kiri" id="lv-sakelar">${SAKELAR.map(([k, l]) => `<span class="sakelar" data-k="${k}"><i></i>${l}</span>`).join('')}</div>
          <div class="kanan">
            <button class="tombol kecil" id="lv-jeda">${IKON.jeda}Jeda deteksi</button>
            <button class="tombol kecil" id="lv-snap">${IKON.kamera}Snapshot</button>
            <button class="tombol kecil" id="lv-rekam">${IKON.rekam}Rekam</button>
            <button class="tombol kecil" id="lv-editor">${IKON.pena}Atur garis & area</button>
            <button class="tombol kecil" id="lv-penuh" title="Layar penuh">${IKON.layar}</button>
          </div>
        </div>
        <div class="layar" id="lv-layar" style="margin-top:12px">
          <img id="lv-video" alt="Video CCTV beranotasi">
          <div class="kosong" id="lv-kosong"><div><b>Menghubungkan ke CCTV…</b><span id="lv-kosong-teks"></span></div></div>
          <i class="sudut s1"></i><i class="sudut s2"></i><i class="sudut s3"></i><i class="sudut s4"></i>
          <div class="hud kanan-atas"><span class="rec sembunyi" id="lv-hud-rec">REC 00:00</span><span class="live" id="lv-hud-cam">LIVE</span><span id="lv-hud-model">–</span></div>
          <div class="hud kiri-bawah"><span id="lv-hud-frame">–</span></div>
        </div>
      </div>
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Realtime · 1 sampel per detik</div><h3>5 menit terakhir</h3></div>
          <div class="aksi legenda"><span><i class="titik" style="background:#38d9f5"></i>Kendaraan di frame</span>
            <span><i class="titik" style="background:#ffc531"></i>Di area pantau</span><span><i class="titik" style="background:#ff3d7f"></i>Okupansi area (%)</span></div></div>
        <canvas class="grafik" id="lv-realtime"></canvas>
      </div>
    </div>
    <div class="grid" style="align-content:start">
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Saat ini · di frame</div><h3>Objek terdeteksi</h3></div>
          <div class="aksi"><b class="angka" style="font-size:30px" id="lv-total">–</b></div></div>
        <div id="lv-kelas"></div>
      </div>
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Hari ini · melintas</div><h3>Garis hitung</h3></div></div>
        <div class="garis-hitung" id="lv-garis"></div>
      </div>
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Area pantau</div><h3>Kepadatan saat ini</h3></div>
          <div class="aksi"><span class="tingkat" id="lv-tingkat">–</span></div></div>
        <canvas class="grafik" id="lv-gauge" style="height:120px"></canvas>
        <div class="statistik-kecil" style="margin-top:10px">
          <div><span>Di area</span><b id="lv-area">–</b><small>kend.</small></div>
          <div><span>Parkir / diam lama</span><b id="lv-parkir">–</b><small>kend.</small></div>
          <div><span>Indeks gerak</span><b id="lv-gerak">–</b><small>bdn/dtk</small></div>
          <div><span>Pejalan kaki</span><b id="lv-orang">–</b><small>org</small></div>
        </div>
      </div>
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Kinerja</div><h3>Mesin & stream</h3></div></div>
        <div class="statistik-kecil" id="lv-kinerja"></div>
      </div>
    </div>
  </section>

  <section class="kartu">
    <div class="kartu-kepala"><div><div class="lbl">Potongan otomatis saat melintas garis</div><h3>Kendaraan terakhir yang terhitung</h3></div>
      <div class="aksi"><a class="tombol kecil" href="#/riwayat">Log lengkap →</a></div></div>
    <div class="galeri" id="lv-galeri"></div>
  </section>`;

  const img = $('#lv-video', el);
  img.onload = () => $('#lv-kosong', el)?.classList.add('sembunyi');
  img.onerror = () => { $('#lv-kosong', el)?.classList.remove('sembunyi'); setTimeout(() => { if (akar === el) img.src = `/stream.mjpg?t=${Date.now()}`; }, 3000); };
  img.src = '/stream.mjpg';

  $$('#lv-sakelar .sakelar', el).forEach((sk) => sk.addEventListener('click', async () => {
    const k = sk.dataset.k;
    const nyala = !sk.classList.contains('nyala');
    sk.classList.toggle('nyala', nyala);
    try { await kirim('/api/pengaturan', { tampilan: { [k]: nyala } }); } catch (e) { toast(`Gagal: ${e.message}`, 'galat'); }
  }));
  $('#lv-jeda', el).onclick = async () => {
    const r = await kirim('/api/kontrol', { jeda: !(s && s.mesin.jeda) });
    toast(r.jeda ? 'Deteksi dijeda. Video tetap tampil tanpa anotasi.' : 'Deteksi dilanjutkan.', 'ok');
  };
  $('#lv-snap', el).onclick = async () => {
    const r = await kirim('/api/kontrol', { snapshot: true });
    if (r.snapshot) toast(`Snapshot tersimpan: data/${r.snapshot}`, 'ok'); else toast('Belum ada frame untuk disimpan.', 'galat');
  };
  $('#lv-rekam', el).onclick = async () => {
    const aktif = !(s && s.rekam && s.rekam.aktif);
    const r = await kirim('/api/kontrol', { rekam: aktif });
    toast(aktif ? 'Merekam video beranotasi…' : `Rekaman disimpan: data/${r.rekam.berkas}`, 'ok');
  };
  $('#lv-editor', el).onclick = () => bukaEditor(async () => {
    toast('Garis hitung & area disimpan. Berlaku langsung.', 'ok');
    try { info = await api('/api/pengaturan'); } catch (e) { /* abaikan */ }
  });
  $('#lv-penuh', el).onclick = () => $('#lv-layar', el).requestFullscreen?.();

  try {
    info = await api('/api/pengaturan');
    const t = info.pengaturan.tampilan;
    $$('#lv-sakelar .sakelar', el).forEach((sk) => sk.classList.toggle('nyala', !!t[sk.dataset.k]));
  } catch (e) { /* abaikan */ }
  muatRealtime();
  muatGaleri();
  pewaktu = [setInterval(muatRealtime, 2000), setInterval(muatGaleri, 5000)];
}

export function berhenti() {
  pewaktu.forEach(clearInterval);
  const img = $('#lv-video', akar);
  if (img) { img.onerror = null; img.src = ''; }
  akar = null;
}

export function status(st) {
  s = st;
  if (!akar) return;
  const k = st.kini || {};
  const m = st.mesin;
  const valid = !!k.valid;
  // tombol
  const jeda = $('#lv-jeda', akar);
  jeda.innerHTML = m.jeda ? `${IKON.putar}Lanjutkan deteksi` : `${IKON.jeda}Jeda deteksi`;
  const rek = $('#lv-rekam', akar);
  rek.classList.toggle('aktif', !!st.rekam.aktif);
  rek.innerHTML = st.rekam.aktif ? `${IKON.stop}Stop rekam` : `${IKON.rekam}Rekam`;
  const hr = $('#lv-hud-rec', akar);
  hr.classList.toggle('sembunyi', !st.rekam.aktif);
  if (st.rekam.aktif) hr.textContent = `REC ${String(Math.floor(st.rekam.detik / 60)).padStart(2, '0')}:${String(st.rekam.detik % 60).padStart(2, '0')}`;
  // HUD
  const arsi = (window.__infoModel || {})[m.model] || m.model;
  $('#lv-hud-model', akar).textContent = m.status === 'berjalan' ? `${arsi} · imgsz ${m.imgsz} · ${fmt(m.fps, 1)} FPS` : m.status === 'jeda' ? 'DETEKSI DIJEDA' : m.status.toUpperCase();
  $('#lv-hud-cam', akar).textContent = st.sumber.status === 'online' ? 'LIVE' : st.sumber.status.toUpperCase();
  $('#lv-hud-frame', akar).textContent = st.sumber.lebar ? `${st.sumber.lebar}×${st.sumber.tinggi} · stream ${fmt(st.sumber.fps, 1)} fps · buffer ${fmt(st.sumber.tunda, 1)} dtk` : 'menunggu frame';
  $('#lv-kosong-teks', akar).textContent = st.sumber.pesan || '';

  // per kelas
  const pk = Object.entries(k.per_kelas || {}).sort((a, b) => urutKelas(a[0], b[0]));
  $('#lv-total', akar).textContent = valid ? fmtInt(k.kendaraan) : '–';
  const maks = Math.max(1, ...pk.map((x) => x[1]));
  $('#lv-kelas', akar).innerHTML = !valid ? kosong(m.jeda ? 'Deteksi dijeda' : 'Menunggu deteksi', m.pesan || '')
    : pk.length ? pk.map(([kl, n]) => `
      <div class="batang-kelas"><i class="titik" style="background:${warna(kl)}"></i>
        <div class="nama"><span>${esc(namaKelas(kl))}</span></div><b>${fmtInt(n)}</b>
        <div class="trek"><i style="width:${(100 * n) / maks}%;background:${warna(kl)}"></i></div></div>`).join('')
      : kosong('Jalan lengang', 'Tidak ada objek terdeteksi di frame ini.');

  // garis hitung (hari ini)
  const pa = st.hari_ini?.per_arah || {};
  const garis = (info?.pengaturan?.geometri?.garis || []);
  labelArahPeta = {};
  garis.forEach((g) => { labelArahPeta[`${g.nama}|A`] = g.arah_a; labelArahPeta[`${g.nama}|B`] = g.arah_b; });
  $('#lv-garis', akar).innerHTML = garis.length ? garis.map((g) => `
    <div class="gh">
      <div class="gh-judul"><span>${esc(g.nama)}</span><span class="redup">${fmtInt((pa[`${g.nama}|A`] || 0) + (pa[`${g.nama}|B`] || 0))} total</span></div>
      <div class="arah"><span style="color:var(--cyan)">${IKON.panahA}</span><span>A · ${esc(g.arah_a)}</span><b>${fmtInt(pa[`${g.nama}|A`] || 0)}</b></div>
      <div class="arah"><span style="color:var(--magenta)">${IKON.panahB}</span><span>B · ${esc(g.arah_b)}</span><b>${fmtInt(pa[`${g.nama}|B`] || 0)}</b></div>
    </div>`).join('') : kosong('Belum ada garis hitung', 'Klik "Atur garis & area".');

  // kepadatan
  const tk = $('#lv-tingkat', akar);
  tk.className = `tingkat ${valid ? `lv-${k.tingkat}` : ''}`;
  tk.textContent = valid ? TINGKAT[k.tingkat] : '–';
  const amb = info?.pengaturan?.kepadatan?.ambang_okupansi || [12, 25, 40];
  gauge($('#lv-gauge', akar), {
    tinggi: 120, nilai: valid ? k.okupansi_rata : 0, maks: Math.max(60, amb[2] * 1.4),
    teks: valid ? `${fmt(k.okupansi_rata, 1)}%` : '–', label: `OKUPANSI ${info?.pengaturan?.kepadatan?.jendela_detik || 30} DTK`,
    warna: valid ? WARNA_TINGKAT[k.tingkat] : '#3a4655',
    pita: [[amb[0], WARNA_TINGKAT[0]], [amb[1], WARNA_TINGKAT[1]], [amb[2], WARNA_TINGKAT[2]], [999, WARNA_TINGKAT[3]]],
  });
  $('#lv-area', akar).textContent = valid ? fmtInt(k.area) : '–';
  $('#lv-parkir', akar).textContent = valid ? fmtInt(k.parkir) : '–';
  $('#lv-gerak', akar).textContent = valid && k.gerak_rata !== null ? fmt(k.gerak_rata, 2) : '–';
  $('#lv-orang', akar).textContent = valid ? fmtInt(k.orang) : '–';

  // kinerja
  const so = st.sumber;
  $('#lv-kinerja', akar).innerHTML = [
    ['FPS deteksi', m.status === 'berjalan' ? fmt(m.fps, 1) : '–', 'fps'], ['Waktu inferensi', m.status === 'berjalan' ? fmtInt(m.ms) : '–', 'ms'],
    ['FPS stream', fmt(so.fps, 1), 'fps'], ['Ukuran input', m.imgsz, 'px'],
    ['Perangkat', esc(m.perangkat), ''], ['Pelacakan', m.pelacakan ? 'ByteTrack' : 'mati', ''],
    ['Sambung ulang', fmtInt(so.sambung_ulang), 'kali'], ['Aktif selama', durasi(st.uptime), ''],
  ].map(([a, b, c]) => `<div><span>${a}</span><b>${b}</b><small>${c}</small></div>`).join('');
}

async function muatRealtime() {
  if (!akar) return;
  let d;
  try { d = await api('/api/realtime?detik=300'); } catch (e) { return; }
  if (!akar) return;
  const lbl = d.map((x) => x.t);
  const jam = (t) => { const z = new Date(t * 1000); return `${String(z.getHours()).padStart(2, '0')}:${String(z.getMinutes()).padStart(2, '0')}:${String(z.getSeconds()).padStart(2, '0')}`; };
  grafikWaktu($('#lv-realtime', akar), {
    tinggi: 260, label: lbl, labelX: (i) => jam(lbl[i]), judulTooltip: (i) => jam(lbl[i]),
    seri: [
      { nama: 'Okupansi area', data: d.map((x) => (x.valid ? x.okup_rata : null)), warna: '#ff3d7f', jenis: 'area', sumbu: 'kanan', formatTooltip: (x) => `${fmt(x, 1)}%` },
      { nama: 'Kendaraan di frame', data: d.map((x) => (x.valid ? x.kend : null)), warna: '#38d9f5', jenis: 'garis' },
      { nama: 'Di area pantau', data: d.map((x) => (x.valid ? x.area : null)), warna: '#ffc531', jenis: 'garis' },
    ],
    formatY: fmtInt, formatY2: (x, l) => `${fmt(x, l < 1 ? 1 : 0)}%`,
  });
}

async function muatGaleri() {
  if (!akar) return;
  let d;
  try { d = await api('/api/kejadian?rentang=hari_ini&ukuran=16'); } catch (e) { return; }
  if (!akar) return;
  const ada = d.baris.filter((e) => !KELAS_ORANG.has(e.kelas));
  $('#lv-galeri', akar).innerHTML = ada.length ? ada.slice(0, 16).map((e) => `
    <figure>${e.potongan ? `<img src="/berkas/${encodeURI(e.potongan)}" alt="${esc(e.kelas)}" loading="lazy">`
      : `<div style="aspect-ratio:4/3;display:grid;place-items:center;color:${warna(e.kelas)}"><div style="width:56px">${ikonKelas(e.kelas)}</div></div>`}
      <figcaption><b style="color:${warna(e.kelas)}">${esc(namaKelas(e.kelas))}</b><span>arah ${esc(e.arah)} · ${esc(e.waktu.slice(11, 19))}</span></figcaption></figure>`).join('')
    : kosong('Belum ada kendaraan yang terhitung hari ini', 'Potongan gambar disimpan otomatis setiap kali kendaraan melintasi garis.');
}
