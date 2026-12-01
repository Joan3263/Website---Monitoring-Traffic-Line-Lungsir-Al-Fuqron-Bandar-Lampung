"""Intelligent Traffic Monitoring & Analytics Dashboard
Masjid Al-Furqon, Bandar Lampung - CCTV 249 Lungsir (Taman Kota 2)

Jalankan file ini (tombol Run di VS Code, atau F5). Dashboard terbuka otomatis di browser:
    http://127.0.0.1:8008

Contoh dari terminal:
    python jalankan_dashboard.py                         # CCTV live, model YOLO26s
    python jalankan_dashboard.py --model x               # model YOLO26x (lebih akurat, lebih lambat)
    python jalankan_dashboard.py --sumber video.mp4      # uji dengan file video
    python jalankan_dashboard.py --lan                   # bisa dibuka dari HP di Wi-Fi yang sama
"""
import argparse
import os
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent
os.chdir(AKAR)
sys.path.insert(0, str(AKAR))

import pemasang  # noqa: E402

pemasang.pastikan()


def main() -> None:
    p = argparse.ArgumentParser(description="Dashboard pemantauan lalu lintas berbasis YOLO26-seg.")
    p.add_argument("--model", help="nama file .pt di folder models/, atau 's' / 'x' untuk YOLO26s / YOLO26x")
    p.add_argument("--sumber", help="URL stream (m3u8/rtsp), path file video, atau nomor webcam (0)")
    p.add_argument("--imgsz", type=int, help="ukuran input model, mis. 640 / 960 / 1280")
    p.add_argument("--port", type=int, help="port server (bawaan 8008)")
    p.add_argument("--lan", action="store_true", help="izinkan dibuka dari perangkat lain di jaringan yang sama")
    p.add_argument("--tanpa-browser", action="store_true", help="jangan buka browser otomatis")
    a = p.parse_args()

    ubah: dict = {}
    if a.model:
        pilihan = {"s": "model-train-traffic-line-yolo26s.pt", "x": "traffic-masjid-al-fuqron-bandar-lampung.pt"}
        ubah.setdefault("model", {})["aktif"] = pilihan.get(a.model.lower(), a.model)
    if a.imgsz:
        ubah.setdefault("model", {})["imgsz"] = a.imgsz
    if a.sumber:
        from lalulintas.sumber import jenis_dari_alamat
        ubah["sumber"] = {"alamat": a.sumber, "jenis": jenis_dari_alamat(a.sumber)}
    if a.port:
        ubah.setdefault("server", {})["port"] = a.port
    if a.lan:
        ubah.setdefault("server", {})["lan"] = True
    if a.tanpa_browser:
        ubah.setdefault("server", {})["buka_browser"] = False

    from lalulintas.aplikasi import Aplikasi
    Aplikasi(ubah).jalankan()


if __name__ == "__main__":
    main()
