from dotenv import load_dotenv
load_dotenv()

import asyncio, os, random
from contextlib import asynccontextmanager
from datetime import datetime
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import bot, db, report

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@asynccontextmanager
async def lifespan(_):
    db.init()
    task = asyncio.create_task(bot.poll())
    yield
    task.cancel()


app = FastAPI(title="Kafedra davomat tizimi", lifespan=lifespan)


def auth(x_password: str = Header(default="")):
    if x_password and x_password == os.getenv("HEAD_PASSWORD"):
        return "head"
    if x_password and x_password == os.getenv("HR_PASSWORD"):
        return "hr"
    raise HTTPException(401, "Parol notoʻgʻri")


def need(role, *allowed):
    if role not in allowed:
        raise HTTPException(403, "Ruxsat yoʻq")


class Emp(BaseModel):
    name: str
    pos: str = ""


class Mark(BaseModel):
    employee_id: int
    day: str      # YYYY-MM-DD
    kind: str     # "in" | "out"
    time: str     # HH:MM


@app.post("/api/login")
def login(role=Depends(auth)):
    return {"role": role, "start": report.START, "lunch": report.LUNCH}


@app.get("/api/employees")
def employees(role=Depends(auth)):
    with db.conn() as c:
        rows = c.execute("SELECT id,name,pos,code,chat_id FROM employees ORDER BY name").fetchall()
    return [{"id": r["id"], "name": r["name"], "pos": r["pos"], "linked": bool(r["chat_id"]),
             "code": r["code"] if role == "hr" else None} for r in rows]


@app.post("/api/employees")
def add_employee(e: Emp, role=Depends(auth)):
    need(role, "hr")
    with db.conn() as c:
        while True:
            code = str(random.randint(100000, 999999))
            if not c.execute("SELECT 1 FROM employees WHERE code=?", (code,)).fetchone():
                break
        c.execute("INSERT INTO employees(name,pos,code) VALUES(?,?,?)", (e.name.strip(), e.pos.strip(), code))
    return {"ok": True, "code": code}


async def notify(to_whom, chat_id, text):
    ok = await bot.send(chat_id, text) if chat_id else False
    with db.conn() as c:
        c.execute("INSERT INTO notifications(ts,to_whom,text,delivered) VALUES(?,?,?,?)",
                  (datetime.now().strftime("%d.%m.%Y %H:%M"), to_whom, text, int(ok)))
    return ok


@app.post("/api/attendance")
async def mark(m: Mark, role=Depends(auth)):
    need(role, "head")
    if m.kind not in ("in", "out"):
        raise HTTPException(400, "kind notoʻgʻri")
    with db.conn() as c:
        e = c.execute("SELECT * FROM employees WHERE id=?", (m.employee_id,)).fetchone()
        if not e:
            raise HTTPException(404, "Xodim topilmadi")
        c.execute("INSERT OR IGNORE INTO attendance(employee_id,day) VALUES(?,?)", (m.employee_id, m.day))
        a = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (m.employee_id, m.day)).fetchone()
        if m.kind == "out":
            if not a["in_time"]:
                raise HTTPException(400, "Avval kelish vaqtini kiriting")
            if report.tm(m.time) <= report.tm(a["in_time"]):
                raise HTTPException(400, "Ketish vaqti kelishdan keyin boʻlishi kerak")
        col = "in_time" if m.kind == "in" else "out_time"
        c.execute(f"UPDATE attendance SET {col}=? WHERE id=?", (m.time, a["id"]))
        a = c.execute("SELECT * FROM attendance WHERE id=?", (a["id"],)).fetchone()
    d = m.day.split("-")[::-1]
    d = ".".join(d)
    if m.kind == "in":
        l = report.late(m.time)
        tg = f"Assalomu alaykum, {e['name']}. {d} kuni soat {m.time} da ishga keldingiz. " + \
             (f"Kechikish: {l} daqiqa." if l else "Vaqtida keldingiz ✅")
        hr = f"{e['name']} — {d}, kelish: {m.time}" + (f" ({l} daq kechikdi)" if l else "")
    else:
        w = report.worked(a["in_time"], a["out_time"])
        tg = f"{e['name']}, {d} kuni soat {m.time} da ketdingiz. Bugun ishlagan vaqtingiz: {report.fmt(w)}."
        hr = f"{e['name']} — {d}, ketish: {m.time}, ishlagan: {report.fmt(w)}"
    r1 = await notify("Kadrlar boʻlimi", int(os.getenv("HR_CHAT_ID") or 0) or None, hr)
    r2 = await notify("Telegram: " + e["name"], e["chat_id"], tg)
    return {"ok": True, "hr_sent": r1, "telegram_sent": r2}


@app.get("/api/today")
def today(day: str = Query(...), role=Depends(auth)):
    with db.conn() as c:
        rows = c.execute("""SELECT e.id,e.name,a.in_time,a.out_time FROM employees e
                            LEFT JOIN attendance a ON a.employee_id=e.id AND a.day=? ORDER BY e.name""", (day,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "in": r["in_time"], "out": r["out_time"],
             "worked": report.worked(r["in_time"], r["out_time"]), "late": report.late(r["in_time"])} for r in rows]


@app.get("/api/report")
def rep(month: str, role=Depends(auth)):
    need(role, "hr", "head")
    return report.month_report(month)


@app.get("/api/report.xlsx")
def rep_xlsx(month: str, role=Depends(auth)):
    need(role, "hr", "head")
    return Response(report.to_xlsx(month),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="hisobot-{month}.xlsx"'})


@app.get("/api/log")
def log(role=Depends(auth)):
    need(role, "hr")
    with db.conn() as c:
        rows = c.execute("SELECT ts,to_whom,text,delivered FROM notifications ORDER BY id DESC LIMIT 60").fetchall()
    return [dict(r) for r in rows]


app.mount("/", StaticFiles(directory=os.path.join(BASE, "static"), html=True), name="static")
