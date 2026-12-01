"""Log aplikasi: tampil di terminal VS Code dan disimpan 400 baris terakhir untuk menu Sistem."""
from __future__ import annotations

import logging
import sys
import time
from collections import deque


class _Penampung(logging.Handler):
    def __init__(self, ukuran: int = 400):
        super().__init__()
        self.baris: deque = deque(maxlen=ukuran)
        self.nomor = 0

    def emit(self, record: logging.LogRecord) -> None:
        try:
            pesan = record.getMessage()
            if record.exc_info and record.levelno >= logging.ERROR:
                pesan += " | " + str(record.exc_info[1])
            self.nomor += 1
            self.baris.append({
                "n": self.nomor,
                "ts": record.created,
                "waktu": time.strftime("%H:%M:%S", time.localtime(record.created)),
                "level": record.levelname,
                "sumber": record.name.replace("lalulintas.", ""),
                "pesan": pesan,
            })
        except Exception:  # log tidak boleh mematikan aplikasi
            pass


PENAMPUNG = _Penampung()


def siapkan() -> logging.Logger:
    # Terminal Windows lama memakai cp1252: karakter non-ASCII diganti, bukan error.
    for aliran in (sys.stdout, sys.stderr):
        try:
            aliran.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    akar = logging.getLogger("lalulintas")
    if not akar.handlers:
        akar.setLevel(logging.INFO)
        konsol = logging.StreamHandler(sys.stdout)
        konsol.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S"))
        akar.addHandler(konsol)
        akar.addHandler(PENAMPUNG)
        akar.propagate = False
    return akar


def log(nama: str) -> logging.Logger:
    return logging.getLogger(f"lalulintas.{nama}")


def baris_terakhir(setelah: int = 0, batas: int = 200) -> list[dict]:
    data = [b for b in list(PENAMPUNG.baris) if b["n"] > setelah]
    return data[-batas:]
