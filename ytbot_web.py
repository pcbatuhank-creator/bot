from fastapi import FastAPI, Request, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
import subprocess, threading, os, json, datetime, time

app = FastAPI()
BASE = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory="templates")

USERS_FILE = os.path.join(BASE, "users.json")
LIMIT_FILE = os.path.join(BASE, "daily_limits.json")

DAILY_FREE_LIMIT = 3
COOLDOWN_SECONDS = 20

bot_running = False
last_run_time = {}

# -----------------------------
# UTIL
# -----------------------------
def load_users():
    with open(USERS_FILE, encoding="utf-8") as f:
        return json.load(f)

def load_limits():
    if not os.path.exists(LIMIT_FILE):
        return {}
    with open(LIMIT_FILE, encoding="utf-8") as f:
        return json.load(f)

def save_limits(data):
    with open(LIMIT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def today():
    return datetime.date.today().isoformat()

# -----------------------------
# BOT RUN
# -----------------------------
def run_bot():
    global bot_running
    bot_running = True
    try:
        subprocess.run(["python3", "bot.py"], cwd=BASE)
    finally:
        bot_running = False

# -----------------------------
# ROUTES
# -----------------------------
@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    users = load_users()
    if username in users and users[username]["password"] == password:
        return RedirectResponse(f"/panel?user={username}", status_code=302)
    return RedirectResponse("/", status_code=302)

@app.get("/panel", response_class=HTMLResponse)
def panel_page(request: Request, user: str = Query(None)):
    users = load_users()
    if user not in users:
        return RedirectResponse("/")

    plan = users[user].get("plan", "free")
    return templates.TemplateResponse("panel.html", {
        "request": request,
        "username": user,
        "plan": plan
    })

# -----------------------------
# START BOT (LIMIT + SECURITY)
# -----------------------------
@app.post("/start")
def start_bot(request: Request, user: str = Form(...)):
    global bot_running
    ip = request.client.host

    users = load_users()
    limits = load_limits()

    key = f"{user}_{ip}"
    today_key = today()

    if key not in limits or limits[key]["date"] != today_key:
        limits[key] = {"count": 0, "date": today_key}

    # ✅ FREE LIMIT
    if users[user]["plan"] == "free" and limits[key]["count"] >= DAILY_FREE_LIMIT:
        return {"status": "❌ Günlük FREE limit doldu (3 hak)"}

    # ✅ BOT RUNNING LOCK
    if bot_running:
        return {"status": "⏳ Bot şu anda zaten çalışıyor"}

    # ✅ FLOOD PROTECTION
    now = time.time()
    if key in last_run_time and now - last_run_time[key] < COOLDOWN_SECONDS:
        return {"status": f"⏱️ {COOLDOWN_SECONDS} sn sonra tekrar deneyin"}

    last_run_time[key] = now
    limits[key]["count"] += 1
    save_limits(limits)

    thread = threading.Thread(target=run_bot, daemon=True)
    thread.start()

    return {"status": "✅ Bot başlatıldı"}

# -----------------------------
# ADMIN PANEL
# -----------------------------
@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request):
    users = load_users()
    limits = load_limits()
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "users": users,
        "limits": limits
    })

@app.post("/admin/reset")
def reset_user(user: str = Form(...)):
    limits = load_limits()
    to_delete = [k for k in limits if k.startswith(user + "_")]
    for k in to_delete:
        del limits[k]
    save_limits(limits)
    return RedirectResponse("/admin", status_code=302)
