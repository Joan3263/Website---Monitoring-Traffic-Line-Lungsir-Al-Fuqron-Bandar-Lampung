"""Hitungan geometri 2D untuk garis hitung dan area pantau."""
from __future__ import annotations

Titik = tuple[float, float]


def ke_piksel(titik_norm, lebar: int, tinggi: int) -> list[Titik]:
    return [(float(x) * lebar, float(y) * tinggi) for x, y in titik_norm]


def silang(a: Titik, b: Titik, p: Titik) -> float:
    """Hasil kali silang. Di koordinat gambar (y ke bawah): > 0 bila p di sisi kanan vektor a->b
    (dilihat di layar), < 0 di sisi kiri. Arah A = berpindah dari sisi > 0 ke sisi < 0, searah
    vektor normal (dy, -dx) yang digambar sebagai panah di video dan editor."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _arah3(p: Titik, q: Titik, r: Titik) -> int:
    v = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
    if abs(v) < 1e-9:
        return 0
    return 1 if v > 0 else 2


def _di_ruas(p: Titik, q: Titik, r: Titik) -> bool:
    return min(p[0], r[0]) - 1e-9 <= q[0] <= max(p[0], r[0]) + 1e-9 and \
        min(p[1], r[1]) - 1e-9 <= q[1] <= max(p[1], r[1]) + 1e-9


def berpotongan(p1: Titik, p2: Titik, q1: Titik, q2: Titik) -> bool:
    """Apakah ruas p1-p2 memotong ruas q1-q2."""
    o1, o2 = _arah3(p1, p2, q1), _arah3(p1, p2, q2)
    o3, o4 = _arah3(q1, q2, p1), _arah3(q1, q2, p2)
    if o1 != o2 and o3 != o4:
        return True
    return (o1 == 0 and _di_ruas(p1, q1, p2)) or (o2 == 0 and _di_ruas(p1, q2, p2)) or \
        (o3 == 0 and _di_ruas(q1, p1, q2)) or (o4 == 0 and _di_ruas(q1, p2, q2))


def arah_lintas(a: Titik, b: Titik, dari: Titik, ke: Titik) -> str | None:
    """'A' bila melintas searah panah normal (dy, -dx) garis a->b, 'B' sebaliknya, None bila tidak melintas."""
    if not berpotongan(dari, ke, a, b):
        return None
    s0, s1 = silang(a, b, dari), silang(a, b, ke)
    if s0 > 0 >= s1:
        return "A"
    if s0 < 0 <= s1:
        return "B"
    if s0 == 0 and s1 != 0:
        return "A" if s1 < 0 else "B"
    return None


def dalam_poligon(poligon: list[Titik], p: Titik) -> bool:
    x, y = p
    dalam = False
    n = len(poligon)
    j = n - 1
    for i in range(n):
        xi, yi = poligon[i]
        xj, yj = poligon[j]
        if (yi > y) != (yj > y):
            x_potong = (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
            if x < x_potong:
                dalam = not dalam
        j = i
    return dalam


def luas_poligon(poligon: list[Titik]) -> float:
    s = 0.0
    n = len(poligon)
    for i in range(n):
        x1, y1 = poligon[i]
        x2, y2 = poligon[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0
