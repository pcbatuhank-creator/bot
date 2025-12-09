# ai_local.py — %100 ÜCRETSİZ GERÇEK YAPAY ZEKA (LLAMA 3) + YOUTUBE ANALİZ

import os
import subprocess
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
import pickle
from google.auth.transport.requests import Request
import re

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
CLIENT_SECRET_FILE = "client_secret.json"
DATA_TOKEN_FILE = "data_token_local_ai.pickle"

# ===================== GOOGLE LOGIN =====================
def get_credentials():
    creds = None
    if os.path.exists(DATA_TOKEN_FILE):
        with open(DATA_TOKEN_FILE, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                CLIENT_SECRET_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(DATA_TOKEN_FILE, "wb") as f:
            pickle.dump(creds, f)

    return creds


def get_youtube():
    creds = get_credentials()
    return build("youtube", "v3", credentials=creds)


# ===================== KANAL =====================
def get_channel_id(yt):
    res = yt.channels().list(part="id", mine=True).execute()
    return res["items"][0]["id"]


# ===================== VİDEO LİSTESİ =====================
def get_last_videos(yt, channel_id, max_results=15):
    videos = []
    res = yt.search().list(
        part="snippet",
        channelId=channel_id,
        maxResults=max_results,
        order="date",
        type="video"
    ).execute()

    for item in res["items"]:
        videos.append({
            "id": item["id"]["videoId"],
            "title": item["snippet"]["title"]
        })

    return videos


# ===================== VİDEO İSTATİSTİK =====================
def get_video_stats(yt, video_ids):
    stats = []
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i+50]
        res = yt.videos().list(
            part="statistics,contentDetails",
            id=",".join(chunk)
        ).execute()

        for item in res["items"]:
            stats.append({
                "id": item["id"],
                "views": int(item["statistics"].get("viewCount", 0)),
                "likes": int(item["statistics"].get("likeCount", 0)),
                "comments": int(item["statistics"].get("commentCount", 0))
            })

    return stats


# ===================== LOCAL AI ANALİZ (LLAMA 3) =====================
def analyze_with_llama(videos):
    text = ""
    for v in videos:
        text += f"""
Başlık: {v['title']}
İzlenme: {v['views']}
Beğeni: {v['likes']}
Yorum: {v['comments']}
---
"""

    prompt = f"""
Sen profesyonel bir YouTube gelir danışmanısın.
Aşağıda kanalımın son video verileri var.

Bana şunları yaz:
1) Kazandıran içerik türüm
2) Zaman kaybettiren video türleri
3) Haftalık ideal upload planı
4) 3 yeni viral içerik fikri
5) Başlık ve thumbnail sistemi

Veriler:
{text}
"""

    print("\n🧠 GERÇEK LOCAL AI (LLAMA 3) ANALİZ YAPIYOR...\n")

    process = subprocess.Popen(
        ["ollama", "run", "llama3"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    output, error = process.communicate(prompt)

    print(output)


# ===================== MAIN =====================
def main():
    print("🚀 ÜCRETSİZ GERÇEK YAPAY ZEKA (LLAMA 3) + YOUTUBE ANALİZ\n")

    yt = get_youtube()
    channel_id = get_channel_id(yt)
    print("📺 Kanal ID:", channel_id)

    videos = get_last_videos(yt, channel_id)
    ids = [v["id"] for v in videos]
    stats = get_video_stats(yt, ids)

    merged = []
    for v in videos:
        for s in stats:
            if v["id"] == s["id"]:
                merged.append({
                    "title": v["title"],
                    "views": s["views"],
                    "likes": s["likes"],
                    "comments": s["comments"]
                })

    analyze_with_llama(merged)


if __name__ == "__main__":
    main()
