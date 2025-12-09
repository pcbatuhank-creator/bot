# app.py — FINAL STABLE | Splash (GIF) → Video Background → GUI → bot.py

import tkinter as tk
import subprocess
import threading
import sys
import os
from PIL import Image, ImageTk, ImageSequence
import cv2

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# === DOSYALAR (SENDE OLANLAR) ===
SPLASH_GIF   = resource_path("yükleme.gif")
BG_VIDEO     = resource_path("arkaplan.mp4")
ICON_PNG     = resource_path("icon.png")

APP_NAME = "SALAMANDRA RECORDS"

# ========================
# ROOT
# ========================
root = tk.Tk()
root.withdraw()
root.title(APP_NAME)

try:
    root.iconphoto(True, tk.PhotoImage(file=ICON_PNG))
except:
    pass

# ========================
# SPLASH (GIF)
# ========================
def show_splash():
    if not os.path.exists(SPLASH_GIF):
        root.after(10, show_main_gui)
        return

    splash = tk.Toplevel(root)
    splash.overrideredirect(True)
    splash.configure(bg="black")

    w, h = 420, 236
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 2
    splash.geometry(f"{w}x{h}+{x}+{y}")

    frames = []
    gif = Image.open(SPLASH_GIF)
    for frame in ImageSequence.Iterator(gif):
        frame = frame.resize((w, h))
        frames.append(ImageTk.PhotoImage(frame))

    lbl = tk.Label(splash, bg="black")
    lbl.pack()

    def animate(i=0):
        lbl.configure(image=frames[i])
        splash.after(50, animate, (i + 1) % len(frames))

    animate()

    splash.after(1600, lambda: (splash.destroy(), root.after(10, show_main_gui)))

# ========================
# ANA GUI
# ========================
def show_main_gui():
    root.deiconify()
    root.configure(bg="black")
    root.resizable(False, False)

    gw, gh = 1000, 560
    x = (root.winfo_screenwidth() - gw) // 2
    y = (root.winfo_screenheight() - gh) // 2
    root.geometry(f"{gw}x{gh}+{x}+{y}")

    canvas = tk.Canvas(root, width=gw, height=gh)
    canvas.place(x=0, y=0)

    # VIDEO ARKAPLAN
    if os.path.exists(BG_VIDEO):
        cap = cv2.VideoCapture(BG_VIDEO)

        def video_loop():
            ret, frame = cap.read()
            if not ret:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = cap.read()

            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame = cv2.resize(frame, (gw, gh))
            imgtk = ImageTk.PhotoImage(Image.fromarray(frame))
            canvas.imgtk = imgtk
            canvas.create_image(0, 0, anchor="nw", image=imgtk)
            root.after(33, video_loop)

        video_loop()
    else:
        canvas.configure(bg="black")

    # ORTA PANEL
    panel = tk.Frame(root, bg="black")
    panel.place(relx=0.5, rely=0.5, anchor="center")

    tk.Label(panel, text="YouTube Auto Uploader", fg="white", bg="black",
             font=("Arial", 20, "bold")).pack(pady=6)

    entry = tk.Entry(panel, width=64, bg="#1c1c1c", fg="white", insertbackground="white")
    entry.pack(pady=12)

    status = tk.Label(panel, text="READY", fg="lime", bg="black")
    status.pack()

    log_box = tk.Text(panel, width=88, height=8, bg="#0a0a0a", fg="white")
    log_box.pack(pady=10)

    def log(msg):
        log_box.insert("end", msg + "\n")
        log_box.see("end")

    def run_bot():
        link = entry.get().strip()
        if not link:
            status.config(text="NO LINK", fg="red")
            return

        status.config(text="RUNNING...", fg="cyan")

        def worker():
            try:
                p = subprocess.Popen(
                    [sys.executable, resource_path("bot.py")],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True
                )
                p.stdin.write(link + "\n")
                p.stdin.flush()

                for line in p.stdout:
                    log(line.strip())

                p.wait()
                root.after(0, lambda: status.config(text="DONE ✅", fg="lime"))

            except Exception as e:
                log(str(e))
                root.after(0, lambda: status.config(text="ERROR", fg="red"))

        threading.Thread(target=worker, daemon=True).start()

    tk.Button(panel, text="BAŞLAT", bg="red", fg="white",
              font=("Arial", 12, "bold"), width=24,
              command=run_bot).pack(pady=6)

# ========================
# START
# ========================
if __name__ == "__main__":
    show_splash()
    root.mainloop()
