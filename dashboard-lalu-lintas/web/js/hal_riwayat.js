// 07 · Historical Data & Reports: telusuri data per interval, log kejadian, snapshot/rekaman, ekspor Excel/CSV, laporan PDF.
import { api, $, $$, esc, fmt, fmtInt, warna, namaKelas, urutKelas, labelArah, kosong, toast, durasi,
  labelBucket, labelBucketPanjang, sumbuWaktu, htmlRentang, pasangRentang, queryRentang, TINGKAT, WARNA_TINGKAT, KELAS_ORANG, IKON, ikonKelas } from './util.js';
import { grafikWaktu } from './grafik.js';

let akar;
const pilihan = { rentang: '7h', interval: '', kelas: [], arah: '', tab: 'ringkasan', halaman: 1, halamanKej: 1 };
let terakhir = null;

export function mulai(el) {
  akar = el;
  el.innerHTML = `
  <section class="kartu" style="display:grid;gap:12px">
    <div class="bilah-alat"><div class="kiri">${htmlRentang('rw', pilihan)}</div>
      <div class="kanan"><select id="rw-arah"><option value="">Semua arah</option></select></div></div>
    <div class="bilah-alat">
      <div class="kiri"><span class="redup" style="font-size:12px">Jenis:</span><span class="daftar-kelas-cek" id="rw-kelas"></span></div>
      <div class="kanan">
        <a class="tombol kecil" id="rw-xlsx">${IKON.unduh}Excel ringkasan</a>
        <a class="tombol kecil" id="rw-csv">${IKON.unduh}CSV ringkasan</a>
        <a class="tombol kecil" id="rw-xlsx-kej">${IKON.unduh}Excel kejadian</a>
        <a class="tombol kecil" id="rw-csv-kej">${IKON.unduh}CSV kejadian</a>
        <a class="tombol kecil utama" id="rw-laporan" target="_blank" rel="noopener">${IKON.laporan}Laporan PDF</a>
      </div>
    </div>
  </section>
  <section class="ringkas-strip" id="rw-ringkas"></section>
  <section class="kartu">
    <div class="kartu-kepala"><div><div class="lbl" id="rw-lbl-grafik">Volume</div><h3>Volume kendaraan per jenis</h3></div><div class="aksi legenda" id="rw-leg"></div></div>
    <canvas class="grafik" id="rw-grafik"></canvas>
  </section>
  <section class="kartu">
    <div class="tab" id="rw-tab">
      <button data-t="ringkasan">Ringkasan per interval</button><button data-t="kejadian">Log kejadian</button>
      <button data-t="snapshot">Snapshot</button><button data-t="rekaman">Rekaman video</button>
    </div>
    <div id="rw-isi"></div>
  </section>`;
  pasangRentang(el, 'rw', pilihan, () => { pilihan.halaman = 1; pilihan.halamanKej = 1; muat(); });
  $('#rw-arah', el).onchange = (e) => { pilihan.arah = e.target.value; pilihan.halaman = 1; pilihan.halamanKej = 1; muat(); };
  $$('#rw-tab button', el).forEach((b) => b.onclick = () => { pilihan.tab = b.dataset.t; tampilTab(); });
  muat();
}

export function berhenti() { akar = null; }

const q = (tambahan = {}) => queryRentang(pilihan, { kelas: pilihan.kelas.join(','), arah: pilihan.arah, ...tambahan });

async function muat() {
  let d;
  try { d = await api(`/api/riwayat?${q({ halaman: pilihan.halaman, ukuran: 50 })}`); } catch (e) { toast(`Gagal memuat riwayat: ${e.message}`, 'galat'); return; }
  if (!akar) return;
  terakhir = d;
  const r = d.ringkas, s = d.seri, iv = d.rentang.interval;

  // filter kelas & arah dari data yang ada
  const semuaKelas = [...new Set([...d.kelas, ...pilihan.kelas])].sort(urutKelas);
  $('#rw-kelas', akar).innerHTML = semuaKelas.length ? semuaKelas.map((k) => {
    const aktif = !pilihan.kelas.length || pilihan.kelas.includes(k);
    return `<label class="${aktif ? '' : 'mati'}" data-k="${esc(k)}"><i class="titik" style="background:${warna(k)}"></i>${esc(namaKelas(k))}</label>`;
  }).join('') : '<span class="redup-2" style="font-size:12px">belum ada data</span>';
  $$('#rw-kelas label', akar).forEach((lb) => lb.onclick = () => {
    const k = lb.dataset.k;
    let sel = pilihan.kelas.length ? [...pilihan.kelas] : [...semuaKelas];
    sel = sel.includes(k) ? sel.filter((x) => x !== k) : [...sel, k];
    pilihan.kelas = sel.length === semuaKelas.length || !sel.length ? [] : sel;
    pilihan.halaman = 1; muat();
  });
  const sel = $('#rw-arah', akar);
  const ka = [...new Set([...d.arah, ...Object.keys(d.label_arah)])].sort();
  sel.innerHTML = '<option value="">Semua arah</option>' + ka.map((k) => `<option value="${esc(k)}" ${k === pilihan.arah ? 'selected' : ''}>${esc(labelArah(k, d.label_arah))}</option>`).join('');

  // tautan ekspor
  $('#rw-xlsx', akar).href = `/api/ekspor?${q({ jenis: 'ringkasan', format: 'xlsx' })}`;
  $('#rw-csv', akar).href = `/api/ekspor?${q({ jenis: 'ringkasan', format: 'csv' })}`;
  $('#rw-xlsx-kej', akar).href = `/api/ekspor?${q({ jenis: 'kejadian', format: 'xlsx' })}`;
  $('#rw-csv-kej', akar).href = `/api/ekspor?${q({ jenis: 'kejadian', format: 'csv' })}`;
  $('#rw-laporan', akar).href = `/laporan?${q()}`;

  // ringkasan
  const lvTot = r.tingkat_detik.reduce((a, b) => a + b, 0);
  const puncakI = s.total.reduce((b, x, i) => (x !== null && (b < 0 || x > s.total[b]) ? i : b), -1);
  $('#rw-ringkas', akar).innerHTML = [
    ['Total kendaraan', fmtInt(r.total), `pejalan kaki ${fmtInt(r.orang)}`],
    ['Rata-rata per jam', r.per_jam === null ? '–' : fmtInt(r.per_jam), 'dinormalkan cakupan'],
    ['Interval tersibuk', puncakI >= 0 ? fmtInt(s.total[puncakI]) : '–', puncakI >= 0 ? labelBucketPanjang(s.label[puncakI], iv) : '–'],
    ['Jenis dominan', r.dominan ? esc(namaKelas(r.dominan.kelas)) : '–', r.dominan ? `${fmt(r.dominan.persen, 1)}% dari total` : ''],
    ['Padat + macet', lvTot ? `${fmt((100 * (r.tingkat_detik[2] + r.tingkat_detik[3])) / lvTot, 1)}%` : '–', lvTot ? durasi(r.tingkat_detik[2] + r.tingkat_detik[3]) : ''],
    ['Cakupan data', `${fmt(r.jam_data, 1)} j`, `${d.rentang.dari.slice(0, 10)} s.d. ${d.rentang.sampai.slice(0, 10)}`],
  ].map(([a, b, c]) => `<div><span>${a}</span><b>${b}</b><small>${c}</small></div>`).join('');

  // grafik
  const kls = Object.keys(s.per_kelas).sort(urutKelas);
  $('#rw-lbl-grafik', akar).textContent = `Volume · per ${iv >= 1440 ? 'hari' : iv >= 60 ? 'jam' : `${iv} menit`}`;
  $('#rw-leg', akar).innerHTML = kls.map((k) => `<span><i class="titik" style="background:${warna(k)}"></i>${esc(namaKelas(k))}</span>`).join('');
  grafikWaktu($('#rw-grafik', akar), {
    tinggi: 250, label: s.label, sumbu: sumbuWaktu(s.label, iv), judulTooltip: (i) => labelBucketPanjang(s.label[i], iv),
    seri: kls.length ? kls.map((k) => ({ nama: namaKelas(k), data: s.per_kelas[k], warna: warna(k), jenis: 'batang', tumpuk: 'k' }))
      : [{ nama: 'Total', data: s.total, warna: '#ffc531', jenis: 'batang', tumpuk: 'k' }],
    formatY: fmtInt, sorot: puncakI,
    barisTambahan: (i) => [['#555', 'Total', s.total[i] === null ? 'tidak ada data' : fmtInt(s.total[i])]],
  });
  tampilTab();
}

async function tampilTab() {
  if (!akar) return;
  $$('#rw-tab button', akar).forEach((b) => b.classList.toggle('aktif', b.dataset.t === pilihan.tab));
  const isi = $('#rw-isi', akar);
  if (pilihan.tab === 'ringkasan') return tabelRingkasan(isi);
  if (pilihan.tab === 'kejadian') return tabelKejadian(isi);
  return daftarBerkas(isi, pilihan.tab);
}

function navigasi(halaman, total, ukuran, ke) {
  const jml = Math.max(1, Math.ceil(total / ukuran));
  return `<div class="halaman-nav"><span>${fmtInt(total)} baris · halaman ${halaman} dari ${jml}</span>
    <span style="display:flex;gap:6px"><button class="tombol kecil" data-ke="${halaman - 1}" ${halaman <= 1 ? 'disabled' : ''}>← Sebelumnya</button>
    <button class="tombol kecil" data-ke="${halaman + 1}" ${halaman >= jml ? 'disabled' : ''}>Berikutnya →</button></span></div>`;
}

function tabelRingkasan(isi) {
  const d = terakhir;
  if (!d) return;
  const iv = d.rentang.interval;
  const kls = [...new Set(d.baris.flatMap((b) => Object.keys(b.per_kelas)))].sort(urutKelas);
  const arah = [...new Set(d.baris.flatMap((b) => Object.keys(b.per_arah)))].sort();
  isi.innerHTML = d.baris.length ? `<div class="tabel-bungkus" style="max-height:560px"><table class="tabel"><thead><tr>
      <th>Waktu</th><th class="n">Total</th>${kls.map((k) => `<th class="n" style="color:${warna(k)}">${esc(namaKelas(k))}</th>`).join('')}
      ${arah.map((a) => `<th class="n" title="${esc(labelArah(a, d.label_arah))}">${esc(a.replace('|', ' · '))}</th>`).join('')}
      <th class="n">Pejalan</th><th class="n">Rata² frame</th><th class="n">Okupansi</th><th>Tingkat</th><th class="n">Cakupan</th></tr></thead>
    <tbody>${d.baris.map((b) => `<tr><td>${esc(labelBucketPanjang(b.waktu, iv))}</td><td class="n"><b>${fmtInt(b.total)}</b></td>
      ${kls.map((k) => `<td class="n">${fmtInt(b.per_kelas[k] || 0)}</td>`).join('')}${arah.map((a) => `<td class="n">${fmtInt(b.per_arah[a] || 0)}</td>`).join('')}
      <td class="n">${fmtInt(b.orang)}</td><td class="n">${b.kend_rata === null ? '–' : fmt(b.kend_rata, 1)}</td>
      <td class="n">${b.okupansi === null ? '–' : `${fmt(b.okupansi, 1)}%`}</td>
      <td>${b.tingkat === null ? '<span class="redup-2">–</span>' : `<span class="tingkat lv-${b.tingkat}" style="font-size:11.5px">${TINGKAT[b.tingkat]}</span>`}</td>
      <td class="n">${fmt(100 * b.cakupan, 0)}%</td></tr>`).join('')}</tbody></table></div>
      ${navigasi(d.halaman, d.jumlah_baris, d.ukuran)}`
    : kosong('Belum ada data pada rentang ini', 'Data terekam otomatis selama dashboard berjalan.');
  $$('.halaman-nav button', isi).forEach((b) => b.onclick = () => { pilihan.halaman = +b.dataset.ke; muat(); });
}

async function tabelKejadian(isi) {
  let d;
  try { d = await api(`/api/kejadian?${q({ halaman: pilihan.halamanKej, ukuran: 50 })}`); } catch (e) { isi.innerHTML = kosong('Gagal memuat', e.message); return; }
  if (!akar || pilihan.tab !== 'kejadian') return;
  const lbl = terakhir?.label_arah || {};
  isi.innerHTML = d.baris.length ? `<div class="tabel-bungkus" style="max-height:560px"><table class="tabel"><thead><tr>
      <th>Foto</th><th>Waktu</th><th>Jenis</th><th class="n">Track ID</th><th>Garis · arah</th><th class="n">Confidence</th><th>Model</th></tr></thead>
    <tbody>${d.baris.map((e) => `<tr>
      <td>${e.potongan ? `<a href="/berkas/${encodeURI(e.potongan)}" target="_blank"><img class="mini" src="/berkas/${encodeURI(e.potongan)}" loading="lazy" alt=""></a>` : `<div style="width:46px;color:${warna(e.kelas)}">${ikonKelas(e.kelas)}</div>`}</td>
      <td class="mono">${esc(e.waktu)}</td><td><i class="titik" style="background:${warna(e.kelas)};margin-right:7px"></i>${esc(namaKelas(e.kelas))}</td>
      <td class="n">${e.track}</td><td>${esc(labelArah(`${e.garis}|${e.arah}`, lbl))}</td><td class="n">${fmt(e.conf, 2)}</td>
      <td class="redup" style="font-size:11.5px">${esc(e.model || '')}</td></tr>`).join('')}</tbody></table></div>
      ${navigasi(d.halaman, d.jumlah_baris, d.ukuran)}`
    : kosong('Belum ada kejadian lintas garis', 'Ubah rentang atau filter.');
  $$('.halaman-nav button', isi).forEach((b) => b.onclick = () => { pilihan.halamanKej = +b.dataset.ke; tabelKejadian(isi); });
}

async function daftarBerkas(isi, jenis) {
  let d;
  try { d = await api(`/api/berkas?jenis=${jenis}`); } catch (e) { isi.innerHTML = kosong('Gagal memuat', e.message); return; }
  if (!akar) return;
  if (!d.berkas.length) {
    isi.innerHTML = kosong(jenis === 'snapshot' ? 'Belum ada snapshot' : 'Belum ada rekaman',
      `Ambil dari menu 02 Live Traffic Monitoring. File tersimpan di ${d.folder}`);
    return;
  }
  isi.innerHTML = `<div class="catatan-kecil" style="margin:0 0 10px">Folder: <span class="mono">${esc(d.folder)}</span></div>
    <div class="galeri" style="grid-template-columns:repeat(auto-fill,minmax(${jenis === 'snapshot' ? 220 : 300}px,1fr))">${d.berkas.map((b) => `
    <figure>${jenis === 'snapshot' ? `<a href="${b.url}" target="_blank"><img src="${b.url}" loading="lazy" alt="${esc(b.nama)}" style="aspect-ratio:16/9"></a>`
      : `<video src="${b.url}" controls preload="metadata" style="width:100%;aspect-ratio:16/9;background:#000;display:block"></video>`}
      <figcaption><span>${esc(b.waktu)}</span><a href="${b.url}?unduh=1" download title="Unduh">${fmtInt(b.ukuran_kb)} KB ↓</a></figcaption></figure>`).join('')}</div>`;
}
