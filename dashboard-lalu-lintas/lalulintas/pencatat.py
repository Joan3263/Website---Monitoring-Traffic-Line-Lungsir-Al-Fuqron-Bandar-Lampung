"""Pencatat: setiap detik mengambil metrik mesin, menyimpan kejadian, merangkum per menit, dan membuat peringatan."""
from __future__ import annotations

import shutil
import threading
import time
from collections import Counter, deque

from . import konfigurasi as K
from .catatan import log
from .penyimpanan import Penyimpanan, waktu_lokal

LOG = log("pencatat")


class _Akumulasi:
    def __init__(self):
        self.n = 0
        self.kend = self.area = self.parkir = self.okup = self.orang = self.fps = 0.0
        self.kend_maks = self.orang_maks = 0
        self.okup_maks = 0.0
        self.gerak = 0.0
        self.gerak_n = 0
        self.lv = [0, 0, 0, 0]
        self.kelas: Counter = Counter()
        self.kelas_maks: Counter = Counter()
        self.model = ""

    def tambah(self, s: dict, fps: float, model: str) -> None:
        self.n += 1
        self.kend += s["kendaraan"]
        self.kend_maks = max(self.kend_maks, s["kendaraan"])
        self.area += s["area"]
        self.parkir += s["parkir"]
        self.okup += s["okupansi"]
        self.okup_maks = max(self.okup_maks, s["okupansi"])
        if s.get("gerak") is not None:
            self.gerak += s["gerak"]
            self.gerak_n += 1
        self.lv[int(s["tingkat"])] += 1
        self.orang += s["orang"]
        self.orang_maks = max(self.orang_maks, s["orang"])
        self.fps += fps
        self.model = model
        for k, v in s.get("per_kelas", {}).items():
            self.kelas[k] += v
            self.kelas_maks[k] = max(self.kelas_maks[k], v)


class Pencatat:
    def __init__(self, cfg: K.Konfigurasi, db: Penyimpanan, sumber, mesin):
        self.cfg, self.db, self.sumber, self.mesin = cfg, db, sumber, mesin
        self.realtime: deque = deque(maxlen=900)       # 15 menit terakhir, 1 sampel/detik
        self.peringatan: deque = deque(maxlen=60)
        self._stop = threading.Event()
        self._thread = None
        self._menit = None
        self._akum = _Akumulasi()
        self._status_stream = None
        self._status_mesin = None
        self._lv_sejak = (0, time.time())
        self._lv_diumumkan = 0
        self._fps_rendah_sejak = None
        self._fps_diumumkan = 0.0
        self._t_peta = time.time()
        self._t_bersih = 0.0
        with self.db.baca() as con:
            for r in con.execute("SELECT * FROM peringatan ORDER BY id DESC LIMIT 60").fetchall()[::-1]:
                self.peringatan.append(dict(r))

    def mulai(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="pencatat", daemon=True)
        self._thread.start()

    def berhenti(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._simpan_antrean()
        if self._menit:
            self._tutup_menit(self._menit)

    def _loop(self) -> None:
        berikut = time.time()
        while not self._stop.is_set():
            try:
                self._detik(time.time())
            except Exception:
                LOG.exception("Galat pencatat")
            berikut += 1.0
            tunggu = berikut - time.time()
            if tunggu < -5:
                berikut, tunggu = time.time(), 0
            self._stop.wait(max(0.0, tunggu))

    def _detik(self, kini: float) -> None:
        s = self.mesin.kini
        m = self.mesin.ringkas()
        valid = bool(s.get("valid")) and kini - s.get("ts", 0) < 3
        sampel = {"t": round(kini, 1), "valid": valid}
        if valid:
            sampel.update(kend=s["kendaraan"], area=s["area"], okup=s["okupansi"], okup_rata=s["okupansi_rata"],
                          gerak=s.get("gerak_rata"), tingkat=s["tingkat"], orang=s["orang"], parkir=s["parkir"],
                          fps=m["fps"], kelas=s.get("per_kelas", {}))
        self.realtime.append(sampel)

        menit = waktu_lokal(kini, "%Y-%m-%d %H:%M")
        if self._menit and menit != self._menit:
            self._tutup_menit(self._menit)
        self._menit = menit
        if valid:
            self._akum.tambah(s, m["fps"], m["model"])

        self._simpan_antrean()
        self._periksa_peringatan(kini, s if valid else None, m)

        if kini - self._t_peta > 300:
            self._t_peta = kini
            self.mesin.simpan_peta()
        if kini - self._t_bersih > 3600:
            self._t_bersih = kini
            self._bersihkan()

    def _simpan_antrean(self) -> None:
        kej = []
        while self.mesin.kejadian:
            kej.append(self.mesin.kejadian.popleft())
        if kej:
            self.db.simpan_kejadian(kej)
        lin = []
        while self.mesin.lintasan:
            lin.append(self.mesin.lintasan.popleft())
        if lin:
            self.db.simpan_lintasan(lin)

    def _tutup_menit(self, menit: str) -> None:
        a, self._akum = self._akum, _Akumulasi()
        if a.n == 0:
            return
        n = a.n
        baris = {
            "menit": menit, "detik": n, "kend_rata": round(a.kend / n, 2), "kend_maks": a.kend_maks,
            "area_rata": round(a.area / n, 2), "parkir_rata": round(a.parkir / n, 2), "okupansi": round(a.okup / n, 2),
            "okupansi_maks": round(a.okup_maks, 2), "gerak": round(a.gerak / a.gerak_n, 3) if a.gerak_n else None,
            "lv0": a.lv[0], "lv1": a.lv[1], "lv2": a.lv[2], "lv3": a.lv[3], "orang_rata": round(a.orang / n, 2),
            "orang_maks": a.orang_maks, "fps": round(a.fps / n, 2), "model": a.model,
        }
        kelas = [(menit, k, round(v / n, 3), int(a.kelas_maks[k])) for k, v in a.kelas.items()]
        try:
            self.db.simpan_menit(baris, kelas)
        except Exception:
            LOG.exception("Gagal menyimpan ringkasan menit")

    # ----------------------------------------------------------------- peringatan
    def _umumkan(self, jenis: str, tingkat: str, pesan: str) -> None:
        try:
            p = self.db.simpan_peringatan(jenis, tingkat, pesan)
        except Exception:
            p = {"id": None, "ts": time.time(), "waktu": waktu_lokal(time.time()), "jenis": jenis, "tingkat": tingkat, "pesan": pesan}
        self.peringatan.append(p)
        (LOG.warning if tingkat != "info" else LOG.info)("[%s] %s", jenis, pesan)

    def _periksa_peringatan(self, kini: float, s: dict | None, m: dict) -> None:
        st = self.sumber.ringkas()["status"]
        lama = self._status_stream
        if st != lama:
            if st == "online" and lama in (None, "menghubungkan", "berhenti"):
                if lama is not None or self.sumber.info["sambung_ulang"] == 0:
                    self._umumkan("stream", "info", "Stream CCTV tersambung.")
            elif st == "online" and lama in ("terputus", "tersendat"):
                self._umumkan("stream", "info", "Stream CCTV tersambung kembali.")
            elif st == "terputus" and lama in ("online", "tersendat"):
                self._umumkan("stream", "bahaya", "Stream CCTV terputus. Menyambung ulang otomatis.")
            elif st == "tersendat" and lama == "online":
                self._umumkan("stream", "peringatan", "Stream CCTV tersendat (tidak ada frame > 8 detik).")
            self._status_stream = st

        if m["status"] != self._status_mesin:
            if m["status"] == "galat":
                self._umumkan("model", "bahaya", m["pesan"] or "Mesin deteksi galat.")
            elif m["status"] == "berjalan" and self._status_mesin in ("memuat", "mulai", "galat"):
                self._umumkan("model", "info", f"Model {m['model']} berjalan di {m['perangkat']} (imgsz {m['imgsz']}).")
            self._status_mesin = m["status"]

        if s is None:
            return
        lv = int(s["tingkat"])
        if lv != self._lv_sejak[0]:
            self._lv_sejak = (lv, kini)
        durasi = kini - self._lv_sejak[1]
        nama = K.TINGKAT
        if lv >= 2 and lv > self._lv_diumumkan and durasi >= 60:
            self._umumkan("kepadatan", "bahaya" if lv == 3 else "peringatan",
                          f"Lalu lintas {nama[lv].upper()} sejak {waktu_lokal(self._lv_sejak[1], '%H:%M')} "
                          f"(okupansi {s['okupansi_rata']:.1f}%, {s['area']} kendaraan di area).")
            self._lv_diumumkan = lv
        elif self._lv_diumumkan >= 2 and lv <= 1 and durasi >= 120:
            self._umumkan("kepadatan", "info", f"Lalu lintas kembali {nama[lv].lower()} (okupansi {s['okupansi_rata']:.1f}%).")
            self._lv_diumumkan = 0

        fps = m["fps"]
        if fps and fps < 2.0:
            self._fps_rendah_sejak = self._fps_rendah_sejak or kini
            if kini - self._fps_rendah_sejak > 120 and kini - self._fps_diumumkan > 3600:
                self._umumkan("performa", "peringatan",
                              f"FPS deteksi rendah ({fps:.1f}). Hitungan lintas garis bisa terlewat; "
                              "turunkan imgsz atau pakai YOLO26s di menu 08.")
                self._fps_diumumkan = kini
        else:
            self._fps_rendah_sejak = None

    # ----------------------------------------------------------------- perawatan
    def _bersihkan(self) -> None:
        d = self.cfg.ambil("data")
        try:
            n = self.db.bersihkan_lama(d["hari_kejadian"])
            if n:
                LOG.info("Menghapus %d kejadian lebih lama dari %d hari.", n, d["hari_kejadian"])
        except Exception:
            LOG.exception("Gagal membersihkan data lama")
        batas = time.strftime("%Y%m%d", time.localtime(time.time() - d["hari_potongan"] * 86400))
        folder = self.mesin.data / "potongan"
        if folder.exists():
            for sub in folder.iterdir():
                if sub.is_dir() and sub.name.isdigit() and sub.name < batas:
                    shutil.rmtree(sub, ignore_errors=True)
