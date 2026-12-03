# scheduler.py - sends the Telegram reminders ON TIME from a background thread on the server.
# It does not need the Reminders page to be open, and it uses Indian time (servers run on UTC).
import threading, time
import requests
import streamlit as st
from notify import _token
from when_parse import now_ist, next_alert, fmt

CHECK_EVERY = 15      # seconds between checks

def _loop(state, token):
    while True:
        try:
            now = now_ist()
            with state["lock"]:
                jobs = list(state["jobs"].values())
            for j in jobs:
                hit = next_alert(j["due"], j["sent"], now)
                if not hit:
                    continue
                keys, label = hit
                text = f"{label}\n{j['text']}\nDue: {fmt(j['due'], j['has_time'])}"
                try:
                    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                      json={"chat_id": j["chat_id"], "text": text}, timeout=15)
                    ok = r.json().get("ok", False)
                except Exception:
                    ok = False
                if ok:                                   # only mark as sent when Telegram accepted it, otherwise retry
                    j["sent"].update(keys)
        except Exception:
            pass
        time.sleep(CHECK_EVERY)

@st.cache_resource
def _boot(token):
    """Created once per server. Starts the timer thread."""
    state = {"jobs": {}, "lock": threading.Lock()}
    if token:
        threading.Thread(target=_loop, args=(state, token), daemon=True).start()
    return state

def add_job(uid, chat_id, text, due, has_time, sent):
    """Registers a reminder. Calling it again for the same uid keeps the alerts already sent."""
    state = _boot(_token())
    with state["lock"]:
        state["jobs"].setdefault(uid, {"chat_id": chat_id, "text": text, "due": due, "has_time": has_time, "sent": set(sent)})

def remove_job(uid):
    state = _boot(_token())
    with state["lock"]:
        state["jobs"].pop(uid, None)
