import csv
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

try:
    from mqtt_client import HomeClient
except ImportError as error:
    tk.Tk().withdraw()
    messagebox.showerror("Smart Home", f"کتابخانه نصب نیست:\n{error}\n\npy -m pip install -r requirements.txt")
    raise SystemExit

WOKWI_URL = "https://wokwi.com/projects/484584794725901313"

root = tk.Tk()
root.title("خانه هوشمند")
root.resizable(False, False)
home = HomeClient()
pending = None  # (command id, time sent)


def send(**command):
    global pending
    pending = (home.send(**command), time.time())
    message.set("در انتظار تأیید ESP32...")


status = tk.Label(root, font=("Segoe UI", 12, "bold"), width=46, pady=8, fg="white")
status.pack(fill="x")

sensors = ttk.LabelFrame(root, text="سنسورها", padding=10)
sensors.pack(fill="x", padx=10, pady=5)
devices = ttk.LabelFrame(root, text="تجهیزات", padding=10)
devices.pack(fill="x", padx=10, pady=5)

values = {}
for box, items in (
    (sensors, [("temperature", "دما (°C)"), ("humidity", "رطوبت (%)"),
               ("light_raw", "نور (ADC، بیشتر = تاریک‌تر)"), ("motion", "حرکت")]),
    (devices, [("mode", "حالت"), ("light", "چراغ"), ("fan", "فن"), ("alert", "هشدار دما")]),
):
    for row, (key, title) in enumerate(items):
        values[key] = tk.StringVar(value="-")
        ttk.Label(box, text=title, width=28).grid(row=row, column=1, sticky="e")
        ttk.Label(box, textvariable=values[key], width=16, font=("Segoe UI", 11, "bold")).grid(row=row, column=0)

controls = ttk.Frame(root, padding=10)
controls.pack()
manual_buttons, online_buttons = [], []
for index, (text, command, group) in enumerate([
    ("حالت Auto", {"mode": "auto"}, online_buttons),
    ("حالت Manual", {"mode": "manual"}, online_buttons),
    ("چراغ روشن", {"light": True}, manual_buttons),
    ("چراغ خاموش", {"light": False}, manual_buttons),
    ("فن روشن", {"fan": True}, manual_buttons),
    ("فن خاموش", {"fan": False}, manual_buttons),
]):
    button = ttk.Button(controls, text=text, width=18, command=lambda c=command: send(**c))
    button.grid(row=index // 2, column=index % 2, padx=4, pady=4)
    group.append(button)


def save_history():
    history = home.snapshot()[2]
    if not history:
        messagebox.showinfo("Smart Home", "هنوز داده‌ای دریافت نشده است.")
        return
    path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
    if path:
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, ["time", "temperature", "humidity", "light", "motion"], extrasaction="ignore")
            writer.writeheader()
            writer.writerows(history)


ttk.Button(controls, text="باز کردن Wokwi", width=18,
           command=lambda: webbrowser.open(WOKWI_URL)).grid(row=3, column=0, padx=4, pady=4)
ttk.Button(controls, text="ذخیره تاریخچه", width=18,
           command=save_history).grid(row=3, column=1, padx=4, pady=4)

message = tk.StringVar()
ttk.Label(root, textvariable=message, padding=6).pack()


def refresh():
    global pending
    state, data, _ = home.snapshot()
    online = home.esp_online()

    if online:
        status.config(text="ESP32 متصل است", bg="#2e7d32")
    elif home.connected:
        status.config(text="ESP32 پاسخ نمی‌دهد (Wokwi را اجرا کنید)", bg="#b26a00")
    else:
        status.config(text="اتصال به Broker برقرار نیست", bg="#b3261e")

    def show(value, yes="روشن", no="خاموش"):
        return "-" if value is None else (yes if value else no)

    if data:
        for key, source in (("temperature", "temperature"), ("humidity", "humidity"), ("light_raw", "light")):
            value = data.get(source)
            values[key].set("خطا" if value is None else value)
        values["motion"].set(show(data.get("motion"), "دارد", "ندارد"))
    if state:
        values["mode"].set("خودکار" if state.get("mode") == "auto" else "دستی")
        values["light"].set(show(state.get("light")))
        values["fan"].set(show(state.get("fan")))
        values["alert"].set(show(state.get("alert"), "فعال!", "عادی"))

    for button in online_buttons:
        button.state(["!disabled"] if online else ["disabled"])
    for button in manual_buttons:
        button.state(["!disabled"] if online and state.get("mode") == "manual" else ["disabled"])

    if pending:
        if state.get("ack") == pending[0]:
            message.set("ESP32 فرمان را تأیید کرد." if state.get("ok") else "ESP32 فرمان را رد کرد.")
            pending = None
        elif time.time() - pending[1] > 6:
            message.set("تأییدی از ESP32 نرسید.")
            pending = None

    if not online and data:
        message.set("مقادیر نمایش‌داده‌شده قدیمی هستند.")
    root.after(500, refresh)


refresh()
root.mainloop()
