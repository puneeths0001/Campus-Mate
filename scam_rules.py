# scam_rules.py - rule-based scam checker. Each rule adds risk points and a reason.
import re
from urllib.parse import urlparse

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "wa.me", "t.me"}
RISKY_TLDS = {"xyz", "top", "click", "tk", "ml", "ga", "cf", "gq", "work", "zip", "icu", "buzz", "rest", "online", "site", "link"}
BRANDS = {"paytm": ["paytm.com"], "phonepe": ["phonepe.com"], "sbi": ["sbi.co.in", "onlinesbi.sbi"],
          "hdfc": ["hdfcbank.com"], "icici": ["icicibank.com"], "google": ["google.com"],
          "amazon": ["amazon.in", "amazon.com", "amazonaws.com"], "linkedin": ["linkedin.com"],
          "microsoft": ["microsoft.com"], "instagram": ["instagram.com"], "whatsapp": ["whatsapp.com"],
          "vtu": ["vtu.ac.in"], "naukri": ["naukri.com"], "internshala": ["internshala.com"]}

# Rules run with re.S so "." also crosses line breaks (pasted emails have many lines)
TEXT_RULES = [  # (pattern, points, reason)
    (r"(registration|processing|security|training|kit|admission|joining|application|verification|certificate)\s*(fee|fees|deposit|charges?)"
     r"|\bpay\w*\b[^.\n]{0,30}\b(fee|fees|charges|deposit)\b", 30,
     "Asks you to pay a fee. Real internships and scholarships do not charge you."),
    (r"\b(pay|send|transfer|deposit|submit)\b[^.\n]{0,40}(rs\.?|₹|inr)\s*\d+"
     r"|(rs\.?|₹|inr)\s*\d+[^.\n]{0,40}(to (confirm|secure|reserve|book|receive|get|unlock|activate)|fee|charges)", 25,
     "Asks you to send money before you get anything."),
    (r"\brefundable\b", 10, "Mentions a 'refundable' payment, a common scam hook."),
    (r"no interview|without interview|direct selection|guaranteed (job|placement|selection|internship)|100% (job|placement)", 20,
     "Promises selection without an interview."),
    (r"urgent|immediately|last chance|limited seats|act now|within \d+ ?(hours|hrs|minutes)|expires (today|soon)|hurry", 10,
     "Uses pressure and urgency words."),
    (r"\botp\b|password|\bcvv\b|aadhaar|aadhar|pan card|bank details|card number|\bupi pin\b|account number", 25,
     "Asks for sensitive details (OTP, password, bank or ID details)."),
    (r"congratulations.*(selected|won|shortlisted)|lottery|prize|winner|lucky draw", 15, "Looks like a 'you won / you are selected' lure."),
    (r"verify your account|account (is |has been )?(suspended|blocked|locked)|\bkyc\b|update your (details|kyc|pan)", 20,
     "Threatens account blocking to make you click."),
    (r"work from home.*earn|earn\s*(rs\.?|₹)?\s*\d+.*(per|a|/) ?(day|hour|week)|part[- ]?time.*(earn|income)", 15,
     "Promises easy high earnings."),
    (r"(?:\$|usd|rs\.?|₹|inr|£|€)\s*\d[\d,]*(?:\s*(?:-|–|—|to)\s*(?:\$|usd|rs\.?|₹|inr|£|€)?\s*\d[\d,]*)?"
     r"\s*(?:/|per\s|a\s|each\s)\s*(?:day|hour|hr|week|daily)", 30,
     "Promises very high pay per day or hour. Real part-time jobs and internships do not pay like this."),
    (r"(reviewed|viewed|saw|found|came across|noticed) your (profile|resume|cv|linkedin)|your (profile|resume|cv) (caught|impressed|was shortlisted)|"
     r"you (have been|were) (selected|shortlisted|chosen)", 15,
     "Unexpected message saying they found your profile. Scammers send this to many people."),
    (r"(remote|work from home|\bwfh\b|online job).*(part[- ]?time|flexible|any ?time|your own (time|hours))|"
     r"(part[- ]?time|flexible (hours|timing|schedule)).*(remote|work from home|\bwfh\b)", 12,
     "Easy remote job with flexible hours, a common scam pitch."),
    (r"no experience (needed|required|necessary)|no (skills|qualification|degree) (needed|required)|anyone can (apply|join|earn)", 15,
     "Says no experience or skills are needed."),
    (r"(daily|weekly) (pay|payment|salary|payout)|paid (daily|weekly|instantly)|get paid (daily|instantly|today)", 12,
     "Promises instant or daily payment."),
    (r"whatsapp|telegram", 8, "Pushes you to chat on WhatsApp or Telegram."),
    (r"\b(gpay|google pay|phonepe|paytm|upi)\b", 8, "Asks for payment through a UPI or wallet app."),
    (r"click (on )?(the )?(link|here|below)|tap (the )?link", 8, "Pushes you to click a link."),
    (r"dear (customer|candidate|student|user|applicant)", 8, "Generic greeting, not your name."),
    (r"do not share|don't share|keep (this )?(confidential|secret)|don't tell", 10, "Asks you to keep it secret."),
]
FREE_MAIL = ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "rediffmail.com")

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.I)
# links typed without http or www, like bit.ly/abc or sbi-kyc.xyz/login (email domains after @ are skipped)
BARE_RE = re.compile(r"(?<![@\w./-])(?:[a-z0-9-]+\.)+(?:com|in|net|org|co|io|me|ly|gl|ee|xyz|top|click|tk|ml|ga|cf|gq|work|zip|icu|"
                     r"buzz|rest|info|online|site|link|app|live|shop|store|vip|pw)\b(?:/[^\s<>\"']*)?", re.I)
TRAIL = ".,;:!?)]}'\""

def extract_urls(text):
    """All links in the text, with or without http, with trailing punctuation removed."""
    found = [u.rstrip(TRAIL) for u in URL_RE.findall(text)]
    found += [u.rstrip(TRAIL) for u in BARE_RE.findall(URL_RE.sub(" ", text))]
    return list(dict.fromkeys(found))

def registered_domain(host):
    p = host.split(".")
    if len(p) >= 3 and len(p[-1]) == 2 and p[-2] in {"co", "com", "org", "gov", "ac", "edu", "nic"}:
        return ".".join(p[-3:])
    return ".".join(p[-2:])

def analyze_url(url):
    out = []
    u = urlparse(url if "://" in url else "http://" + url)
    host = (u.hostname or "").lower()
    reg = registered_domain(host)
    if url.lower().startswith("http://"): out.append((10, f"{host}: not using secure HTTPS."))
    if re.fullmatch(r"[\d.]+", host): out.append((30, f"{host}: uses a raw IP address instead of a name."))
    if "@" in u.netloc: out.append((25, f"{host}: has an '@' in the link, which hides the real site."))
    if "xn--" in host: out.append((25, f"{host}: uses look-alike (punycode) characters."))
    if host.count("-") >= 3: out.append((10, f"{host}: has many hyphens."))
    if len(host.split(".")) >= 5: out.append((10, f"{host}: has too many sub-domains."))
    if reg in SHORTENERS: out.append((15, f"{reg}: a short link hides the real destination."))
    if host.rsplit(".", 1)[-1] in RISKY_TLDS: out.append((15, f"{host}: ends with a TLD often used in scams."))
    if re.search(r"\.(exe|apk|scr|zip)$", u.path.lower()): out.append((20, "The link downloads a program file."))
    if re.search(r"(login|signin|verify|secure|update|kyc|claim|reward|bonus)", host) and reg not in SHORTENERS:
        out.append((10, f"{host}: the web address contains a pressure word like login, verify or claim."))
    labels = re.split(r"[^a-z0-9]+", host)
    for brand, official in BRANDS.items():
        # short names must be a whole word (sbi); longer names are also caught inside a word (paytmsecure)
        if (brand in labels or (len(brand) >= 5 and brand in host)) and reg not in official:
            out.append((35, f"{host}: pretends to be {brand} but is not its real site."))
    if len(url) > 100: out.append((5, "The link is unusually long."))
    return out

def analyze(text):
    """Returns (score 0-100, level, list of reasons)."""
    reasons = []
    for url in extract_urls(text):
        reasons += analyze_url(url)
    low = text.lower()
    for pattern, pts, why in TEXT_RULES:
        if re.search(pattern, low, re.S): reasons.append((pts, why))
    for mail in re.findall(r"[\w.+-]+@([\w.-]+\.\w+)", low):
        if mail in FREE_MAIL and re.search(r"intern|hiring|recruit|\bhr\b|scholarship|offer|job", low):
            reasons.append((12, f"A hiring or scholarship message from a free email ({mail}), not a company domain."))
    score = min(100, sum(p for p, _ in reasons))
    level = "Low risk" if score < 25 else "Medium risk" if score < 55 else "High risk"
    return score, level, [r for _, r in reasons]
