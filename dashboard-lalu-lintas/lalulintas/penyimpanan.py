"""Penyimpanan SQLite (data/lalulintas.db).

Tabel:
  kejadian     satu baris per kendaraan/pejalan kaki yang melintasi garis hitung
  hitung       jumlah lintasan per menit x kelas x garis x arah (disimpan permanen)
  menit        ringkasan per menit: kendaraan di frame, okupansi, indeks gerak, detik tiap tingkat
  menit_kelas  rata-rata & maksimum jumlah tiap kelas di frame per menit
  lintasan     ringkasan tiap objek terlacak (lama di area, gerak rata-rata)
  peringatan   log peringatan (stream putus, kepadatan, performa)
"""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SKEMA = """
CREATE TABLE IF NOT EXISTS kejadian (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, waktu TEXT NOT NULL, track INTEGER,
  kelas TEXT NOT NULL, garis TEXT NOT NULL, arah TEXT NOT NULL, conf REAL, potongan TEXT, model TEXT);
CREATE INDEX IF NOT EXISTS ix_kejadian_waktu ON kejadian(waktu);
CREATE INDEX IF NOT EXISTS ix_kejadian_ts ON kejadian(ts);
CREATE TABLE IF NOT EXISTS hitung (
  menit TEXT NOT NULL, kelas TEXT NOT NULL, garis TEXT NOT NULL, arah TEXT NOT NULL,
  jumlah INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (menit, kelas, garis, arah)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS menit (
  menit TEXT PRIMARY KEY, detik INTEGER NOT NULL, kend_rata REAL, kend_maks INTEGER, area_rata REAL,
  parkir_rata REAL, okupansi REAL, okupansi_maks REAL, gerak REAL, lv0 INTEGER, lv1 INTEGER, lv2 INTEGER,
  lv3 INTEGER, orang_rata REAL, orang_maks INTEGER, fps REAL, model TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS menit_kelas (
  menit TEXT NOT NULL, kelas TEXT NOT NULL, rata REAL, maks INTEGER, PRIMARY KEY (menit, kelas)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lintasan (
  id INTEGER PRIMARY KEY AUTOINCREMENT, mulai REAL, selesai REAL, waktu TEXT, kelas TEXT,
  detik_area REAL, gerak REAL, dihitung INTEGER);
CREATE INDEX IF NOT EXISTS ix_lintasan_waktu ON lintasan(waktu);
CREATE TABLE IF NOT EXISTS peringatan (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, waktu TEXT, jenis TEXT, tingkat TEXT, pesan TEXT);
CREATE TABLE IF NOT EXISTS meta (kunci TEXT PRIMARY KEY, nilai TEXT);
"""


def waktu_lokal(ts: float, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    return time.strftime(fmt, time.localtime(ts))


class Penyimpanan:
    def __init__(self, berkas: Path):
        self.berkas = Path(berkas)
        self.berkas.parent.mkdir(parents=True, exist_ok=True)
        self._kunci = threading.Lock()
        self._tulis = sqlite3.connect(str(self.berkas), check_same_thread=False, timeout=15)
        self._tulis.execute("PRAGMA journal_mode=WAL")
        self._tulis.execute("PRAGMA synchronous=NORMAL")
        self._tulis.executescript(SKEMA)
        self._tulis.commit()

    @contextmanager
    def baca(self):
        con = sqlite3.connect(str(self.berkas), timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only = ON")
        try:
            yield con
        finally:
            con.close()

    def tutup(self) -> None:
        with self._kunci:
            try:
                self._tulis.commit()
                self._tulis.close()
            except sqlite3.Error:
                pass

    # --------------------------------------------------------------- penulisan
    def simpan_kejadian(self, daftar: list[dict]) -> None:
        if not daftar:
            return
        baris = [(e["ts"], e["waktu"], e["track"], e["kelas"], e["garis"], e["arah"], e["conf"], e["potongan"], e["model"])
                 for e in daftar]
        hitung: dict = {}
        for e in daftar:
            k = (e["waktu"][:16], e["kelas"], e["garis"], e["arah"])
            hitung[k] = hitung.get(k, 0) + 1
        with self._kunci:
            self._tulis.executemany(
                "INSERT INTO kejadian (ts, waktu, track, kelas, garis, arah, conf, potongan, model) VALUES (?,?,?,?,?,?,?,?,?)", baris)
            self._tulis.executemany(
                "INSERT INTO hitung (menit, kelas, garis, arah, jumlah) VALUES (?,?,?,?,?) "
                "ON CONFLICT(menit, kelas, garis, arah) DO UPDATE SET jumlah = jumlah + excluded.jumlah",
                [(*k, v) for k, v in hitung.items()])
            self._tulis.commit()

    def simpan_menit(self, baris: dict, kelas: list[tuple]) -> None:
        kolom = ["menit", "detik", "kend_rata", "kend_maks", "area_rata", "parkir_rata", "okupansi", "okupansi_maks",
                 "gerak", "lv0", "lv1", "lv2", "lv3", "orang_rata", "orang_maks", "fps", "model"]
        with self._kunci:
            self._tulis.execute(
                f"INSERT OR REPLACE INTO menit ({', '.join(kolom)}) VALUES ({', '.join('?' * len(kolom))})",
                [baris.get(k) for k in kolom])
            if kelas:
                self._tulis.executemany("INSERT OR REPLACE INTO menit_kelas (menit, kelas, rata, maks) VALUES (?,?,?,?)", kelas)
            self._tulis.commit()

    def simpan_lintasan(self, daftar: list[dict]) -> None:
        if not daftar:
            return
        with self._kunci:
            self._tulis.executemany(
                "INSERT INTO lintasan (mulai, selesai, waktu, kelas, detik_area, gerak, dihitung) VALUES (?,?,?,?,?,?,?)",
                [(x["mulai"], x["selesai"], waktu_lokal(x["selesai"]), x["kelas"], x["detik_area"], x["gerak"], x["dihitung"])
                 for x in daftar])
            self._tulis.commit()

    def simpan_peringatan(self, jenis: str, tingkat: str, pesan: str, ts: float | None = None) -> dict:
        ts = ts or time.time()
        with self._kunci:
            cur = self._tulis.execute("INSERT INTO peringatan (ts, waktu, jenis, tingkat, pesan) VALUES (?,?,?,?,?)",
                                      (ts, waktu_lokal(ts), jenis, tingkat, pesan))
            self._tulis.commit()
            return {"id": cur.lastrowid, "ts": ts, "waktu": waktu_lokal(ts), "jenis": jenis, "tingkat": tingkat, "pesan": pesan}

    def bersihkan_lama(self, hari_kejadian: int) -> int:
        batas = waktu_lokal(time.time() - hari_kejadian * 86400)
        with self._kunci:
            n = self._tulis.execute("DELETE FROM kejadian WHERE waktu < ?", (batas,)).rowcount
            self._tulis.execute("DELETE FROM lintasan WHERE waktu < ?", (batas,))
            self._tulis.execute("DELETE FROM peringatan WHERE waktu < ?", (batas,))
            self._tulis.commit()
        return n

    def hapus_semua(self) -> None:
        with self._kunci:
            for t in ("kejadian", "hitung", "menit", "menit_kelas", "lintasan", "peringatan"):
                self._tulis.execute(f"DELETE FROM {t}")
            self._tulis.commit()
            self._tulis.execute("VACUUM")

    # --------------------------------------------------------------- bacaan cepat
    def hitung_hari_ini(self) -> dict:
        """(kelas, garis, arah) -> jumlah sejak pukul 00:00 (untuk melanjutkan angka setelah aplikasi dibuka ulang)."""
        awal = time.strftime("%Y-%m-%d 00:00")
        with self.baca() as con:
            rows = con.execute("SELECT kelas, garis, arah, SUM(jumlah) j FROM hitung WHERE menit >= ? GROUP BY kelas, garis, arah",
                               (awal,)).fetchall()
        return {(r["kelas"], r["garis"], r["arah"]): int(r["j"]) for r in rows}

    def ukuran_mb(self) -> float:
        total = 0
        for akhiran in ("", "-wal", "-shm"):
            p = Path(str(self.berkas) + akhiran)
            if p.exists():
                total += p.stat().st_size
        return round(total / 1e6, 2)
