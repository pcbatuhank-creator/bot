from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
import subprocess

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Ana sayfa
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

# Link gönderme
@app.post("/upload")
def upload(link: str = Form(...)):
    print("GELEN LINK:", link)

    # BURADA SENİN BOT ÇALIŞACAK
    subprocess.Popen(
        ["python", "../YTM_BOT/bot.py"],
        cwd="../YTM_BOT"
    )

    return {"status": "Alındı", "link": link}
