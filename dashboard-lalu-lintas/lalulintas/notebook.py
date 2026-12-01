"""Deteksi lalu lintas langsung dari notebook (Google Colab / Jupyter), tanpa server web.

Video beranotasi, angka, grafik, dan ekspor tampil di output sel notebook. Notebook tetap
menjadi antarmuka utama, sesuai aturan Colab versi gratis (tidak membuka web UI terpisah).

    from lalulintas import notebook as nb
    nb.mulai("s")        # YOLO26s; "x" untuk YOLO26x
    nb.tampil_live()     # video + angka; tombol Stop sel hanya menghentikan tampilan
    nb.grafik("hari_ini")
    nb.ekspor("hari_ini")
    nb.berhenti()
"""
from __future__ import annotations

import html
import logging
import shutil
import sqlite3
import threading
import time
from collections import Counter
from pathlib import Path

from . import analitik, catatan
from . import konfigurasi as K
from .aplikasi import Aplikasi, zona_waktu
from .penyimpanan import Penyimpanan
from .sumber import jenis_dari_alamat, uji_sumber

MODEL_S = "model-train-traffic-line-yolo26s.pt"
MODEL_X = "traffic-masjid-al-fuqron-bandar-lampung.pt"
WARNA_TINGKAT = ["#2fd27a", "#f2c230", "#ff8a3d", "#ff4a4a"]
BERKAS_CADANGAN = ("lalulintas.db", "pengaturan.json", "peta_lintasan.npy")

_app: Aplikasi | None = None
_baca: tuple | None = None          # (db, cfg) untuk grafik/ekspor saat mesin tidak berjalan
_cadangan = {"folder": None, "menit": 10, "stop": threading.Event(), "terakhir": None}


# ------------------------------------------------------------------ siklus hidup
def _gpu() -> str | None:
    try:
        import torch
        return torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        return None


def _senyapkan_konsol() -> None:
    """Teks yang dicetak thread latar masuk ke output sel mana pun yang sedang jalan (di Colab terlihat
    sebagai banjir baris di sel live). Konsol cukup WARNING ke atas untuk log sendiri, dan ERROR untuk
    Ultralytics: versi terbarunya dipasang tiap sesi Colab dan bisa membawa peringatan usang per frame."""
    for h in logging.getLogger("lalulintas").handlers:
        if isinstance(h, logging.StreamHandler):
            h.setLevel(logging.WARNING)
    logging.getLogger("ultralytics").setLevel(logging.ERROR)


def mulai(model: str = "s", imgsz: int | None = None, conf: float | None = None, sumber: str | None = None) -> Aplikasi:
    """Jalankan sumber video, mesin deteksi, dan pencatat di thread latar."""
    global _app, _baca
    if _app is not None:
        berhenti()
    if _baca is not None:
        _baca[0].tutup()
        _baca = None
    nama = {"s": MODEL_S, "x": MODEL_X}.get(str(model).lower(), str(model))
    if not (K.MODELS / nama).exists():
        raise FileNotFoundError(f"Model {nama} belum ada di {K.MODELS}. Jalankan dulu sel 'Siapkan model'.")
    gpu = _gpu()
    m = {"aktif": nama, "half": bool(gpu), "imgsz": imgsz or (1280 if gpu else 640)}
    if gpu:
        m["fps_maks"] = 12.5
    if conf:
        m["conf"] = conf
    ubah: dict = {"model": m, "server": {"buka_browser": False}}
    if sumber:
        ubah["sumber"] = {"alamat": sumber, "jenis": jenis_dari_alamat(sumber)}
    app = Aplikasi(ubah)
    _senyapkan_konsol()
    app.mulai_sumber()
    app.mesin.mulai(Counter(app.db.hitung_hari_ini()))
    app.pencatat.mulai()
    _app = app
    print(f"Deteksi berjalan di latar: {nama} · imgsz {m['imgsz']} · {gpu or 'CPU (tanpa GPU, akan lambat)'}")
    print(f"Sumber: {app.cfg.ambil('sumber', 'alamat')}")
    return app


def tunggu_siap(batas: float = 240) -> bool:
    """Tunggu sampai model termuat dan frame pertama dari CCTV diterima."""
    app = _perlu()
    t0, pesan_lama = time.time(), None
    while time.time() - t0 < batas:
        so, me = app.sumber.ringkas(), app.mesin.ringkas()
        pesan = f"Sumber: {so['status']} ({so['pesan'] or '-'})  |  Model: {me['status']} ({me['pesan'] or '-'})"
        if pesan != pesan_lama:
            print(pesan, flush=True)
            pesan_lama = pesan
        if me["status"] == "galat":
            print("Model gagal dimuat. Lihat nb.log() untuk detail.")
            return False
        if so["status"] == "online" and me["status"] == "berjalan" and me["frame"] > 0:
            time.sleep(4)   # FPS di detik pertama masih rendah (pemanasan GPU & buffer video)
            me = app.mesin.ringkas()
            print(f"Siap: {me['model']} di {me['perangkat']}, {me['fps']} fps ({me['ms']} ms/frame).")
            return True
        time.sleep(1)
    print("Belum siap setelah menunggu. Video mungkin belum masuk; cek nb.uji_cctv() dan nb.log().")
    return False


def berhenti() -> None:
    global _app
    if _app is None:
        print("Deteksi tidak sedang berjalan.")
        return
    _cadangan["stop"].set()
    _app.mesin.simpan_peta()
    _app.berhenti()
    _app = None
    if _cadangan["folder"]:
        cadangkan(_cadangan["folder"], diam=True)
    print("Deteksi dihentikan. Data tersimpan di", K.DATA)


def _perlu() -> Aplikasi:
    if _app is None:
        raise RuntimeError("Deteksi belum berjalan. Jalankan dulu sel 'Mulai deteksi'.")
    return _app


def _db_cfg():
    """db & cfg dari mesin yang berjalan; kalau mesin mati, buka database untuk dibaca saja."""
    global _baca
    if _app is not None:
        return _app.db, _app.cfg
    if _baca is None:
        K.DATA.mkdir(parents=True, exist_ok=True)
        _baca = (Penyimpanan(K.DATA / "lalulintas.db"), K.Konfigurasi())
    return _baca


def atur(perubahan: dict) -> None:
    """Ubah pengaturan saat berjalan, mis. atur({"model": {"conf": 0.35}}) atau geometri garis/area."""
    hasil = _perlu().terapkan_pengaturan(perubahan)
    print("Berubah:", ", ".join(hasil["berubah"]) or "tidak ada")


def jeda(aktif: bool = True) -> None:
    _perlu().mesin.atur_jeda(aktif)
    print("Deteksi dijeda." if aktif else "Deteksi dilanjutkan.")


def uji_cctv(alamat: str | None = None) -> dict:
    alamat = alamat or K.Konfigurasi().ambil("sumber", "alamat")
    print("Menguji", alamat, "...", flush=True)
    h = uji_sumber(alamat)
    if h.get("ok"):
        print(f"Berhasil: video {h.get('lebar')}x{h.get('tinggi')} @ {h.get('fps') or '?'} fps.")
    else:
        print("Gagal:", h.get("pesan"))
    return h


def log(n: int = 30) -> None:
    for b in catatan.baris_terakhir(0, n):
        print(f"{b['waktu']}  {b['level']:<7} {b['sumber']}: {b['pesan']}")


# ------------------------------------------------------------------ tampilan live
def _chip(teks: str, warna: str) -> str:
    return (f'<span style="display:inline-block;margin:2px 6px 2px 0;padding:2px 8px;border-radius:10px;'
            f'background:{warna}22;border:1px solid {warna};color:#e8e6df">{html.escape(teks)}</span>')


def _kpi(label: str, nilai: str, warna: str = "#f5c400") -> str:
    return (f'<div style="flex:1;min-width:120px;padding:8px 12px;background:#20242a;border-radius:8px">'
            f'<div style="font-size:11px;color:#9aa1ab;text-transform:uppercase;letter-spacing:.04em">{label}</div>'
            f'<div style="font-size:22px;font-weight:700;color:{warna}">{nilai}</div></div>')


def _panel(st: dict, cfg: K.Konfigurasi, peringatan: list) -> str:
    so, me, kini, hari = st["sumber"], st["mesin"], st.get("kini") or {}, st.get("hari_ini") or {}
    lbl = analitik.label_arah(cfg)
    valid = kini.get("valid")
    tk = kini.get("tingkat") if valid else None
    nama_tk = K.TINGKAT[tk] if tk is not None else "–"
    warna_tk = WARNA_TINGKAT[tk] if tk is not None else "#9aa1ab"
    jam = time.strftime("%H:%M:%S")
    kepala = (f'<div style="color:#9aa1ab;font-size:12px;margin-bottom:6px">{html.escape(st["lokasi"])} · '
              f'{html.escape(st["kamera"])} · {jam} {st["zona"]} &nbsp;|&nbsp; Sumber: <b style="color:#e8e6df">{so["status"]}</b>'
              f' · Mesin: <b style="color:#e8e6df">{me["status"]}</b> · {html.escape(str(me["model"]))} di {html.escape(str(me["perangkat"] or "-"))}'
              f' · {me["fps"]} fps · {me["ms"]} ms/frame</div>')
    kpi = "".join([
        _kpi("Kendaraan hari ini", f'{hari.get("total", 0):,}'.replace(",", ".")),
        _kpi("Di area sekarang", str(kini.get("area", "–")) if valid else "–", "#e8e6df"),
        _kpi("Okupansi 30 dtk", f'{kini.get("okupansi_rata", 0):.1f}%' if valid else "–", "#e8e6df"),
        _kpi("Tingkat", nama_tk, warna_tk),
        _kpi("Pejalan kaki", f'{hari.get("orang", 0):,}'.replace(",", "."), "#e8e6df"),
    ])
    per_kelas = sorted((hari.get("per_kelas") or {}).items(), key=lambda x: -x[1])
    kelas = "".join(_chip(f"{k}: {v}", K.warna_kelas(k, i)) for i, (k, v) in enumerate(per_kelas)) or "belum ada"
    arah = "".join(_chip(f"{lbl.get(k, k)}: {v}", "#9aa1ab") for k, v in sorted((hari.get("per_arah") or {}).items())) or "belum ada"
    pr = "".join(f'<div style="color:{ {"bahaya": "#ff6b6b", "peringatan": "#f5c400"}.get(p.get("tingkat"), "#9aa1ab") }">'
                 f'{html.escape(str(p.get("waktu", ""))[11:16])} · {html.escape(str(p.get("pesan", "")))}</div>' for p in peringatan)
    pesan = "" if so["status"] == "online" else f'<div style="color:#f5c400;margin-top:6px">{html.escape(so["pesan"] or "")}</div>'
    return (f'<div style="font-family:Bahnschrift,Segoe UI,Arial,sans-serif;background:#16191d;color:#e8e6df;'
            f'padding:12px 14px;border-radius:10px;max-width:960px;box-sizing:border-box;margin-top:6px">{kepala}'
            f'<div style="display:flex;gap:8px;flex-wrap:wrap">{kpi}</div>'
            f'<div style="margin-top:8px;font-size:13px"><b>Per jenis:</b> {kelas}</div>'
            f'<div style="margin-top:4px;font-size:13px"><b>Per arah:</b> {arah}</div>'
            f'<div style="margin-top:6px;font-size:12px">{pr}</div>{pesan}</div>')


def tampil_live(menit: float | None = None, fps: float = 5, lebar: int = 960) -> None:
    """Video beranotasi + angka di output sel. Tekan Stop sel untuk berhenti melihat; deteksi tetap jalan."""
    from IPython.display import HTML, Image, display
    app = _perlu()
    h_video = display(HTML('<div style="color:#9aa1ab">Menunggu video dari CCTV ...</div>'), display_id=True)
    h_panel = display(HTML(""), display_id=True)
    fid, t_panel = 0, 0.0
    akhir = time.time() + menit * 60 if menit else None
    jeda_frame = 1.0 / max(0.5, fps)
    try:
        while akhir is None or time.time() < akhir:
            t0 = time.time()
            baru, jpg = app.mesin.tunggu_jpeg(fid, 2.0)
            if jpg is not None and baru != fid:
                fid = baru
                h_video.update(Image(data=jpg, format="jpeg", width=lebar))
            if time.time() - t_panel >= 1.0:
                h_panel.update(HTML(_panel(app.status(), app.cfg, list(app.pencatat.peringatan)[-3:][::-1])))
                t_panel = time.time()
            time.sleep(max(0.0, jeda_frame - (time.time() - t0)))
    except KeyboardInterrupt:
        pass
    print("Tampilan live berhenti. Deteksi tetap berjalan di latar; jalankan sel ini lagi untuk melihat video.")


def snapshot(lebar: int = 960) -> Path | None:
    """Simpan frame beranotasi sekarang ke data/snapshot/ dan tampilkan di output sel."""
    from IPython.display import Image, display
    berkas = _perlu().mesin.simpan_snapshot()
    if not berkas:
        print("Snapshot gagal: belum ada frame.")
        return None
    jalur = K.DATA / berkas
    display(Image(filename=str(jalur), width=lebar))
    print("Snapshot disimpan:", jalur)
    return jalur


# ------------------------------------------------------------------ geometri
def pratinjau_geometri(lebar: int = 960) -> None:
    """Frame asli + kisi 0..1 + garis & area sekarang, untuk membaca koordinat saat mengatur ulang."""
    import cv2
    import numpy as np
    from IPython.display import Image, display
    app = _perlu()
    frame = app.sumber.frame_terakhir()
    if frame is None:
        print("Belum ada frame dari CCTV.")
        return
    img = frame.copy()
    h, w = img.shape[:2]
    for i in range(1, 10):
        x, y = int(w * i / 10), int(h * i / 10)
        cv2.line(img, (x, 0), (x, h), (90, 90, 90), 1)
        cv2.line(img, (0, y), (w, y), (90, 90, 90), 1)
        cv2.putText(img, f"{i / 10:.1f}", (x + 3, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (230, 230, 230), 1, cv2.LINE_AA)
        cv2.putText(img, f"{i / 10:.1f}", (3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (230, 230, 230), 1, cv2.LINE_AA)
    geo = app.cfg.ambil("geometri")
    area = np.array([[int(px * w), int(py * h)] for px, py in geo.get("area") or []], np.int32)
    if len(area) >= 3:
        cv2.polylines(img, [area], True, (255, 255, 255), 2, cv2.LINE_AA)
    for g in geo.get("garis") or []:
        (ax, ay), (bx, by) = g["titik"]
        p1, p2 = (int(ax * w), int(ay * h)), (int(bx * w), int(by * h))
        cv2.line(img, p1, p2, (139, 79, 255), 3, cv2.LINE_AA)
        cv2.putText(img, g["nama"], (p1[0] + 6, p1[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (139, 79, 255), 2, cv2.LINE_AA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    display(Image(data=buf.tobytes(), format="jpeg", width=lebar))
    print("Garis hitung = merah muda, area pantau = putih. Koordinat sekarang (0..1 terhadap lebar/tinggi frame):")
    for g in geo.get("garis") or []:
        print(f"  {g['nama']}: titik={g['titik']}  A='{g['arah_a']}'  B='{g['arah_b']}'")
    print(f"  area={geo.get('area')}")


# ------------------------------------------------------------------ grafik & ekspor
def _sumbu_x(ax, x: list, label: list, maks: int) -> None:
    langkah = max(1, -(-len(x) // maks))
    ax.set_xticks(x[::langkah], label[::langkah])
    ax.set_xlim(-0.6, len(x) - 0.4)


def grafik(rentang: str = "hari_ini", interval: int | None = None) -> dict:
    """Grafik volume, komposisi, arah, okupansi, dan tingkat kepadatan. rentang: hari_ini | kemarin | 24j | 7h | 30h."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.ticker import MaxNLocator
    bulat = lambda: MaxNLocator(integer=True)  # noqa: E731  (jumlah kendaraan selalu bilangan bulat)
    db, cfg = _db_cfg()
    q = {"rentang": rentang}
    if interval:
        q["interval"] = str(interval)
    d = analitik.analitik(db, cfg, q)
    rk, seri, iv = d["ringkas"], d["seri"], d["rentang"]["interval"]
    lbl = d["label_arah"]

    print(f"Periode {d['rentang']['dari']} s.d. {d['rentang']['sampai']} (interval {iv} menit), data terekam {rk['jam_data']} jam")
    print(f"Total kendaraan: {rk['total']}  |  rata-rata per jam: {rk['per_jam'] or '–'}  |  pejalan kaki: {rk['orang']}")
    if rk["dominan"]:
        print(f"Jenis dominan: {rk['dominan']['kelas']} ({rk['dominan']['persen']}%)")
    if rk["jam_sibuk"]:
        print("Jam tersibuk: " + ", ".join(f"{j['tanggal']} {j['jam']} ({j['per_jam']}/jam)" for j in rk["jam_sibuk"]))
    if not rk["total"] and not rk["jam_data"]:
        print("Belum ada data pada periode ini.")
        return d

    label = seri["label"]
    tampil = [s[11:16] if iv < 1440 else s[5:10] for s in label]
    x = list(range(len(label)))
    kelas = list(seri["per_kelas"])
    warna = {k: K.warna_kelas(k, i) for i, k in enumerate(kelas)}
    fig = plt.figure(figsize=(13, 10), constrained_layout=True)
    gs = fig.add_gridspec(3, 2)
    ax = fig.add_subplot(gs[0, :])
    bawah = [0] * len(x)
    for k in kelas:
        v = [n or 0 for n in seri["per_kelas"][k]]
        ax.bar(x, v, bottom=bawah, color=warna[k], label=k, width=0.85)
        bawah = [a + b for a, b in zip(bawah, v)]
    _sumbu_x(ax, x, tampil, 16)
    ax.set_title(f"Volume kendaraan per {iv} menit")
    ax.yaxis.set_major_locator(bulat())
    if kelas:
        ax.legend(ncol=len(kelas), fontsize=9, loc="upper left")
    ax.grid(axis="y", alpha=0.3)

    ax = fig.add_subplot(gs[1, 0])
    pk = sorted(rk["per_kelas"].items(), key=lambda t: t[1])
    if pk:
        ax.barh([k for k, _ in pk], [v for _, v in pk], color=[warna.get(k, "#888") for k, _ in pk], height=0.6)
        for i, (_, v) in enumerate(pk):
            ax.text(v, i, f" {v} ({100 * v / max(1, rk['total']):.0f}%)", va="center", fontsize=9)
    ax.set_title("Komposisi jenis kendaraan")
    ax.xaxis.set_major_locator(bulat())
    ax.margins(x=0.2)
    ax.grid(axis="x", alpha=0.3)

    ax = fig.add_subplot(gs[1, 1])
    pa = sorted(rk["per_arah"].items())
    if pa:
        ax.barh([lbl.get(k, k) for k, _ in pa], [v for _, v in pa], color="#7C8CFF", height=0.6)
        for i, (_, v) in enumerate(pa):
            ax.text(v, i, f" {v}", va="center", fontsize=9)
    ax.set_title("Kendaraan per arah")
    ax.xaxis.set_major_locator(bulat())
    ax.margins(x=0.2)
    ax.grid(axis="x", alpha=0.3)

    ax = fig.add_subplot(gs[2, 0])
    ok = [o if o is not None else float("nan") for o in seri["okupansi"]]
    ax.plot(x, ok, color="#38D9F5", lw=1.8, marker="o", ms=3)
    for L, ambang in enumerate(cfg.ambil("kepadatan", "ambang_okupansi")):
        ax.axhline(ambang, color=WARNA_TINGKAT[L + 1], ls="--", lw=1.4)
    _sumbu_x(ax, x, tampil, 7)
    ax.set_title("Okupansi area (%) dan ambang tingkat")
    ax.set_ylim(0, max([45] + [o for o in ok if o == o]) * 1.05)
    ax.legend(handles=[Patch(color=WARNA_TINGKAT[L + 1], label=K.TINGKAT[L + 1]) for L in range(3)], fontsize=8)
    ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[2, 1])
    det = rk["tingkat_detik"]
    tot = max(1, sum(det))
    ax.bar(K.TINGKAT, [v / 60 for v in det], color=WARNA_TINGKAT)
    for i, v in enumerate(det):
        ax.text(i, v / 60, f"{100 * v / tot:.0f}%", ha="center", va="bottom", fontsize=9)
    ax.set_title("Lama tiap tingkat kepadatan (menit)")
    ax.margins(y=0.15)
    ax.grid(axis="y", alpha=0.3)
    plt.show()

    if rentang in ("7h", "30h"):
        jam = d["profil"]["jam"]
        fig, ax = plt.subplots(figsize=(13, 3.2), constrained_layout=True)
        ax.bar([j["jam"] for j in jam], [j["rata"] or 0 for j in jam], color="#f5c400")
        ax.set_xticks(range(24))
        ax.set_title("Rata-rata kendaraan per jam (profil harian)")
        ax.grid(axis="y", alpha=0.3)
        plt.show()
    return d


def ekspor(rentang: str = "hari_ini", jenis: str = "ringkasan", format: str = "xlsx",
           ke: str | None = None, unduh: bool = True) -> Path:
    """Simpan data ke Excel/CSV. jenis: ringkasan (per interval) | kejadian (per kendaraan)."""
    db, cfg = _db_cfg()
    nama, isi, _ = analitik.ekspor(db, cfg, {"rentang": rentang, "jenis": jenis, "format": format})
    folder = K.AKAR / "ekspor"
    folder.mkdir(exist_ok=True)
    berkas = folder / nama
    berkas.write_bytes(isi)
    print("Tersimpan:", berkas)
    if ke:
        Path(ke).mkdir(parents=True, exist_ok=True)
        shutil.copy2(berkas, Path(ke) / nama)
        print("Disalin ke:", Path(ke) / nama)
    if unduh:
        try:
            from google.colab import files
            files.download(str(berkas))
        except ImportError:
            pass
    return berkas


# ------------------------------------------------------------------ cadangan ke Google Drive
def cadangkan(folder: str, diam: bool = False) -> None:
    """Salin database (konsisten, lewat API backup SQLite), pengaturan, dan peta lintasan ke folder Drive."""
    tujuan = Path(folder)
    tujuan.mkdir(parents=True, exist_ok=True)
    db = K.DATA / "lalulintas.db"
    if db.exists():
        sementara = K.DATA / "cadangan_sementara.db"
        src = sqlite3.connect(db)
        dst = sqlite3.connect(sementara)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        shutil.copy2(sementara, tujuan / "lalulintas.db")   # tulis lokal dulu: SQLite di atas FUSE Drive tidak andal
        sementara.unlink(missing_ok=True)
    for nama, asal in (("pengaturan.json", K.BERKAS_PENGATURAN), ("peta_lintasan.npy", K.DATA / "peta_lintasan.npy")):
        if asal.exists():
            shutil.copy2(asal, tujuan / nama)
    _cadangan["terakhir"] = time.strftime("%H:%M:%S")
    if not diam:
        print(f"Cadangan tersimpan di {tujuan} ({_cadangan['terakhir']})")


def pulihkan(folder: str) -> bool:
    """Ambil data dari cadangan Drive. Panggil sebelum nb.mulai()."""
    if _app is not None:
        raise RuntimeError("Hentikan deteksi dulu (nb.berhenti()) sebelum memulihkan data.")
    asal = Path(folder)
    if not (asal / "lalulintas.db").exists():
        print("Belum ada cadangan di", asal, "- mulai dengan data kosong.")
        return False
    K.DATA.mkdir(parents=True, exist_ok=True)
    for nama, tujuan in (("lalulintas.db", K.DATA / "lalulintas.db"), ("pengaturan.json", K.BERKAS_PENGATURAN),
                         ("peta_lintasan.npy", K.DATA / "peta_lintasan.npy")):
        if (asal / nama).exists():
            shutil.copy2(asal / nama, tujuan)
    for sisa in ("lalulintas.db-wal", "lalulintas.db-shm"):
        (K.DATA / sisa).unlink(missing_ok=True)
    print("Data dipulihkan dari", asal)
    return True


def cadangan_otomatis(folder: str, menit: float = 10) -> None:
    """Cadangkan ke Drive tiap beberapa menit selama deteksi berjalan (runtime Colab bisa putus kapan saja)."""
    _cadangan.update(folder=folder, menit=menit)
    _cadangan["stop"].set()
    stop = threading.Event()
    _cadangan["stop"] = stop

    def kerja():
        while not stop.wait(menit * 60):
            try:
                cadangkan(folder, diam=True)
            except Exception as e:  # Drive bisa sesaat tidak tersedia
                catatan.log("notebook").warning("Cadangan otomatis gagal: %s", e)

    threading.Thread(target=kerja, name="cadangan-drive", daemon=True).start()
    print(f"Cadangan otomatis ke {folder} tiap {menit:g} menit.")


def info() -> dict:
    """Ringkasan status (dipakai bila ingin melihat angka tanpa video)."""
    st = _perlu().status()
    st["cadangan_terakhir"] = _cadangan["terakhir"]
    st["zona"] = zona_waktu()
    return st
