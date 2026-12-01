"""Uji kecepatan model di laptop ini: berapa FPS YOLO26s / YOLO26x pada beberapa ukuran input.

Mengambil beberapa frame dari CCTV (atau file video / gambar), lalu menjalankan setiap model .pt
di folder models/ pada imgsz 640, 960, dan 1280. Hasilnya membantu memilih pengaturan di menu 08.

    python uji_kecepatan.py                          # frame dari CCTV 249
    python uji_kecepatan.py --sumber video.mp4       # frame dari file video
    python uji_kecepatan.py --imgsz 640 960          # ukuran tertentu saja
"""
import argparse
import os
import sys
import time
from pathlib import Path

AKAR = Path(__file__).resolve().parent
os.chdir(AKAR)
sys.path.insert(0, str(AKAR))

import pemasang  # noqa: E402

pemasang.pastikan()

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from lalulintas.konfigurasi import MODELS, URL_CCTV  # noqa: E402
from lalulintas.sumber import _buka_capture, jenis_dari_alamat  # noqa: E402


def ambil_frame(sumber: str, n: int) -> list:
    if Path(sumber).suffix.lower() in (".jpg", ".jpeg", ".png"):
        img = cv2.imread(sumber)
        return [img] * n if img is not None else []
    cap = _buka_capture(sumber, jenis_dari_alamat(sumber))
    frame = []
    t0 = time.time()
    while len(frame) < n and time.time() - t0 < 40:
        ok, f = cap.read()
        if not ok:
            break
        frame.append(f)
        for _ in range(4):        # lewati beberapa frame supaya isinya bervariasi
            cap.grab()
    cap.release()
    return frame


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sumber", default=URL_CCTV)
    p.add_argument("--imgsz", type=int, nargs="+", default=[640, 960, 1280])
    p.add_argument("--frame", type=int, default=12, help="jumlah frame uji per kombinasi")
    a = p.parse_args()

    import torch
    from ultralytics import YOLO, __version__ as versi_ul
    perangkat = "cuda:0" if torch.cuda.is_available() else "cpu"
    print(f"Python {sys.version.split()[0]} · PyTorch {torch.__version__} · Ultralytics {versi_ul} · perangkat {perangkat}"
          f"{' (' + torch.cuda.get_device_name(0) + ')' if perangkat != 'cpu' else ''}")
    print(f"Mengambil {a.frame} frame dari {a.sumber} ...")
    frame = ambil_frame(a.sumber, a.frame)
    if not frame:
        sys.exit("Tidak ada frame yang terbaca. Periksa koneksi internet / alamat sumber.")
    print(f"Frame {frame[0].shape[1]}x{frame[0].shape[0]} siap.\n")
    print(f"{'Model':<46}{'imgsz':>7}{'ms/frame':>11}{'FPS':>8}{'objek':>8}")
    print("-" * 80)
    for berkas in sorted(MODELS.glob("*.pt")):
        model = YOLO(str(berkas))
        for sz in a.imgsz:
            model.predict(frame[0], imgsz=sz, device=perangkat, verbose=False)   # pemanasan
            waktu, jumlah = [], []
            for f in frame:
                t0 = time.perf_counter()
                r = model.predict(f, imgsz=sz, device=perangkat, verbose=False, conf=0.3)[0]
                waktu.append(time.perf_counter() - t0)
                jumlah.append(len(r.boxes) if r.boxes is not None else 0)
            ms = 1000 * float(np.median(waktu))
            print(f"{berkas.name[:45]:<46}{sz:>7}{ms:>11.0f}{1000 / ms:>8.1f}{np.mean(jumlah):>8.1f}")
        del model
    print("\nTips: untuk hitung garis yang andal usahakan FPS >= 4. Pilih model & imgsz di menu 08 dashboard.")


if __name__ == "__main__":
    main()
