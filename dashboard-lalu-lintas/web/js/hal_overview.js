// 01 · Overview Dashboard: ringkasan hari ini, video langsung, komposisi, arah, tren 3 jam, aktivitas & peringatan.
import { api, $, esc, fmt, fmtInt, warna, namaKelas, urutKelas, ikonKelas, labelArah, chipDelta, kosong,
  parseWaktu, jamMenit, labelBucketPanjang, sumbuWaktu, TINGKAT, WARNA_TINGKAT, KELAS_ORANG, IKON } from './util.js';
import { grafikWaktu, grafikDonat, sparkline, pitaTingkat } from './grafik.js';

let akar, pewaktu, data = null, s = null;

const kpi = (id, label, extra = '') => `
  <div class="kartu kpi" id="kpi-${id}">
    <div class="lbl">${label}</div>${extra}
    <div class="nilai"><b>–</b><span></span></div>
    <div class="sub">memuat…</div>
  </div>`;

export function mulai(el) {
  akar = el;
  el.innerHTML = `
  <section class="grid g-6">
    ${kpi('total', 'Kendaraan hari ini', '<canvas class="spark" id="ov-spark"></canvas>')}
    ${kpi('arus', 'Arus 5 menit')}
    ${kpi('area', 'Di area pantau')}
    ${kpi('tingkat', 'Tingkat lalu lintas')}
    ${kpi('dominan', 'Jenis dominan')}
    ${kpi('sibuk', 'Jam tersibuk')}
  </section>

  <section class="grid g-21">
    <div class="kartu">
      <div class="kartu-kepala">
        <div><div class="lbl">Live · deteksi YOLO26-seg</div><h3>Pantauan langsung persimpangan</h3></div>
        <div class="aksi"><a class="tombol kecil" href="#/live">Buka Live Monitoring →</a></div>
      </div>
      <div class="layar" id="ov-layar">
        <img id="ov-video" alt="Video CCTV beranotasi">
        <div class="kosong" id="ov-kosong"><div><b>Menunggu video CCTV…</b><span id="ov-kosong-teks"></span></div></div>
        <i class="sudut s1"></i><i class="sudut s2"></i><i class="sudut s3"></i><i class="sudut s4"></i>
        <div class="hud kanan-atas"><span class="live" id="ov-hud-cam">CCTV 249</span><span id="ov-hud-model">–</span></div>
        <div class="hud kiri-bawah"><span id="ov-hud-frame">–</span></div>
      </div>
    </div>
    <div class="grid" style="align-content:start">
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Hari ini · melintas garis</div><h3>Komposisi kendaraan</h3></div></div>
        <div style="display:grid;grid-template-columns:150px 1fr;gap:14px;align-items:center">
          <canvas class="grafik" id="ov-donat" style="height:150px"></canvas>
          <div id="ov-komposisi"></div>
        </div>
      </div>
      <div class="kartu">
        <div class="kartu-kepala"><div><div class="lbl">Hari ini · per arah</div><h3>Arah lalu lintas</h3></div></div>
        <div id="ov-arah"></div>
      </div>
    </div>
  </section>

  <section class="grid g-2">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Volume · per 5 menit</div><h3>3 jam terakhir per jenis kendaraan</h3></div>
        <div class="aksi legenda" id="ov-leg-volume"></div></div>
      <canvas class="grafik" id="ov-volume"></canvas>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Kepadatan · per menit</div><h3>Status lalu lintas 3 jam terakhir</h3></div>
        <div class="aksi legenda">${TINGKAT.map((t, i) => `<span><i class="titik" style="background:${WARNA_TINGKAT[i]}"></i>${t}</span>`).join('')}</div></div>
      <div class="pita-tingkat" id="ov-pita"></div>
      <canvas class="grafik" id="ov-okupansi" style="margin-top:12px"></canvas>
    </div>
  </section>

  <section class="grid g-2">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Kejadian · garis hitung</div><h3>Aktivitas terbaru</h3></div>
        <div class="aksi"><a class="tombol kecil" href="#/riwayat">Semua kejadian →</a></div></div>
      <div class="daftar-kejadian" id="ov-kejadian"></div>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Sistem</div><h3>Peringatan & status</h3></div></div>
      <div id="ov-peringatan"></div>
    </div>
  </section>`;

  const img = $('#ov-video', el);
  img.onload = () => $('#ov-kosong', el)?.classList.add('sembunyi');
  img.onerror = () => { $('#ov-kosong', el)?.classList.remove('sembunyi'); setTimeout(() => { if (akar === el) img.src = `/stream.mjpg?t=${Date.now()}`; }, 3000); };
  img.src = '/stream.mjpg';
  muat();
  pewaktu = setInterval(muat, 10000);
}

export function berhenti() {
  clearInterval(pewaktu);
  const img = $('#ov-video', akar);
  if (img) { img.onerror = null; img.src = ''; }
  akar = null;
}

async function muat() {
  try {
    data = await api('/api/overview');
  } catch (e) { return; }
  if (!akar) return;
  gambarSemua();
}

function setKpi(id, nilai, satuan, sub, kelas = '') {
  const k = $(`#kpi-${id}`, akar);
  if (!k) return;
  const b = k.querySelector('.nilai b');
  b.innerHTML = nilai;
  b.className = kelas;
  k.querySelector('.nilai span').innerHTML = satuan;
  k.querySelector('.sub').innerHTML = sub;
}

export function status(st) {
  s = st;
  if (!akar) return;
  const h = st.hari_ini || {};
  const sub = data && data.kemarin_sd_jam_ini
    ? `${chipDelta(h.total, data.kemarin_sd_jam_ini)}<span>vs kemarin s.d. jam ini (${fmtInt(data.kemarin_sd_jam_ini)})</span>`
    : '<span>sejak 00:00 · melintas garis hitung</span>';
  setKpi('total', fmtInt(h.total), 'kend.', sub);
  const k = st.kini || {};
  if (k.valid) {
    setKpi('area', fmtInt(k.area), 'kendaraan',
      `<span>di frame ${fmtInt(k.kendaraan)}</span><span class="redup-2">·</span><span>parkir ${fmtInt(k.parkir)}</span><span class="redup-2">·</span><span>pejalan ${fmtInt(k.orang)}</span>`);
    setKpi('tingkat', TINGKAT[k.tingkat], '',
      `<span>okupansi ${fmt(k.okupansi_rata, 1)}%</span><span class="redup-2">·</span><span>gerak ${k.gerak_rata === null ? '–' : fmt(k.gerak_rata, 2)}</span>`,
      `lv-${k.tingkat}`);
    $('#kpi-tingkat .nilai b', akar).style.fontSize = '25px';
  } else {
    const pesan = st.mesin.status === 'jeda' ? 'deteksi dijeda' : st.sumber.status !== 'online' ? 'menunggu stream' : st.mesin.status === 'memuat' ? 'memuat model' : 'belum ada data';
    setKpi('area', '–', '', `<span>${pesan}</span>`);
    setKpi('tingkat', '–', '', `<span>${pesan}</span>`);
  }
  const m = st.mesin;
  const arsi = (window.__infoModel || {})[m.model] || m.model;
  $('#ov-hud-model', akar).textContent = m.status === 'berjalan' ? `${arsi} · ${fmt(m.fps, 1)} FPS` : m.status.toUpperCase();
  $('#ov-hud-cam', akar).textContent = (st.kamera || 'CCTV').split('·')[0].trim();
  $('#ov-hud-frame', akar).textContent = st.sumber.lebar ? `${st.sumber.lebar}×${st.sumber.tinggi} · ${fmt(st.sumber.fps, 1)} fps` : '–';
  const kos = $('#ov-kosong-teks', akar);
  if (kos) kos.textContent = st.sumber.pesan || '';
}

function gambarSemua() {
  const d = data;
  const hi = d.hari_ini;
  // KPI berbasis data overview
  setKpi('arus', d.arus_menit === null ? '–' : fmt(d.arus_menit, 1), 'kend/menit',
    d.arus_menit === null ? '<span>butuh ≥ 1 menit data deteksi</span>' : `<span>≈ ${fmtInt(d.arus_jam)} kendaraan per jam</span>`);
  if (hi.dominan) {
    setKpi('dominan', esc(namaKelas(hi.dominan.kelas)), `${fmt(hi.dominan.persen, 1)}%`, `<span>${fmtInt(hi.dominan.jumlah)} dari ${fmtInt(hi.total)} kendaraan hari ini</span>`);
    $('#kpi-dominan .nilai b', akar).style.color = warna(hi.dominan.kelas);
  } else setKpi('dominan', '–', '', '<span>belum ada kendaraan melintas</span>');
  if (hi.jam_sibuk && hi.jam_sibuk.length) {
    const j = hi.jam_sibuk[0];
    setKpi('sibuk', j.jam, `– ${String(+j.jam.slice(0, 2) + 1).padStart(2, '0')}:00`, `<span>${fmtInt(j.jumlah)} kendaraan · ${fmtInt(j.per_jam)} kend/jam</span>`);
  } else setKpi('sibuk', '–', '', '<span>butuh ≥ 30 menit data dalam satu jam</span>');
  sparkline($('#ov-spark', akar), d.spark, '#ffc531');
  if (s) status(s);

  // komposisi
  const kelas = Object.entries(hi.per_kelas).sort((a, b) => b[1] - a[1]);
  grafikDonat($('#ov-donat', akar), {
    tinggi: 150, data: kelas.map(([k, n]) => ({ nama: namaKelas(k), nilai: n, warna: warna(k) })),
    tengah: { atas: fmtInt(hi.total), bawah: 'KENDARAAN' }, format: fmtInt,
  });
  $('#ov-komposisi', akar).innerHTML = kelas.length ? kelas.map(([k, n]) => `
    <div class="batang-kelas"><i class="titik" style="background:${warna(k)}"></i>
      <div class="nama"><span>${esc(namaKelas(k))}</span><span class="redup">${fmt((100 * n) / (hi.total || 1), 1)}%</span></div><b>${fmtInt(n)}</b>
      <div class="trek"><i style="width:${(100 * n) / (kelas[0][1] || 1)}%;background:${warna(k)}"></i></div></div>`).join('')
    : kosong('Belum ada data', 'Jumlah muncul saat kendaraan melintasi garis hitung.');

  // arah
  const garis = {};
  for (const [kunci, lbl] of Object.entries(d.label_arah)) garis[kunci.split('|')[0]] = true;
  for (const kunci of Object.keys(hi.per_arah)) garis[kunci.split('|')[0]] = true;
  $('#ov-arah', akar).innerHTML = Object.keys(garis).length ? Object.keys(garis).map((g) => {
    const a = hi.per_arah[`${g}|A`] || 0, b = hi.per_arah[`${g}|B`] || 0, t = a + b || 1;
    return `<div style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--teks-2);margin-bottom:6px"><span>${esc(g)}</span><span>${fmtInt(a + b)} kendaraan</span></div>
      <div style="display:flex;height:10px;border-radius:6px;overflow:hidden;background:#19212b"><i style="width:${(100 * a) / t}%;background:var(--cyan)"></i><i style="width:${(100 * b) / t}%;background:var(--magenta)"></i></div>
      <div style="display:flex;justify-content:space-between;margin-top:7px;font-size:12px">
        <span><b class="angka" style="font-size:16px">${fmtInt(a)}</b> <span class="redup">A · ${esc(labelArah(`${g}|A`, d.label_arah).split('·').pop())}</span></span>
        <span style="text-align:right"><span class="redup">B · ${esc(labelArah(`${g}|B`, d.label_arah).split('·').pop())}</span> <b class="angka" style="font-size:16px">${fmtInt(b)}</b></span>
      </div></div>`;
  }).join('') : kosong('Belum ada garis hitung', 'Atur di menu 02 → Atur garis & area.');

  // volume 3 jam
  const v = d.volume_3j;
  const kls = Object.keys(v.per_kelas).sort(urutKelas);
  $('#ov-leg-volume', akar).innerHTML = kls.map((k) => `<span><i class="titik" style="background:${warna(k)}"></i>${esc(namaKelas(k))}</span>`).join('');
  grafikWaktu($('#ov-volume', akar), {
    tinggi: 220, label: v.label, sumbu: sumbuWaktu(v.label, 5),
    judulTooltip: (i) => labelBucketPanjang(v.label[i], 5),
    seri: kls.length ? kls.map((k) => ({ nama: namaKelas(k), data: v.per_kelas[k], warna: warna(k), jenis: 'batang', tumpuk: 'k' }))
      : [{ nama: 'Total', data: v.total, warna: '#ffc531', jenis: 'batang', tumpuk: 'k' }],
    formatY: fmtInt,
    barisTambahan: (i) => [['#666', 'Total', v.total[i] === null ? 'tidak ada data' : fmtInt(v.total[i])]],
  });

  // tingkat 3 jam
  const t = d.tingkat_3j;
  pitaTingkat($('#ov-pita', akar), t.tingkat, t.label, WARNA_TINGKAT, TINGKAT, (i) => jamMenit(parseWaktu(t.label[Math.min(i, t.label.length - 1)])));
  grafikWaktu($('#ov-okupansi', akar), {
    tinggi: 150, label: t.label, sumbu: sumbuWaktu(t.label, 1), judulTooltip: (i) => jamMenit(parseWaktu(t.label[i])),
    seri: [{ nama: 'Okupansi area', data: t.okupansi, warna: '#ff3d7f', jenis: 'area' }],
    formatY: (x, l) => `${fmt(x, l < 1 ? 1 : 0)}%`, formatTooltip: (x) => `${fmt(x, 1)}%`,
  });

  // kejadian
  $('#ov-kejadian', akar).innerHTML = d.kejadian.length ? d.kejadian.slice(0, 8).map((e) => `
    <div class="kejadian">
      <div class="foto" style="${e.potongan ? `background-image:url('/berkas/${encodeURI(e.potongan)}')` : `color:${warna(e.kelas)}`}">${e.potongan ? '' : ikonKelas(e.kelas)}</div>
      <div class="isi"><b style="color:${warna(e.kelas)}">${esc(namaKelas(e.kelas))}</b> <span class="redup mono" style="font-size:11px">#${e.track}</span>
        <div>${esc(labelArah(`${e.garis}|${e.arah}`, d.label_arah))} · conf ${fmt(e.conf, 2)}</div></div>
      <div class="waktu">${esc(e.waktu.slice(11))}</div>
    </div>`).join('') : kosong('Belum ada kendaraan melintas', 'Setiap kendaraan yang melewati garis hitung akan tercatat di sini.');

  // peringatan
  $('#ov-peringatan', akar).innerHTML = d.peringatan.length ? d.peringatan.map((p) => `
    <div class="peringatan p-${esc(p.tingkat)}"><i></i><div><p>${esc(p.pesan)}</p><span>${esc(p.waktu)} · ${esc(p.jenis)}</span></div></div>`).join('')
    : kosong('Tidak ada peringatan', 'Stream, model, dan kepadatan dipantau otomatis.');
}
