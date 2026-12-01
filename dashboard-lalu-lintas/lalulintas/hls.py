"""Pembaca HLS (.m3u8) sendiri untuk stream CCTV yang memakai proteksi hotlink.

Server CCTV Seribu Wajah Bandar Lampung menolak permintaan tanpa header Referer dari
situsnya (balasan 403 "Hotlinking / pengambilan stream dari luar dilarang"). OpenCV/FFmpeg
bawaan tidak selalu mengirim Referer, jadi stream ditolak. Modul ini mengunduh playlist dan
tiap segmen .ts sendiri memakai urllib dengan header seperti browser (User-Agent + Referer),
lalu menguraikan tiap segmen menjadi frame dengan OpenCV dari berkas sementara. Jadi urusan
jaringan sepenuhnya kita kendalikan; OpenCV hanya memecah berkas lokal.
"""
from __future__ import annotations

import os
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

import cv2

from .catatan import log

LOG = log("hls")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def url_hls(alamat: str) -> bool:
    """True bila alamat tampak seperti playlist HLS (.m3u8)."""
    try:
        p = urlsplit(str(alamat))
    except ValueError:
        return False
    if p.scheme not in ("http", "https"):
        return False
    return p.path.lower().split("?")[0].endswith(".m3u8") or ".m3u8" in str(alamat).lower()


def _header(url: str) -> dict:
    u = urlsplit(url)
    return {"User-Agent": UA, "Accept": "*/*", "Connection": "keep-alive",
            "Referer": f"{u.scheme}://{u.netloc}/"}


def ambil(url: str, batas: float = 15.0) -> bytes:
    with urlopen(Request(url, headers=_header(url)), timeout=batas) as r:
        return r.read()


def ambil_teks(url: str, batas: float = 15.0) -> str:
    return ambil(url, batas).decode("utf-8", "replace")


def pilih_media(master_url: str, batas: float = 15.0) -> str:
    """Bila playlist adalah master (berisi beberapa kualitas), ambil varian pertama. Jika bukan, kembalikan apa adanya."""
    teks = ambil_teks(master_url, batas)
    if "#EXT-X-STREAM-INF" not in teks:
        return master_url
    for baris in teks.splitlines():
        b = baris.strip()
        if b and not b.startswith("#"):
            return urljoin(master_url, b)
    return master_url


def parse_media(teks: str, base_url: str):
    """Kembalikan (urutan_segmen_pertama, [(durasi, url_absolut), ...]) dari playlist media."""
    seq = 0
    segmen = []
    durasi = 4.0
    for baris in teks.splitlines():
        b = baris.strip()
        if b.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                seq = int(b.split(":", 1)[1])
            except ValueError:
                pass
        elif b.startswith("#EXTINF:"):
            try:
                durasi = float(b.split(":", 1)[1].split(",")[0])
            except ValueError:
                durasi = 4.0
        elif b and not b.startswith("#"):
            segmen.append((durasi, urljoin(base_url, b)))
            durasi = 4.0
    return seq, segmen


def buka_segmen(data: bytes, tmp_path: str):
    """Tulis byte segmen ke berkas sementara, buka dengan OpenCV. Kembalikan (fps, generator_frame)."""
    with open(tmp_path, "wb") as f:
        f.write(data)
    cap = cv2.VideoCapture(tmp_path, cv2.CAP_FFMPEG)
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not (1 <= fps <= 120):
        fps = 25.0

    def frame_demi_frame():
        try:
            while True:
                ok, fr = cap.read()
                if not ok or fr is None:
                    break
                yield fr
        finally:
            cap.release()

    return fps, frame_demi_frame()


def uji(alamat: str, batas: float = 25.0) -> dict:
    """Uji koneksi HLS: resolusi playlist, unduh 1 segmen, urai 1 frame."""
    t0 = time.time()
    tmp = os.path.join(tempfile.gettempdir(), "itma_uji_hls.ts")
    try:
        media = pilih_media(alamat, batas / 2)
        seq, segmen = parse_media(ambil_teks(media, batas / 2), media)
        if not segmen:
            return {"ok": False, "pesan": "Playlist terbaca, tetapi tidak ada segmen video di dalamnya."}
        data = ambil(segmen[-1][1], batas / 2)
        fps, frames = buka_segmen(data, tmp)
        fr0 = next(frames, None)
        n = (1 if fr0 is not None else 0) + sum(1 for _ in frames)
        if fr0 is None:
            return {"ok": False, "pesan": "Segmen terunduh, tetapi tidak bisa diurai (codec tidak didukung OpenCV)."}
        h, w = fr0.shape[:2]
        return {"ok": True, "lebar": int(w), "tinggi": int(h), "fps": round(fps, 2), "detik": round(time.time() - t0, 1),
                "pesan": f"Berhasil: {w}x{h} @ {fps:.0f} fps, {n} frame/segmen, dalam {time.time() - t0:.1f} detik."}
    except HTTPError as e:
        if e.code == 403:
            return {"ok": False, "pesan": "Ditolak server CCTV (403, proteksi hotlink). Header Referer sudah dikirim — "
                                          "kemungkinan kebijakan server berubah, atau akses dibatasi ke jaringan tertentu."}
        return {"ok": False, "pesan": f"Server menolak (HTTP {e.code} {e.reason})."}
    except URLError as e:
        return {"ok": False, "pesan": f"Tidak bisa terhubung ke server: {getattr(e, 'reason', e)}. Periksa internet dan alamatnya."}
    except Exception as e:
        return {"ok": False, "pesan": f"Gagal membuka stream: {e}"}
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
