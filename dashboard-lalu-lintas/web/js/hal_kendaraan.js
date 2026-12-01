// 04 · Vehicle Statistics: rincian per jenis kendaraan, per arah, per jam, pejalan kaki, galeri potongan.
import { api, $, $$, esc, fmt, fmtInt, warna, namaKelas, urutKelas, ikonKelas, labelArah, kosong, toast, chipDelta,
  htmlRentang, pasangRentang, queryRentang, durasi } from './util.js';
import { grafikWaktu, grafikDonat } from './grafik.js';

let akar, pewaktu, data = null, tabGaleri = null;
const pilihan = { rentang: 'hari_ini' };

export function mulai(el) {
  akar = el;
  el.innerHTML = `
  <section class="kartu bilah-alat">
    <div class="kiri">${htmlRentang('vk', pilihan, false)}</div>
    <div class="kanan redup" id="vk-cakupan" style="font-size:12px"></div>
  </section>
  <section class="grid g-5" id="vk-kartu"></section>
  <section class="grid g-12">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Porsi tiap jenis</div><h3>Komposisi kendaraan</h3></div></div>
      <canvas class="grafik" id="vk-donat" style="height:230px"></canvas>
      <div class="legenda" id="vk-leg-donat" style="justify-content:center;margin-top:10px"></div>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Jenis × arah</div><h3>Tabel silang kendaraan</h3></div></div>
      <div class="tabel-bungkus" id="vk-tabel"></div>
    </div>
  </section>
  <section class="kartu">
    <div class="kartu-kepala"><div><div class="lbl">Jumlah melintas · akumulasi rentang</div><h3>Sebaran per jam tiap jenis kendaraan</h3></div>
      <div class="aksi legenda" id="vk-leg-jam"></div></div>
    <canvas class="grafik" id="vk-jam"></canvas>
  </section>
  <section class="grid g-12">
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Bukan kendaraan</div><h3>Pejalan kaki</h3></div><div class="ikon" style="width:46px;color:#e879f9">${ikonKelas('manusia')}</div></div>
      <div class="statistik-kecil" id="vk-orang"></div>
      <canvas class="grafik" id="vk-orang-jam" style="margin-top:12px"></canvas>
      <div class="catatan-kecil">Pengendara motor/sepeda tidak dihitung sebagai pejalan kaki: orang yang kotaknya menempel pada kendaraan roda dua diabaikan.</div>
    </div>
    <div class="kartu">
      <div class="kartu-kepala"><div><div class="lbl">Potongan otomatis saat melintas garis</div><h3>Galeri kendaraan terbaru</h3></div></div>
      <div class="tab" id="vk-tab"></div>
      <div class="galeri" id="vk-galeri"></div>
    </div>
  </section>`;
  pasangRentang(el, 'vk', pilihan, muat);
  muat();
  pewaktu = setInterval(() => { if (pilihan.rentang === 'hari_ini') muat(); }, 30000);
}

export function berhenti() { clearInterval(pewaktu); akar = null; }

async function muat() {
  try { data = await api(`/api/kendaraan?${queryRentang(pilihan)}`); } catch (e) { toast(`Gagal memuat statistik: ${e.message}`, 'galat'); return; }
  if (!akar) return;
  const d = data;
  $('#vk-cakupan', akar).textContent = `${fmt(d.jam_data, 1)} jam data pada rentang ini`;
  const kelas = d.kelas.slice().sort((a, b) => b.total - a.total || urutKelas(a.kelas, b.kelas));

  // kartu per kelas
  $('#vk-kartu', akar).innerHTML = kelas.slice(0, 5).map((k) => {
    const arah = Object.entries(k.per_arah).sort();
    return `<div class="kartu kartu-kelas">
      <div class="atas-kk"><div class="ikon" style="color:${k.warna}">${ikonKelas(k.kelas)}</div>${banding(k)}</div>
      <h4>${esc(namaKelas(k.kelas))}</h4>
      <div class="besar">${fmtInt(k.total)}</div>
      <div class="bar-persen"><i style="width:${k.persen}%;background:${k.warna}"></i></div>
      <dl>
        <dt>Porsi</dt><dd>${fmt(k.persen, 1)}%</dd>
        ${arah.map(([a, n]) => `<dt>${esc(labelArah(a, d.label_arah).replace(/^.*?· /, a.endsWith('|A') ? 'A · ' : 'B · '))}</dt><dd>${fmtInt(n)}</dd>`).join('')}
        <dt>Confidence rata-rata</dt><dd>${k.conf === null ? '–' : fmt(k.conf, 2)}</dd>
        <dt>Lama di area</dt><dd>${k.detik_area === null ? '–' : `${fmt(k.detik_area, 1)} dtk`}</dd>
        <dt>Rata-rata di frame</dt><dd>${k.rata_frame === null ? '–' : fmt(k.rata_frame, 1)}</dd>
        <dt>Periode pembanding</dt><dd>${k.sebelumnya === null ? '–' : fmtInt(k.sebelumnya)}</dd>
      </dl></div>`;
  }).join('');

  // donat
  const isi = kelas.filter((k) => k.total > 0);
  grafikDonat($('#vk-donat', akar), {
    tinggi: 230, data: isi.map((k) => ({ nama: namaKelas(k.kelas), nilai: k.total, warna: k.warna })),
    tengah: { atas: fmtInt(d.total), bawah: 'KENDARAAN' }, format: fmtInt,
  });
  $('#vk-leg-donat', akar).innerHTML = isi.map((k) => `<span><i class="titik" style="background:${k.warna}"></i>${esc(namaKelas(k.kelas))} ${fmt(k.persen, 1)}%</span>`).join('') || '<span>Belum ada kendaraan melintas pada rentang ini.</span>';

  // tabel silang
  const arahSemua = [...new Set(kelas.flatMap((k) => Object.keys(k.per_arah)))].sort();
  const totArah = Object.fromEntries(arahSemua.map((a) => [a, kelas.reduce((s, k) => s + (k.per_arah[a] || 0), 0)]));
  $('#vk-tabel', akar).innerHTML = `<table class="tabel"><thead><tr><th>Jenis</th>${arahSemua.map((a) => `<th class="n" title="${esc(labelArah(a, d.label_arah))}">${esc(a.replace('|', ' · '))}</th>`).join('')}<th class="n">Total</th><th class="n">Porsi</th><th class="n" title="Rata-rata jumlah di frame">Rata² frame</th><th class="n" title="Terbanyak sekaligus di frame">Maks</th></tr></thead>
    <tbody>${kelas.map((k) => `<tr><td><i class="titik" style="background:${k.warna};margin-right:8px"></i>${esc(namaKelas(k.kelas))}</td>
      ${arahSemua.map((a) => `<td class="n">${fmtInt(k.per_arah[a] || 0)}</td>`).join('')}<td class="n"><b>${fmtInt(k.total)}</b></td><td class="n">${fmt(k.persen, 1)}%</td>
      <td class="n">${k.rata_frame === null ? '–' : fmt(k.rata_frame, 2)}</td><td class="n">${k.maks_frame ?? '–'}</td></tr>`).join('')}
      <tr><td><b>Total</b></td>${arahSemua.map((a) => `<td class="n"><b>${fmtInt(totArah[a])}</b></td>`).join('')}<td class="n"><b>${fmtInt(d.total)}</b></td><td class="n">100%</td><td class="n"></td><td class="n"></td></tr>
    </tbody></table>`;

  // per jam
  const kls = kelas.filter((k) => k.total > 0).map((k) => k.kelas).sort(urutKelas);
  $('#vk-leg-jam', akar).innerHTML = kls.map((k) => `<span><i class="titik" style="background:${warna(k)}"></i>${esc(namaKelas(k))}</span>`).join('');
  const per = Object.fromEntries(kelas.map((k) => [k.kelas, k.per_jam]));
  grafikWaktu($('#vk-jam', akar), {
    tinggi: 250, label: [...Array(24).keys()].map((j) => `${String(j).padStart(2, '0')}:00`),
    judulTooltip: (i) => `${String(i).padStart(2, '0')}:00 – ${String(i + 1).padStart(2, '0')}:00`,
    seri: kls.map((k) => ({ nama: namaKelas(k), data: per[k], warna: warna(k), jenis: 'batang', tumpuk: 'j' })),
    formatY: fmtInt,
    barisTambahan: (i) => [['#555', 'Total', fmtInt(kls.reduce((s, k) => s + (per[k][i] || 0), 0))]],
  });

  // pejalan kaki
  const o = d.orang;
  $('#vk-orang', akar).innerHTML = [
    ['Melintas garis', fmtInt(o.lintas), 'org'], ['Rata-rata di frame', o.rata_frame === null ? '–' : fmt(o.rata_frame, 1), 'org'],
    ['Terbanyak sekaligus', o.maks_frame ?? '–', 'org'], ['Jam teramai', o.per_jam.some((x) => x) ? `${String(o.per_jam.indexOf(Math.max(...o.per_jam))).padStart(2, '0')}:00` : '–', ''],
  ].map(([a, b, c]) => `<div><span>${a}</span><b>${b}</b><small>${c}</small></div>`).join('');
  grafikWaktu($('#vk-orang-jam', akar), {
    tinggi: 130, label: [...Array(24).keys()].map((j) => `${String(j).padStart(2, '0')}`),
    judulTooltip: (i) => `${String(i).padStart(2, '0')}:00 – ${String(i + 1).padStart(2, '0')}:00`,
    seri: [{ nama: 'Pejalan kaki melintas', data: o.per_jam, warna: '#e879f9', jenis: 'batang' }], formatY: fmtInt, padKiri: 34,
  });

  // galeri
  const kategori = Object.keys(d.galeri).sort(urutKelas);
  if (!kategori.includes(tabGaleri)) tabGaleri = kategori[0] || null;
  $('#vk-tab', akar).innerHTML = kategori.map((k) => `<button data-k="${esc(k)}" class="${k === tabGaleri ? 'aktif' : ''}">${esc(namaKelas(k))} <span class="redup">${d.galeri[k].length}</span></button>`).join('');
  $$('#vk-tab button', akar).forEach((b) => b.onclick = () => { tabGaleri = b.dataset.k; muatGaleri(); $$('#vk-tab button', akar).forEach((x) => x.classList.toggle('aktif', x === b)); });
  muatGaleri();
}

// bandingkan laju per jam (bukan jumlah mentah) agar adil bila lama pemantauan kedua periode berbeda
function banding(k) {
  if (k.sebelumnya === null || !data || data.jam_data < 0.25 || data.jam_data_sebelumnya < 0.25) return '';
  const chip = chipDelta(k.total / data.jam_data, k.sebelumnya / data.jam_data_sebelumnya);
  return chip ? chip.replace('class="chip', 'title="Laju per jam dibanding periode pembanding dengan jam yang sama" class="chip') : '';
}

function muatGaleri() {
  const g = (data.galeri[tabGaleri] || []);
  $('#vk-galeri', akar).innerHTML = g.length ? g.map((e) => `
    <figure><img src="/berkas/${encodeURI(e.potongan)}" alt="${esc(e.kelas)}" loading="lazy">
      <figcaption><span>#${e.track} · arah ${esc(e.arah)}</span><span>${esc(e.waktu.slice(5, 16))}</span></figcaption></figure>`).join('')
    : kosong('Belum ada potongan gambar', 'Aktifkan "Simpan potongan kendaraan" di menu 08.');
}
