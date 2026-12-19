import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.fields import extract_document

man = json.load(open('corpus/manifest.json'))
os.makedirs('data/extract', exist_ok=True)
rows=[]
for m in man:
    rec = extract_document(m['doc_id'], m['file'])
    json.dump(rec, open(f"data/extract/{m['doc_id']}.json",'w'), indent=1)
    f=rec['fields']
    rows.append((m['doc_id'], f['case_number']['value'], f['petitioner']['value'], f['respondent']['value'],
                 f['judgment_date']['value'], f['outcome']['value'], f['citation']['value']))
print(f"{'id':4} {'case':32} {'date':11} {'outcome':14} {'cit':12}")
for r in rows:
    print(f"{r[0]:4} {str(r[1])[:32]:32} {str(r[4]):11} {str(r[5])[:14]:14} {str(r[6])[:12]:12} | {str(r[2])[:26]:26} v {str(r[3])[:26]}")
