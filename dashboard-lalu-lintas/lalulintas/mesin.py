"""Mesin computer vision: YOLO26-seg + pelacakan + garis hitung + kepadatan area.

Satu thread mengambil frame tayang terbaru dari SumberVideo, menjalankan model.track(),
lalu menghasilkan:
  * kejadian lintas garis (kelas, arah, waktu) -> antrean untuk disimpan Pencatat ke SQLite
  * metrik saat ini (jumlah per kelas, okupansi area, indeks gerak, tingkat kepadatan)
  * frame beranotasi (JPEG) untuk Live Monitoring, snapshot, dan rekaman
  * peta lintasan (heatmap jalur kendaraan)
"""
from __future__ import annotations

import math
import threading
import time
from collections import Counter, deque
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from . import konfigurasi as K
from .catatan import log
from .geometri import arah_lintas, dalam_poligon, ke_piksel

LOG = log("mesin")
FONT = cv2.FONT_HERSHEY_SIMPLEX
UKURAN_PETA = (320, 180)          # lebar x tinggi grid heatmap lintasan
WARNA_GARIS = K.hex_ke_bgr("#FF3D7F")
WARNA_AREA = K.hex_ke_bgr("#DCE6F2")
WARNA_PARKIR = (150, 150, 150)
BATAS_DIAM = 0.08                 # indeks gerak di bawah ini = kendaraan berhenti


@lru_cache(maxsize=1)
def _kenal_quantize() -> bool:
    try:
        from ultralytics.cfg import DEFAULT_CFG_DICT
        return "quantize" in DEFAULT_CFG_DICT
    except Exception:
        return False


def _np(x):
    if x is None:
        return None
    if hasattr(x, "cpu"):
        x = x.cpu()
    if hasattr(x, "numpy"):
        x = x.numpy()
    return np.asarray(x)


def _waktu_lokal(ts: float, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    return time.strftime(fmt, time.localtime(ts))


class Deteksi:
    __slots__ = ("id", "ki", "kelas", "conf", "x1", "y1", "x2", "y2", "poly", "ax", "ay",
                 "pengendara", "jejak", "tampil", "kelas_akhir", "parkir", "di_area")

    def __init__(self, tid, ki, kelas, conf, box, poly):
        self.id = tid
        self.ki = ki
        self.kelas = kelas
        self.conf = float(conf)
        self.x1, self.y1, self.x2, self.y2 = (float(v) for v in box)
        self.poly = poly
        self.ax, self.ay = (self.x1 + self.x2) / 2.0, self.y2   # titik pijak kendaraan di jalan
        self.pengendara = False
        self.jejak = None
        self.tampil = True
        self.kelas_akhir = kelas
        self.parkir = False
        self.di_area = False


class Jejak:
    """Riwayat satu objek terlacak (satu ID)."""
    __slots__ = ("id", "mulai", "terakhir", "titik", "suara", "jumlah_kelas", "conf_maks", "dihitung",
                 "diam_sejak", "detik_area", "_ts_area", "gerak", "gerak_jumlah", "gerak_n", "tinggi", "n")

    def __init__(self, tid: int, ts: float):
        self.id = tid
        self.mulai = self.terakhir = ts
        self.titik: deque = deque(maxlen=40)
        self.suara: dict = {}
        self.jumlah_kelas: dict = {}
        self.conf_maks = 0.0
        self.dihitung: dict = {}
        self.diam_sejak = None
        self.detik_area = 0.0
        self._ts_area = None
        self.gerak = None
        self.gerak_jumlah = 0.0
        self.gerak_n = 0
        self.tinggi = 0.0
        self.n = 0

    def perbarui(self, d: Deteksi, ts: float) -> None:
        self.terakhir = ts
        self.n += 1
        self.titik.append((ts, d.ax, d.ay))
        self.suara[d.kelas] = self.suara.get(d.kelas, 0.0) + d.conf
        self.jumlah_kelas[d.kelas] = self.jumlah_kelas.get(d.kelas, 0) + 1
        self.conf_maks = max(self.conf_maks, d.conf)
        t = max(8.0, d.y2 - d.y1)
        self.tinggi = t if self.n == 1 else self.tinggi * 0.7 + t * 0.3
        awal = None
        for titik in self.titik:
            if titik[0] >= ts - 1.5:
                awal = titik
                break
        if awal is not None and ts - awal[0] >= 0.4:
            jarak = math.hypot(d.ax - awal[1], d.ay - awal[2])
            self.gerak = (jarak / self.tinggi) / (ts - awal[0])
            self.gerak_jumlah += self.gerak
            self.gerak_n += 1

    def kelas(self) -> str:
        return max(self.suara, key=self.suara.get) if self.suara else "?"

    def conf_rata(self, kelas: str) -> float:
        n = self.jumlah_kelas.get(kelas, 0)
        return self.suara.get(kelas, 0.0) / n if n else 0.0

    def catat_area(self, di_dalam: bool, ts: float) -> None:
        if di_dalam:
            if self._ts_area is not None and ts - self._ts_area < 3:
                self.detik_area += ts - self._ts_area
            self._ts_area = ts
        else:
            self._ts_area = None


class Geometri:
    """Garis & area dalam piksel, dihitung ulang bila pengaturan atau ukuran frame berubah."""

    def __init__(self, geo: dict, lebar: int, tinggi: int):
        self.lebar, self.tinggi = lebar, tinggi
        self.garis = []
        for g in geo.get("garis", []):
            a, b = ke_piksel(g["titik"], lebar, tinggi)
            dx, dy = b[0] - a[0], b[1] - a[1]
            pj = math.hypot(dx, dy) or 1.0
            self.garis.append({"nama": g["nama"], "a": a, "b": b, "normal": (dy / pj, -dx / pj),
                               "arah_a": g["arah_a"], "arah_b": g["arah_b"]})
        self.area = ke_piksel(geo.get("area") or [], lebar, tinggi)
        self.area_int = np.array([[round(x), round(y)] for x, y in self.area], np.int32) if len(self.area) >= 3 else None
        self.skala = min(1.0, 400.0 / max(1, lebar))
        uk = (max(1, round(lebar * self.skala)), max(1, round(tinggi * self.skala)))
        self.uk_kecil = uk
        self.masker = None
        self.luas = 0
        if self.area_int is not None:
            m = np.zeros((uk[1], uk[0]), np.uint8)
            cv2.fillPoly(m, [np.round(self.area_int * self.skala).astype(np.int32)], 1)
            self.masker, self.luas = m, int(m.sum())


def tingkat_kepadatan(okup: float, gerak, n_area: float, kep: dict) -> int:
    lv = 0
    for i, ambang in enumerate(kep["ambang_okupansi"]):
        if okup >= ambang:
            lv = i + 1
    if 1 <= lv < 3 and n_area >= 3 and gerak is not None and gerak < kep["gerak_lambat"]:
        lv += 1   # kendaraan di area nyaris berhenti: antrean
    return lv


class Mesin:
    def __init__(self, cfg: K.Konfigurasi, sumber, folder_data: Path):
        self.cfg = cfg
        self.sumber = sumber
        self.data = Path(folder_data)
        self._stop = threading.Event()
        self._thread = None
        self.jeda = False
        self._minta_muat = True
        self.model = None
        self.nama_model = ""
        self.names: dict = {}
        self.perangkat = "-"
        self._dev = "cpu"
        self._lacak = True
        self._berkas_pelacak = None
        self.status = "mulai"
        self.pesan = ""
        self.fps = 0.0
        self.ms_inferensi = 0.0
        self._t_selesai = 0.0
        self._ts_frame = 0.0
        self._perlu_reset = False
        self.n_frame = 0
        self.jejak: dict[int, Jejak] = {}
        self._geo: Geometri | None = None
        self._geo_kunci = None
        self._jendela: deque = deque()
        self.kini: dict = {"ts": 0, "valid": False}
        self.kejadian: deque = deque()          # diambil Pencatat
        self.lintasan: deque = deque()          # ringkasan track yang sudah selesai
        self.hitung_hari: Counter = Counter()   # (kelas, garis, arah) -> jumlah hari ini
        self.tanggal = time.strftime("%Y-%m-%d")
        self.peta = np.zeros((UKURAN_PETA[1], UKURAN_PETA[0]), np.float32)
        self._peta_kunci = threading.Lock()
        self._jpeg = None
        self._jpeg_id = 0
        self._jpeg_cond = threading.Condition()
        self._img_anotasi = None
        self._rekam = None
        self._rekam_kunci = threading.Lock()
        p = self.data / "peta_lintasan.npy"
        if p.exists():
            try:
                arr = np.load(p)
                if arr.shape == self.peta.shape:
                    self.peta = arr.astype(np.float32)
            except (OSError, ValueError):
                pass

    # ================================================================ kendali
    def mulai(self, hitung_awal: Counter | None = None) -> None:
        if hitung_awal:
            self.hitung_hari = Counter(hitung_awal)
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="mesin", daemon=True)
        self._thread.start()

    def berhenti(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)
        self.rekam(False)
        self.simpan_peta()

    def muat_ulang_model(self) -> None:
        self._minta_muat = True

    def atur_jeda(self, jeda: bool) -> None:
        if self.jeda and not jeda:
            self._perlu_reset = True     # posisi kendaraan sudah berubah selama jeda
        self.jeda = bool(jeda)
        LOG.info("Deteksi %s.", "dijeda" if self.jeda else "dilanjutkan")

    # ================================================================ model
    def _siapkan_pelacak(self, jenis: str) -> str:
        """Tulis konfigurasi ByteTrack/BoT-SORT yang lebih toleran untuk FPS rendah di CPU."""
        if jenis == "botsort":
            return "botsort.yaml"
        isi = ("tracker_type: bytetrack\n"
               "track_high_thresh: 0.25\n"
               "track_low_thresh: 0.1\n"
               "new_track_thresh: 0.3\n"
               "track_buffer: 45\n"
               "match_thresh: 0.9\n"
               "fuse_score: True\n")
        p = self.data / "pelacak_bytetrack.yaml"
        try:
            if not p.exists() or p.read_text(encoding="utf-8") != isi:
                p.write_text(isi, encoding="utf-8")
            return str(p)
        except OSError:
            return "bytetrack.yaml"

    def _muat_model(self) -> None:
        self._minta_muat = False
        mcfg = self.cfg.ambil("model")
        berkas = K.MODELS / mcfg["aktif"]
        self.status, self.pesan = "memuat", f"Memuat {berkas.name} ..."
        self.model = None
        self.jejak.clear()
        self._jendela.clear()
        if not berkas.exists():
            self.status, self.pesan = "galat", f"File model tidak ada: models/{berkas.name}"
            LOG.error(self.pesan)
            return
        try:
            t0 = time.time()
            import torch
            from ultralytics import YOLO
            perangkat = mcfg["perangkat"]
            if perangkat == "auto":
                perangkat = "cuda:0" if torch.cuda.is_available() else "cpu"
            if perangkat.startswith("cuda") and not torch.cuda.is_available():
                LOG.warning("CUDA tidak tersedia, memakai CPU.")
                perangkat = "cpu"
            self._dev = perangkat
            self.perangkat = torch.cuda.get_device_name(0) if perangkat.startswith("cuda") else "CPU"
            model = YOLO(str(berkas))
            uji = np.zeros((720, 1280, 3), np.uint8)
            model.predict(uji, imgsz=mcfg["imgsz"], device=self._dev, verbose=False, **self._presisi(mcfg))
            self.model = model
            self.names = {int(k): str(v) for k, v in model.names.items()}
            self.nama_model = berkas.name
            self._lacak = True
            self._berkas_pelacak = self._siapkan_pelacak(mcfg["pelacak"])
            self.status, self.pesan = "berjalan", f"{berkas.name} siap di {self.perangkat} ({time.time() - t0:.1f} dtk)"
            LOG.info("Model %s dimuat di %s dalam %.1f detik. Kelas: %s", berkas.name, self.perangkat,
                     time.time() - t0, ", ".join(self.names.values()))
        except ModuleNotFoundError as e:
            self.status, self.pesan = "galat", f"Paket belum terpasang: {e.name}. Jalankan pemasang.py."
            LOG.error(self.pesan)
        except Exception as e:  # file rusak, versi ultralytics lama, memori habis, dll.
            self.status, self.pesan = "galat", f"Gagal memuat model: {e}"
            LOG.exception("Gagal memuat model")

    def _reset_pelacak(self) -> None:
        self.jejak.clear()
        self._jendela.clear()
        try:
            for t in getattr(getattr(self.model, "predictor", None), "trackers", None) or []:
                t.reset()
        except Exception:
            pass

    def _presisi(self, mcfg: dict) -> dict:
        """Argumen FP16 untuk predict/track. Ultralytics baru (8.4.2xx) mengganti `half` dengan `quantize`
        dan mencetak WARNING tiap frame bila `half` dikirim (bahkan half=False); versi lama hanya kenal `half`."""
        if not (bool(mcfg.get("half")) and str(self._dev).startswith("cuda")):
            return {}
        return {"quantize": 16} if _kenal_quantize() else {"half": True}

    # ================================================================ loop utama
    def _loop(self) -> None:
        terakhir = 0
        while not self._stop.is_set():
            if self._minta_muat:
                self._muat_model()
                continue
            item = self.sumber.ambil(terakhir, 1.0)
            if item is None:
                if time.time() - self.kini.get("ts", 0) > 3:
                    if self.kini.get("valid"):
                        self.kini = dict(self.kini, valid=False)
                    self.fps = 0.0
                continue
            fid, frame, ts = item
            terakhir = fid
            if (self._ts_frame and ts - self._ts_frame > 3.0) or self._perlu_reset:
                self._perlu_reset = False
                self._reset_pelacak()     # stream sempat putus / deteksi dijeda: jangan sambungkan jejak lama
            self._ts_frame = ts
            t0 = time.perf_counter()
            mcfg = self.cfg.ambil("model")
            jalan = self.model is not None and not self.jeda
            try:
                deteksi = self._deteksi(frame, mcfg) if jalan else []
                t1 = time.perf_counter()
                geo = self._geometri(frame)
                self._proses(frame, deteksi, ts, geo, mcfg, jalan)
                img = self._gambar(frame, deteksi, geo, self.cfg.ambil("tampilan"))
                self._terbitkan(img)
                self._tulis_rekaman(img)
            except Exception as e:
                LOG.exception("Galat saat memproses frame")
                self.status, self.pesan = "galat", f"Galat proses frame: {e}"
                self._stop.wait(1.0)
                continue
            selesai = time.perf_counter()
            dt = selesai - t0
            if jalan:
                self.ms_inferensi = (t1 - t0) * 1000 if not self.ms_inferensi else self.ms_inferensi * 0.8 + (t1 - t0) * 200
                jeda_antar = selesai - self._t_selesai if self._t_selesai else dt
                if 0 < jeda_antar < 5:   # FPS nyata = frame selesai per detik (dibatasi kecepatan stream / CPU)
                    f = 1.0 / jeda_antar
                    self.fps = f if not self.fps else self.fps * 0.85 + f * 0.15
                if self.status in ("galat", "jeda") and self.model is not None:
                    self.status, self.pesan = "berjalan", ""
            else:
                self.fps = 0.0
                if self.jeda and self.model is not None:
                    self.status, self.pesan = "jeda", "Deteksi dijeda (video tetap tampil)"
            self._t_selesai = selesai
            self.n_frame += 1
            sisa = 1.0 / float(mcfg["fps_maks"]) - dt
            if sisa > 0:
                self._stop.wait(sisa)

    # ================================================================ inferensi
    def _deteksi(self, frame, mcfg: dict) -> list[Deteksi]:
        conf = float(mcfg["conf"])
        argumen = dict(conf=max(0.05, conf * 0.5), iou=mcfg["iou"], imgsz=mcfg["imgsz"], max_det=mcfg["max_det"],
                       device=self._dev, verbose=False, classes=mcfg["kelas_aktif"] or None, **self._presisi(mcfg))
        hasil = None
        if self._lacak:
            try:
                hasil = self.model.track(frame, persist=True, tracker=self._berkas_pelacak or "bytetrack.yaml", **argumen)[0]
            except Exception as e:
                if self._berkas_pelacak and self._berkas_pelacak.endswith("pelacak_bytetrack.yaml"):
                    LOG.warning("Konfigurasi pelacak khusus ditolak (%s); memakai bytetrack.yaml bawaan.", e)
                    self._berkas_pelacak = "bytetrack.yaml"
                    return []
                LOG.error("Pelacakan gagal (%s). Lanjut tanpa tracking: hitung garis dimatikan.", e)
                self._lacak = False
        if hasil is None:
            hasil = self.model.predict(frame, **argumen)[0]

        boxes = getattr(hasil, "boxes", None)
        if boxes is None or len(boxes) == 0:
            return []
        xyxy = _np(boxes.xyxy).astype(float)
        cls = _np(boxes.cls).astype(int)
        cf = _np(boxes.conf).astype(float)
        ids = _np(boxes.id) if getattr(boxes, "id", None) is not None else None
        polys = None
        masks = getattr(hasil, "masks", None)
        if masks is not None:
            try:
                polys = masks.xy
            except Exception:
                polys = None
        out = []
        for i in range(len(xyxy)):
            tid = int(ids[i]) if ids is not None else None
            if tid is None and cf[i] < conf:
                continue
            poly = None
            if polys is not None and i < len(polys) and len(polys[i]) >= 3:
                poly = np.asarray(polys[i], np.float32)
            nama = self.names.get(int(cls[i]), str(int(cls[i])))
            out.append(Deteksi(tid, int(cls[i]), nama, cf[i], xyxy[i], poly))
        self._tandai_pengendara(out)
        return out

    @staticmethod
    def _tandai_pengendara(deteksi: list[Deteksi]) -> None:
        roda2 = [d for d in deteksi if d.kelas.lower() in K.KELAS_RODA_DUA]
        if not roda2:
            return
        for d in deteksi:
            if d.kelas.lower() not in K.KELAS_ORANG:
                continue
            luas = max(1.0, (d.x2 - d.x1) * (d.y2 - d.y1))
            for r in roda2:
                iw = min(d.x2, r.x2) - max(d.x1, r.x1)
                ih = min(d.y2, r.y2) - max(d.y1, r.y1)
                if iw > 0 and ih > 0 and iw * ih / luas > 0.35:
                    d.pengendara = True
                    break

    # ================================================================ analisis per frame
    def _geometri(self, frame) -> Geometri:
        h, w = frame.shape[:2]
        kunci = (self.cfg.versi, w, h)
        if kunci != self._geo_kunci:
            self._geo = Geometri(self.cfg.ambil("geometri"), w, h)
            self._geo_kunci = kunci
        return self._geo

    def _proses(self, frame, deteksi: list[Deteksi], ts: float, geo: Geometri, mcfg: dict, jalan: bool) -> None:
        kep = self.cfg.ambil("kepadatan")
        conf_min = float(mcfg["conf"])
        hari = time.strftime("%Y-%m-%d", time.localtime(ts))
        if hari != self.tanggal:
            self.tanggal = hari
            self.hitung_hari = Counter()

        per_kelas: Counter = Counter()
        n_kend = n_orang = n_parkir = 0
        di_area: list[Deteksi] = []
        seg_peta = []
        for d in deteksi:
            j = None
            if d.id is not None:
                j = self.jejak.get(d.id)
                if j is None:
                    j = self.jejak[d.id] = Jejak(d.id, ts)
                titik_lama = j.titik[-1] if j.titik else None
                j.perbarui(d, ts)
                d.jejak = j
                d.tampil = j.conf_maks >= conf_min
                d.kelas_akhir = j.kelas()
            else:
                titik_lama = None
                d.tampil = d.conf >= conf_min
            if not d.tampil:
                continue
            orang = d.kelas_akhir.lower() in K.KELAS_ORANG
            if orang and d.pengendara:
                continue                      # pengendara motor/sepeda: sudah terwakili kendaraannya
            d.di_area = geo.area_int is not None and dalam_poligon(geo.area, (d.ax, d.ay))
            if j is not None:
                diam = j.gerak is not None and j.gerak < BATAS_DIAM
                j.diam_sejak = (j.diam_sejak or ts) if diam else None
                d.parkir = not orang and j.diam_sejak is not None and ts - j.diam_sejak >= kep["diam_parkir_detik"]
                j.catat_area(d.di_area, ts)
                if titik_lama is not None:
                    p0, p1 = (titik_lama[1], titik_lama[2]), (d.ax, d.ay)
                    if not orang and math.hypot(p1[0] - p0[0], p1[1] - p0[1]) > 2:
                        seg_peta.append((p0, p1))
                    for g in geo.garis:
                        if g["nama"] in j.dihitung:
                            continue
                        arah = arah_lintas(g["a"], g["b"], p0, p1)
                        if arah:
                            j.dihitung[g["nama"]] = arah
                            self._catat_lintas(frame, d, j, g, arah, ts)
            per_kelas[d.kelas_akhir] += 1
            if orang:
                n_orang += 1
            else:
                n_kend += 1
                if d.parkir:
                    n_parkir += 1
                elif d.di_area:
                    di_area.append(d)

        # okupansi: bagian area yang tertutup mask kendaraan (bukan parkir)
        okup = 0.0
        if geo.masker is not None and geo.luas > 0 and di_area:
            gabung = np.zeros_like(geo.masker)
            s = geo.skala
            for d in di_area:
                if d.poly is not None:
                    cv2.fillPoly(gabung, [np.round(d.poly * s).astype(np.int32)], 1)
                else:
                    cv2.rectangle(gabung, (int(d.x1 * s), int(d.y1 * s)), (int(d.x2 * s), int(d.y2 * s)), 1, -1)
            okup = 100.0 * float(np.count_nonzero(gabung & geo.masker)) / geo.luas
        gerak_list = [d.jejak.gerak for d in di_area if d.jejak is not None and d.jejak.gerak is not None]
        gerak = float(np.median(gerak_list)) if gerak_list else None

        if seg_peta:
            sx, sy = UKURAN_PETA[0] / geo.lebar, UKURAN_PETA[1] / geo.tinggi
            tmp = np.zeros((UKURAN_PETA[1], UKURAN_PETA[0]), np.uint8)
            for p0, p1 in seg_peta:
                cv2.line(tmp, (int(p0[0] * sx), int(p0[1] * sy)), (int(p1[0] * sx), int(p1[1] * sy)), 1, 2)
            with self._peta_kunci:
                self.peta += tmp

        # hapus jejak yang sudah hilang > 8 detik, simpan ringkasannya
        for tid in [t for t, j in self.jejak.items() if ts - j.terakhir > 8]:
            j = self.jejak.pop(tid)
            durasi = j.terakhir - j.mulai
            kelas = j.kelas()
            if durasi >= 1.0 and j.conf_maks >= conf_min and kelas.lower() not in K.KELAS_ORANG:
                self.lintasan.append({"mulai": j.mulai, "selesai": j.terakhir, "kelas": kelas,
                                      "detik_area": round(j.detik_area, 2),
                                      "gerak": round(j.gerak_jumlah / j.gerak_n, 3) if j.gerak_n else None,
                                      "dihitung": 1 if j.dihitung else 0})

        if not jalan:
            self.kini = {"ts": ts, "valid": False, "kendaraan": 0, "orang": 0, "area": 0, "parkir": 0,
                         "okupansi": 0.0, "okupansi_rata": 0.0, "gerak": None, "tingkat": 0, "per_kelas": {}}
            return
        self._jendela.append((ts, okup, gerak, len(di_area)))
        while self._jendela and ts - self._jendela[0][0] > kep["jendela_detik"]:
            self._jendela.popleft()
        okup_rata = sum(x[1] for x in self._jendela) / len(self._jendela)
        g_vals = [x[2] for x in self._jendela if x[2] is not None]
        gerak_rata = sum(g_vals) / len(g_vals) if g_vals else None
        n_rata = sum(x[3] for x in self._jendela) / len(self._jendela)
        self.kini = {
            "ts": ts, "valid": True, "kendaraan": n_kend, "orang": n_orang, "area": len(di_area),
            "parkir": n_parkir, "okupansi": round(okup, 1), "okupansi_rata": round(okup_rata, 1),
            "gerak": None if gerak is None else round(gerak, 2),
            "gerak_rata": None if gerak_rata is None else round(gerak_rata, 2),
            "tingkat": tingkat_kepadatan(okup_rata, gerak_rata, n_rata, kep),
            "per_kelas": dict(per_kelas), "jejak_aktif": len(self.jejak),
        }

    def _catat_lintas(self, frame, d: Deteksi, j: Jejak, g: dict, arah: str, ts: float) -> None:
        kelas = j.kelas()
        potongan = None
        if self.cfg.ambil("data", "simpan_potongan"):
            potongan = self._simpan_potongan(frame, d, kelas, ts)
        self.kejadian.append({
            "ts": ts, "waktu": _waktu_lokal(ts), "track": int(j.id), "kelas": kelas, "garis": g["nama"],
            "arah": arah, "conf": round(j.conf_rata(kelas), 3), "potongan": potongan, "model": self.nama_model,
        })
        self.hitung_hari[(kelas, g["nama"], arah)] += 1

    def _simpan_potongan(self, frame, d: Deteksi, kelas: str, ts: float):
        h, w = frame.shape[:2]
        mx, my = (d.x2 - d.x1) * 0.12, (d.y2 - d.y1) * 0.12
        x1, y1 = max(0, int(d.x1 - mx)), max(0, int(d.y1 - my))
        x2, y2 = min(w, int(d.x2 + mx)), min(h, int(d.y2 + my))
        if x2 - x1 < 8 or y2 - y1 < 8:
            return None
        crop = frame[y1:y2, x1:x2]
        f = 200.0 / max(crop.shape[:2])
        if f < 1:
            crop = cv2.resize(crop, (max(1, int(crop.shape[1] * f)), max(1, int(crop.shape[0] * f))), interpolation=cv2.INTER_AREA)
        hari = time.strftime("%Y%m%d", time.localtime(ts))
        folder = self.data / "potongan" / hari
        try:
            folder.mkdir(parents=True, exist_ok=True)
            nama = f"{time.strftime('%H%M%S', time.localtime(ts))}_{int(ts * 1000) % 1000:03d}_{d.id}_{kelas}.jpg"
            ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 82])
            if ok:
                (folder / nama).write_bytes(buf.tobytes())
                return f"potongan/{hari}/{nama}"
        except OSError as e:
            LOG.warning("Potongan kendaraan gagal disimpan: %s", e)
        return None

    # ================================================================ gambar anotasi
    def _gambar(self, frame, deteksi: list[Deteksi], geo: Geometri, tampil: dict):
        img = frame.copy()
        if tampil.get("geometri") and geo.area_int is not None:
            lapis = img.copy()
            cv2.fillPoly(lapis, [geo.area_int], WARNA_AREA)
            img = cv2.addWeighted(lapis, 0.07, img, 0.93, 0)
            _garis_putus(img, geo.area_int, WARNA_AREA)
        terlihat = [d for d in deteksi if d.tampil and not (d.pengendara and d.kelas.lower() in K.KELAS_ORANG)]
        warna = {}
        for d in terlihat:
            idx = next((i for i, n in self.names.items() if n == d.kelas_akhir), 0)
            warna[id(d)] = WARNA_PARKIR if d.parkir else K.hex_ke_bgr(K.warna_kelas(d.kelas_akhir, idx))
        if tampil.get("mask"):
            lapis = img.copy()
            ada = False
            for d in terlihat:
                if d.poly is not None:
                    cv2.fillPoly(lapis, [d.poly.astype(np.int32)], warna[id(d)])
                    ada = True
            if ada:
                img = cv2.addWeighted(lapis, 0.32, img, 0.68, 0)
                for d in terlihat:
                    if d.poly is not None:
                        cv2.polylines(img, [d.poly.astype(np.int32)], True, warna[id(d)], 1, cv2.LINE_AA)
        for d in terlihat:
            c = warna[id(d)]
            if tampil.get("jejak") and d.jejak is not None and len(d.jejak.titik) > 1:
                pts = [(int(x), int(y)) for _, x, y in list(d.jejak.titik)[-20:]]
                for i in range(1, len(pts)):
                    a = i / len(pts)
                    cv2.line(img, pts[i - 1], pts[i], tuple(int(v * a + 20 * (1 - a)) for v in c), 2, cv2.LINE_AA)
            if tampil.get("kotak"):
                _kotak_sudut(img, d, c)
            if tampil.get("label"):
                teks = d.kelas_akhir + (f" #{d.id}" if d.id is not None else "")
                if tampil.get("conf"):
                    teks += f" {d.conf:.2f}"
                if d.parkir:
                    teks += " P"
                _label(img, teks, int(d.x1), int(d.y1) - 3, c)
        if tampil.get("geometri"):
            for g in geo.garis:
                self._gambar_garis(img, g)
        return img

    def _gambar_garis(self, img, g: dict) -> None:
        a = (int(g["a"][0]), int(g["a"][1]))
        b = (int(g["b"][0]), int(g["b"][1]))
        cv2.line(img, a, b, (20, 20, 20), 7, cv2.LINE_AA)
        cv2.line(img, a, b, WARNA_GARIS, 3, cv2.LINE_AA)
        for p in (a, b):
            cv2.circle(img, p, 6, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(img, p, 6, WARNA_GARIS, 2, cv2.LINE_AA)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        nx, ny = g["normal"]
        n_a = sum(v for (k, gn, ar), v in self.hitung_hari.items() if gn == g["nama"] and ar == "A" and k.lower() not in K.KELAS_ORANG)
        n_b = sum(v for (k, gn, ar), v in self.hitung_hari.items() if gn == g["nama"] and ar == "B" and k.lower() not in K.KELAS_ORANG)
        for tanda, n, teks in ((1, n_a, "A"), (-1, n_b, "B")):
            ujung = (int(mx + nx * 46 * tanda), int(my + ny * 46 * tanda))
            cv2.arrowedLine(img, (int(mx), int(my)), ujung, (20, 20, 20), 5, cv2.LINE_AA, tipLength=0.32)
            cv2.arrowedLine(img, (int(mx), int(my)), ujung, (255, 255, 255), 2, cv2.LINE_AA, tipLength=0.32)
            _label(img, f"{teks} {n}", ujung[0] + (6 if nx * tanda >= 0 else -60), ujung[1] + 5, WARNA_GARIS, (255, 255, 255))
        _label(img, g["nama"], a[0] + 8, a[1] - 8, (24, 24, 24), (255, 255, 255))

    def _terbitkan(self, img) -> None:
        h, w = img.shape[:2]
        kirim = img
        if w > 1280:
            f = 1280 / w
            kirim = cv2.resize(img, (1280, int(h * f)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", kirim, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return
        with self._jpeg_cond:
            self._jpeg = buf.tobytes()
            self._jpeg_id += 1
            self._img_anotasi = img
            self._jpeg_cond.notify_all()

    # ================================================================ akses dari server
    def tunggu_jpeg(self, setelah: int, batas: float = 2.0):
        with self._jpeg_cond:
            if self._jpeg_id <= setelah:
                self._jpeg_cond.wait(batas)
            return self._jpeg_id, self._jpeg

    def jpeg_asli(self, lebar_maks: int = 1280):
        frame = self.sumber.frame_terakhir()
        if frame is None:
            return None
        h, w = frame.shape[:2]
        if w > lebar_maks:
            frame = cv2.resize(frame, (lebar_maks, int(h * lebar_maks / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
        return buf.tobytes() if ok else None

    def jpeg_peta(self):
        """Peta lintasan kendaraan di atas frame terakhir (gelap)."""
        frame = self.sumber.frame_terakhir()
        lebar, tinggi = (1280, 720) if frame is None else (min(1280, frame.shape[1]), int(frame.shape[0] * min(1280, frame.shape[1]) / frame.shape[1]))
        dasar = np.full((tinggi, lebar, 3), 18, np.uint8) if frame is None else \
            (cv2.resize(frame, (lebar, tinggi), interpolation=cv2.INTER_AREA) * 0.42).astype(np.uint8)
        with self._peta_kunci:
            peta = self.peta.copy()
        if peta.max() > 0:
            peta = np.log1p(cv2.GaussianBlur(peta, (0, 0), 2.2))   # skala log: jalur sekunder tetap terlihat
            atas = float(np.percentile(peta[peta > 0], 99.5)) or float(peta.max())
            norm = np.clip(peta / max(atas, 1e-6), 0, 1)
            norm = cv2.resize(norm, (lebar, tinggi), interpolation=cv2.INTER_LINEAR)
            peta_warna = getattr(cv2, "COLORMAP_TURBO", cv2.COLORMAP_JET)
            warna = cv2.applyColorMap((norm * 255).astype(np.uint8), peta_warna)
            alfa = (np.sqrt(norm) * 0.88)[..., None]
            dasar = (dasar * (1 - alfa) + warna * alfa).astype(np.uint8)
        ok, buf = cv2.imencode(".jpg", dasar, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return buf.tobytes() if ok else None

    def reset_peta(self) -> None:
        with self._peta_kunci:
            self.peta[:] = 0
        self.simpan_peta()

    def simpan_peta(self) -> None:
        try:
            with self._peta_kunci:
                np.save(self.data / "peta_lintasan.npy", self.peta)
        except OSError:
            pass

    def simpan_snapshot(self) -> str | None:
        with self._jpeg_cond:
            img = self._img_anotasi
        if img is None:
            return None
        folder = self.data / "snapshot"
        folder.mkdir(parents=True, exist_ok=True)
        nama = time.strftime("snapshot_%Y%m%d_%H%M%S.jpg")
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            return None
        (folder / nama).write_bytes(buf.tobytes())
        LOG.info("Snapshot disimpan: data/snapshot/%s", nama)
        return f"snapshot/{nama}"

    # ================================================================ rekaman video
    def rekam(self, aktif: bool) -> dict:
        with self._rekam_kunci:
            if aktif and self._rekam is None:
                folder = self.data / "rekaman"
                folder.mkdir(parents=True, exist_ok=True)
                nama = time.strftime("rekaman_%Y%m%d_%H%M%S")
                self._rekam = {"folder": folder, "nama": nama, "berkas": None, "relatif": f"rekaman/{nama}.mp4",
                               "penulis": None, "mulai": time.time(), "frame": 0, "codec": None}
                LOG.info("Mulai merekam: data/rekaman/%s", nama)
            elif not aktif and self._rekam is not None:
                r = self._rekam
                self._rekam = None
                if r["penulis"] is not None:
                    r["penulis"].release()
                LOG.info("Rekaman selesai: %s (%d frame)", r["relatif"], r["frame"])
                return {"aktif": False, "berkas": r["relatif"], "frame": r["frame"]}
        return self.status_rekam()

    def status_rekam(self) -> dict:
        r = self._rekam
        if r is None:
            return {"aktif": False}
        return {"aktif": True, "berkas": r["relatif"], "detik": round(time.time() - r["mulai"]), "frame": r["frame"]}

    def _tulis_rekaman(self, img) -> None:
        with self._rekam_kunci:
            r = self._rekam
            if r is None:
                return
            if r["penulis"] is None:
                fps = max(1.0, min(30.0, round(self.fps or self.sumber.ringkas()["fps"] or 8)))
                h, w = img.shape[:2]
                r["ukuran"] = (w, h)
                r["penulis"], r["berkas"], r["codec"] = _buka_penulis(r["folder"], r["nama"], fps, (w, h))
                if r["penulis"] is None:
                    LOG.error("Tidak ada codec video yang bisa dipakai untuk merekam.")
                    self._rekam = None
                    return
                r["relatif"] = f"rekaman/{r['berkas'].name}"
                LOG.info("Rekaman memakai codec %s (%s), %.0f fps", r["codec"], r["berkas"].name, fps)
            if img.shape[1] != r["ukuran"][0] or img.shape[0] != r["ukuran"][1]:
                img = cv2.resize(img, r["ukuran"])
            r["penulis"].write(img)
            r["frame"] += 1

    # ================================================================ ringkasan
    def ringkas(self) -> dict:
        mcfg = self.cfg.ambil("model")
        return {
            "status": self.status, "pesan": self.pesan, "model": self.nama_model or mcfg["aktif"],
            "perangkat": self.perangkat, "imgsz": mcfg["imgsz"], "conf": mcfg["conf"],
            "fps": round(self.fps, 1), "ms": round(self.ms_inferensi), "frame": self.n_frame,
            "jeda": self.jeda, "pelacakan": self._lacak, "kelas": self.names,
        }


def _buka_penulis(folder: Path, nama: str, fps: float, ukuran: tuple):
    """Pilih codec yang bisa diputar langsung di browser (H.264 / VP8); mp4v sebagai cadangan terakhir."""
    import os
    calon = []
    if os.name == "nt" and hasattr(cv2, "CAP_MSMF"):
        calon.append((cv2.CAP_MSMF, "H264", ".mp4"))       # Media Foundation bawaan Windows 10/11
    calon += [(cv2.CAP_FFMPEG, "avc1", ".mp4"), (cv2.CAP_FFMPEG, "VP80", ".webm"), (cv2.CAP_ANY, "mp4v", ".mp4")]
    for api, kode, ext in calon:
        berkas = folder / f"{nama}{ext}"
        try:
            w = cv2.VideoWriter(str(berkas), api, cv2.VideoWriter_fourcc(*kode), fps, ukuran)
        except cv2.error:
            w = None
        if w is not None and w.isOpened():
            return w, berkas, kode
        if w is not None:
            w.release()
        try:
            if berkas.exists() and berkas.stat().st_size == 0:
                berkas.unlink()
        except OSError:
            pass
    return None, None, None


def _label(img, teks: str, x: int, y: int, latar, warna_teks=(12, 14, 18)) -> None:
    (tw, th), _ = cv2.getTextSize(teks, FONT, 0.46, 1)
    h, w = img.shape[:2]
    x = max(0, min(w - tw - 8, x))
    y = max(th + 6, min(h - 2, y))
    cv2.rectangle(img, (x, y - th - 6), (x + tw + 8, y + 2), latar, -1)
    cv2.putText(img, teks, (x + 4, y - 3), FONT, 0.46, warna_teks, 1, cv2.LINE_AA)


def _kotak_sudut(img, d: Deteksi, warna) -> None:
    x1, y1, x2, y2 = int(d.x1), int(d.y1), int(d.x2), int(d.y2)
    p = max(6, int(min(x2 - x1, y2 - y1) * 0.28))
    cv2.rectangle(img, (x1, y1), (x2, y2), warna, 1, cv2.LINE_AA)
    for (cx, cy, sx, sy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        cv2.line(img, (cx, cy), (cx + sx * p, cy), warna, 3, cv2.LINE_AA)
        cv2.line(img, (cx, cy), (cx, cy + sy * p), warna, 3, cv2.LINE_AA)


def _garis_putus(img, poly: np.ndarray, warna, panjang: int = 14, celah: int = 9) -> None:
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        jarak = math.hypot(x2 - x1, y2 - y1)
        if jarak < 1:
            continue
        ux, uy = (x2 - x1) / jarak, (y2 - y1) / jarak
        t = 0.0
        while t < jarak:
            e = min(jarak, t + panjang)
            cv2.line(img, (int(x1 + ux * t), int(y1 + uy * t)), (int(x1 + ux * e), int(y1 + uy * e)), warna, 2, cv2.LINE_AA)
            t = e + celah
