"""Olah data SQLite menjadi angka & deret untuk setiap menu dashboard.

Semua angka berasal dari data yang benar-benar terekam. Jam ketika aplikasi tidak berjalan
dikembalikan sebagai null (celah di grafik), bukan nol, dan rata-rata per jam dinormalkan
dengan "cakupan" (detik yang benar-benar dipantau).
"""
from __future__ import annotations

import csv
import io
import time
from collections import defaultdict
from datetime import datetime, timedelta

from . import konfigurasi as K
from .xlsx import buat_xlsx

ORANG = K.KELAS_ORANG
FMT = "%Y-%m-%d %H:%M"


def _f(x, n=2):
    return None if x is None else round(float(x), n)


# ------------------------------------------------------------------- rentang & bucket
def rentang(q: dict):
    preset = q.get("rentang") or "hari_ini"
    kini = datetime.now().replace(second=0, microsecond=0)
    hari = kini.replace(hour=0, minute=0)
    if preset == "kemarin":
        a, b = hari - timedelta(days=1), hari
    elif preset == "24j":
        a, b = kini - timedelta(hours=24), kini + timedelta(minutes=1)
    elif preset == "7h":
        a, b = hari - timedelta(days=6), hari + timedelta(days=1)
    elif preset == "30h":
        a, b = hari - timedelta(days=29), hari + timedelta(days=1)
    elif preset == "kustom":
        try:
            d1 = datetime.strptime(q.get("dari", ""), "%Y-%m-%d")
            d2 = datetime.strptime(q.get("sampai", "") or q.get("dari", ""), "%Y-%m-%d")
        except ValueError:
            d1 = d2 = hari
        if d2 < d1:
            d1, d2 = d2, d1
        a, b = d1, d2 + timedelta(days=1)
    else:
        preset = "hari_ini"
        a, b = hari, hari + timedelta(days=1)
    return a, b, preset


def pilih_interval(q: dict, a: datetime, b: datetime) -> int:
    jam = (b - a).total_seconds() / 3600
    iv = q.get("interval")
    iv = int(iv) if str(iv) in ("5", "15", "30", "60", "1440") else (15 if jam <= 26 else 60 if jam <= 24 * 8 else 1440)
    while jam * 60 / iv > 2000:
        iv = {5: 15, 15: 30, 30: 60, 60: 1440}.get(iv, 1440)
        if iv == 1440:
            break
    return iv


def kunci_bucket(menit: str, iv: int) -> str:
    if iv >= 1440:
        return menit[:10] + " 00:00"
    m = int(menit[11:13]) * 60 + int(menit[14:16])
    b = m - m % iv
    return f"{menit[:10]} {b // 60:02d}:{b % 60:02d}"


def daftar_bucket(a: datetime, b: datetime, iv: int) -> list[str]:
    if iv >= 1440:
        t, langkah = a.replace(hour=0, minute=0), timedelta(days=1)
    else:
        m = a.hour * 60 + a.minute
        t, langkah = a.replace(hour=0, minute=0) + timedelta(minutes=m - m % iv), timedelta(minutes=iv)
    out = []
    while t < b:
        out.append(t.strftime(FMT))
        t += langkah
    return out


def label_arah(cfg: K.Konfigurasi) -> dict:
    out = {}
    for g in cfg.ambil("geometri", "garis") or []:
        out[f"{g['nama']}|A"] = f"{g['nama']} · {g['arah_a']}"
        out[f"{g['nama']}|B"] = f"{g['nama']} · {g['arah_b']}"
    return out


def _filter(q: dict):
    kelas = [k for k in (q.get("kelas") or "").split(",") if k and k != "semua"]
    arah = [k for k in (q.get("arah") or "").split(",") if k and k != "semua"]
    return set(kelas) or None, set(arah) or None


def _muat(con, a: datetime, b: datetime):
    sa, sb = a.strftime(FMT), b.strftime(FMT)
    hitung = con.execute("SELECT menit, kelas, garis, arah, jumlah FROM hitung WHERE menit >= ? AND menit < ?", (sa, sb)).fetchall()
    menit = con.execute("SELECT * FROM menit WHERE menit >= ? AND menit < ?", (sa, sb)).fetchall()
    return hitung, menit


# ------------------------------------------------------------------- deret waktu
def deret(hitung, menit_rows, bucket: list[str], iv: int, kelas_f=None, arah_f=None) -> dict:
    idx = {k: i for i, k in enumerate(bucket)}
    n = len(bucket)
    total = [0] * n
    orang = [0] * n
    per_kelas: dict = defaultdict(lambda: [0] * n)
    per_arah: dict = defaultdict(lambda: [0] * n)
    detik = [0] * n
    okup = [0.0] * n
    kend = [0.0] * n
    gerak = [0.0] * n
    gerak_w = [0] * n
    lv = [[0, 0, 0, 0] for _ in range(n)]
    for r in hitung:
        i = idx.get(kunci_bucket(r["menit"], iv))
        if i is None:
            continue
        if r["kelas"].lower() in ORANG:
            orang[i] += r["jumlah"]
            continue
        if kelas_f and r["kelas"] not in kelas_f:
            continue
        ka = f"{r['garis']}|{r['arah']}"
        if arah_f and ka not in arah_f:
            continue
        total[i] += r["jumlah"]
        per_kelas[r["kelas"]][i] += r["jumlah"]
        per_arah[ka][i] += r["jumlah"]
    for r in menit_rows:
        i = idx.get(kunci_bucket(r["menit"], iv))
        if i is None:
            continue
        d = r["detik"] or 0
        detik[i] += d
        okup[i] += (r["okupansi"] or 0) * d
        kend[i] += (r["kend_rata"] or 0) * d
        if r["gerak"] is not None:
            gerak[i] += r["gerak"] * d
            gerak_w[i] += d
        for L in range(4):
            lv[i][L] += r[f"lv{L}"] or 0
    ada = [detik[i] > 0 or total[i] > 0 or orang[i] > 0 for i in range(n)]

    def kosongkan(arr):
        return [arr[i] if ada[i] else None for i in range(n)]

    return {
        "label": bucket,
        "total": kosongkan(total),
        "orang": kosongkan(orang),
        "per_kelas": {k: kosongkan(v) for k, v in sorted(per_kelas.items())},
        "per_arah": {k: kosongkan(v) for k, v in sorted(per_arah.items())},
        "okupansi": [round(okup[i] / detik[i], 2) if detik[i] else None for i in range(n)],
        "kend_rata": [round(kend[i] / detik[i], 2) if detik[i] else None for i in range(n)],
        "gerak": [round(gerak[i] / gerak_w[i], 3) if gerak_w[i] else None for i in range(n)],
        "tingkat": [max(range(4), key=lambda L: lv[i][L]) if sum(lv[i]) else None for i in range(n)],
        "cakupan": [round(min(1.0, detik[i] / (iv * 60)), 3) for i in range(n)],
    }


def _hari_ke(menit: str, cache: dict) -> int:
    d = menit[:10]
    if d not in cache:
        cache[d] = datetime.strptime(d, "%Y-%m-%d").weekday()
    return cache[d]


def profil(hitung, menit_rows, kelas_f=None, arah_f=None) -> dict:
    """Rata-rata kendaraan per jam untuk tiap jam (0-23) dan tiap hari x jam, dinormalkan cakupan."""
    cnt_j, det_j = [0] * 24, [0] * 24
    cnt_m = [[0] * 24 for _ in range(7)]
    det_m = [[0] * 24 for _ in range(7)]
    cache: dict = {}
    for r in hitung:
        if r["kelas"].lower() in ORANG or (kelas_f and r["kelas"] not in kelas_f):
            continue
        if arah_f and f"{r['garis']}|{r['arah']}" not in arah_f:
            continue
        j = int(r["menit"][11:13])
        cnt_j[j] += r["jumlah"]
        cnt_m[_hari_ke(r["menit"], cache)][j] += r["jumlah"]
    for r in menit_rows:
        j = int(r["menit"][11:13])
        det_j[j] += r["detik"] or 0
        det_m[_hari_ke(r["menit"], cache)][j] += r["detik"] or 0
    jam = [{"jam": j, "rata": round(cnt_j[j] / (det_j[j] / 3600), 1) if det_j[j] >= 600 else None,
            "cakupan_menit": round(det_j[j] / 60)} for j in range(24)]
    minggu = [[round(cnt_m[h][j] / (det_m[h][j] / 3600), 1) if det_m[h][j] >= 600 else None for j in range(24)] for h in range(7)]
    return {"jam": jam, "minggu": minggu}


def ringkasan(hitung, menit_rows, kelas_f=None, arah_f=None) -> dict:
    total = orang = 0
    per_kelas: dict = defaultdict(int)
    per_arah: dict = defaultdict(int)
    per_jamjam: dict = defaultdict(int)   # 'YYYY-MM-DD HH' -> jumlah
    det_jamjam: dict = defaultdict(int)
    for r in hitung:
        if r["kelas"].lower() in ORANG:
            orang += r["jumlah"]
            continue
        if (kelas_f and r["kelas"] not in kelas_f) or (arah_f and f"{r['garis']}|{r['arah']}" not in arah_f):
            continue
        total += r["jumlah"]
        per_kelas[r["kelas"]] += r["jumlah"]
        per_arah[f"{r['garis']}|{r['arah']}"] += r["jumlah"]
        per_jamjam[r["menit"][:13]] += r["jumlah"]
    detik = okup_w = 0
    lv = [0, 0, 0, 0]
    kend_maks = 0
    for r in menit_rows:
        d = r["detik"] or 0
        detik += d
        okup_w += (r["okupansi"] or 0) * d
        det_jamjam[r["menit"][:13]] += d
        kend_maks = max(kend_maks, r["kend_maks"] or 0)
        for L in range(4):
            lv[L] += r[f"lv{L}"] or 0
    jam_penuh = [(k, v, det_jamjam.get(k, 0)) for k, v in per_jamjam.items() if det_jamjam.get(k, 0) >= 1800]
    sibuk = sorted(jam_penuh, key=lambda x: x[1] / x[2], reverse=True)[:3]
    sepi = sorted(jam_penuh, key=lambda x: x[1] / x[2])[:1]
    dominan = max(per_kelas.items(), key=lambda x: x[1]) if per_kelas else None
    return {
        "total": total, "orang": orang, "jam_data": round(detik / 3600, 2),
        "per_jam": round(total / (detik / 3600), 1) if detik >= 600 else None,
        "per_kelas": dict(per_kelas), "per_arah": dict(per_arah),
        "okupansi": round(okup_w / detik, 2) if detik else None, "kend_maks": kend_maks,
        "tingkat_detik": lv,
        "jam_sibuk": [{"jam": k[11:13] + ":00", "tanggal": k[:10], "jumlah": v, "per_jam": round(v / (d / 3600), 1)} for k, v, d in sibuk],
        "jam_sepi": [{"jam": k[11:13] + ":00", "tanggal": k[:10], "jumlah": v, "per_jam": round(v / (d / 3600), 1)} for k, v, d in sepi],
        "dominan": {"kelas": dominan[0], "jumlah": dominan[1], "persen": round(100 * dominan[1] / total, 1)} if dominan and total else None,
    }


# ------------------------------------------------------------------- endpoint
def analitik(db, cfg, q: dict) -> dict:
    a, b, preset = rentang(q)
    iv = pilih_interval(q, a, b)
    kelas_f, arah_f = _filter(q)
    with db.baca() as con:
        hitung, menit_rows = _muat(con, a, b)
    bucket = daftar_bucket(a, b, iv)
    return {
        "rentang": {"dari": a.strftime(FMT), "sampai": b.strftime(FMT), "preset": preset, "interval": iv},
        "seri": deret(hitung, menit_rows, bucket, iv, kelas_f, arah_f),
        "profil": profil(hitung, menit_rows, kelas_f, arah_f),
        "ringkas": ringkasan(hitung, menit_rows, kelas_f, arah_f),
        "label_arah": label_arah(cfg),
    }


def overview(db, cfg, pencatat) -> dict:
    kini = datetime.now()
    hari = kini.replace(hour=0, minute=0, second=0, microsecond=0)
    kemarin = hari - timedelta(days=1)
    tiga_jam = (kini - timedelta(hours=3)).replace(second=0, microsecond=0)
    with db.baca() as con:
        h_hari = con.execute("SELECT menit, kelas, garis, arah, jumlah FROM hitung WHERE menit >= ?", (hari.strftime(FMT),)).fetchall()
        m_hari = con.execute("SELECT * FROM menit WHERE menit >= ?", (min(hari, tiga_jam).strftime(FMT),)).fetchall()
        kem = con.execute("SELECT kelas, SUM(jumlah) j FROM hitung WHERE menit >= ? AND menit < ? GROUP BY kelas",
                          (kemarin.strftime(FMT), (kemarin + (kini - hari)).strftime(FMT))).fetchall()
        h_3j = con.execute("SELECT menit, kelas, garis, arah, jumlah FROM hitung WHERE menit >= ?", (tiga_jam.strftime(FMT),)).fetchall()
        lima = con.execute("SELECT kelas, COUNT(*) n FROM kejadian WHERE ts >= ? GROUP BY kelas", (time.time() - 300,)).fetchall()
        kejadian = [dict(r) for r in con.execute(
            "SELECT id, waktu, track, kelas, garis, arah, conf, potongan FROM kejadian ORDER BY id DESC LIMIT 14").fetchall()]
    m_hari_ini = [r for r in m_hari if r["menit"] >= hari.strftime(FMT)]
    rk = ringkasan(h_hari, m_hari_ini)
    kemarin_total = sum(r["j"] for r in kem if r["kelas"].lower() not in ORANG)

    sampel = [s for s in list(pencatat.realtime)[-300:] if s.get("valid")]
    n5 = sum(r["n"] for r in lima if r["kelas"].lower() not in ORANG)
    arus = round(n5 / (len(sampel) / 60), 1) if len(sampel) >= 60 else None

    spark = deret(h_hari, m_hari_ini, daftar_bucket(hari, hari + timedelta(days=1), 30), 30)
    b3 = daftar_bucket(tiga_jam, kini + timedelta(minutes=1), 5)
    v3 = deret(h_3j, [r for r in m_hari if r["menit"] >= tiga_jam.strftime(FMT)], b3, 5)
    menit_idx = {r["menit"]: r for r in m_hari}
    b1 = daftar_bucket(tiga_jam, kini, 1)
    tingkat, okup = [], []
    for k in b1:
        r = menit_idx.get(k)
        if r is None or not r["detik"]:
            tingkat.append(None)
            okup.append(None)
        else:
            lv = [r["lv0"], r["lv1"], r["lv2"], r["lv3"]]
            tingkat.append(max(range(4), key=lambda L: lv[L]))
            okup.append(r["okupansi"])
    return {
        "hari_ini": rk, "kemarin_sd_jam_ini": kemarin_total, "arus_menit": arus,
        "arus_jam": None if arus is None else round(arus * 60),
        "spark": spark["total"], "volume_3j": v3, "tingkat_3j": {"label": b1, "tingkat": tingkat, "okupansi": okup},
        "kejadian": kejadian, "peringatan": list(pencatat.peringatan)[-8:][::-1], "label_arah": label_arah(cfg),
    }


def kendaraan(db, cfg, q: dict) -> dict:
    a, b, preset = rentang(q)
    sa, sb = a.strftime(FMT), b.strftime(FMT)
    # periode pembanding: panjang rentang yang sama tepat sebelumnya, dipotong pada jam yang sama
    # (mis. "hari ini" s.d. 10:30 dibandingkan dengan kemarin 00:00-10:30, bukan kemarin seharian)
    akhir = min(b, datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=1))
    pa_dt = a - (b - a)
    pa, pb = pa_dt.strftime(FMT), (pa_dt + (akhir - a)).strftime(FMT)
    with db.baca() as con:
        hitung, menit_rows = _muat(con, a, b)
        sebelum = {r["kelas"]: r["j"] for r in con.execute(
            "SELECT kelas, SUM(jumlah) j FROM hitung WHERE menit >= ? AND menit < ? GROUP BY kelas", (pa, pb)).fetchall()}
        det_sebelum = con.execute("SELECT SUM(detik) d FROM menit WHERE menit >= ? AND menit < ?", (pa, pb)).fetchone()["d"] or 0
        conf = {r["kelas"]: r["c"] for r in con.execute(
            "SELECT kelas, AVG(conf) c FROM kejadian WHERE waktu >= ? AND waktu < ? GROUP BY kelas", (sa, sb)).fetchall()}
        tinggal = {r["kelas"]: (r["d"], r["g"], r["n"]) for r in con.execute(
            "SELECT kelas, AVG(CASE WHEN detik_area > 0 THEN detik_area END) d, AVG(gerak) g, COUNT(*) n "
            "FROM lintasan WHERE waktu >= ? AND waktu < ? GROUP BY kelas", (sa, sb)).fetchall()}
        hadir = con.execute(
            "SELECT mk.kelas, SUM(mk.rata * m.detik) s, SUM(m.detik) d, MAX(mk.maks) mx FROM menit_kelas mk "
            "JOIN menit m ON m.menit = mk.menit WHERE mk.menit >= ? AND mk.menit < ? GROUP BY mk.kelas", (sa, sb)).fetchall()
        galeri_rows = con.execute(
            "SELECT kelas, waktu, track, garis, arah, conf, potongan FROM kejadian WHERE potongan IS NOT NULL "
            "AND waktu >= ? AND waktu < ? ORDER BY id DESC LIMIT 400", (sa, sb)).fetchall()
    det_total = sum(r["detik"] or 0 for r in menit_rows)
    hadir_map = {r["kelas"]: (r["s"] / r["d"] if r["d"] else None, r["mx"]) for r in hadir}
    rk = ringkasan(hitung, menit_rows)
    per_kelas_arah: dict = defaultdict(lambda: defaultdict(int))
    jam: dict = defaultdict(lambda: [0] * 24)
    orang_jam = [0] * 24
    for r in hitung:
        j = int(r["menit"][11:13])
        if r["kelas"].lower() in ORANG:
            orang_jam[j] += r["jumlah"]
            continue
        per_kelas_arah[r["kelas"]][f"{r['garis']}|{r['arah']}"] += r["jumlah"]
        jam[r["kelas"]][j] += r["jumlah"]
    names = set(rk["per_kelas"]) | {k for k in hadir_map if k.lower() not in ORANG} | {k for k in K.WARNA_KELAS if k not in ORANG}
    total = rk["total"]
    kelas_out = []
    for i, k in enumerate(sorted(names, key=lambda x: -rk["per_kelas"].get(x, 0))):
        jumlah = rk["per_kelas"].get(k, 0)
        lalu = sebelum.get(k)
        t = tinggal.get(k, (None, None, 0))
        h = hadir_map.get(k, (None, None))
        kelas_out.append({
            "kelas": k, "warna": K.warna_kelas(k, i), "total": jumlah,
            "persen": round(100 * jumlah / total, 1) if total else 0.0,
            "per_arah": dict(per_kelas_arah.get(k, {})),
            "sebelumnya": lalu if det_sebelum >= 600 else None,
            "conf": _f(conf.get(k), 3), "detik_area": _f(t[0], 1), "gerak": _f(t[1], 2), "jejak": t[2],
            "rata_frame": _f(h[0], 2), "maks_frame": h[1],
            "per_jam": jam.get(k, [0] * 24),
        })
    galeri: dict = defaultdict(list)
    for r in galeri_rows:
        if len(galeri[r["kelas"]]) < 12:
            galeri[r["kelas"]].append(dict(r))
    oh = hadir_map.get("manusia", (None, None))
    return {
        "rentang": {"dari": sa, "sampai": sb, "preset": preset, "pembanding": [pa, pb]},
        "jam_data": round(det_total / 3600, 2), "jam_data_sebelumnya": round(det_sebelum / 3600, 2),
        "total": total, "kelas": kelas_out, "label_arah": label_arah(cfg),
        "orang": {"lintas": rk["orang"], "rata_frame": _f(oh[0], 2), "maks_frame": oh[1], "per_jam": orang_jam},
        "galeri": galeri,
    }


def riwayat(db, cfg, q: dict) -> dict:
    a, b, preset = rentang(q)
    iv = pilih_interval(q, a, b)
    kelas_f, arah_f = _filter(q)
    with db.baca() as con:
        hitung, menit_rows = _muat(con, a, b)
    bucket = daftar_bucket(a, b, iv)
    s = deret(hitung, menit_rows, bucket, iv, kelas_f, arah_f)
    baris = []
    for i, lbl in enumerate(bucket):
        if s["total"][i] is None:
            continue
        baris.append({
            "waktu": lbl, "total": s["total"][i], "orang": s["orang"][i],
            "per_kelas": {k: v[i] for k, v in s["per_kelas"].items()},
            "per_arah": {k: v[i] for k, v in s["per_arah"].items()},
            "okupansi": s["okupansi"][i], "kend_rata": s["kend_rata"][i], "tingkat": s["tingkat"][i],
            "cakupan": s["cakupan"][i],
        })
    baris.reverse()
    if q.get("semua") == "1":
        ukuran, halaman = max(1, len(baris)), 1
    else:
        ukuran = max(10, min(500, int(q.get("ukuran") or 50)))
        halaman = max(1, int(q.get("halaman") or 1))
    return {
        "rentang": {"dari": a.strftime(FMT), "sampai": b.strftime(FMT), "preset": preset, "interval": iv},
        "seri": s, "ringkas": ringkasan(hitung, menit_rows, kelas_f, arah_f),
        "baris": baris[(halaman - 1) * ukuran: halaman * ukuran], "jumlah_baris": len(baris),
        "halaman": halaman, "ukuran": ukuran, "kelas": sorted({k for r in hitung for k in [r["kelas"]] if k.lower() not in ORANG}),
        "arah": sorted({f"{r['garis']}|{r['arah']}" for r in hitung}), "label_arah": label_arah(cfg),
    }


def daftar_kejadian(db, q: dict) -> dict:
    a, b, preset = rentang(q)
    kelas_f, arah_f = _filter(q)
    syarat, arg = ["waktu >= ?", "waktu < ?"], [a.strftime("%Y-%m-%d %H:%M:%S"), b.strftime("%Y-%m-%d %H:%M:%S")]
    if kelas_f:
        syarat.append(f"kelas IN ({','.join('?' * len(kelas_f))})")
        arg += list(kelas_f)
    if arah_f:
        syarat.append(f"(garis || '|' || arah) IN ({','.join('?' * len(arah_f))})")
        arg += list(arah_f)
    ukuran = max(10, min(500, int(q.get("ukuran") or 50)))
    halaman = max(1, int(q.get("halaman") or 1))
    where = " AND ".join(syarat)
    with db.baca() as con:
        n = con.execute(f"SELECT COUNT(*) FROM kejadian WHERE {where}", arg).fetchone()[0]
        rows = [dict(r) for r in con.execute(
            f"SELECT id, waktu, track, kelas, garis, arah, conf, potongan, model FROM kejadian WHERE {where} "
            "ORDER BY id DESC LIMIT ? OFFSET ?", arg + [ukuran, (halaman - 1) * ukuran]).fetchall()]
    return {"rentang": {"dari": a.strftime(FMT), "sampai": b.strftime(FMT), "preset": preset},
            "baris": rows, "jumlah_baris": n, "halaman": halaman, "ukuran": ukuran}


def semua_kejadian(db, q: dict, batas: int = 200_000) -> list[dict]:
    a, b, _ = rentang(q)
    kelas_f, arah_f = _filter(q)
    with db.baca() as con:
        rows = con.execute("SELECT id, waktu, track, kelas, garis, arah, conf, model FROM kejadian "
                           "WHERE waktu >= ? AND waktu < ? ORDER BY id LIMIT ?",
                           (a.strftime("%Y-%m-%d %H:%M:%S"), b.strftime("%Y-%m-%d %H:%M:%S"), batas)).fetchall()
    return [dict(r) for r in rows if (not kelas_f or r["kelas"] in kelas_f) and
            (not arah_f or f"{r['garis']}|{r['arah']}" in arah_f)]


def status_hari_ini(db) -> dict:
    hari = datetime.now().strftime("%Y-%m-%d 00:00")
    with db.baca() as con:
        rows = con.execute("SELECT kelas, garis, arah, SUM(jumlah) j FROM hitung WHERE menit >= ? GROUP BY kelas, garis, arah",
                           (hari,)).fetchall()
    total = orang = 0
    per_kelas: dict = defaultdict(int)
    per_arah: dict = defaultdict(int)
    for r in rows:
        if r["kelas"].lower() in ORANG:
            orang += r["j"]
            continue
        total += r["j"]
        per_kelas[r["kelas"]] += r["j"]
        per_arah[f"{r['garis']}|{r['arah']}"] += r["j"]
    return {"total": total, "orang": orang, "per_kelas": dict(per_kelas), "per_arah": dict(per_arah)}


def ekspor(db, cfg, q: dict) -> tuple[str, bytes, str]:
    """Isi berkas ekspor (xlsx/csv) untuk menu 07 dan notebook: (nama berkas, isi, tipe MIME)."""
    jenis = "kejadian" if q.get("jenis") == "kejadian" else "ringkasan"
    fmt = "csv" if q.get("format") == "csv" else "xlsx"
    a, b, _ = rentang(q)
    lbl = label_arah(cfg)
    if jenis == "kejadian":
        rows = semua_kejadian(db, q)
        header = ["ID", "Waktu", "Track ID", "Kelas", "Garis", "Arah", "Keterangan arah", "Confidence", "Model"]
        data = [[r["id"], r["waktu"], r["track"], r["kelas"], r["garis"], r["arah"],
                 lbl.get(f"{r['garis']}|{r['arah']}", ""), r["conf"], r["model"]] for r in rows]
        lebar = [8, 20, 10, 12, 12, 7, 34, 11, 40]
    else:
        semua = riwayat(db, cfg, dict(q, semua="1"))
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
        info = [["Lokasi", cfg.ambil("lokasi")], ["Kamera", cfg.ambil("kamera")],
                ["Periode", f"{a:%Y-%m-%d %H:%M} s.d. {b:%Y-%m-%d %H:%M}"], ["Jenis data", jenis],
                ["Dibuat", time.strftime("%Y-%m-%d %H:%M:%S")], ["Jumlah baris", len(data)]]
        isi = buat_xlsx([{"nama": "Data", "header": header, "baris": data, "lebar": lebar},
                         {"nama": "Info", "header": ["Keterangan", "Nilai"], "baris": info, "lebar": [16, 60]}])
        tipe = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return nama, isi, tipe
