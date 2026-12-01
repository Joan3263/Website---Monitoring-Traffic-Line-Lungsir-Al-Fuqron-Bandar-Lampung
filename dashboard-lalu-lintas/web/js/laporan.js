// Laporan siap cetak (A4) dari rentang & filter yang dipilih di menu 07.
import { api, esc, fmt, fmtInt, warna, namaKelas, urutKelas, labelArah, durasi, labelBucket, labelBucketPanjang, sumbuWaktu,
  parseWaktu, tanggalPanjang, TINGKAT, WARNA_TINGKAT } from './util.js';
import { grafikWaktu, setelTemaTerang } from './grafik.js';

setelTemaTerang();
const q = location.search.slice(1);
const kertas = document.getElementById('kertas');

const LABEL_PRESET = { hari_ini: 'Hari ini', kemarin: 'Kemarin', '24j': '24 jam terakhir', '7h': '7 hari terakhir', '30h': '30 hari terakhir', kustom: 'Rentang kustom' };

try {
  const [rw, an, vk, st] = await Promise.all([
    api(`/api/riwayat?${q}&semua=1`), api(`/api/analitik?${q}`), api(`/api/kendaraan?${q}`), api('/api/pengaturan'),
  ]);
  susun(rw, an, vk, st);
} catch (e) {
  kertas.innerHTML = `<h2>Laporan gagal disusun</h2><p>${esc(e.message)}</p>`;
}

function susun(rw, an, vk, st) {
  const r = rw.ringkas, s = rw.seri, iv = rw.rentang.interval, lbl = rw.label_arah;
  const p = st.pengaturan;
  const modelAktif = st.model.find((m) => m.file === p.model.aktif);
  const dari = parseWaktu(rw.rentang.dari), sampai = new Date(parseWaktu(rw.rentang.sampai).getTime() - 60000);
  const periode = dari.toDateString() === sampai.toDateString() ? tanggalPanjang(dari) : `${tanggalPanjang(dari)} – ${tanggalPanjang(sampai)}`;
  const lvTot = r.tingkat_detik.reduce((a, b) => a + b, 0);
  const filterKelas = new URLSearchParams(q).get('kelas');
  const filterArah = new URLSearchParams(q).get('arah');
  const kelas = vk.kelas.filter((k) => k.total > 0).sort((a, b) => b.total - a.total);
  const arahSemua = [...new Set(kelas.flatMap((k) => Object.keys(k.per_arah)))].sort();
  const pj = an.profil.jam;
  const sekarang = new Date();

  kertas.innerHTML = `
    <div class="kop">
      <div>
        <div class="kecil">Intelligent Traffic Monitoring &amp; Analytics</div>
        <h1>Laporan Pemantauan Lalu Lintas</h1>
        <div>${esc(p.lokasi)} · ${esc(p.kamera)}</div>
      </div>
      <div class="meta">
        <svg viewBox="0 0 40 40"><rect x="1" y="1" width="38" height="38" rx="9" fill="#FFC531"/><path d="M14 33 L18.2 9 h3.6 L26 33 Z" fill="#0b0e13"/><path d="M20 12 v3.2 M20 18.4 v3.6 M20 25.4 v4.4" stroke="#FFC531" stroke-width="1.6" stroke-linecap="round"/></svg>
        <div><b>${esc(LABEL_PRESET[rw.rentang.preset] || '')}</b></div><div>${esc(periode)}</div>
        <div>Dibuat ${esc(tanggalPanjang(sekarang))} ${String(sekarang.getHours()).padStart(2, '0')}:${String(sekarang.getMinutes()).padStart(2, '0')}</div>
      </div>
    </div>

    <div class="bagian"><h2>Ringkasan <span>${filterKelas ? `jenis: ${esc(filterKelas)}` : 'semua jenis kendaraan'}${filterArah ? ` · arah: ${esc(labelArah(filterArah, lbl))}` : ''}</span></h2>
      <div class="kpi">
        <div><span>Total kendaraan melintas</span><b>${fmtInt(r.total)}</b><small>pejalan kaki ${fmtInt(r.orang)}</small></div>
        <div><span>Rata-rata per jam</span><b>${r.per_jam === null ? '–' : fmtInt(r.per_jam)}</b><small>dinormalkan dengan lama pemantauan</small></div>
        <div><span>Jam tersibuk</span><b>${r.jam_sibuk[0] ? r.jam_sibuk[0].jam : '–'}</b><small>${r.jam_sibuk[0] ? `${fmtInt(r.jam_sibuk[0].per_jam)} kend/jam · ${esc(r.jam_sibuk[0].tanggal)}` : 'data per jam belum cukup'}</small></div>
        <div><span>Jenis dominan</span><b>${r.dominan ? esc(namaKelas(r.dominan.kelas)) : '–'}</b><small>${r.dominan ? `${fmt(r.dominan.persen, 1)}% dari total` : ''}</small></div>
        <div><span>Waktu padat + macet</span><b>${lvTot ? `${fmt((100 * (r.tingkat_detik[2] + r.tingkat_detik[3])) / lvTot, 1)}%` : '–'}</b><small>${lvTot ? durasi(r.tingkat_detik[2] + r.tingkat_detik[3]) : ''}</small></div>
        <div><span>Cakupan data</span><b>${fmt(r.jam_data, 1)} jam</b><small>okupansi rata-rata ${r.okupansi === null ? '–' : `${fmt(r.okupansi, 1)}%`}</small></div>
      </div>
    </div>

    <div class="bagian"><h2>Volume kendaraan <span>per ${iv >= 1440 ? 'hari' : iv >= 60 ? 'jam' : `${iv} menit`}</span></h2>
      <canvas id="lp-volume"></canvas>
      <div class="catatan">${Object.keys(s.per_kelas).sort(urutKelas).map((k) => `<span style="margin-right:12px"><i class="titik" style="background:${warna(k)}"></i>${esc(namaKelas(k))}</span>`).join('')}</div>
    </div>

    <div class="dua bagian">
      <div><h2>Komposisi kendaraan</h2>
        <table><thead><tr><th>Jenis</th>${arahSemua.map((a) => `<th class="n">${esc(labelArah(a, lbl).split(' · ').pop())}</th>`).join('')}<th class="n">Total</th><th class="n">%</th></tr></thead>
        <tbody>${kelas.map((k) => `<tr><td><i class="titik" style="background:${k.warna}"></i>${esc(namaKelas(k.kelas))}</td>${arahSemua.map((a) => `<td class="n">${fmtInt(k.per_arah[a] || 0)}</td>`).join('')}<td class="n"><b>${fmtInt(k.total)}</b></td><td class="n">${fmt(k.persen, 1)}</td></tr>`).join('') || '<tr><td colspan="9">Belum ada data.</td></tr>'}</tbody></table>
      </div>
      <div><h2>Tingkat kepadatan</h2>
        <div class="tingkat-bar">${r.tingkat_detik.map((x, i) => `<i style="flex:${x};background:${WARNA_TINGKAT[i]}"></i>`).join('')}</div>
        <table><tbody>${r.tingkat_detik.map((x, i) => `<tr><td><i class="titik" style="background:${WARNA_TINGKAT[i]}"></i>${TINGKAT[i]}</td><td class="n">${durasi(x)}</td><td class="n">${lvTot ? fmt((100 * x) / lvTot, 1) : '–'}%</td></tr>`).join('')}</tbody></table>
        <h2>Jam tersibuk</h2>
        <table><tbody>${r.jam_sibuk.map((j, i) => `<tr><td>${i + 1}. ${esc(j.tanggal)} ${j.jam}</td><td class="n">${fmtInt(j.jumlah)} kend.</td><td class="n">${fmtInt(j.per_jam)} kend/jam</td></tr>`).join('') || '<tr><td>Data per jam belum cukup (butuh ≥ 30 menit dalam satu jam).</td></tr>'}</tbody></table>
      </div>
    </div>

    <div class="bagian"><h2>Profil rata-rata per jam <span>kendaraan per jam</span></h2><canvas id="lp-profil"></canvas></div>

    <div class="bagian"><h2>Data per interval <span>${rw.jumlah_baris} baris${rw.jumlah_baris > 150 ? ' · ditampilkan 150 terbaru, data lengkap ada di ekspor Excel' : ''}</span></h2>
      <table><thead><tr><th>Waktu</th><th class="n">Total</th>${Object.keys(s.per_kelas).sort(urutKelas).map((k) => `<th class="n">${esc(namaKelas(k))}</th>`).join('')}<th class="n">Okupansi</th><th>Tingkat</th><th class="n">Cakupan</th></tr></thead>
      <tbody>${rw.baris.slice(0, 150).map((b) => `<tr><td>${esc(labelBucketPanjang(b.waktu, iv))}</td><td class="n"><b>${fmtInt(b.total)}</b></td>${Object.keys(s.per_kelas).sort(urutKelas).map((k) => `<td class="n">${fmtInt(b.per_kelas[k] || 0)}</td>`).join('')}<td class="n">${b.okupansi === null ? '–' : `${fmt(b.okupansi, 1)}%`}</td><td>${b.tingkat === null ? '–' : TINGKAT[b.tingkat]}</td><td class="n">${fmt(100 * b.cakupan, 0)}%</td></tr>`).join('') || '<tr><td colspan="9">Belum ada data.</td></tr>'}</tbody></table>
    </div>

    <div class="bagian"><h2>Metode & catatan</h2>
      <ul class="catatan">
        <li>Deteksi & segmentasi: <b>${esc(modelAktif?.arsitektur || p.model.aktif)}</b> (${esc(p.model.aktif)}), dilatih pada dataset ${esc(modelAktif?.dataset || '-')} ${modelAktif?.metrik ? `(mAP50 kotak ${fmt(100 * modelAktif.metrik.kotak.map50, 1)}%, mask ${fmt(100 * modelAktif.metrik.mask.map50, 1)}%)` : ''}. Inferensi imgsz ${p.model.imgsz}, confidence ≥ ${p.model.conf}.</li>
        <li>Kendaraan dihitung sekali saat titik pijaknya (tengah-bawah kotak) melintasi garis hitung, dengan ID dari pelacak ${p.model.pelacak === 'botsort' ? 'BoT-SORT' : 'ByteTrack'}. Jenis kendaraan = kelas yang paling sering diprediksi selama objek dilacak.</li>
        <li>Okupansi = luas gabungan mask kendaraan di area pantau dibagi luas area. Tingkat: Ramai lancar ≥ ${p.kepadatan.ambang_okupansi[0]}%, Padat ≥ ${p.kepadatan.ambang_okupansi[1]}%, Macet ≥ ${p.kepadatan.ambang_okupansi[2]}% (rata-rata ${p.kepadatan.jendela_detik} detik); naik satu tingkat bila kendaraan di area nyaris berhenti. Kendaraan diam > ${p.kepadatan.diam_parkir_detik} detik dianggap parkir.</li>
        <li>Rata-rata per jam dinormalkan dengan lama pemantauan (cakupan). Periode ketika aplikasi tidak berjalan tidak dihitung sebagai nol.</li>
        <li>Angka merupakan estimasi berbasis computer vision; oklusi, malam hari, dan FPS rendah dapat menyebabkan kendaraan tidak terhitung.</li>
      </ul>
    </div>
    <div class="kaki"><span>${esc(p.lokasi)} · ${esc(p.kamera)}</span><span>Sumber: ${esc(p.sumber.alamat)}</span></div>`;

  const kls = Object.keys(s.per_kelas).sort(urutKelas);
  grafikWaktu(document.getElementById('lp-volume'), {
    tinggi: 220, label: s.label, sumbu: sumbuWaktu(s.label, iv), judulTooltip: (i) => labelBucketPanjang(s.label[i], iv),
    seri: kls.length ? kls.map((k) => ({ nama: namaKelas(k), data: s.per_kelas[k], warna: warna(k), jenis: 'batang', tumpuk: 'k' }))
      : [{ nama: 'Total', data: s.total, warna: '#f2b705', jenis: 'batang', tumpuk: 'k' }],
    formatY: fmtInt,
  });
  grafikWaktu(document.getElementById('lp-profil'), {
    tinggi: 170, label: pj.map((x) => `${String(x.jam).padStart(2, '0')}`), judulTooltip: (i) => `${String(i).padStart(2, '0')}:00`,
    seri: [{ nama: 'Rata-rata kend/jam', data: pj.map((x) => x.rata), warna: '#2b3a4a', jenis: 'batang' }], formatY: fmtInt,
  });
  document.title = `Laporan lalu lintas ${periode}`;
}
