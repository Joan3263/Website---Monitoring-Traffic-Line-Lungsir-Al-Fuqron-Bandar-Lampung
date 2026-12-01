// 03 · Traffic Analytics: volume per waktu, okupansi & gerak, distribusi kepadatan, profil jam, pola mingguan, peta lintasan.
import { api, kirim, $, esc, fmt, fmtInt, warna, namaKelas, labelArah, kosong, toast, durasi, parseWaktu,
  labelBucket, labelBucketPanjang, sumbuWaktu, htmlRentang, pasangRentang, queryRentang, TINGKAT, WARNA_TINGKAT, HARI_SINGKAT, IKON } from './util.js';
import { grafikWaktu, pitaTingkat, petaPanas } from './grafik.js';

let akar, pewaktu;
const pilihan = { rentang: 'hari_ini', interval: '', arah: '' };
const WARNA_ARAH = ['#38d9f5', '#ff3d7f', '#ffc531', '#9be15d', '#7c8cff', '#ff7a45', '#e879f9', '#34d399'];

const kpi = (id, label) => `<div class="kartu kpi" id="an-${id}"><div class="lbl">${label}</div><div class="nilai"><b>–</b><span></span></div><div class="sub"></div></div>`;

export function mulai(el) {
  akar = el;
  el.innerHTML = `
  <section class="kartu bilah-alat">
    <div class="kiri">${htmlRentang('an', pilihan)}</div>
    <div class="kanan"><select id="an-arah"><option value="">Semua arah</option></select></div>
  </section>
  <section class="grid g-4">
    ${kpi('total', 'Total kendaraan')}${kpi('perjam', 'Rata-rata per jam')}${kpi('sibuk', 'Jam tersibuk')}${kpi('padat', 'Waktu padat / macet')}
  </section>
  <section class="kartu">
    <div class="kartu-kepala"><div><div class="lbl" id="an-lbl-volume">Volume</div><h3>Volume lalu lintas per arah</h3></div>
      <div class="aksi legenda" id="an-leg-volume"></div></div>
    <canvas class="grafik" id="an-volume"></canvas>
    <div class="catatan-kecil">Celah pada grafik = periode ketika dashboard tidak berjalan. Arahkan kursor ke batang untuk melihat cakupan data.</div>
  </section>
  <section class="grid g-2">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Area pantau</div><h3>Okupansi jalan & indeks gerak</h3></div>
        <div class="aksi legenda"><span><i class="titik" style="background:#ff3d7f"></i>Okupansi (%)</span><span><i class="titik" style="background:#38d9f5"></i>Indeks gerak (panjang badan/detik)</span></div></div>
      <canvas class="grafik" id="an-okupansi"></canvas>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Durasi tiap tingkat</div><h3>Distribusi tingkat kepadatan</h3></div></div>
      <div class="pita-tingkat" id="an-pita"></div>
      <div class="distribusi" id="an-distribusi"></div>
      <div class="catatan-kecil" id="an-cara-tingkat"></div>
    </div>
  </section>
  <section class="grid g-2">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Rata-rata kendaraan per jam</div><h3>Profil per jam (00–23)</h3></div></div>
      <canvas class="grafik" id="an-profil"></canvas>
      <div class="catatan-kecil">Dinormalkan dengan lama pemantauan tiap jam, jadi jam yang hanya terpantau sebagian tetap sebanding. Kuning = 3 jam tersibuk.</div>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Hari × jam · kendaraan per jam</div><h3>Pola mingguan</h3></div></div>
      <div id="an-minggu"></div>
    </div>
  </section>
  <section class="grid g-2">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Akumulasi jejak tracking</div><h3>Peta lintasan kendaraan</h3></div>
        <div class="aksi"><button class="tombol kecil" id="an-peta-muat">${IKON.muat}Perbarui</button><button class="tombol kecil" id="an-peta-reset">${IKON.hapus}Reset</button></div></div>
      <div class="layar" style="aspect-ratio:16/9"><img id="an-peta" alt="Peta lintasan kendaraan"><i class="sudut s1"></i><i class="sudut s2"></i><i class="sudut s3"></i><i class="sudut s4"></i></div>
      <div class="catatan-kecil">Warna panas = jalur yang paling sering dilalui kendaraan bergerak (kendaraan parkir tidak ikut tergambar). Dikumpulkan sejak reset terakhir.</div>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Dihitung otomatis dari data</div><h3>Temuan</h3></div></div>
      <ul class="temuan" id="an-temuan"></ul>
    </div>
  </section>`;
  pasangRentang(el, 'an', pilihan, muat);
  $('#an-arah', el).onchange = (e) => { pilihan.arah = e.target.value; muat(); };
  $('#an-peta', el).src = `/api/peta.jpg?t=${Date.now()}`;
  $('#an-peta-muat', el).onclick = () => { $('#an-peta', el).src = `/api/peta.jpg?t=${Date.now()}`; };
  $('#an-peta-reset', el).onclick = async () => {
    if (!confirm('Kosongkan peta lintasan? Data hitungan tidak ikut terhapus.')) return;
    await kirim('/api/kontrol', { reset_peta: true });
    $('#an-peta', el).src = `/api/peta.jpg?t=${Date.now()}`;
    toast('Peta lintasan dikosongkan.', 'ok');
  };
  muat();
  pewaktu = setInterval(() => { if (['hari_ini', '24j'].includes(pilihan.rentang)) muat(); }, 60000);
}

export function berhenti() { clearInterval(pewaktu); akar = null; }

function setKpi(id, nilai, satuan, sub) {
  const k = $(`#an-${id}`, akar);
  k.querySelector('.nilai b').innerHTML = nilai;
  k.querySelector('.nilai span').innerHTML = satuan;
  k.querySelector('.sub').innerHTML = sub;
}

async function muat() {
  let d;
  try { d = await api(`/api/analitik?${queryRentang(pilihan, { arah: pilihan.arah })}`); } catch (e) { toast(`Gagal memuat analitik: ${e.message}`, 'galat'); return; }
  if (!akar) return;
  const r = d.ringkas, s = d.seri, iv = d.rentang.interval;
  // pilihan arah
  const sel = $('#an-arah', akar);
  const kunciArah = [...new Set([...Object.keys(d.label_arah), ...Object.keys(r.per_arah)])].sort();
  const lama = sel.value;
  sel.innerHTML = '<option value="">Semua arah</option>' + kunciArah.map((k) => `<option value="${esc(k)}">${esc(labelArah(k, d.label_arah))}</option>`).join('');
  sel.value = kunciArah.includes(lama) ? lama : '';

  const detikLv = r.tingkat_detik.reduce((a, b) => a + b, 0);
  setKpi('total', fmtInt(r.total), 'kend.', `<span>${fmt(r.jam_data, 1)} jam data · pejalan kaki ${fmtInt(r.orang)}</span>`);
  setKpi('perjam', r.per_jam === null ? '–' : fmtInt(r.per_jam), 'kend/jam', `<span>okupansi rata-rata ${r.okupansi === null ? '–' : fmt(r.okupansi, 1) + '%'}</span>`);
  if (r.jam_sibuk.length) {
    const j = r.jam_sibuk[0];
    setKpi('sibuk', j.jam, `${fmtInt(j.per_jam)} kend/jam`, `<span>${esc(tglPendek(j.tanggal))} · ${fmtInt(j.jumlah)} kendaraan</span>`);
  } else setKpi('sibuk', '–', '', '<span>butuh ≥ 30 menit data dalam satu jam</span>');
  const padat = r.tingkat_detik[2] + r.tingkat_detik[3];
  setKpi('padat', detikLv ? durasi(padat) : '–', '', detikLv ? `<span>${fmt((100 * padat) / detikLv, 1)}% dari waktu pantau · macet ${durasi(r.tingkat_detik[3])}</span>` : '<span>belum ada data</span>');

  // volume per arah
  const arah = Object.keys(s.per_arah).sort();
  $('#an-lbl-volume', akar).textContent = `Volume · per ${iv >= 1440 ? 'hari' : iv >= 60 ? 'jam' : `${iv} menit`}`;
  $('#an-leg-volume', akar).innerHTML = arah.map((k, i) => `<span><i class="titik" style="background:${WARNA_ARAH[i % WARNA_ARAH.length]}"></i>${esc(labelArah(k, d.label_arah))}</span>`).join('');
  const puncak = s.total.reduce((b, x, i) => (x !== null && (b < 0 || x > s.total[b]) ? i : b), -1);
  grafikWaktu($('#an-volume', akar), {
    tinggi: 280, label: s.label, sumbu: sumbuWaktu(s.label, iv), judulTooltip: (i) => labelBucketPanjang(s.label[i], iv),
    seri: arah.length ? arah.map((k, i) => ({ nama: labelArah(k, d.label_arah), data: s.per_arah[k], warna: WARNA_ARAH[i % WARNA_ARAH.length], jenis: 'batang', tumpuk: 'a' }))
      : [{ nama: 'Total', data: s.total, warna: '#ffc531', jenis: 'batang', tumpuk: 'a' }],
    formatY: fmtInt, sorot: puncak,
    barisTambahan: (i) => [['#555', 'Total', s.total[i] === null ? 'tidak ada data' : fmtInt(s.total[i])], ['#555', 'Cakupan data', `${fmt(100 * s.cakupan[i], 0)}%`]],
  });

  // okupansi & gerak
  grafikWaktu($('#an-okupansi', akar), {
    tinggi: 230, label: s.label, sumbu: sumbuWaktu(s.label, iv), judulTooltip: (i) => labelBucketPanjang(s.label[i], iv),
    seri: [
      { nama: 'Okupansi', data: s.okupansi, warna: '#ff3d7f', jenis: 'area', formatTooltip: (x) => `${fmt(x, 1)}%` },
      { nama: 'Indeks gerak', data: s.gerak, warna: '#38d9f5', jenis: 'garis', sumbu: 'kanan', formatTooltip: (x) => fmt(x, 2) },
    ],
    barisTambahan: (i) => [['#ffc531', 'Rata-rata kendaraan di frame', s.kend_rata[i] === null ? '–' : fmt(s.kend_rata[i], 1)]],
    formatY: (x, l) => `${fmt(x, l < 1 ? 1 : 0)}%`, formatY2: (x, l) => fmt(x, l < 1 ? 1 : 0),
  });

  // distribusi tingkat
  const total = detikLv || 1;
  $('#an-pita', akar).innerHTML = r.tingkat_detik.map((x, i) => `<i style="flex:${x};background:${WARNA_TINGKAT[i]}" title="${TINGKAT[i]}"></i>`).join('');
  $('#an-distribusi', akar).innerHTML = detikLv ? r.tingkat_detik.map((x, i) => `
    <div class="d"><span><i class="titik" style="background:${WARNA_TINGKAT[i]};margin-right:7px"></i>${TINGKAT[i]}</span>
      <div class="trek"><i style="width:${(100 * x) / total}%;background:${WARNA_TINGKAT[i]}"></i></div>
      <b>${fmt((100 * x) / total, 1)}%</b></div>
    <div style="margin:-6px 0 0 120px;font-size:11.5px;color:var(--teks-3)">${durasi(x)}</div>`).join('')
    : kosong('Belum ada data kepadatan', 'Tingkat dihitung tiap detik saat deteksi berjalan.');
  $('#an-cara-tingkat', akar).textContent = 'Tingkat ditentukan tiap detik dari okupansi area pantau (rata-rata 30 detik) dan naik satu tingkat bila kendaraan di area nyaris berhenti. Ambang bisa diubah di menu 08.';

  // profil jam
  const pj = d.profil.jam;
  const top = pj.filter((x) => x.rata !== null).sort((a, b) => b.rata - a.rata).slice(0, 3).map((x) => x.jam);
  grafikWaktu($('#an-profil', akar), {
    tinggi: 230, label: pj.map((x) => `${String(x.jam).padStart(2, '0')}:00`),
    judulTooltip: (i) => `${String(i).padStart(2, '0')}:00 – ${String(i + 1).padStart(2, '0')}:00`,
    seri: [
      { nama: 'Jam sibuk', data: pj.map((x) => (top.includes(x.jam) ? x.rata : null)), warna: '#ffc531', jenis: 'batang', tumpuk: 'p' },
      { nama: 'Rata-rata', data: pj.map((x) => (top.includes(x.jam) ? null : x.rata)), warna: '#38d9f5', jenis: 'batang', tumpuk: 'p' },
    ],
    formatY: fmtInt, formatTooltip: (x) => `${fmtInt(x)} kend/jam`,
    barisTambahan: (i) => [['#555', 'Lama pantau', `${pj[i].cakupan_menit} menit`]],
  });

  // pola mingguan
  const adaMinggu = d.profil.minggu.flat().some((x) => x !== null);
  if (adaMinggu) {
    petaPanas($('#an-minggu', akar), {
      baris: HARI_SINGKAT, kolom: [...Array(24).keys()].map((j) => String(j).padStart(2, '0')), nilai: d.profil.minggu,
      lompatKolom: 3, warna: '#ffc531', namaNilai: 'Rata-rata', format: (x) => `${fmtInt(x)} kend/jam`,
    });
  } else $('#an-minggu', akar).innerHTML = kosong('Belum cukup data', 'Pola terbentuk setelah dashboard berjalan di beberapa hari & jam berbeda.');

  temuan(d, pj, arah, r);
}

function tglPendek(iso) {
  const dt = parseWaktu(`${iso} 00:00`);
  return dt.toLocaleDateString('id-ID', { weekday: 'short', day: 'numeric', month: 'short' });
}

function temuan(d, pj, arah, r) {
  const t = [];
  const ada = pj.filter((x) => x.rata !== null);
  if (!r.total && !ada.length) {
    $('#an-temuan', akar).innerHTML = `<li>${IKON.info}<div>Belum ada data pada rentang ini. Biarkan dashboard berjalan; temuan muncul otomatis.</div></li>`;
    return;
  }
  if (ada.length) {
    const maks = ada.reduce((a, b) => (b.rata > a.rata ? b : a));
    const min = ada.reduce((a, b) => (b.rata < a.rata ? b : a));
    t.push([IKON.grafik, `Jam paling ramai <b>${String(maks.jam).padStart(2, '0')}:00–${String(maks.jam + 1).padStart(2, '0')}:00</b> dengan rata-rata <b>${fmtInt(maks.rata)}</b> kendaraan/jam.`]);
    if (ada.length > 1) t.push([IKON.jam, `Paling lengang pukul <b>${String(min.jam).padStart(2, '0')}:00–${String(min.jam + 1).padStart(2, '0')}:00</b> (${fmtInt(min.rata)} kend/jam).`]);
  }
  if (r.dominan) t.push([IKON.info, `<b>${esc(namaKelas(r.dominan.kelas))}</b> mendominasi: <b>${fmt(r.dominan.persen, 1)}%</b> dari ${fmtInt(r.total)} kendaraan yang melintas.`]);
  const pa = Object.entries(r.per_arah).sort((a, b) => b[1] - a[1]);
  if (pa.length > 1 && r.total) t.push([IKON.panahA, `Arah terpadat <b>${esc(labelArah(pa[0][0], d.label_arah))}</b> membawa <b>${fmt((100 * pa[0][1]) / r.total, 1)}%</b> kendaraan.`]);
  const lv = r.tingkat_detik, tot = lv.reduce((a, b) => a + b, 0);
  if (tot) {
    const p = lv[2] + lv[3];
    t.push([IKON.peringatan, p ? `Lalu lintas <b>padat atau macet</b> selama <b>${durasi(p)}</b> (${fmt((100 * p) / tot, 1)}% waktu pantau).`
      : `Tidak ada periode padat/macet; ${fmt((100 * lv[0]) / tot, 1)}% waktu berstatus <b>lancar</b>.`]);
  }
  t.push([IKON.laporan, `Data mencakup <b>${fmt(r.jam_data, 1)} jam</b> pemantauan dengan maksimum <b>${fmtInt(r.kend_maks)}</b> kendaraan sekaligus di frame.`]);
  $('#an-temuan', akar).innerHTML = t.map(([ik, s]) => `<li>${ik}<div>${s}</div></li>`).join('');
}
