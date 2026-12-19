"""Re-download the corpus from the URLs in corpus/manifest.json and verify sha256."""
import hashlib, json, os, sys, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
man = json.load(open('corpus/manifest.json'))
os.makedirs('corpus/pdf', exist_ok=True)
bad = 0
for m in man:
    dst = m['file']
    if os.path.exists(dst) and hashlib.sha256(open(dst, 'rb').read()).hexdigest() == m['sha256']:
        print('ok  ', m['doc_id']); continue
    try:
        data = urllib.request.urlopen(urllib.request.Request(m['url'], headers=UA), timeout=90).read()
    except Exception as e:
        print('FAIL', m['doc_id'], m['url'], e); bad += 1; continue
    got = hashlib.sha256(data).hexdigest()
    if got != m['sha256']:
        print('HASH MISMATCH', m['doc_id'], 'document may have been re-published'); bad += 1
    open(dst, 'wb').write(data)
    print('got ', m['doc_id'], len(data), 'bytes')
print('done, failures:', bad)
sys.exit(1 if bad else 0)
