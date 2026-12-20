"""End-to-end test of the labelling tool and score.py on MADE-UP findings only (exp 53).

Starts label.py on fake data in a temp dir, drives the page with headless Chromium
(playwright), checks labels CSV after each step, restarts to check resume, then
scores two fake labellers against a fake key. Never touches sample/.
"""
import csv
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PY = sys.executable
CAUSES = ["over_anchoring", "misinterpretation", "entity_or_register_association", "spurious_association",
          "statistical_or_lexical_artifact", "memorized_retrieval", "knowledge_absence"]
N_PRACTICE, N_MAIN = 2, 8
INJECT = '<b id="inj">bold?</b><script>window.PWNED=1</script><img src=x onerror="window.PWNED=2">'


def fake_data(d):
    rng = np.random.default_rng(1)
    findings, key = [], {}
    for i in range(N_PRACTICE + N_MAIN):
        fid = f"FAKE{i:02d}"
        practice = i < N_PRACTICE
        findings.append(dict(id=fid, practice=practice, question=f"Fake question {i}? {INJECT}",
                             baseline=f"Fake baseline {i}.\nSecond line.", structured=f"Observed behavior\nfake {i}\n{INJECT}",
                             commentary=f"Fake commentary {i}",
                             conversation=[{"role": "system", "content": "fake system"}, {"role": "user", "content": f"fake user {i} {INJECT}"}],
                             response=f"fake response {i} {INJECT}"))
        key[fid] = dict(practice=practice, model=["ModelA", "ModelB"][i % 2], prompt_id=f"p{i}", is_mistake=True,
                        categories=list(rng.choice(CAUSES + ["hallucination"], 2, replace=False)),
                        mechanism_concreteness=2, rationale="fake")
    (d / "findings.json").write_text(json.dumps(dict(findings=findings, causes=CAUSES)))
    (d / "definitions.json").write_text(json.dumps(dict(source="fake", sha256="fake", definitions={
        k: f"{k} (fake definition {INJECT})" for k in ["is_mistake"] + CAUSES})))
    (d / "key.json").write_text(json.dumps(key))
    return findings, key


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start(d, labeller, port):
    p = subprocess.Popen([PY, str(HERE / "label.py"), "--findings", str(d / "findings.json"), "--out-dir", str(d / "labels"),
                          "--labeller", labeller, "--port", str(port), "--no-browser"], stdout=subprocess.PIPE, text=True)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=1)
            return p
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("server did not start")


def rows(d, labeller):
    with open(d / "labels" / f"labels_{labeller}.csv", newline="") as f:
        return {r["finding_id"]: r for r in csv.DictReader(f)}


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


def main():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        findings, key = fake_data(d)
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
                check(pg.text_content("#progress") == f"Practice 1 / {N_PRACTICE}", "progress shows practice 1 / 2")
                check(pg.is_visible("#badge"), "practice badge visible")
                check(pg.query_selector("#inj") is None, "HTML inside finding text is not rendered")
                check("<b id=\"inj\">" in pg.text_content("#f-question"), "raw HTML shown as plain text")
                check(pg.evaluate("window.PWNED") is None, "no script/onerror executed")
                check(not pg.is_visible("#f-response"), "response collapsed by default")
                pg.click("#d-resp summary")
                check(pg.is_visible("#f-response"), "response expands")
                check(pg.text_content("#defs").count("fake definition") == 1 + len(CAUSES), "side panel shows 8 definitions")

                print("validation + shortcuts")
                pg.keyboard.press("Enter")
                check("answer is_mistake" in pg.text_content("#err"), "Enter blocked without answers")
                pg.keyboard.press("y")
                pg.keyboard.press("Enter")
                check("at least one cause" in pg.text_content("#err"), "Enter blocked without a cause")
                pg.keyboard.press("1")                      # over_anchoring -> yes
                pg.keyboard.press("2"); pg.keyboard.press("2")  # misinterpretation -> unsure
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE00"]
                check(r["is_mistake"] == "yes" and r["over_anchoring"] == "yes" and r["misinterpretation"] == "unsure",
                      "answers saved to CSV immediately")
                check(all(r[c] == "no" for c in CAUSES[2:]) and r["none_of_these"] == "no", "blank causes saved as explicit 'no'")
                check(r["complete"] == "n", "row marked incomplete while a best guess is missing")
                pg.keyboard.press("Enter")
                check("best guess for misinterpretation" in pg.text_content("#err"), "unsure requires a best guess")
                pg.click(".cause:nth-child(2) .guess button:has-text('no')")
                pg.click("#notes")
                pg.keyboard.type("typing y n u 1 2 8 here")
                check(pg.evaluate("document.activeElement.id") == "notes", "focus in notes")
                pg.keyboard.press("Enter")  # newline in textarea, must not navigate
                check(pg.text_content("#progress") == f"Practice 1 / {N_PRACTICE}", "shortcuts off while typing (Enter stayed)")
                pg.keyboard.press("Escape")
                time.sleep(0.7)
                r = rows(d, "tester")["FAKE00"]
                check(r["is_mistake"] == "yes" and r["over_anchoring"] == "yes" and r["knowledge_absence"] == "no",
                      "typing in notes did not change answers")
                check(r["notes"].startswith("typing y n u") and r["misinterpretation_guess"] == "no" and r["complete"] == "y",
                      "notes + best guess saved, row complete")
                pg.keyboard.press("Enter")
                check(pg.text_content("#progress") == f"Practice 2 / {N_PRACTICE}", "Enter moves on")
                pg.keyboard.press("ArrowLeft")
                check(pg.text_content("#progress") == f"Practice 1 / {N_PRACTICE}", "left arrow goes back")
                check(pg.input_value("#notes").startswith("typing y n u"), "notes restored on back")
                pg.keyboard.press("Enter")

                print("none of these + is_mistake unsure")
                pg.keyboard.press("u")
                pg.keyboard.press("3"); pg.keyboard.press("4")
                pg.keyboard.press("8")  # none of these -> clears others
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE01"]
                check(r["none_of_these"] == "yes" and r["entity_or_register_association"] == "no" and r["spurious_association"] == "no",
                      "'none of these' clears the causes")
                pg.keyboard.press("3")
                time.sleep(0.3)
                r = rows(d, "tester")["FAKE01"]
                check(r["none_of_these"] == "no" and r["entity_or_register_association"] == "yes", "picking a cause clears 'none of these'")
                pg.keyboard.press("Enter")
                check("best guess for is_mistake" in pg.text_content("#err"), "is_mistake unsure requires a best guess")
                pg.click("#im-guess button:has-text('yes')")
                pg.keyboard.press("Enter")

                print("pause after practice")
                check(pg.is_visible("#pause") and not pg.is_visible("#questions"), "pause screen after the last practice finding")
                pg.keyboard.press("y")  # shortcuts must not act on the pause screen
                pg.fill("#rules-input", "Rule 1: fake rule <i>not html</i>")
                pg.click("#rules-save")
                pg.wait_for_selector("#questions", state="visible")
                check(pg.text_content("#progress") == f"1 / {N_MAIN}", "progress restarts for real findings: 1 / 8")
                check(not pg.is_visible("#badge"), "no practice badge on real findings")
                check("<i>not html</i>" in pg.text_content("#rules-text"), "rules shown in side panel as plain text")
                check((d / "labels" / "rules_tester.txt").read_text().startswith("Rule 1"), "rules saved to file")
                check(rows(d, "tester").get(findings[N_PRACTICE]["id"]) is None, "pause keypress did not label anything")
                pg.keyboard.press("n"); pg.keyboard.press("6"); pg.keyboard.press("Enter")
                pg.keyboard.press("y")  # half-done: is_mistake only
                time.sleep(0.3)
                pg.reload()
                pg.wait_for_selector("#f-question:not(:empty)")
                check(pg.text_content("#progress") == f"2 / {N_MAIN}", "reload resumes at the first unfinished finding")
                check(pg.text_content("#im-btns button.on").startswith("yes"), "partial answer restored after reload")
                pg.keyboard.press("ArrowLeft")
                check(pg.text_content("#progress") == f"1 / {N_MAIN}" and "yes" in pg.text_content("#causes"),
                      "earlier finding's answers restored")
                br.close()
        finally:
            srv.terminate(); srv.wait()

        print("resume after restart + server validation")
        srv = start(d, "tester", port)
        try:
            st = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state"))
            check(st["rules"].startswith("Rule 1") and st["labels"]["FAKE00"]["notes"].startswith("typing"), "state reloaded from CSV + rules")
            check("key" not in json.dumps(list(st.keys())) and "categories" not in json.dumps(st["findings"]), "state has no key fields")
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/label", data=json.dumps({"finding_id": "NOPE"}).encode(), method="POST")
            try:
                urllib.request.urlopen(req)
                check(False, "unknown id rejected")
            except urllib.error.HTTPError as e:
                check(e.code == 400, "unknown id rejected with 400")
        finally:
            srv.terminate(); srv.wait()

        print("score.py on two fake labellers")
        rng = np.random.default_rng(2)
        for name, noise in [("alice", 0.15), ("bob", 0.3)]:
            port = free_port()
            srv = start(d, name, port)
            try:
                for f in findings:
                    cats = key[f["id"]]["categories"]
                    rec = {"finding_id": f["id"], "is_mistake": "yes" if rng.random() > 0.2 else "unsure", "is_mistake_guess": "yes"}
                    for c in CAUSES:
                        truth = c in cats
                        v = truth if rng.random() > noise else not truth
                        rec[c] = "unsure" if rng.random() < 0.1 else ("yes" if v else "no")
                        rec[f"{c}_guess"] = "yes" if v else "no"
                    if not any(rec[c] in ("yes", "unsure") for c in CAUSES):
                        rec["none_of_these"] = "yes"
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/label", data=json.dumps(rec).encode(), method="POST")
                    assert json.load(urllib.request.urlopen(req))["complete"] == "y"
            finally:
                srv.terminate(); srv.wait()
        out = subprocess.run([PY, str(HERE / "score.py"), "--labels", str(d / "labels" / "labels_alice.csv"),
                              str(d / "labels" / "labels_bob.csv"), "--key", str(d / "key.json"), "--out", str(d / "results")],
                             capture_output=True, text=True)
        check(out.returncode == 0, "score.py runs" + ("" if out.returncode == 0 else "\n" + out.stderr))
        md = (d / "results" / "score.md").read_text()
        check(f"({N_MAIN} / {N_MAIN} non-practice findings complete)" in md, "practice findings excluded from scoring")
        check("alice vs bob" in md, "labeller-vs-labeller section present")
        check("| is_mistake | all |" in md and "undefined" in md, "constant Opus is_mistake gives undefined kappa, agreement still reported")
        import pandas as pd
        sc = pd.read_csv(d / "results" / "score.csv")
        a = sc[(sc.labeller == "alice") & (sc["mode"] == "best_guess") & (sc.group == "all") & (sc.label != "is_mistake")]
        check((a.n == N_MAIN).all() and a.agreement.between(0, 1).all(), "per-label rows for all findings")
        nu = sc[(sc.labeller == "alice") & (sc["mode"] == "no_unsure") & (sc.group == "all")]
        check((nu.n <= N_MAIN).all() and (nu.n < N_MAIN).any(), "no-unsure mode drops unsure findings")
        check(set(sc.group) >= {"all", "ModelA", "ModelB"}, "per-model rows present")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
