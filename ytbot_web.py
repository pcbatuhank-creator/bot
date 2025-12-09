from fastapi import FastAPI, Request, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import subprocess
import threading
import os
import json

app = FastAPI()
BASE = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory="templates")

# =====================
#  KULLANICI & PAKET
# =====================
def load_users():
    with open(os.path.join(BASE, "users.json"), encoding="utf-8") as f:
        return json.load(f)

# =====================
#  BOT DURUMU (TEK SEFERDE 1 ÇALIŞSIN)
# =====================
bot_running = False

def run_bot():
    global bot_running
    bot_running = True
    try:
        # Bot bitene kadar beklemek için run kullanıyoruz
        subprocess.run(["python3", "bot.py"], cwd=BASE)
    finally:
        bot_running = False

# =====================
#  ROUTES
# =====================
@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    users = load_users()

    if username in users and users[username]["password"] == password:
        # Başarılı giriş → panelde username & paket bilgisi göndersin
        return RedirectResponse(f"/panel?user={username}", status_code=302)
    else:
        # Başarısız giriş → tekrar login sayfasına
        return RedirectResponse("/", status_code=302)

@app.get("/panel", response_class=HTMLResponse)
def panel_page(request: Request, user: str | None = Query(None)):
    users = load_users()

    if user and user in users:
        username = user
        plan = users[user].get("plan", "free")
    else:
        username = "guest"
        plan = "free"

    context = {
        "request": request,
        "username": username,
        "plan": plan
    }
    return templates.TemplateResponse("panel.html", context)

@app.post("/start")
def start_bot():
    global bot_running

    if bot_running:
        return {"status": "Bot zaten çalışıyor ⏳"}

    thread = threading.Thread(target=run_bot, daemon=True)
    thread.start()
    return {"status": "Bot başlatıldı ✅"}
