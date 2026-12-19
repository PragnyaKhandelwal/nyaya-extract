"""Derived stress set: the same real judgments re-rendered as low-quality scans.

This is NOT new corpus material. Each page is rasterised at 110 dpi, JPEG-compressed
at quality 32, rotated 0.7 degrees and padded, then written back into a PDF with no
text layer. The point is to measure what OCR does to the same hand-checked ground
truth -- the degradation is synthetic and is labelled as such everywhere.
"""
import io, json, os, sys
import pymupdf
from PIL import Image

SRC = json.load(open('corpus/manifest.json'))
PICK = ['d01','d04','d05','d07','d08','d11','d13','d16','d18','d20','d25','d30']
OUT = 'corpus/degraded'
os.makedirs(OUT, exist_ok=True)

def degrade(src, dst, dpi=110, quality=32, angle=0.7):
    doc = pymupdf.open(src)
    out = pymupdf.open()
    for page in doc:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        img = Image.frombytes('L', (pix.width, pix.height), pix.samples)
        img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=255, expand=False)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=quality, optimize=True)
        buf.seek(0)
        rect = pymupdf.Rect(0, 0, img.width, img.height)
        p = out.new_page(width=img.width, height=img.height)
        p.insert_image(rect, stream=buf.getvalue())
    out.save(dst, deflate=True)
    out.close(); doc.close()

if __name__ == '__main__':
    made = []
    for m in SRC:
        if m['doc_id'] in PICK:
            dst = f"{OUT}/{m['doc_id']}.pdf"
            degrade(m['file'], dst)
            made.append({'doc_id': m['doc_id'], 'source': m['file'], 'degraded': dst,
                         'url': m['url'], 'pages': m['pages']})
            print('degraded', m['doc_id'], m['pages'], 'pages', flush=True)
    json.dump(made, open('corpus/degraded/manifest.json','w'), indent=1)
    print('done', len(made))
