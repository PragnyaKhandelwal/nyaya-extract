"""Text layer + OCR fallback for Indian court judgment PDFs.

Every page reports where its text came from:
  - text_layer: the PDF carries an embedded text layer (digital judgment)
  - ocr:        the page had no usable text layer, so it was rendered at 300 dpi
                and passed through tesseract; mean word confidence is recorded

Nothing here guesses: a page with no text layer and no images is reported as
empty, not silently skipped.
"""
import os
import re
import subprocess
import tempfile

import pymupdf


MIN_TEXT_CHARS = 40          # below this, a page is treated as having no usable layer
OCR_DPI = 300


def _ocr_page(page):
    """Render one page and OCR it. Returns (text, mean_conf)."""
    pix = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csGRAY)
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "p.png")
        pix.save(png)
        # TSV gives per-word confidence so the pipeline can report OCR quality
        out = subprocess.run(
            ["tesseract", png, "stdout", "--psm", "6", "tsv"],
            capture_output=True, text=True, timeout=180,
        )
        if out.returncode != 0:
            return "", 0.0
        lines = out.stdout.splitlines()[1:]
        words, confs, by_line = [], [], {}
        for ln in lines:
            f = ln.split("\t")
            if len(f) < 12:
                continue
            word = f[11].strip()
            try:
                conf = float(f[10])
            except ValueError:
                continue
            if not word:
                continue
            words.append(word)
            if conf >= 0:
                confs.append(conf)
            key = (f[2], f[3], f[4])          # block, par, line
            by_line.setdefault(key, []).append((int(f[6]) if f[6].isdigit() else 0, word))
        text = "\n".join(" ".join(w for _, w in sorted(v)) for _, v in sorted(by_line.items()))
        mean_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
        return text, mean_conf


def page_texts(pdf_path):
    """Return (pages, meta). pages: list of dicts with num, text, source, ocr_conf."""
    doc = pymupdf.open(pdf_path)
    pages = []
    for i, page in enumerate(doc, start=1):
        raw = page.get_text("text")
        has_images = len(page.get_images()) > 0
        entry = {"num": i, "text": raw, "source": "text_layer", "ocr_conf": None,
                 "chars": len(raw.strip()), "images": len(page.get_images())}
        if len(raw.strip()) < MIN_TEXT_CHARS:
            if has_images:
                text, conf = _ocr_page(page)
                entry.update(text=text, source="ocr", ocr_conf=conf, chars=len(text.strip()))
            else:
                entry.update(source="empty")
        pages.append(entry)
    meta = {
        "pages": len(pages),
        "text_layer_pages": sum(1 for p in pages if p["source"] == "text_layer"),
        "ocr_pages": sum(1 for p in pages if p["source"] == "ocr"),
        "empty_pages": sum(1 for p in pages if p["source"] == "empty"),
        "mean_ocr_conf": round(
            sum(p["ocr_conf"] for p in pages if p["ocr_conf"]) /
            max(1, sum(1 for p in pages if p["ocr_conf"])), 1
        ) if any(p["ocr_conf"] for p in pages) else None,
        "chars": sum(p["chars"] for p in pages),
    }
    doc.close()
    return pages, meta


def joined(pages):
    """Concatenate page text, returning text and a page-offset map."""
    buf, offsets = [], []
    pos = 0
    for p in pages:
        t = p["text"]
        offsets.append((pos, pos + len(t), p["num"]))
        buf.append(t)
        pos += len(t) + 1
    return "\n".join(buf), offsets


def page_of(offsets, idx):
    for start, end, num in offsets:
        if start <= idx < end:
            return num
    return offsets[-1][2] if offsets else 0


def normalise_ws(s):
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()
