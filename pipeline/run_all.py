"""Run baseline + hardened extraction over the corpus, then evaluate both."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline import baseline
from pipeline.fields import extract_document

man = json.load(open('corpus/manifest.json'))
os.makedirs('data/extract', exist_ok=True)
os.makedirs('data/extract_baseline', exist_ok=True)
for m in man:
    rec = extract_document(m['doc_id'], m['file'])
    json.dump(rec, open(f"data/extract/{m['doc_id']}.json", 'w'), indent=1)
    base = baseline.extract_document(m['doc_id'], m['file'])
    json.dump(base, open(f"data/extract_baseline/{m['doc_id']}.json", 'w'), indent=1)
print('extracted', len(man))
