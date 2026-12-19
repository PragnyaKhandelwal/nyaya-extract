import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.fields import extract_document
man = json.load(open('corpus/degraded/manifest.json'))
os.makedirs('data/extract_degraded', exist_ok=True)
for m in man:
    if os.path.exists(f"data/extract_degraded/{m['doc_id']}.json"):
        print('skip', m['doc_id'], flush=True); continue
    rec = extract_document(m['doc_id'], m['degraded'])
    json.dump(rec, open(f"data/extract_degraded/{m['doc_id']}.json", 'w'), indent=1)
    print('ocr-extracted', m['doc_id'], rec['document'], flush=True)
print('done')
