"""Local blind-labelling tool (exp 53). Standard library only, localhost only.

    python label.py --labeller NAME        # labels/labels_NAME.csv, rules in labels/rules_NAME.txt
    python label.py                         # labels/labels.csv

Reads only sample/findings.json and sample/definitions.json. Never reads key.json.
Every answer is written to the CSV immediately (one row per finding, rewritten atomically).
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
ANS = {"yes", "no", "unsure"}
GUESS = {"yes", "no"}


def columns(causes):
    cols = ["finding_id", "practice", "is_mistake", "is_mistake_guess"]
    for c in causes:
        cols += [c, f"{c}_guess"]
    return cols + ["none_of_these", "notes", "complete", "timestamp"]


def is_complete(r, causes):
    if r["is_mistake"] not in ANS:
        return False
    if r["is_mistake"] == "unsure" and r["is_mistake_guess"] not in GUESS:
        return False
    for c in causes:
        if r[c] == "unsure" and r[f"{c}_guess"] not in GUESS:
            return False
    return r["none_of_these"] == "yes" or any(r[c] in ("yes", "unsure") for c in causes)


class Store:
    def __init__(self, findings_path, out_dir, labeller):
        data = json.loads(Path(findings_path).read_text())
        self.findings, self.causes = data["findings"], data["causes"]
        self.defs = json.loads((Path(findings_path).parent / "definitions.json").read_text())
        self.ids = {f["id"]: f for f in self.findings}
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = f"_{labeller}" if labeller else ""
        self.csv_path = out_dir / f"labels{suffix}.csv"
        self.rules_path = out_dir / f"rules{suffix}.txt"
        self.labeller = labeller or ""
        self.cols = columns(self.causes)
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
        r = {k: "" for k in self.cols}
        r["finding_id"] = fid
        r["practice"] = "y" if self.ids[fid]["practice"] else "n"
        im = rec.get("is_mistake") or ""
        if im not in ANS | {""}:
            raise ValueError("bad is_mistake")
        r["is_mistake"] = im
        r["is_mistake_guess"] = (rec.get("is_mistake_guess") or "") if im == "unsure" else ""
        none = rec.get("none_of_these") == "yes"
        for c in self.causes:
            v = rec.get(c) or "no"
            if v not in ANS:
                raise ValueError(f"bad {c}")
            if none:
                v = "no"
            r[c] = v  # blank is saved as an explicit "no"
            r[f"{c}_guess"] = (rec.get(f"{c}_guess") or "") if v == "unsure" else ""
        for k in [k for k in r if k.endswith("_guess")]:
            if r[k] not in GUESS | {""}:
                raise ValueError(f"bad {k}")
        r["none_of_these"] = "yes" if none else "no"
        r["notes"] = str(rec.get("notes") or "")[:10000]
        r["complete"] = "y" if is_complete(r, self.causes) else "n"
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

    def save_rules(self, text):
        with self.lock:
            self.rules_path.write_text(str(text)[:50000])

    def state(self):
        return dict(labeller=self.labeller, csv=self.csv_path.name, findings=self.findings, causes=self.causes,
                    definitions=self.defs["definitions"], labels=self.rows,
                    rules=self.rules_path.read_text() if self.rules_path.exists() else None)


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
                if self.path == "/api/label":
                    return self.send(200, store.save(body))
                if self.path == "/api/rules":
                    store.save_rules(body.get("rules", ""))
                    return self.send(200, {"ok": True})
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            self.send(404, {"error": "not found"})

    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labeller", default="", help="your name; labels go to labels/labels_NAME.csv")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--findings", default=str(HERE / "sample" / "findings.json"))
    ap.add_argument("--out-dir", default=str(HERE / "labels"))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if a.labeller and not re.fullmatch(r"[A-Za-z0-9_-]+", a.labeller):
        raise SystemExit("--labeller: letters, digits, _ and - only")
    assert Path(a.findings).name != "key.json"
    store = Store(a.findings, a.out_dir, a.labeller)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store))
    url = f"http://127.0.0.1:{a.port}/"
    print(f"labelling as {a.labeller or '(default)'} -> {store.csv_path}\nopen {url}  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
