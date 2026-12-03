# pages/6_Study_Buddy.py - chat AI: doubts, solutions, notes, flowcharts, quizzes, flashcards, PDF notes, last-night revision
import re, io, csv, json
import streamlit as st
import streamlit.components.v1 as components
from theme import apply_theme
from ai import chat_stream

st.set_page_config(page_title="Study Buddy | Campus Mate", page_icon="🧠", layout="wide")
apply_theme()
ss = st.session_state

SYSTEM = """You are Study Buddy, the AI tutor inside Campus Mate, for Indian engineering students (VTU).
Be friendly, clear and accurate. Explain simply first and go deeper when asked.
For problems, solve step by step and show the formulas. Write maths in LaTeX with $...$ or $$...$$.
For notes, use short headings and bullet points that are easy to revise before an exam.
For a flowchart, reply with Graphviz DOT inside a ```dot code block (at most 15 nodes) followed by one short sentence.
Start every DOT graph with exactly: digraph G { graph [bgcolor="transparent", rankdir=TB]; node [shape=box, style="rounded,filled", fillcolor="#CFC2FF", color="#7C5CFF", fontcolor="#0B0B0F", fontname="Helvetica"]; edge [color="#9A9AA5", fontcolor="#E8E8F0"];
Use rankdir=LR if the student asks for left to right.
For flashcards, reply with ONLY a ```flashcards code block holding a JSON array like [{"q": "question", "a": "short answer"}] (8 to 12 cards, short answers, no markdown inside the JSON), then one short sentence.
For a last-night revision sheet, make ONE page: key definitions, important formulas, must-remember points, likely VTU exam questions and quick memory tricks, as short bullets with bold keywords.
If the student attached a PDF of their notes, answer from it first and say clearly when something is not in the notes.
If you are not sure about something, say so instead of guessing. Keep answers focused."""

MODES = {   # what each button adds in front of the student's message
    "💬 Ask / Solve": "",
    "📝 Make notes": "Make short, exam-ready notes on this: ",
    "🔀 Flowchart": "Make a flowchart (Graphviz DOT) for this: ",
    "❓ Quiz me": "Quiz me on this with 5 questions, one at a time. Wait for my answer before the next question: ",
    "🗂 Flashcards": "Make flashcards (a ```flashcards JSON block) for this: ",
    "🌙 Last-night revision": "Make a ONE-PAGE last-night revision cheat sheet for these topics (use my attached notes if there are any): ",
}

POMO = """
<style>
body{margin:0;font-family:Inter,system-ui,sans-serif;color:#fff;text-align:center}
#m{font-size:12px;opacity:.8;letter-spacing:.1em;text-transform:uppercase}
#t{font-size:46px;font-weight:700;letter-spacing:-.02em;margin:2px 0 8px}
button{background:rgba(255,255,255,.18);border:1px solid rgba(255,255,255,.35);color:#fff;border-radius:999px;padding:6px 16px;cursor:pointer;margin:0 3px}
input{width:44px;border-radius:8px;border:1px solid rgba(255,255,255,.35);background:rgba(255,255,255,.1);color:#fff;padding:3px;text-align:center}
.r{margin-top:10px;font-size:12px;opacity:.9}
</style>
<div id="m">Focus</div><div id="t">25:00</div>
<div><button id="go">Start</button><button id="rs">Reset</button></div>
<div class="r">Focus <input id="f" type="number" value="25" min="1" max="120"> Break <input id="b" type="number" value="5" min="1" max="60"> min</div>
<div class="r" id="n">Sessions done: 0</div>
<script>
const $=id=>document.getElementById(id);
let phase="focus", left=25*60, timer=null, done=0, endAt=0;
function len(){return (parseInt($(phase==="focus"?"f":"b").value)||25)*60}
function show(){const m=Math.floor(left/60),s=left%60;$("t").textContent=String(m).padStart(2,"0")+":"+String(s).padStart(2,"0");$("m").textContent=phase==="focus"?"Focus":"Break"}
function beep(){try{const c=new (window.AudioContext||window.webkitAudioContext)();const o=c.createOscillator();o.connect(c.destination);o.frequency.value=880;o.start();setTimeout(()=>{o.stop();c.close()},700)}catch(e){}}
function tick(){left=Math.max(0,Math.round((endAt-Date.now())/1000));show();
  if(left===0){beep();if(phase==="focus"){done++;$("n").textContent="Sessions done: "+done;phase="break"}else{phase="focus"}
    left=len();endAt=Date.now()+left*1000;show()}}
$("go").onclick=()=>{if(timer){clearInterval(timer);timer=null;$("go").textContent="Resume"}
  else{endAt=Date.now()+left*1000;timer=setInterval(tick,500);$("go").textContent="Pause"}};
$("rs").onclick=()=>{clearInterval(timer);timer=null;phase="focus";left=len();$("go").textContent="Start";show()};
$("f").onchange=()=>{if(!timer&&phase==="focus"){left=len();show()}};
show();
</script>
"""

with st.sidebar:
    with st.expander("⏱ Pomodoro timer"):
        components.html(POMO, height=235)

if "chat" not in ss:
    ss.chat = []     # each message: role, text (shown), sent (what Gemini gets), imgs

def flashcards(body, key):
    """Shows flashcards as tap-to-reveal cards, with a CSV download that Anki can import."""
    try:
        # LaTeX like \frac or \beta would break the JSON: keep proper escapes (\\ \" \/), double every lone backslash
        fixed = re.sub(r'\\(\\|"|/)|\\', lambda m: m.group(0) if m.group(1) else "\\\\", body)
        cards = [(str(c["q"]), str(c["a"])) for c in json.loads(fixed)]
    except Exception:
        st.code(body)
        return
    st.caption(f"🗂 {len(cards)} flashcards. Tap a question to see the answer.")
    for i, (q, a) in enumerate(cards, 1):
        with st.expander(f"{i}. {q}"):
            st.markdown(a)
    buf = io.StringIO()
    csv.writer(buf).writerows(cards)
    st.download_button("⬇ Flashcards (CSV)", buf.getvalue().encode("utf-8-sig"), "flashcards.csv", "text/csv", key=f"fc_{key}")

def show(text, key):
    """Shows an answer. Flowchart code blocks are drawn as diagrams and flashcard blocks as cards."""
    parts = re.split(r"```(dot|graphviz|flashcards)\s*\n(.*?)```", text, flags=re.S)
    for i in range(0, len(parts), 3):
        if parts[i].strip():
            st.markdown(parts[i])
        if i + 2 < len(parts):
            kind, body = parts[i + 1], parts[i + 2].strip()
            if kind == "flashcards":
                flashcards(body, f"{key}_{i}")
            else:
                st.graphviz_chart(body, use_container_width=True)
                with st.expander("See the flowchart code"):
                    st.code(body)

head, side = st.columns([4, 1], vertical_alignment="bottom")
head.title("🧠 Study Buddy")
if side.button("🗑 New chat"):
    ss.chat = []
    st.rerun()

# ---- notes PDF ----
if "up_n" not in ss:
    ss.up_n = 0
notes = ss.get("notes")
with st.expander("📎 My notes (PDF)" + (f" · {notes[0]}" if notes else ""), expanded=not ss.chat and not notes):
    st.caption("Upload your notes or a textbook chapter. Then every question is answered from it (small files work best, under 15 MB).")
    up = st.file_uploader("Notes PDF", type=["pdf"], key=f"notes_up_{ss.up_n}", label_visibility="collapsed")
    if up:
        if up.size > 15 * 1024 * 1024:
            st.error("This PDF is bigger than 15 MB. Try a smaller part of it.")
        else:
            ss.notes = (up.name, up.getvalue())
            notes = ss.notes
    if notes:
        st.success(f"Using {notes[0]} for your questions.")
        if st.button("Remove notes"):
            ss.pop("notes", None)
            ss.up_n += 1
            st.rerun()
docs = [(notes[1], "application/pdf")] if notes else None

# quiz follow-ups: the mode goes back to normal after each message, so answers are not wrapped in "Quiz me..." again
if ss.pop("mode_reset", False):
    ss["mode"] = list(MODES)[0]
mode = st.radio("What do you want to do?", list(MODES), horizontal=True, key="mode")

if not ss.chat:
    st.caption("Ask a doubt, paste a question, attach a photo of a problem, or pick a mode above and paste your notes or topics.")

for idx, m in enumerate(ss.chat):
    with st.chat_message(m["role"]):
        for data, _ in m.get("imgs", []):
            st.image(data, width=260)
        if m["role"] == "assistant":
            show(m["text"], f"h{idx}")
            st.download_button("⬇ Save", m["text"], "study_buddy.md", key=f"dl_h{idx}")
        else:
            st.markdown(m["text"])

prompt = st.chat_input("Ask anything, or paste your notes...", accept_file=True,
                       file_type=["png", "jpg", "jpeg", "webp"])
if prompt:
    text = (prompt.text or "").strip()
    imgs = [(f.getvalue(), f.type or "image/png") for f in (prompt.files or [])]
    if not text and imgs:
        text = "Please solve or explain what is in this photo."
    if text:
        ss.chat.append({"role": "user", "text": text, "sent": MODES[mode] + text, "imgs": imgs})
        ss.mode_reset = True
        with st.chat_message("user"):
            for data, _ in imgs:
                st.image(data, width=260)
            st.markdown(text)
        with st.chat_message("assistant"):
            box, acc = st.empty(), ""
            box.markdown("*Thinking...*")
            new_idx = len(ss.chat)
            try:
                for piece in chat_stream(ss.chat, SYSTEM, notify=lambda m: box.markdown(f"*{m}*"), docs=docs):
                    acc += piece
                    box.markdown(acc + " ▌")
                box.empty()
                show(acc, f"n{new_idx}")                                     # flowchart / flashcard code becomes real visuals here
                st.download_button("⬇ Save", acc, "study_buddy.md", key=f"dl_n{new_idx}")
                ss.chat.append({"role": "assistant", "text": acc, "sent": acc})
            except Exception as e:
                box.empty()
                if acc:                                                      # keep the part that already arrived
                    show(acc, f"n{new_idx}")
                    ss.chat.append({"role": "assistant", "text": acc, "sent": acc})
                    st.warning("The answer stopped early. Ask me to continue if you need the rest.")
                else:
                    ss.chat.pop()                                            # forget the failed question so you can send it again
                    if "503" in str(e) or "UNAVAILABLE" in str(e):
                        st.error("Gemini is very busy right now. Wait a few seconds and send your message again.")
                    else:
                        st.error(f"Could not get an answer: {e}")
