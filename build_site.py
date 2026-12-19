"""Build the static data + page images the UI reads."""
import json, os
import pymupdf

os.makedirs('web/data/pages', exist_ok=True)

man = {m['doc_id']: m for m in json.load(open('corpus/manifest.json'))}
truth = json.load(open('eval/ground_truth.json'))
ev = json.load(open('data/eval.json'))

MODES = {'hardened': 'data/extract', 'baseline': 'data/extract_baseline', 'degraded': 'data/extract_degraded'}
docs = []
for doc_id in sorted(man):
    m = man[doc_id]
    recs = {}
    for mode, d in MODES.items():
        p = f"{d}/{doc_id}.json"
        recs[mode] = json.load(open(p)) if os.path.exists(p) else None

    # page images (first three pages)
    outdir = f"web/data/pages/{doc_id}"
    os.makedirs(outdir, exist_ok=True)
    src = m['file']
    doc = pymupdf.open(src)
    images = []
    for i in range(min(3, doc.page_count)):
        png = f"{outdir}/p{i+1}.png"
        if not os.path.exists(png):
            pix = doc[i].get_pixmap(dpi=110, colorspace=pymupdf.csGRAY)
            pix.save(png)
        images.append(f"data/pages/{doc_id}/p{i+1}.png")
    doc.close()

    docs.append({
        "doc_id": doc_id,
        "court": truth[doc_id]["court"],
        "pages": m["pages"],
        "url": m["url"],
        "sha256": m["sha256"],
        "bytes": m["bytes"],
        "truth": truth[doc_id],
        "modes": recs,
        "images": images,
    })

# verdicts per mode, aligned with the eval output
verdicts = {mode: {d["doc_id"]: {f: v for f, v in d["fields"].items()} for d in ev[mode]["docs"]}
            for mode in ev}
for d in docs:
    d["verdicts"] = {mode: verdicts[mode].get(d["doc_id"], {}) for mode in verdicts}

payload = {
    "corpus": {
        "documents": len(docs),
        "sources": sorted({d["url"].split("/")[2] for d in docs}),
        "fields": ["court", "case_number", "petitioner", "respondent", "judgment_date", "bench", "outcome", "citation"],
        "degraded_docs": sorted(m["doc_id"] for m in json.load(open('corpus/degraded/manifest.json'))) if os.path.exists('corpus/degraded/manifest.json') else [],
    },
    "eval": ev,
    "docs": docs,
}
json.dump(payload, open('web/data/corpus.json', 'w'), indent=1)
print('wrote web/data/corpus.json', os.path.getsize('web/data/corpus.json'), 'bytes,', len(docs), 'docs')
