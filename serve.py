"""Local demo server: static UI + one upload endpoint that runs the extractor live.

    python3 serve.py            # http://localhost:8765

No framework, no build step. The upload path is the same code the corpus run uses,
so what you see on your own PDF is what the benchmark measured.
"""
import json
import os
import re
import sys
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pipeline.fields import extract_document

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PORT = int(os.environ.get("PORT", 8765))


def parse_multipart(body, boundary):
    out = {}
    sep = b"--" + boundary
    for chunk in body.split(sep):
        if b"\r\n\r\n" not in chunk:
            continue
        head, data = chunk.split(b"\r\n\r\n", 1)
        m = re.search(rb'name="([^"]+)"', head)
        if not m:
            continue
        name = m.group(1).decode()
        data = data.rstrip(b"\r\n-")
        out[name] = data
    return out


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path != "/api/upload":
            self.send_error(404)
            return
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            self._json({"error": "expected multipart/form-data"})
            return
        boundary = ctype.split("boundary=")[-1].strip().strip('"').encode()
        length = int(self.headers.get("Content-Length", 0))
        if length > 60 * 1024 * 1024:
            self._json({"error": "file too large (60 MB limit)"})
            return
        body = self.rfile.read(length)
        parts = parse_multipart(body, boundary)
        blob = parts.get("file")
        if not blob or not blob.startswith(b"%PDF"):
            self._json({"error": "that does not look like a PDF"})
            return
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
            fh.write(blob)
            path = fh.name
        try:
            rec = extract_document("upload", path)
            self._json({"record": rec})
        except Exception as e:                     # noqa: BLE001 - surfaced to the UI
            self._json({"error": f"{type(e).__name__}: {e}"})
        finally:
            os.unlink(path)

    def _json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print(f"serving {ROOT} on http://localhost:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
