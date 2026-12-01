"""Membaca metadata checkpoint YOLO (.pt) tanpa memuat model ke memori.

File .pt Ultralytics adalah arsip zip berisi pickle. Pickle dibaca dengan pembaca terbatas:
semua kelas diganti objek kosong dan tensor tidak dimuat, sehingga cepat (< 1 detik untuk 140 MB)
dan tidak menjalankan kode apa pun dari file.
"""
from __future__ import annotations

import builtins
import collections
import json
import pickle
import zipfile
from pathlib import Path

_BUILTIN_AMAN = {"set", "frozenset", "list", "dict", "tuple", "int", "float", "str", "bytes",
                 "bytearray", "complex", "bool", "slice", "range"}


class _Kosong:
    def __init__(self, *a, **k):
        pass

    def __setstate__(self, state):
        self.__dict__["_isi"] = state

    def __call__(self, *a, **k):
        return _Kosong()


def _tensor(*a, **k):
    return None


class _Pembaca(pickle.Unpickler):
    def find_class(self, modul, nama):
        if modul == "collections" and nama == "OrderedDict":
            return collections.OrderedDict
        if modul in ("builtins", "__builtin__") and nama in _BUILTIN_AMAN:
            return getattr(builtins, nama)
        if modul == "torch._utils" and nama.startswith("_rebuild"):
            return _tensor
        if modul == "torch" and nama == "Size":
            return tuple
        return type(nama, (_Kosong,), {})

    def persistent_load(self, pid):
        return None


def _bersih(x):
    """Ubah nilai hasil pickle menjadi tipe JSON (objek asing -> None)."""
    if isinstance(x, (str, int, float, bool)) or x is None:
        return x
    if isinstance(x, dict):
        return {str(k): _bersih(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_bersih(v) for v in x]
    return None


def _baca_ckpt(berkas: Path) -> dict:
    with zipfile.ZipFile(berkas) as z:
        nama = next(n for n in z.namelist() if n.endswith("data.pkl"))
        with z.open(nama) as f:
            return _Pembaca(f).load()


def _arsitektur(yaml_file: str, task: str) -> str:
    stem = Path(yaml_file or "").stem   # yolo26s-seg
    if not stem:
        return "YOLO"
    return stem.replace("yolo", "YOLO", 1)


def baca_info(berkas: Path) -> dict:
    berkas = Path(berkas)
    info = {"file": berkas.name, "ukuran_mb": round(berkas.stat().st_size / 1e6, 1), "ok": False}
    try:
        ck = _baca_ckpt(berkas)
    except Exception as e:
        info["galat"] = f"Tidak bisa membaca checkpoint: {e}"
        return info
    model = ck.get("model") or ck.get("ema")
    isi = getattr(model, "__dict__", {}).get("_isi") or {}
    if not isinstance(isi, dict):
        isi = {}
    yaml = isi.get("yaml") if isinstance(isi.get("yaml"), dict) else {}
    args = ck.get("train_args") if isinstance(ck.get("train_args"), dict) else {}
    names = isi.get("names") or {}
    kelas = [str(names[k]) for k in sorted(names)] if isinstance(names, dict) else [str(n) for n in names]
    tugas = args.get("task") or ("segment" if "seg" in str(yaml.get("yaml_file", "")) else "detect")
    met = ck.get("train_metrics") if isinstance(ck.get("train_metrics"), dict) else {}
    hasil = ck.get("train_results") if isinstance(ck.get("train_results"), dict) else {}
    epoch = hasil.get("epoch") or []

    def m(k):
        v = met.get(k)
        return round(float(v), 4) if isinstance(v, (int, float)) else None

    def kurva(k, langkah):
        v = hasil.get(k) or []
        return [round(float(x), 4) if isinstance(x, (int, float)) else None for x in v[::langkah]]

    langkah = max(1, len(epoch) // 100)
    data = str(args.get("data") or "")
    dataset = Path(data).parent.name if data.endswith(".yaml") else data
    if dataset and len(dataset) > 9 and dataset[-9] == "-":
        dataset = dataset[:-9]          # buang akhiran id acak dari Ultralytics Platform
    info.update({
        "ok": True,
        "arsitektur": _arsitektur(yaml.get("yaml_file", ""), tugas),
        "skala": yaml.get("scale"),
        "tugas": tugas,
        "kelas": kelas,
        "imgsz_latih": args.get("imgsz"),
        "epoch_rencana": args.get("epochs"),
        "epoch_selesai": len(epoch) if epoch else None,
        "batch": args.get("batch"),
        "optimizer": args.get("optimizer"),
        "lr0": args.get("lr0"),
        "patience": args.get("patience"),
        "dataset": dataset,
        "tanggal": str(ck.get("date") or "")[:19],
        "versi_ultralytics": ck.get("version"),
        "lisensi": str(ck.get("license") or "").split(" (")[0] or None,
        "metrik": {
            "kotak": {"precision": m("metrics/precision(B)"), "recall": m("metrics/recall(B)"),
                      "map50": m("metrics/mAP50(B)"), "map50_95": m("metrics/mAP50-95(B)")},
            "mask": {"precision": m("metrics/precision(M)"), "recall": m("metrics/recall(M)"),
                     "map50": m("metrics/mAP50(M)"), "map50_95": m("metrics/mAP50-95(M)")},
        },
        "kurva": {
            "epoch": [int(e) for e in epoch[::langkah]] if epoch else [],
            "map50_kotak": kurva("metrics/mAP50(B)", langkah),
            "map50_mask": kurva("metrics/mAP50(M)", langkah),
            "map50_95_kotak": kurva("metrics/mAP50-95(B)", langkah),
        },
    })
    return _bersih(info)


def daftar_model(folder: Path, cache_berkas: Path) -> list[dict]:
    """Info semua .pt di folder models/, disimpan sementara di data/ agar tidak dibaca ulang tiap kali."""
    try:
        cache = json.loads(cache_berkas.read_text(encoding="utf-8")) if cache_berkas.exists() else {}
    except (OSError, ValueError):
        cache = {}
    hasil, baru = [], {}
    for p in sorted(Path(folder).glob("*.pt")):
        st = p.stat()
        kunci = f"{p.name}|{st.st_size}|{int(st.st_mtime)}"
        info = cache.get(kunci) or baca_info(p)
        baru[kunci] = info
        hasil.append(info)
    if baru != cache:
        try:
            cache_berkas.parent.mkdir(parents=True, exist_ok=True)
            cache_berkas.write_text(json.dumps(baru, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return hasil
