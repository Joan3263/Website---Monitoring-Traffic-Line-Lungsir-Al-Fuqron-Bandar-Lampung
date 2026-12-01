"""Penulis file Excel (.xlsx) minimal tanpa pustaka tambahan.

CSV sering terbuka berantakan di Excel berbahasa Indonesia (pemisah ';' dan koma desimal),
jadi ekspor juga tersedia sebagai .xlsx asli: angka tetap angka, header tebal, baris pertama dibekukan.
"""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape


def _kolom(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _sel(ref: str, nilai, gaya: int = 0) -> str:
    if nilai is None or nilai == "":
        return f'<c r="{ref}" s="{gaya}"/>' if gaya else ""
    if isinstance(nilai, bool):
        return f'<c r="{ref}" t="b" s="{gaya}"><v>{int(nilai)}</v></c>'
    if isinstance(nilai, (int, float)):
        return f'<c r="{ref}" s="{gaya}"><v>{nilai}</v></c>'
    teks = escape(str(nilai)).replace("\n", "&#10;")
    return f'<c r="{ref}" t="inlineStr" s="{gaya}"><is><t xml:space="preserve">{teks}</t></is></c>'


def _lembar(header: list[str], baris: list[list], lebar: list[float] | None) -> str:
    lebar = lebar or [max(10.0, min(48.0, len(str(h)) + 4)) for h in header]
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(lebar))
    rows = ['<row r="1">' + "".join(_sel(f"{_kolom(i)}1", h, 1) for i, h in enumerate(header)) + "</row>"]
    for r, data in enumerate(baris, start=2):
        rows.append(f'<row r="{r}">' + "".join(_sel(f"{_kolom(i)}{r}", v) for i, v in enumerate(data)) + "</row>")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '</sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData></worksheet>')


def buat_xlsx(lembar: list[dict]) -> bytes:
    """lembar: [{"nama": "Ringkasan", "header": [...], "baris": [[...], ...], "lebar": [..] opsional}]"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(lembar)))
                   + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        sheets = "".join(f'<sheet name="{escape(str(l["nama"])[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                         for i, l in enumerate(lembar))
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f"<sheets>{sheets}</sheets></workbook>")
        rels = "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                       f'Target="worksheets/sheet{i + 1}.xml"/>' for i in range(len(lembar)))
        rels += (f'<Relationship Id="rId{len(lembar) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
                 'Target="styles.xml"/>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
                   '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                   '<fill><patternFill patternType="solid"><fgColor rgb="FF1F2833"/><bgColor indexed="64"/></patternFill></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                   "</styleSheet>")
        for i, l in enumerate(lembar):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", _lembar(l["header"], l["baris"], l.get("lebar")))
    return buf.getvalue()
