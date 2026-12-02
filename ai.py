# ai.py - talks to Google Gemini using plain web requests (the "requests" library)
import base64, json, re, time, requests
import streamlit as st

# Models to try, best first. Google no longer gives the older 2.5 models to new accounts,
# so these are the current ones. "low thinking" makes answers start faster.
CANDIDATES = [
    ("gemini-3.5-flash-lite", {"thinkingConfig": {"thinkingLevel": "low"}}),   # fastest and cheapest
    ("gemini-3.8-flash", {"thinkingConfig": {"thinkingLevel": "low"}}),        # smarter, but often busier
    ("gemini-3.5-flash", {"thinkingConfig": {"thinkingLevel": "low"}}),
    ("gemini-3.6-flash", {"thinkingConfig": {"thinkingLevel": "low"}}),
]
BASE = "https://generativelanguage.googleapis.com/v1beta/models"

def get_key():
    """Key comes from secrets.toml, or from a box in the sidebar."""
    try:
        key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        key = ""
    if key:
        return key
    try:
        return st.sidebar.text_input("Gemini API key", type="password", key="gem_key")
    except Exception:                      # the box was already drawn in this run (duplicate widget)
        return st.session_state.get("gem_key", "")

def _need_key():
    key = get_key()
    if not key:
        raise RuntimeError("Add your Gemini API key (sidebar box or .streamlit/secrets.toml).")
    return key

@st.cache_data(ttl=3600, show_spinner=False)
def _available(key):
    """Asks Google which models this key can use. Returns a set of names, or an empty set if the question fails."""
    try:
        r = requests.get(BASE, headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=10)
        if r.status_code != 200:
            return set()
        return {m["name"].split("/")[-1] for m in r.json().get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])}
    except Exception:
        return set()

def _models(key):
    have = _available(key)
    chosen = [c for c in CANDIDATES if not have or c[0] in have]     # keep only models this key really has
    return chosen or CANDIDATES

def _body(contents, system, gen):
    body = {"contents": contents}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if gen:
        body["generationConfig"] = gen
    return body

def _fail(errors):
    return RuntimeError(" | ".join(errors[-3:]) or "Gemini did not answer.")

def _call(contents, system=None):
    """Sends the conversation to Gemini and waits for the whole answer. Busy model (503): wait, retry, then try the next model."""
    key = _need_key()
    errors = []
    for model, gen in _models(key):
        status, use_gen = None, True
        for attempt in range(2):
            try:
                r = requests.post(f"{BASE}/{model}:generateContent", headers={"x-goog-api-key": key},
                                  json=_body(contents, system, gen if use_gen else None), timeout=40)
                status = r.status_code
            except requests.Timeout:
                errors.append(f"{model}: no answer in time")
                break                                # too slow: try the next model
            except requests.RequestException as e:
                errors.append(f"{model}: network problem ({type(e).__name__})")
                time.sleep(1)
                continue
            if status == 200:
                try:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                except (KeyError, IndexError):
                    raise RuntimeError("Gemini gave no answer to that (it may have been blocked). Try rephrasing.")
                return "".join(p.get("text", "") for p in parts if not p.get("thought"))
            errors.append(f"{model}: {status} {r.text[:160]}")
            if status == 400 and gen and use_gen and "thinking" in r.text.lower():
                use_gen = False                      # this model dislikes the thinking setting: retry without it
                continue
            if status in (429, 500, 503):            # busy right now: wait a little and try again
                time.sleep(1.5 * (attempt + 1))
                continue
            break                                    # 404 (model not available) etc: go to the next model
        if status in (400, 401, 403):                # bad request or bad key: another model will not fix it
            raise _fail(errors)
    raise _fail(errors)

def stream_gemini(contents, system=None, notify=None):
    """Like _call, but gives the answer in small pieces as Gemini writes it, so the first words appear quickly.
    notify(text) is called with short progress messages such as 'Asking gemini-3.5-flash-lite...'."""
    key = _need_key()
    errors = []
    say = notify or (lambda text: None)
    for model, gen in _models(key):
        status, use_gen = None, True
        for attempt in range(2):
            say(f"Asking {model}..." if attempt == 0 else f"{model} is busy, trying again...")
            try:
                r = requests.post(f"{BASE}/{model}:streamGenerateContent?alt=sse", headers={"x-goog-api-key": key},
                                  json=_body(contents, system, gen if use_gen else None),
                                  timeout=(10, 30), stream=True)
                status = r.status_code
            except requests.Timeout:
                errors.append(f"{model}: no answer in time")
                say(f"{model} is too slow, switching model...")
                break                                # waited long enough: try the next model
            except requests.RequestException as e:
                errors.append(f"{model}: network problem ({type(e).__name__})")
                time.sleep(1)
                continue
            if status == 200:
                r.encoding = "utf-8"
                got = False
                for line in r.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    for cand in chunk.get("candidates", []):
                        for p in cand.get("content", {}).get("parts", []):
                            if p.get("text") and not p.get("thought"):
                                got = True
                                yield p["text"]
                if not got:
                    raise RuntimeError("Gemini gave no answer to that (it may have been blocked). Try rephrasing.")
                return
            errors.append(f"{model}: {status} {r.text[:160]}")
            if status == 400 and gen and use_gen and "thinking" in r.text.lower():
                use_gen = False
                continue
            if status in (429, 500, 503):
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        if status in (400, 401, 403):
            raise _fail(errors)
    raise _fail(errors)

def ask_gemini(prompt, audio=None, mime="audio/wav", files=None):
    """One question in, one answer out (optionally with an audio clip and/or files: [(bytes, mime)] such as a receipt photo)."""
    parts = [{"text": prompt}]
    if audio:   # audio is sent as base64 text so Gemini can listen to it
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}})
    for data, fmime in files or []:
        parts.append({"inline_data": {"mime_type": fmime, "data": base64.b64encode(data).decode()}})
    return _call([{"role": "user", "parts": parts}])

def _chat_contents(messages, docs=None):
    """messages: [{'role': 'user'|'assistant', 'sent': text, 'imgs': [(bytes, mime)]}]. Photos go only with the latest user message."""
    messages = messages[-16:]                       # remember the last 16 messages
    last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
    contents = []
    for i, m in enumerate(messages):
        parts = [{"text": m["sent"]}]
        for data, mime in m.get("imgs", []):
            if i == last_user:
                parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
            else:
                parts[0]["text"] += " (a photo was attached here)"
        if i == last_user and docs:                 # notes PDF: attached to the latest question every time
            parts = [{"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}} for data, mime in docs] + parts
        contents.append({"role": "user" if m["role"] == "user" else "model", "parts": parts})
    return contents

def chat_gemini(messages, system, docs=None):
    return _call(_chat_contents(messages, docs), system)

def chat_stream(messages, system, notify=None, docs=None):
    return stream_gemini(_chat_contents(messages, docs), system, notify)

def strip_fences(text):
    return re.sub(r"^```[a-zA-Z]*\n?|```$", "", text.strip(), flags=re.M).strip()

def parse_json(text):
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
