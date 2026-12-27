import time

import pandas as pd
import plotly.express as px
import streamlit as st

from mqtt_client import HomeClient

st.set_page_config(page_title="Smart Home", page_icon="🏠", layout="wide")


@st.cache_resource
def get_client():
    return HomeClient()


home = get_client()


def send(**command):
    st.session_state.pending = (home.send(**command), time.time())


def on_off(value):
    return "روشن" if value else "خاموش"


with st.sidebar:
    st.header("تنظیمات")
    current = home.snapshot()[0].get("settings", {})
    with st.form("settings"):
        temp_on = st.number_input("دمای روشن‌شدن فن", value=float(current.get("tempOn", 28)))
        temp_off = st.number_input("دمای خاموش‌شدن فن", value=float(current.get("tempOff", 25)))
        temp_alert = st.number_input("دمای هشدار", value=float(current.get("tempAlert", 35)))
        dark = st.slider("آستانه تاریکی (ADC)", 0, 4095, int(current.get("dark", 3000)))
        timeout = st.number_input("تأخیر خاموشی چراغ (ثانیه)", 1, 3600, int(current.get("timeout", 15)))
        if st.form_submit_button("ارسال تنظیمات"):
            if temp_off >= temp_on:
                st.error("دمای خاموشی باید کمتر از دمای روشن‌شدن باشد.")
            elif not home.esp_online():
                st.error("ESP32 در دسترس نیست.")
            else:
                send(settings={"tempOn": temp_on, "tempOff": temp_off,
                               "tempAlert": temp_alert, "dark": dark, "timeout": timeout})

st.title("🏠 خانه هوشمند")


@st.fragment(run_every=2)
def live():
    state, data, history = home.snapshot()
    online = home.esp_online()

    if not home.connected:
        st.error("اتصال به MQTT Broker برقرار نیست.")
    elif not online:
        st.warning("به Broker وصل شدیم، اما ESP32 پاسخ نمی‌دهد. شبیه‌سازی Wokwi را اجرا کنید.")
    else:
        st.success("ESP32 متصل است.")

    pending = st.session_state.get("pending")
    if pending:
        cmd_id, sent_at = pending
        if state.get("ack") == cmd_id:
            if state.get("ok"):
                st.toast("ESP32 فرمان را تأیید کرد.")
            else:
                st.toast("ESP32 فرمان را رد کرد.")
            del st.session_state.pending
        elif time.time() - sent_at > 6:
            st.toast("تأییدی از ESP32 نرسید.")
            del st.session_state.pending
        else:
            st.info("در انتظار تأیید ESP32...")

    if not data:
        st.caption("هنوز داده‌ای دریافت نشده است.")
        return
    if not online:
        st.caption("مقادیر زیر آخرین داده دریافتی هستند و ممکن است قدیمی باشند.")

    temp, hum = data.get("temperature"), data.get("humidity")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("دما", "خطا" if temp is None else f"{temp:.1f} °C")
    c2.metric("رطوبت", "خطا" if hum is None else f"{hum:.1f} %")
    c3.metric("نور (ADC خام، بیشتر = تاریک‌تر)", data.get("light", "-"))
    c4.metric("حرکت", "تشخیص داده شد" if data.get("motion") else "ندارد")

    if state.get("alert"):
        st.error("هشدار: دما از حد مجاز بالاتر است!")

    c1, c2, c3 = st.columns(3)
    c1.metric("چراغ", on_off(state.get("light")))
    c2.metric("فن", on_off(state.get("fan")))
    c3.metric("حالت", "خودکار" if state.get("mode") == "auto" else "دستی")

    manual = state.get("mode") == "manual"
    b = st.columns(6)
    b[0].button("حالت Auto", on_click=send, kwargs={"mode": "auto"}, disabled=not online)
    b[1].button("حالت Manual", on_click=send, kwargs={"mode": "manual"}, disabled=not online)
    locked = not (online and manual)
    b[2].button("چراغ روشن", on_click=send, kwargs={"light": True}, disabled=locked)
    b[3].button("چراغ خاموش", on_click=send, kwargs={"light": False}, disabled=locked)
    b[4].button("فن روشن", on_click=send, kwargs={"fan": True}, disabled=locked)
    b[5].button("فن خاموش", on_click=send, kwargs={"fan": False}, disabled=locked)

    df = pd.DataFrame(history)
    st.plotly_chart(px.line(df, x="time", y=["temperature", "humidity"], title="دما و رطوبت"))
    st.download_button("دانلود تاریخچه (CSV)", df.to_csv(index=False), "history.csv")


live()
