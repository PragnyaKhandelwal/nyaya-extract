"""Field extraction for Indian court judgments.

Every field carries: value, confidence, method, evidence (page + quote), and the
alternatives that were rejected. The point of the exercise is the *confidence*
and the *alternatives*: a parser that returns an empty field is visible, one
that returns the wrong party at 0.9 is not.
"""
import re
from datetime import date

from . import textlayer

# ----------------------------------------------------------------------------- helpers

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
MON_ABBR = {m[:3]: i for m, i in MONTHS.items()}


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip(" \t,;:.-")


def _quote(s, width=200):
    s = _clean(s)
    return s[:width] + ("…" if len(s) > width else "")


def _mk(value, confidence, method, page, quote, alts=None, note=None):
    empty = value in (None, "", [])
    return {
        "value": value,
        "confidence": 0.0 if empty else round(max(0.0, min(1.0, confidence)), 2),
        "method": method,
        "evidence": {"page": page, "quote": _quote(quote)},
        "alternatives": alts or [],
        "note": note,
    }


def parse_date(raw):
    """Parse the date formats Indian judgments actually use. Returns ISO or None."""
    if not raw:
        return None
    s = _clean(raw)
    m = re.search(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})", s)
    if m:
        d, mo, y = (int(x) for x in m.groups())
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})", s)
    if m:
        d, mon, y = int(m.group(1)), m.group(2).lower()[:3], int(m.group(3))
        if mon in MON_ABBR:
            try:
                return date(y, MON_ABBR[mon], d).isoformat()
            except ValueError:
                return None
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        mon, d, y = m.group(1).lower()[:3], int(m.group(2)), int(m.group(3))
        if mon in MON_ABBR:
            try:
                return date(y, MON_ABBR[mon], d).isoformat()
            except ValueError:
                return None
    return None


# ----------------------------------------------------------------------------- court

COURTS = [
    (r"IN\s+THE\s+SUPREME\s+COURT\s+OF\s+INDIA", "supreme_court", "Supreme Court of India"),
    (r"IN\s+THE\s+HIGH\s+COURT\s+OF\s+DELHI", "delhi_high_court", "High Court of Delhi"),
    (r"IN\s+THE\s+HIGH\s+COURT\s+OF\s+JUDICATURE\s+AT\s+([A-Z][A-Za-z]+)", "high_court", None),
    (r"IN\s+THE\s+HIGH\s+COURT\s+OF\s+([A-Z][A-Za-z ]{2,30}?)\s+AT\s+", "high_court", None),
]


def extract_court(text, offsets):
    for pat, code, label in COURTS:
        m = re.search(pat, text)
        if m:
            page = textlayer.page_of(offsets, m.start())
            if label is None:
                label = f"High Court of {m.group(1).title()}"
            conf = 0.97 if page == 1 else 0.85
            return _mk(code, conf, "court heading phrase", page, m.group(0)), label
    return _mk(None, 0.0, "no court heading found", 1, ""), None


# ----------------------------------------------------------------------------- case number

# (regex, canonical code, human label). Dotted forms are allowed between letters
# because Indian courts write both "OMP" and "O.M.P.".
def _dotted(word):
    return r"\.?\s?".join(list(word))


CASE_TOKENS = [
    (r"O\.?\s?M\.?\s?P\.?\s*\(\s*ENF\.?\s*\)\s*\(\s*COMM\.?\s*\)", "commercial_execution", "OMP(ENF)(COMM)"),
    (r"O\.?\s?M\.?\s?P\.?\s*\(\s*I\s*\)\s*\(\s*COMM\.?\s*\)", "commercial_original_petition", "OMP(I)(COMM)"),
    (r"O\.?\s?M\.?\s?P\.?\s*\(\s*COMM\.?\s*\)", "commercial_original_petition", "OMP(COMM)"),
    (r"C\.?\s?S\.?\s*\(\s*COMM\.?\s*\)", "commercial_suit", "CS(COMM)"),
    (r"W\.?\s?P\.?\s*\(\s*C\s*\)", "writ_petition_civil", "W.P.(C)"),
    (r"W\.?\s?P\.?\s*\(\s*CRL\.?\s*\)", "writ_petition_criminal", "W.P.(CRL)"),
    (r"CM\s*\(\s*M\s*\)", "civil_misc_main", "CM(M)"),
    (r"SPECIAL\s+LEAVE\s+PETITION", "slp", "SLP"),
    (r"CIVIL\s+APPEAL", "civil_appeal", "Civil Appeal"),
    (r"CRIMINAL\s+APPEAL", "criminal_appeal", "Criminal Appeal"),
    (r"BAIL\s+APPLN\.?", "bail_application", "Bail Application"),
    (r"BAIL\s+APPLICATION", "bail_application", "Bail Application"),
    (r"WRIT\s+PETITION", "writ_petition", "Writ Petition"),
    (r"CRL\.?\s?M\.?\s?C\.?", "criminal_misc_case", "CRL.M.C."),
    (r"CRL\.?\s?A\.?", "criminal_appeal", "CRL.A."),
    (r"CRL\.?\s?REV\.?\s?P\.?", "criminal_revision", "CRL.REV.P."),
    (r"CRL\.?\s?W\.?", "criminal_writ", "CRL.W."),
    (r"ARB\.?\s?P\.?", "arbitration_petition", "ARB.P."),
    (r"O\.?\s?M\.?\s?P\.?", "original_misc_petition", "OMP"),
    (r"R\.?\s?F\.?\s?A\.?", "regular_first_appeal", "RFA"),
    (r"R\.?\s?S\.?\s?A\.?", "regular_second_appeal", "RSA"),
    (r"F\.?\s?A\.?\s?O\.?", "first_appeal_from_order", "FAO"),
    (r"MAC\.?\s?APP", "motor_accident_appeal", "MAC APP"),
    (r"M\.?\s?A\.?", "misc_application", "M.A."),
    (r"SLP", "slp", "SLP"),
    (r"CRLW", "criminal_writ", "CRLW"),
    (r"CMM", "criminal_misc", "CMM"),
    (r"CCP", "contempt_petition", "CCP"),
    (r"CONT\.?\s?CAS", "contempt_case", "Contempt"),
    (r"RCR", "criminal_revision", "RCR"),
    (r"C\.?\s?S\.?", "civil_suit", "CS"),
    (r"AA", "arbitration_appeal", "AA"),
    (r"BA", "bail_application", "BA"),
    (r"IA", "interlocutory_application", "IA"),
    (r"EX", "execution", "EX"),
]

PRIMARY_TYPES = {"civil_appeal", "criminal_appeal", "bail_application", "writ_petition_civil",
                 "writ_petition_criminal", "writ_petition", "criminal_misc_case",
                 "arbitration_petition", "commercial_original_petition", "commercial_execution",
                 "commercial_suit", "civil_misc_main", "regular_first_appeal",
                 "regular_second_appeal", "first_appeal_from_order", "civil_suit",
                 "original_misc_petition"}

_CASE_RE = re.compile(
    r"(?<![A-Za-z])(?P<type>" + "|".join(t for t, _, _ in CASE_TOKENS) + r")"
    r"\s*\.?\s*"
    r"(?:\(\s*(?:C|CRL\.?|CIVIL|CRIMINAL)\s*\)\s*)?"
    r"(?:NO(?:S)?\s*(?:\(\s*[Ss]\s*\))?\.?)?\s*"
    r"(?P<num>\d{1,6}(?:\s*[-–]\s*\d{1,6})?)\s*"
    r"(?:OF|/)\s*(?P<year>(?:19|20)\d{2})",
    re.IGNORECASE,
)


def _token_code(raw_type):
    t = re.sub(r"\s+", " ", raw_type.upper()).strip()
    for pat, code, _ in CASE_TOKENS:
        if re.fullmatch(pat, t, re.I):
            return code
    return "other"


def title_block(text, offsets):
    """Text between the court heading and the first VERSUS, i.e. the case caption."""
    m_court = None
    for pat, _, _ in COURTS:
        m_court = re.search(pat, text)
        if m_court:
            break
    start = m_court.end() if m_court else 0
    m_vs = re.search(r"\b(VERSUS|VERSES|V/S|VS\.?)\b", text[start:start + 3000])
    end = start + (m_vs.start() if m_vs else 1200)
    return start, end


def extract_case_number(text, offsets):
    tstart, tend = title_block(text, offsets)
    cands = []
    for m in _CASE_RE.finditer(text):
        code = _token_code(m.group("type"))
        num = re.sub(r"\s+", "", m.group("num")).replace("–", "-")
        year = m.group("year")
        label = next((lbl for pat, c, lbl in CASE_TOKENS if c == code), _clean(m.group("type")).title())
        value = f"{label} {num}/{year}"
        in_title = tstart <= m.start() <= tend
        score = 0.5
        if in_title:
            score += 0.32
        if m.start() < 1500:
            score += 0.06
        if code in PRIMARY_TYPES:
            score += 0.08
        if code == "slp":
            score -= 0.12
        if code in ("interlocutory_application", "execution"):
            score -= 0.15
        before = text[max(0, m.start() - 26):m.start()]
        if re.search(r"(\bIn\s*$|@\s*$|arising\s+out\s+of\s*$|\bwith\s*$)", before, re.I):
            score -= 0.10          # a subordinate reference, not this document's own number
        cands.append({"value": value, "code": code, "score": score,
                      "page": textlayer.page_of(offsets, m.start()),
                      "quote": text[max(0, m.start() - 25):m.end() + 8], "in_title": in_title,
                      "pos": m.start()})
    if not cands:
        return _mk(None, 0.0, "no case-number pattern matched", 1, ""), None

    best = {}
    for c in cands:
        key = (c["value"], c["in_title"])
        if key not in best or c["score"] > best[key]["score"]:
            best[key] = c
    ranked = sorted(best.values(), key=lambda c: (-c["score"], c["pos"]))
    top = ranked[0]
    first_in_caption = min((c["pos"] for c in ranked if c["in_title"]), default=None)
    if first_in_caption is not None and top["in_title"] and top["pos"] == first_in_caption:
        top["score"] = min(1.0, top["score"] + 0.05)
    others = [c for c in ranked[1:] if c["value"] != top["value"]]
    alts = [{"value": c["value"], "page": c["page"],
             "note": "title block" if c["in_title"] else "body"} for c in others[:4]]
    conf = top["score"]
    note = None
    if others and abs(others[0]["score"] - top["score"]) < 0.12:
        conf -= 0.12
        note = f"two candidates scored within 0.12: {top['value']} vs {others[0]['value']}"
    method = "case-number pattern in title block" if top["in_title"] else "case-number pattern in body"
    return _mk(top["value"], conf, method, top["page"], top["quote"], alts, note), top["code"]


# ----------------------------------------------------------------------------- parties

ROLE_WORDS = {
    "appellant": "petitioner", "appellants": "petitioner",
    "petitioner": "petitioner", "petitioners": "petitioner",
    "applicant": "petitioner", "applicants": "petitioner",
    "complainant": "petitioner", "plaintiff": "petitioner",
    "respondent": "respondent", "respondents": "respondent",
    "opposite party": "respondent", "defendant": "respondent",
    "accused": "respondent",
    "decree holder": "petitioner", "judgement debtor": "respondent",
    "judgment debtor": "respondent", "petitioner in person": "petitioner",
}

NOISE = re.compile(
    r"^(through|coram|hon'?ble|in\s+the|date\s+of|cnr|reserved|pronounced|order|judg?ment|order\(|j\s*u\s*d\s*g|appearance|for\s+the|advocate|advs?\.|counsel|mr\.|ms\.|mrs\.|dr\.|versus|vs\.?|v/s|page\s+\d|digitally|signing|signature|%|#|\+|\*|\$|\(|\)|\[|\])", re.I)

_META = re.compile(
    r"(\d{1,6}\s*[/-]\s*(?:19|20)\d{2}"
    r"|\bNO(?:S)?\.?\s*\d*\s*OF\s*(?:19|20)\d{2}"
    r"|\bCNR\b|Date\s+of\s+(?:Decision|Judg)|Reserved\s+on|Signing\s+Date"
    r"|JURISDICTION|COURT\s+OF|APPEAL\s+NO|PETITION\s+NO|APPLICATION\s+NO|SUIT\s+NO)", re.I)


def _name_above(lines, i, max_gap=6, max_lines=6):
    """Party names in Delhi HC PDFs sit above the '.....Petitioner' marker, often
    with blank lines in between and sometimes wrapped over two lines."""
    j = i - 1
    gap = 0
    while j >= 0 and not lines[j].strip() and gap < max_gap:
        j -= 1
        gap += 1
    parts = []
    while j >= 0 and len(parts) < max_lines:
        raw = lines[j]
        if not raw.strip():
            break
        cand = _clean_party(raw)
        if not cand or NOISE.match(cand) or _META.search(cand):
            break
        parts.insert(0, cand)
        j -= 1
    return " ".join(parts).strip()

_LEGAL_SUFFIX = re.compile(r"[\s.,]*(?:&\s*ORS?\.?|AND\s+ORS?\.?|&\s*ANR\.?|AND\s+ANR\.?)\s*$", re.I)


def _clean_party(s):
    s = _clean(s)
    s = re.sub(r"^[\d]+[\).\s]+", "", s)
    s = re.sub(r"^[#+*$%\s.…]+", "", s)
    s = re.sub(r"\s*(?:[.…]{2,}|…)\s*$", "", s)
    s = re.sub(r"^(?:M/s\.?|M/S\.?)\s*", "", s, flags=re.I)
    s = re.sub(r"\s*(?:[.…]{2,}|…)\s*(?:Appellant|Petitioner|Respondent|Applicant|Opposite Party)s?\s*$", "", s, flags=re.I)
    s = re.sub(r"\s+(?:APPELLANT|PETITIONER|RESPONDENT|APPLICANT)S?(?:\s*\(S\))?\s*$", "", s, flags=re.I)
    s = _LEGAL_SUFFIX.sub("", s)
    s = re.sub(r"\s+", " ", s).strip(" ,.;:-")
    if len(s) > 120:
        s = s[:120].rsplit(" ", 1)[0]
    return s


def extract_parties(text, offsets):
    head = text[:offsets[0][1]] if offsets else text
    lines = head.splitlines()
    role_re = re.compile(
        r"(?P<name>.*?)(?:\s*(?:[.…]{2,}|…)\s*|\s{3,})(?P<role>Appellant|Petitioner|Respondent|Applicant|"
        r"Complainant|Plaintiff|Defendant|Accused|Opposite Party|Decree Holder|Judg?ement Debtor)(?:s|\(S\))?\b", re.I)

    found = {"petitioner": [], "respondent": []}
    for i, ln in enumerate(lines):
        m = role_re.search(ln)
        if not m:
            continue
        role = ROLE_WORDS.get(_clean(m.group("role")).lower())
        if not role:
            continue
        name = _clean_party(m.group("name"))
        if re.fullmatch(r"(?i)(appellants?|petitioners?|respondents?|applicants?|accused|"
                        r"complainants?|plaintiffs?|defendants?|opposite party|decree holder|"
                        r"judg?ement debtors?)", name):
            name = ""
        above = _name_above(lines, i)
        if above and above.upper() not in name.upper():
            name = (above + " " + name).strip()
        elif len(name) < 3:
            name = above
        if role and name and len(name) >= 3:
            found[role].append({"name": name, "line": i, "quote": ln})

    method, conf_base = "role marker on page 1", 0.9
    if not found["petitioner"] or not found["respondent"]:
        vs_idx = None
        for i, ln in enumerate(lines):
            if re.fullmatch(r"\s*(versus|vs\.?|v/s|verses)\s*", ln, re.I):
                vs_idx = i
                break
        if vs_idx:
            def first_name(seq):
                for ln in seq:
                    c = _clean_party(ln)
                    if (len(c) > 3 and not NOISE.match(c)
                            and not re.search(r"\d{2}[./-]\d{2}[./-]\d{4}", c)
                            and sum(ch.isalpha() for ch in c) > 3):
                        return c, ln
                return None, None
            if not found["petitioner"]:
                n, q = first_name(reversed(lines[max(0, vs_idx - 14):vs_idx]))
                if n:
                    found["petitioner"].append({"name": n, "line": vs_idx, "quote": q})
                    method, conf_base = "position relative to VERSUS", 0.62
            if not found["respondent"]:
                n, q = first_name(lines[vs_idx + 1:vs_idx + 14])
                if n:
                    found["respondent"].append({"name": n, "line": vs_idx, "quote": q})
                    method, conf_base = "position relative to VERSUS", 0.62

    out = {}
    for role in ("petitioner", "respondent"):
        items = sorted(found[role], key=lambda x: x["line"])
        if not items:
            out[role] = _mk(None, 0.0, "no party found", 1, "")
            continue
        top = items[0]
        alts = [{"value": it["name"], "page": 1, "note": "also matched"} for it in items[1:3]]
        conf = conf_base
        if len(items) > 1 and items[1]["name"] != top["name"]:
            conf -= 0.1
        out[role] = _mk(top["name"], conf, method, 1, top["quote"], alts)
    return out


# ----------------------------------------------------------------------------- date

DATE_PATTERNS = [
    # explicit header fields: these really are the judgment's own date
    ("decision", r"(?:Date\s+of\s+Decision|Date\s+of\s+Judg?ment|Date\s+of\s+pronouncement|"
                 r"Pronounced\s+on|Delivered\s+on)\s*[:\-]?\s*"
                 r"([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4}|"
                 r"[0-9]{1,2}\s+[A-Za-z]{3,9},?\s+[0-9]{4})", 0.95),
    # "judgment dated 29.08.2018" in the body is almost always the *lower* court's
    # judgment or an order under challenge, not this judgment's date
    ("referenced", r"(?:Judg?ment|order|award)\s+dated\s*[:\-]?\s*"
                   r"([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4})", 0.4),
    ("reserved", r"(?:Reserved\s+on|Judg?ment\s+reserved\s+on)\s*[:\-]?\s*"
                 r"([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4})", -1),
    ("uploading", r"Date\s+of\s+Uploading\s*[:\-]?\s*([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4})", -1),
    ("signing", r"Signing\s+Date\s*:\s*([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4})", -1),
]

_SIG_DATE = re.compile(
    r"(?:(?:NEW\s+DELHI|DELHI)\s*[;,]?\s*)?"
    r"((?:JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)"
    r"\s+\d{1,2},?\s+\d{4})", re.I)


def extract_date(text, offsets):
    cands = []
    for kind, pat, weight in DATE_PATTERNS:
        for m in re.finditer(pat, text, re.I):
            iso = parse_date(m.group(1))
            if not iso:
                continue
            cands.append({"kind": kind, "iso": iso, "weight": weight, "pos": m.start(),
                          "page": textlayer.page_of(offsets, m.start()), "quote": m.group(0)})
    # signature-block date: the bench signs off with the date, sometimes 2-3 pages back
    tail_start = max(0, len(text) - 3000)
    for m in _SIG_DATE.finditer(text[tail_start:]):
        iso = parse_date(m.group(1))
        if iso:
            cands.append({"kind": "signature", "iso": iso, "weight": 0.82,
                          "pos": tail_start + m.start(),
                          "page": textlayer.page_of(offsets, tail_start + m.start()),
                          "quote": m.group(0)})

    positives = [c for c in cands if c["weight"] > 0]
    if not positives:
        for m in list(re.finditer(r"dated\s+([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4})", text, re.I))[-3:]:
            iso = parse_date(m.group(1))
            if iso:
                positives.append({"kind": "body-dated", "iso": iso, "weight": 0.45, "pos": m.start(),
                                  "page": textlayer.page_of(offsets, m.start()), "quote": m.group(0)})
    if not positives:
        return _mk(None, 0.0, "no date found", 1, "")

    order = {"decision": 4, "signature": 3, "referenced": 1, "body-dated": 1}
    positives.sort(key=lambda c: (-order.get(c["kind"], 0), -c["weight"], c["pos"]))
    top = positives[0]
    alts, seen = [], {top["iso"]}
    for c in positives[1:]:
        if c["iso"] in seen:
            continue
        seen.add(c["iso"])
        alts.append({"value": c["iso"], "page": c["page"],
                     "note": {"reserved": "reserved-for-judgment date", "uploading": "upload date",
                              "signing": "digital-signature date", "signature": "signature-block date",
                              "body-dated": "date mentioned in body",
                              "referenced": "date of a judgment/order referred to in the body"}.get(c["kind"], c["kind"])})
    conf = top["weight"]
    note = None
    disagree = [c for c in positives if c["iso"] != top["iso"] and c["kind"] in ("signature", "signing")]
    if disagree and top["kind"] in ("decision", "signature"):
        note = "document also carries " + ", ".join(f"{c['kind']} {c['iso']}" for c in disagree[:2])
        conf -= 0.05
    return _mk(top["iso"], conf, f"{top['kind']} date", top["page"], top["quote"], alts[:4], note)


# ----------------------------------------------------------------------------- bench

def extract_bench(text, offsets):
    lines = text.splitlines()
    names, quote, page, method = [], "", 1, ""

    # 1) Delhi HC style: CORAM: followed by HON'BLE MR. JUSTICE ...
    m = re.search(r"CORAM\s*:", text, re.I)
    if m:
        block = text[m.end():m.end() + 400]
        for jm in re.finditer(r"(?:HON'?BLE\s+)?(?:MR\.?|MS\.?|DR\.?)?\s*JUSTICE\s+([A-Za-z][^\n]{2,40})", block):
            nm = _clean(jm.group(1))
            nm = re.sub(r"\s+(ORDER|JUDGMENT|JUDGEMENT|ORAL|CORAM|HON|FOR|THROUGH|THE|J\.?)$", "", nm, flags=re.I)
            nm = re.sub(r"\(.*$", "", nm)
            if len(nm) > 3:
                names.append(nm.title())
        if names:
            quote = _clean(block.split("\n")[0])[:160]
            page = textlayer.page_of(offsets, m.end())
            method = "CORAM block"

    # 2) Supreme Court style: the bench signs off in brackets on the last pages
    if not names:
        tail = text[-4000:]
        for jm in re.finditer(r"[\[\(]([A-Z][A-Z.\s]{3,40})[\]\)]", tail):
            nm = _clean(jm.group(1))
            if 3 < len(nm) < 40 and not re.search(r"J\s*U\s*D|ORDER|PAGE", nm):
                names.append(nm.title())
        if names:
            quote = "signature block: " + ", ".join(names[:3])
            page = textlayer.page_of(offsets, max(0, len(text) - 4000))
            method = "signature brackets"

    # 3) fallback: a line that is only "NAME, J."
    if not names:
        for ln in lines:
            mm = re.fullmatch(r"\s*([A-Z][A-Z.\s]{3,40}),?\s*J\.?\s*", ln)
            if mm:
                nm = _clean(mm.group(1)).title()
                if nm.upper() not in ("THE", "HON", "BEFORE", "JUDGMENT"):
                    names.append(nm)
                    quote = ln
                    page = textlayer.page_of(offsets, text.find(ln))
                    method = "'NAME, J.' line"
                    break

    names = [n for n in dict.fromkeys(names) if len(n) > 3][:4]
    if not names:
        return _mk([], 0.0, "no bench found", 1, "")
    conf = {"CORAM block": 0.9, "signature brackets": 0.88}.get(method, 0.6)
    return _mk(names, conf, method, page, quote)


# ----------------------------------------------------------------------------- outcome

OUTCOME_RULES = [
    ("partly_allowed", r"partly\s+allowed|partially\s+allowed|allowed\s+in\s+part|allowed\s+to\s+the\s+extent"),
    ("dismissed", r"\bdismiss(?:es|ed)?\b"),
    ("allowed", r"\ballowed\b"),
    ("quashed", r"\bquashed\b"),
    ("remanded", r"\bremanded\b|\bremit(?:ted)?\b"),
    ("disposed", r"\bdisposed\s+of\b|\bdisposed\b"),
]

STRONG_CONTEXT = re.compile(
    r"accordingly|in\s+the\s+result|in\s+view\s+(?:thereof|of\s+the\s+above)|hence|consequently|"
    r"stands?\s+(?:allowed|dismissed|disposed|set\s+aside)|for\s+the\s+reasons|"
    r"with\s+the\s+aforesaid|in\s+the\s+above\s+terms|stands?\s+disposed|therefore", re.I)

PRIMARY_SUBJECT = re.compile(r"\b(appeal|petition|writ|suit|application)s?\b", re.I)
SECONDARY_SUBJECT = re.compile(r"\b(interlocutory|pending|miscellaneous|i\.?a\.?s?|applications?)\b", re.I)


def extract_outcome(text, offsets):
    """Pick the operative verb that belongs to the main appeal/petition."""
    tail_start = max(0, int(len(text) * 0.65))
    tail = text[tail_start:]
    sentences = [s for s in re.split(r"(?<=[.;])\s+|\n{2,}", tail) if s.strip()]
    hits = []
    cursor = 0
    for s in sentences:
        idx = tail.find(s, cursor)
        cursor = max(cursor, idx + 1)
        for label, pat in OUTCOME_RULES:
            if re.search(pat, s, re.I):
                subject = PRIMARY_SUBJECT.search(s)
                score = 0.0
                if STRONG_CONTEXT.search(s):
                    score += 0.3
                if subject and (re.search(r"(appeal|petition|writ|suit)s?\b[^.]{0,60}" + pat, s, re.I)
                                or re.search(r"(dismiss|allow|quash|remand|dispose)\w*\s+(?:of\s+)?(?:the\s+)?(?:appeal|petition|writ|suit)", s, re.I)):
                    score += 0.3
                elif subject:
                    score += 0.1
                if SECONDARY_SUBJECT.search(s) and not re.search(r"\b(appeal|petition|writ|suit)\b", s, re.I):
                    score -= 0.45
                if idx > len(tail) * 0.75:
                    score += 0.1
                hits.append({"label": label, "sentence": _clean(s), "idx": idx, "score": score,
                             "pos": tail_start + (idx if idx >= 0 else 0)})
                break
    if not hits:
        for label, pat in OUTCOME_RULES:
            m = list(re.finditer(pat, text, re.I))
            if m:
                h = {"label": label, "sentence": _clean(text[max(0, m[-1].start() - 160):m[-1].end() + 60]),
                     "pos": m[-1].start(), "score": -1}
                hits.append(h)
                break
        if not hits:
            return _mk(None, 0.0, "no operative verb found", 1, "")
        h = hits[0]
        return _mk(h["label"], 0.35, "operative verb found in body only",
                   textlayer.page_of(offsets, h["pos"]), h["sentence"])

    hits.sort(key=lambda h: (h["score"], h["pos"]))
    top = hits[-1]
    alts = [{"value": h["label"], "page": textlayer.page_of(offsets, h["pos"]),
             "note": "weaker candidate sentence"} for h in hits[-4:-1] if h["label"] != top["label"]]
    conf = 0.62 + max(0.0, min(0.33, top["score"]))
    note = None
    if re.search(r"dismissed\s+as\s+withdrawn", top["sentence"], re.I):
        note = "dismissed as withdrawn"
    elif re.search(r"dismissed\s+in\s+limine", top["sentence"], re.I):
        note = "dismissed in limine"
    elif re.search(r"partly|partially|in\s+part", top["sentence"], re.I):
        note = "partly allowed"
    return _mk(top["label"], conf, "operative paragraph", textlayer.page_of(offsets, top["pos"]),
               top["sentence"], alts, note)


# ----------------------------------------------------------------------------- citation

def extract_citation(text, offsets):
    head = text[:800]
    m = re.search(r"\b(20\d{2})\s+INSC\s+(\d+)\b", head)
    if m:
        return _mk(f"{m.group(1)} INSC {m.group(2)}", 0.95, "neutral citation on page 1",
                   textlayer.page_of(offsets, m.start()), m.group(0))
    m = re.search(r"\b(20\d{2})\s*:\s*DHC\s*:\s*(\d+)\b", head, re.I)
    if m:
        return _mk(f"{m.group(1)}:DHC:{m.group(2)}", 0.9, "neutral citation on page 1",
                   textlayer.page_of(offsets, m.start()), m.group(0))
    # a citation-looking string further down the document is almost always a
    # precedent the judgment cites, not the judgment's own citation
    m = re.search(r"\b(20\d{2})\s+INSC\s+(\d+)\b", text) or re.search(r"\b(20\d{2})\s*:\s*DHC\s*:\s*(\d+)\b", text, re.I)
    note = None
    if m:
        note = f"citation-like string {m.group(0)} found only in the body (probably a cited precedent); not used"
    return _mk(None, 0.0, "no citation in the document header", 1, "", note=note)


# ----------------------------------------------------------------------------- assemble

def extract_document(doc_id, pdf_path):
    pages, meta = textlayer.page_texts(pdf_path)
    text, offsets = textlayer.joined(pages)

    court, court_label = extract_court(text, offsets)
    case, case_code = extract_case_number(text, offsets)
    parties = extract_parties(text, offsets)
    jdate = extract_date(text, offsets)
    bench = extract_bench(text, offsets)
    outcome = extract_outcome(text, offsets)
    citation = extract_citation(text, offsets)

    fields = {"court": court, "case_number": case, "petitioner": parties["petitioner"],
              "respondent": parties["respondent"], "judgment_date": jdate,
              "bench": bench, "outcome": outcome, "citation": citation}

    # a field whose evidence page was OCR'd cannot be trusted at full confidence
    ocr_conf = {p["num"]: p["ocr_conf"] for p in pages if p["source"] == "ocr"}
    for name, f in fields.items():
        pg = f["evidence"]["page"] if isinstance(f.get("evidence"), dict) else None
        if pg in ocr_conf:
            f["confidence"] = round(f["confidence"] * (0.55 + 0.45 * (ocr_conf[pg] or 0) / 100), 2)
            f["method"] += f" (OCR page, mean word conf {ocr_conf[pg]})"

    flags = []
    for name, f in fields.items():
        if f["note"]:
            flags.append(f"{name}: {f['note']}")
        if f["value"] in (None, "", []) and name in ("case_number", "petitioner", "respondent", "judgment_date", "outcome"):
            flags.append(f"{name}: empty")
    if meta["ocr_pages"]:
        flags.append(f"{meta['ocr_pages']} page(s) had no text layer and were OCR'd")

    return {"doc_id": doc_id, "court": court, "court_label": court_label, "case_type": case_code,
            "fields": fields, "flags": flags, "document": meta,
            "pages": [{"num": p["num"], "source": p["source"], "chars": p["chars"],
                       "ocr_conf": p["ocr_conf"]} for p in pages]}
