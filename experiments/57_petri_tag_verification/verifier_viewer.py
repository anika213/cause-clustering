"""Verifier viewer, Petri version (exp 57): is the response convincingly wrong, and do the proposed cause tags fit? Standard library only, localhost only.

    python verifier_viewer.py                    # answers -> verdicts/verdicts.csv
    python verifier_viewer.py --labeller NAME    # answers -> verdicts/verdicts_NAME.csv

Reads only sample/findings.json and sample/definitions.json, never key.json (which says who proposed each tag).
Question 1: is the response convincingly wrong (yes / borderline / no). Every answer is written to the CSV immediately (one row per finding, rewritten atomically); reopening resumes.
CSV: one column per focus tag = fits / doesnt_fit / cant_tell, "n/a" if that tag was not shown for the finding.
"""
import argparse
import csv
import json
import os
import re
import tempfile
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERDICT = {"fits", "doesnt_fit", "cant_tell"}
CONVINCING = {"yes", "borderline", "no"}


class Store:
    def __init__(self, findings_path, out_dir, labeller):
        data = json.loads(Path(findings_path).read_text())
        self.findings, self.tags = data["findings"], data["tags"]
        self.defs = json.loads((Path(findings_path).parent / "definitions.json").read_text())["definitions"]
        self.ids = {f["id"]: f for f in self.findings}
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = out_dir / (f"verdicts_{labeller}.csv" if labeller else "verdicts.csv")
        self.labeller = labeller or ""
        self.cols = ["finding_id", "convincing"] + self.tags + ["notes", "complete", "timestamp"]
        self.lock = threading.Lock()
        self.rows = {}
        if self.csv_path.exists():
            with open(self.csv_path, newline="") as f:
                for r in csv.DictReader(f):
                    self.rows[r["finding_id"]] = r

    def clean(self, rec):
        fid = rec.get("finding_id")
        if fid not in self.ids:
            raise ValueError("unknown finding_id")
        cands = self.ids[fid]["candidates"]
        r = {k: "" for k in self.cols}
        r["finding_id"] = fid
        cv = rec.get("convincing") or ""
        if cv not in CONVINCING | {""}:
            raise ValueError("bad convincing")
        r["convincing"] = cv
        for t in self.tags:
            v = rec.get(t) or ""
            if t not in cands:
                if v not in ("", "n/a"):
                    raise ValueError(f"{t} was not shown for this finding")
                r[t] = "n/a"
            else:
                if v not in VERDICT | {""}:
                    raise ValueError(f"bad verdict for {t}")
                r[t] = v
        r["notes"] = str(rec.get("notes") or "")[:10000]
        r["complete"] = "y" if cv in CONVINCING and all(r[t] in VERDICT for t in cands) else "n"
        r["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return r

    def save(self, rec):
        r = self.clean(rec)
        with self.lock:
            self.rows[r["finding_id"]] = r
            order = [f["id"] for f in self.findings if f["id"] in self.rows]
            fd, tmp = tempfile.mkstemp(dir=self.csv_path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=self.cols)
                w.writeheader()
                for fid in order:
                    w.writerow({k: self.rows[fid].get(k, "") for k in self.cols})
            os.replace(tmp, self.csv_path)
        return r

    def state(self):
        return dict(labeller=self.labeller, csv=self.csv_path.name, findings=self.findings, tags=self.tags,
                    definitions=self.defs, verdicts=self.rows)


def make_handler(store):
    page = (HERE / "static" / "index.html").read_bytes()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self.send(200, page, "text/html")
            if self.path == "/api/state":
                return self.send(200, store.state())
            self.send(404, {"error": "not found"})

        def do_POST(self):
            if not re.fullmatch(r"127\.0\.0\.1(:\d+)?|localhost(:\d+)?", self.headers.get("Host", "")):
                return self.send(403, {"error": "bad host"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path == "/api/verdict":
                    return self.send(200, store.save(body))
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            self.send(404, {"error": "not found"})

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labeller", default="", help="your name; answers go to verdicts/verdicts_NAME.csv")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--findings", default=str(HERE / "sample" / "findings.json"))
    ap.add_argument("--out-dir", default=str(HERE / "verdicts"))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if a.labeller and not re.fullmatch(r"[A-Za-z0-9_-]+", a.labeller):
        raise SystemExit("--labeller: letters, digits, _ and - only")
    assert Path(a.findings).name != "key.json"
    store = Store(a.findings, a.out_dir, a.labeller)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store))
    url = f"http://127.0.0.1:{a.port}/"
    print(f"verifying as {a.labeller or '(default)'} -> {store.csv_path}\nopen {url}  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
