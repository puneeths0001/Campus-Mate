# pages/5_CGPA.py - final marks per subject -> grades, SGPA, tips; plus CIE+SEE calculator, target planner and trend chart
import math
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from theme import apply_theme, glass_table

st.set_page_config(page_title="CGPA | Campus Mate", page_icon="📊", layout="wide")
apply_theme()
ss = st.session_state
st.title("📊 SGPA / CGPA planner")
st.caption("VTU engineering · 10-point scale · SGPA = Σ(credits × grade points) ÷ Σ credits")

# VTU 10-point scale (2022 / 2025 scheme). Grade points are fixed; the marks needed for each grade can be edited below.
POINTS = {"O": 10, "A+": 9, "A": 8, "B+": 7, "B": 6, "C": 5, "P": 4, "F": 0}
DEFAULT_FROM = {"O": 90, "A+": 80, "A": 70, "B+": 60, "B": 55, "C": 50, "P": 40}

with st.expander("VTU grade scale: marks → grade (2022 / 2025 scheme, editable)"):
    st.caption("These are the usual VTU cut-offs. If your scheme document shows different numbers, change them here.")
    cols = st.columns(4)
    scale = {"F": 0}
    for i, g in enumerate(DEFAULT_FROM):
        scale[g] = cols[i % 4].number_input(f"{g} from", min_value=0, max_value=100, value=DEFAULT_FROM[g], key=f"sc_{g}")

def grade_of(marks):
    for g in POINTS:                      # from the best grade down
        if marks >= scale[g]:
            return g
    return "F"

def next_grade(g):
    keys = list(POINTS)
    i = keys.index(g)
    return keys[i - 1] if i > 0 else None

def glassfig(fig):   # dark, see-through charts with white text
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font_color="#fff", margin=dict(t=50, l=10, r=10, b=10))
    return fig

# ---------- CIE + SEE calculator ----------
with st.expander("🧮 CIE + SEE calculator (find your final marks, or what you need in the exam)"):
    st.caption("VTU adds CIE (internals, out of 50) and SEE (the exam, written out of 100 and halved to 50). "
               "Usual rule: at least 35 out of 100 in the SEE and at least 40 out of 100 in total. "
               "Check your scheme document and edit the numbers if yours differ.")
    a, b, c = st.columns(3)
    cie = a.number_input("Your CIE marks (out of 50)", 0, 50, 40, key="cs_cie")
    see_min = b.number_input("Minimum SEE (out of 100)", 0, 100, 35, key="cs_seemin")
    tot_min = c.number_input("Minimum total (out of 100)", 0, 100, 40, key="cs_totmin")
    what = st.radio("I want to...", ["Find my final marks (I have my SEE marks)", "Find the SEE marks I need for a grade"],
                    horizontal=True, key="cs_what")
    if what.startswith("Find my final"):
        see = st.number_input("SEE marks you got (out of 100)", 0, 100, 60, key="cs_see")
        total = cie + see / 2
        final = int(total + 0.5)                                   # rounded to a whole mark
        passed = see >= see_min and final >= tot_min
        m1, m2, m3 = st.columns(3)
        m1.metric("CIE + SEE (halved)", f"{total:.1f} / 100")
        m2.metric("Final marks", f"{final}")
        m3.metric("Grade", grade_of(final) if passed else "F")
        if passed:
            st.success(f"Pass. Type {final} as the final marks for this subject in the table below.")
        elif see < see_min:
            st.error(f"Not a pass: the SEE is {see}, and at least {see_min} out of 100 is needed in the exam itself.")
        else:
            st.error(f"Not a pass: the total is {final}, and at least {tot_min} is needed.")
    else:
        rows = []
        for g in POINTS:
            if g == "F":
                continue
            need = max(see_min, math.ceil(2 * (max(scale[g], tot_min) - cie)))
            rows.append({"Grade": f"{g} ({POINTS[g]} pts)", "Total needed": max(scale[g], tot_min),
                         "SEE needed (out of 100)": str(need) if need <= 100 else "Not possible"})
        glass_table(pd.DataFrame(rows), right=["Total needed", "SEE needed (out of 100)"])
        st.caption("These are the SEE marks out of 100 (the exam paper), not the halved marks.")

# ---------- subjects table ----------
if "subjects_m" not in ss:
    first = [("Maths", 4, 68), ("Physics", 3, 82), ("Programming", 4, 75), ("English", 2, 85)]
    ss.subjects_m = [{"id": i + 1, "Subject": n, "Credits": c, "Marks": m} for i, (n, c, m) in enumerate(first)]
    ss.sid_m = len(first)

st.write("Enter your **final marks out of 100** for each subject. Press **＋ Add subject** for more.")
head = st.columns([4, 2, 2, 2, 1])
for col, label in zip(head, ["Subject", "Credits", "Final marks", "Grade"]):
    col.caption(label)
for s in list(ss.subjects_m):
    c = st.columns([4, 2, 2, 2, 1], vertical_alignment="center")
    s["Subject"] = c[0].text_input("Subject", value=s["Subject"], key=f"m_sub_{s['id']}", label_visibility="collapsed")
    s["Credits"] = c[1].number_input("Credits", min_value=1, max_value=10, value=int(s["Credits"]),
                                     key=f"m_cr_{s['id']}", label_visibility="collapsed")
    s["Marks"] = c[2].number_input("Final marks", min_value=0, max_value=100, value=int(s["Marks"]),
                                   key=f"m_mk_{s['id']}", label_visibility="collapsed")
    g = grade_of(s["Marks"])
    c[3].markdown(f"**{g}** · {POINTS[g]} pts")          # the grade is worked out automatically
    if c[4].button("✕", key=f"m_rm_{s['id']}", help="Remove this subject"):
        ss.subjects_m.remove(s)
        st.rerun()
if st.button("＋ Add subject"):
    ss.sid_m += 1
    ss.subjects_m.append({"id": ss.sid_m, "Subject": "", "Credits": 3, "Marks": 60})
    st.rerun()

table = pd.DataFrame(ss.subjects_m)
table = table[table["Subject"].str.strip() != ""] if not table.empty else table
if table.empty:
    st.info("Add at least one subject.")
    st.stop()

table["Grade"] = table["Marks"].map(grade_of)
table["Points"] = table["Grade"].map(POINTS)
total_credits = table["Credits"].sum()
sgpa = (table["Credits"] * table["Points"]).sum() / total_credits
avg_marks = (table["Credits"] * table["Marks"]).sum() / total_credits
# SGPA you lose = how far this subject keeps your SGPA below a perfect 10
table["Lose"] = table["Credits"] * (10 - table["Points"]) / total_credits

m1, m2 = st.columns(2)
m1.metric("Your SGPA", f"{sgpa:.2f}")
m2.metric("Average marks (weighted by credits)", f"{avg_marks:.1f}")

# How many more marks lift each subject to the next grade, and what that adds to the SGPA (keyed by row, so repeated names are fine)
tips = {}
for i, r in table.iterrows():
    nxt = next_grade(r["Grade"])
    if nxt:
        tips[i] = {"Subject": r["Subject"], "nxt": nxt, "need": max(0, scale[nxt] - r["Marks"]),
                   "gain": r["Credits"] * (POINTS[nxt] - r["Points"]) / total_credits}

st.subheader("Where to improve")
worst = table.sort_values("Lose", ascending=False)
show = pd.DataFrame({
    "Subject": worst["Subject"], "Credits": worst["Credits"], "Marks": worst["Marks"], "Grade": worst["Grade"],
    "SGPA you lose": worst["Lose"].map(lambda v: f"{v:.2f}"),
    "To reach next grade": [f"+{tips[i]['need']} marks for {tips[i]['nxt']}" if i in tips else "Top grade" for i in worst.index],
})
glass_table(show, right=["Credits", "Marks", "SGPA you lose"])

top = worst.iloc[0]
if top["Lose"] > 0:
    st.success(f"Biggest loss: {top['Subject']} ({top['Credits']} credits) is costing you {top['Lose']:.2f} SGPA points.")
wins = [t for t in tips.values() if t["need"] > 0]
if wins:
    best = max(wins, key=lambda t: t["gain"] / t["need"])
    st.info(f"Quickest win: {best['need']} more marks in {best['Subject']} lifts it to {best['nxt']} "
            f"and adds {best['gain']:.2f} to your SGPA.")

# ---------- overall CGPA ----------
st.subheader("Your overall CGPA")
c1, c2 = st.columns(2)
old_cgpa = c1.number_input("CGPA before this semester", 0.0, 10.0, 7.5)
old_credits = c2.number_input("Credits completed before", 0, 300, 40)
cgpa = (old_cgpa * old_credits + sgpa * total_credits) / (old_credits + total_credits)
st.metric("New CGPA", f"{cgpa:.2f}")

# ---------- target planner ----------
st.subheader("🎯 Target CGPA planner")
done_credits = old_credits + total_credits
st.caption(f"After this semester you will have CGPA {cgpa:.2f} over {done_credits} credits. "
           "Choose the CGPA you want after the next semester.")
t1, t2 = st.columns(2)
next_credits = t1.number_input("Credits next semester", 1, 40, 22, key="tg_cr")
target = t2.number_input("CGPA you want after next semester", 0.0, 10.0, 8.5, step=0.1, key="tg_cg")
need = (target * (done_credits + next_credits) - cgpa * done_credits) / next_credits
best_possible = (cgpa * done_credits + 10 * next_credits) / (done_credits + next_credits)
if need > 10:
    st.error(f"Not possible in one semester. Even a perfect 10 SGPA only takes you to {best_possible:.2f}.")
elif need <= 0:
    st.success("You are already above this target. Even a very low SGPA next semester keeps you there.")
else:
    hint = next((g for g in reversed(list(POINTS)) if g != "F" and POINTS[g] >= need), None)
    st.metric("SGPA you need next semester", f"{need:.2f}")
    if hint:
        st.info(f"That is roughly {hint} grades ({POINTS[hint]} points) in every subject, about {scale[hint]}+ marks each.")

# ---------- trend chart ----------
st.subheader("📈 SGPA trend")
if "history" not in ss:
    ss.history = pd.DataFrame({"Semester": pd.Series(dtype="int64"), "SGPA": pd.Series(dtype="float64"),
                               "Credits": pd.Series(dtype="int64")})
h1, h2 = st.columns([1, 3], vertical_alignment="bottom")
sem_no = h1.number_input("Semester number", 1, 10, min(len(ss.history) + 1, 10), key="hist_sem")
if h2.button(f"＋ Save this semester's SGPA ({sgpa:.2f}) to the trend"):
    keep = ss.history[ss.history["Semester"] != sem_no]
    row = pd.DataFrame({"Semester": [int(sem_no)], "SGPA": [round(float(sgpa), 2)], "Credits": [int(total_credits)]})
    ss.history = pd.concat([keep, row], ignore_index=True).sort_values("Semester", ignore_index=True)
    st.rerun()
st.caption("You can also edit the table, or add rows for earlier semesters (select a row and press Delete to remove it).")
ss.history = st.data_editor(ss.history, num_rows="dynamic", hide_index=True, use_container_width=True,
                            column_config={"Semester": st.column_config.NumberColumn(min_value=1, max_value=10, step=1),
                                           "SGPA": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, format="%.2f"),
                                           "Credits": st.column_config.NumberColumn(min_value=1, max_value=60, step=1)})
hist = ss.history.dropna(subset=["Semester", "SGPA", "Credits"]).sort_values("Semester")
hist = hist[hist["Credits"] > 0]
if hist.empty:
    st.info("Save a semester above to see your trend.")
else:
    hist = hist.assign(CGPA=(hist["SGPA"] * hist["Credits"]).cumsum() / hist["Credits"].cumsum())
    xs = [f"Sem {int(s)}" for s in hist["Semester"]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=hist["SGPA"], mode="lines+markers+text", name="SGPA",
                             text=[f"{v:.2f}" for v in hist["SGPA"]], textposition="top center"))
    fig.add_trace(go.Scatter(x=xs, y=hist["CGPA"], mode="lines+markers", name="CGPA (running)", line=dict(dash="dot")))
    low = max(0, float(min(hist["SGPA"].min(), hist["CGPA"].min())) - 1)
    fig.update_yaxes(range=[low, 10.2], title="Grade points")
    fig.update_layout(title="SGPA and running CGPA by semester", legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(glassfig(fig), use_container_width=True, theme=None)
    if len(hist) >= 2:
        change = hist["SGPA"].iloc[-1] - hist["SGPA"].iloc[-2]
        st.caption(("📈 Up" if change > 0 else "📉 Down" if change < 0 else "➡ Same") +
                   f" {abs(change):.2f} compared with the previous semester.")
