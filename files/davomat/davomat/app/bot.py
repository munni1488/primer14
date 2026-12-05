"""Telegram bot: xabar yuborish va xodimni kod orqali ulash (long polling)."""
import asyncio, os
import httpx
from . import db

TOKEN = os.getenv("BOT_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"


async def send(chat_id, text):
    if not TOKEN or not chat_id:
        return False
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(API + "/sendMessage", json={"chat_id": chat_id, "text": text})
            return r.status_code == 200
    except Exception:
        return False


async def poll():
    if not TOKEN:
        print("BOT_TOKEN yoʻq — bot ishga tushmadi (faqat sayt ishlaydi).")
        return
    offset = 0
    async with httpx.AsyncClient(timeout=45) as c:
        while True:
            try:
                r = await c.get(API + "/getUpdates", params={"offset": offset, "timeout": 30})
                for u in r.json().get("result", []):
                    offset = u["update_id"] + 1
                    m = u.get("message") or {}
                    chat = (m.get("chat") or {}).get("id")
                    text = (m.get("text") or "").replace("/start", "").strip()
                    if not chat:
                        continue
                    if not text:
                        await send(chat, "Assalomu alaykum! Kadrlar boʻlimi bergan 6 xonali kodni yuboring.")
                        continue
                    with db.conn() as con:
                        e = con.execute("SELECT id,name FROM employees WHERE code=?", (text,)).fetchone()
                        if e:
                            con.execute("UPDATE employees SET chat_id=? WHERE id=?", (chat, e["id"]))
                    if e:
                        await send(chat, f"✅ {e['name']}, siz ulandingiz. Endi kelish-ketish vaqtlaringiz shu yerga keladi.")
                    else:
                        await send(chat, "Kod topilmadi. Kadrlar boʻlimidan tekshiring.")
            except Exception as ex:
                print("bot xatosi:", ex)
                await asyncio.sleep(5)
