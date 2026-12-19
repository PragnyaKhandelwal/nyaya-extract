"""Score the extractor against hand-checked ground truth.

Three outcomes per field matter:
  correct        - matches the hand-checked value
  loud_missing   - returned nothing (visible to any downstream user)
  silent_wrong   - returned something plausible that is wrong

The silent ones are split again by confidence, because a wrong field at 0.4 is
a hint to check and a wrong field at 0.9 is a trap.
"""
import difflib
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FIELDS = ["court", "case_number", "petitioner", "respondent", "judgment_date",
          "bench", "outcome", "citation"]

IMPACT = {
    "case_number": "a clerk searching by this number opens the wrong case file",
    "petitioner": "a notice or cause-list entry names the wrong person",
    "respondent": "a notice or cause-list entry names the wrong party",
    "judgment_date": "limitation and appeal deadlines are computed from the wrong date",
    "bench": "the order is attributed to the wrong judge",
    "outcome": "a dashboard reports the case as won/lost the wrong way round",
    "citation": "a citation lookup resolves to a different judgment",
    "court": "the judgment is filed under the wrong court",
}

STOP = {"ORS", "OR", "ANR", "ANOTHER", "AND", "THE", "OF", "LTD", "LIMITED", "PVT",
        "PRIVATE", "M/S", "MS", "MESSRS"}


def canon_party(s):
    if not s:
        return ""
    s = s.upper()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    toks = [t for t in s.split() if t not in STOP]
    return " ".join(toks)


def party_tokens(s):
    return set(canon_party(s).split())


def canon_case(s):
    """Canonical case identity: TYPE-CODE|number|year, so 'CRL.A. 963/2026' and
    'Criminal Appeal 963/2026' compare equal."""
    if not s:
        return ""
    from pipeline.fields import CASE_TOKENS
    up = s.upper()
    best = None
    for pat, code, _ in CASE_TOKENS:
        m = re.search(pat + r"\s*\.?\s*(?:\(\s*(?:C|CRL\.?|CIVIL|CRIMINAL)\s*\)\s*)?"
                      r"(?:NO(?:S)?\s*(?:\(\s*S\s*\))?\.?)?\s*(\d{1,6}(?:\s*[-–]\s*\d{1,6})?)\s*"
                      r"(?:OF|/)\s*((?:19|20)\d{2})", up, re.I)
        if m:
            num = re.sub(r"\s+", "", m.group(1)).replace("–", "-")
            cand = (len(m.group(0)), f"{code}|{num}|{m.group(2)}")
            if best is None or cand[0] > best[0]:
                best = cand
    if best:
        return best[1]
    return re.sub(r"[^A-Z0-9]", "", up)


def surnames(bench):
    out = set()
    for n in bench or []:
        toks = [t for t in re.split(r"[\s.]+", n.upper()) if len(t) > 1]
        if toks:
            out.add(toks[-1])
    return out


def compare(field, got, truth):
    """Return (verdict, detail)."""
    if field == "court":
        if got == truth:
            return "correct", ""
        return ("silent_wrong" if got else "loud_missing"), ""
    if field == "case_number":
        if canon_case(got) == canon_case(truth):
            return "correct", ""
        if not got:
            return "loud_missing", ""
        return "silent_wrong", ""
    if field in ("petitioner", "respondent"):
        if canon_party(got) == canon_party(truth):
            return "correct", ""
        if not got:
            return "loud_missing", ""
        a, b = party_tokens(got), party_tokens(truth)
        if a and b and len(a & b) / max(1, len(a | b)) >= 0.75:
            return "near", "token overlap >= 0.75"
        ratio = difflib.SequenceMatcher(None, canon_party(got), canon_party(truth)).ratio()
        if ratio >= 0.9:
            return "near", f"spelling variant (similarity {ratio:.2f})"
        return "silent_wrong", ""
    if field == "judgment_date":
        if got == truth:
            return "correct", ""
        return ("silent_wrong" if got else "loud_missing"), ""
    if field == "bench":
        g, t = surnames(got), surnames(truth)
        if g == t:
            return "correct", ""
        if not g:
            return "loud_missing", ""
        if g and g <= t:
            return "near", "bench list incomplete"
        if g & t and len(g & t) / len(t) >= 0.5:
            return "near", "bench partly wrong"
        return "silent_wrong", ""
    if field == "outcome":
        if got == truth:
            return "correct", ""
        return ("silent_wrong" if got else "loud_missing"), ""
    if field == "citation":
        if (got or None) == (truth or None):
            return "correct", ""
        if not got:
            return "loud_missing", ""
        return "silent_wrong", ""
    return "correct", ""


def evaluate(extract_dir, truth_path, only=None):
    truth = json.load(open(truth_path))
    if only:
        truth = {k: v for k, v in truth.items() if k in only}
    docs = []
    for doc_id, t in sorted(truth.items()):
        rec = json.load(open(f"{extract_dir}/{doc_id}.json"))
        row = {"doc_id": doc_id, "court": t["court"], "truth": t, "fields": {}, "flags": rec["flags"],
               "document": rec["document"]}
        for f in FIELDS:
            got = rec["fields"][f]
            value = got["value"]
            verdict, detail = compare(f, value, t.get(f))
            conf = got["confidence"]
            row["fields"][f] = {
                "value": value, "confidence": conf, "method": got["method"],
                "evidence": got["evidence"], "alternatives": got["alternatives"],
                "note": got.get("note"), "verdict": verdict, "detail": detail,
                "truth": t.get(f),
            }
        docs.append(row)

    # aggregate
    per_field = {}
    for f in FIELDS:
        counts = {"correct": 0, "near": 0, "silent_wrong": 0, "loud_missing": 0}
        for d in docs:
            counts[d["fields"][f]["verdict"]] += 1
        n = len(docs)
        per_field[f] = {
            **counts,
            "accuracy": round(counts["correct"] / n, 3),
            "silent_rate": round(counts["silent_wrong"] / n, 3),
            "loud_rate": round(counts["loud_missing"] / n, 3),
        }

    failures = []
    for d in docs:
        for f in FIELDS:
            fd = d["fields"][f]
            if fd["verdict"] == "silent_wrong":
                failures.append({
                    "doc_id": d["doc_id"], "field": f, "returned": fd["value"], "truth": fd["truth"],
                    "confidence": fd["confidence"], "method": fd["method"],
                    "evidence": fd["evidence"], "impact": IMPACT.get(f, ""),
                    "high_confidence": fd["confidence"] >= 0.7,
                    "note": fd.get("note"),
                })
    failures.sort(key=lambda x: (-x["confidence"], x["doc_id"]))

    # confidence calibration
    buckets = [(0.0, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
    calib = []
    for lo, hi in buckets:
        rows = [d["fields"][f] for d in docs for f in FIELDS
                if lo <= (d["fields"][f]["confidence"] or 0) < hi and d["fields"][f]["value"] not in (None, "", [])]
        if rows:
            calib.append({"bucket": f"{lo:.1f}-{min(hi,1.0):.1f}", "n": len(rows),
                          "accuracy": round(sum(1 for r in rows if r["verdict"] in ("correct", "near")) / len(rows), 3)})

    total = len(docs) * len(FIELDS)
    summary = {
        "documents": len(docs),
        "fields_per_document": len(FIELDS),
        "field_instances": total,
        "correct": sum(1 for d in docs for f in FIELDS if d["fields"][f]["verdict"] == "correct"),
        "near": sum(1 for d in docs for f in FIELDS if d["fields"][f]["verdict"] == "near"),
        "silent_wrong": sum(1 for d in docs for f in FIELDS if d["fields"][f]["verdict"] == "silent_wrong"),
        "loud_missing": sum(1 for d in docs for f in FIELDS if d["fields"][f]["verdict"] == "loud_missing"),
        "high_confidence_wrong": sum(1 for f in failures if f["high_confidence"]),
        "docs_with_silent_failure": len({f["doc_id"] for f in failures}),
        "docs_clean": len({d["doc_id"] for d in docs} - {f["doc_id"] for f in failures}),
    }
    summary["accuracy"] = round(summary["correct"] / total, 3)
    summary["silent_share_of_errors"] = round(
        summary["silent_wrong"] / max(1, summary["silent_wrong"] + summary["loud_missing"]), 3)

    return {"summary": summary, "per_field": per_field, "calibration": calib,
            "failures": failures, "docs": docs}


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "data/extract"
    result = evaluate(src, "eval/ground_truth.json")
    # Do not clobber the headline file when scoring the baseline.
    tag = "" if src.rstrip("/") == "data/extract" else "-" + os.path.basename(src.rstrip("/")).replace("extract_", "")
    json.dump(result, open(f"data/eval{tag}.json", "w"), indent=1)
    s = result["summary"]
    print(json.dumps(s, indent=1))
    for f, v in result["per_field"].items():
        print(f"{f:14} acc={v['accuracy']:.2f} silent={v['silent_wrong']:2d} loud={v['loud_missing']:2d} near={v['near']}")
