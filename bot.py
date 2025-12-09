import os
import subprocess
import pickle
import sys
import time
from datetime import datetime
import re
import json
import requests

from yt_dlp import YoutubeDL
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from PIL import Image, ImageDraw, ImageFont

# ===================== AYARLAR =====================

SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

TOKEN_FILE = "youtube_token.pickle"
CLIENT_SECRET_FILE = "client_secret.json"
LOG_FILE = "log.txt"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

TEMP_AUDIO = os.path.join(BASE_DIR, "temp_audio.mp3")
TEMP_VIDEO = os.path.join(BASE_DIR, "temp_video.mp4")
TEMP_COVER = os.path.join(BASE_DIR, "temp_cover.jpg")

TASLAK_VIDEO = os.path.join(BASE_DIR, "taslak.mp4")
KAPAK_TEMPLATE = os.path.join(BASE_DIR, "kapak_template.png")
FONT_PATH = os.path.join(BASE_DIR, "Horizon.ttf")

SABIT_ACIKLAMA = "Auto Upload"

COMMENTS_MEMORY_FILE = os.path.join(BASE_DIR, "comment_memory.json")

# Yerel LLaMA (Ollama) için ayar
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3"

# Yorum tarama kota sebebiyle kilitlendiyse true olacak
YORUM_TARAMA_KAPALI = False

# ===================== GENEL =====================

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def log_yaz(m):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now()} | {m}\n")
    except Exception:
        pass

def xp_bar(text, speed=0.03):
    for i in range(0, 21):
        bar = "█" * i + "-" * (20 - i)
        sys.stdout.write(f"\r{text}: [{bar}] {i*5}%")
        sys.stdout.flush()
        time.sleep(speed)
    print()

def temizle():
    for f in [TEMP_AUDIO, TEMP_VIDEO, TEMP_COVER]:
        if os.path.exists(f):
            os.remove(f)

# ===================== SADECE ŞARKI ADI (KAPAK İÇİN) =====================

def sadece_sarki_adi(title):
    if " - " in title:
        title = title.split(" - ", 1)[1]

    title = re.sub(r"\(.*?\)", "", title)

    patterns = [
        r"feat\..*",
        r"ft\..*",
        r"featuring.*",
        r"remix.*",
        r"edit.*",
        r"mix.*",
        r"bootleg.*",
        r"version.*"
    ]
    for p in patterns:
        title = re.sub(p, "", title, flags=re.IGNORECASE)

    title = re.sub(r"\s+", " ", title)
    return title.strip().title()

# ===================== YOUTUBE SERVİS & KANAL =====================

def get_youtube_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "rb") as token:
            creds = pickle.load(token)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print("🔐 YouTube oturumu yenileniyor...")
            creds.refresh(Request())
        else:
            print("🔐 YouTube giriş yapılıyor...")
            flow = InstalledAppFlow.from_client_secrets_file(
                CLIENT_SECRET_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "wb") as token:
            pickle.dump(creds, token)

    print("✅ YouTube bağlantısı hazır\n")
    return build("youtube", "v3", credentials=creds)

def get_uploads_playlist_id(service):
    ch = service.channels().list(part="contentDetails", mine=True).execute()
    return ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

# ✅ KOTA VE HATA DAYANIKLI DUPLICATE KONTROL
def get_existing_titles(service):
    try:
        uploads = get_uploads_playlist_id(service)
        titles = set()
        token = None

        while True:
            items = service.playlistItems().list(
                part="snippet,status",
                playlistId=uploads,
                maxResults=50,
                pageToken=token,
            ).execute()

            for item in items["items"]:
                status = item.get("status", {}).get("privacyStatus", "public")
                if status in ["private", "unlisted"]:
                    continue
                titles.add(item["snippet"]["title"].lower())

            token = items.get("nextPageToken")
            if not token:
                break

        return titles

    except Exception as e:
        print("✅ Yeni API ayarlandı → Duplicate kontrolü geçici olarak kapatıldı.")
        log_yaz(f"YENI API: duplicate kontrolü atlandı -> {e}")
        return set()

# ===================== PLAYLIST =====================

def get_playlist_title_from_url(playlist_url):
    ydl_opts = {
        "quiet": True,
        "skip_download": True,
        "extract_flat": True
    }
    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)
    return info.get("title", "Auto Playlist")

def ensure_playlist_by_name(service, playlist_name):
    token = None

    while True:
        playlists = service.playlists().list(
            part="snippet",
            mine=True,
            maxResults=50,
            pageToken=token
        ).execute()

        for p in playlists["items"]:
            if p["snippet"]["title"].strip().lower() == playlist_name.strip().lower():
                return p["id"]

        token = playlists.get("nextPageToken")
        if not token:
            break

    body = {
        "snippet": {"title": playlist_name},
        "status": {"privacyStatus": "private"}
    }

    created = service.playlists().insert(
        part="snippet,status",
        body=body
    ).execute()

    return created["id"]

def add_video_to_playlist(service, playlist_id, video_id):
    service.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {
                    "kind": "youtube#video",
                    "videoId": video_id
                }
            }
        }
    ).execute()

def get_playlist_video_urls(playlist_url):
    ydl_opts = {
        "extract_flat": True,
        "quiet": True,
        "skip_download": True
    }

    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)

    urls = []
    for entry in info.get("entries", []):
        vid = entry.get("id")
        if vid:
            urls.append(f"https://www.youtube.com/watch?v={vid}")
    return urls

# ===================== MP3 İNDİR =====================

def download_mp3(url):
    if os.path.exists(TEMP_AUDIO):
        os.remove(TEMP_AUDIO)

    xp_bar("MP3 İndiriliyor")

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": TEMP_AUDIO.replace(".mp3", ""),
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192"
        }],
        "quiet": True
    }

    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

    return TEMP_AUDIO, info.get("title", "Video")

# ===================== KAPAK =====================

def create_cover(title_for_cover):
    img = Image.open(KAPAK_TEMPLATE).convert("RGB")
    draw = ImageDraw.Draw(img)
    W, H = img.size

    mx = int(W * 0.08)
    my = int(H * 0.10)
    safe_w = W - 2 * mx
    safe_h = H - 2 * my

    size = 120
    font = ImageFont.truetype(FONT_PATH, size)

    while True:
        box = draw.textbbox((0, 0), title_for_cover, font=font)
        tw = box[2] - box[0]
        th = box[3] - box[1]
        if tw <= safe_w and th <= safe_h:
            break
        size -= 4
        if size <= 10:
            break
        font = ImageFont.truetype(FONT_PATH, size)

    box = draw.textbbox((0, 0), title_for_cover, font=font)
    tw = box[2] - box[0]
    th = box[3] - box[1]
    x = (W - tw) // 2
    y = (H - th) // 2

    draw.text((x, y), title_for_cover, font=font, fill="white")
    img.save(TEMP_COVER, "JPEG", quality=95)

# ===================== MP4 =====================

def merge_audio_with_template(mp3_path):
    if not os.path.exists(TASLAK_VIDEO):
        raise FileNotFoundError("taslak.mp4 bulunamadı!")

    xp_bar("MP4 Ses Ekleme & Kırpma")

    cmd = [
        "ffmpeg", "-y",
        "-i", TASLAK_VIDEO,
        "-i", mp3_path,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac",
        "-shortest",
        TEMP_VIDEO
    ]

    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# ===================== UPLOAD =====================

def upload_video(service, upload_title, playlist_id=None):
    xp_bar("YouTube Yükleniyor")

    body = {
        "snippet": {
            "title": upload_title,
            "description": SABIT_ACIKLAMA,
            "categoryId": "10"
        },
        "status": {"privacyStatus": "private"}  # İstersen "public" yapabilirsin
    }

    media = MediaFileUpload(TEMP_VIDEO, resumable=True)
    req = service.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    res = None
    while res is None:
        status, res = req.next_chunk()

    video_id = res["id"]

    service.thumbnails().set(
        videoId=video_id,
        media_body=TEMP_COVER
    ).execute()

    if playlist_id:
        add_video_to_playlist(service, playlist_id, video_id)

    print("✅ YÜKLENDİ (GİZLİ):", upload_title)
    temizle()
    return video_id

# ===================== YORUM HAFIZA (LEARNING) =====================

def load_comment_memory():
    if not os.path.exists(COMMENTS_MEMORY_FILE):
        return []
    try:
        with open(COMMENTS_MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_comment_memory(memory):
    with open(COMMENTS_MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False, indent=2)

# ===================== AI CEVAP ÜRETİCİ (OLLAMA / LLaMA 3) =====================

def ai_generate_reply(comment_text, video_url, memory):
    examples = ""
    for ex in memory[-5:]:
        examples += f"Yorum: {ex.get('comment')}\nCevap: {ex.get('reply')}\n\n"

    prompt = f"""
Sen bir YouTube DJ kanalısın (Afro House, remix, club).
İzleyicilerle samimi, içten, kısa ve Türkçe cevaplar veriyorsun.

Aşağıda eski bazı yorum-cevap örneklerin var (tarzını hatırla):

{examples}

Şimdi yeni bir yoruma cevap vereceksin.

Video: {video_url}
Yorum: {comment_text}

Kurallar:
- Türkçe cevap ver.
- 1–2 cümle olsun, samimi olsun.
- 1–3 emoji kullanabilirsin, abartma.
- Kendini tekrar etme, doğal konuş.

Sadece cevabı yaz:
"""

    data = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}
    try:
        r = requests.post(OLLAMA_URL, json=data, timeout=60)
        js = r.json()
        raw = js.get("response", "").strip()
        if not raw:
            raise ValueError("Boş cevap")
        return raw
    except Exception:
        return "Teşekkür ederim, desteğin için çok sağ ol! 🙏 Yeni remiksler yolda, takipte kal. 🔥"

# ===================== YORUMLARI TARA + AI ÖNER =====================

def scan_comments_and_suggest(service):
    global YORUM_TARAMA_KAPALI

    if YORUM_TARAMA_KAPALI:
        print("✅ Yeni API ayarlandı → Yorum tarama şu an kapalı (kota). Yarın tekrar dene.")
        return

    print("\n🧠 Yeni yorumlar taranıyor...\n")

    memory = load_comment_memory()

    # Kanal ID
    try:
        ch = service.channels().list(part="id", mine=True).execute()
        channel_id = ch["items"][0]["id"]
    except Exception as e:
        print("✅ Yeni API ayarlandı → Yorum tarama şu an kapalı (muhtemelen kota dolu).")
        log_yaz(f"YORUM TARAYICI KAPALI (channel id): {e}")
        YORUM_TARAMA_KAPALI = True
        return

    # Son yorumlar
    try:
        resp = service.commentThreads().list(
            part="snippet",
            allThreadsRelatedToChannelId=channel_id,
            maxResults=20,
            order="time"
        ).execute()
    except Exception as e:
        print("✅ Yeni API ayarlandı → Yorum tarama şu an kapalı (yorum listesi kota).")
        log_yaz(f"YORUM TARAYICI KAPALI (threads): {e}")
        YORUM_TARAMA_KAPALI = True
        return

    items = resp.get("items", [])
    if not items:
        print("ℹ️ Yeni yorum bulunamadı.")
        return

    for item in items:
        top = item["snippet"]["topLevelComment"]["snippet"]
        author_channel_id = top.get("authorChannelId", {}).get("value")
        if author_channel_id == channel_id:
            continue

        text = top.get("textDisplay", "").strip()
        if not text:
            continue

        video_id = item["snippet"].get("videoId")
        video_url = f"https://www.youtube.com/watch?v={video_id}" if video_id else "(video bilinmiyor)"

        print("===================================")
        print("🎥 Video:", video_url)
        print("💬 Yorum:", text)

        reply = ai_generate_reply(text, video_url, memory)
        print("\n🤖 Önerilen Cevap:\n", reply, "\n")

        choice = input("[E]vet → Beğendim / [S]kip / [Q] → Çıkış: ").strip().lower()

        if choice == "q":
            break

        if choice == "e":
            memory.append({
                "comment": text,
                "reply": reply,
                "video_url": video_url,
                "time": datetime.now().isoformat()
            })
            save_comment_memory(memory)
            print("✅ Bu cevap hafızaya alındı.")
            print("ℹ️ YouTube Studio'dan yoruma girip bu metni kopyalayıp yapıştırabilirsin.\n")
        else:
            print("⏭ Atlandı.\n")

# ===================== MAIN =====================

def main():
    clear()
    print("🚀 SALAMANDRA RECORDS AUTO UPLOADER\n")

    youtube = get_youtube_service()
    existing = get_existing_titles(youtube)

    while True:
        print("1 = Tek Video / Playlist")
        print("2 = Yorumları Tara (AI Öneri)")
        print("Q = Çıkış")
        c = input("Seçim: ").lower()

        if c == "1":
            url = input("YouTube Video veya Playlist Link: ").strip()
            if not url:
                continue

            playlist_id = None

            if "playlist" in url:
                playlist_title = get_playlist_title_from_url(url)
                print(f"🎼 Playlist bulundu: {playlist_title}")

                playlist_id = ensure_playlist_by_name(youtube, playlist_title)

                urls = get_playlist_video_urls(url)
                print(f"🎼 Toplam video: {len(urls)}\n")
            else:
                urls = [url]

            for video_url in urls:
                try:
                    mp3, raw_title = download_mp3(video_url)

                    if raw_title.lower() in existing:
                        print("⏭ KANALDA AYNI BAŞLIK VAR, ATLANDI:", raw_title)
                        continue

                    clean_title = sadece_sarki_adi(raw_title)

                    print("🎨 Kapak hazırlanıyor...")
                    create_cover(clean_title)

                    merge_audio_with_template(mp3)
                    upload_video(youtube, raw_title, playlist_id)

                    existing.add(raw_title.lower())

                except Exception as e:
                    print("❌ HATA ama devam ediliyor:", e)
                    log_yaz(f"HATA: {e}")
                    temizle()

        elif c == "2":
            scan_comments_and_suggest(youtube)

        elif c == "q":
            break

if __name__ == "__main__":
    main()
