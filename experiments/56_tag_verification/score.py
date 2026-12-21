"""Score human verdicts on proposed tags (exp 56). Run only after verification is finished.

    python score.py                              # every verdicts/verdicts*.csv
    python score.py --verdicts verdicts/verdicts_A.csv

For each labeller (complete findings only):
  - acceptance rate = fits / (fits + doesnt_fit) ("can't tell" counted separately), with a bootstrap 95% CI over
    findings (10,000 resamples, seed 0), for: Opus's tags, GLM's tags, tags both gave, Opus-only, GLM-only, decoys;
    overall and per tag; in the random 25 (representative), the disagreement 25 (weighted toward disagreements,
    so not representative), and all 50.
  (Findings are taken as mistakes: the viewer no longer asks is_mistake.)
With two or more labellers: per-candidate agreement between them.
Writes results/score.md and results/score.csv.
"""
import argparse
import csv
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = 10_000
SETS = {"Opus's tags": {"both", "opus"}, "GLM's tags": {"both", "glm"}, "both gave": {"both"},
        "Opus only": {"opus"}, "GLM only": {"glm"}, "decoys (neither gave)": {"decoy"}}


def load(path):
    with open(path, newline="") as f:
        return {r["finding_id"]: r for r in csv.DictReader(f) if r["complete"] == "y"}


def ratio_ci(num, den, rng):
    """num, den: per-finding counts. Point estimate and cluster-bootstrap CI of sum(num) / sum(den)."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    if den.sum() == 0:
        return np.nan, np.nan, np.nan
    idx = rng.integers(0, len(num), (B, len(num)))
    with np.errstate(invalid="ignore", divide="ignore"):
        reps = num[idx].sum(1) / den[idx].sum(1)
    reps = reps[~np.isnan(reps)]
    return num.sum() / den.sum(), np.percentile(reps, 2.5), np.percentile(reps, 97.5)


def fmt(p, lo, hi):
    return "—" if np.isnan(p) else f"{100 * p:.0f}% [{100 * lo:.0f}, {100 * hi:.0f}]"


def score_one(name, verd, key, tags, rng):
    fids = [f for f in key if f in verd]
    rows, md = [], [f"## Labeller: {name or 'default'} ({len(fids)} / {len(key)} findings complete)\n"]
    groups = {"random 25 (representative)": [f for f in fids if key[f]["group"] == "random"],
              "disagreement 25 (weighted, not representative)": [f for f in fids if key[f]["group"] == "disagreement"],
              "all 50": fids}

    def counts(fs, sources, tag=None):
        fit, dec, ct = [], [], []
        for f in fs:
            items = [(t, s) for t, s in key[f]["sources"].items() if s in sources and (tag is None or t == tag)]
            v = [verd[f][t] for t, _ in items]
            fit.append(sum(x == "fits" for x in v)); dec.append(sum(x in ("fits", "doesnt_fit") for x in v))
            ct.append(sum(x == "cant_tell" for x in v))
        return fit, dec, ct

    md += ["### Acceptance of proposed tags (fits / (fits + doesn't fit))\n",
           "| tags | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
    for sname, sources in SETS.items():
        cells = []
        for gname, fs in groups.items():
            fit, dec, ct = counts(fs, sources)
            p, lo, hi = ratio_ci(fit, dec, rng)
            cells.append(f"{fmt(p, lo, hi)} (n {sum(dec)}, can't tell {sum(ct)})")
            rows.append(dict(labeller=name, section="acceptance", set=sname, tag="all", group=gname, accept=p,
                             lo=lo, hi=hi, n_decided=sum(dec), n_cant_tell=sum(ct)))
        md.append(f"| {sname} | " + " | ".join(cells) + " |")

    md += ["\n### Acceptance per tag, all 50 findings\n",
           "| tag | Opus's tags | GLM's tags | Opus only | GLM only | decoys |", "|---|---|---|---|---|---|"]
    for t in tags:
        cells = []
        for sname in ["Opus's tags", "GLM's tags", "Opus only", "GLM only", "decoys (neither gave)"]:
            fit, dec, ct = counts(fids, SETS[sname], t)
            p, lo, hi = ratio_ci(fit, dec, rng)
            cells.append(f"{fmt(p, lo, hi)} (n {sum(dec)})" if sum(dec) else f"— (n 0{', ct ' + str(sum(ct)) if sum(ct) else ''})")
            rows.append(dict(labeller=name, section="per_tag", set=sname, tag=t, group="all 50", accept=p, lo=lo, hi=hi,
                             n_decided=sum(dec), n_cant_tell=sum(ct)))
        md.append(f"| {t} | " + " | ".join(cells) + " |")

    md.append("")
    return md, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verdicts", nargs="*", default=None)
    ap.add_argument("--sample", default=str(HERE / "sample"))
    ap.add_argument("--out", default=str(HERE / "results"))
    a = ap.parse_args()
    key = json.loads((Path(a.sample) / "key.json").read_text())
    tags = json.loads((Path(a.sample) / "findings.json").read_text())["tags"]
    paths = [Path(p) for p in a.verdicts] if a.verdicts else sorted((HERE / "verdicts").glob("verdicts*.csv"))
    if not paths:
        raise SystemExit("no verdict files found")
    rng = np.random.default_rng(0)
    md, rows, per = [], [], {}
    for p in paths:
        name = p.stem[len("verdicts_"):] if p.stem.startswith("verdicts_") else ""
        per[name] = load(p)
        m, r = score_one(name, per[name], key, tags, rng)
        md += m; rows += r
    if len(per) >= 2:
        md += ["## Labeller vs labeller (per proposed tag, both complete)\n", "| pair | n tags | same verdict |", "|---|---|---|"]
        for (n1, v1), (n2, v2) in itertools.combinations(per.items(), 2):
            same = [v1[f][t] == v2[f][t] for f in key if f in v1 and f in v2 for t in key[f]["sources"]]
            md.append(f"| {n1 or 'default'} vs {n2 or 'default'} | {len(same)} | {100 * np.mean(same):.0f}% |" if same
                      else f"| {n1} vs {n2} | 0 | — |")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "score.md").write_text("\n".join(md) + "\n")
    pd.DataFrame(rows).to_csv(out / "score.csv", index=False, float_format="%.4g")
    print(f"wrote {out / 'score.md'} and {out / 'score.csv'}")


if __name__ == "__main__":
    main()
