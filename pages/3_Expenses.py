# pages/3_Expenses.py - Expense tracker: voice entry, receipt scan, category budgets, bill splitting, CSV export
import re
import uuid
import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime
from theme import apply_theme, glass_table
from ai import ask_gemini, parse_json
from when_parse import today_ist

st.set_page_config(page_title="Expenses | Campus Mate", page_icon="💸", layout="wide")
apply_theme()
ss = st.session_state
head, side = st.columns([3, 1], vertical_alignment="bottom")
head.title("💸 Expense tracker")
limit = side.number_input("Monthly limit (₹)", min_value=0, value=5000, step=500)

COLS = ["Date", "Amount", "Category", "Payment method"]
BASE_CATS = ["Food", "Travel", "Books", "Recharge", "Rent", "Other"]
PAYS = ["UPI", "Cash", "Card"]

# session_state remembers data while the page is open (it resets on refresh)
if "expenses" not in ss:
    ss.expenses = pd.DataFrame(columns=COLS)
if "budgets" not in ss:
    ss.budgets = {}

def add_expense(d, amt, cat, pay):
    new = pd.DataFrame([[pd.Timestamp(d), float(amt), cat or "Other", pay]], columns=COLS)
    ss.expenses = new if ss.expenses.empty else pd.concat([ss.expenses, new], ignore_index=True)

def categories():
    extra = [c for c in ss.expenses["Category"].dropna().unique() if c not in BASE_CATS]
    return BASE_CATS + extra

def clean(data, source):
    """Turns what Gemini returned into a safe 'pending' expense that the student checks before adding."""
    try:
        amt = float(re.sub(r"[^\d.]", "", str(data.get("amount", 0))) or 0)
    except ValueError:
        amt = 0.0
    try:
        d = datetime.strptime(str(data.get("date")), "%Y-%m-%d").date()
    except ValueError:
        d = today_ist()
    pay = {"UPI": "UPI", "CASH": "Cash", "CARD": "Card"}.get(str(data.get("payment") or "UPI").strip().upper(), "UPI")
    return {"pid": uuid.uuid4().hex[:8], "source": source, "date": d, "amount": amt,
            "category": str(data.get("category") or "Other").strip().title(), "payment": pay}

SHAPE = ('Reply ONLY with JSON: {"amount": number in rupees, "category": one of Food, Travel, Books, Recharge, Rent, Other, '
         '"payment": one of UPI, Cash, Card, "date": "YYYY-MM-DD"}. Use UPI if the payment method is not clear.')

tab_add, tab_split = st.tabs(["➕ Add & track", "🤝 Split a bill"])

# ============================== TAB 1 ==============================
with tab_add:
    with st.form("add_expense", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns(4)
        d = c1.date_input("Date", today_ist(), format="DD/MM/YYYY")
        amt = c2.number_input("Amount (₹)", min_value=0.0, step=10.0)
        cat = c3.selectbox("Spent on", categories(), accept_new_options=True, placeholder="Pick or type your own")
        pay = c4.selectbox("Paid by", PAYS)
        if st.form_submit_button("Add expense") and amt > 0:
            add_expense(d, amt, cat, pay)

    # ---- quick add: speak it, or photograph the bill ----
    v1, v2 = st.columns(2)
    with v1.container(border=True):
        st.write("🎤 **Say it**")
        st.caption('For example: "spent 120 on lunch by UPI"')
        voice = st.audio_input("Say your expense", key="exp_voice", label_visibility="collapsed")
        if voice and ss.get("seen_voice") != voice.size:
            ss.seen_voice = voice.size
            try:
                with st.spinner("Listening..."):
                    text = ask_gemini(f"Today is {today_ist()}. A student said an expense out loud in this audio. {SHAPE}",
                                      audio=voice.getvalue())
                    ss.pending = clean(parse_json(text), "voice")
            except Exception as e:
                st.error(f"Could not understand that: {e}")
    with v2.container(border=True):
        st.write("🧾 **Scan a receipt**")
        st.caption("Upload or take a photo of a bill.")
        shot = st.file_uploader("Receipt photo", type=["png", "jpg", "jpeg", "webp"], key="exp_receipt",
                                label_visibility="collapsed")
        if shot and ss.get("seen_receipt") != f"{shot.name}-{shot.size}":
            ss.seen_receipt = f"{shot.name}-{shot.size}"
            try:
                with st.spinner("Reading the receipt..."):
                    text = ask_gemini(f"Today is {today_ist()}. This is a photo of a bill or receipt. Use the final TOTAL paid. "
                                      f"{SHAPE} Use the receipt's date if it shows one.",
                                      files=[(shot.getvalue(), shot.type or "image/jpeg")])
                    ss.pending = clean(parse_json(text), "receipt")
            except Exception as e:
                st.error(f"Could not read that receipt: {e}")

    p = ss.get("pending")
    if p:
        pid = p["pid"]
        opts = categories() + ([p["category"]] if p["category"] not in categories() else [])
        with st.container(border=True):
            st.write(f"**Check what I understood from your {p['source']}, then add it.**")
            c1, c2, c3, c4 = st.columns(4)
            pd_date = c1.date_input("Date", p["date"], format="DD/MM/YYYY", key=f"pd_d_{pid}")
            pd_amt = c2.number_input("Amount (₹)", min_value=0.0, value=float(p["amount"]), step=10.0, key=f"pd_a_{pid}")
            pd_cat = c3.selectbox("Spent on", opts, index=opts.index(p["category"]), accept_new_options=True, key=f"pd_c_{pid}")
            pd_pay = c4.selectbox("Paid by", PAYS, index=PAYS.index(p["payment"]), key=f"pd_p_{pid}")
            b1, b2, _ = st.columns([1, 1, 4])
            if b1.button("✅ Add", key=f"pd_add_{pid}"):
                if pd_amt > 0:
                    add_expense(pd_date, pd_amt, pd_cat, pd_pay)
                    ss.pending = None
                    st.rerun()
                else:
                    st.warning("The amount is 0. Please type the amount.")
            if b2.button("Discard", key=f"pd_no_{pid}"):
                ss.pending = None
                st.rerun()

    # ---- category budgets ----
    with st.expander("🎯 Category budgets (optional)"):
        st.caption("Set a monthly budget for a category. 0 means no budget.")
        bcols = st.columns(3)
        for i, c in enumerate(categories()):
            ss.budgets[c] = bcols[i % 3].number_input(f"{c} (₹)", min_value=0, value=int(ss.budgets.get(c, 0)),
                                                       step=100, key=f"bud_{c}")

    df = ss.expenses
    if df.empty:
        st.info("No expenses yet. Add your first one above.")
    else:
        dt, today = pd.to_datetime(df["Date"]), today_ist()
        this_month = df[(dt.dt.month == today.month) & (dt.dt.year == today.year)]
        spent = float(this_month["Amount"].sum())
        left = limit - spent
        m1, m2, m3 = st.columns(3)
        m1.metric("Spent this month", f"₹{spent:,.0f}")
        m2.metric("Limit", f"₹{limit:,.0f}")
        m3.metric("Left", f"₹{left:,.0f}")
        st.progress(min(spent / limit, 1.0) if limit else 1.0)
        if limit and spent > limit:
            st.error(f"Limit crossed by ₹{spent - limit:,.0f}. Cut spending for the rest of the month.")
        elif limit and spent > 0.8 * limit:
            st.warning("You have used more than 80% of your monthly limit.")

        budgets = {c: b for c, b in ss.budgets.items() if b > 0}
        if budgets:
            st.subheader("Category budgets this month")
            by_cat = this_month.groupby("Category")["Amount"].sum()
            for c, b in budgets.items():
                s = float(by_cat.get(c, 0))
                st.write(f"**{c}**: ₹{s:,.0f} of ₹{b:,.0f}")
                st.progress(min(s / b, 1.0))
                if s > b:
                    st.error(f"{c}: over budget by ₹{s - b:,.0f}.")
                elif s > 0.8 * b:
                    st.warning(f"{c}: you have used more than 80% of this budget.")

        a, b = st.columns(2)
        def glassfig(fig):   # dark, see-through charts with white text, whatever the viewer's device theme is
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font_color="#fff", margin=dict(t=50, l=10, r=10, b=10))
            return fig
        a.plotly_chart(glassfig(px.pie(df, values="Amount", names="Category", hole=0.45,
                                       title="Where the money went")), use_container_width=True, theme=None)
        b.plotly_chart(glassfig(px.bar(df.groupby("Payment method", as_index=False)["Amount"].sum(),
                                       x="Payment method", y="Amount", title="By payment method")),
                       use_container_width=True, theme=None)

        st.subheader("All expenses")
        export = df.copy()
        export["Date"] = pd.to_datetime(export["Date"]).dt.strftime("%d/%m/%Y")
        st.download_button("⬇ Download as CSV", export.to_csv(index=False).encode("utf-8-sig"),
                           file_name="campus_mate_expenses.csv", mime="text/csv")
        show = export.copy()
        show["Amount"] = show["Amount"].map(lambda v: f"₹{v:,.2f}")
        glass_table(show.iloc[::-1], right=["Amount"])   # newest first

# ============================== TAB 2 ==============================
with tab_split:
    st.write("Split a shared bill (rent, groceries, a trip) and see who pays whom.")
    people_txt = st.text_input("Everyone in the group (names with commas)", "Me, Ravi, Sneha", key="sp_people")
    people = list(dict.fromkeys(p.strip() for p in people_txt.split(",") if p.strip()))
    if len(people) < 2:
        st.info("Add at least two names.")
    else:
        tag = "|".join(people)            # keys change with the names, so old choices never clash with a new list
        c1, c2, c3 = st.columns(3)
        total = c1.number_input("Bill total (₹)", min_value=0.0, step=50.0, key="sp_total")
        payer = c2.selectbox("Who paid the bill?", people, key=f"sp_payer_{tag}")
        me = c3.selectbox("You are", people, key=f"sp_me_{tag}")
        shared = st.multiselect("Shared between", people, default=people, key=f"sp_shared_{tag}")
        how = st.radio("Split how?", ["Equally", "By exact amounts"], horizontal=True, key="sp_how")

        shares = {}
        if shared and how == "Equally":
            shares = {n: total / len(shared) for n in shared}
        elif shared:
            cols = st.columns(min(4, len(shared)))
            for i, n in enumerate(shared):
                shares[n] = cols[i % len(cols)].number_input(f"{n} (₹)", min_value=0.0, step=10.0, key=f"sp_ex_{n}_{tag}")
            diff = total - sum(shares.values())
            if abs(diff) > 0.5:
                st.warning(f"The amounts add up to ₹{sum(shares.values()):,.2f}, which is ₹{abs(diff):,.2f} "
                           f"{'less' if diff > 0 else 'more'} than the bill.")

        if total > 0 and shares:
            st.subheader("Who owes whom")
            owes = [(n, s) for n, s in shares.items() if n != payer and s > 0]
            if not owes:
                st.success(f"Nothing to settle. {payer} paid and carries the whole bill.")
            for n, s in owes:
                st.write(f"💸 **{n}** pays **{payer}** ₹{s:,.2f}")
            if me in shares and shares[me] > 0:
                st.info(f"Your own share is ₹{shares[me]:,.2f}.")
                e1, e2, e3, e4 = st.columns([2, 2, 2, 2], vertical_alignment="bottom")
                sp_cat = e1.selectbox("Add my share as", categories(), accept_new_options=True, key="sp_cat")
                sp_pay = e2.selectbox("Paid by", PAYS, key="sp_pay")
                sp_date = e3.date_input("Date", today_ist(), format="DD/MM/YYYY", key="sp_date")
                if e4.button("＋ Add my share to my expenses"):
                    add_expense(sp_date, shares[me], sp_cat, sp_pay)
                    st.success("Added. Open the 'Add & track' tab to see it.")
