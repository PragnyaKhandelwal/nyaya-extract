# Nyaya Extract

Field extraction from Indian court judgments, with an eval harness that counts the
failure that matters: **the field that came back plausible and wrong.**

Built as a work sample for Adalat AI (YC F26) — ML Engineer (Product), which asks for
"OCR and structured extraction from the kinds of scanned, degraded documents that
existing tools give up on" and "eval harnesses that go beyond standard metrics".

---

## What it does

1. Fetches 30 real judgment PDFs from two public court sources and records the URL,
   byte size and sha256 of every file (`corpus/manifest.json`).
2. Extracts 8 fields per document: court, case number, case type, petitioner,
   respondent, judgment date, bench, outcome (plus the neutral citation).
3. Every field carries a confidence, the page and text span it came from, and the
   candidate values that were rejected.
4. Scores all 240 field instances against ground truth that was **read by hand off
   the documents**, and splits errors into two classes:
   - **loud** — the field is empty. Anyone downstream sees a gap.
   - **silent** — the field is filled in with a plausible wrong value.
5. Renders the whole thing as a local web app: overview, the silent-failure list,
   a per-document view with page images and evidence, and an upload box that runs
   the same extractor on any PDF you hand it.

## Headline numbers

| run | documents | field accuracy | silently wrong | loudly missing | docs with a silent error |
|---|---|---|---|---|---|
| **Hardened parser** | 30 | **98.3%** (236/240) | 1 | 0 | 1/30 |
| **Naive baseline** | 30 | **60.8%** (146/240) | **75** | 8 | **29/30** |
| **Same 8 docs, degraded scans** | 8 | **82.8%** (53/64) | 5 | 2 | 4/8 |

Two things to read off this table:

- The naive parser returns a value for **232 of 240 fields**. It looks like it works.
  Three quarters of those values are wrong, and every one of them is stamped
  confidence 0.90. Its confidence bucket 0.8–1.0 is **65.4%** accurate.
- The hardened parser is near-perfect **on clean digital text**, and that is the
  least interesting number here. Re-render the same documents as low-quality scans
  and accuracy falls to 82.8%, and 5 of the 7 errors are silent — including a case
  number OCR'd as `W.P.(C) 17199/2026` when the document says `17139/2026`. One
  wrong digit, no warning, and every downstream search misses the case.

## The silent failures, in full

**Hardened parser, 30 documents (1):**

| doc | field | returned | hand-checked truth | conf |
|---|---|---|---|---|
| d03 | outcome | `disposed` | `other` (directions issued, matter posted to 10.12.2026) | 0.72 |

**Same documents as degraded scans (5 silent, 2 loud):**

| doc | field | returned | hand-checked truth | conf |
|---|---|---|---|---|
| d13 | citation | `2026:DHC:10697` | none in this order | 0.82 |
| d18 | petitioner | `Petitioner (through V/c)` | `Vedwati` | 0.59 |
| d20 | petitioner | `Prateek Mathur and Mr. Prince Gupta` | `Aashu Chaudhary` | 0.58 |
| d25 | petitioner | `Kumar. Mr. Abhinav Kumar, Mr. Shivam Pahal` | `Punam Anil Kumar Dixit` | 0.57 |
| d25 | case number | `W.P.(C) 17199/2026` | `W.P.(C) 17139/2026` | 0.48 |

The petitioner failures are the same failure mode four times: OCR drops the
`.....Petitioner` role marker that the layout depends on, the parser falls back to
position, and position on page 1 lands on the counsel block. The field is never
empty, so nothing upstream notices.

## Corpus

30 PDFs, 1,100+ pages, two public sources:

- **Supreme Court of India** — 12 judgments from `api.sci.gov.in` (2024–2026).
- **Delhi High Court** — 18 judgments from `delhihighcourt.nic.in`, spread across
  bail applications, criminal appeals, writ petitions, arbitration petitions,
  execution petitions and commercial suits.

Every file, its source URL and its sha256 are in `corpus/manifest.json`. Nothing was
substituted: documents that could not be fetched are not in the corpus (Indian Kanoon
returned 403 to this network, Madras High Court timed out, the eCourts judgment search
sits behind a captcha — so none of those are represented).

The 30 are deliberately mixed in size (1 to 157 pages) and in caption style, because
caption style is where extraction breaks: SCI documents carry a running header with
the underlying SLP, Delhi HC documents put the party name on a different line from
the `.....Petitioner` marker, and five of the 30 have an *unnumbered* appeal whose
only real case number is the SLP underneath it.

## Method

**Text.** Each page is read for an embedded text layer. If a page has under 40
characters of text but carries images, it is rendered at 300 dpi and OCR'd with
tesseract (`--psm 6`), and the mean per-word confidence is recorded. A field whose
evidence page went through OCR is never reported at full confidence: the score is
multiplied by `0.55 + 0.45 × ocr_confidence`.

**Fields.** Each extractor is scoped to the part of the document that owns the field
rather than searching the whole text:

- *case number*: the caption block between the court heading and the first `VERSUS`,
  with subordinate references (`In ...`, `@ ...`, `arising out of ...`) penalised and
  the earliest caption line preferred. This is what stops `SLP (C) 21292/2026` in the
  running header from beating `Civil Appeal No. 13542 of 2026`.
- *parties*: role markers (`.....Petitioner`, `…APPELLANT(S)`, `.....Decree Holder`),
  with a positional fallback that is visibly lower confidence (0.62 vs 0.90).
- *date*: explicit `Date of Decision` / `Pronounced on` first, then the signature
  block. `Judgment dated 29.08.2018` in the body is treated as a reference to the
  lower court's judgment, not this one's date — that single rule is the difference
  between the naive and hardened parser on 12 of 30 documents.
- *outcome*: the operative sentence, scored by whether it names the appeal/petition
  and whether it sits under `accordingly / in the result / stands disposed`; sentences
  about "pending applications" are penalised, because that is the sentence that makes
  a parser say `disposed` about a judgment that was allowed.
- *bench*: `CORAM:` block for High Court orders, signature brackets for Supreme Court
  judgments.
- *citation*: only from the document header. A citation-shaped string further down the
  page is almost always a precedent being cited, and is reported as such rather than
  returned.

**Confidence** is pattern strength minus ambiguity penalties (two candidates within
0.12, OCR evidence, positional rather than role-marker parties). It is not calibrated
probabilities and the calibration table in the UI shows exactly how far off it is.

## Ground truth

`eval/ground_truth.json` — all 30 documents, all 8 fields, filled by reading page 1
(the caption, case-number line, party block, `CORAM`/signature) and the final operative
paragraph plus signature block of each PDF. Nothing was inferred from a regex and then
copied in. Where a document is genuinely ambiguous, the note says so:

- d04, d05, d06, d07, d09, d11 are **unnumbered** appeals. The case number recorded is
  the SLP the appeal arises from, because that is the only case number on the document.
- d03 is an order issuing directions and posting the matter to 10.12.2026, so its
  outcome is `other`, not `disposed`.
- d19 allows the petition at paragraph 7 and records the pending applications as
  disposed of at paragraph 9. The outcome recorded is `allowed`; the first pass of this
  ground truth said `disposed` and the parser was right, so the label was corrected.

The comparison normalises: case numbers to `type|number|year` so `CRL.A. 963/2026` and
`Criminal Appeal 963/2026` agree; party names case- and punctuation-insensitively with
legal suffixes dropped; a spelling variant above 0.9 similarity is scored `near`, not
`correct`. `near` is reported separately and never counted as right in the headline.

## Degraded stress set

`corpus/degraded/` holds 8 of the same documents re-rendered as scans: 110 dpi, JPEG
quality 32, 0.7° rotation, no text layer. **This is derived material, not new corpus
material, and the ground truth is unchanged.** It exists because the clean-PDF number
is the easy case, and because Adalat's documents are the other case. The pipeline
reports 0 text-layer pages and 100% OCR pages on these files, with mean word confidence
between 81 and 93 — high OCR confidence, and still a wrong case number.

## Honest limitations

- The hardened parser was tuned against this corpus. 98.3% is an upper bound on this
  sample, not an estimate for new documents. The naive baseline (60.8%) is closer to
  what an untuned extractor does, and the degraded run (82.8%) is closer to what
  production would see.
- 30 documents, one annotator, 8 fields. Enough to demonstrate a method, not enough to
  claim a benchmark.
- Tesseract is English-only here. Indian-language judgments, which Adalat processes,
  are not represented at all — that is the largest gap.
- The degradation is synthetic (re-rendered, not photographed), so it understates real
  scan noise: no binding shadows, no stamps over text, no skew beyond 0.7°.
- Only court, case number, parties, date, bench, outcome and citation are extracted.
  Headnotes, sections cited, disposition detail and hearing history are not.

## Grounding in earlier work

The design decisions here are the same ones from earlier merged work, applied to a new
domain:

- **Docling #3429** — fail on empty markdown export rather than silently returning
  nothing. Here: a field that cannot be found returns `null` with confidence 0 and an
  explicit `loud_missing` verdict, never a default value.
- **docling-core #604** — reject unsupported URL schemes instead of guessing. Here: a
  citation-shaped string outside the header is rejected and reported as a cited
  precedent rather than returned as the document's own citation.
- **mne-egi-benchmark parity testing** — compare two implementations field by field and
  surface the disagreement rather than the average. Here: the naive baseline and the
  hardened parser are scored against the same truth, per field, and the disagreement is
  the output.
- **KubeEdge Ianvs leaderboard and sandbox** — a leaderboard is only useful if the
  scoring is reproducible and the failure cases are visible. Here: `corpus/manifest.json`
  pins every input by sha256, `eval/ground_truth.json` is human-labelled, and every
  score in the UI traces to a page and a text span.

## Run it

```bash
python3 -m pip install pymupdf pillow        # tesseract + poppler already on PATH
python3 pipeline/fetch_corpus.py             # re-download the 30 PDFs, sha256-checked
python3 pipeline/run_all.py                  # extract corpus with both parsers
python3 eval/evaluate.py                     # score hardened extraction (0.983)
python3 eval/evaluate.py data/extract_baseline   # score the naive baseline (0.608)
python3 build_site.py                        # build web/data + page images
python3 serve.py                             # http://localhost:8765
```

The corpus PDFs are not committed: they are public court documents, ~10 MB, and
redistributing them is not mine to do. `corpus/manifest.json` pins all 30 by URL
and sha256, and `fetch_corpus.py` re-downloads and verifies them. If you only want
to check the numbers, skip both steps: `data/extract/` and `data/extract_baseline/`
hold the committed output of all 30 documents, and `eval/evaluate.py` scores them
directly with no network and no OCR.

Rebuild the degraded set (slow — OCR over every page):

```bash
python3 pipeline/degrade.py
python3 pipeline/run_degraded.py
```

Layout:

```
corpus/            manifest.json, pdf/, degraded/
pipeline/          textlayer.py (text + OCR), fields.py (hardened), baseline.py, degrade.py
eval/              ground_truth.json, evaluate.py
web/               index.html, app.js, styles.css, data/ (generated)
serve.py           static server + /api/upload
docs/shots/        screenshots of each view
```

## 15-minute walkthrough

1. **Overview, hardened** (1 min) — 98.3%, one silent failure, zero empty fields.
   Say out loud that this number is the easy one.
2. **Switch to the naive baseline** (3 min) — same documents, 60.8%, 75 silent errors,
   29 of 30 documents affected. Open the silent-failure list and read three rows:
   `SLP 21292/2026` where the case number is `Civil Appeal 13542/2026`, a judgment
   date that is the lower court's, and a petitioner that is the word `…APPELLANT`.
3. **A document view** (4 min) — open d01. Show the page image, the case-number field
   with its evidence span and the rejected candidate in the running header, and the
   confidence bar. Point at the truth line under the field.
4. **Switch to degraded scans** (4 min) — 82.8%, 5 silent, 4 of 8 documents. Open d25
   and show `W.P.(C) 17199/2026` marked silent-wrong against `17139/2026`, with the OCR
   confidence sitting at 0.48 while the page itself looks fine at a glance.
5. **Upload** (2 min) — drop in a judgment of their choosing and read the fields,
   confidence and OCR provenance live.
6. **Close** (1 min) — the harness is the product: fields, provenance, two error
   classes, and a stress set that measures what the scan actually costs.

## Licence

MIT. See `LICENSE`.

Built by Pragnya Khandelwal. [github.com/PragnyaKhandelwal](https://github.com/PragnyaKhandelwal) · [@Pragnya1511](https://x.com/Pragnya1511)
