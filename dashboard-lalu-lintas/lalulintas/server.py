"""Server HTTP lokal (pustaka bawaan Python): halaman dashboard, API JSON, video MJPEG, ekspor data."""
from __future__ import annotations

import csv
import io
import json
import mimetypes
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import analitik, catatan, info_model, sistem
from . import konfigurasi as K
from .catatan import log
from .sumber import jenis_dari_alamat, uji_sumber
from .xlsx import buat_xlsx

LOG = log("server")

# Windows kadang mendaftarkan .js sebagai text/plain di registry -> modul JS ditolak browser.
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml", ".json": "application/json", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".mp4": "video/mp4", ".webm": "video/webm", ".ico": "image/x-icon", ".woff2": "font/woff2"}


def _mime(p: Path) -> str:
    return MIME.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"


class ServerDashboard(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False   # di Windows, reuse membuat dua server bisa memakai port yang sama

    def __init__(self, alamat, app):
        self.app = app
        super().__init__(alamat, Penangan)


class Penangan(BaseHTTPRequestHandler):
    server_version = "ITMA-Dashboard/1.0"
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):  # cukup log galat, bukan setiap permintaan
        pass

    @property
    def app(self):
        return self.server.app

    # ------------------------------------------------------------- dasar
    def do_GET(self):
        self._layani("GET")

    def do_POST(self):
        self._layani("POST")

    def _layani(self, metode: str) -> None:
        url = urlparse(self.path)
        jalur = unquote(url.path)
        q = {k: v[-1] for k, v in parse_qs(url.query).items()}
        try:
            fungsi = RUTE.get((metode, jalur))
            if fungsi:
                fungsi(self, q)
            elif metode == "GET" and jalur.startswith("/berkas/"):
                self._berkas_data(jalur[len("/berkas/"):])
            elif metode == "GET":
                self._statis(jalur)
            else:
                self._json({"galat": "Alamat tidak ditemukan"}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            LOG.exception("Galat melayani %s %s", metode, jalur)
            try:
                self._json({"galat": str(e)}, 500)
            except OSError:
                pass

    def _kirim(self, status: int, isi: bytes, tipe: str, header: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (header or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(isi)

    def _json(self, data, status: int = 200) -> None:
        isi = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
        self._kirim(status, isi, "application/json; charset=utf-8")

    def _badan(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        data = json.loads(self.rfile.read(min(n, 2_000_000)).decode("utf-8") or "{}")
        return data if isinstance(data, dict) else {}

    def _statis(self, jalur: str) -> None:
        if jalur in ("/", "/index.html"):
            p = K.WEB / "index.html"
        elif jalur == "/laporan":
            p = K.WEB / "laporan.html"
        elif jalur == "/favicon.ico":
            p = K.WEB / "img" / "favicon.svg"
        else:
            p = (K.WEB / jalur.lstrip("/")).resolve()
            if not p.is_relative_to(K.WEB.resolve()):
                self._json({"galat": "Ditolak"}, 403)
                return
        if not p.is_file():
            self._kirim(404, b"Tidak ditemukan", "text/plain; charset=utf-8")
            return
        self._kirim(200, p.read_bytes(), _mime(p), {"Cache-Control": "no-cache"})

    def _berkas_data(self, rel: str) -> None:
        akar = K.DATA.resolve()
        p = (akar / rel).resolve()
        if not p.is_relative_to(akar) or len(p.parts) <= len(akar.parts) + 1 or \
                p.parts[len(akar.parts)] not in ("snapshot", "rekaman", "potongan") or not p.is_file():
            self._kirim(404, b"Tidak ditemukan", "text/plain; charset=utf-8")
            return
        ukuran = p.stat().st_size
        rentang = self.headers.get("Range")
        unduh = {"Content-Disposition": f'attachment; filename="{p.name}"'} if "unduh" in self.path else {}
        if rentang and rentang.startswith("bytes="):
            a, _, b = rentang[6:].partition("-")
            awal = int(a) if a else max(0, ukuran - int(b or 0))
            akhir = min(int(b), ukuran - 1) if (a and b) else ukuran - 1
            with p.open("rb") as f:
                f.seek(awal)
                isi = f.read(akhir - awal + 1)
            self._kirim(206, isi, _mime(p), {"Content-Range": f"bytes {awal}-{akhir}/{ukuran}", "Accept-Ranges": "bytes", **unduh})
            return
        self._kirim(200, p.read_bytes(), _mime(p), {"Accept-Ranges": "bytes", **unduh})

    # ------------------------------------------------------------- video
    def _mjpeg(self, q) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=bingkai")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        terakhir, t_kirim = 0, 0.0
        stop = self.app.berhenti_event
        while not stop.is_set():
            fid, jpg = self.app.mesin.tunggu_jpeg(terakhir, 2.0)
            if jpg is None:
                continue
            if fid == terakhir and time.time() - t_kirim < 2.0:
                continue
            terakhir, t_kirim = fid, time.time()
            self.wfile.write(b"--bingkai\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n")
            self.wfile.write(jpg)
            self.wfile.write(b"\r\n")
            self.wfile.flush()

    def _frame(self, q) -> None:
        if q.get("jenis") == "asli":
            jpg = self.app.mesin.jpeg_asli()
        else:
            _, jpg = self.app.mesin.tunggu_jpeg(0, 0.1)
        if not jpg:
            self._json({"galat": "Belum ada frame dari CCTV."}, 503)
            return
        self._kirim(200, jpg, "image/jpeg")

    def _peta(self, q) -> None:
        jpg = self.app.mesin.jpeg_peta()
        if not jpg:
            self._json({"galat": "Peta belum tersedia."}, 503)
            return
        self._kirim(200, jpg, "image/jpeg")

    # ------------------------------------------------------------- API
    def _status(self, q) -> None:
        self._json(self.app.status())

    def _realtime(self, q) -> None:
        detik = max(10, min(900, int(q.get("detik") or 300)))
        self._json(list(self.app.pencatat.realtime)[-detik:])

    def _overview(self, q) -> None:
        self._json(analitik.overview(self.app.db, self.app.cfg, self.app.pencatat))

    def _analitik(self, q) -> None:
        self._json(analitik.analitik(self.app.db, self.app.cfg, q))

    def _kendaraan(self, q) -> None:
        self._json(analitik.kendaraan(self.app.db, self.app.cfg, q))

    def _riwayat(self, q) -> None:
        self._json(analitik.riwayat(self.app.db, self.app.cfg, q))

    def _kejadian(self, q) -> None:
        self._json(analitik.daftar_kejadian(self.app.db, q))

    def _ekspor(self, q) -> None:
        jenis = "kejadian" if q.get("jenis") == "kejadian" else "ringkasan"
        fmt = "csv" if q.get("format") == "csv" else "xlsx"
        a, b, _ = analitik.rentang(q)
        lbl = analitik.label_arah(self.app.cfg)
        if jenis == "kejadian":
            rows = analitik.semua_kejadian(self.app.db, q)
            header = ["ID", "Waktu", "Track ID", "Kelas", "Garis", "Arah", "Keterangan arah", "Confidence", "Model"]
            data = [[r["id"], r["waktu"], r["track"], r["kelas"], r["garis"], r["arah"],
                     lbl.get(f"{r['garis']}|{r['arah']}", ""), r["conf"], r["model"]] for r in rows]
            lebar = [8, 20, 10, 12, 12, 7, 34, 11, 40]
        else:
            semua = analitik.riwayat(self.app.db, self.app.cfg, dict(q, semua="1"))
            kelas = sorted({k for r in semua["baris"] for k in r["per_kelas"]})
            arah = sorted({k for r in semua["baris"] for k in r["per_arah"]})
            header = (["Waktu mulai", "Total kendaraan"] + [f"Kelas: {k}" for k in kelas] +
                      [lbl.get(k, k.replace("|", " arah ")) for k in arah] +
                      ["Pejalan kaki melintas", "Rata-rata kendaraan di frame", "Okupansi area (%)",
                       "Tingkat dominan", "Cakupan data (%)"])
            data = []
            for r in reversed(semua["baris"]):
                tk = r["tingkat"]
                data.append([r["waktu"], r["total"]] + [r["per_kelas"].get(k, 0) for k in kelas] +
                            [r["per_arah"].get(k, 0) for k in arah] +
                            [r["orang"], r["kend_rata"], r["okupansi"], K.TINGKAT[tk] if tk is not None else "",
                             round(100 * r["cakupan"], 1)])
            lebar = [18, 15] + [12] * len(kelas) + [30] * len(arah) + [18, 24, 16, 15, 15]
        nama = f"lalulintas_{jenis}_{a:%Y%m%d}_{b:%Y%m%d}.{fmt}"
        if fmt == "csv":
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(header)
            w.writerows(data)
            isi = ("﻿" + buf.getvalue()).encode("utf-8")
            tipe = "text/csv; charset=utf-8"
        else:
            info = [["Lokasi", self.app.cfg.ambil("lokasi")], ["Kamera", self.app.cfg.ambil("kamera")],
                    ["Periode", f"{a:%Y-%m-%d %H:%M} s.d. {b:%Y-%m-%d %H:%M}"], ["Jenis data", jenis],
                    ["Dibuat", time.strftime("%Y-%m-%d %H:%M:%S")], ["Jumlah baris", len(data)]]
            isi = buat_xlsx([{"nama": "Data", "header": header, "baris": data, "lebar": lebar},
                             {"nama": "Info", "header": ["Keterangan", "Nilai"], "baris": info, "lebar": [16, 60]}])
            tipe = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        self._kirim(200, isi, tipe, {"Content-Disposition": f"attachment; filename=\"{nama}\"; filename*=UTF-8''{quote(nama)}"})

    def _pengaturan(self, q) -> None:
        self._json(self.app.info_pengaturan())

    def _simpan_pengaturan(self, q) -> None:
        self._json(self.app.terapkan_pengaturan(self._badan()))

    def _kontrol(self, q) -> None:
        d = self._badan()
        m = self.app.mesin
        hasil: dict = {"ok": True}
        if "jeda" in d:
            m.atur_jeda(bool(d["jeda"]))
        if "rekam" in d:
            hasil["rekam"] = m.rekam(bool(d["rekam"]))
        if d.get("snapshot"):
            hasil["snapshot"] = m.simpan_snapshot()
            hasil["ok"] = hasil["snapshot"] is not None
        if d.get("reset_peta"):
            m.reset_peta()
        if d.get("muat_ulang_model"):
            m.muat_ulang_model()
        if d.get("sambung_ulang"):
            self.app.mulai_sumber()
        hasil["jeda"] = m.jeda
        self._json(hasil)

    def _uji_sumber(self, q) -> None:
        d = self._badan()
        alamat = str(d.get("alamat") or "").strip()
        if not alamat:
            self._json({"ok": False, "pesan": "Alamat kosong."})
            return
        if jenis_dari_alamat(alamat) == "file" and not Path(alamat).is_absolute():
            alamat = str((K.AKAR / alamat).resolve())
        self._json(uji_sumber(alamat))

    def _sistem(self, q) -> None:
        setelah = int(q.get("log_setelah") or 0)
        self._json({
            "statis": sistem.statis(), "dinamis": sistem.dinamis(K.DATA, self.app.mulai_ts),
            "db_mb": self.app.db.ukuran_mb(), "data_mb": self.app.ukuran_data_mb(),
            "folder_data": str(K.DATA), "folder_aplikasi": str(K.AKAR),
            "sumber": self.app.sumber.ringkas(), "mesin": self.app.mesin.ringkas(),
            "log": catatan.baris_terakhir(setelah, 200), "alamat": self.app.alamat_akses,
        })

    def _berkas(self, q) -> None:
        jenis = "rekaman" if q.get("jenis") == "rekaman" else "snapshot"
        folder = K.DATA / jenis
        daftar = []
        if folder.exists():
            for p in sorted(folder.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)[:200]:
                if p.is_file() and p.suffix.lower() in (".jpg", ".mp4", ".webm") and p.stat().st_size > 0:
                    st = p.stat()
                    daftar.append({"nama": p.name, "url": f"/berkas/{jenis}/{quote(p.name)}",
                                   "ukuran_kb": round(st.st_size / 1024), "waktu": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
        self._json({"jenis": jenis, "berkas": daftar, "folder": str(folder)})

    def _hapus_data(self, q) -> None:
        d = self._badan()
        if d.get("konfirmasi") != "HAPUS":
            self._json({"ok": False, "pesan": "Ketik HAPUS untuk konfirmasi."}, 400)
            return
        self.app.hapus_semua_data()
        self._json({"ok": True})

    def _model_info(self, q) -> None:
        self._json(info_model.daftar_model(K.MODELS, K.DATA / "cache_model.json"))


RUTE = {
    ("GET", "/stream.mjpg"): Penangan._mjpeg,
    ("GET", "/api/frame.jpg"): Penangan._frame,
    ("GET", "/api/peta.jpg"): Penangan._peta,
    ("GET", "/api/status"): Penangan._status,
    ("GET", "/api/realtime"): Penangan._realtime,
    ("GET", "/api/overview"): Penangan._overview,
    ("GET", "/api/analitik"): Penangan._analitik,
    ("GET", "/api/kendaraan"): Penangan._kendaraan,
    ("GET", "/api/riwayat"): Penangan._riwayat,
    ("GET", "/api/kejadian"): Penangan._kejadian,
    ("GET", "/api/ekspor"): Penangan._ekspor,
    ("GET", "/api/pengaturan"): Penangan._pengaturan,
    ("POST", "/api/pengaturan"): Penangan._simpan_pengaturan,
    ("POST", "/api/kontrol"): Penangan._kontrol,
    ("POST", "/api/uji_sumber"): Penangan._uji_sumber,
    ("GET", "/api/sistem"): Penangan._sistem,
    ("GET", "/api/berkas"): Penangan._berkas,
    ("POST", "/api/hapus_data"): Penangan._hapus_data,
    ("GET", "/api/model"): Penangan._model_info,
}
