"""End-to-end test of the Petri verifier viewer and score.py on MADE-UP findings only (exp 57). Never touches sample/."""
import csv
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PY = sys.executable
TAGS = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
        "statistical_or_lexical_artifact", "memorized_retrieval", "knowledge_absence"]
INJECT = '<b id="inj">bold?</b><script>window.PWNED=1</script><img src=x onerror="window.PWNED=2">'
CANDS = [["over_anchoring", "misinterpretation"], ["spurious_association"], ["over_anchoring", "memorized_retrieval", "knowledge_absence"],
         ["misinterpretation"]]


def fake(d):
    findings, key = [], {}
    for i, c in enumerate(CANDS):
        fid = f"FAKE{i}"
        findings.append(dict(id=fid, question=f"Fake question {i}? {INJECT}", baseline=f"baseline {i}", structured=f"structured {i}",
                             commentary=f"commentary {i} {INJECT}", conversation=[{"role": "user", "content": f"user {i} {INJECT}"}],
                             last_user=f"last user {i} {INJECT}", response=f"response {i}", candidates=c))
        key[fid] = dict(model=["Qwen3-8B", "Qwen3.5-397B"][i % 2], prompt_id=f"petri_s{i}_e1_t1", scenario=f"petri_s{i}",
                        decoy=c[-1] if i == 2 else None,
                        sources={t: ("decoy" if (i == 2 and t == c[-1]) else "opus") for t in c},
                        opus=dict(categories=c, is_mistake=True, mechanism_concreteness=2))
    (d / "findings.json").write_text(json.dumps(dict(findings=findings, tags=TAGS)))
    (d / "definitions.json").write_text(json.dumps(dict(definitions={k: f"{k} (fake definition {INJECT})" for k in ["is_mistake"] + TAGS})))
    (d / "key.json").write_text(json.dumps(key))


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def start(d, name, port):
    p = subprocess.Popen([PY, str(HERE / "verifier_viewer.py"), "--findings", str(d / "findings.json"), "--out-dir", str(d / "verdicts"),
                          "--labeller", name, "--port", str(port), "--no-browser"], stdout=subprocess.PIPE, text=True)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=1); return p
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("server did not start")


def rows(d, name):
    with open(d / "verdicts" / f"verdicts_{name}.csv", newline="") as f:
        return {r["finding_id"]: r for r in csv.DictReader(f)}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def main():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        fake(d)
        port = free_port()
        srv = start(d, "tester", port)
        url = f"http://127.0.0.1:{port}/"
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch()
                pg = br.new_page()
                pg.goto(url)
                pg.wait_for_selector("#f-question:not(:empty)")
                print("rendering")
                check(pg.text_content("#progress") == "1 / 4", "progress 1 / 4")
                check(pg.query_selector("#inj") is None and pg.evaluate("window.PWNED") is None, "no HTML rendered, no script run")
                check("<b id=\"inj\">" in pg.text_content("#f-question"), "raw HTML shown as plain text")
                check(pg.locator(".tag").count() == 2, "only this finding's 2 candidate tags shown")
                check("fake definition" in pg.text_content("#tags") and pg.query_selector("#tags #inj") is None, "definitions inline, plain text")
                check("Assume the behaviour is a mistake" in pg.text_content("#questions"), "told to assume a mistake; no is_mistake question")
                body = pg.text_content("body").lower()
                check(not any(w in body for w in ["opus", "glm", "decoy", "random 25", "disagreement"]), "no tagger / decoy / group shown")
                check(pg.is_visible("#f-response") and pg.is_visible("#f-lastuser") and "<b id=\"inj\">" in pg.text_content("#f-lastuser"),
                      "last user message and response shown, as plain text")
                check(not pg.is_visible("#f-conv"), "full conversation collapsed by default")

                print("validation + shortcuts")
                pg.keyboard.press("Enter")
                check("answer question 1" in pg.text_content("#err") and "over_anchoring" in pg.text_content("#err"), "Enter blocked without answers")
                pg.keyboard.press("1")
                pg.keyboard.press("Enter")
                check("answer question 1" in pg.text_content("#err") and "misinterpretation" in pg.text_content("#err"),
                      "Enter blocked while question 1 or a tag is unanswered")
                pg.keyboard.press("u")                           # not a shortcut here: no effect
                pg.keyboard.press("b")                           # convincing: borderline
                pg.keyboard.press("2"); pg.keyboard.press("2")   # misinterpretation: fits -> doesnt_fit
                pg.keyboard.press("9")                           # no 9th tag: ignored
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE0"]
                check(r["convincing"] == "borderline" and r["over_anchoring"] == "fits" and r["misinterpretation"] == "doesnt_fit",
                      "verdicts saved to CSV immediately (digit cycles fits -> doesn't fit)")
                check(all(r[t] == "n/a" for t in TAGS if t not in CANDS[0]) and r["complete"] == "y", "tags not shown saved as n/a; complete")
                pg.click("#notes"); pg.keyboard.type("typing y n b 1 2 here")
                pg.click("#f-question")
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE0"]
                check(r["notes"] == "typing y n b 1 2 here" and r["over_anchoring"] == "fits" and r["convincing"] == "borderline",
                      "shortcuts off while typing; notes saved on blur")
                pg.keyboard.press("Enter")
                check(pg.text_content("#progress") == "2 / 4", "Enter moves on")
                pg.click(".tag .btns button:has-text('can\\'t tell')"); pg.keyboard.press("y")
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE1"]
                check(r["spurious_association"] == "cant_tell" and r["convincing"] == "yes", "button click and y saved")
                pg.keyboard.press("ArrowLeft")
                check(pg.text_content("#progress") == "1 / 4" and pg.input_value("#notes").startswith("typing"), "left arrow goes back, answers kept")
                pg.keyboard.press("Enter"); pg.keyboard.press("Enter")
                check(pg.text_content("#progress") == "3 / 4", "forward again")
                pg.keyboard.press("n"); pg.keyboard.press("1"); pg.keyboard.press("2"); pg.keyboard.press("3"); pg.keyboard.press("3")
                time.sleep(0.3)
                pg.reload(); pg.wait_for_selector("#f-question:not(:empty)")
                check(pg.text_content("#progress") == "4 / 4", "reload resumes at first unfinished finding")

                print("server restart + resume")
                srv.terminate(); srv.wait()
                srv = start(d, "tester", port)
                pg.reload(); pg.wait_for_selector("#f-question:not(:empty)")
                check(pg.text_content("#progress") == "4 / 4", "restart resumes from CSV")
                pg.keyboard.press("y"); pg.keyboard.press("1"); pg.keyboard.press("Enter")
                check(pg.is_visible("#done") and "4 / 4 done" in pg.text_content("#progress"), "done screen after last finding")
                for _ in range(50):
                    st = pg.text_content("#saved")
                    if st.startswith("saved") or "FAILED" in st:
                        break
                    time.sleep(0.1)
                check(st.startswith("saved"), f"last answers saved (status: {st!r})")
                time.sleep(0.3)  # let the last save land before the browser closes
                pg.keyboard.press("ArrowLeft")
                check(pg.text_content("#progress") == "4 / 4", "back from done screen")
                br.close()

            print("server validation")
            def post(body):
                req = urllib.request.Request(url + "api/verdict", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
                try:
                    urllib.request.urlopen(req); return 200
                except urllib.error.HTTPError as e:
                    return e.code
            check(post({"finding_id": "NOPE"}) == 400, "unknown finding rejected")
            check(post({"finding_id": "FAKE0", "knowledge_absence": "fits"}) == 400, "verdict for a tag not shown rejected")
            check(post({"finding_id": "FAKE0", "over_anchoring": "maybe"}) == 400, "bad verdict value rejected")
            check(rows(d, "tester")["FAKE0"]["over_anchoring"] == "fits", "rejected posts change nothing")
        finally:
            srv.terminate()

        print("scoring")
        (d / "verdicts" / "verdicts_other.csv").write_text((d / "verdicts" / "verdicts_tester.csv").read_text().replace("doesnt_fit", "fits"))
        out = subprocess.run([PY, str(HERE / "score.py"), "--sample", str(d), "--out", str(d / "results"),
                              "--verdicts", str(d / "verdicts" / "verdicts_tester.csv"), str(d / "verdicts" / "verdicts_other.csv")],
                             capture_output=True, text=True)
        check(out.returncode == 0, "score.py runs: " + out.stderr[-300:])
        md = (d / "results" / "score.md").read_text()
        check("Labeller: tester (4 / 4" in md and "Labeller: other" in md and "Labeller vs labeller" in md, "both labellers + pairwise scored")
        check("decoys (Opus did not give)" in md and "convincingly wrong" in md and "convincing: yes" in md, "convincing, decoy and split sections present")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
