const FIELDS = ["court","case_number","petitioner","respondent","judgment_date","bench","outcome","citation"];
const MODE_BLURB = {
  hardened: "The hardened parser scopes each field to the part of the document that owns it: case number from the caption, parties from role markers, date from an explicit decision field or the signature block, outcome from the operative paragraph. It was tuned on this corpus, so treat 98% as an upper bound for this sample rather than an estimate for new documents.",
  baseline: "The naive parser takes the first pattern that matches anywhere in the document and reports it with confidence 0.9. It is what a competent first pass looks like before anyone measures it. It returns a value for 232 of 240 fields — and 75 of those values are wrong.",
  degraded: "The same documents re-rendered as low-quality scans (110 dpi, JPEG q32, 0.7° rotation, no text layer) and pushed through the same parser with OCR. The ground truth is unchanged. This is a derived stress set, not new corpus material."
};

let DATA = null, MODE = "hardened", VIEW = "overview", DOC = null;

const fmt = n => (n === null || n === undefined) ? "—" : String(n);
const pct = x => (x * 100).toFixed(1) + "%";

function summaryFor(mode) {
  const m = DATA.eval[mode];
  const total = m.summary.field_instances;
  return {
    ...m.summary,
    accuracy: m.summary.correct / total,
    silent: m.summary.silent_wrong,
    loud: m.summary.loud_missing,
    docs: m.summary.documents
  };
}

function renderKpis() {
  const s = summaryFor(MODE);
  const el = document.getElementById("kpis");
  el.innerHTML = `
    <div class="kpi ${s.accuracy > 0.9 ? "good" : "warn"}">
      <div class="n">${pct(s.accuracy)}</div>
      <div class="l">fields exactly right</div>
      <div class="x">${s.correct} of ${s.field_instances} field instances · ${s.near} near misses</div>
    </div>
    <div class="kpi bad">
      <div class="n">${s.silent}</div>
      <div class="l">silently wrong</div>
      <div class="x">${s.high_confidence_wrong} of them at confidence ≥ 0.70</div>
    </div>
    <div class="kpi warn">
      <div class="n">${s.loud}</div>
      <div class="l">loudly missing</div>
      <div class="x">empty field — visible to whoever reads the output</div>
    </div>
    <div class="kpi">
      <div class="n">${s.docs_with_silent_failure}/${s.documents}</div>
      <div class="l">documents carrying a silent error</div>
      <div class="x">${s.silent_share_of_errors ? Math.round(s.silent_share_of_errors*100) : 0}% of all errors are silent</div>
    </div>`;
  document.getElementById("modeblurb").textContent = MODE_BLURB[MODE];
}

function renderFieldBars() {
  const pf = DATA.eval[MODE].per_field;
  const el = document.getElementById("fieldbars");
  el.innerHTML = FIELDS.map(f => {
    const v = pf[f];
    const tot = v.correct + v.near + v.silent_wrong + v.loud_missing;
    const seg = (n, cls) => n ? `<span class="${cls}" style="width:${(n / tot) * 100}%"></span>` : "";
    return `<div class="fbrow">
      <div class="fblabel">${f}</div>
      <div class="fb">${seg(v.correct, "c")}${seg(v.near, "n")}${seg(v.silent_wrong, "s")}${seg(v.loud_missing, "l")}</div>
      <div class="fbnum">${v.correct}/${tot} right · ${v.silent_wrong} silent</div>
    </div>`;
  }).join("") + `<div class="hint" style="margin-top:12px">
     <span class="pill correct">correct</span> <span class="pill near">near</span>
     <span class="pill silent">silently wrong</span> <span class="pill loud">loudly missing</span></div>`;
}

function renderCalibration() {
  const calib = DATA.eval[MODE].calibration;
  document.getElementById("calib").innerHTML = `
    <tr><th>confidence</th><th>fields</th><th>right or near</th></tr>
    ${calib.map(c => `<tr><td class="conf">${c.bucket}</td><td>${c.n}</td><td>${pct(c.accuracy)}</td></tr>`).join("")}`;
}

function renderFailures() {
  const fails = DATA.eval[MODE].failures;
  const el = document.getElementById("failures");
  if (!fails.length) {
    el.innerHTML = `<tr><td class="hint">No silent failures in this mode.</td></tr>`;
    return;
  }
  el.innerHTML = `<tr><th>doc</th><th>field</th><th>returned</th><th>hand-checked truth</th><th>confidence</th><th>what it breaks</th></tr>` +
    fails.map(f => `<tr>
      <td><a href="#" onclick="openDoc('${f.doc_id}');return false;" class="conf">${f.doc_id}</a></td>
      <td class="conf">${f.field}</td>
      <td>${escapeHtml(fmt(f.returned))}</td>
      <td>${escapeHtml(fmt(f.truth))}</td>
      <td><span class="pill ${f.high_confidence ? "silent" : "loud"}">${f.confidence.toFixed(2)}</span></td>
      <td class="hint" style="margin:0">${f.impact}</td>
    </tr>`).join("");
}

function renderDocList() {
  const el = document.getElementById("doclist");
  el.innerHTML = DATA.docs.map(d => {
    const v = d.verdicts[MODE] || {};
    const dots = FIELDS.map(f => {
      const verdict = v[f] ? v[f].verdict : "loud_missing";
      return `<i class="dot ${verdict}" title="${f}: ${verdict}"></i>`;
    }).join("");
    const c = (d.modes[MODE] && d.modes[MODE].fields.case_number.value) || d.truth.case_number;
    const missing = !d.modes[MODE];
    return `<div class="docrow ${DOC === d.doc_id ? "active" : ""}" onclick="openDoc('${d.doc_id}')">
      <div><div class="id">${d.doc_id} · ${d.court === "supreme_court" ? "Supreme Court" : "Delhi HC"} · ${d.pages}p</div>
      <div class="case">${escapeHtml(c)}</div></div>
      <div class="dots">${missing ? '<span class="conf" style="opacity:.5">n/a</span>' : dots}</div></div>`;
  }).join("");
}

function openDoc(id) {
  DOC = id;
  showView("documents");
  renderDocList();
  const d = DATA.docs.find(x => x.doc_id === id);
  const rec = d.modes[MODE];
  const verdicts = d.verdicts[MODE] || {};
  const el = document.getElementById("docdetail");
  if (!rec) {
    el.innerHTML = `<p class="empty">This document is not in the ${MODE} run.</p>`;
    return;
  }
  const fields = FIELDS.map(f => {
    const fd = rec.fields[f];
    const v = verdicts[f] || {};
    const value = Array.isArray(fd.value) ? fd.value.join(", ") : fd.value;
    const truth = Array.isArray(d.truth[f]) ? d.truth[f].join(", ") : d.truth[f];
    const alts = (fd.alternatives || []).map(a => `${escapeHtml(fmt(a.value))} <span style="opacity:.6">(p${a.page}${a.note ? " · " + escapeHtml(a.note) : ""})</span>`).join(" · ");
    return `<div class="field ${v.verdict || ""}">
      <div class="k">${f} <span class="pill ${v.verdict || ""}" style="float:right">${v.verdict || ""}</span></div>
      <div class="v">${escapeHtml(fmt(value)) || "<em>empty</em>"}</div>
      <div class="bar"><i style="width:${Math.round((fd.confidence || 0) * 100)}%"></i></div>
      <div class="t">confidence ${(fd.confidence || 0).toFixed(2)} · ${escapeHtml(fd.method || "")}</div>
      ${v.verdict && v.verdict !== "correct" ? `<div class="t" style="margin-top:6px">truth: <b>${escapeHtml(fmt(truth))}</b></div>` : ""}
      <div class="ev">p${fd.evidence.page}: ${escapeHtml(fd.evidence.quote || "")}</div>
      ${alts ? `<div class="alts">rejected: ${alts}</div>` : ""}
      ${fd.note ? `<div class="alts">note: ${escapeHtml(fd.note)}</div>` : ""}
    </div>`;
  }).join("");

  el.innerHTML = `
    <div class="dochead">
      <div>
        <h2>${escapeHtml(d.truth.case_number)} <span class="pill ok">hand-checked</span></h2>
        <div class="meta">${d.doc_id} · ${d.pages} pages · ${Math.round(d.bytes / 1024)} KB · sha256 ${d.sha256.slice(0, 12)}…</div>
        <div class="meta" style="margin-top:4px">${escapeHtml(d.url)}</div>
      </div>
      <div style="text-align:right">
        <span class="pill ${rec.document.ocr_pages ? "loud" : "ok"}">${rec.document.text_layer_pages} text pages · ${rec.document.ocr_pages} OCR</span>
      </div>
    </div>
    <div class="pages">${d.images.map(src => `<img src="${src}" alt="page image">`).join("")}</div>
    <div class="fields">${fields}</div>`;
}

function renderUpload(html) { document.getElementById("uploadresult").innerHTML = html; }

function escapeHtml(s) {
  return String(s === null || s === undefined ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function showView(v) {
  VIEW = v;
  document.querySelectorAll("#tabs button").forEach(b => b.classList.toggle("active", b.dataset.view === v));
  document.querySelectorAll(".view").forEach(s => s.classList.toggle("active", s.id === "view-" + v));
}

function setMode(m) {
  MODE = m;
  document.querySelectorAll("#modes button").forEach(b => b.classList.toggle("active", b.dataset.mode === m));
  renderKpis(); renderFieldBars(); renderCalibration(); renderFailures(); renderDocList();
  if (DOC) openDoc(DOC);
}

document.getElementById("modes").addEventListener("click", e => {
  if (e.target.dataset.mode) setMode(e.target.dataset.mode);
});
document.getElementById("tabs").addEventListener("click", e => {
  if (e.target.dataset.view) showView(e.target.dataset.view);
});

document.getElementById("file").addEventListener("change", async e => {
  const f = e.target.files[0];
  if (!f) return;
  renderUpload(`<p class="hint">Running extraction…</p>`);
  const body = new FormData();
  body.append("file", f);
  try {
    const r = await fetch("/api/upload", { method: "POST", body });
    const j = await r.json();
    if (j.error) { renderUpload(`<p class="hint">${escapeHtml(j.error)}</p>`); return; }
    const rec = j.record;
    const rows = FIELDS.map(f => {
      const fd = rec.fields[f];
      const value = Array.isArray(fd.value) ? fd.value.join(", ") : fd.value;
      return `<tr><td class="conf">${f}</td><td>${escapeHtml(fmt(value))}</td>
        <td><span class="pill ${fd.confidence >= 0.7 ? "ok" : fd.confidence >= 0.4 ? "loud" : "silent"}">${fd.confidence.toFixed(2)}</span></td>
        <td class="hint" style="margin:0">${escapeHtml(fd.method)}</td></tr>`;
    }).join("");
    renderUpload(`<h2 style="margin-bottom:6px">${escapeHtml(f.name)}</h2>
      <p class="hint">${rec.document.pages} pages · ${rec.document.text_layer_pages} with a text layer · ${rec.document.ocr_pages} OCR'd${rec.document.mean_ocr_conf ? " (mean word confidence " + rec.document.mean_ocr_conf + ")" : ""}</p>
      <table class="failures"><tr><th>field</th><th>value</th><th>confidence</th><th>method</th></tr>${rows}</table>
      ${rec.flags.length ? `<pre>${escapeHtml(rec.flags.join("\n"))}</pre>` : ""}`);
  } catch (err) {
    renderUpload(`<p class="hint">Upload needs the local server: run <code>python3 serve.py</code> and open http://localhost:8765</p>`);
  }
});

function applyHash() {
  const h = new URLSearchParams(location.hash.replace(/^#/, ""));
  if (h.get("mode") && ["hardened","baseline","degraded"].includes(h.get("mode"))) setMode(h.get("mode"));
  if (h.get("view")) showView(h.get("view"));
  if (h.get("doc")) openDoc(h.get("doc"));
}

fetch("data/corpus.json").then(r => r.json()).then(d => {
  DATA = d;
  document.getElementById("sources").textContent =
    d.corpus.documents + " documents from " + d.corpus.sources.join(", ");
  setMode("hardened");
  applyHash();
});
