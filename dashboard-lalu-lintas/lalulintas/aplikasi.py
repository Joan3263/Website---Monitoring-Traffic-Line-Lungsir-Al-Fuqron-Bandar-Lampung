"""Merangkai semua bagian: pengaturan, sumber video, mesin deteksi, pencatat, dan server."""
from __future__ import annotations

import shutil
import socket
import threading
import time
import webbrowser
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import NAMA_APLIKASI, VERSI, analitik, catatan, info_model
from . import konfigurasi as K
from .mesin import Mesin
from .pencatat import Pencatat
from .penyimpanan import Penyimpanan
from .server import ServerDashboard
from .sumber import SumberVideo, jenis_dari_alamat

LOG = catatan.log("aplikasi")


def zona_waktu() -> str:
    jam = round(datetime.now().astimezone().utcoffset().total_seconds() / 3600, 1)
    return {7.0: "WIB", 8.0: "WITA", 9.0: "WIT"}.get(jam, f"UTC{'+' if jam >= 0 else ''}{jam:g}")


def ip_lan() -> list[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # tidak mengirim apa pun, hanya memilih antarmuka jaringan
            return [s.getsockname()[0]]
    except OSError:
        return []


class Aplikasi:
    def __init__(self, ubah: dict | None = None):
        catatan.siapkan()
        K.DATA.mkdir(parents=True, exist_ok=True)
        self.cfg = K.Konfigurasi()
        if ubah:
            self.cfg.perbarui(ubah, simpan=False)
        self.db = Penyimpanan(K.DATA / "lalulintas.db")
        self.sumber = SumberVideo()
        self.mesin = Mesin(self.cfg, self.sumber, K.DATA)
        self.pencatat = Pencatat(self.cfg, self.db, self.sumber, self.mesin)
        self.mulai_ts = time.time()
        self.berhenti_event = threading.Event()
        self.alamat_akses: list[str] = []
        self._cache_hari = (0.0, None)
        self._cache_ukuran = (0.0, 0.0)
        self._server = None

    # ------------------------------------------------------------- siklus hidup
    def mulai_sumber(self) -> None:
        s = self.cfg.ambil("sumber")
        alamat = s["alamat"]
        jenis = s["jenis"] if s["jenis"] != "url" else jenis_dari_alamat(alamat)
        if jenis == "file" and not Path(alamat).is_absolute():
            alamat = str((K.AKAR / alamat).resolve())
        self.sumber.mulai(alamat, jenis, s["ulangi_file"], s["fps_ambil"], s["tunda_detik"])

    def jalankan(self) -> None:
        sv = self.cfg.ambil("server")
        host = "0.0.0.0" if sv["lan"] else "127.0.0.1"
        for port in range(sv["port"], sv["port"] + 12):
            try:
                self._server = ServerDashboard((host, port), self)
                break
            except OSError:
                continue
        if self._server is None:
            raise SystemExit(f"Port {sv['port']}-{sv['port'] + 11} sedang dipakai. Tutup aplikasi lain atau ganti port.")
        port = self._server.server_address[1]
        url = f"http://127.0.0.1:{port}"
        self.alamat_akses = [url] + ([f"http://{ip}:{port}" for ip in ip_lan()] if sv["lan"] else [])

        self.mulai_sumber()
        self.mesin.mulai(Counter(self.db.hitung_hari_ini()))
        self.pencatat.mulai()

        garis = "=" * 74
        print(f"\n{garis}\n  {NAMA_APLIKASI}  v{VERSI}\n  {self.cfg.ambil('lokasi')}  |  {self.cfg.ambil('kamera')}\n"
              f"\n  Dashboard  : {url}")
        for a in self.alamat_akses[1:]:
            print(f"  Jaringan   : {a}   (HP/laptop lain di Wi-Fi yang sama)")
        print(f"  Data       : {K.DATA}\n  Berhenti   : tekan Ctrl+C di terminal ini\n{garis}\n", flush=True)
        if sv["buka_browser"]:
            threading.Timer(1.2, lambda: webbrowser.open(url)).start()
        try:
            self._server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            print("\nMenghentikan dashboard ...", flush=True)
        finally:
            self.berhenti()

    def berhenti(self) -> None:
        self.berhenti_event.set()
        if self._server is not None:
            try:
                self._server.server_close()
            except OSError:
                pass
        for langkah in (self.pencatat.berhenti, self.mesin.berhenti, self.sumber.berhenti, self.db.tutup):
            try:
                langkah()
            except Exception:
                LOG.exception("Galat saat menghentikan")
        LOG.info("Dashboard berhenti. Data tersimpan di %s", K.DATA)

    # ------------------------------------------------------------- dipakai server
    def status(self) -> dict:
        kini = time.time()
        if kini - self._cache_hari[0] > 2 or self._cache_hari[1] is None:
            self._cache_hari = (kini, analitik.status_hari_ini(self.db))
        m = self.mesin.ringkas()
        m.pop("kelas", None)
        sampel = [s for s in list(self.pencatat.realtime)[-300:] if s.get("valid")]
        return {
            "waktu": kini, "zona": zona_waktu(), "lokasi": self.cfg.ambil("lokasi"), "kamera": self.cfg.ambil("kamera"),
            "sumber": self.sumber.ringkas(), "mesin": m, "kini": self.mesin.kini, "hari_ini": self._cache_hari[1],
            "rekam": self.mesin.status_rekam(), "tingkat_nama": K.TINGKAT,
            "peringatan_id": (self.pencatat.peringatan[-1].get("id") or 0) if self.pencatat.peringatan else 0,
            "detik_valid_5m": len(sampel), "uptime": round(kini - self.mulai_ts),
        }

    def ukuran_data_mb(self) -> float:
        """Ukuran folder data (bisa berisi puluhan ribu potongan), dihitung paling sering tiap 60 detik."""
        kini = time.time()
        if kini - self._cache_ukuran[0] > 60:
            from .sistem import ukuran_folder_mb
            self._cache_ukuran = (kini, ukuran_folder_mb(K.DATA))
        return self._cache_ukuran[1]

    def info_pengaturan(self) -> dict:
        model = info_model.daftar_model(K.MODELS, K.DATA / "cache_model.json")
        aktif = self.cfg.ambil("model", "aktif")
        kelas = list(self.mesin.names.values()) or next((m.get("kelas") for m in model if m["file"] == aktif), []) or []
        return {
            "pengaturan": self.cfg.salinan(), "model": model, "kelas_model": kelas,
            "warna_kelas": {k: K.warna_kelas(k, i) for i, k in enumerate(kelas)},
            "imgsz_pilihan": K.IMGSZ_PILIHAN, "tingkat": K.TINGKAT, "url_cctv_bawaan": K.URL_CCTV,
            "frame": {"lebar": self.sumber.info["lebar"], "tinggi": self.sumber.info["tinggi"]},
            "alamat": self.alamat_akses, "folder_data": str(K.DATA), "folder_model": str(K.MODELS),
        }

    def terapkan_pengaturan(self, perubahan: dict) -> dict:
        lama = self.cfg.salinan()
        berubah = self.cfg.perbarui(perubahan)
        baru = self.cfg.salinan()
        if "sumber" in berubah:
            self.mulai_sumber()
        if "model" in berubah:
            kunci_muat = ("aktif", "perangkat", "pelacak", "half")
            if any(lama["model"][k] != baru["model"][k] for k in kunci_muat):
                self.mesin.muat_ulang_model()
        if berubah:
            LOG.info("Pengaturan diubah: %s", ", ".join(sorted(berubah)))
        return {"ok": True, "berubah": sorted(berubah), "pengaturan": baru, "perlu_restart": "server" in berubah}

    def hapus_semua_data(self) -> None:
        self.db.hapus_semua()
        shutil.rmtree(K.DATA / "potongan", ignore_errors=True)
        self.mesin.hitung_hari = Counter()
        self.mesin.reset_peta()
        self.pencatat.peringatan.clear()
        LOG.warning("Semua data riwayat dihapus dari dashboard.")
