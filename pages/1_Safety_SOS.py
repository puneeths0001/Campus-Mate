# pages/1_Safety_SOS.py - SOS alert, live location every 5 minutes, and a chat with the parent on Telegram
import time
import streamlit as st
import pandas as pd
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
from theme import apply_theme
from ai import ask_gemini, parse_json
from notify import link_widget, send_message, send_location, update_live, parent_messages, clear_updates
from geo import watch_location
from when_parse import now_ist, IST

st.set_page_config(page_title="Safety | Campus Mate", page_icon="🚨", layout="wide")
apply_theme()
ss = st.session_state

@st.cache_resource
def shared():
    """Memory shared by every visitor while the server runs (used by the optional web parent view)."""
    return {"locations": [], "alerts": []}
box = shared()

# ---------- Optional web view for parents: open this page with ?parent=1 at the end of the link ----------
if st.query_params.get("parent"):
    st_autorefresh(interval=30000, key="parent_refresh")
    st.title("👨‍👩‍👧 Parent view")
    if box["alerts"]:
        a = box["alerts"][-1]
        st.error(f"🚨 EMERGENCY at {a['time']} ({a['reason']}). Map: {a['link']}")
    if box["locations"]:
        df = pd.DataFrame(box["locations"])
        st.metric("Last seen", df.iloc[-1]["time"])
        st.map(df[["lat", "lon"]])
        st.dataframe(df, use_container_width=True)
    else:
        st.info("The student has not shared location yet.")
    st.stop()

# ---------- Student view ----------
st.title("🚨 Safety")
st.write("**Step 0.** Connect your parent's Telegram (one time only).")
parent_ok = link_widget("parent", "Parent")

st.write("**Step 1.** Tap the button and allow location in your browser. After that it refreshes by itself every minute while this page is open.")
reading = watch_location(every=60)
if reading and reading.get("lat") is not None:
    ss.loc = reading                                    # remember the newest reading
loc = ss.get("loc")

def ago(seconds):
    seconds = int(max(0, seconds))
    return f"{seconds} s ago" if seconds < 90 else f"{seconds // 60} min ago"

if loc:
    st.caption(f"📍 {loc['lat']:.5f}, {loc['lon']:.5f} (±{loc['acc']:.0f} m) · updated {ago(time.time() - loc['ts'] / 1000)}")

def log_location(lat, lon):
    box["locations"].append({"time": f"{now_ist():%d %b %H:%M:%S}", "lat": lat, "lon": lon})

def push_location():
    """Moves the live pin in Telegram; starts a new live pin the first time. Returns (ok, error text)."""
    lat, lon = loc["lat"], loc["lon"]
    if update_live("parent", lat, lon):
        return True, ""
    ok, res = send_location("parent", lat, lon)
    return ok, ("" if ok else str(res))

share = st.toggle("Share my live location with my parents (sent every 5 minutes)")
if share:
    if not loc:
        st.warning("Waiting for your location. Tap '📍 Allow location' above and allow it in the browser.")
    elif not parent_ok:
        st.warning("Connect your parent's Telegram in Step 0 first.")
    else:
        due = time.time() - ss.get("last_sent", 0) >= 290          # about 5 minutes since the last send
        if due and loc["ts"] != ss.get("sent_ts"):
            ok, err = push_location()
            if ok:
                ss.last_sent, ss.sent_ts = time.time(), loc["ts"]
                log_location(loc["lat"], loc["lon"])
            else:
                st.error(f"Could not send to Telegram: {err}")
        if ss.get("last_sent"):
            when = datetime.fromtimestamp(ss.last_sent, IST)
            st.success(f"Sharing is on. Last sent to your parent at {when:%I:%M %p} (next one in about 5 minutes). "
                       "Keep this page open.")
        if loc and time.time() - loc["ts"] / 1000 > 180:
            st.warning("Your location has not refreshed for a few minutes. Keep this tab open and in front.")

def trigger_sos(reason):
    if not loc:
        st.error("Location is not available yet. Do Step 1 first.")
        return
    lat, lon = loc["lat"], loc["lon"]
    age = time.time() - loc["ts"] / 1000
    link = f"https://maps.google.com/?q={lat},{lon}"
    log_location(lat, lon)
    box["alerts"].append({"time": f"{now_ist():%d %b %H:%M:%S}", "reason": reason, "link": link})
    if parent_ok:
        old = f"\n(Location is {int(age // 60)} min old)" if age > 120 else ""
        ok, msg = send_message("parent", f"🚨 EMERGENCY! Your child needs help ({reason}).\nMap: {link}{old}")
        send_location("parent", lat, lon, track=False)          # its own pin, never replaced by the 5-minute updates
        if ok:
            st.error("SOS sent to your parent on Telegram.")
        else:
            st.warning(f"Alert saved but Telegram failed: {msg}")
    else:
        st.warning("Alert saved. Connect your parent's Telegram (Step 0) to send it.")

st.write("**Step 2.** In danger? Press the button.")
if st.button("🚨 SOS - I need help"):
    trigger_sos("SOS button")

st.write("**Or say the word 'help'** (record, then it is checked automatically):")
voice = st.audio_input("🎤 Say 'help'")
if voice and ss.get("last_voice") != voice.size:
    ss.last_voice = voice.size
    try:
        data = parse_json(ask_gemini('Listen to the audio. Reply ONLY with JSON {"help": true or false}. '
                                     'true if the person says help, save me, bachao or similar.',
                                     audio=voice.getvalue()))
        if data.get("help"):
            trigger_sos("voice: help")
        else:
            st.info("No emergency word heard.")
    except Exception as e:
        st.error(f"Could not check the audio: {e}")

# ---------- Chat with the parent (new messages from the parent appear by themselves every 10 seconds) ----------
st.divider()
st.subheader("💬 Chat with your parent")

@st.fragment(run_every=10)
def chat_panel():
    if not parent_ok:
        st.info("Connect your parent's Telegram in Step 0 to chat.")
        return
    if "thread" not in ss:
        ss.thread = []                                   # messages you sent: (unix time, text)
    thread_box = st.container()

    def send(text):
        ok, res = send_message("parent", f"👩‍🎓 {text}")
        if ok:
            ss.thread.append((time.time(), text))
        else:
            st.error(f"Could not send: {res}")

    q1, q2, q3, q4 = st.columns([1, 1, 1, 1])
    if q1.button("✅ I'm safe", key="q_safe"):
        send("I'm safe.")
    if q2.button("🚶 On my way", key="q_way"):
        send("I'm on my way.")
    if q3.button("📞 Call me", key="q_call"):
        send("Please call me when you can.")
    if q4.button("🧹 Clear chat", key="q_clear", help="Removes the old messages from this screen"):
        ss.thread = []
        ss.cleared_at = time.time()                      # hide everything older than now
        clear_updates()                                  # and stop Telegram from returning the old messages after a refresh
    with st.form("to_parent", clear_on_submit=True):
        msg = st.text_input("Type a message", placeholder="e.g. I reached the hostel safely", label_visibility="collapsed")
        if st.form_submit_button("Send to parent") and msg.strip():
            send(msg.strip())

    items = [(t, "me", x) for t, x in ss.thread] + [(t, "parent", x) for t, x in parent_messages("parent") if t > ss.get("cleared_at", 0)]
    with thread_box:
        if not items:
            st.caption("No messages yet. Your parent replies to the bot in Telegram and it shows up here.")
        for t, who, text in sorted(items)[-20:]:
            with st.chat_message("user" if who == "me" else "assistant", avatar=None if who == "me" else "👨‍👩‍👧"):
                st.write(text)
                st.caption(f"{datetime.fromtimestamp(t, IST):%I:%M %p}")
chat_panel()

st.caption("Limits: the page must stay open with location allowed (phones pause locked browsers). "
           "Always-on tracking in the background needs a mobile app (future scope).")
