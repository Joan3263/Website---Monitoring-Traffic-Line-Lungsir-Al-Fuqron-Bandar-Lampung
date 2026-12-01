"""Pembaca sumber video: stream CCTV (HLS/RTSP/HTTP), file video, atau webcam.

Stream HLS dikirim per potongan (segmen 4 detik). OpenCV membaca satu segmen sekaligus dalam
semburan, lalu menunggu segmen berikutnya. Kalau frame langsung dipakai, video tampak tersendat
dan pelacak mendapat frame dengan jarak waktu acak. Karena itu ada dua thread:

* dekoder  : membaca frame secepatnya, mengambil sebagian saja (fps_ambil), menaruh di buffer.
* penayang : melepas frame dari buffer sesuai waktu tayangnya (PTS), seperti pemutar video.

Mesin deteksi selalu mengambil frame tayang paling baru.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

import cv2

from . import hls
from .catatan import log

LOG = log("sumber")
MAKS_BUFFER = 48  # frame; 48 x 2,7 MB (720p) = ~130 MB paling banyak


def jenis_dari_alamat(alamat: str) -> str:
    a = str(alamat).strip()
    if a.isdigit():
        return "webcam"
    if "://" in a:
        return "url"
    return "file"


UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def _opsi_ffmpeg(alamat: str) -> None:
    """Beberapa server CCTV menolak User-Agent bawaan FFmpeg. Kirim User-Agent browser + Referer situsnya.
    (Format OpenCV: kunci;nilai|kunci;nilai, jadi nilai tidak boleh berisi ';' atau '|'.)
    Bila pengguna sudah mengisi OPENCV_FFMPEG_CAPTURE_OPTIONS sendiri, nilainya tidak diubah."""
    if os.environ.get("ITMA_OPSI_SENDIRI") or ("OPENCV_FFMPEG_CAPTURE_OPTIONS" in os.environ and not os.environ.get("_ITMA_OPSI")):
        return
    from urllib.parse import urlsplit
    u = urlsplit(alamat)
    opsi = f"user_agent;{UA_BROWSER}"
    if u.scheme in ("http", "https") and u.netloc:
        opsi += f"|referer;{u.scheme}://{u.netloc}/"
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = opsi
    os.environ["_ITMA_OPSI"] = "1"


def _buka_capture(alamat: str, jenis: str, batas_ms: int = 15000):
    if jenis == "url":
        _opsi_ffmpeg(alamat)
    if jenis == "webcam":
        api = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
        cap = cv2.VideoCapture(int(alamat), api)
        if not cap.isOpened():
            cap = cv2.VideoCapture(int(alamat))
        return cap
    params = []
    for nama in ("CAP_PROP_OPEN_TIMEOUT_MSEC", "CAP_PROP_READ_TIMEOUT_MSEC"):
        if hasattr(cv2, nama):
            params += [getattr(cv2, nama), batas_ms]
    try:
        return cv2.VideoCapture(alamat, cv2.CAP_FFMPEG, params) if params else cv2.VideoCapture(alamat, cv2.CAP_FFMPEG)
    except (TypeError, cv2.error):
        return cv2.VideoCapture(alamat)


def uji_sumber(alamat: str, batas_detik: float = 25.0) -> dict:
    """Coba buka sumber dan baca satu frame (dipakai tombol 'Uji koneksi')."""
    hasil: dict = {"ok": False, "pesan": "Waktu habis, sumber tidak merespons."}

    def kerja():
        t0 = time.time()
        jenis = jenis_dari_alamat(alamat)
        if jenis == "url" and hls.url_hls(alamat):
            hasil.update(hls.uji(alamat, batas_detik))     # HLS: uji lewat pembaca sendiri (kirim Referer)
            return
        if jenis == "file" and not Path(alamat).exists():
            hasil.update(ok=False, pesan=f"File tidak ditemukan: {alamat}")
            return
        cap = _buka_capture(alamat, jenis)
        try:
            if not cap.isOpened():
                hasil.update(ok=False, pesan="Sumber tidak bisa dibuka (alamat salah, offline, atau format tidak didukung).")
                return
            ok, frame = cap.read()
            if not ok or frame is None:
                hasil.update(ok=False, pesan="Terhubung, tetapi tidak ada frame yang terbaca.")
                return
            fps = cap.get(cv2.CAP_PROP_FPS)
            hasil.update(ok=True, lebar=int(frame.shape[1]), tinggi=int(frame.shape[0]),
                         fps=round(fps, 2) if 0 < fps < 240 else None, detik=round(time.time() - t0, 1),
                         pesan=f"Berhasil: {frame.shape[1]}x{frame.shape[0]}, frame pertama dalam {time.time() - t0:.1f} detik.")
        finally:
            cap.release()

    t = threading.Thread(target=kerja, daemon=True)
    t.start()
    t.join(batas_detik)
    return hasil


class SumberVideo:
    def __init__(self):
        self._cond = threading.Condition()
        self._antri: deque = deque()
        self._frame = None
        self._id = 0
        self._ts = 0.0
        self._stop = threading.Event()
        self._thread: list[threading.Thread] = []
        self._epoch = 0
        self._fps_ema = 0.0
        self._t_terbit = 0.0
        self.alamat = ""
        self.jenis = "url"
        self.ulangi = True
        self.fps_ambil = 12.5
        self.tunda = 1.5
        self.status = "berhenti"   # berhenti | menghubungkan | online | tersendat | terputus | selesai
        self.pesan = ""
        self.info = {"lebar": 0, "tinggi": 0, "fps_asli": 0.0, "sambung_ulang": 0, "frame_dibaca": 0,
                     "frame_tayang": 0, "terhubung_sejak": None}

    # ------------------------------------------------------------------ kendali
    def mulai(self, alamat: str, jenis: str | None = None, ulangi: bool = True,
              fps_ambil: float = 12.5, tunda: float = 1.5) -> None:
        self.berhenti()
        self.alamat = str(alamat).strip()
        self.jenis = jenis or jenis_dari_alamat(self.alamat)
        if self.jenis == "url" and jenis_dari_alamat(self.alamat) != "url":
            self.jenis = jenis_dari_alamat(self.alamat)
        self.ulangi = ulangi
        self.fps_ambil = float(fps_ambil)
        self.tunda = float(tunda)
        self._stop = threading.Event()
        with self._cond:
            self._antri.clear()
        self.info.update(sambung_ulang=0, frame_dibaca=0, frame_tayang=0, terhubung_sejak=None)
        hls_mode = self.jenis == "url" and hls.url_hls(self.alamat)
        dekoder = self._dekoder_hls if hls_mode else self._dekoder
        self._thread = [threading.Thread(target=dekoder, args=(self._stop,), name="dekoder", daemon=True)]
        if self.jenis != "webcam":
            self._thread.append(threading.Thread(target=self._penayang, args=(self._stop,), name="penayang", daemon=True))
        for t in self._thread:
            t.start()
        LOG.info("Sumber video: %s (%s)", self.alamat, self.jenis)

    def berhenti(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        for t in self._thread:
            t.join(timeout=5)
        self._thread = []
        self._status("berhenti", "")

    def ambil(self, setelah: int = 0, batas: float = 1.0):
        """Tunggu frame yang lebih baru dari id `setelah`. Hasil: (id, frame, waktu) atau None."""
        with self._cond:
            if self._id <= setelah:
                self._cond.wait(batas)
            if self._id <= setelah or self._frame is None:
                return None
            return self._id, self._frame, self._ts

    def frame_terakhir(self):
        with self._cond:
            return self._frame

    def ringkas(self) -> dict:
        status = self.status
        if status == "online" and self._t_terbit and time.time() - self._t_terbit > 8:
            status = "tersendat"
        return {
            "status": status, "pesan": self.pesan, "alamat": self.alamat, "jenis": self.jenis,
            "lebar": self.info["lebar"], "tinggi": self.info["tinggi"], "fps_asli": self.info["fps_asli"],
            "fps": round(self._fps_ema, 1), "buffer": len(self._antri), "tunda": self.tunda,
            "sambung_ulang": self.info["sambung_ulang"], "frame_tayang": self.info["frame_tayang"],
            "terhubung_sejak": self.info["terhubung_sejak"],
        }

    # ------------------------------------------------------------------ internal
    def _status(self, status: str, pesan: str) -> None:
        if status != self.status or pesan != self.pesan:
            if status in ("terputus", "selesai") or (status == "online" and self.status != "online"):
                LOG.info("Stream %s. %s", status, pesan)
        self.status, self.pesan = status, pesan

    def _terbitkan(self, frame) -> None:
        sekarang = time.time()
        with self._cond:
            self._frame = frame
            self._id += 1
            self._ts = sekarang
            self._cond.notify_all()
        if self._t_terbit:
            dt = sekarang - self._t_terbit
            if 0 < dt < 5:
                self._fps_ema = 1 / dt if not self._fps_ema else self._fps_ema * 0.9 + (1 / dt) * 0.1
        self._t_terbit = sekarang
        self.info["frame_tayang"] += 1

    def _dorong(self, epoch: int, pts: float, frame, stop: threading.Event) -> None:
        """Taruh satu frame ke buffer tayang; tunggu bila buffer penuh."""
        with self._cond:
            while len(self._antri) >= MAKS_BUFFER and not stop.is_set():
                self._cond.wait(0.5)
            self._antri.append((epoch, pts, frame))
            self._cond.notify_all()

    def _dekoder_hls(self, stop: threading.Event) -> None:
        """Pembaca HLS khusus: unduh playlist + segmen .ts sendiri (dengan Referer), lalu urai jadi frame.
        Dipakai untuk CCTV berproteksi hotlink yang menolak OpenCV/FFmpeg langsung."""
        tmp = os.path.join(tempfile.gettempdir(), f"itma_seg_{os.getpid()}.ts")
        tunggu = 2.0
        while not stop.is_set():
            self._status("menghubungkan", "Membuka stream CCTV (HLS) ...")
            try:
                media = hls.pilih_media(self.alamat, 12)
            except Exception as e:  # jaringan / 403 / playlist tidak valid
                self.info["sambung_ulang"] += 1
                kode = getattr(e, "code", None)
                sebab = "ditolak server (403, proteksi hotlink)" if kode == 403 else f"tidak bisa membuka playlist ({e})"
                self._status("terputus", f"Stream {sebab}. Mencoba lagi dalam {tunggu:.0f} detik.")
                if stop.wait(tunggu):
                    break
                tunggu = min(tunggu * 2, 30)
                continue

            self._epoch += 1
            epoch = self._epoch
            pts, pts_ambil, terakhir = 0.0, -1e12, -1
            fps = self.info["fps_asli"] or 25.0
            ada_frame, gagal = False, 0

            while not stop.is_set():
                try:
                    teks = hls.ambil_teks(media, 12)
                except Exception:
                    gagal += 1
                    if gagal >= 4:
                        break                       # playlist hilang berulang: sambung ulang dari master
                    if stop.wait(2):
                        break
                    continue
                gagal = 0
                seq, segmen = hls.parse_media(teks, media)
                baru = [(seq + j, d, u) for j, (d, u) in enumerate(segmen) if seq + j > terakhir]
                if not baru:
                    if stop.wait(2):                # belum ada segmen baru; playlist live diperbarui tiap ~4-6 dtk
                        break
                    continue
                if terakhir < 0 and len(baru) > 2:
                    baru = baru[-2:]                # koneksi pertama: mulai dekat live edge, jangan unduh seluruh jendela

                for idx, durasi_seg, seg_url in baru:
                    if stop.is_set():
                        break
                    try:
                        data = hls.ambil(seg_url, 15)
                    except Exception:
                        continue                    # satu segmen gagal: lewati, lanjut ke berikutnya
                    terakhir = idx
                    fps_seg, frames = hls.buka_segmen(data, tmp)
                    fps = fps_seg or fps
                    langkah = 1000.0 / max(1.0, min(self.fps_ambil, fps))
                    for fr in frames:
                        if stop.is_set():
                            frames.close()
                            break
                        self.info["frame_dibaca"] += 1
                        p = pts
                        pts += 1000.0 / fps
                        if not ada_frame:
                            ada_frame, tunggu = True, 2.0
                            self.info["lebar"], self.info["tinggi"] = int(fr.shape[1]), int(fr.shape[0])
                            self.info["fps_asli"] = round(fps, 2)
                            self.info["terhubung_sejak"] = time.time()
                            self._status("online", f"Menerima video {fr.shape[1]}x{fr.shape[0]} @ {fps:.0f} fps (HLS)")
                        if p - pts_ambil < langkah * 0.98:
                            continue                # ambil cukup fps_ambil frame per detik
                        pts_ambil = p
                        self._dorong(epoch, p, fr, stop)

            if stop.is_set():
                break
            self.info["sambung_ulang"] += 1
            self._status("terputus", f"Stream terputus. Menyambung ulang dalam {tunggu:.0f} detik ...")
            if stop.wait(tunggu):
                break
            tunggu = min(tunggu * 2, 30)
        try:
            os.remove(tmp)
        except OSError:
            pass

    def _dekoder(self, stop: threading.Event) -> None:
        tunggu = 2.0
        while not stop.is_set():
            self._status("menghubungkan", "Membuka sumber video ...")
            if self.jenis == "file" and not Path(self.alamat).exists():
                self._status("terputus", f"File tidak ditemukan: {self.alamat}")
                if stop.wait(5):
                    break
                continue
            cap = _buka_capture(self.alamat, self.jenis)
            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                self._status("terputus", f"Sumber tidak bisa dibuka. Mencoba lagi dalam {tunggu:.0f} detik.")
                self.info["sambung_ulang"] += 1
                if stop.wait(tunggu):
                    break
                tunggu = min(tunggu * 2, 30)
                continue

            fps = cap.get(cv2.CAP_PROP_FPS)
            fps = fps if 1 <= fps <= 120 else 25.0
            self.info["fps_asli"] = round(fps, 2)
            langkah = 1000.0 / max(1.0, min(self.fps_ambil, fps))
            self._epoch += 1
            epoch = self._epoch
            pts_ambil, pts_akhir, gagal, ada_frame = -1e12, None, 0, False

            while not stop.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    if self.jenis == "file" and self.ulangi and ada_frame:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        self._epoch += 1
                        epoch, pts_ambil, pts_akhir = self._epoch, -1e12, None
                        continue
                    gagal += 1
                    if self.jenis == "file" or gagal >= 3:
                        break
                    continue
                if not ada_frame:
                    ada_frame, tunggu = True, 2.0
                    self.info["lebar"], self.info["tinggi"] = int(frame.shape[1]), int(frame.shape[0])
                    self.info["terhubung_sejak"] = time.time()
                    self._status("online", f"Menerima video {frame.shape[1]}x{frame.shape[0]} @ {fps:.0f} fps")
                gagal = 0
                self.info["frame_dibaca"] += 1
                if self.jenis == "webcam":
                    self._terbitkan(frame)
                    continue
                pts = cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0
                if pts_akhir is not None and (pts <= pts_akhir or pts - pts_akhir > 10_000):
                    if pts - pts_akhir > 10_000 or pts < pts_akhir - 1000:
                        self._epoch += 1           # lompatan waktu (stream diulang dari awal)
                        epoch, pts_ambil = self._epoch, -1e12
                    else:
                        pts = pts_akhir + 1000.0 / fps
                pts_akhir = pts
                if pts - pts_ambil < langkah * 0.98:
                    continue                       # lewati: cukup fps_ambil frame per detik
                pts_ambil = pts
                with self._cond:
                    while len(self._antri) >= MAKS_BUFFER and not stop.is_set():
                        self._cond.wait(0.5)
                    self._antri.append((epoch, pts, frame))
                    self._cond.notify_all()
            cap.release()
            if stop.is_set():
                break
            if self.jenis == "file" and not self.ulangi:
                self._status("selesai", "Video selesai diputar.")
                break
            self.info["sambung_ulang"] += 1
            self._status("terputus", f"Stream terputus. Menyambung ulang dalam {tunggu:.0f} detik ...")
            if stop.wait(tunggu):
                break
            tunggu = min(tunggu * 2, 30)

    def _penayang(self, stop: threading.Event) -> None:
        dasar = None  # (epoch, waktu_dinding, pts)
        while not stop.is_set():
            with self._cond:
                while not self._antri and not stop.is_set():
                    self._cond.wait(0.5)
                if stop.is_set():
                    break
                epoch, pts, frame = self._antri[0]
            kini = time.monotonic()
            if dasar is None or dasar[0] != epoch:
                dasar = (epoch, kini + self.tunda, pts)
            jatuh_tempo = dasar[1] + (pts - dasar[2]) / 1000.0
            if kini < jatuh_tempo:
                stop.wait(min(jatuh_tempo - kini, 0.05))
                continue
            if kini - jatuh_tempo > 2.0:
                dasar = (epoch, kini, pts)        # tertinggal (jaringan macet): mulai hitung ulang dari sini
            with self._cond:
                if self._antri:
                    self._antri.popleft()
                self._cond.notify_all()
            self._terbitkan(frame)
