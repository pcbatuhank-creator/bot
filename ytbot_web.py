from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import subprocess
import threading
import os
import json
import datetime
import time

app = FastAPI()
BASE = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory="templates")

LIMIT_FILE = os.path.join(BASE, "daily_limits.json")
DAILY_FREE_LIMIT = 3
COOLDOWN_SECONDS = 20

bot_running = False
last_run_time = {}  # ip -> timestamp

# ==========================
#   UTIL
# ==========================
def load_limits():
    if not os.path.exists(LIMIT_FILE):
        return {}
    with open(LIMIT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_limits(data):
    with open(LIMIT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def today():
    return datetime.date.today().isoformat()

def run_bot():
    global bot_running
    bot_running = True
    try:
        # Burada bot.py çalışıyor (aynı klasörde)
        subprocess.run(["python3", "bot.py"], cwd=BASE)
    finally:
        bot_running = False

# ==========================
#   ANA PANEL (LOGIN YOK)
# ==========================
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    limits = load_limits()
    ip = request.client.host
    key = ip
    today_key = today()

    used = 0
    if key in limits and limits[key]["date"] == today_key:
        used = limits[key]["count"]

    remaining = max(0, DAILY_FREE_LIMIT - used)

    return templates.TemplateResponse(
        "panel.html",
        {
            "request": request,
            "remaining": remaining,
            "limit": DAILY_FREE_LIMIT,
            "ip": ip,
        },
    )

# Eski /panel istekleri boşa gitmesin
@app.get("/panel", response_class=HTMLResponse)
def panel_redirect():
    return RedirectResponse("/")

# ==========================
#   BOT BAŞLAT (FREE + KİLİT)
# ==========================
@app.post("/start")
def start_bot(request: Request):
    global bot_running
    ip = request.client.host
    key = ip
    today_key = today()

    limits = load_limits()

    # Gün başlangıcı reset
    if key not in limits or limits[key]["date"] != today_key:
        limits[key] = {"count": 0, "date": today_key}

    # FREE LİMİT
    if limits[key]["count"] >= DAILY_FREE_LIMIT:
        return {"status": f"❌ Günlük FREE limit doldu ({DAILY_FREE_LIMIT} hak)"}

    # BOT ZATEN ÇALIŞIYOR MU?
    if bot_running:
        return {"status": "⏳ Bot şu anda zaten çalışıyor"}

    # FLOOD / SPAM KONTROL
    now = time.time()
    if key in last_run_time and now - last_run_time[key] < COOLDOWN_SECONDS:
        return {"status": f"⏱️ {COOLDOWN_SECONDS} sn sonra tekrar deneyin"}

    last_run_time[key] = now
    limits[key]["count"] += 1
    save_limits(limits)

    # BOT'U ARKA PLAN THREAD'DE ÇALIŞTIR
    t = threading.Thread(target=run_bot, daemon=True)
    t.start()

    return {"status": "✅ Bot başlatıldı"}

# ==========================
#   ADMIN PANEL
# ==========================
ADMIN_KEY = os.environ.get("SALAMANDRA_ADMIN_KEY", "salamandra123")

@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request, key: str = ""):
    if key != ADMIN_KEY:
        # Basit koruma: doğru key yoksa ana sayfaya
        return RedirectResponse("/")
    limits = load_limits()
    return templates.TemplateResponse(
        "admin.html",
        {"request": request, "limits": limits, "limit": DAILY_FREE_LIMIT},
    )

@app.post("/admin/reset")
def admin_reset(user_ip: str = Form(...), key: str = Form(...)):
    if key != ADMIN_KEY:
        return RedirectResponse("/")
    limits = load_limits()
    if user_ip in limits:
        del limits[user_ip]
        save_limits(limits)
    return RedirectResponse(f"/admin?key={key}")
