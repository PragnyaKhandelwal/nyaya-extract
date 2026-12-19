"""A deliberately simple baseline parser.

This is what a first pass looks like: take the first pattern that matches
anywhere in the document, assume it is right, and report it with high
confidence. It exists so the eval harness has something to compare against --
the hardened parser in fields.py is only interesting if the difference is
measurable.
"""
import re

from . import textlayer
from .fields import (CASE_TOKENS, COURTS, _CASE_RE, _clean, _mk, parse_date)


def _first(patterns, text, offsets, label):
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            return m
    return None


def extract_document(doc_id, pdf_path):
    pages, meta = textlayer.page_texts(pdf_path)
    text, offsets = textlayer.joined(pages)

    def ev(m):
        return {"page": textlayer.page_of(offsets, m.start()) if m else 1,
                "quote": _clean(m.group(0))[:200] if m else ""}

    # court: first court phrase
    court = _mk(None, 0.0, "baseline", 1, "")
    for pat, code, label in COURTS:
        m = re.search(pat, text)
        if m:
            court = _mk(code, 0.9, "first court phrase", ev(m)["page"], m.group(0))
            break

    # case number: first match anywhere, no caption scoping
    case, case_code = _mk(None, 0.0, "baseline", 1, ""), None
    m = _CASE_RE.search(text)
    if m:
        code = next((c for pat, c, _ in CASE_TOKENS
                     if re.fullmatch(pat, re.sub(r"\s+", " ", m.group("type")).upper(), re.I)), "other")
        label = next((lbl for pat, c, lbl in CASE_TOKENS if c == code), _clean(m.group("type")).title())
        num = re.sub(r"\s+", "", m.group("num"))
        case = _mk(f"{label} {num}/{m.group('year')}", 0.9, "first case-number match",
                   ev(m)["page"], text[max(0, m.start() - 25):m.end()])
        case_code = code

    # parties: last line before the first VERSUS, first line after
    pet = res = _mk(None, 0.0, "baseline", 1, "")
    mv = re.search(r"\b(VERSUS|VS\.?)\b", text, re.I)
    if mv:
        before = [l.strip() for l in text[:mv.start()].splitlines() if l.strip()]
        after = [l.strip() for l in text[mv.end():].splitlines() if l.strip()]
        if before:
            pet = _mk(_clean(before[-1])[:80], 0.9, "last line before VERSUS", ev(mv)["page"], before[-1])
        if after:
            res = _mk(_clean(after[0])[:80], 0.9, "first line after VERSUS", ev(mv)["page"], after[0])

    # date: first date in the document
    jd = _mk(None, 0.0, "baseline", 1, "")
    m = re.search(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{4}\b", text)
    if m:
        iso = parse_date(m.group(0))
        if iso:
            jd = _mk(iso, 0.9, "first date in document", ev(m)["page"], m.group(0))

    # bench: first "JUSTICE <name>" or "NAME, J."
    bench = _mk([], 0.0, "baseline", 1, "")
    m = re.search(r"JUSTICE\s+([A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,2})", text)
    if not m:
        m = re.search(r"\n\s*([A-Z][A-Z.\s]{3,40}),?\s*J\.", text)
    if m:
        bench = _mk([_clean(m.group(1)).title()], 0.9, "first judge name", ev(m)["page"], m.group(0))

    # outcome: first operative keyword in document order
    outcome = _mk(None, 0.0, "baseline", 1, "")
    for label, pat in [("allowed", r"\ballowed\b"), ("dismissed", r"\bdismissed\b"),
                       ("disposed", r"\bdisposed\b"), ("quashed", r"\bquashed\b")]:
        m = re.search(pat, text, re.I)
        if m:
            outcome = _mk(label, 0.9, "first outcome keyword", ev(m)["page"],
                          text[max(0, m.start() - 80):m.end() + 40])
            break

    # citation: first citation anywhere
    cit = _mk(None, 0.0, "baseline", 1, "")
    m = re.search(r"\b(20\d{2})\s+INSC\s+(\d+)\b", text) or re.search(r"\b(20\d{2})\s*:\s*DHC\s*:\s*(\d+)\b", text, re.I)
    if m:
        cit = _mk(_clean(m.group(0)).upper().replace("  ", " "), 0.9, "first citation string", ev(m)["page"], m.group(0))

    fields = {"court": court, "case_number": case, "petitioner": pet, "respondent": res,
              "judgment_date": jd, "bench": bench, "outcome": outcome, "citation": cit}
    return {"doc_id": doc_id, "court": court, "case_type": case_code, "fields": fields,
            "flags": [], "document": meta, "pages": []}
