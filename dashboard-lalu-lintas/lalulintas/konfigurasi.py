"""Pengaturan aplikasi: nilai bawaan, validasi, dan penyimpanan ke pengaturan.json."""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
DATA = AKAR / "data"
MODELS = AKAR / "models"
WEB = AKAR / "web"
BERKAS_PENGATURAN = AKAR / "pengaturan.json"

URL_CCTV = "https://seribuwajah.bandarlampungkota.go.id/cctv_249/index.m3u8"

# Warna tiap kelas: dipakai sama persis di video (OpenCV) dan di dashboard (CSS/grafik).
WARNA_KELAS = {
    "manusia": "#E879F9",
    "motor": "#FFB020",
    "sepeda": "#9BE15D",
    "mobil": "#38D9F5",
    "truck": "#FF7A45",
    "bus": "#7C8CFF",
}
WARNA_CADANGAN = ["#F472B6", "#34D399", "#FBBF24", "#60A5FA", "#F87171", "#A78BFA", "#2DD4BF", "#FB923C"]

# Kelas yang BUKAN kendaraan (dihitung terpisah sebagai pejalan kaki).
KELAS_ORANG = {"manusia", "person", "orang", "pejalan", "pedestrian"}
# Kendaraan roda dua: orang yang menempel pada kotak ini dianggap pengendara, bukan pejalan kaki.
KELAS_RODA_DUA = {"motor", "sepeda", "motorcycle", "bicycle", "motorbike"}

TINGKAT = ["Lancar", "Ramai lancar", "Padat", "Macet"]
IMGSZ_PILIHAN = [480, 640, 768, 960, 1024, 1280]

BAWAAN: dict = {
    "lokasi": "Masjid Al-Furqon, Bandar Lampung",
    "kamera": "CCTV 249 · Lungsir (Taman Kota 2)",
    "sumber": {
        "jenis": "url",              # url | file | webcam
        "alamat": URL_CCTV,
        "ulangi_file": True,
        "fps_ambil": 12.5,           # frame per detik yang diambil dari stream (sisanya dilewati)
        "tunda_detik": 1.5,          # buffer tayang agar video HLS mulus
    },
    "model": {
        "aktif": "model-train-traffic-line-yolo26s.pt",
        "imgsz": 960,
        "conf": 0.30,
        "iou": 0.60,
        "max_det": 300,
        "perangkat": "auto",         # auto | cpu | cuda:0
        "pelacak": "bytetrack",      # bytetrack | botsort
        "fps_maks": 10,
        "kelas_aktif": None,         # None = semua kelas model
        "half": False,
    },
    "geometri": {
        # Koordinat dinormalisasi 0..1 terhadap lebar/tinggi frame.
        "garis": [
            {
                "nama": "Garis 1",
                "titik": [[0.690, 0.548], [0.792, 0.802]],
                "arah_a": "Menuju kanan-atas",
                "arah_b": "Menuju kiri-bawah",
            }
        ],
        "area": [[0.000, 0.620], [0.270, 0.515], [0.520, 0.468], [0.712, 0.560],
                 [0.860, 0.505], [0.950, 0.560], [0.620, 1.000], [0.000, 1.000]],
    },
    "kepadatan": {
        "ambang_okupansi": [12.0, 25.0, 40.0],   # % luas area tertutup kendaraan: Ramai lancar, Padat, Macet
        "gerak_lambat": 0.35,                    # indeks gerak di bawah ini = antrean (naik satu tingkat)
        "diam_parkir_detik": 120,                # diam lebih lama dari ini = parkir, tidak dihitung kepadatan
        "jendela_detik": 30,                     # perataan okupansi
    },
    "tampilan": {"kotak": True, "label": True, "mask": True, "jejak": True, "geometri": True, "conf": False},
    "data": {"simpan_potongan": True, "hari_kejadian": 90, "hari_potongan": 7},
    "server": {"port": 8008, "lan": False, "buka_browser": True},
}


def _gabung(dasar: dict, tambahan: dict) -> dict:
    for k, v in (tambahan or {}).items():
        if isinstance(v, dict) and isinstance(dasar.get(k), dict):
            _gabung(dasar[k], v)
        else:
            dasar[k] = v
    return dasar


def _angka(x, bawah, atas, cadangan):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return cadangan
    if x != x:  # NaN
        return cadangan
    return max(bawah, min(atas, x))


def _titik(daftar, minimal):
    out = []
    for p in daftar or []:
        try:
            out.append([round(_angka(p[0], 0, 1, 0), 4), round(_angka(p[1], 0, 1, 0), 4)])
        except (TypeError, IndexError):
            continue
    return out if len(out) >= minimal else None


def bersihkan(d: dict) -> dict:
    """Validasi seluruh pengaturan: nilai di luar batas dikembalikan ke rentang aman."""
    b = BAWAAN
    d["lokasi"] = str(d.get("lokasi") or b["lokasi"])[:80]
    d["kamera"] = str(d.get("kamera") or b["kamera"])[:80]

    s = d["sumber"]
    if s.get("jenis") not in ("url", "file", "webcam"):
        s["jenis"] = "url"
    s["alamat"] = str(s.get("alamat") or b["sumber"]["alamat"]).strip()
    s["ulangi_file"] = bool(s.get("ulangi_file", True))
    s["fps_ambil"] = _angka(s.get("fps_ambil"), 2, 30, 12.5)
    s["tunda_detik"] = _angka(s.get("tunda_detik"), 0.2, 10, 1.5)

    m = d["model"]
    m["aktif"] = Path(str(m.get("aktif") or b["model"]["aktif"])).name
    imgsz = int(_angka(m.get("imgsz"), 320, 1920, 960))
    m["imgsz"] = max(320, (imgsz // 32) * 32)
    m["conf"] = round(_angka(m.get("conf"), 0.05, 0.95, 0.30), 2)
    m["iou"] = round(_angka(m.get("iou"), 0.1, 0.95, 0.60), 2)
    m["max_det"] = int(_angka(m.get("max_det"), 10, 3000, 300))
    if m.get("perangkat") not in ("auto", "cpu") and not str(m.get("perangkat", "")).startswith("cuda"):
        m["perangkat"] = "auto"
    if m.get("pelacak") not in ("bytetrack", "botsort"):
        m["pelacak"] = "bytetrack"
    m["fps_maks"] = _angka(m.get("fps_maks"), 1, 30, 10)
    ka = m.get("kelas_aktif")
    m["kelas_aktif"] = None if ka is None else sorted({int(k) for k in ka if str(k).lstrip("-").isdigit() and int(k) >= 0})
    m["half"] = bool(m.get("half", False))

    g = d["geometri"]
    garis = []
    for i, ln in enumerate(g.get("garis") or []):
        t = _titik(ln.get("titik"), 2)
        if not t:
            continue
        garis.append({
            "nama": str(ln.get("nama") or f"Garis {i + 1}")[:40],
            "titik": t[:2],
            "arah_a": str(ln.get("arah_a") or "Arah A")[:40],
            "arah_b": str(ln.get("arah_b") or "Arah B")[:40],
        })
    g["garis"] = garis[:4]
    g["area"] = _titik(g.get("area"), 3) or copy.deepcopy(b["geometri"]["area"])

    k = d["kepadatan"]
    amb = k.get("ambang_okupansi") or b["kepadatan"]["ambang_okupansi"]
    try:
        amb = sorted(_angka(x, 0.5, 95, 10) for x in list(amb)[:3])
        while len(amb) < 3:
            amb.append(amb[-1] + 10 if amb else 10)
    except TypeError:
        amb = list(b["kepadatan"]["ambang_okupansi"])
    k["ambang_okupansi"] = [round(x, 1) for x in amb]
    k["gerak_lambat"] = round(_angka(k.get("gerak_lambat"), 0, 5, 0.35), 2)
    k["diam_parkir_detik"] = int(_angka(k.get("diam_parkir_detik"), 10, 3600, 120))
    k["jendela_detik"] = int(_angka(k.get("jendela_detik"), 5, 300, 30))

    t = d["tampilan"]
    for kunci in b["tampilan"]:
        t[kunci] = bool(t.get(kunci, b["tampilan"][kunci]))

    dd = d["data"]
    dd["simpan_potongan"] = bool(dd.get("simpan_potongan", True))
    dd["hari_kejadian"] = int(_angka(dd.get("hari_kejadian"), 1, 3650, 90))
    dd["hari_potongan"] = int(_angka(dd.get("hari_potongan"), 1, 365, 7))

    sv = d["server"]
    sv["port"] = int(_angka(sv.get("port"), 1024, 65535, 8008))
    sv["lan"] = bool(sv.get("lan", False))
    sv["buka_browser"] = bool(sv.get("buka_browser", True))
    return d


class Konfigurasi:
    """Pengaturan yang aman dibaca dari banyak thread. Setiap perubahan langsung disimpan."""

    def __init__(self, berkas: Path = BERKAS_PENGATURAN):
        self.berkas = Path(berkas)
        self._kunci = threading.RLock()
        self.versi = 0  # naik setiap ada perubahan (dipakai mesin untuk menghitung ulang geometri)
        data = copy.deepcopy(BAWAAN)
        if self.berkas.exists():
            try:
                _gabung(data, json.loads(self.berkas.read_text(encoding="utf-8")))
            except (OSError, ValueError) as e:
                print(f"[pengaturan] {self.berkas.name} rusak ({e}); memakai nilai bawaan.")
        self._data = bersihkan(data)

    def salinan(self) -> dict:
        with self._kunci:
            return copy.deepcopy(self._data)

    def ambil(self, bagian: str, kunci: str | None = None, cadangan=None):
        with self._kunci:
            nilai = self._data.get(bagian, cadangan)
            if kunci is not None:
                nilai = nilai.get(kunci, cadangan) if isinstance(nilai, dict) else cadangan
            return copy.deepcopy(nilai)

    def perbarui(self, tambahan: dict, simpan: bool = True) -> set[str]:
        """Gabungkan perubahan, validasi, simpan. Mengembalikan nama bagian yang berubah."""
        with self._kunci:
            lama = copy.deepcopy(self._data)
            baru = copy.deepcopy(self._data)
            for k, v in (tambahan or {}).items():
                if k not in BAWAAN:
                    continue
                if isinstance(v, dict) and isinstance(baru.get(k), dict):
                    if k == "geometri":
                        baru[k].update(v)  # daftar titik diganti utuh, bukan digabung
                    else:
                        _gabung(baru[k], v)
                else:
                    baru[k] = v
            baru = bersihkan(baru)
            berubah = {k for k in baru if baru[k] != lama.get(k)}
            if berubah:
                self._data = baru
                self.versi += 1
                if simpan:
                    self.simpan()
            return berubah

    def simpan(self) -> None:
        with self._kunci:
            tmp = self.berkas.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.berkas)


def warna_kelas(nama: str, indeks: int = 0) -> str:
    return WARNA_KELAS.get(str(nama).lower(), WARNA_CADANGAN[indeks % len(WARNA_CADANGAN)])


def hex_ke_bgr(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)
