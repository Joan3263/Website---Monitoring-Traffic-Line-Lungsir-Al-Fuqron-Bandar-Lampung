// 08 · System & Model Settings: pilih model, parameter inferensi, sumber video, geometri, kepadatan, data, info sistem & log.
import { api, kirim, $, $$, esc, fmt, fmtInt, warna, namaKelas, kosong, toast, durasi, IKON, TINGKAT, WARNA_TINGKAT, setelWarnaKelas } from './util.js';
import { grafikWaktu } from './grafik.js';
import { bukaEditor } from './editor.js';

let akar, pewaktu = [], info = null, logTerakhir = 0;

const kartu = (lbl, judul, isi, aksi = '') => `<div class="kartu"><div class="kartu-kepala"><div><div class="lbl">${lbl}</div><h3>${judul}</h3></div><div class="aksi">${aksi}</div></div>${isi}</div>`;
const baris = (label, isi, bantu = '') => `<div class="baris-form"><label>${label}</label><div>${isi}</div>${bantu ? `<div class="bantu">${bantu}</div>` : ''}</div>`;
const geser = (id, min, maks, langkah, nilai, fmtNilai = (x) => x) => `<div class="isian-geser"><input type="range" id="${id}" min="${min}" max="${maks}" step="${langkah}" value="${nilai}"><output id="${id}-o">${fmtNilai(nilai)}</output></div>`;

export async function mulai(el) {
  akar = el;
  el.innerHTML = `<div class="kosong-data"><div><b>Memuat pengaturan…</b></div></div>`;
  try { info = await api('/api/pengaturan'); } catch (e) { el.innerHTML = kosong('Gagal memuat pengaturan', e.message); return; }
  if (!akar) return;
  setelWarnaKelas(info.warna_kelas);
  const p = info.pengaturan, m = p.model, k = p.kepadatan, sb = p.sumber, d = p.data;
  const kelasAktif = m.kelas_aktif === null ? info.kelas_model.map((_, i) => i) : m.kelas_aktif;

  el.innerHTML = `
  <section class="grid g-11" style="align-items:start">
    <div class="grid">
      ${kartu('Model AI · folder models/', 'Model deteksi YOLO26-seg', `<div class="grid" id="st-model"></div>
        <div class="catatan-kecil">Taruh file .pt lain di <span class="mono">${esc(info.folder_model)}</span> lalu muat ulang halaman ini untuk memakainya.</div>`)}
      ${kartu('Inferensi', 'Parameter deteksi & pelacakan', `<div class="form">
        ${baris('Ukuran input (imgsz)', `<select id="st-imgsz">${[...new Set([...info.imgsz_pilihan, m.imgsz])].sort((a, b) => a - b).map((x) => `<option value="${x}" ${x === m.imgsz ? 'selected' : ''}>${x} px</option>`).join('')}</select>`,
          'Model dilatih pada 1280 px. Lebih kecil = lebih cepat di CPU, tetapi kendaraan jauh/kecil bisa terlewat.')}
        ${baris('Confidence minimum', geser('st-conf', 0.05, 0.95, 0.05, m.conf, (x) => Number(x).toFixed(2)), 'Deteksi di bawah nilai ini tidak ditampilkan & tidak dihitung.')}
        ${baris('IoU NMS', geser('st-iou', 0.1, 0.95, 0.05, m.iou, (x) => Number(x).toFixed(2)), 'YOLO26 bersifat end-to-end (tanpa NMS), jadi nilai ini hampir tidak berpengaruh.')}
        ${baris('Batas FPS deteksi', geser('st-fps', 1, 30, 1, m.fps_maks), 'Membatasi beban CPU. FPS nyata juga dibatasi kecepatan stream.')}
        ${baris('Maks. objek per frame', `<input type="number" id="st-maxdet" min="10" max="3000" value="${m.max_det}" style="width:120px">`)}
        ${baris('Perangkat', `<select id="st-dev">${[['auto', 'Otomatis (GPU bila ada)'], ['cpu', 'CPU'], ['cuda:0', 'GPU NVIDIA (cuda:0)']].map(([v, l]) => `<option value="${v}" ${v === m.perangkat ? 'selected' : ''}>${l}</option>`).join('')}</select>`)}
        ${baris('Pelacak (tracker)', `<select id="st-pelacak">${[['bytetrack', 'ByteTrack (ringan, disarankan untuk CPU)'], ['botsort', 'BoT-SORT (lebih berat)']].map(([v, l]) => `<option value="${v}" ${v === m.pelacak ? 'selected' : ''}>${l}</option>`).join('')}</select>`)}
        ${baris('Half precision', `<label style="display:inline-flex;gap:8px;align-items:center"><input type="checkbox" id="st-half" ${m.half ? 'checked' : ''}> FP16 (hanya GPU NVIDIA)</label>`)}
        ${baris('Kelas dideteksi', `<div class="daftar-kelas-cek" id="st-kelas">${info.kelas_model.map((nm, i) => `<label class="${kelasAktif.includes(i) ? '' : 'mati'}"><input type="checkbox" value="${i}" ${kelasAktif.includes(i) ? 'checked' : ''}><i class="titik" style="background:${warna(nm)}"></i>${esc(nm)}</label>`).join('')}</div>`)}
        <div style="display:flex;justify-content:flex-end"><button class="tombol utama" id="st-simpan-model">Simpan parameter</button></div>
      </div>`)}
      ${kartu('Kepadatan', 'Aturan tingkat lalu lintas', `<div class="form">
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px">
          ${k.ambang_okupansi.map((x, i) => `<div><div class="redup" style="font-size:12px;margin-bottom:5px"><span class="tingkat lv-${i + 1}" style="font-size:12px">${TINGKAT[i + 1]}</span> jika ≥</div>
            <div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-amb-${i}" value="${x}" min="0.5" max="95" step="0.5" style="width:90px"><span class="redup">%</span></div></div>`).join('')}
        </div>
        ${baris('Indeks gerak lambat', `<input type="number" id="st-gerak" value="${k.gerak_lambat}" min="0" max="5" step="0.05" style="width:110px">`, 'Bila ≥ 3 kendaraan di area bergerak lebih lambat dari ini (panjang badan per detik), tingkat naik satu: tanda antrean.')}
        ${baris('Diam = parkir setelah', `<div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-parkir" value="${k.diam_parkir_detik}" min="10" max="3600" style="width:110px"><span class="redup">detik</span></div>`, 'Kendaraan yang diam lebih lama dari ini tidak ikut menaikkan kepadatan.')}
        ${baris('Jendela perataan', `<div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-jendela" value="${k.jendela_detik}" min="5" max="300" style="width:110px"><span class="redup">detik</span></div>`)}
        <div class="catatan-kecil" style="margin:0"><b>Cara kerja:</b> tiap frame, mask segmentasi kendaraan di dalam area pantau digabung lalu dibagi luas area = <b>okupansi</b>. Rata-rata okupansi dalam jendela menentukan tingkat: Lancar → Ramai lancar → Padat → Macet.</div>
        <div style="display:flex;justify-content:flex-end"><button class="tombol utama" id="st-simpan-kep">Simpan aturan</button></div>
      </div>`)}
    </div>

    <div class="grid">
      ${kartu('Sumber video', 'Stream CCTV / file / webcam', `<div class="form">
        ${baris('Jenis', `<div class="segmen" id="st-jenis">${[['url', 'Stream URL'], ['file', 'File video'], ['webcam', 'Webcam']].map(([v, l]) => `<button data-v="${v}" class="${v === sb.jenis ? 'aktif' : ''}">${l}</button>`).join('')}</div>`)}
        ${baris('Alamat', `<input type="text" id="st-alamat" value="${esc(sb.alamat)}" style="width:100%">`, `Contoh: tautan .m3u8 / rtsp://…, path video (C:\\video\\jalan.mp4), atau 0 untuk webcam. <a href="#" id="st-cctv-bawaan" style="color:var(--kuning)">Pakai CCTV 249 Al-Furqon</a>`)}
        ${baris('Frame diambil', geser('st-fpsambil', 2, 30, 0.5, sb.fps_ambil, (x) => `${x} fps`), 'Stream asli 25 fps; deteksi di CPU cukup 8–12 fps.')}
        ${baris('Buffer tayang', `<div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-tunda" value="${sb.tunda_detik}" min="0.2" max="10" step="0.1" style="width:100px"><span class="redup">detik</span></div>`, 'Penyangga agar video HLS tidak tersendat. Naikkan bila jaringan lambat.')}
        ${baris('Ulangi file', `<label style="display:inline-flex;gap:8px;align-items:center"><input type="checkbox" id="st-ulangi" ${sb.ulangi_file ? 'checked' : ''}> putar ulang file video dari awal</label>`)}
        <div id="st-uji-hasil" class="catatan-kecil" style="margin:0"></div>
        <div style="display:flex;justify-content:flex-end;gap:8px"><button class="tombol" id="st-uji">${IKON.uji}Uji koneksi</button><button class="tombol utama" id="st-simpan-sumber">Terapkan & sambung ulang</button></div>
        <div class="statistik-kecil" id="st-stream"></div>
      </div>`)}
      ${kartu('Geometri kamera', 'Garis hitung & area pantau', `
        <div class="pratinjau-geo" id="st-geo"><img alt="Frame CCTV"><svg preserveAspectRatio="none"></svg></div>
        <div class="catatan-kecil" id="st-geo-info"></div>`, `<button class="tombol kecil utama" id="st-editor">${IKON.pena}Buka editor</button>`)}
      ${kartu('Identitas', 'Lokasi & tampilan video', `<div class="form">
        ${baris('Nama lokasi', `<input type="text" id="st-lokasi" value="${esc(p.lokasi)}" style="width:100%" maxlength="80">`)}
        ${baris('Nama kamera', `<input type="text" id="st-kamera" value="${esc(p.kamera)}" style="width:100%" maxlength="80">`)}
        ${baris('Anotasi video', `<div class="daftar-kelas-cek" id="st-tampil">${[['kotak', 'Kotak'], ['label', 'Label'], ['mask', 'Mask'], ['jejak', 'Jejak'], ['geometri', 'Garis & area'], ['conf', 'Confidence']].map(([kk, l]) => `<label class="${p.tampilan[kk] ? '' : 'mati'}"><input type="checkbox" data-k="${kk}" ${p.tampilan[kk] ? 'checked' : ''}>${l}</label>`).join('')}</div>`)}
        <div style="display:flex;justify-content:flex-end"><button class="tombol utama" id="st-simpan-identitas">Simpan</button></div>
      </div>`)}
      ${kartu('Data', 'Penyimpanan & retensi', `<div class="form">
        ${baris('Potongan kendaraan', `<label style="display:inline-flex;gap:8px;align-items:center"><input type="checkbox" id="st-potongan" ${d.simpan_potongan ? 'checked' : ''}> simpan foto kecil tiap kendaraan yang melintas</label>`)}
        ${baris('Simpan log kejadian', `<div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-hari-kej" value="${d.hari_kejadian}" min="1" max="3650" style="width:100px"><span class="redup">hari</span></div>`, 'Ringkasan per menit disimpan permanen; yang dihapus hanya log per kendaraan.')}
        ${baris('Simpan potongan', `<div style="display:flex;gap:6px;align-items:center"><input type="number" id="st-hari-pot" value="${d.hari_potongan}" min="1" max="365" style="width:100px"><span class="redup">hari</span></div>`)}
        <div style="display:flex;justify-content:flex-end"><button class="tombol utama" id="st-simpan-data">Simpan</button></div>
        <div class="statistik-kecil" id="st-data-info"></div>
        <div style="border:1px solid rgba(255,74,74,.35);border-radius:9px;padding:12px;display:grid;gap:8px">
          <div style="font-size:12.5px"><b style="color:#ff8080">Hapus semua data riwayat</b><div class="redup" style="font-size:12px">Menghapus hitungan, kejadian, ringkasan, peringatan, potongan, dan peta lintasan. Pengaturan & model tidak terhapus. Tidak bisa dibatalkan.</div></div>
          <div style="display:flex;gap:8px"><input type="text" id="st-hapus-konfirm" placeholder="ketik HAPUS" style="width:140px"><button class="tombol bahaya" id="st-hapus">${IKON.hapus}Hapus data</button></div>
        </div>
      </div>`)}
    </div>
  </section>

  <section class="grid g-11" style="align-items:start">
    ${kartu('Sistem', 'Perangkat & versi', '<table class="tabel-info" id="st-sistem"></table>')}
    ${kartu('Log aplikasi', 'Aktivitas terbaru', '<div class="kotak-log" id="st-log"></div>', '<button class="tombol kecil" id="st-log-bersih">Bersihkan tampilan</button>')}
  </section>`;

  gambarModel();
  pasangForm();
  gambarGeo();
  logTerakhir = 0;
  muatSistem();
  pewaktu = [setInterval(muatSistem, 3000)];
}

export function berhenti() { pewaktu.forEach(clearInterval); akar = null; }

export function status(s) {
  if (!akar) return;
  const so = s.sumber;
  const el = $('#st-stream', akar);
  if (el) el.innerHTML = [['Status', esc(so.status), ''], ['Resolusi', so.lebar ? `${so.lebar}×${so.tinggi}` : '–', ''],
    ['FPS diterima', fmt(so.fps, 1), 'fps'], ['Sambung ulang', fmtInt(so.sambung_ulang), 'kali']]
    .map(([a, b, c]) => `<div><span>${a}</span><b style="font-size:16px">${b}</b><small>${c}</small></div>`).join('');
  $$('#st-model .kartu-model', akar).forEach((kt) => {
    const f = kt.querySelector('.fps-nyata');
    if (f) f.textContent = kt.dataset.file === s.mesin.model && s.mesin.status === 'berjalan'
      ? `Sedang berjalan: ${fmt(s.mesin.fps, 1)} FPS · ${fmtInt(s.mesin.ms)} ms/frame di ${s.mesin.perangkat} (imgsz ${s.mesin.imgsz})`
      : kt.dataset.file === s.mesin.model ? `Status: ${s.mesin.status}${s.mesin.pesan ? ` – ${s.mesin.pesan}` : ''}` : '';
  });
}

function pct(x) { return x === null || x === undefined ? '–' : `${fmt(100 * x, 1)}`; }

function gambarModel() {
  const aktif = info.pengaturan.model.aktif;
  const wadah = $('#st-model', akar);
  if (!info.model.length) { wadah.innerHTML = kosong('Tidak ada file .pt', `Taruh model di ${info.folder_model}`); return; }
  wadah.innerHTML = info.model.map((m, i) => {
    if (!m.ok) return `<div class="kartu-model"><h4>${esc(m.file)}</h4><div class="redup">${esc(m.galat || 'Tidak bisa dibaca')}</div></div>`;
    const ini = m.file === aktif;
    const k = m.metrik.kotak, s = m.metrik.mask;
    const catatan = m.skala === 'x' ? 'Paling akurat, tetapi paling berat: di CPU tanpa GPU NVIDIA FPS-nya rendah. Cocok untuk uji akurasi atau bila ada GPU.'
      : m.skala === 's' ? 'Ringan dan cepat: disarankan untuk pemantauan live di laptop tanpa GPU NVIDIA.' : '';
    return `<div class="kartu-model ${ini ? 'aktif' : ''}" data-file="${esc(m.file)}">
      <div class="kepala-model"><div><h4>${esc(m.arsitektur)}</h4><div class="file">${esc(m.file)} · ${fmt(m.ukuran_mb, 1)} MB</div></div>
        ${ini ? '<span class="lencana">AKTIF</span>' : `<button class="tombol kecil" data-pakai="${esc(m.file)}">Gunakan model ini</button>`}</div>
      <div class="info-model"><span>${m.tugas === 'segment' ? 'Segmentasi instance' : esc(m.tugas)}</span><span>${m.kelas.length} kelas</span>
        <span>dilatih ${m.imgsz_latih} px</span><span>${m.epoch_selesai ?? '–'}/${m.epoch_rencana ?? '–'} epoch</span><span>batch ${m.batch}</span>
        <span>${esc(m.optimizer || '')} lr0 ${m.lr0}</span><span>${esc((m.tanggal || '').slice(0, 10))}</span><span>Ultralytics ${esc(m.versi_ultralytics || '')}</span>
        <span>${esc(m.lisensi || '')}</span></div>
      <div class="metrik-model">
        <div><span>BOX mAP50</span><b>${pct(k.map50)}<small>%</small></b></div><div><span>BOX mAP50-95</span><b>${pct(k.map50_95)}<small>%</small></b></div>
        <div><span>PRECISION</span><b>${pct(k.precision)}<small>%</small></b></div><div><span>RECALL</span><b>${pct(k.recall)}<small>%</small></b></div>
        <div><span>MASK mAP50</span><b>${pct(s.map50)}<small>%</small></b></div><div><span>MASK mAP50-95</span><b>${pct(s.map50_95)}<small>%</small></b></div>
        <div><span>MASK P</span><b>${pct(s.precision)}<small>%</small></b></div><div><span>MASK R</span><b>${pct(s.recall)}<small>%</small></b></div>
      </div>
      <canvas class="grafik" id="st-kurva-${i}"></canvas>
      <div class="legenda" style="font-size:11px"><span><i class="titik" style="background:#ffc531"></i>mAP50 kotak</span><span><i class="titik" style="background:#38d9f5"></i>mAP50 mask</span><span><i class="titik" style="background:#ff3d7f"></i>mAP50-95 kotak</span><span class="redup-2">per epoch validasi</span></div>
      <div class="info-model"><span>Kelas: ${m.kelas.map((x) => `<b style="color:${warna(x)}">${esc(x)}</b>`).join(', ')}</span><span>Dataset: ${esc(m.dataset || '–')}</span></div>
      <div class="catatan-kecil" style="margin:0">${catatan}</div>
      <div class="catatan-kecil fps-nyata" style="margin:0;color:var(--kuning)"></div>
    </div>`;
  }).join('');
  info.model.forEach((m, i) => {
    const c = $(`#st-kurva-${i}`, akar);
    if (!c || !m.ok || !m.kurva.epoch.length) return;
    grafikWaktu(c, {
      tinggi: 120, label: m.kurva.epoch.map(String), labelX: (j) => `ep ${m.kurva.epoch[j]}`, judulTooltip: (j) => `Epoch ${m.kurva.epoch[j]}`,
      seri: [{ nama: 'mAP50 box', data: m.kurva.map50_kotak.map((x) => (x === null ? null : x * 100)), warna: '#ffc531', jenis: 'garis', tebal: 1.6 },
        { nama: 'mAP50 mask', data: m.kurva.map50_mask.map((x) => (x === null ? null : x * 100)), warna: '#38d9f5', jenis: 'garis', tebal: 1.6 },
        { nama: 'mAP50-95 box', data: m.kurva.map50_95_kotak.map((x) => (x === null ? null : x * 100)), warna: '#ff3d7f', jenis: 'garis', tebal: 1.2 }],
      formatY: (x) => `${fmt(x, 0)}%`, formatTooltip: (x) => `${fmt(x, 1)}%`, yMaks: 100, padKiri: 40,
    });
  });
  $$('[data-pakai]', akar).forEach((b) => b.onclick = async () => {
    b.disabled = true;
    b.textContent = 'Memuat…';
    try {
      await kirim('/api/pengaturan', { model: { aktif: b.dataset.pakai } });
      toast(`Memuat ${b.dataset.pakai}… (model besar bisa butuh beberapa detik)`, 'ok');
      info = await api('/api/pengaturan');
      gambarModel();
    } catch (e) { toast(`Gagal: ${e.message}`, 'galat'); b.disabled = false; }
  });
}

function pasangForm() {
  $$('input[type="range"]', akar).forEach((r) => {
    const o = $(`#${r.id}-o`, akar);
    const isi = () => { r.style.setProperty('--isi', `${((r.value - r.min) / (r.max - r.min)) * 100}%`); };
    isi();
    r.addEventListener('input', () => {
      isi();
      if (o) o.textContent = r.id === 'st-fpsambil' ? `${r.value} fps` : (r.step < 1 ? Number(r.value).toFixed(2) : r.value);
    });
  });
  $$('#st-kelas label, #st-tampil label', akar).forEach((lb) => lb.querySelector('input').addEventListener('change', (e) => lb.classList.toggle('mati', !e.target.checked)));

  const simpan = async (data, pesan) => {
    try {
      const r = await kirim('/api/pengaturan', data);
      info.pengaturan = r.pengaturan;
      toast(r.berubah.length ? pesan : 'Tidak ada yang berubah.', 'ok');
      return r;
    } catch (e) { toast(`Gagal menyimpan: ${e.message}`, 'galat'); }
  };
  $('#st-simpan-model', akar).onclick = () => {
    const kelas = $$('#st-kelas input', akar).filter((x) => x.checked).map((x) => +x.value);
    if (!kelas.length) { toast('Pilih minimal satu kelas.', 'galat'); return; }
    simpan({ model: {
      imgsz: +$('#st-imgsz', akar).value, conf: +$('#st-conf', akar).value, iou: +$('#st-iou', akar).value, fps_maks: +$('#st-fps', akar).value,
      max_det: +$('#st-maxdet', akar).value, perangkat: $('#st-dev', akar).value, pelacak: $('#st-pelacak', akar).value, half: $('#st-half', akar).checked,
      kelas_aktif: kelas.length === info.kelas_model.length ? null : kelas,
    } }, 'Parameter deteksi disimpan dan langsung dipakai.');
  };
  $('#st-simpan-kep', akar).onclick = () => simpan({ kepadatan: {
    ambang_okupansi: [0, 1, 2].map((i) => +$(`#st-amb-${i}`, akar).value), gerak_lambat: +$('#st-gerak', akar).value,
    diam_parkir_detik: +$('#st-parkir', akar).value, jendela_detik: +$('#st-jendela', akar).value,
  } }, 'Aturan kepadatan disimpan.');

  let jenis = info.pengaturan.sumber.jenis;
  $$('#st-jenis button', akar).forEach((b) => b.onclick = () => { jenis = b.dataset.v; $$('#st-jenis button', akar).forEach((x) => x.classList.toggle('aktif', x === b)); });
  $('#st-cctv-bawaan', akar).onclick = (e) => {
    e.preventDefault();
    $('#st-alamat', akar).value = info.url_cctv_bawaan;
    jenis = 'url';
    $$('#st-jenis button', akar).forEach((x) => x.classList.toggle('aktif', x.dataset.v === 'url'));
  };
  $('#st-uji', akar).onclick = async () => {
    const h = $('#st-uji-hasil', akar);
    h.innerHTML = '<span class="redup">Menguji koneksi… (maks. 25 detik)</span>';
    try {
      const r = await kirim('/api/uji_sumber', { alamat: $('#st-alamat', akar).value });
      h.innerHTML = `<span style="color:${r.ok ? 'var(--hijau)' : 'var(--merah)'}">${r.ok ? '✓' : '✗'} ${esc(r.pesan)}</span>`;
    } catch (e) { h.innerHTML = `<span style="color:var(--merah)">✗ ${esc(e.message)}</span>`; }
  };
  $('#st-simpan-sumber', akar).onclick = async () => {
    const r = await simpan({ sumber: {
      jenis, alamat: $('#st-alamat', akar).value, fps_ambil: +$('#st-fpsambil', akar).value,
      tunda_detik: +$('#st-tunda', akar).value, ulangi_file: $('#st-ulangi', akar).checked,
    } }, 'Sumber video diterapkan. Menyambung ulang…');
    if (r && !r.berubah.includes('sumber')) await kirim('/api/kontrol', { sambung_ulang: true });
  };
  $('#st-editor', akar).onclick = () => bukaEditor(async () => {
    toast('Garis hitung & area disimpan.', 'ok');
    info = await api('/api/pengaturan');
    gambarGeo();
  });
  $('#st-simpan-identitas', akar).onclick = () => {
    const t = {};
    $$('#st-tampil input', akar).forEach((x) => { t[x.dataset.k] = x.checked; });
    simpan({ lokasi: $('#st-lokasi', akar).value, kamera: $('#st-kamera', akar).value, tampilan: t }, 'Disimpan.');
  };
  $('#st-simpan-data', akar).onclick = () => simpan({ data: {
    simpan_potongan: $('#st-potongan', akar).checked, hari_kejadian: +$('#st-hari-kej', akar).value, hari_potongan: +$('#st-hari-pot', akar).value,
  } }, 'Pengaturan data disimpan.');
  $('#st-hapus', akar).onclick = async () => {
    if ($('#st-hapus-konfirm', akar).value.trim() !== 'HAPUS') { toast('Ketik HAPUS (huruf besar) untuk konfirmasi.', 'galat'); return; }
    try { await kirim('/api/hapus_data', { konfirmasi: 'HAPUS' }); toast('Semua data riwayat dihapus.', 'ok'); $('#st-hapus-konfirm', akar).value = ''; } catch (e) { toast(e.message, 'galat'); }
  };
  $('#st-log-bersih', akar).onclick = () => { $('#st-log', akar).innerHTML = ''; };
}

function gambarGeo() {
  const W = info.frame.lebar || 1280, H = info.frame.tinggi || 720;
  const g = info.pengaturan.geometri;
  const box = $('#st-geo', akar);
  box.style.aspectRatio = `${W} / ${H}`;
  const img = box.querySelector('img');
  img.src = `/api/frame.jpg?jenis=asli&t=${Date.now()}`;
  img.onerror = () => { img.style.display = 'none'; };
  const svg = box.querySelector('svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const P = ([x, y]) => `${x * W},${y * H}`;
  svg.innerHTML = `<polygon points="${g.area.map(P).join(' ')}" fill="rgba(220,230,242,.14)" stroke="#dce6f2" stroke-width="3" stroke-dasharray="14 9"/>` +
    g.garis.map((l) => `<line x1="${l.titik[0][0] * W}" y1="${l.titik[0][1] * H}" x2="${l.titik[1][0] * W}" y2="${l.titik[1][1] * H}" stroke="#ff3d7f" stroke-width="7"/>
      <text x="${l.titik[0][0] * W + 10}" y="${l.titik[0][1] * H - 12}" fill="#fff" font-size="26" font-family="Bahnschrift, Arial Narrow, sans-serif" paint-order="stroke" stroke="#000" stroke-width="5">${esc(l.nama)}</text>`).join('');
  $('#st-geo-info', akar).innerHTML = `${g.garis.length} garis hitung: ${g.garis.map((l) => `<b>${esc(l.nama)}</b> (A: ${esc(l.arah_a)} · B: ${esc(l.arah_b)})`).join('; ') || '–'}. Area pantau ${g.area.length} sudut.`;
}

async function muatSistem() {
  if (!akar) return;
  let s;
  try { s = await api(`/api/sistem?log_setelah=${logTerakhir}`); } catch (e) { return; }
  if (!akar) return;
  const st = s.statis, dn = s.dinamis, pk = st.paket;
  $('#st-sistem', akar).innerHTML = [
    ['Sistem operasi', st.os], ['Prosesor', `${st.cpu} · ${st.inti_fisik ?? '?'} inti / ${st.inti} thread`],
    ['RAM', `${fmt(dn.ram_dipakai_gb, 1)} / ${fmt(st.ram_gb, 1)} GB dipakai (${fmt(dn.ram_persen, 0)}%)`],
    ['CPU saat ini', `${fmt(dn.cpu_persen, 0)}%`], ['Memori aplikasi', `${fmtInt(dn.proses_mb)} MB · ${dn.thread} thread`],
    ['GPU', st.cuda ? `${st.gpu} (CUDA aktif)` : 'Tidak ada GPU NVIDIA/CUDA – inferensi memakai CPU'],
    ['Python', `${st.python} · ${st.exe}`],
    ['Paket', Object.entries(pk).map(([a, b]) => `${a} ${b || '—'}`).join(' · ')],
    ['Database', `${fmt(s.db_mb, 2)} MB · seluruh folder data ${fmt(s.data_mb, 1)} MB · disk bebas ${fmt(dn.disk_bebas_gb, 1)} GB`],
    ['Folder data', s.folder_data], ['Aktif selama', durasi(dn.uptime_detik)],
    ['Alamat dashboard', (s.alamat || []).map((a) => `<a href="${esc(a)}" style="color:var(--kuning)">${esc(a)}</a>`).join('<br>') + '<div class="redup" style="font-size:11.5px">Agar bisa dibuka dari HP di Wi-Fi yang sama, jalankan dengan <span class="mono">--lan</span>.</div>'],
  ].map(([a, b]) => `<tr><td>${a}</td><td>${typeof b === 'string' && b.includes('<') ? b : esc(b)}</td></tr>`).join('');
  const kotak = $('#st-log', akar);
  const bawah = kotak.scrollTop + kotak.clientHeight >= kotak.scrollHeight - 10;
  for (const l of s.log) {
    const div = document.createElement('div');
    div.className = l.level;
    div.innerHTML = `<span class="w">${esc(l.waktu)}</span> ${esc(l.level.padEnd(7))} <span class="w">${esc(l.sumber)}</span> ${esc(l.pesan)}`;
    kotak.appendChild(div);
    logTerakhir = Math.max(logTerakhir, l.n);
  }
  while (kotak.childElementCount > 400) kotak.firstChild.remove();
  if (bawah) kotak.scrollTop = kotak.scrollHeight;
}
