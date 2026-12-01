"""Informasi perangkat & proses untuk menu System & Model Settings."""
from __future__ import annotations

import os
import platform
import shutil
import sys
import time
from importlib import metadata

try:
    import psutil
except ImportError:  # psutil dipasang bersama ultralytics; tetap aman bila tidak ada
    psutil = None

_STATIS: dict | None = None


def _versi(paket: str) -> str | None:
    try:
        return metadata.version(paket)
    except metadata.PackageNotFoundError:
        return None


def _nama_cpu() -> str:
    if os.name == "nt":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for baris in f:
                if baris.startswith("model name"):
                    return baris.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def statis() -> dict:
    global _STATIS
    if _STATIS is None:
        gpu, cuda = None, False
        try:
            import torch
            cuda = bool(torch.cuda.is_available())
            if cuda:
                gpu = torch.cuda.get_device_name(0)
        except Exception:
            pass
        _STATIS = {
            "os": f"{platform.system()} {platform.release()}",
            "python": platform.python_version(),
            "cpu": _nama_cpu(),
            "inti": os.cpu_count(),
            "inti_fisik": psutil.cpu_count(logical=False) if psutil else None,
            "ram_gb": round(psutil.virtual_memory().total / 2**30, 1) if psutil else None,
            "cuda": cuda,
            "gpu": gpu,
            "paket": {p: _versi(p) for p in ("ultralytics", "torch", "torchvision", "opencv-python", "numpy", "lap", "psutil")},
            "exe": sys.executable,
        }
    return _STATIS


def dinamis(folder_data, mulai: float) -> dict:
    out = {"uptime_detik": round(time.time() - mulai)}
    if psutil:
        p = psutil.Process()
        vm = psutil.virtual_memory()
        out.update({
            "cpu_persen": psutil.cpu_percent(interval=None),
            "ram_persen": vm.percent,
            "ram_dipakai_gb": round((vm.total - vm.available) / 2**30, 1),
            "proses_mb": round(p.memory_info().rss / 2**20),
            "thread": p.num_threads(),
        })
    try:
        du = shutil.disk_usage(folder_data)
        out["disk_bebas_gb"] = round(du.free / 2**30, 1)
    except OSError:
        pass
    return out


def ukuran_folder_mb(folder) -> float:
    total = 0
    try:
        for root, _dirs, files in os.walk(folder):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    except OSError:
        pass
    return round(total / 1e6, 1)
