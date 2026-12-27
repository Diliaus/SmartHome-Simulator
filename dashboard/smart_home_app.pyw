import csv
import sqlite3
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import *

from mqtt_client import HomeClient

WOKWI_URL = "https://wokwi.com/projects/484584794725901313"
DB_PATH = Path(__file__).with_name("history.db")
BG, CARD, TEXT, MUTED = "#0f1724", "#1a2537", "#e8eef7", "#8fa0b8"
TEAL, AMBER, BLUE, RED = "#2dd4bf", "#fbbf24", "#60a5fa", "#f87171"

STYLE = f"""
* {{ color: {TEXT}; font-family: 'Segoe UI', 'DejaVu Sans'; font-size: 14px; }}
QMainWindow, QStackedWidget, QScrollArea, #page {{ background: {BG}; border: none; }}
#side {{ background: #0a101b; }}
#card {{ background: {CARD}; border-radius: 16px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 13px; border-radius: 10px; margin: 2px; }}
QListWidget::item:selected {{ background: {TEAL}; color: #06201d; }}
QPushButton {{ background: #2a3a55; border: none; border-radius: 10px; padding: 10px 18px; }}
QPushButton:hover {{ background: #35496b; }}
QPushButton:checked {{ background: {TEAL}; color: #06201d; }}
QPushButton:disabled {{ color: #5d6b82; background: #202c42; }}
QDoubleSpinBox, QSpinBox {{ background: #101a2b; border: 1px solid #33445f; border-radius: 8px; padding: 6px; }}
QTableWidget {{ background: {CARD}; border: none; gridline-color: #2a3a55; }}
QScrollBar:vertical {{ background: {BG}; width: 10px; }}
QScrollBar::handle:vertical {{ background: #33445f; border-radius: 5px; }}
QHeaderView::section {{ background: #22304a; border: none; padding: 8px; }}
"""


def label(text="", size=14, color=TEXT, bold=False):
    w = QLabel("\u200f" + text if text else "")  # keep Persian right-to-left
    w.setWordWrap(True)
    w.setStyleSheet(f"font-size:{size}px; color:{color}; font-weight:{700 if bold else 400}; background:transparent;")
    return w


def card(*widgets):
    frame = QFrame(objectName="card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(18, 16, 18, 16)
    for w in widgets:
        box.addWidget(w)
    return frame


class Gauge(QWidget):
    def __init__(self, title, unit, low, high, color):
        super().__init__()
        self.title, self.unit, self.low, self.high = title, unit, low, high
        self.color, self.value = QColor(color), None
        self.setMinimumSize(190, 190)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 24
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        p.setPen(QPen(QColor("#2a3a55"), 12, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 225 * 16, -270 * 16)
        if self.value is not None:
            part = max(0, min(1, (self.value - self.low) / (self.high - self.low)))
            p.setPen(QPen(self.color, 12, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 225 * 16, int(-270 * 16 * part))
        p.setPen(QColor(TEXT))
        p.setFont(QFont("Segoe UI", 22, QFont.Bold))
        text = "--" if self.value is None else f"{self.value:g}"
        p.drawText(r, Qt.AlignCenter, text)
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor(MUTED))
        p.drawText(r.adjusted(0, 62, 0, 62), Qt.AlignCenter, self.unit)
        p.drawText(r.adjusted(0, side - 26, 0, 8), Qt.AlignCenter, self.title)


class Chart(QWidget):
    def __init__(self, key, color):
        super().__init__()
        self.key, self.color, self.points = key, QColor(color), []
        self.setMinimumHeight(170)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        data = [h[self.key] for h in self.points if h.get(self.key) is not None]
        p.setPen(QColor(MUTED))
        if len(data) < 2:
            p.drawText(self.rect(), Qt.AlignCenter, "منتظر داده...")
            return
        low, high = min(data), max(data)
        p.drawText(QRectF(0, 0, self.width(), 20), Qt.AlignCenter,
                   f"کمینه {low:g}    میانگین {sum(data)/len(data):.1f}    بیشینه {high:g}    آخرین {data[-1]:g}")
        span = (high - low) or 1
        path = QPainterPath()
        for i, v in enumerate(data):
            pt = QPointF(8 + i * (self.width() - 16) / (len(data) - 1),
                         self.height() - 12 - (v - low) / span * (self.height() - 48))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setPen(QPen(self.color, 2.5))
        p.drawPath(path)


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.home = HomeClient()
        self.pending = None
        self.previous = {}
        self.settings_loaded = False
        self.db = sqlite3.connect(DB_PATH)
        self.db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, time TEXT, event TEXT, detail TEXT)")
        self.setWindowTitle("خانه هوشمند")
        self.resize(1100, 720)

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        side = QFrame(objectName="side")
        side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        sl.addWidget(label("🏠 خانه هوشمند", 19, TEAL, True))
        self.menu = QListWidget()
        sl.addWidget(self.menu)
        self.status = label("", 13)
        sl.addWidget(self.status)
        self.pages = QStackedWidget()
        layout.addWidget(side)
        layout.addWidget(self.pages)
        self.setCentralWidget(root)

        self.build_overview()
        self.build_control()
        self.build_charts()
        self.build_history()
        self.build_settings()
        self.build_guide()
        self.menu.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.menu.setCurrentRow(0)
        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def page(self, name, title, description):
        body = QWidget(objectName="page")
        box = QVBoxLayout(body)
        box.setContentsMargins(26, 22, 26, 22)
        box.setSpacing(14)
        box.addWidget(label(title, 24, TEXT, True))
        box.addWidget(label(description, 13, MUTED))
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(body)
        self.pages.addWidget(scroll)
        self.menu.addItem(name)
        return box

    def build_overview(self):
        box = self.page("نمای کلی", "نمای کلی خانه", "آخرین وضعیتی که ESP32 گزارش داده است.")
        self.g_temp = Gauge("دما", "°C", -40, 80, AMBER)
        self.g_hum = Gauge("رطوبت", "%", 0, 100, BLUE)
        self.g_light = Gauge("تاریکی", "ADC خام", 0, 4095, TEAL)
        row = QHBoxLayout()
        for g in (self.g_temp, self.g_hum, self.g_light):
            row.addWidget(card(g))
        box.addLayout(row)
        grid = QGridLayout()
        self.info = {}
        items = [("motion", "حرکت"), ("light", "چراغ"), ("fan", "فن"), ("alert", "هشدار دما"),
                 ("sensorOk", "سنسور دما"), ("mode", "حالت"), ("updated", "آخرین دریافت"), ("broker", "MQTT Broker")]
        for i, (key, title) in enumerate(items):
            self.info[key] = label("--", 18, TEXT, True)
            grid.addWidget(card(label(title, 12, MUTED), self.info[key]), i // 4, i % 4)
        box.addLayout(grid)
        box.addStretch()

    def build_control(self):
        box = self.page("کنترل", "کنترل تجهیزات",
                        "در حالت خودکار ESP32 تصمیم می‌گیرد. برای کنترل چراغ و فن، حالت دستی را انتخاب کنید.")
        self.mode_buttons, self.device_buttons = {}, {}
        row = QHBoxLayout()
        for mode, text in (("auto", "خودکار (Auto)"), ("manual", "دستی (Manual)")):
            b = QPushButton(text, checkable=True)
            b.clicked.connect(lambda _, m=mode: self.send(mode=m))
            self.mode_buttons[mode] = b
            row.addWidget(b)
        box.addLayout(row)
        for key, title, text in (
                ("light", "💡 چراغ اصلی", "LED زرد. در حالت خودکار با تاریکی و حرکت روشن می‌شود."),
                ("fan", "🌀 فن مجازی", "LED آبی. در حالت خودکار بر اساس دما و با هیسترزیس کار می‌کند.")):
            b = QPushButton("--", checkable=True)
            b.clicked.connect(lambda checked, k=key: self.send(**{k: checked}))
            self.device_buttons[key] = b
            box.addWidget(card(label(title, 18, TEXT, True), label(text, 13, MUTED), b))
        self.result = label("", 14, TEAL)
        box.addWidget(self.result)
        box.addStretch()

    def build_charts(self):
        box = self.page("نمودارها", "روند تغییرات", "داده‌های همین اجرا (حدود ۳۰ دقیقه آخر). زمان از چپ به راست است.")
        self.charts = []
        for key, title, color in (("temperature", "دما (°C)", AMBER), ("humidity", "رطوبت (%)", BLUE),
                                  ("light", "تاریکی (ADC)", TEAL)):
            chart = Chart(key, color)
            self.charts.append(chart)
            box.addWidget(card(label(title, 15, color, True), chart))

    def build_history(self):
        box = self.page("تاریخچه", "تاریخچه تغییرات",
                        "هر تغییر با تاریخ و ساعت در history.db ذخیره می‌شود. ۲۰۰ مورد آخر نمایش داده می‌شود.")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["زمان", "رویداد", "مقدار"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(440)
        box.addWidget(self.table)
        export = QPushButton("خروجی CSV")
        export.clicked.connect(self.export)
        box.addWidget(export)
        self.load_history()

    def build_settings(self):
        box = self.page("تنظیمات", "تنظیمات منطق خودکار",
                        "مقادیر روی ESP32 اعمال می‌شوند و با ریست آن به پیش‌فرض برمی‌گردند.")
        self.inputs = {}
        for key, title, low, high, value in (
                ("tempOn", "دمای روشن‌شدن فن (°C)", -40, 80, 28.0),
                ("tempOff", "دمای خاموش‌شدن فن (°C)", -40, 80, 25.0),
                ("tempAlert", "دمای هشدار (°C)", -40, 80, 35.0),
                ("dark", "آستانه تاریکی (ADC، بالاتر = تاریک‌تر)", 0, 4095, 3000),
                ("timeout", "تأخیر خاموشی چراغ (ثانیه)", 1, 3600, 15)):
            spin = QDoubleSpinBox() if isinstance(value, float) else QSpinBox()
            spin.setRange(low, high)
            spin.setValue(value)
            self.inputs[key] = spin
            box.addWidget(card(label(title, 13, MUTED), spin))
        self.apply = QPushButton("ارسال به ESP32")
        self.apply.clicked.connect(self.send_settings)
        box.addWidget(self.apply)
        self.settings_result = label("", 14, TEAL)
        box.addWidget(self.settings_result)

    def build_guide(self):
        box = self.page("راهنما", "برنامه چگونه کار می‌کند؟", "از سنسور تا صفحه، قدم به قدم.")
        for title, text in (
                ("۱. سنسورها", "DHT22 دما و رطوبت، LDR روشنایی و PIR حرکت را اندازه می‌گیرد. PIR حضور دائمی را تشخیص نمی‌دهد."),
                ("۲. ESP32", "سنسورها را می‌خواند و تصمیم می‌گیرد؛ بنابراین با بسته‌شدن برنامه هم منطق خودکار ادامه دارد."),
                ("۳. MQTT", "ESP32 داده را Publish (ارسال) و برنامه آن را Subscribe (اشتراک) می‌کند. Broker پیام‌ها را می‌رساند."),
                ("۴. تأیید فرمان", "هر فرمان شناسه دارد. برنامه فقط بعد از برگشت همان شناسه از ESP32 آن را تأییدشده می‌داند."),
                ("۵. کنترل فن", "بالاتر از دمای روشن‌شدن، روشن؛ در دمای خاموشی یا پایین‌تر، خاموش؛ بین این دو بدون تغییر."),
                ("۶. کنترل چراغ", "تاریکی و حرکت چراغ را روشن می‌کند؛ پس از آخرین حرکت و گذشت زمان تنظیم‌شده خاموش می‌شود."),
                ("۷. محدودیت‌ها", "Broker عمومی و بدون رمز است. ADC خام معادل Lux نیست و LED آبی موتور واقعی نیست.")):
            box.addWidget(card(label(title, 16, TEAL, True), label(text)))
        b = QPushButton("باز کردن شبیه‌سازی Wokwi")
        b.clicked.connect(lambda: webbrowser.open(WOKWI_URL))
        box.addWidget(b)

    def send(self, **command):
        if self.home.esp_online():
            self.pending = (self.home.send(**command), time.time())
            self.show_result("در انتظار تأیید ESP32...")
        self.refresh()

    def send_settings(self):
        values = {k: w.value() for k, w in self.inputs.items()}
        if values["tempOff"] >= values["tempOn"]:
            self.show_result("دمای خاموشی باید کمتر از دمای روشن‌شدن باشد.")
        else:
            self.send(settings=values)

    def show_result(self, text):
        self.result.setText(text)
        self.settings_result.setText(text)

    def log(self, event, detail):
        with self.db:
            self.db.execute("INSERT INTO events(time,event,detail) VALUES(?,?,?)",
                            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), event, detail))
        self.load_history()

    def load_history(self):
        rows = self.db.execute("SELECT time,event,detail FROM events ORDER BY id DESC LIMIT 200").fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(value))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره", "history.csv", "CSV (*.csv)")
        if path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["time", "event", "detail"])
                w.writerows(self.db.execute("SELECT time,event,detail FROM events ORDER BY id"))

    def watch(self, key, value, title, text):
        if key in self.previous and self.previous[key] != value or key not in self.previous:
            self.previous[key] = value
            self.log(title, text)

    def refresh(self):
        state, data, history = self.home.snapshot()
        online = self.home.esp_online()
        self.status.setText("● ESP32 متصل" if online else "● ESP32 قطع")
        self.status.setStyleSheet(f"color:{TEAL if online else RED}")
        self.watch("online", online, "اتصال ESP32", "متصل" if online else "قطع")

        def yes(v, a="روشن", b="خاموش"):
            return "--" if v is None else (a if v else b)

        mode = {"auto": "خودکار", "manual": "دستی"}.get(state.get("mode"), "--")
        texts = {"motion": yes(data.get("motion"), "تشخیص داده شد", "ندارد"),
                 "light": yes(state.get("light")), "fan": yes(state.get("fan")),
                 "alert": yes(state.get("alert"), "فعال", "عادی"),
                 "sensorOk": yes(state.get("sensorOk"), "سالم", "خطا"), "mode": mode}
        for key, text in texts.items():
            self.info[key].setText(text)
        self.info["broker"].setText("متصل" if self.home.connected else "قطع")
        if history:
            stale = "" if online else " (قدیمی)"
            self.info["updated"].setText(history[-1]["time"].strftime("%H:%M:%S") + stale)

        if online:
            for key, title in (("motion", "حرکت"), ("light", "چراغ"), ("fan", "فن"),
                               ("alert", "هشدار دما"), ("sensorOk", "سنسور دما"), ("mode", "حالت")):
                if texts[key] != "--":
                    self.watch(key, texts[key], title, texts[key])
            for key, title, step in (("temperature", "دما", 1), ("humidity", "رطوبت", 5)):
                v = data.get(key)
                old = self.previous.get(key)
                if v is not None and (old is None or abs(v - old) >= step):
                    self.previous[key] = v
                    self.log(title, f"{v:g}")

        for gauge, key in ((self.g_temp, "temperature"), (self.g_hum, "humidity"), (self.g_light, "light")):
            gauge.value = data.get(key)
            gauge.update()
        for chart in self.charts:
            chart.points = history
            chart.update()

        for m, b in self.mode_buttons.items():
            b.setEnabled(online)
            b.setChecked(state.get("mode") == m)
        for key, b in self.device_buttons.items():
            b.setEnabled(online and state.get("mode") == "manual")
            b.setChecked(bool(state.get(key)))
            b.setText("روشن است" if state.get(key) else "خاموش است")
        self.apply.setEnabled(online)

        if state.get("settings") and not self.settings_loaded:
            for key, value in state["settings"].items():
                if key in self.inputs:
                    w = self.inputs[key]
                    w.setValue(float(value) if isinstance(w, QDoubleSpinBox) else int(value))
            self.settings_loaded = True

        if self.pending:
            if state.get("ack") == self.pending[0]:
                self.show_result("ESP32 فرمان را تأیید کرد." if state.get("ok") else "ESP32 فرمان را رد کرد.")
                self.pending = None
            elif time.time() - self.pending[1] > 6:
                self.show_result("تأییدی از ESP32 نرسید.")
                self.pending = None


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(STYLE)
    window = App()
    window.show()
    sys.exit(app.exec())
