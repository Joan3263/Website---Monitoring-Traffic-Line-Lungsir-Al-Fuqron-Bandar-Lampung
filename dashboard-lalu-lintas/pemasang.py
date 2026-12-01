"""Memasang paket Python yang belum ada, supaya folder ini bisa langsung di-Run di komputer baru.

Dipanggil otomatis oleh jalankan_dashboard.py. Hanya memakai pustaka bawaan Python.
"""
import importlib
import importlib.util
import site
import subprocess
import sys

# modul yang di-import -> nama paket pip
PAKET = {
    "ultralytics": "ultralytics>=8.4.0",
    "cv2": "opencv-python",
    "numpy": "numpy",
    "lap": "lap>=0.5.12",      # dibutuhkan pelacak ByteTrack (tracking ID kendaraan)
    "psutil": "psutil",
}


def _ada(modul: str) -> bool:
    if modul in sys.modules:
        return True
    try:
        return importlib.util.find_spec(modul) is not None
    except (ImportError, ValueError):
        return False


def _kurang(paket: dict) -> list:
    return [pip for modul, pip in paket.items() if not _ada(modul)]


def _pip(argumen: list) -> int:
    return subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *argumen])


def pastikan(paket: dict = PAKET) -> None:
    if sys.version_info < (3, 9):
        sys.exit(f"[setup] Python {sys.version.split()[0]} terlalu lama. Pasang Python 3.10 - 3.13 dari python.org.")
    kurang = _kurang(paket)
    if not kurang:
        return
    print("=" * 74)
    print("[setup] Pertama kali dijalankan: memasang " + " ".join(kurang))
    print("[setup] Butuh internet. Bila PyTorch belum ada, unduhan bisa beberapa ratus MB (5-15 menit).")
    print("=" * 74, flush=True)
    if importlib.util.find_spec("pip") is None:
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"])
    if _pip(kurang) != 0:
        print("[setup] Gagal, mencoba lagi dengan --user ...", flush=True)
        if _pip(["--user", *kurang]) != 0:
            sys.exit("[setup] Paket gagal dipasang. Periksa koneksi internet, lalu jalankan di terminal VS Code:\n"
                     f'    "{sys.executable}" -m pip install -r requirements.txt')
        site.addsitedir(site.getusersitepackages())
    importlib.invalidate_caches()
    if _kurang(paket):
        sys.exit("[setup] Paket sudah dipasang tetapi belum terbaca. Jalankan ulang program sekali lagi.")
    print("[setup] Selesai memasang paket. Melanjutkan ...", flush=True)


if __name__ == "__main__":
    pastikan()
    print("[setup] Semua paket sudah ada:", ", ".join(PAKET.values()))
