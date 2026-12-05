import io, os
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from . import db

START = os.getenv("WORK_START", "09:00")
LUNCH = int(os.getenv("LUNCH_MIN", "60"))


def tm(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def worked(i, o):
    """Ishlagan daqiqalar = ketish - kelish - tushlik. Ketish yoʻq boʻlsa None."""
    if not i or not o:
        return None
    return max(0, tm(o) - tm(i) - LUNCH)


def late(i):
    return max(0, tm(i) - tm(START)) if i else 0


def fmt(m):
    return f"{m // 60} soat {m % 60:02d} daq"


def month_report(month):
    with db.conn() as c:
        emps = c.execute("SELECT id,name,pos FROM employees ORDER BY name").fetchall()
        att = c.execute("SELECT * FROM attendance WHERE day LIKE ? ORDER BY day", (month + "-%",)).fetchall()
    by = {}
    for a in att:
        by.setdefault(a["employee_id"], []).append(a)
    rows = []
    for e in emps:
        det, tot, n, lt = [], 0, 0, 0
        for a in by.get(e["id"], []):
            w = worked(a["in_time"], a["out_time"])
            l = late(a["in_time"])
            if l > 0:
                lt += 1
            if w is not None:
                tot += w
                n += 1
            det.append({"day": a["day"], "in": a["in_time"], "out": a["out_time"], "worked": w, "late": l})
        rows.append({"id": e["id"], "name": e["name"], "pos": e["pos"], "days": n, "total": tot,
                     "avg": round(tot / n) if n else 0, "late": lt, "details": det})
    return rows


def to_xlsx(month):
    rows = month_report(month)
    wb = Workbook()
    ws = wb.active
    ws.title = "Oylik hisobot"
    ws.append([f"Kafedra xodimlari davomati — {month}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(["F.I.Sh.", "Lavozimi", "Ish kunlari", "Jami ishlagan", "Oʻrtacha/kun", "Kechikishlar"])
    for c in ws[3]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([r["name"], r["pos"], r["days"], fmt(r["total"]), fmt(r["avg"]) if r["days"] else "—", r["late"]])
    for col, w in zip("ABCDEF", (28, 20, 12, 18, 16, 14)):
        ws.column_dimensions[col].width = w
    ws2 = wb.create_sheet("Kunlik tafsilot")
    ws2.append(["F.I.Sh.", "Sana", "Keldi", "Ketdi", "Ishlagan", "Kechikish (daq)"])
    for c in ws2[1]:
        c.font = Font(bold=True)
    for r in rows:
        for d in r["details"]:
            ws2.append([r["name"], d["day"], d["in"] or "—", d["out"] or "—",
                        fmt(d["worked"]) if d["worked"] is not None else "—", d["late"]])
    for col, w in zip("ABCDEF", (28, 12, 10, 10, 16, 16)):
        ws2.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
